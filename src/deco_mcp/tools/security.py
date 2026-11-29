from ..connections import app
from ..registry import read_tool
from . import b64decode_text

SECURITY_INFO, SECURITY_V2, SECURITY_HISTORY = 0x403B, 0x4267, 0x403D
PARENTAL_OWNERS = 0x4270
QOS_MODE, QOS_BANDWIDTH = 0x4036, 0x4219


@read_tool()
async def deco_get_security() -> dict:
    """HomeShield: which protections are on (malicious sites, infected devices, intrusion prevention, IoT protection)
    and recent security events. Uses the app protocol."""
    info = await app().call(SECURITY_INFO)
    v2 = await app().call(SECURITY_V2)
    history = await app().call(SECURITY_HISTORY)
    return {
        "modules": info.get("modules_status"),
        "protections": v2,
        "protected_days": info.get("protected_days"),
        "recent_events": history.get("history_list", [])[:20],
    }


@read_tool()
async def deco_get_parental_controls() -> dict:
    """Parental-control profiles (owners) with their devices, filters and time limits. Uses the app protocol."""
    data = await app().call(PARENTAL_OWNERS)
    owners = [{**owner, "name": b64decode_text(owner.get("name"))} for owner in data.get("owner_list", [])]
    return {"profiles": owners, "max_profiles": data.get("owner_max_count")}


@read_tool()
async def deco_get_qos() -> dict:
    """QoS: prioritisation mode and the internet bandwidth limits it shares out (kbit/s). Uses the app protocol."""
    mode = await app().call(QOS_MODE)
    bandwidth = await app().call(QOS_BANDWIDTH)
    return {
        "mode": mode.get("qos_mode"),
        "priorities": mode.get("custom_detail"),
        "bandwidth_set": bandwidth.get("enable"),
        "down_kbps": bandwidth.get("downstream_bandwidth"),
        "up_kbps": bandwidth.get("upstream_bandwidth"),
    }
