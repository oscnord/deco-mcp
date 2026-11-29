from . import b64decode_text, read_tool, web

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
