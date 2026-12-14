"""Adapter for the Lever Postings API (documented public feed, global and EU hosts).

API: ``GET https://api.lever.co/v0/postings/{slug}?mode=json`` returns a JSON array
with every published posting. EU accounts use ``api.eu.lever.co``. The adapter fetches
the full board and leaves filtering to the matching step (SPEC.md, "Source adapters").
"""

from datetime import UTC, datetime
from typing import Final

import httpx
from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from firstseen.adapters.base import FetchError
from firstseen.adapters.text import clean_text, html_to_text
from firstseen.domain import Company, Posting, System

_HOSTS: Final = {
    System.LEVER: "https://api.lever.co",
    System.LEVER_EU: "https://api.eu.lever.co",
}


# The models below describe only the fields the adapter reads. pydantic ignores any
# other field by default, so Lever adding a field does not break the fetch. A missing
# required field, or a wrong type, fails validation of the whole response (D32).
class _Categories(BaseModel):
    commitment: str | None = None
    location: str | None = None
    team: str | None = None
    # Field(alias=...) maps Lever's camelCase JSON name to a snake_case attribute.
    # default_factory, not a bare [] default: the idiomatic way to give each instance
    # its own new list.
    all_locations: list[str] = Field(default_factory=list, alias="allLocations")


class _ListSection(BaseModel):
    text: str  # the heading, for example "All you need is:"
    content: str  # HTML only: Lever has no plain-text version of the lists


class _LeverPosting(BaseModel):
    id: str
    text: str  # the title
    categories: _Categories
    hosted_url: str = Field(alias="hostedUrl")
    created_at: int | None = Field(default=None, alias="createdAt")  # ms since 1970, UTC
    description_plain: str = Field(default="", alias="descriptionPlain")
    lists: list[_ListSection] = Field(default_factory=list)
    additional_plain: str = Field(default="", alias="additionalPlain")


# A TypeAdapter validates a type that is not itself a model, here a bare JSON array.
# Built once at import time, because building it compiles the validator.
_FEED: Final = TypeAdapter(list[_LeverPosting])


class LeverAdapter:
    """Fetches one company's postings from Lever's public Postings API.

    Satisfies ``SourceAdapter`` structurally; it does not inherit from it.
    """

    def __init__(self, client: httpx.AsyncClient, user_agent: str) -> None:
        """Keep the shared HTTP client and the User-Agent to send.

        The client is injected (D7): tests pass one backed by ``httpx.MockTransport``,
        and production shares one client, with its timeouts, across all adapters.
        """
        self._client = client
        self._user_agent = user_agent

    async def fetch_postings(self, company: Company) -> list[Posting]:
        """Return every posting on the company's Lever board, or raise ``FetchError``."""
        host = _HOSTS.get(company.system)
        if host is None:
            # A wiring bug, not a feed failure, so it is not a FetchError.
            raise ValueError(f"LeverAdapter cannot fetch a {company.system} company")

        try:
            response = await self._client.get(
                f"{host}/v0/postings/{company.slug}",
                params={"mode": "json"},
                headers={"User-Agent": self._user_agent},
            )
        except httpx.HTTPError as exc:  # connection refused, DNS failure, timeout
            # "raise ... from exc" keeps the original error as __cause__, like
            # passing the cause to a Java exception's constructor.
            raise FetchError(f"{company.slug}: request failed: {exc!r}") from exc

        # httpx does not follow redirects by default, so a 3xx also ends up here.
        if response.status_code != 200:
            raise FetchError(f"{company.slug}: HTTP {response.status_code}")

        try:
            # validate_json parses and validates in one pass, so invalid JSON and a
            # wrong shape both arrive as ValidationError.
            raw_postings = _FEED.validate_json(response.content)
        except ValidationError as exc:
            # include_input=False keeps the employer's text out of the error message.
            first = exc.errors(include_input=False)[0]
            raise FetchError(
                f"{company.slug}: unexpected response: {exc.error_count()} error(s), "
                f"first {first['type']} at {first['loc']}"
            ) from exc

        return [_to_posting(raw) for raw in raw_postings]


def _to_posting(raw: _LeverPosting) -> Posting:
    categories = raw.categories
    # allLocations lists every location; categories.location is the primary one (D31).
    locations = categories.all_locations or ([categories.location] if categories.location else [])
    created_at = (
        datetime.fromtimestamp(raw.created_at / 1000, tz=UTC)
        if raw.created_at is not None
        else None
    )
    return Posting(
        external_id=raw.id,
        title=raw.text.strip(),
        location="; ".join(locations) or None,
        team=categories.team,
        commitment=categories.commitment,
        # hostedUrl is the employer's own posting page, the link an alert shows.
        url=raw.hosted_url,
        created_at=created_at,
        description_text=_description_text(raw),
    )


def _description_text(raw: _LeverPosting) -> str:
    """Join the description, each list (heading, then one line per item) and the footer.

    Requirements usually sit in the lists, so leaving them out would hide them from
    matching. Sections are separated by a blank line.
    """
    sections = [clean_text(raw.description_plain)]
    for section in raw.lists:
        heading = clean_text(section.text)
        body = html_to_text(section.content)
        sections.append(f"{heading}\n{body}" if heading and body else heading or body)
    sections.append(clean_text(raw.additional_plain))
    return "\n\n".join(section for section in sections if section)
