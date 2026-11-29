import functools
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager

import httpx2
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from . import config, tools
from .tools import REGISTRY, ToolSpec, clients, diagnostics, mesh, nat, network, security, settings, system, wifi  # noqa: F401
from .web import DecoError

INSTRUCTIONS = """Manage a TP-Link Deco mesh network. For "why is the internet slow/down": deco_get_network, then
deco_diagnose_path, then deco_list_clients to find bandwidth hogs. Write tools only exist when the server runs with
DECO_ALLOW_WRITES=1, and they preview unless called with confirm=true; show the preview to the user before confirming."""


@asynccontextmanager
async def lifespan(_: MCPServer) -> AsyncIterator[None]:
    try:
        yield
    finally:
        await tools.close()


def surface_errors(fn: Callable) -> Callable:
    @functools.wraps(fn)
    async def wrapper(*args, **kwargs):
        try:
            return await fn(*args, **kwargs)
        except (DecoError, RuntimeError, ValueError) as error:
            raise ToolError(str(error)) from error
        except httpx2.HTTPError as error:
            raise ToolError(f"Could not reach the Deco at {config.host()}: {error}") from error

    return wrapper


def annotations(spec: ToolSpec) -> ToolAnnotations:
    return ToolAnnotations(
        readOnlyHint=not spec.write,
        destructiveHint=spec.destructive,
        idempotentHint=not spec.write,
        openWorldHint=False,
    )


def build(allow_writes: bool) -> MCPServer:
    server = MCPServer("deco", instructions=INSTRUCTIONS, lifespan=lifespan)
    for spec in REGISTRY:
        if spec.write and not allow_writes:
            continue
        server.add_tool(surface_errors(spec.fn), annotations=annotations(spec))
    return server


def main() -> None:
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    build(config.allow_writes()).run()
