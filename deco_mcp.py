import os
import re
import shutil
import subprocess
from contextlib import contextmanager

from mcp.server.mcpserver import MCPServer
from mcp.types import ToolAnnotations
from tplinkrouterc6u import TPLinkDecoClient

HOST = os.environ.get("DECO_HOST", "https://192.168.68.1")
KEYCHAIN_SERVICE = os.environ.get("DECO_KEYCHAIN_SERVICE", "deco-mcp")

mcp = MCPServer("deco")
READ_ONLY = ToolAnnotations(readOnlyHint=True)


def password() -> str:
    if env := os.environ.get("DECO_PASSWORD"):
        return env
    if shutil.which("security"):
        result = subprocess.run(
            ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-w"],
            check=False,
            capture_output=True,
            text=True,
        )
        if stored := result.stdout.rstrip("\n"):
            return stored
    raise RuntimeError(
        "No Deco password found (or it is empty). Set DECO_PASSWORD, or on macOS store it "
        "in the Keychain from a regular terminal: "
        f"security add-generic-password -s {KEYCHAIN_SERVICE} -a admin -w"
    )


@contextmanager
def deco():
    router = TPLinkDecoClient(HOST, password(), verify_ssl=False)
    router.authorize()
    try:
        yield router
    finally:
        router.logout()


def node_summary(node) -> dict:
    fields = {
        "name": node.name,
        "model": node.model,
        "role": node.role,
        "ip": node.ipaddr,
        "status": node.status,
        "internet": node.internet_status,
        "uplink": node.connect_type,
        "backhaul_signal_2g_dbm": node.signal_2g,
        "backhaul_signal_5g_dbm": node.signal_5g,
        "clients": node.client_num,
        "firmware": node.firmware_version,
    }
    return {key: value for key, value in fields.items() if value is not None}


def device_summary(device) -> dict:
    return {
        "name": device.hostname,
        "ip": device.ipaddr,
        "mac": device.macaddr,
        "connection": device.type.name if device.type else None,
        "down_bytes_per_s": device.down_speed or 0,
        "up_bytes_per_s": device.up_speed or 0,
    }


def ping(host: str, count: int = 20) -> dict:
    out = subprocess.run(
        ["ping", "-c", str(count), "-i", "0.2", "-q", host],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    loss = re.search(r"([\d.]+)% packet loss", out)
    rtt = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/", out)
    return {
        "host": host,
        "loss_pct": float(loss.group(1)) if loss else 100.0,
        "rtt_ms": dict(zip(("min", "avg", "max"), map(float, rtt.groups())))
        if rtt
        else None,
    }


def first_hops(count: int) -> list[str]:
    if not shutil.which("traceroute"):
        return []
    out = subprocess.run(
        ["traceroute", "-n", "-q", "1", "-w", "1", "-m", str(count), "8.8.8.8"],
        check=False,
        capture_output=True,
        text=True,
    ).stdout
    return re.findall(r"^\s*\d+\s+(\d+\.\d+\.\d+\.\d+)", out, re.MULTILINE)


def network_quality() -> dict:
    out = subprocess.run(
        ["networkQuality", "-s"], check=False, capture_output=True, text=True
    ).stdout
    fields = {
        "downlink": r"Downlink capacity: ([\d.]+ \w+)",
        "uplink": r"Uplink capacity: ([\d.]+ \w+)",
        "idle_latency": r"Idle Latency: ([\d.]+ \w+)",
    }
    return {
        key: (m.group(1) if (m := re.search(rx, out)) else None)
        for key, rx in fields.items()
    }


@mcp.tool(annotations=READ_ONLY)
def deco_status() -> dict:
    """Internet/WAN state of the Deco mesh and each Deco unit (role, backhaul signal, client count)."""
    with deco() as router:
        status = router.get_status()
        nodes = router.get_mesh_nodes()
    return {
        "wan_ip": status.wan_ipv4_addr,
        "wan_gateway": status.wan_ipv4_gateway,
        "clients_total": status.clients_total,
        "cpu_usage": status.cpu_usage,
        "mem_usage": status.mem_usage,
        "nodes": [node_summary(n) for n in nodes],
    }


@mcp.tool(annotations=READ_ONLY)
def deco_clients() -> list[dict]:
    """Connected clients with live download/upload rates, busiest first. Use to find what is hogging the network."""
    with deco() as router:
        devices = router.get_status().devices
    clients = [device_summary(d) for d in devices]
    return sorted(
        clients, key=lambda c: c["down_bytes_per_s"] + c["up_bytes_per_s"], reverse=True
    )


@mcp.tool(annotations=READ_ONLY)
def net_diagnose(speed_test: bool = True) -> dict:
    """Ping the first two hops from this Mac (e.g. Deco, then the ISP router), 8.8.8.8 and 1.1.1.1, and optionally run Apple's networkQuality speed test (~20 s, macOS only). Works without the Deco login."""
    hops = first_hops(2) + ["8.8.8.8", "1.1.1.1"]
    result = {"ping": [ping(h) for h in hops]}
    if speed_test and shutil.which("networkQuality"):
        result["speed"] = network_quality()
    return result


def main():
    mcp.run()


if __name__ == "__main__":
    main()
