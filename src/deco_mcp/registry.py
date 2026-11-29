from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    fn: Callable
    write: bool
    destructive: bool = False
    idempotent: bool = True
    open_world: bool = False


REGISTRY: list[ToolSpec] = []


def read_tool(*, open_world: bool = False) -> Callable[[Callable], Callable]:
    def register(fn: Callable) -> Callable:
        REGISTRY.append(ToolSpec(fn, write=False, open_world=open_world))
        return fn

    return register


def write_tool(*, destructive: bool = False, idempotent: bool = False) -> Callable[[Callable], Callable]:
    def register(fn: Callable) -> Callable:
        REGISTRY.append(ToolSpec(fn, write=True, destructive=destructive, idempotent=idempotent))
        return fn

    return register
