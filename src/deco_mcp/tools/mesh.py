from . import normalize_mac, preview, read_tool, web, write_tool


async def device_list() -> list[dict]:
    return (await web().call("admin/device?form=device_list")).get("device_list", [])


def unit_summary(unit: dict) -> dict:
    return {
        "name": unit.get("nickname") or unit.get("custom_nickname"),
        "model": unit.get("device_model"),
        "role": "main" if unit.get("role") == "master" else "satellite",
        "mac": unit.get("mac"),
        "ip": unit.get("device_ip"),
        "status": unit.get("group_status"),
        "internet": unit.get("inet_status"),
        "uplink_signal": unit.get("signal_level"),
        "wired_neighbours": len(unit.get("wired_port_list", [])),
        "firmware": unit.get("software_ver"),
        "hardware": unit.get("hardware_ver"),
    }


@read_tool
async def deco_list_units() -> list[dict]:
    """Every Deco unit in the mesh: name, model, role, IP, mesh/internet status, uplink signal level and firmware."""
    return [unit_summary(u) for u in await device_list()]


@write_tool(destructive=True)
async def deco_reboot(unit_macs: list[str] | None = None, confirm: bool = False) -> dict:
    """Reboot Deco units (from deco_list_units). Omit unit_macs to reboot the whole mesh.

    The network drops for a few minutes. Without confirm=true this only previews."""
    units = await device_list()
    targets = [normalize_mac(m) for m in unit_macs] if unit_macs else [u["mac"] for u in units]
    known = {u["mac"]: unit_summary(u)["name"] for u in units}
    unknown = [m for m in targets if m not in known]
    if unknown:
        raise ValueError(f"Not Deco units: {', '.join(unknown)}. Use deco_list_units for valid MACs.")
    names = [known[m] for m in targets]
    if not confirm:
        return preview("reboot", units=names)
    await web().call("admin/device?form=system", "reboot", {"mac_list": [{"mac": m} for m in targets]})
    return {"applied": True, "rebooting": names}
