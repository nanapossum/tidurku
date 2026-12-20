from collections.abc import AsyncIterator

from .client import HealthifyClient, TeduhClient


async def get_healthify_client() -> AsyncIterator[HealthifyClient]:
    client = HealthifyClient()
    try:
        yield client
    finally:
        await client.aclose()


async def get_teduh_client() -> AsyncIterator[TeduhClient]:
    client = TeduhClient()
    try:
        yield client
    finally:
        await client.aclose()
