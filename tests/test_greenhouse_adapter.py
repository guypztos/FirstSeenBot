"""GreenhouseAdapter against the saved NICE response (tests/fixtures/README.md).

Every request goes to an ``httpx.MockTransport``, as in the Lever tests (D6).
"""

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from firstseen.adapters.base import FetchError
from firstseen.adapters.greenhouse import GreenhouseAdapter
from firstseen.domain import Company, Posting, System

pytestmark = pytest.mark.anyio

FIXTURE = Path(__file__).parent / "fixtures" / "greenhouse_nice.json"
NICE = Company(name="NICE", system=System.GREENHOUSE, slug="nice")
USER_AGENT = "FirstSeenBot-test/0 (+https://example.invalid)"

Handler = Callable[[httpx.Request], httpx.Response]


def _serve_fixture(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=FIXTURE.read_bytes())


def _minimal_job(**overrides: object) -> dict[str, object]:
    """The smallest job the adapter accepts: only the required fields."""
    job: dict[str, object] = {
        "id": 1001,
        "title": "Minimal Student",
        "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/1001",
        "content": "",
    }
    job.update(overrides)
    return job


def _board(*jobs: dict[str, object], total: int | None = None) -> dict[str, object]:
    """A board response; ``total`` defaults to the number of jobs, as Greenhouse sends it."""
    return {"jobs": list(jobs), "meta": {"total": len(jobs) if total is None else total}}


def _escaped(markup: str) -> str:
    """Escape HTML the way Greenhouse sends ``content``: ``<p>`` arrives as ``&lt;p&gt;``."""
    return html.escape(markup, quote=False)


async def _fetch(handler: Handler, company: Company = NICE) -> list[Posting]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await GreenhouseAdapter(client, USER_AGENT).fetch_postings(company)


async def _fetch_one(job: dict[str, object]) -> Posting:
    [posting] = await _fetch(lambda request: httpx.Response(200, json=_board(job)))
    return posting


async def _fetch_fixture() -> dict[str, Posting]:
    return {posting.external_id: posting for posting in await _fetch(_serve_fixture)}


async def test_maps_every_field_of_a_job() -> None:
    posting = (await _fetch_fixture())["5056086101"]

    assert posting == Posting(
        external_id="5056086101",
        title="Data Scientist",
        location="Israel - Raanana",
        team="CX - R&D Engineering",
        commitment=None,
        url="https://boards.eu.greenhouse.io/nice/jobs/5056086101?gh_jid=5056086101",
        created_at=datetime(2026, 12, 2, 11, 57, 54, tzinfo=UTC),
        description_text=(
            "At NiCE, we don\u2019t limit our challenges.\n"
            "So, what\u2019s the role all about?\n"
            "As a senior AI&ML Researcher in our Workforce Management group, you will be"
            " part of a cross-sectional team working at the intersection of machine"
            " learning, agentic AI, ML-Ops and Operations Research.\n"
            "How will you make an impact?\n"
            "Developing end-to-end ML systems, tailored to specific project needs, to"
            " train and serve production-level models in a high-stakes environment.\n"
            "Deploying agentic AI systems to customers in production, improving existing"
            " solutions or creating new services from scratch.\n"
            "Designing and building agentic AI flows - tool use, multi-step reasoning,"
            " and orchestration.\n"
            "Have you got what it takes?\n"
            "5+ years of experience as an applied researcher or research engineer.\n"
            "Hands-on experience designing and building agentic AI flows.\n"
            "Experience with Strands, Langraph, Langchain for building agentic flows.\n"
            "You will have an advantage if you also have:\n"
            "MSc in Computer Science or an equivalent engineering field.\n"
            "Experience with HuggingFace and open source models.\n"
            "Containerization with Docker.\n"
            "What\u2019s in it for you?\n"
            "Join an ever-growing, market-disrupting, global company where the teams"
            " \u2013 comprised of the best of the best \u2013 work in a fast-paced,"
            " collaborative, and creative environment!\n"
            "Enjoy NiCE-FLEX!\n"
            "Requisition ID: 12096\n"
            "Reporting into: Group Lead, Data Science, CX\n"
            "Role Type: Individual Contributor\n"
            "About NiCE"
        ),
    )


async def test_returns_every_job_in_feed_order() -> None:
    postings = await _fetch(_serve_fixture)

    assert [p.external_id for p in postings] == [
        "5049440101",
        "5056262101",
        "5056086101",
        "4940747101",
        "5034959101",
    ]


async def test_created_at_is_first_published_converted_to_utc() -> None:
    # The fixture sends "2026-12-02T06:57:54-05:00" as first_published and a later
    # updated_at. Equal datetimes can still differ in time zone, so check both.
    created_at = (await _fetch_fixture())["5056086101"].created_at

    # The "is not None" check narrows the type from "datetime | None" for mypy.
    assert created_at is not None
    assert created_at == datetime(2026, 12, 2, 11, 57, 54, tzinfo=UTC)
    assert created_at.tzinfo is UTC


async def test_location_name_is_preferred_over_offices() -> None:
    # Real case: the job page lists Berlin and Düsseldorf; the only office is Düsseldorf.
    posting = (await _fetch_fixture())["4940747101"]

    assert posting.location == "Germany - Berlin; Germany - Düsseldorf"


@pytest.mark.parametrize(
    "location",
    [
        pytest.param(None, id="no location"),
        pytest.param({"name": " "}, id="blank name"),
        pytest.param({"name": None}, id="null name"),
    ],
)
async def test_office_names_are_the_fallback_location(location: object) -> None:
    job = _minimal_job(
        location=location,
        offices=[{"name": "Israel - Tel Aviv"}, {"name": "Israel - Raanana"}],
    )

    assert (await _fetch_one(job)).location == "Israel - Tel Aviv; Israel - Raanana"


