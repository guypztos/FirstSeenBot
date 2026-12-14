"""adapter_for picks the adapter class for each careers system (docs/DECISIONS.md, D34).

mypy already fails if a ``System`` member has no case; these tests check that each
case returns the right class.
"""

import httpx
import pytest

from firstseen.adapters import adapter_for
from firstseen.adapters.base import SourceAdapter
from firstseen.adapters.greenhouse import GreenhouseAdapter
from firstseen.adapters.lever import LeverAdapter
from firstseen.domain import System

EXPECTED: dict[System, type[SourceAdapter]] = {
    System.LEVER: LeverAdapter,
    System.LEVER_EU: LeverAdapter,
    System.GREENHOUSE: GreenhouseAdapter,
}


def test_the_table_covers_every_system() -> None:
    assert set(EXPECTED) == set(System)


@pytest.mark.anyio
@pytest.mark.parametrize("system", list(System))
async def test_adapter_for_returns_the_systems_adapter(system: System) -> None:
    async with httpx.AsyncClient() as client:  # no request is sent
        adapter = adapter_for(system, client, "FirstSeenBot-test/0")

    assert type(adapter) is EXPECTED[system]
