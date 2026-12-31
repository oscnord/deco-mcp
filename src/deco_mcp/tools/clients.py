import ipaddress
from typing import Annotated

import httpx2
from pydantic import Field

from ..connections import app, web
from ..errors import DecoError
from ..registry import read_tool, write_tool
from . import b64decode_text, normalize_mac, preview
from .mesh import device_list, unit_name

DHCP_LEASES = 0x423D
Mac = Annotated[str, Field(description="Device MAC such as AA-BB-CC-DD-EE-FF (from deco_list_clients)")]
Ipv4 = Annotated[str, Field(description="IPv4 address inside the LAN range shown by deco_get_network")]


async def client_list(unit_mac: str = "default") -> list[dict]:
    """The clients of one Deco, or of the whole mesh by default."""
    params = {"device_mac": unit_mac}
    return (await web().call("admin/client?form=client_list", params=params)).get("client_list", [])


async def unit_by_client() -> dict[str, str | None]:
    """The mesh-wide list doesn't say which Deco a client is on, so ask each one. One that doesn't answer is skipped."""
    placement = {}
    for unit in await device_list():
        try:
            clients = await client_list(unit["mac"])
        except (DecoError, httpx2.HTTPError):
            continue
        placement |= {c.get("mac"): unit_name(unit) for c in clients if c.get("online")}
    return placement


def client_summary(client: dict) -> dict:
    return {
        "name": b64decode_text(client.get("name")),
        "mac": client.get("mac"),
        "ip": client.get("ip"),
        "online": client.get("online"),
        "connection": client.get("connection_type"),
        "network": client.get("interface"),
        "type": client.get("client_type"),
        "down_kbps": client.get("down_speed") or 0,
        "up_kbps": client.get("up_speed") or 0,
    }


async def find_client(mac: str) -> dict:
    mac = normalize_mac(mac)
    for client in await client_list():
        if client.get("mac") == mac:
            return client
    raise ValueError(f"No client with MAC {mac}. Use deco_list_clients for valid MACs.")


@read_tool()
async def deco_list_clients(
    include_offline: Annotated[
        bool, Field(description="Also list known devices that are not connected now, if this Deco model reports them")
    ] = False,
    show_deco: Annotated[
        bool, Field(description="Add which Deco each device is connected to; takes a few seconds per Deco")
    ] = False,
) -> list[dict]:
    """Devices on the network with their live download/upload rate in kbit/s, busiest first. Use this to find what is
    using the bandwidth. Each result's `network` is main, guest, iot or mlo. With show_deco, `deco` is null for a device
    whose Deco didn't answer."""
    clients = [client_summary(c) for c in await client_list() if include_offline or c.get("online")]
    if show_deco:
        placement = await unit_by_client()
        clients = [{**c, "deco": placement.get(c["mac"])} for c in clients]
    return sorted(clients, key=lambda c: c["down_kbps"] + c["up_kbps"], reverse=True)


@read_tool()
async def deco_list_blocked_clients() -> list[dict]:
    """Devices blocked from the internet."""
    blocked = (await web().call("admin/client?form=black_list", "list")).get("client_list") or []
    return [{"name": b64decode_text(c.get("name")), "mac": c.get("mac")} for c in blocked]


@write_tool(idempotent=True)
async def deco_block_client(mac: Mac, confirm: bool = False) -> dict:
    """Block a device from the internet. Without confirm=true this only previews."""
    client = await find_client(mac)
    name = b64decode_text(client.get("name"))
    if not confirm:
        return preview("block", client=name, mac=client["mac"])
    entry = {"mac": client["mac"], "name": client.get("name", ""), "client_type": client.get("client_type", "other")}
    await web().call("admin/client?form=black_list", "block", {"client_list": [entry]})
    return {"applied": True, "blocked": name, "mac": client["mac"]}


@write_tool(idempotent=True)
async def deco_unblock_client(
    mac: Annotated[str, Field(description="MAC from deco_list_blocked_clients")], confirm: bool = False
) -> dict:
    """Restore internet access for a blocked device. Without confirm=true this only previews."""
    mac = normalize_mac(mac)
    if not confirm:
        return preview("unblock", mac=mac)
    await web().call("admin/client?form=black_list", "unblock", {"client_list": [mac]})
    return {"applied": True, "unblocked": mac}


@read_tool()
async def deco_list_reservations() -> dict:
    """Configured fixed IPs (DHCP reservations, MAC to IP) and how many more fit. For the addresses devices hold right
    now, use deco_list_dhcp_leases."""
    data = await web().call("admin/client?form=addr_reservation", "getlist")
    names = {c.get("mac"): b64decode_text(c.get("name")) for c in await client_list()}
    return {
        "reservations": [{**r, "name": names.get(r.get("mac"))} for r in data.get("reservation_list", [])],
        "max": data.get("reservation_list_max_count"),
    }


@write_tool()
async def deco_add_reservation(mac: Mac, ip: Ipv4, confirm: bool = False) -> dict:
    """Give a device a fixed IP address. Without confirm=true this only previews."""
    mac, ip = normalize_mac(mac), str(ipaddress.IPv4Address(ip))
    if not confirm:
        return preview("reserve", mac=mac, ip=ip)
    await web().call("admin/client?form=addr_reservation", "add", {"reservation_list": [{"mac": mac, "ip": ip}]})
    return {"applied": True, "mac": mac, "ip": ip}


@write_tool(destructive=True, idempotent=True)
async def deco_remove_reservation(
    mac: Annotated[str, Field(description="MAC from deco_list_reservations")], confirm: bool = False
) -> dict:
    """Remove a device's fixed IP address. Without confirm=true this only previews."""
    mac = normalize_mac(mac)
    if not confirm:
        return preview("remove reservation", mac=mac)
    await web().call("admin/client?form=addr_reservation", "remove", {"reservation_list": [mac]})
    return {"applied": True, "removed": mac}


@read_tool()
async def deco_list_dhcp_leases() -> list[dict]:
    """Addresses handed out by DHCP right now (MAC to IP). Uses the app protocol."""
    return (await app().call(DHCP_LEASES)).get("client_lease", [])
