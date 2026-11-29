from ..connections import web
from ..registry import read_tool
from ..web import DEFAULT_DEVICE


def internet_view(internet: dict) -> dict:
    return {
        "ipv4": internet.get("ipv4", {}).get("inet_status"),
        "ipv6": internet.get("ipv6", {}).get("inet_status"),
        "link": internet.get("link_status"),
    }


def wan_view(wan: dict) -> dict:
    info = wan.get("wan", {}).get("ip_info", {})
    return {
        "connection": wan.get("wan", {}).get("dial_type"),
        "ip": info.get("ip"),
        "mask": info.get("mask"),
        "gateway": info.get("gateway"),
        "dns": [d for d in (info.get("dns1"), info.get("dns2")) if d and d != "0.0.0.0"],
    }


@read_tool()
async def deco_get_network() -> dict:
    """Internet connection state, WAN and LAN addressing, IPv6, operating mode and the main Deco's CPU/memory load.

    Start here when the internet is down or slow, before looking at clients."""
    deco = web()
    internet = await deco.call("admin/network?form=internet")
    wan = await deco.call("admin/network?form=wan_ipv4")
    lan = await deco.call("admin/network?form=lan_ip", params=DEFAULT_DEVICE)
    ipv6 = await deco.call("admin/network?form=ipv6", params=DEFAULT_DEVICE)
    mode = await deco.call("admin/device?form=mode")
    load = await deco.call("admin/network?form=performance")
    return {
        "internet": internet_view(internet),
        "wan": wan_view(wan),
        "lan": {**lan.get("lan_ip", {}), "dns_servers": lan.get("dns_server_ip")},
        "ipv6_enabled": ipv6.get("enable_ipv6"),
        "mode": mode.get("sysmode"),
        "region": mode.get("region", {}).get("device"),
        "cpu_pct": round(load.get("cpu_usage", 0) * 100),
        "memory_pct": round(load.get("mem_usage", 0) * 100),
    }
