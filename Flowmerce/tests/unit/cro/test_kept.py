"""The few answers kept for picked dates (cro/kept.py): kept for their time, asked once by two
people at once, never more than the limit, and nothing kept after a failure."""

from __future__ import annotations

import threading
import time

import pytest

from flowmerce.modules.cro.kept import Kept


def test_an_answer_is_kept_for_its_time_and_not_after() -> None:
    clock = [0.0]
    kept: Kept[int] = Kept(3, lambda: clock[0])
    calls: list[int] = []

    def load() -> int:
        calls.append(1)
        return len(calls)

    assert [kept.get("a", load, lambda a: 10.0) for _ in range(2)] == [1, 1]
    clock[0] = 9.9
    assert kept.get("a", load, lambda a: 10.0) == 1
    clock[0] = 10.0
    assert kept.get("a", load, lambda a: 10.0) == 2
    kept.clear()
    assert kept.get("a", load, lambda a: 0.0) == 3
    assert kept.get("a", load, lambda a: 0.0) == 4  # 0 seconds: never kept


def test_only_the_newest_answers_are_kept() -> None:
    kept: Kept[str] = Kept(2, lambda: 0.0)
    for key in ("a", "b", "c"):
        kept.get(key, lambda key=key: key, lambda a: 10.0)  # type: ignore[misc]
    assert list(kept._answers) == ["b", "c"]
    kept.get("d", lambda: "d", lambda a: 0.0)  # not kept, so it pushes nothing out
    assert list(kept._answers) == ["b", "c"]


def test_a_failure_is_raised_and_not_kept() -> None:
    kept: Kept[str] = Kept(2)

    def broken() -> str:
        raise RuntimeError("no answer")

    with pytest.raises(RuntimeError):
        kept.get("a", broken, lambda a: 10.0)
    assert kept.get("a", lambda: "ok", lambda a: 10.0) == "ok"
    assert kept._loading == {}


def test_two_people_at_once_read_once() -> None:
    kept: Kept[str] = Kept(2)
    calls: list[int] = []

    def slow() -> str:
        calls.append(1)
        time.sleep(0.05)
        return "ok"

    people = [threading.Thread(target=kept.get, args=("a", slow, lambda a: 10.0)) for _ in range(5)]
    for p in people:
        p.start()
    for p in people:
        p.join()
    assert len(calls) == 1
