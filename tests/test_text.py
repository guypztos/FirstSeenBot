"""HTML to plain text: one line per block, entities decoded, inline tags kept inline."""

import pytest

from firstseen.adapters.text import clean_text, html_to_text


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
