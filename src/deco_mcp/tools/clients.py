from . import DEFAULT_DEVICE, app, b64decode_text, normalize_mac, preview, read_tool, web, write_tool


async def client_list() -> list[dict]:
    return (await web().call("admin/client?form=client_list", params=DEFAULT_DEVICE)).get("client_list", [])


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


@read_tool
async def deco_list_clients(include_offline: bool = False) -> list[dict]:
    """Devices on the network with their live download/upload rate in kbit/s, busiest first.

    Use this to find what is using the bandwidth. `network` is main, guest, iot or mlo."""
    clients = [client_summary(c) for c in await client_list() if include_offline or c.get("online")]
    return sorted(clients, key=lambda c: c["down_kbps"] + c["up_kbps"], reverse=True)


@read_tool
async def deco_list_blocked_clients() -> list[dict]:
    """Clients blocked from the internet."""
    blocked = (await web().call("admin/client?form=black_list", "list")).get("client_list") or []
    return [{"name": b64decode_text(c.get("name")), "mac": c.get("mac")} for c in blocked]


@write_tool()
async def deco_block_client(mac: str, confirm: bool = False) -> dict:
    """Block a client (MAC from deco_list_clients) from the internet. Without confirm=true this only previews."""
    client = await find_client(mac)
    name = b64decode_text(client.get("name"))
    if not confirm:
        return preview("block", client=name, mac=client["mac"])
    entry = {"mac": client["mac"], "name": client.get("name", ""), "client_type": client.get("client_type", "other")}
    await web().call("admin/client?form=black_list", "block", {"client_list": [entry]})
    return {"applied": True, "blocked": name, "mac": client["mac"]}


@write_tool()
async def deco_unblock_client(mac: str, confirm: bool = False) -> dict:
    """Restore internet access for a blocked client (MAC from deco_list_blocked_clients). Without confirm=true this only previews."""
    mac = normalize_mac(mac)
    if not confirm:
        return preview("unblock", mac=mac)
    await web().call("admin/client?form=black_list", "unblock", {"client_list": [mac]})
    return {"applied": True, "unblocked": mac}


@read_tool
async def deco_list_reservations() -> dict:
    """DHCP address reservations (fixed IPs per MAC) and how many more fit."""
    data = await web().call("admin/client?form=addr_reservation", "getlist")
    reservations = data.get("reservation_list", [])
    names = {c.get("mac"): b64decode_text(c.get("name")) for c in await client_list()}
    return {
        "reservations": [{**r, "name": names.get(r.get("mac"))} for r in reservations],
        "max": data.get("reservation_list_max_count"),
    }


@write_tool()
async def deco_add_reservation(mac: str, ip: str, confirm: bool = False) -> dict:
    """Give a client a fixed IP address. Without confirm=true this only previews."""
    mac = normalize_mac(mac)
    if not confirm:
        return preview("reserve", mac=mac, ip=ip)
    await web().call("admin/client?form=addr_reservation", "add", {"reservation_list": [{"mac": mac, "ip": ip}]})
    return {"applied": True, "mac": mac, "ip": ip}


@write_tool()
async def deco_remove_reservation(mac: str, confirm: bool = False) -> dict:
    """Remove a client's fixed IP address. Without confirm=true this only previews."""
    mac = normalize_mac(mac)
    if not confirm:
        return preview("remove reservation", mac=mac)
    await web().call("admin/client?form=addr_reservation", "remove", {"reservation_list": [mac]})
    return {"applied": True, "removed": mac}


@read_tool
async def deco_list_dhcp_leases() -> list[dict]:
    """Current DHCP leases (MAC to IP). Uses the app protocol."""
    return (await app().call(0x423D)).get("client_lease", [])
