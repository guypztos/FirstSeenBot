"""Turn feed HTML into plain text, one line per block, and remove contact details.

Lines matter: the matching step picks requirement lines (for example "2-3 semesters
left until graduation") out of the text line by line, so each list item and paragraph
must end up on its own line. Only the standard library is used.
"""

import re
from html.parser import HTMLParser

# Tags that start a new line in a browser. Any other tag (span, strong, a) is inline
# and must not split a sentence.
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "blockquote",
        "br",
        "dd",
        "div",
        "dl",
        "dt",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "li",
        "ol",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
        "ul",
    }
)

# In Python's re, \s also matches the non-breaking space (U+00A0) that "&nbsp;"
# decodes to, so it is collapsed like any other space.
_WHITESPACE = re.compile(r"\s+")

# Local part, "@", then a domain with at least one dot.
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")

# "+" and 8-15 digits (international), or "0" and 8-9 more digits (Israeli landline
# and mobile), with at most one space, dot or dash between two digits. The lookbehind
# and lookahead stop a match from starting or ending inside a longer word or number,
# so "ISO 27001", "2026" and "01.01.2027" (a 0 and only 7 digits) are left alone.
# A newline is not a separator, so a match never spans two lines.
_PHONE = re.compile(r"(?<![\w+])(?:\+\d(?:[ .-]?\d){7,14}|0(?:[ .-]?\d){8,9})(?!\w)")


class _TextExtractor(HTMLParser):
    """Collects text, writing a newline at each block tag."""

    def __init__(self) -> None:
        # convert_charrefs=True decodes entities such as &amp; and &nbsp; before
        # handle_data sees the text.
        super().__init__(convert_charrefs=True)
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in _BLOCK_TAGS:
            self.chunks.append("\n")

    def handle_data(self, data: str) -> None:
        # In HTML a line break inside text is just a space; only block tags break lines.
        self.chunks.append(_WHITESPACE.sub(" ", data))


def html_to_text(html: str) -> str:
    """Return the text of an HTML fragment with one line per block and no blank lines.

    Never raises: ``HTMLParser`` tolerates broken markup, as browsers do.
    """
    parser = _TextExtractor()
    parser.feed(html)
    parser.close()
    return clean_text("".join(parser.chunks))


def clean_text(text: str) -> str:
    """Collapse whitespace inside each line, trim each line, and drop empty lines."""
    lines = (_WHITESPACE.sub(" ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)


def redact_contacts(text: str) -> str:
    """Replace email addresses and phone numbers with a marker (docs/DECISIONS.md, D11).

    Emails go first, so digits inside an address cannot be taken for a phone number.
    Names are not detected: a recruiter's name in free text stays (a known limit).
    """
    text = _EMAIL.sub("[email removed]", text)
    return _PHONE.sub("[phone removed]", text)
