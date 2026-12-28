"""A few finished answers kept in memory for the CRO pages whose dates a person picks (owner,
25 Dec 2026: the calendar on Page attention, Visitor journey and Page clicks).

The dates can be anything, so the number kept is fixed (the hosted server has 1 GB for Flowmerce):
past `limit` answers the oldest goes. Unlike data.recent, these are not forgotten at every order
sync: they hold past days of Clarity, GA4 and Shopify figures, which an order sync does not change.

Error strategy: nothing fails here. What `load` raises goes to the caller and nothing is kept, so
the next opening asks again.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Hashable


class Kept[T]:
    """At most `limit` answers by key. Two people asking for the same one at the same time read it
    once: the second waits for the first."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic) -> None:
        self._limit = limit
        self._clock = clock
        self._lock = threading.Lock()
        self._answers: dict[Hashable, tuple[float, T]] = {}
        self._loading: dict[Hashable, threading.Lock] = {}

    def _hit(self, key: Hashable) -> tuple[float, T] | None:
        with self._lock:
            hit = self._answers.get(key)
        return hit if hit and hit[0] > self._clock() else None

    def get(self, key: Hashable, load: Callable[[], T], seconds: Callable[[T], float]) -> T:
        """The kept answer, or `load()`'s, kept for `seconds(answer)` (0: not kept)."""
        if hit := self._hit(key):
            return hit[1]
        with self._lock:
            loading = self._loading.setdefault(key, threading.Lock())
        with loading:
            if hit := self._hit(key):
                return hit[1]
            try:
                answer = load()
                keep = seconds(answer)
                if keep > 0:
                    with self._lock:
                        self._answers.pop(key, None)
                        self._answers[key] = (self._clock() + keep, answer)
                        while len(self._answers) > self._limit:
                            self._answers.pop(next(iter(self._answers)))
            finally:
                with self._lock:
                    if self._loading.get(key) is loading:
                        self._loading.pop(key, None)
        return answer

    def clear(self) -> None:
        """Forget every kept answer (tests)."""
        with self._lock:
            self._answers.clear()
