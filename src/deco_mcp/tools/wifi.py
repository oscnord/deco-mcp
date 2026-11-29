from typing import Literal

from ..connections import app, web
from ..registry import read_tool, write_tool
from . import b64decode_text, preview, reread_after_write, unverified

BANDS = {"band2_4": "2.4GHz", "band5_1": "5GHz", "band5_2": "5GHz-2", "band6": "6GHz", "band6_2": "6GHz-2"}
WLAN_READ, WLAN_WRITE, MLO_READ, MLO_WRITE = 0x4009, 0x4008, 0x43B0, 0x43B1


def network_view(settings: dict) -> dict:
    view = {
        "ssid": b64decode_text(settings.get("ssid")),
        "enabled": settings.get("enable"),
        "hidden": settings.get("enable_hide_ssid"),
        "channel": settings.get("channel"),
        "width": settings.get("channel_width"),
        "mode": settings.get("mode"),
    }
    return {k: v for k, v in view.items() if v is not None}


def wifi_view(wlan: dict) -> dict:
    bands = {label: wlan[key] for key, label in BANDS.items() if key in wlan}
    return {
        "main": {label: network_view(band.get("host", {})) for label, band in bands.items()},
        "guest": {label: network_view(band.get("guest", {})) for label, band in bands.items()},
        "iot": network_view(wlan.get("iot", {}).get("host", {})),
        "mlo": network_view(wlan.get("mlo", {}).get("host", {})),
    }


@read_tool()
async def deco_get_wifi() -> dict:
    """Wi-Fi networks (main, guest, IoT, MLO) per band: SSID, on/off, hidden, channel and width. Passwords are never
    returned. To switch the guest, IoT or MLO network on or off, use deco_set_wifi_network."""
    return wifi_view(await web().call("admin/wireless?form=wlan"))


def bands_with(wlan: dict, network: str) -> list[str]:
    """In the app protocol's Wi-Fi config, guest and IoT settings sit inside each band object."""
    return [key for key, band in wlan.items() if isinstance(band, dict) and isinstance(band.get(network), dict)]


async def network_state(network: str) -> dict:
    if network == "mlo":
        return {"all bands": (await app().call(MLO_READ)).get("mlo", {}).get("enable")}
    wlan = await app().call(WLAN_READ)
    return {BANDS.get(key, key): wlan[key][network].get("enable") for key in bands_with(wlan, network)}


async def write_network_enabled(network: str, enabled: bool) -> None:
    if network == "mlo":
        await app().call(MLO_WRITE, {"mlo": {"enable": enabled}})
        return
    bands = bands_with(await app().call(WLAN_READ), network)
    if not bands:
        raise ValueError(f"The Deco reports no {network} network to change.")
    await app().call(WLAN_WRITE, {key: {network: {"enable": enabled}} for key in bands})


@write_tool(idempotent=True)
async def deco_set_wifi_network(network: Literal["guest", "iot", "mlo"], enabled: bool, confirm: bool = False) -> dict:
    """Turn the guest, IoT or MLO Wi-Fi network on or off on every band. Uses the app protocol.
    Without confirm=true this only previews."""
    before = await network_state(network)
    if not confirm:
        return preview(f"turn {network} Wi-Fi {'on' if enabled else 'off'}", current=before)
    await write_network_enabled(network, enabled)
    after = await reread_after_write(lambda: network_state(network))
    if after is None:
        return unverified(network=network, enabled=enabled)
    return {"applied": bool(after) and all(v == enabled for v in after.values()), network: after}
