from typing import Literal

from . import app, b64decode_text, preview, read_tool, web, write_tool

BANDS = {"band2_4": "2.4GHz", "band5_1": "5GHz", "band5_2": "5GHz-2", "band6": "6GHz", "band6_2": "6GHz-2"}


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


@read_tool
async def deco_get_wifi() -> dict:
    """Wi-Fi networks (main, guest, IoT, MLO) per band: SSID, on/off, hidden, channel and width. Passwords are never returned."""
    return wifi_view(await web().call("admin/wireless?form=wlan"))


WLAN_READ, WLAN_WRITE, MLO_READ, MLO_WRITE = 0x4009, 0x4008, 0x43B0, 0x43B1


async def network_state(network: str) -> dict:
    if network == "mlo":
        return {"all bands": (await app().call(MLO_READ)).get("mlo", {}).get("enable")}
    wlan = await app().call(WLAN_READ)
    return {
        BANDS[key]: band[network].get("enable") for key, band in wlan.items() if isinstance(band.get(network), dict)
    }


async def write_network_enabled(network: str, enabled: bool) -> None:
    if network == "mlo":
        await app().call(MLO_WRITE, {"mlo": {"enable": enabled}})
        return
    wlan = await app().call(WLAN_READ)
    bands = [key for key, band in wlan.items() if isinstance(band.get(network), dict)]
    await app().call(WLAN_WRITE, {key: {network: {"enable": enabled}} for key in bands})


@write_tool()
async def deco_set_wifi_network(network: Literal["guest", "iot", "mlo"], enabled: bool, confirm: bool = False) -> dict:
    """Turn the guest, IoT or MLO Wi-Fi network on or off on every band. Uses the app protocol.
    Without confirm=true this only previews."""
    before = await network_state(network)
    if not confirm:
        return preview(f"turn {network} Wi-Fi {'on' if enabled else 'off'}", current=before)
    await write_network_enabled(network, enabled)
    after = await network_state(network)
    return {"applied": all(v == enabled for v in after.values()), network: after}
