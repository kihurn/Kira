"""Bookkeeping for speculative drafts, keyed by transcript revision (spec 6.4)."""

from typing import Generic, TypeVar

H = TypeVar("H")


class DraftRegistry(Generic[H]):
    def __init__(self) -> None:
        self._drafts: dict[int, H] = {}
        self._committed: int | None = None

    def register(self, rev_id: int, handle: H) -> None:
        self._drafts[rev_id] = handle

    def invalidate_older_than(self, rev_id: int) -> list[H]:
        stale = [r for r in self._drafts if r < rev_id]
        return [self._drafts.pop(r) for r in stale]

    def accept_result(self, rev_id: int) -> bool:
        return rev_id in self._drafts

    def commit(self, rev_id: int) -> tuple[H | None, list[H]]:
        """Commit `rev_id`, even with no draft yet, and drop every other draft.

        Returns the committed handle and the dropped ones, for the caller to cancel.
        """
        handle = self._drafts.pop(rev_id, None)
        dropped = list(self._drafts.values())
        self._drafts = {} if handle is None else {rev_id: handle}
        self._committed = rev_id
        return handle, dropped

    def allow_side_effects(self, rev_id: int) -> bool:
        return rev_id == self._committed

    def clear(self) -> list[H]:
        handles = list(self._drafts.values())
        self._drafts = {}
        self._committed = None
        return handles
