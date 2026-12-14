"""Source adapters: one class per careers system, all with the same interface."""

from typing import assert_never

import httpx

from firstseen.adapters.base import SourceAdapter
from firstseen.adapters.greenhouse import GreenhouseAdapter
from firstseen.adapters.lever import LeverAdapter
from firstseen.domain import System


def adapter_for(system: System, client: httpx.AsyncClient, user_agent: str) -> SourceAdapter:
    """Return the adapter that fetches boards on ``system`` (D34).

    ``match`` is Python's switch statement. After the cases, mypy narrows ``system`` to
    the members not handled yet; ``assert_never`` only accepts a value of type
    ``Never``, so adding a ``System`` member without an adapter fails the type check
    before any test runs. Rejected: a dict from system to class, which mypy cannot
    check for missing keys.
    """
    match system:
        case System.LEVER | System.LEVER_EU:
            return LeverAdapter(client, user_agent)
        case System.GREENHOUSE:
            return GreenhouseAdapter(client, user_agent)
        case _:
            assert_never(system)
