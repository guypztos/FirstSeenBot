"""The request and parsing steps every adapter shares, each turning failure into ``FetchError``.

Plain functions that each adapter calls, rather than a base class with a template
method: an adapter reads top to bottom, and a new system with a different flow (a POST,
or pagination) is not forced into the base class's order of steps (D33).

The module is ``firstseen.adapters.http``. Imports in Python 3 are absolute, so
``import http`` anywhere still finds the standard library's module, not this one.
"""

from collections.abc import Mapping

import httpx
from pydantic import TypeAdapter, ValidationError

from firstseen.adapters.base import FetchError


# The bare "*" makes every parameter after it keyword-only, so a call must name them:
# get_feed(client, url, params=..., user_agent=..., slug=...). Two str arguments in the
# wrong order cannot slip through.
async def get_feed(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: Mapping[str, str],
    user_agent: str,
    slug: str,
) -> bytes:
    """GET one feed and return the body of a 200 response, or raise ``FetchError``.

    ``slug`` only labels the error message, so the poll log shows which company failed.
    """
    try:
        response = await client.get(url, params=params, headers={"User-Agent": user_agent})
    except httpx.HTTPError as exc:  # connection refused, DNS failure, timeout
        # "raise ... from exc" keeps the original error as __cause__, like passing the
        # cause to a Java exception's constructor.
        raise FetchError(f"{slug}: request failed: {exc!r}") from exc

    # httpx does not follow redirects by default, so a 3xx also ends up here.
    if response.status_code != 200:
        raise FetchError(f"{slug}: HTTP {response.status_code}")
    return response.content


# "[T]" declares a type parameter (Python 3.12 syntax), like Java's
# "<T> T validateFeed(TypeAdapter<T> feed, ...)": the result has whatever type the
# TypeAdapter describes, and mypy checks it at each call.
def validate_feed[T](feed: TypeAdapter[T], content: bytes, *, slug: str) -> T:
    """Parse and validate a feed body in one pass, or raise ``FetchError`` (D32).

    Invalid JSON and a wrong shape both arrive as ``ValidationError``.
    """
    try:
        return feed.validate_json(content)
    except ValidationError as exc:
        # include_input=False keeps the employer's text out of the error message.
        first = exc.errors(include_input=False)[0]
        raise FetchError(
            f"{slug}: unexpected response: {exc.error_count()} error(s), "
            f"first {first['type']} at {first['loc']}"
        ) from exc
