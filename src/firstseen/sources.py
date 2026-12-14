"""Load and validate ``sources.toml``, the companies the bot polls (docs/DECISIONS.md, D12).

The file is ours, so validation is strict, the opposite of the feed models (D32): an
unknown key is a typo to report, not a field to ignore.
"""

import tomllib
from pathlib import Path
from typing import Annotated, Any, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StringConstraints,
    ValidationError,
    model_validator,
)

from firstseen.domain import Company, System


class SourcesError(Exception):
    """``sources.toml`` is not valid TOML or breaks a rule.

    The message has one line per problem, each naming the file, the entry and the field.
    """


# Annotated attaches constraints to a type, much like a Bean Validation annotation such
# as @Pattern on a Java field. pydantic checks them while it validates.
# Surrounding spaces are removed first, so a name of only spaces counts as blank.
_Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
# The slug goes into a URL path, so "/", "?" or ".." must never reach it.
_Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$")]


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: _Name
    system: System
    slug: _Slug
    # Lax mode would turn "yes", "on" or 1 into True. Only this field is strict: strict
    # mode on the whole model would also reject the string "greenhouse" as a System.
    active: StrictBool


class _SourcesFile(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sources: Annotated[list[_Entry], Field(min_length=1)]

    # mode="after" runs once every field has passed its own checks, so ``self.sources``
    # already holds typed entries. Field errors are all reported together; a repeat is
    # reported only when the fields are valid, and only the first one found.
    @model_validator(mode="after")
    def reject_repeats(self) -> Self:
        first_with_pair: dict[tuple[System, str], int] = {}
        first_with_name: dict[str, int] = {}
        for index, entry in enumerate(self.sources):
            # dict.setdefault stores index only if the key is new, and returns what is stored.
            first = first_with_pair.setdefault((entry.system, entry.slug), index)
            if first != index:
                raise ValueError(
                    f"{_label(index, entry.name)} repeats system {entry.system} and slug "
                    f"{entry.slug} of {_label(first, self.sources[first].name)}"
                )
            # casefold() is lower() made for comparisons: "Straße" and "STRASSE" both
            # casefold to "strasse", while lower() leaves the "ß".
            first = first_with_name.setdefault(entry.name.casefold(), index)
            if first != index:
                raise ValueError(
                    f"{_label(index, entry.name)} repeats the name of "
                    f"{_label(first, self.sources[first].name)}, ignoring case"
                )
        return self


def load_sources(path: Path) -> list[Company]:
    """Return the active companies in ``path``, in file order.

    Every entry is validated, inactive ones included. Raise ``SourcesError`` if the file
    is not valid TOML or breaks a rule. A missing file raises Python's own
    ``FileNotFoundError``.
    """
    # tomllib reads only binary files. TOML is always UTF-8, so the parser decodes the
    # bytes itself instead of relying on the platform's default text encoding.
    with path.open("rb") as file:
        try:
            raw = tomllib.load(file)
        except tomllib.TOMLDecodeError as exc:
            # The message ends with the position, e.g. "Invalid value (at line 2, column 8)".
            raise SourcesError(f"{path}: not valid TOML: {exc}") from exc

    try:
        parsed = _SourcesFile.model_validate(raw)
    except ValidationError as exc:
        problems = [
            _describe(path, raw, error["loc"], error["msg"])
            for error in exc.errors(include_input=False)
        ]
        raise SourcesError("\n".join(problems)) from exc

    return [
        Company(name=entry.name, system=entry.system, slug=entry.slug)
        for entry in parsed.sources
        if entry.active
    ]


def _describe(path: Path, raw: dict[str, Any], loc: tuple[int | str, ...], msg: str) -> str:
    """One line for one problem, e.g. ``sources.toml: entry 8 (Gong), slug: <message>``."""
    # pydantic gives the position as a tuple such as ("sources", 7, "slug"). A tuple
    # pattern in a ``case`` matches its length and binds its parts to names.
    match loc:
        case ("sources", int(index), str(field)):
            where = f"{_label(index, _raw_name(raw, index))}, {field}"
        case ("sources", int(index)):  # an entry that is not a table, e.g. sources = [1]
            where = _label(index, None)
        case ():  # the whole file: the repeat check in _SourcesFile
            where = ""
        case _:
            where = ".".join(str(part) for part in loc)
    # A ValueError raised in a validator arrives as "Value error, <its message>".
    message = msg.removeprefix("Value error, ")
    return f"{path}: {where}: {message}" if where else f"{path}: {message}"


def _raw_name(raw: dict[str, Any], index: int) -> object:
    """The name an entry has in the file, read before validation, or ``None``.

    pydantic reported a field of ``sources[index]``, so that entry exists and is a table.
    """
    return raw["sources"][index].get("name")


def _label(index: int, name: object) -> str:
    """Name an entry for a person: counted from 1, like the [[sources]] blocks in the file."""
    if isinstance(name, str) and name.strip():
        return f"entry {index + 1} ({name.strip()})"
    return f"entry {index + 1}"
