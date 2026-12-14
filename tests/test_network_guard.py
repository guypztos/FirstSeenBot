"""The autouse guard in conftest.py stops any real HTTP request."""

import httpx
import pytest

# ".invalid" is reserved and never resolves, so even if the guard were broken this
# test would fail with a ConnectError instead of reaching a real server.
UNREACHABLE = "http://guard-check.invalid/"
GUARD_MESSAGE = "must not make real network calls"


@pytest.mark.anyio
async def test_async_client_cannot_reach_the_network() -> None:
    async with httpx.AsyncClient() as client:
        with pytest.raises(RuntimeError, match=GUARD_MESSAGE):
            await client.get(UNREACHABLE)


def test_sync_client_cannot_reach_the_network() -> None:
    with httpx.Client() as client, pytest.raises(RuntimeError, match=GUARD_MESSAGE):
        client.get(UNREACHABLE)
