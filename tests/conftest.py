"""Fixtures shared by every test module. pytest loads this file automatically."""

from collections.abc import AsyncIterator
from typing import NoReturn

import httpx
import pytest

from firstseen.main import create_app


class RealNetworkCallError(RuntimeError):
    """A test tried to reach the network. Tests use saved responses (CLAUDE.md)."""


@pytest.fixture(autouse=True)
def _no_real_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make httpx's real transports fail in every test (docs/DECISIONS.md, D7).

    autouse=True applies the fixture to every test without being asked for. Only the
    transports that open sockets are replaced; ``MockTransport`` and ``ASGITransport``
    are separate classes and keep working. Rejected: blocking ``socket`` itself, which
    would also block the localhost database the tests use from step 7. monkeypatch
    restores the originals after each test.
    """

    def refuse(*args: object, **kwargs: object) -> NoReturn:
        raise RealNetworkCallError("tests must not make real network calls")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", refuse)
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", refuse)


@pytest.fixture
def anyio_backend() -> str:
    """Run async tests on asyncio only.

    anyio's pytest plugin can also run each test on trio. The app runs on asyncio
    (uvicorn now, SQLAlchemy later), so that is the only event loop worth testing.
    """
    return "asyncio"


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    """An HTTP client wired straight to a fresh app instance.

    ASGITransport calls the app in-process: no socket is opened and no server runs.
    The code after ``yield`` is the teardown, so the client is closed after each test.
    """
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