async def test_several_departments_are_joined_into_one_team() -> None:
    job = _minimal_job(departments=[{"name": "R&D"}, {"name": "Algorithms"}])

    assert (await _fetch_one(job)).team == "R&D; Algorithms"


async def test_title_is_trimmed() -> None:
    # Real case: NICE's title is "Application Security Lead " with a trailing space.
    assert (await _fetch_fixture())["5056262101"].title == "Application Security Lead"


async def test_escaped_content_becomes_one_line_per_block() -> None:
    postings = await _fetch_fixture()
    security_lines = postings["5056262101"].description_text.splitlines()
    telephony_lines = postings["5034959101"].description_text.splitlines()
    ai_lines = postings["4940747101"].description_text.splitlines()

    # A heading split across nine <span> tags ("t" + "he", "r" + "ole") stays one line.
    assert security_lines[1] == "So, what\u2019s the role all about?"
    # "&amp;amp;" and "&#39;" in the escaped content decode to "&" and "'".
    assert (
        "Lead and continuously improve the NiCE Actimize Application Security and Secure"
        " SDLC program across R&D."
    ) in security_lines
    assert (
        "Computer Systems (4 years' experience) - Windows (client and server), Linux OS,"
        " and managing virtual environment machines (vSphere)."
    ) in telephony_lines
    # A Word-exported list item, with long data-* attributes, is one clean line.
    assert (
        "Build full-stack prototypes of new AI capabilities end to end, shipping a first"
        " version in days and learning from real use"
    ) in ai_lines


async def test_content_is_unescaped_exactly_once() -> None:
    # The HTML says "&lt;b&gt;" as text; Greenhouse escapes it once more. Decoding both
    # layers before parsing would turn it into a real <b> tag and lose it.
    job = _minimal_job(content=_escaped("<p>Write &lt;b&gt; for bold &amp; more</p>"))

    assert (await _fetch_one(job)).description_text == "Write <b> for bold & more"


async def test_contacts_in_content_are_redacted() -> None:
    job = _minimal_job(content=_escaped("<p>Questions? jobs@example.com or 050-123-4567.</p>"))

    assert (
        await _fetch_one(job)
    ).description_text == "Questions? [email removed] or [phone removed]."


async def test_request_goes_to_the_board_with_content_and_user_agent() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_board())

    await _fetch(handler, Company(name="Acme", system=System.GREENHOUSE, slug="acme"))

    [request] = seen  # exactly one request per fetch
    assert request.method == "GET"
    assert request.url == "https://boards-api.greenhouse.io/v1/boards/acme/jobs?content=true"
    assert request.headers["User-Agent"] == USER_AGENT


async def test_empty_board_is_a_successful_fetch() -> None:
    assert await _fetch(lambda request: httpx.Response(200, json=_board())) == []


async def test_optional_fields_may_be_missing() -> None:
    assert await _fetch_one(_minimal_job()) == Posting(
        external_id="1001",
        title="Minimal Student",
        location=None,
        team=None,
        commitment=None,
        url="https://job-boards.greenhouse.io/acme/jobs/1001",
        created_at=None,
        description_text="",
    )


@pytest.mark.parametrize(
    ("response", "message"),
    [
        pytest.param(httpx.Response(500), "HTTP 500", id="server error"),
        pytest.param(httpx.Response(404), "HTTP 404", id="unknown board"),
        pytest.param(httpx.Response(429), "HTTP 429", id="rate limited"),
        pytest.param(
            httpx.Response(301, headers={"Location": "https://example.invalid/"}),
            "HTTP 301",
            id="redirect not followed",
        ),
        pytest.param(
            httpx.Response(200, content=b"<html>Maintenance</html>"),
            "json_invalid",
            id="not JSON",
        ),
        pytest.param(
            httpx.Response(200, json=[]),
            "model_type",
            id="array instead of object",
        ),
        pytest.param(
            httpx.Response(200, json={"jobs": []}),
            "missing at ('meta',)",
            id="meta missing",
        ),
        pytest.param(
            # One malformed job fails the whole fetch (D32), so it can never be
            # mistaken for a job that closed.
            httpx.Response(
                200,
                json=_board(
                    _minimal_job(),
                    {k: v for k, v in _minimal_job().items() if k != "absolute_url"},
                ),
            ),
            "missing at ('jobs', 1, 'absolute_url')",
            id="one job missing a required field",
        ),
        pytest.param(
            httpx.Response(200, json=_board(_minimal_job(first_published="2026-12-02T06:57:54"))),
            "timezone_aware at ('jobs', 0, 'first_published')",
            id="timestamp without a UTC offset",
        ),
        pytest.param(
            # Fewer jobs than the board says it has: a cut-off response (D35).
            httpx.Response(200, json=_board(_minimal_job(), total=2)),
            "meta.total is 2 but 1 jobs arrived",
            id="total disagrees with the job count",
        ),
    ],
)
async def test_bad_responses_raise_fetch_error(response: httpx.Response, message: str) -> None:
    with pytest.raises(FetchError, match=re.escape(message)):
        await _fetch(lambda request: response)


@pytest.mark.parametrize(
    "error",
    [
        httpx.ConnectError("connection refused"),
        httpx.ReadTimeout("timed out"),
    ],
)
async def test_network_errors_raise_fetch_error_with_cause(error: httpx.HTTPError) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    with pytest.raises(FetchError, match="request failed") as caught:
        await _fetch(handler)

    assert caught.value.__cause__ is error


async def test_refuses_a_company_on_another_system() -> None:
    mobileye = Company(name="Mobileye", system=System.LEVER_EU, slug="mobileye")

    with pytest.raises(ValueError, match="lever_eu"):
        await _fetch(_serve_fixture, mobileye)
