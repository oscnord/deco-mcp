import asyncio
import json
import os
import re
import shutil

from ..registry import read_tool

PUBLIC_TARGETS = ["8.8.8.8", "1.1.1.1"]


async def run(*argv: str, timeout: float) -> str:
    process = await asyncio.create_subprocess_exec(
        *argv,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env={"PATH": os.environ.get("PATH", "")},
    )
    try:
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout)
    except TimeoutError:
        process.kill()
        await process.wait()
        return ""
    return stdout.decode(errors="replace")


async def first_hops(count: int) -> list[str]:
    if not shutil.which("traceroute"):
        return []
    out = await run("traceroute", "-n", "-q", "1", "-w", "1", "-m", str(count), PUBLIC_TARGETS[0], timeout=15)
    return re.findall(r"^\s*\d+\s+(\d+\.\d+\.\d+\.\d+)", out, re.MULTILINE)


async def ping(host: str, count: int = 20) -> dict:
    out = await run("ping", "-c", str(count), "-i", "0.2", "-q", host, timeout=30)
    loss = re.search(r"([\d.]+)% packet loss", out)
    rtt = re.search(r"= ([\d.]+)/([\d.]+)/([\d.]+)/", out)
    return {
        "host": host,
        "loss_pct": float(loss.group(1)) if loss else 100.0,
        "rtt_ms": dict(zip(("min", "avg", "max"), map(float, rtt.groups()))) if rtt else None,
    }


async def network_quality() -> dict:
    out = await run("networkQuality", "-s", "-c", timeout=90)
    try:
        result = json.loads(out)
    except json.JSONDecodeError:
        return {"error": "networkQuality produced no result"}
    return {
        "down_mbps": round(result.get("dl_throughput", 0) / 1e6, 1),
        "up_mbps": round(result.get("ul_throughput", 0) / 1e6, 1),
        "idle_latency_ms": round(result.get("base_rtt", 0), 1),
    }


@read_tool(open_world=True)
async def deco_diagnose_path(speed_test: bool = True) -> dict:
    """From the machine running this server: packet loss and latency to the first two hops (usually the Deco, then the
    ISP router) and to 8.8.8.8 / 1.1.1.1, plus Apple's networkQuality speed test on macOS (~20 s).

    Needs no Deco login, so it works even when the router doesn't answer. Requires ping (and traceroute for the hops)."""
    if not shutil.which("ping"):
        raise RuntimeError("deco_diagnose_path needs the ping command, which is not installed here.")
    hops = await first_hops(2)
    result: dict = {"ping": await asyncio.gather(*(ping(h) for h in [*hops, *PUBLIC_TARGETS]))}
    if speed_test and shutil.which("networkQuality"):
        result["speed"] = await network_quality()
    return result
