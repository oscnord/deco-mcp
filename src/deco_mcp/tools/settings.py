from typing import Literal

from . import app, preview, read_tool, write_tool

SETTINGS = {
    "dhcp": 0x4213,
    "upnp": 0x424A,
    "sip_alg": 0x421D,
    "led": 0x401A,
    "eco_mode": 0x43C0,
    "wifi_schedule": 0x43C2,
    "reboot_schedule": 0x42E0,
    "auto_update": 0x427E,
    "client_isolation": 0x4302,
    "access_control": 0x4401,
    "ddns": 0x40D0,
    "iptv": 0x4224,
    "ipv6_firewall": 0x4230,
    "static_routes": 0x4294,
    "vpn_client": 0x4370,
    "vpn_server": 0x4372,
    "remote_management_cwmp": 0x4240,
    "wps": 0x4215,
}
SWITCHES = {"led": (0x401A, 0x401B), "upnp": (0x424A, 0x424B), "sip_alg": (0x421D, 0x421E)}

Setting = Literal[
    "dhcp",
    "upnp",
    "sip_alg",
    "led",
    "eco_mode",
    "wifi_schedule",
    "reboot_schedule",
    "auto_update",
    "client_isolation",
    "access_control",
    "ddns",
    "iptv",
    "ipv6_firewall",
    "static_routes",
    "vpn_client",
    "vpn_server",
    "remote_management_cwmp",
    "wps",
]


def without_secrets(value):
    if isinstance(value, dict):
        return {k: without_secrets(v) for k, v in value.items() if "password" not in k.lower()}
    if isinstance(value, list):
        return [without_secrets(v) for v in value]
    return value


@read_tool
async def deco_get_setting(setting: Setting) -> dict:
    """Read one of the Deco's app-only settings as the Deco reports it (passwords removed). Uses the app protocol.

    dhcp is the address pool, access_control the block/allow-list mode, wifi_schedule and eco_mode the scheduled
    Wi-Fi/power saving, auto_update the firmware auto-update window."""
    return without_secrets(await app().call(SETTINGS[setting]))


@write_tool()
async def deco_set_switch(switch: Literal["led", "upnp", "sip_alg"], enabled: bool, confirm: bool = False) -> dict:
    """Turn the Deco status LEDs, UPnP or SIP ALG on or off. Turning UPnP off can break game consoles and video calls.
    Without confirm=true this only previews."""
    read_op, write_op = SWITCHES[switch]
    current = (await app().call(read_op)).get("enable")
    if not confirm:
        return preview(f"turn {switch} {'on' if enabled else 'off'}", current=current)
    await app().call(write_op, {"enable": enabled})
    now = (await app().call(read_op)).get("enable")
    return {"applied": now == enabled, switch: now}
