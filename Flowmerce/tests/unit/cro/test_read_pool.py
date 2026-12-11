"""CRO's read pool (service._together) never freezes: a read on the pool that waits on other reads
takes back the ones no worker has started (11 Dec 2026, the same fix as the Ads pool). Home's
period tiles and both Drop points requests nest this way; with today's pool of 24 they froze once
about 24 such reads ran at once. Pools here are made per test, so a freeze cannot spill into
others; every store read is a fake, and any outside connection is refused."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from tests.unit.cro.test_company import fake  # noqa: F401 - the Home reports, faked

from flowmerce.modules.cro import company, data, drop_funnel, goals, service

WAIT_S = 20  # a frozen page never answers; a working one answers in well under a second
POOL_SIZE = 24  # service._pool's size on the Droplet


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*a: Any, **k: Any) -> None:
        raise OSError("this test must not reach the network")

    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket.socket, "connect", refuse)


def pool_of(workers: int, monkeypatch: pytest.MonkeyPatch) -> ThreadPoolExecutor:
    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="test-cro-read")
    monkeypatch.setattr(service, "_pool", pool)
    return pool


@pytest.fixture
def one_worker(monkeypatch: pytest.MonkeyPatch) -> Iterator[ThreadPoolExecutor]:
    pool = pool_of(1, monkeypatch)
    yield pool
    pool.shutdown(wait=False, cancel_futures=True)


@pytest.fixture
def real_size_pool(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    pool = pool_of(POOL_SIZE, monkeypatch)
    yield
    pool.shutdown(wait=False, cancel_futures=True)


def answered_within(seconds: float, ask: Callable[[], Any]) -> list[Any]:
    """`ask`'s answer in a list, or an empty list when it has not answered in time. An error the
    page raised is raised here, so a broken fake is never mistaken for a freeze."""
    got: list[Any] = []
    errors: list[BaseException] = []

    def person() -> None:
        try:
            got.append(ask())
        except BaseException as e:  # noqa: BLE001 - handed to the test below
            errors.append(e)

    t = threading.Thread(target=person, daemon=True)
    t.start()
    t.join(seconds)
    if errors:
        raise errors[0]
    return got


def people_answered(people: int, ask: Callable[[], Any]) -> int:
    """How many of `people` asking at the same moment got an answer before one shared deadline.
    An error a page raised is raised here, as in answered_within."""
    start = threading.Barrier(people)
    answered: list[int] = []
    errors: list[BaseException] = []

    def person() -> None:
        start.wait()
        try:
            ask()
            answered.append(1)
        except BaseException as e:  # noqa: BLE001 - handed to the test below
            errors.append(e)

    threads = [threading.Thread(target=person, daemon=True) for _ in range(people)]
    for t in threads:
        t.start()
    deadline = time.monotonic() + WAIT_S
    for t in threads:
        t.join(max(0.0, deadline - time.monotonic()))
    if errors:
        raise errors[0]
    return len(answered)


def slowed(read: Callable[..., Any]) -> Callable[..., Any]:
    def run(*a: Any, **k: Any) -> Any:
        time.sleep(0.05)  # a database or Shopify round trip, shortened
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
    def one_store() -> list[str]:
        return service._together(lambda: "overview", lambda: "sales trend")

    got = answered_within(2, lambda: service._together(one_store, lambda: "goal"))
    assert got == [[["overview", "sales trend"], "goal"]]


def test_a_read_no_worker_has_started_runs_on_the_waiting_thread(
    one_worker: ThreadPoolExecutor,
) -> None:
    released = threading.Event()
    one_worker.submit(released.wait, 5)  # the only worker is busy with someone else's read
    try:
        got = answered_within(2, lambda: service._together(lambda: threading.current_thread().name))
    finally:
        released.set()
    assert got and not got[0][0].startswith("test-cro-read")


def test_the_first_error_is_raised_when_no_worker_is_free(
    one_worker: ThreadPoolExecutor,
) -> None:
    released = threading.Event()
    one_worker.submit(released.wait, 5)

    def sales_read() -> None:
        raise LookupError("sales trend for RIDHI")

    def goal_read() -> None:
        raise KeyError("goal for RIDHI")

    try:
        with pytest.raises(LookupError, match="sales trend for RIDHI"):
            service._together(sales_read, goal_read)
    finally:
        released.set()


# --- the pages ------------------------------------------------------------------------------------
@pytest.fixture
def slow_home(fake: Any, monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    """Home's store reports (test_company's fakes), each taking a round trip."""
    for name in ("overview", "sales_breakdown", "sales_trend", "conversion_trend"):
        monkeypatch.setattr(service, name, slowed(getattr(service, name)))
    monkeypatch.setattr(goals, "goal", slowed(goals.goal))


NY = ZoneInfo("America/New_York")
SHOWN = [{"path": f"/pages/p{i}"} for i in range(3)]


@pytest.fixture
def slow_drop_points(monkeypatch: pytest.MonkeyPatch) -> None:
    """Drop points with its stored GA4 and Clarity rows and the order copy faked, each taking a
    round trip; the page's own Shopify read (_drop_run) is already kept."""
    cur = (date(2026, 11, 12), date(2026, 12, 9))
    w = drop_funnel.Windows(now=cur, usual=(date(2026, 10, 15), date(2026, 11, 11)), last_year=cur)
    run = service._DropRun(
        answer={"brand": "ridhi", "pages": SHOWN, "missing": {}},
        rows={},
        src=None,  # the Why is faked below, so the page's figures are never read
        w=w,
        cur=cur,
        store="RIDHI",
        tz=NY,
    )
    monkeypatch.setattr(service, "_drop_run", lambda *a, **k: run)
    monkeypatch.setattr(service, "cro_client", lambda: object())
    monkeypatch.setattr(service, "is_new_db", lambda c: True)
    monkeypatch.setattr(data, "store_row", lambda store, c: {"id": 1})
    monkeypatch.setattr(service, "_stored_rows", slowed(lambda c, read, ask, label: ([], None)))
    monkeypatch.setattr(service, "_average_order", slowed(lambda run: (None, None)))
    monkeypatch.setattr(service, "_page_speed", slowed(lambda run, path: ("good", None)))
    monkeypatch.setattr(
        service,
        "_judge_pages",
        lambda run, shown, *a, **k: {
            r["path"]: {"votes": {"clarity": {"days": 99}}} for r in shown
        },
    )


