from typing import Literal

from . import app, b64decode_text, b64encode_text, preview, read_tool, write_tool

LIST, ADD, REMOVE = 0x40B0, 0x40B1, 0x40B3


def rule_view(rule: dict) -> dict:
    return {
        "id": rule.get("port_forwarding_id"),
        "name": b64decode_text(rule.get("service_name")),
        "protocol": rule.get("protocol"),
        "external_port": rule.get("external_port"),
        "internal_ip": rule.get("internal_ip"),
        "internal_port": rule.get("internal_port"),
    }


async def rules() -> list[dict]:
    return (await app().call(LIST)).get("port_forwarding_list", [])


@read_tool
async def deco_list_port_forwards() -> list[dict]:
    """Port forwarding rules: which external ports reach which device and port on the LAN. Uses the app protocol."""
    return [rule_view(r) for r in await rules()]


@write_tool()
async def deco_add_port_forward(
    name: str,
    external_port: str,
    internal_ip: str,
    internal_port: str,
    protocol: Literal["tcp", "udp", "all"] = "all",
    confirm: bool = False,
) -> dict:
    """Forward an external port (or range like "8000-8010") to a device on the LAN. This exposes that device to the
    internet. Without confirm=true this only previews."""
    rule = {
        "service_name": b64encode_text(name),
        "service_type": "custom",
        "protocol": protocol,
        "external_port": external_port,
        "internal_ip": internal_ip,
        "internal_port": internal_port,
    }
    if not confirm:
        return preview("add port forward", rule=rule_view(rule))
    await app().call(ADD, rule)
    added = [
        r for r in await rules() if r.get("external_port") == external_port and r.get("internal_ip") == internal_ip
    ]
    if not added:
        raise ValueError("The Deco accepted the request but the rule does not appear in the list.")
    return {"applied": True, "rule": rule_view(added[-1])}


@write_tool()
async def deco_remove_port_forward(rule_id: str, confirm: bool = False) -> dict:
    """Remove a port forwarding rule (id from deco_list_port_forwards). Without confirm=true this only previews."""
    match = [r for r in await rules() if r.get("port_forwarding_id") == rule_id]
    if not match:
        raise ValueError(f"No port forwarding rule with id {rule_id}.")
    if not confirm:
        return preview("remove port forward", rule=rule_view(match[0]))
    await app().call(REMOVE, {"port_forwarding_id": rule_id})
    if any(r.get("port_forwarding_id") == rule_id for r in await rules()):
        raise ValueError("The Deco accepted the request but the rule is still listed.")
    return {"applied": True, "removed": rule_view(match[0])}
