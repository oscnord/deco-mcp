import ipaddress
from typing import Annotated, Literal

from pydantic import Field

from ..connections import app
from ..registry import read_tool, write_tool
from . import b64decode_text, b64encode_text, preview, reread_after_write, unverified

PORT_FORWARD_LIST, PORT_FORWARD_ADD, PORT_FORWARD_REMOVE = 0x40B0, 0x40B1, 0x40B3
Ports = Annotated[
    str, Field(pattern=r"^\d{1,5}(-\d{1,5})?$", description='A port such as "443" or a range "8000-8010"')
]


def rule_view(rule: dict) -> dict:
    return {
        "id": str(rule.get("port_forwarding_id")),
        "name": b64decode_text(rule.get("service_name")),
        "protocol": rule.get("protocol"),
        "external_port": rule.get("external_port"),
        "internal_ip": rule.get("internal_ip"),
        "internal_port": rule.get("internal_port"),
    }


async def rules() -> list[dict]:
    return (await app().call(PORT_FORWARD_LIST)).get("port_forwarding_list", [])


def check_ports(ports: str) -> str:
    if any(not 1 <= int(p) <= 65535 for p in ports.split("-")):
        raise ValueError(f"Ports must be between 1 and 65535, got {ports}.")
    return ports


def lan_ip(value: str) -> str:
    address = ipaddress.IPv4Address(value)
    if not address.is_private:
        raise ValueError(f"{value} is not a LAN address.")
    return str(address)


@read_tool()
async def deco_list_port_forwards() -> list[dict]:
    """Port forwarding rules: which external ports reach which device and port on the LAN. Uses the app protocol."""
    return [rule_view(r) for r in await rules()]


@write_tool(destructive=True)
async def deco_add_port_forward(
    name: Annotated[str, Field(max_length=32, description="Label for the rule")],
    external_port: Ports,
    internal_ip: Annotated[str, Field(description="LAN IPv4 of the device to expose (from deco_list_clients)")],
    internal_port: Ports,
    protocol: Literal["tcp", "udp", "all"] = "all",
    confirm: bool = False,
) -> dict:
    """Forward an external port to a device on the LAN. This exposes that device to the internet. Uses the app
    protocol. Without confirm=true this only previews."""
    rule = {
        "service_name": b64encode_text(name),
        "service_type": "custom",
        "protocol": protocol,
        "external_port": check_ports(external_port),
        "internal_ip": lan_ip(internal_ip),
        "internal_port": check_ports(internal_port),
    }
    existing = {str(r.get("port_forwarding_id")) for r in await rules()}
    if not confirm:
        warning = f"Anyone on the internet will reach {internal_ip}:{internal_port} through port {external_port}."
        return preview("add port forward", rule=rule_view(rule), warning=warning)
    await app().call(PORT_FORWARD_ADD, rule)
    after = await reread_after_write(rules)
    if after is None:
        return unverified(rule=rule_view(rule))
    added = [r for r in after if str(r.get("port_forwarding_id")) not in existing]
    if not added:
        raise ValueError("The Deco accepted the request but no new rule appears in the list.")
    return {"applied": True, "rule": rule_view(added[0])}


@write_tool(destructive=True, idempotent=True)
async def deco_remove_port_forward(
    rule_id: Annotated[str, Field(description="id from deco_list_port_forwards")], confirm: bool = False
) -> dict:
    """Remove a port forwarding rule. Uses the app protocol. Without confirm=true this only previews."""
    match = [r for r in await rules() if str(r.get("port_forwarding_id")) == rule_id]
    if not match:
        raise ValueError(f"No port forwarding rule with id {rule_id}.")
    if not confirm:
        return preview("remove port forward", rule=rule_view(match[0]))
    await app().call(PORT_FORWARD_REMOVE, {"port_forwarding_id": match[0]["port_forwarding_id"]})
    after = await reread_after_write(rules)
    if after is None:
        return unverified(removed=rule_view(match[0]))
    if any(str(r.get("port_forwarding_id")) == rule_id for r in after):
        raise ValueError("The Deco accepted the request but the rule is still listed.")
    return {"applied": True, "removed": rule_view(match[0])}
