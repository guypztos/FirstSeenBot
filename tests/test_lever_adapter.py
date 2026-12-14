"""LeverAdapter against the saved Mobileye response (tests/fixtures/README.md).

Every request goes to an ``httpx.MockTransport``: a function that receives the
request and returns a canned response, with no socket involved (D6).
"""

import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from firstseen.adapters.base import FetchError
from firstseen.adapters.lever import LeverAdapter
from firstseen.domain import Company, Posting, System

pytestmark = pytest.mark.anyio  # applies the marker to every test in this module

FIXTURE = Path(__file__).parent / "fixtures" / "lever_mobileye.json"
MOBILEYE = Company(name="Mobileye", system=System.LEVER_EU, slug="mobileye")
USER_AGENT = "FirstSeenBot-test/0 (+https://example.invalid)"

Handler = Callable[[httpx.Request], httpx.Response]


def _serve_fixture(request: httpx.Request) -> httpx.Response:
    return httpx.Response(200, content=FIXTURE.read_bytes())


def _minimal_posting(**overrides: object) -> dict[str, object]:
    """The smallest posting the adapter accepts: only the required fields."""
    posting: dict[str, object] = {
        "id": "minimal-1",
        "text": "Minimal Student",
        "categories": {},
        "hostedUrl": "https://jobs.lever.co/acme/minimal-1",
    }
    posting.update(overrides)
    return posting


async def _fetch(handler: Handler, company: Company = MOBILEYE) -> list[Posting]:
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await LeverAdapter(client, USER_AGENT).fetch_postings(company)


async def _fetch_fixture() -> dict[str, Posting]:
    return {posting.external_id: posting for posting in await _fetch(_serve_fixture)}


async def test_maps_every_field_of_a_student_posting() -> None:
    posting = (await _fetch_fixture())["0ea9583a-7cee-48d2-91b7-efaa08725de2"]

    assert posting == Posting(
        external_id="0ea9583a-7cee-48d2-91b7-efaa08725de2",
        title="Algorithm Developer Student",
        location="Jerusalem, Israel",
        team="Algorithms",
        commitment="Student",
        url="https://jobs.eu.lever.co/mobileye/0ea9583a-7cee-48d2-91b7-efaa08725de2",
        created_at=datetime(2026, 7, 26, 11, 1, 26, 38_000, tzinfo=UTC),
        description_text=(
            "Are you passionate about cutting-edge technology, data-driven"
            " decision-making, and making a real impact on road safety?\n"
            "\n"
            "What your job will look like:\n"
            "Your job will include a combination of classic programming and"
            " algorithm development.\n"
            "You will develop in both C++ and Python.\n"
            "You will need to both maintain the product and develop new features.\n"
            "\n"
            "All you need is:\n"
            "Studies towards a B.Sc/M.sc in Computer Science, Electrical Engineering,"
            " or a related field.\n"
            "Availability for at least a 60% position.\n"
            "2-3 semesters left until graduation.\n"
            "\n"
            "Mobileye changes the way we drive, from preventing accidents to semi and"
            " fully autonomous vehicles. If you are an excellent, bright, hands-on"
            " person with a passion to make a difference come to lead the revolution!"
        ),
    )


async def test_returns_every_posting_in_feed_order() -> None:
    postings = await _fetch(_serve_fixture)

    assert [p.external_id[:8] for p in postings] == [
        "0ea9583a",
        "89b5d584",
        "83eaec09",
        "8f1ee531",
        "fa8e04f5",
        "1beaa9a2",
    ]


async def test_several_locations_are_joined_into_one_string() -> None:
    posting = (await _fetch_fixture())["89b5d584-1a18-4087-a8ca-46172fdf9c29"]

    assert posting.location == "Jerusalem, Israel; Petah Tikva, Israel"


async def test_posting_without_commitment_or_description_uses_its_lists() -> None:
    # Real case: no commitment, empty descriptionPlain, and list items written as
    # "<br>- " inside one paragraph. The unread salaryRange field is ignored.
    posting = (await _fetch_fixture())["8f1ee531-5d12-4dc9-8c70-ff99036d3b33"]
    lines = posting.description_text.splitlines()

    assert posting.commitment is None
    assert lines[0] == "What will your job look like:"
    assert (
        "- Minimum 5 years of experience in business development or senior system"
        " engineer in the ADAS/AV sector." in lines
    )


async def test_nested_paragraphs_and_inline_tags_keep_one_line_per_item() -> None:
    postings = await _fetch_fixture()
    haifa_lines = postings["1beaa9a2-6edd-468a-a719-d2f320c7ee70"].description_text.splitlines()
    graduate_lines = postings["83eaec09-649e-4ea6-b6c8-ace482eb2f59"].description_text.splitlines()

    assert (
        "8+ years of experience in technical project/program management, system"
        " engineering, or agile team leadership, with a strong technical background."
    ) in haifa_lines
    assert (
        "B.Sc. in Computer Science, Software Engineering, or a related field from a"
        " leading university with a proven record of excellence."
    ) in graduate_lines


@pytest.mark.parametrize(
    ("system", "expected_host"),
    [(System.LEVER, "api.lever.co"), (System.LEVER_EU, "api.eu.lever.co")],
)
async def test_request_goes_to_the_systems_host_with_user_agent(
    system: System, expected_host: str
) -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=[])

    await _fetch(handler, Company(name="Acme", system=system, slug="acme"))

    [request] = seen  # exactly one request per fetch
    assert request.method == "GET"
    assert request.url == f"https://{expected_host}/v0/postings/acme?mode=json"
    assert request.headers["User-Agent"] == USER_AGENT


async def test_empty_board_is_a_successful_fetch() -> None:
    assert await _fetch(lambda request: httpx.Response(200, json=[])) == []


async def test_optional_fields_may_be_missing() -> None:
    [posting] = await _fetch(lambda request: httpx.Response(200, json=[_minimal_posting()]))

    assert posting == Posting(
        external_id="minimal-1",
        title="Minimal Student",
        location=None,
        team=None,
        commitment=None,
        url="https://jobs.lever.co/acme/minimal-1",
        created_at=None,
        description_text="",
    )


async def test_contacts_in_the_description_are_redacted() -> None:
    raw = _minimal_posting(descriptionPlain="Questions? jobs@example.com or 050-123-4567.")

    [posting] = await _fetch(lambda request: httpx.Response(200, json=[raw]))

    assert posting.description_text == "Questions? [email removed] or [phone removed]."


async def test_primary_location_is_used_when_all_locations_is_absent() -> None:
    raw = _minimal_posting(categories={"location": "Tel Aviv, Israel"})

    [posting] = await _fetch(lambda request: httpx.Response(200, json=[raw]))

    assert posting.location == "Tel Aviv, Israel"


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
            httpx.Response(200, json={"ok": False, "error": "Document not found"}),
            "list_type",
            id="object instead of array",
        ),
        pytest.param(
            # One malformed posting fails the whole fetch (D32), so it can never be
            # mistaken for a posting that closed.
            httpx.Response(
                200,
                content=json.dumps(
                    [
                        _minimal_posting(),
                        {k: v for k, v in _minimal_posting().items() if k != "hostedUrl"},
                    ]
                ).encode(),
            ),
            "missing at (1, 'hostedUrl')",
            id="one posting missing a required field",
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
    greenhouse = Company(name="NICE", system=System.GREENHOUSE, slug="nice")

    with pytest.raises(ValueError, match="greenhouse"):
        await _fetch(_serve_fixture, greenhouse)
