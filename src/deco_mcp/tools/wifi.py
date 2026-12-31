from typing import Annotated, Literal

from pydantic import Field

from ..connections import app, web
from ..registry import read_tool, write_tool
from . import b64decode_text, preview, reread_after_write, unverified

BANDS = {"band2_4": "2.4GHz", "band5_1": "5GHz", "band5_2": "5GHz-2", "band6": "6GHz", "band6_2": "6GHz-2"}
WLAN_READ, WLAN_WRITE, MLO_READ, MLO_WRITE = 0x4009, 0x4008, 0x43B0, 0x43B1
CHANNELS_READ, CHANNELS_WRITE, CHANNELS_STATUS = 0x42F0, 0x42F1, 0x42F2
CHANNEL_BANDS = {"2.4GHz": "band2_4", "5GHz": "band5", "5GHz-2": "band5_2", "6GHz": "band6", "6GHz-2": "band6_2"}
RADAR_CHANNELS = range(52, 145)
NO_TIME_LIMIT = "-1"


def network_view(settings: dict) -> dict:
    view = {
        "ssid": b64decode_text(settings.get("ssid")),
        "enabled": settings.get("enable"),
        "hidden": settings.get("enable_hide_ssid"),
        "channel": settings.get("channel"),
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


def bands_with(wlan: dict, network: str) -> list[str]:
    """In the app protocol's Wi-Fi config, guest and IoT settings sit inside each band object."""
    return [key for key, band in wlan.items() if isinstance(band, dict) and isinstance(band.get(network), dict)]


def guest_seconds_left(guest: dict) -> int | None:
    if guest.get("access_duration") in (None, NO_TIME_LIMIT):
        return None
    return max(int(guest.get("remain_time") or 0), 0)


def guest_view(guest: dict) -> dict:
    limit = guest.get("bandwidth_limit") or {}
    return {
        "enabled": guest.get("enable"),
        "isolated_from_lan": guest.get("host_isolation"),
        "minutes_left": None if (left := guest_seconds_left(guest)) is None else round(left / 60, 1),
        "down_limit_mbps": int(limit["downstream_bandwidth"]) / 1024 if limit.get("enable") else None,
        "up_limit_mbps": int(limit["upstream_bandwidth"]) / 1024 if limit.get("enable") else None,
    }


def details_view(wlan: dict) -> dict:
    networks = {"main": "host", "guest": "guest", "iot": "iot"}
    return {
        "security": {
            name: {BANDS.get(band, band): wlan[band][key].get("encryption_mode") for band in bands_with(wlan, key)}
            for name, key in networks.items()
        },
        "guest_limits": {BANDS.get(band, band): guest_view(wlan[band]["guest"]) for band in bands_with(wlan, "guest")},
    }


@read_tool()
async def deco_get_wifi(
    details: Annotated[
        bool, Field(description="Add the security mode and guest limits. Uses the app protocol")
    ] = False,
) -> dict:
    """Wi-Fi networks (main, guest, IoT, MLO) per band: SSID, on/off, hidden and channel. With details, also the
    security mode (WPA2/WPA3) and the guest network's isolation, time left and speed limit, where null means unlimited.
    Passwords are never returned. For the channel width, use deco_get_wifi_channels. To switch the guest, IoT or MLO
    network on or off, use deco_set_wifi_network."""
    view = wifi_view(await web().call("admin/wireless?form=wlan"))
    if not details:
        return view
    return view | details_view(await app().call(WLAN_READ))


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


def guest_request(
    guest: dict, minutes: int | Literal["unlimited"] | None, speed_mbps: int | Literal["unlimited"] | None
) -> dict:
    """The Deco restarts the countdown from whatever duration it is sent, so an unchanged timer is sent as the time
    left."""
    request = {
        "enable": guest["enable"],
        "access_duration": str(guest_seconds_left(guest) or guest["access_duration"]),
        "bandwidth_limit": dict(guest["bandwidth_limit"]),
    }
    if minutes == "unlimited":
        request["access_duration"] = NO_TIME_LIMIT
    elif minutes is not None:
        request |= {"enable": True, "access_duration": str(minutes * 60)}
    if speed_mbps == "unlimited":
        request["bandwidth_limit"]["enable"] = False
    elif speed_mbps is not None:
        kbps = str(speed_mbps * 1024)
        request["bandwidth_limit"] = {"enable": True, "downstream_bandwidth": kbps, "upstream_bandwidth": kbps}
    return request


def guests_by_band(wlan: dict) -> dict[str, dict]:
    guests = {band: wlan[band]["guest"] for band in bands_with(wlan, "guest")}
    if not guests or not all({"access_duration", "bandwidth_limit"} <= guest.keys() for guest in guests.values()):
        raise ValueError("This Deco doesn't report guest time and speed limits.")
    return guests


@write_tool(idempotent=True)
async def deco_set_guest_limits(
    minutes: Annotated[
        Annotated[int, Field(ge=1)] | Literal["unlimited"] | None,
        Field(description="Turn guest Wi-Fi on for this long, or remove the time limit; omit to leave it as is"),
    ] = None,
    speed_mbps: Annotated[
        Annotated[int, Field(ge=1)] | Literal["unlimited"] | None,
        Field(description="Limit guest download and upload to this each, or remove the limit; omit to leave it as is"),
    ] = None,
    confirm: bool = False,
) -> dict:
    """Limit how long guest Wi-Fi stays on, how fast it is, or both. Setting minutes also turns guest Wi-Fi on. To
    switch it on or off without limits, use deco_set_wifi_network. Uses the app protocol. Without confirm=true this only
    previews."""
    if minutes is None and speed_mbps is None:
        raise ValueError("Set minutes, speed_mbps or both.")
    guests = guests_by_band(await app().call(WLAN_READ))
    if not confirm:
        return preview(
            "change the guest Wi-Fi limits",
            current={BANDS.get(band, band): guest_view(guest) for band, guest in guests.items()},
            minutes=minutes if minutes is not None else "unchanged",
            speed_mbps=speed_mbps if speed_mbps is not None else "unchanged",
        )
    requests = {band: guest_request(guest, minutes, speed_mbps) for band, guest in guests.items()}
    await app().call(WLAN_WRITE, {band: {"guest": request} for band, request in requests.items()})
    after = await reread_after_write(lambda: app().call(WLAN_READ))
    if after is None:
        return unverified(minutes=minutes, speed_mbps=speed_mbps)
    guests = guests_by_band(after)
    applied = all(guests.get(band, {}).get(key) == value for band, r in requests.items() for key, value in r.items())
    return {"applied": applied, "guest": {BANDS.get(band, band): guest_view(guest) for band, guest in guests.items()}}


def channel_view(band: dict) -> dict:
    view = {
        "width_mhz": band.get("bandwidth"),
        "configured_width_mhz": band.get("configured_bandwidth"),
        "auto_width": band.get("auto_bandwidth"),
        "channel": band.get("channel"),
        "auto_channel": band.get("auto_channel"),
        "channels_by_width": {str(o["bandwidth"]): o["support_channel"] for o in band.get("support_bandwidth", [])},
    }
    return {k: v for k, v in view.items() if v is not None}


def channel_request(band: dict, width: int | Literal["auto"], channel: int | Literal["auto"]) -> dict:
    options = {o["bandwidth"]: o["support_channel"] for o in band.get("support_bandwidth", [])}
    has_auto_width = band.get("auto_bandwidth") is not None
    if width == "auto":
        if not has_auto_width:
            raise ValueError(f"This band has no automatic width. Choose one of {sorted(options)} MHz.")
        if channel != "auto":
            raise ValueError("A fixed channel needs a fixed width.")
        return {"auto_bandwidth": True, "auto_channel": True}
    if width not in options:
        raise ValueError(f"This band doesn't support {width} MHz. Choose one of {sorted(options)} MHz.")
    if channel != "auto" and channel not in options[width]:
        raise ValueError(f"Channel {channel} isn't available at {width} MHz. Choose one of {options[width]}.")
    request = {"bandwidth": width, "auto_channel": channel == "auto"}
    if channel != "auto":
        request["channel"] = channel
    if has_auto_width:
        request["auto_bandwidth"] = False
    return request


def uses_radar_channels(band: str, width: int | Literal["auto"], channel: int | Literal["auto"]) -> bool:
    if not band.startswith("5GHz") or width == "auto":
        return False
    if channel == "auto":
        return width >= 160
    return channel in RADAR_CHANNELS or (width >= 160 and channel < RADAR_CHANNELS.start)


@read_tool()
async def deco_get_wifi_channels() -> dict:
    """Wi-Fi channel and channel width per band: the width in use, the configured width (the Deco can drop below it
    after detecting radar), whether each is automatic, and which channels each width allows. `last_change` is
    "switching" while a new setting is being applied. Uses the app protocol."""
    channels = await app().call(CHANNELS_READ)
    status = await app().call(CHANNELS_STATUS)
    bands = {label: channel_view(channels[key]) for label, key in CHANNEL_BANDS.items() if key in channels}
    return {"bands": bands, "last_change": status.get("status")}


@write_tool()
async def deco_set_wifi_channel(
    band: Literal[tuple(CHANNEL_BANDS)],
    width_mhz: Annotated[int | Literal["auto"], Field(description="A width from deco_get_wifi_channels")],
    channel: Annotated[int | Literal["auto"], Field(description="A channel that width allows")] = "auto",
    confirm: bool = False,
) -> dict:
    """Set the channel width and channel of a Wi-Fi band on every Deco. Wi-Fi drops for up to a minute. A narrower
    width is slower but steadier: 80 MHz instead of 160 MHz on 5 GHz helps when a Deco keeps losing its connection
    because of radar. Uses the app protocol. Without confirm=true this only previews."""
    current = (await app().call(CHANNELS_READ)).get(CHANNEL_BANDS[band])
    if current is None:
        raise ValueError(f"This Deco has no {band} band.")
    request = channel_request(current, width_mhz, channel)
    if not confirm:
        warnings = ["Wi-Fi drops for up to a minute, on every Deco."]
        if uses_radar_channels(band, width_mhz, channel):
            warnings.append("Shares frequencies with radar in most countries, which can cause outages of a minute.")
        action = f"set {band} to width {width_mhz} and channel {channel}"
        return preview(action, current=channel_view(current), warnings=warnings)
    result = await app().call(CHANNELS_WRITE, {CHANNEL_BANDS[band]: request})
    return {
        "started": True,
        "wait_seconds": result.get("countdown"),
        "next": "Wait, then check the result with deco_get_wifi_channels.",
    }
