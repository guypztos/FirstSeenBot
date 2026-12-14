"""Core types shared by the adapters, the matching rules and storage.

Plain frozen dataclasses, not pydantic models: pydantic stays at the edge where
untrusted feed JSON comes in (docs/DECISIONS.md, D32), so the core shape does not
depend on any one feed's format.
"""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class System(StrEnum):
    """The careers system a company posts on. Picks the adapter and, for Lever, the host.

    A ``StrEnum`` member is also a real ``str``, so ``System("lever_eu")`` parses the
    value from ``sources.yaml`` and the member compares equal to that string.
    """

    LEVER = "lever"
    LEVER_EU = "lever_eu"
    GREENHOUSE = "greenhouse"


# frozen=True makes instances read-only after construction, like a Java record.
# slots=True stores fields in fixed slots instead of a per-instance dict: less memory,
# and assigning a misspelled attribute fails instead of silently adding one.
@dataclass(frozen=True, slots=True)
class Company:
    """A company the bot polls, as configured in ``sources.yaml``."""

    name: str
    system: System
    slug: str


@dataclass(frozen=True, slots=True)
class Posting:
    """One job posting, normalised across feeds.

    There is no ``requirement_lines`` field: which lines count as requirements depends
    on the profile's keywords, so the matching step computes them from
    ``description_text`` (docs/DECISIONS.md, D16).
    """

    external_id: str
    title: str
    # Several locations are joined with "; " into this one string (D31).
    location: str | None
    team: str | None
    commitment: str | None
    url: str
    created_at: datetime | None
    # Adapters remove emails and phone numbers before building a Posting (D11).
    description_text: str
