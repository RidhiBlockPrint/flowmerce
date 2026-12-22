"""Database reads that do not wait on each other run side by side (Instagram pages).

One database read takes about 0.3 s from the office (measured 17 and 18 Dec 2026, while the database
itself answers in a few milliseconds), so a page making five reads one after another took over two
seconds. Sales and Collaborations use this; the owner asked for the faster Collaborations on 18 Dec
2026 after the past creators were imported.

Errors: the first failing read's error is raised to the page, exactly as when the reads ran one
after another; nothing is swallowed here. The page then waits for the reads already on their way, so
none of them outlives the request that asked for it (22 Dec 2026).
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from typing import Any

# Six reads at once at most, across the Instagram pages: small threads, no memory held between
# requests.
_pool = ThreadPoolExecutor(max_workers=6, thread_name_prefix="ig-reads")


def together(*calls: Callable[[], Any]) -> list[Any]:
    """Run the calls at the same time; results in order (the first error is raised). A call no
    worker has started yet is taken back and run by the waiting thread, so a call that itself waits
    on others never waits on one queued behind it (CRO's lesson, 11 Dec 2026)."""
    futures = [_pool.submit(f) for f in calls]
    try:
        return [
            f() if fut.cancel() else fut.result() for fut, f in zip(futures, calls, strict=True)
        ]
    finally:
        wait([fut for fut in futures if not fut.cancel()])
