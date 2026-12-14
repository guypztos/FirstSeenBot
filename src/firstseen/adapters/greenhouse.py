"""Adapter for the Greenhouse Job Board API (documented public feed).

API: ``GET https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true`` returns
``{"jobs": [...], "meta": {"total": n}}`` with every published job on the board.
``content=true`` adds each job's description. The adapter fetches the full board and
leaves filtering to the matching step (SPEC.md, "Source adapters").
"""

import html
from datetime import UTC
from typing import Final

import httpx
from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter

from firstseen.adapters.base import FetchError
from firstseen.adapters.http import get_feed, validate_feed
from firstseen.adapters.text import html_to_text, redact_contacts
from firstseen.domain import Company, Posting, System

_BOARDS_API: Final = "https://boards-api.greenhouse.io/v1/boards"


# As in lever.py, the models describe only the fields the adapter reads, and any other
# field is ignored (D32).
class _Named(BaseModel):
    """A location, office or department. Only its name is read."""

    name: str | None = None


class _GreenhouseJob(BaseModel):
    id: int
    title: str
    absolute_url: str  # the job's page on the employer's board, the link an alert shows
    # Always sent when content=true is requested. A missing one means the request or the
    # API changed, and a failed fetch is better than silently storing empty descriptions.
    content: str
    location: _Named | None = None
    offices: list[_Named] = Field(default_factory=list)
    departments: list[_Named] = Field(default_factory=list)
    # AwareDatetime rejects a timestamp without a UTC offset instead of guessing one.
    first_published: AwareDatetime | None = None


class _Meta(BaseModel):
    total: int


class _Board(BaseModel):
    jobs: list[_GreenhouseJob]
    meta: _Meta


_FEED: Final = TypeAdapter(_Board)


class GreenhouseAdapter:
    """Fetches one company's jobs from Greenhouse's public Job Board API.

    Satisfies ``SourceAdapter`` structurally; it does not inherit from it.
    """

    def __init__(self, client: httpx.AsyncClient, user_agent: str) -> None:
        """Keep the shared HTTP client and the User-Agent to send (D7)."""
        self._client = client
        self._user_agent = user_agent

    async def fetch_postings(self, company: Company) -> list[Posting]:
        """Return every job on the company's Greenhouse board, or raise ``FetchError``."""
        if company.system != System.GREENHOUSE:
            # A wiring bug, not a feed failure, so it is not a FetchError.
            raise ValueError(f"GreenhouseAdapter cannot fetch a {company.system} company")

        content = await get_feed(
            self._client,
            f"{_BOARDS_API}/{company.slug}/jobs",
            params={"content": "true"},
            user_agent=self._user_agent,
            slug=company.slug,
        )
        board = validate_feed(_FEED, content, slug=company.slug)
        # A short list would look like closed jobs to the poll, so a board whose own
        # count disagrees is treated as a failed fetch (D35).
        if board.meta.total != len(board.jobs):
            raise FetchError(
                f"{company.slug}: meta.total is {board.meta.total} "
                f"but {len(board.jobs)} jobs arrived"
            )
        return [_to_posting(raw) for raw in board.jobs]


def _to_posting(raw: _GreenhouseJob) -> Posting:
    """Map one job to ``Posting`` (D33)."""
    # location.name is the text the job page shows and may already list several places;
    # the offices are the fallback when it is empty.
    location = _joined_names([raw.location] if raw.location else []) or _joined_names(raw.offices)
    return Posting(
        external_id=str(raw.id),
        title=raw.title.strip(),
        location=location,
        team=_joined_names(raw.departments),
        # The Job Board API has no employment-type field, so on Greenhouse a student
        # role is found by its title only.
        commitment=None,
        url=raw.absolute_url,
        # first_published, never updated_at: an edit to an old job must not make it look
        # new. astimezone(UTC) turns "-05:00" local time into the same instant in UTC.
        created_at=raw.first_published.astimezone(UTC) if raw.first_published else None,
        description_text=redact_contacts(html_to_text(_unescape_once(raw.content))),
    )


def _unescape_once(content: str) -> str:
    """Turn Greenhouse's escaped ``content`` (``&lt;p&gt;``) back into HTML (``<p>``).

    Exactly once: the HTML's own entities (``&amp;`` in "R&amp;D") are then decoded by
    ``html_to_text``. Decoding both layers here would turn the text "&lt;b&gt;" into a
    real tag.
    """
    return html.unescape(content)


def _joined_names(items: list[_Named]) -> str | None:
    """Join the non-empty names with "; " (D31), or return None when there are none."""
    names = [item.name.strip() for item in items if item.name and item.name.strip()]
    return "; ".join(names) or None
