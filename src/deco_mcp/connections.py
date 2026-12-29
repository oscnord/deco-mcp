import functools

from . import config
from .app import DecoAppClient
from .web import DecoWebClient


@functools.cache
def web() -> DecoWebClient:
    return DecoWebClient(config.host(), config.password(), config.web_tls())


@functools.cache
def app() -> DecoAppClient:
    return DecoAppClient(config.hostname(), *config.tplink_credentials())


async def close() -> None:
    try:
        if web.cache_info().currsize:
            await web().close()
    finally:
        if app.cache_info().currsize:
            await app().close()
