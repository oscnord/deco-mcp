import re
from typing import Literal

from ..connections import app
from ..registry import read_tool, write_tool
from . import preview, reread_after_write, unverified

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
    "vpn_client_servers": 0x4372,
    "vpn_server": 0x4360,
    "remote_management_cwmp": 0x4240,
    "wps": 0x4215,
    "fast_roaming": 0x4208,
    "beamforming": 0x421B,
}
SWITCH_WRITES = {"led": 0x401B, "upnp": 0x424B, "sip_alg": 0x421E, "fast_roaming": 0x4209, "beamforming": 0x421C}
SECRET_KEY = re.compile(r"pass|psk|secret|private|preshared|token|username|key|(^|_)pin($|_)", re.IGNORECASE)

Setting = Literal[tuple(SETTINGS)]
Switch = Literal[tuple(SWITCH_WRITES)]


def without_secrets(value):
    if isinstance(value, dict):
        return {k: without_secrets(v) for k, v in value.items() if not SECRET_KEY.search(k)}
    if isinstance(value, list):
        return [without_secrets(v) for v in value]
    return value


@read_tool()
async def deco_get_setting(setting: Setting) -> dict:
    """Read one of the Deco's app-only settings as the Deco reports it, with passwords, keys, usernames and PINs
    removed. Uses the app protocol.

    dhcp is the address pool, access_control the block/allow-list mode, wifi_schedule and eco_mode the scheduled
    Wi-Fi/power saving, auto_update the firmware auto-update window, vpn_client_servers the VPN servers the Deco can
    connect to, vpn_server the one it runs itself."""
    return without_secrets(await app().call(SETTINGS[setting]))


@write_tool(idempotent=True)
async def deco_set_switch(switch: Switch, enabled: bool, confirm: bool = False) -> dict:
    """Turn the Deco status LEDs, UPnP, SIP ALG, fast roaming (802.11r) or beamforming on or off. Turning UPnP off can
    break game consoles and video calls. Some older devices can't join Wi-Fi with fast roaming on. Turning beamforming
    off can also turn off OFDMA and MU-MIMO. Uses the app protocol. Without confirm=true this only previews."""
    current = (await app().call(SETTINGS[switch])).get("enable")
    if not confirm:
        return preview(f"turn {switch} {'on' if enabled else 'off'}", current=current)
    await app().call(SWITCH_WRITES[switch], {"enable": enabled})
    after = await reread_after_write(lambda: app().call(SETTINGS[switch]))
    if after is None:
        return unverified(switch=switch, enabled=enabled)
    return {"applied": after.get("enable") == enabled, switch: after.get("enable")}
