from typing import Annotated

from pydantic import Field

from ..connections import app, web
from ..registry import read_tool, write_tool
from . import b64decode_text, normalize_mac, preview, reread_after_write, unverified

APP_UNITS, SIGNALS, UPLINK_WRITE = 0x400F, 0x4094, 0x4091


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
        "uplink_over": unit.get("connection_type"),
        "uplink_auto": (unit.get("topology") or {}).get("auto"),
        "uplink_signal": unit.get("signal_level"),
        "wired_neighbours": len(unit.get("wired_port_list", [])),
        "firmware": unit.get("software_ver"),
        "hardware": unit.get("hardware_ver"),
    }


@read_tool()
async def deco_list_units() -> list[dict]:
    """Every Deco unit in the mesh: name, model, role, IP, mesh/internet status, uplink and firmware.

    `uplink` is the Deco a satellite gets its connection from, and `uplink_over` what that link runs on, such as the
    Wi-Fi bands in use. `uplink_auto` is false when the uplink is fixed with Connection Preference in the Deco app;
    change it with deco_set_uplink. All three are null for the main Deco."""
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


async def app_units() -> dict[str, dict]:
    """Units by device_id, which is how the app protocol refers to them."""
    return {u["device_id"]: u for u in (await app().call(APP_UNITS)).get("device_list", [])}


def app_unit_name(unit: dict) -> str:
    return (
        b64decode_text(unit.get("custom_nickname")) or unit.get("nickname", "").replace("_", " ").title() or unit["mac"]
    )


def unit_id(units: dict[str, dict], mac: str) -> str:
    mac = normalize_mac(mac)
    for device_id, unit in units.items():
        if unit.get("mac") == mac:
            return device_id
    raise ValueError(f"No Deco unit with MAC {mac}. Use deco_list_units for valid MACs.")


def connects_through(units: dict[str, dict], device_id: str, other: str) -> bool:
    seen = set()
    while device_id in units and device_id not in seen:
        if device_id == other:
            return True
        seen.add(device_id)
        device_id = units[device_id].get("parent_device_id")
    return False


def uplink_view(units: dict[str, dict], device_id: str) -> dict:
    unit = units[device_id]
    preferred = (unit.get("topology") or {}).get("device_id")
    parent = units.get(unit.get("parent_device_id"))
    return {
        "uplink": app_unit_name(parent) if parent else None,
        "preference": app_unit_name(units[preferred]) if preferred in units else "auto",
    }


@write_tool(idempotent=True)
async def deco_set_uplink(
    unit_mac: Annotated[str, Field(description="MAC of the satellite Deco (from deco_list_units)")],
    uplink_mac: Annotated[
        str | None, Field(description="MAC of the Deco it should connect through; omit to let the Deco choose")
    ] = None,
    confirm: bool = False,
) -> dict:
    """Choose which Deco a satellite gets its connection from (Connection Preference in the Deco app), or let it choose
    by itself. The preview shows the signal between the satellite and each other Deco (higher is better). Uses the app
    protocol. Without confirm=true this only previews."""
    units = await app_units()
    unit = unit_id(units, unit_mac)
    uplink = unit_id(units, uplink_mac) if uplink_mac else None
    name = app_unit_name(units[unit])
    if units[unit].get("role") == "master":
        raise ValueError(f"{name} is the main Deco, so it has no uplink to choose.")
    if uplink and connects_through(units, uplink, unit):
        raise ValueError(f"{app_unit_name(units[uplink])} gets its own connection through {name}.")
    target = app_unit_name(units[uplink]) if uplink else "auto"
    if not confirm:
        signals = (await app().call(SIGNALS, {"device_id": unit})).get("device_list", [])
        return preview(
            f"set the uplink of {name} to {target}",
            current=uplink_view(units, unit),
            signals={
                app_unit_name(units[s["device_id"]]): s["signal_level"] for s in signals if s["device_id"] in units
            },
            warning=f"{name} and everything connected to it may drop off the network briefly.",
        )
    topology = {"auto": False, "device_id": uplink} if uplink else {"auto": True}
    await app().call(UPLINK_WRITE, {"device_id": unit, "topology": topology})
    after = await reread_after_write(app_units)
    if after is None or unit not in after:
        return unverified(unit=name, preference=target)
    view = uplink_view(after, unit)
    return {"applied": view["preference"] == target, "unit": name, **view}
