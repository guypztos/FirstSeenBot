"""The interface every source adapter implements, and the one error it may raise."""

from typing import Protocol

from firstseen.domain import Company, Posting


class FetchError(Exception):
    """A feed could not be fetched or understood.

    The poll records it in ``poll_runs`` and closes nothing: a posting missing from a
    failed fetch has not disappeared from the board (SPEC.md, "Behaviour").
    """


class SourceAdapter(Protocol):
    """Fetches the full board of one company from one careers system.

    A ``Protocol`` is structural typing: any class with a matching ``fetch_postings``
    method is a ``SourceAdapter`` without naming it, and mypy checks the match where
    one is used. Rejected: an ``abc.ABC`` base class, closer to a Java abstract class,
    whose check only runs when the program does.
    """

    async def fetch_postings(self, company: Company) -> list[Posting]:
        """Return every posting currently on the company's board.

        Raise ``FetchError`` for any failure, including a single malformed posting, so
        that a partial board is never mistaken for a complete one.
        """
        ...
