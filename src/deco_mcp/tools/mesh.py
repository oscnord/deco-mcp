from typing import Annotated

from pydantic import Field

from ..connections import web
from ..registry import read_tool, write_tool
from . import normalize_mac, preview


async def device_list() -> list[dict]:
    return (await web().call("admin/device?form=device_list")).get("device_list", [])


def unit_name(unit: dict) -> str | None:
    return unit.get("nickname") or unit.get("custom_nickname")


def unit_summary(unit: dict, names: dict[str, str | None]) -> dict:
    uplink_mac = unit.get("previous")
    return {
        "name": unit_name(unit),
        "model": unit.get("device_model"),
        "role": "main" if unit.get("role") == "master" else "satellite",
        "mac": unit.get("mac"),
        "ip": unit.get("device_ip"),
        "status": unit.get("group_status"),
        "internet": unit.get("inet_status"),
        "uplink": names.get(uplink_mac) or uplink_mac or None,
        "uplink_auto": (unit.get("topology") or {}).get("auto"),
        "uplink_signal": unit.get("signal_level"),
        "wired_neighbours": len(unit.get("wired_port_list", [])),
        "firmware": unit.get("software_ver"),
        "hardware": unit.get("hardware_ver"),
    }


@read_tool()
async def deco_list_units() -> list[dict]:
    """Every Deco unit in the mesh: name, model, role, IP, mesh/internet status, uplink and firmware.

    `uplink` is the Deco a satellite gets its connection from. `uplink_auto` is false when that is fixed with
    Connection Preference in the Deco app. Both are null for the main Deco."""
    units = await device_list()
    names = {u["mac"]: unit_name(u) for u in units}
    return [unit_summary(u, names) for u in units]


@write_tool(destructive=True)
async def deco_reboot(
    unit_macs: Annotated[
        list[str] | None, Field(description="MACs from deco_list_units; omit to reboot the whole mesh")
    ] = None,
    confirm: bool = False,
) -> dict:
    """Reboot Deco units. The network drops for a few minutes. Without confirm=true this only previews."""
    if unit_macs == []:
        raise ValueError("unit_macs is empty; omit it to reboot the whole mesh.")
    units = await device_list()
    known = {u["mac"]: unit_name(u) for u in units}
    targets = [normalize_mac(m) for m in unit_macs] if unit_macs else list(known)
    unknown = [m for m in targets if m not in known]
    if unknown:
        raise ValueError(f"Not Deco units: {', '.join(unknown)}. Use deco_list_units for valid MACs.")
    names = [known[m] for m in targets]
    if not confirm:
        return preview("reboot", units=names)
    await web().call("admin/device?form=system", "reboot", {"mac_list": [{"mac": m} for m in targets]})
    return {"applied": True, "rebooting": names}
