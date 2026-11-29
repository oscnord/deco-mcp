import re
from datetime import UTC, datetime
from typing import Literal

from ..connections import web
from ..registry import read_tool, write_tool
from . import preview
from .mesh import device_list, unit_name

LOG_LEVELS = {"alert": 1, "critical": 2, "error": 3, "warning": 4, "notice": 5, "info": 6, "debug": 7, "all": 8}
LogLevel = Literal[tuple(LOG_LEVELS)]
MESH_AUTH_NOISE = re.compile(r"tpap|noc|rootCA|user proof|dev_proof|stok", re.IGNORECASE)
LOG_FORM = "admin/log_export?form=feedback_log"
LOG_PAGE = 100
MAX_LOG_PAGES = 10


@read_tool()
async def deco_get_system_log(
    level: LogLevel = "warning",
    lines: int = 50,
    search: str | None = None,
) -> list[str]:
    """Most recent system log lines at or above `level`, newest last, optionally filtered by a case-insensitive `search`.

    The Deco's internal mesh-authentication chatter (which carries session tokens) is left out."""
    deco = web()
    await deco.call(LOG_FORM, "build", {"level": LOG_LEVELS[level]})
    first = await deco.call(LOG_FORM, "read", {"index": 0, "limit": LOG_PAGE})
    index = first.get("totalNum", 1) - 1
    kept: list[str] = []
    for _ in range(MAX_LOG_PAGES):
        if index < 0 or len(kept) >= lines:
            break
        page = first if index == 0 else await deco.call(LOG_FORM, "read", {"index": index, "limit": LOG_PAGE})
        kept = relevant_lines(page.get("logList", []), search) + kept
        index -= 1
    return kept[-lines:]


def relevant_lines(entries: list[dict], search: str | None) -> list[str]:
    lines = [e.get("content", "").strip() for e in entries]
    lines = [line for line in lines if line and not MESH_AUTH_NOISE.search(line)]
    return [line for line in lines if search.lower() in line.lower()] if search else lines


@read_tool()
async def deco_check_firmware() -> dict:
    """Installed firmware per Deco unit, whether an update is available, and the state of any running download/upgrade."""
    units = await device_list()
    status = await web().call("admin/cloud?form=firmware_status")
    return {
        "units": [
            {
                "name": unit_name(u),
                "installed": u.get("software_ver"),
                "available": u.get("new_version") or None,
                "update_available": bool(u.get("need_to_upgrade")),
            }
            for u in units
        ],
        "upgrade_status": status.get("status"),
        "download_progress": status.get("download_progress"),
    }


@read_tool()
async def deco_get_speedtest() -> dict:
    """Result of the Deco's own internet speed test (run between the router and the internet, so Wi-Fi doesn't affect it)."""
    result = await web().call("admin/device?form=speedtest")
    tested = result.get("last_speed_test_time")
    return {
        "status": result.get("status"),
        "down_mbps": round(result.get("down_speed", 0) / 1000, 1),
        "up_mbps": round(result.get("up_speed", 0) / 1000, 1),
        "ping_ms": result.get("ping_time"),
        "jitter_ms": result.get("ping_jitter"),
        "tested_at": datetime.fromtimestamp(tested, UTC).isoformat() if tested else None,
    }


@write_tool()
async def deco_run_speedtest(confirm: bool = False) -> dict:
    """Start the Deco's own speed test. It saturates the internet line for about a minute, slowing everyone down; read
    the result with deco_get_speedtest. Without confirm=true this only previews."""
    if not confirm:
        return preview("run the Deco speed test (saturates the internet line for about a minute)")
    await web().call("admin/device?form=speedtest", "write")
    return {"started": True, "next": "Wait about a minute, then call deco_get_speedtest."}


@read_tool()
async def deco_get_time_settings() -> dict:
    """The Deco's clock, time zone and daylight-saving state. Wrong time breaks schedules and parental controls."""
    return await web().call("admin/device?form=timesetting")