RQ = service.RangeQuery(frm="2026-11-12", to="2026-12-09", compare="previous")

PAGES: dict[str, tuple[str, int, Callable[[], Any]]] = {
    # page: (fakes, people opening it at once, the page's answer). Each crowd froze the pool of 24
    # before the fix in 4 runs out of 4 (11 Dec 2026, these fakes): ~24 reads waiting on reads.
    "Home on All (home_period)": ("slow_home", 16, lambda: company.home_period(None, "yesterday")),
    "Home, one brand (home_period)": ("slow_home", 24, lambda: company.home_period("ridhi", "7d")),
    "Drop points (drop_points_page)": (
        "slow_drop_points",
        32,
        lambda: service.drop_points_page("ridhi", RQ, "all", 0),
    ),
    "Drop points, one page's Why (drop_point_why)": (
        "slow_drop_points",
        24,
        lambda: service.drop_point_why("ridhi", RQ, "all", "/pages/p1"),
    ),
}


@pytest.mark.parametrize("page", list(PAGES))
def test_the_fakes_answer_one_person_on_a_full_pool(
    request: pytest.FixtureRequest, real_size_pool: None, page: str
) -> None:
    # Today's code answers here too: the freezes below are the pool, not the fakes.
    fakes, _people, ask = PAGES[page]
    request.getfixturevalue(fakes)
    assert answered_within(5, ask)


@pytest.mark.parametrize("page", list(PAGES))
def test_one_person_on_a_one_worker_pool_gets_an_answer(
    request: pytest.FixtureRequest, one_worker: ThreadPoolExecutor, page: str
) -> None:
    fakes, _people, ask = PAGES[page]
    request.getfixturevalue(fakes)
    assert answered_within(5, ask), f"{page} froze with one worker"


@pytest.mark.parametrize("page", list(PAGES))
def test_people_opening_a_cro_page_at_once_never_freeze_it(
    request: pytest.FixtureRequest, real_size_pool: None, page: str
) -> None:
    fakes, people, ask = PAGES[page]
    request.getfixturevalue(fakes)
    assert people_answered(people, ask) == people, f"{page} froze with {people} people at once"
