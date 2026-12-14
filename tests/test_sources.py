"""load_sources reads sources.toml and enforces its rules (docs/DECISIONS.md, D12).

Most tests write a small file into ``tmp_path``, a fresh temporary directory that
pytest creates for each test and cleans up later.
"""

from collections import Counter
from pathlib import Path

import pytest

from firstseen.domain import Company, System
from firstseen.sources import SourcesError, load_sources

REAL_FILE = Path(__file__).parent.parent / "sources.toml"


def _entry(
    name: str = '"Acme"',
    system: str = '"greenhouse"',
    slug: str = '"acme"',
    active: str = "true",
) -> str:
    """One [[sources]] block. Each argument is a raw TOML value, so a test can break it."""
    return f"[[sources]]\nname = {name}\nsystem = {system}\nslug = {slug}\nactive = {active}\n\n"


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "sources.toml"
    path.write_text(text, encoding="utf-8")
    return path


def _load(tmp_path: Path, text: str) -> list[Company]:
    return load_sources(_write(tmp_path, text))


def test_the_real_file_loads_18_companies_in_file_order() -> None:
    companies = load_sources(REAL_FILE)

    assert len(companies) == 18
    assert Counter(company.system for company in companies) == {
        System.LEVER_EU: 1,
        System.GREENHOUSE: 17,
    }
    assert companies[0] == Company(name="Mobileye", system=System.LEVER_EU, slug="mobileye")


def test_an_inactive_entry_is_left_out_and_the_order_is_kept(tmp_path: Path) -> None:
    text = (
        _entry(name='"Alpha"', slug='"alpha"')
        + _entry(name='"Beta"', slug='"beta"', active="false")
        + _entry(name='"Gamma"', slug='"gamma"')
    )

    assert [company.slug for company in _load(tmp_path, text)] == ["alpha", "gamma"]


def test_an_inactive_entry_is_still_validated(tmp_path: Path) -> None:
    text = _entry() + _entry(name='"Old"', system='"workday"', active="false")

    with pytest.raises(SourcesError, match=r"entry 2 \(Old\), system:"):
        _load(tmp_path, text)


def test_the_same_slug_on_two_systems_is_accepted(tmp_path: Path) -> None:
    text = _entry(name='"Acme"', system='"lever"') + _entry(name='"Acme EU"', system='"lever_eu"')

    assert _load(tmp_path, text) == [
        Company(name="Acme", system=System.LEVER, slug="acme"),
        Company(name="Acme EU", system=System.LEVER_EU, slug="acme"),
    ]


def test_surrounding_spaces_are_removed_from_a_name(tmp_path: Path) -> None:
    [company] = _load(tmp_path, _entry(name='"  Acme "'))

    assert company.name == "Acme"


# Each case is a file and one problem line its error must contain. Checking the whole line
# proves the message names the entry and the field, not just that something failed.
REJECTED = [
    pytest.param(
        _entry(system='"workday"'),
        "entry 1 (Acme), system: Input should be 'lever', 'lever_eu' or 'greenhouse'",
        id="unknown-system",
    ),
    pytest.param(
        '[[sources]]\nname = "Acme"\nsystem = "greenhouse"\nactive = true\n',
        "entry 1 (Acme), slug: Field required",
        id="missing-slug",
    ),
    pytest.param(
        '[[sources]]\nname = "Acme"\nsystem = "greenhouse"\nslug = "acme"\nactiv = true\n',
        "entry 1 (Acme), activ: Extra inputs are not permitted",
        id="typo-key-in-an-entry",
    ),
    pytest.param(
        _entry().replace("[[sources]]", "[[source]]"),
        "source: Extra inputs are not permitted",
        id="typo-key-at-the-top",
    ),
    pytest.param(
        _entry(active='"yes"'),
        "entry 1 (Acme), active: Input should be a valid boolean",
        id="active-as-a-string",
    ),
    pytest.param(
        _entry(slug='"acme/jobs"'),
        "entry 1 (Acme), slug: String should match pattern '^[a-z0-9-]+$'",
        id="slash-in-slug",
    ),
    pytest.param(
        _entry(slug='"Acme"'),
        "entry 1 (Acme), slug: String should match pattern '^[a-z0-9-]+$'",
        id="capitals-in-slug",
    ),
    pytest.param(
        _entry(name='"   "'),
        "entry 1, name: String should have at least 1 character",
        id="blank-name",
    ),
    pytest.param(
        _entry(name='"Acme"') + _entry(name='"Acme Two"'),
        "entry 2 (Acme Two) repeats system greenhouse and slug acme of entry 1 (Acme)",
        id="repeated-system-and-slug",
    ),
    pytest.param(
        _entry(name='"Acme"', slug='"acme"') + _entry(name='"ACME"', slug='"acme-il"'),
        "entry 2 (ACME) repeats the name of entry 1 (Acme), ignoring case",
        id="repeated-name-in-another-case",
    ),
    pytest.param(
        "sources = []\n",
        "sources: List should have at least 1 item after validation, not 0",
        id="empty-list",
    ),
]


@pytest.mark.parametrize(("text", "problem"), REJECTED)
def test_a_broken_rule_is_reported_with_file_entry_and_field(
    tmp_path: Path, text: str, problem: str
) -> None:
    path = _write(tmp_path, text)

    with pytest.raises(SourcesError) as raised:
        load_sources(path)

    assert f"{path}: {problem}" in str(raised.value).splitlines()


def test_every_field_error_is_reported_at_once(tmp_path: Path) -> None:
    path = _write(tmp_path, _entry(slug='"Acme"', active='"yes"'))

    with pytest.raises(SourcesError) as raised:
        load_sources(path)

    assert len(str(raised.value).splitlines()) == 2


def test_an_entry_that_is_not_a_table_is_named_by_its_position(tmp_path: Path) -> None:
    path = _write(tmp_path, "sources = [1]\n")

    with pytest.raises(SourcesError) as raised:
        load_sources(path)

    assert str(raised.value).startswith(f"{path}: entry 1: ")


def test_an_unquoted_value_fails_while_parsing_with_line_and_column(tmp_path: Path) -> None:
    # Line 4 is "slug = acme": TOML strings need quotes, and acme starts at column 8.
    path = _write(tmp_path, _entry(slug="acme"))

    with pytest.raises(SourcesError) as raised:
        load_sources(path)

    assert str(raised.value) == f"{path}: not valid TOML: Invalid value (at line 4, column 8)"


def test_a_missing_file_raises_file_not_found(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        load_sources(tmp_path / "missing.toml")
