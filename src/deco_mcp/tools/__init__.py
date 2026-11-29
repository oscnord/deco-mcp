import base64
import binascii
from collections.abc import Awaitable, Callable
from typing import Any

from ..errors import DecoError


def preview(action: str, **details: Any) -> dict:
    return {
        "applied": False,
        "would": action,
        **details,
        "next": "Show this to the user, then call again with confirm=true.",
    }


async def reread_after_write(read: Callable[[], Awaitable[Any]]) -> Any | None:
    """The Deco can drop the connection right after applying a write, so a failed re-read doesn't mean it failed."""
    try:
        return await read()
    except DecoError:
        return None


def unverified(**details: Any) -> dict:
    return {
        "applied": True,
        "verified": False,
        **details,
        "note": "Sent, but the Deco could not be re-read to confirm.",
    }


def b64decode_text(value: str | None) -> str | None:
    if not value:
        return value
    try:
        return base64.b64decode(value, validate=True).decode()
    except (binascii.Error, UnicodeDecodeError):
        return value


def b64encode_text(value: str) -> str:
    return base64.b64encode(value.encode()).decode()


def normalize_mac(mac: str) -> str:
    return mac.strip().upper().replace(":", "-")
