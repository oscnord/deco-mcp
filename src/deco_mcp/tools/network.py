from . import DEFAULT_DEVICE, read_tool, web


@read_tool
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
    wan_info = wan.get("wan", {}).get("ip_info", {})
    return {
        "internet": {
            "ipv4": internet.get("ipv4", {}).get("inet_status"),
            "ipv6": internet.get("ipv6", {}).get("inet_status"),
            "link": internet.get("link_status"),
        },
        "wan": {
            "connection": wan.get("wan", {}).get("dial_type"),
            "ip": wan_info.get("ip"),
            "mask": wan_info.get("mask"),
            "gateway": wan_info.get("gateway"),
            "dns": [d for d in (wan_info.get("dns1"), wan_info.get("dns2")) if d and d != "0.0.0.0"],
        },
        "lan": {**lan.get("lan_ip", {}), "dns_servers": lan.get("dns_server_ip")},
        "ipv6_enabled": ipv6.get("enable_ipv6"),
        "mode": mode.get("sysmode"),
        "region": mode.get("region", {}).get("device"),
        "cpu_pct": round(load.get("cpu_usage", 0) * 100),
        "memory_pct": round(load.get("mem_usage", 0) * 100),
    }
