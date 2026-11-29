import base64
import binascii
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from .. import config
from ..app import DecoAppClient
from ..web import DecoWebClient

DEFAULT_DEVICE = {"device_mac": "default"}


@dataclass(frozen=True)
class ToolSpec:
    fn: Callable
    write: bool
    destructive: bool


REGISTRY: list[ToolSpec] = []


def read_tool(fn: Callable) -> Callable:
    REGISTRY.append(ToolSpec(fn, write=False, destructive=False))
    return fn


def write_tool(*, destructive: bool = False) -> Callable[[Callable], Callable]:
    def register(fn: Callable) -> Callable:
        REGISTRY.append(ToolSpec(fn, write=True, destructive=destructive))
        return fn

    return register


_web: DecoWebClient | None = None


def web() -> DecoWebClient:
    global _web
    if _web is None:
        _web = DecoWebClient(config.host(), config.password())
    return _web


_app: DecoAppClient | None = None


def app() -> DecoAppClient:
    global _app
    if _app is None:
        _app = DecoAppClient(urlparse(config.host()).hostname or config.host(), *config.tplink_credentials())
    return _app


async def close() -> None:
    for client in (_web, _app):
        if client is not None:
            await client.close()


def preview(action: str, **details: Any) -> dict:
    return {"applied": False, "would": action, **details, "next": "Call again with confirm=true to apply."}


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
