"""The Ads read pool (service._together) never freezes: a read on the pool that waits on other reads
takes back the ones no worker has started (11 Dec 2026, after four people opening Company at once
left all 8 workers waiting). Pools here are made per test, so a freeze cannot spill into others;
every data read is the in-memory fake (test_sync_service.FakeData)."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from tests.unit.ads.test_sync_service import FakeData

from flowmerce.modules.ads import data, service

WAIT_S = 20  # a frozen page never answers; a working one answers in well under a second
SLOW_READS = (
    "account",
    "rules",
    "fx_rate",
    "structure",
    "account_days",
    "store_days",
    "ad_windows",
    "action_status",
    "action_history",
)


def pool_of(workers: int, monkeypatch: pytest.MonkeyPatch) -> ThreadPoolExecutor:
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="test-ads-read")
    monkeypatch.setattr(service, "_READS", pool)
    return pool


@pytest.fixture
def one_worker(monkeypatch: pytest.MonkeyPatch) -> Iterator[ThreadPoolExecutor]:
    pool = pool_of(1, monkeypatch)
    yield pool
    pool.shutdown(wait=False, cancel_futures=True)


@pytest.fixture
def real_size_pool(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    pool = pool_of(8, monkeypatch)
    yield
    pool.shutdown(wait=False, cancel_futures=True)


def answered_within(seconds: float, ask: Callable[[], Any]) -> list[Any]:
    """`ask`'s answer in a list, or an empty list when it has not answered in time."""
    got: list[Any] = []
    person = threading.Thread(target=lambda: got.append(ask()), daemon=True)
    person.start()
    person.join(seconds)
    return got


def slowed(read: Callable[..., Any]) -> Callable[..., Any]:
    def run(*a: Any, **k: Any) -> Any:
        time.sleep(0.05)  # a database round trip, shortened
        return read(*a, **k)

    return run


# --- the pool itself ------------------------------------------------------------------------------
def test_answers_come_back_in_the_order_asked(real_size_pool: None) -> None:
    def after(seconds: float, answer: str) -> Callable[[], str]:
        def read() -> str:
            time.sleep(seconds)
            return answer

        return read

    assert service._together(after(0.1, "first"), after(0, "second"), after(0.05, "third")) == [
        "first",
        "second",
        "third",
    ]


def test_independent_reads_still_run_at_the_same_time(real_size_pool: None) -> None:
    # Each read can only finish while the other one is running too.
    both_running = threading.Barrier(2, timeout=5)
    assert service._together(both_running.wait, both_running.wait) in ([0, 1], [1, 0])


def test_a_read_that_waits_on_other_reads_finishes_even_with_one_worker(
    one_worker: ThreadPoolExecutor,
) -> None:
    def campaigns_step() -> list[str]:
        return service._together(lambda: "structure", lambda: "windows")

    got = answered_within(2, lambda: service._together(campaigns_step, lambda: "history"))
    assert got == [[["structure", "windows"], "history"]]


def test_a_read_no_worker_has_started_runs_on_the_waiting_thread(
    one_worker: ThreadPoolExecutor,
) -> None:
    released = threading.Event()
    one_worker.submit(released.wait, 5)  # the only worker is busy with someone else's read
    try:
        got = answered_within(2, lambda: service._together(lambda: threading.current_thread().name))
    finally:
        released.set()
    assert got and not got[0][0].startswith("test-ads-read")


def test_the_first_error_is_raised_when_no_worker_is_free(
    one_worker: ThreadPoolExecutor,
) -> None:
    released = threading.Event()
    one_worker.submit(released.wait, 5)

    def store_read() -> None:
        raise LookupError("store days for ridhi")

    def account_read() -> None:
        raise KeyError("account meta:ridhi")

    try:
        with pytest.raises(LookupError, match="store days for ridhi"):
            service._together(store_read, account_read)
    finally:
        released.set()


# --- the pages ------------------------------------------------------------------------------------
PAGES: dict[str, tuple[int, Callable[[], Any]]] = {
    # page: (people opening it at once, the page's answer). Before the fix each froze the pool:
    # Company with 4 people every time. Creatives ties up one worker per visitor and did not freeze
    # with 8, so it is covered by the one-worker test instead.
    # The Actions page was deleted on 11 Dec 2026; Ads > Today, which replaced it, runs its sources
    # on its own pool (today_service._SOURCES) so it never waits on this one.
    "company (Home and Ads Overview on All)": (4, lambda: service.company(None, None, None)),
    "campaigns": (8, lambda: service.campaigns("ridhi", "all", None, None)),
}


@pytest.mark.parametrize("page", list(PAGES))
def test_people_opening_an_ads_page_at_once_never_freeze_it(
    fake: FakeData, monkeypatch: pytest.MonkeyPatch, real_size_pool: None, page: str
) -> None:
    monkeypatch.setenv("CPC_META_AD_ACCOUNT_ID", "456")  # both brands ready, as on the Droplet
    monkeypatch.setenv("CPC_META_ACCESS_TOKEN", "test-token")
    for name in SLOW_READS:
        monkeypatch.setattr(data, name, slowed(getattr(data, name)))
    people, open_page = PAGES[page]
    answered: list[str] = []

    def visit() -> None:
        open_page()
        answered.append(page)

    visitors = [threading.Thread(target=visit, daemon=True) for _ in range(people)]
    for v in visitors:
        v.start()
    deadline = time.monotonic() + WAIT_S
    for v in visitors:
        v.join(max(0.0, deadline - time.monotonic()))
    assert len(answered) == people, f"{len(answered)} of {people} people got the page"
