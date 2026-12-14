"""HTML to plain text (one line per block, entities decoded) and contact redaction."""

import pytest

from firstseen.adapters.text import clean_text, html_to_text, redact_contacts


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        pytest.param(
            "<div>\n\n<li>First item.</li>\n<li>Second item.</li>\n\n</div>",
            "First item.\nSecond item.",
            id="list items become separate lines",
        ),
        pytest.param(
            "<p>- One.<br>- Two. <br>- Three.</p>",
            "- One.\n- Two.\n- Three.",
            id="br splits lines",
        ),
        pytest.param(
            "<li>\n<p>8+ years of experience.</p>\n</li>\n<li>Fluent Hebrew.</li>",
            "8+ years of experience.\nFluent Hebrew.",
            id="paragraph nested in a list item is one line",
        ),
        pytest.param(
            "<li>A record of <span>proven <strong>excellence.</strong></span></li>",
            "A record of proven excellence.",
            id="inline tags do not split a line",
        ),
        pytest.param(
            "<li>R&amp;D&nbsp;team &lt;3 &#8211; caf&eacute;</li>",
            "R&D team <3 \u2013 caf\u00e9",
            id="entities decoded and nbsp becomes a space",
        ),
        pytest.param(
            "<li>A sentence wrapped\n   in the source.</li>",
            "A sentence wrapped in the source.",
            id="newline inside text is a space",
        ),
        pytest.param("Plain text, no tags.", "Plain text, no tags.", id="plain text unchanged"),
        pytest.param("<div>\n  \n</div>", "", id="whitespace only"),
        pytest.param("<li>Unclosed <b>tags", "Unclosed tags", id="broken markup tolerated"),
    ],
)
def test_html_to_text(html: str, expected: str) -> None:
    assert html_to_text(html) == expected


def test_clean_text_trims_lines_and_drops_empty_ones() -> None:
    assert clean_text("  First\u00a0 line \n\n\t\nSecond   line\n") == "First line\nSecond line"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param(
            "Send your CV to jobs@example.com today",
            "Send your CV to [email removed] today",
            id="email",
        ),
        pytest.param(
            "Write to first.last+cv@mail.example.co.il.",
            "Write to [email removed].",
            id="email with plus, subdomains and a full stop after it",
        ),
        pytest.param(
            "Ask a+0501234567@example.com",
            "Ask [email removed]",
            id="digits inside an email are not a phone",
        ),
        pytest.param("Call 050-123-4567", "Call [phone removed]", id="mobile with dashes"),
        pytest.param("Call 050.123.4567", "Call [phone removed]", id="mobile with dots"),
        pytest.param("Call 0501234567", "Call [phone removed]", id="mobile without separators"),
        pytest.param("Office: 03-1234567", "Office: [phone removed]", id="landline"),
        pytest.param("+972-3-123-4567", "[phone removed]", id="international with dashes"),
        pytest.param("+972 50 123 4567", "[phone removed]", id="international with spaces"),
        pytest.param(
            "Phone 050-123-4567 or mail hr@example.com",
            "Phone [phone removed] or mail [email removed]",
            id="both on one line",
        ),
    ],
)
def test_redact_contacts_replaces_emails_and_phones(text: str, expected: str) -> None:
    assert redact_contacts(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("2-3 semesters left until graduation", id="semester range"),
        pytest.param("8+ years of experience", id="years with plus"),
        pytest.param("Graduating in 2026", id="year"),
        pytest.param("Experience with ISO 27001", id="standard number"),
        pytest.param("Availability for at least a 60% position", id="percentage"),
        pytest.param("Start date: 01.01.2027", id="date: a 0 and only 7 digits"),
        pytest.param("Requisition ID: 12096", id="requisition number"),
        pytest.param("Phone: 050-123\n4567", id="a newline is not a separator"),
        # Known limits (D11): names cannot be detected, and brackets are not separators.
        pytest.param("Reporting into: Dana Levi", id="name"),
        pytest.param("Call +1 (555) 123-4567", id="brackets in a number"),
    ],
)
def test_redact_contacts_leaves_other_text_alone(text: str) -> None:
    assert redact_contacts(text) == text
