"""Reads side by side (modules/instagram/side_by_side.py): in order, and none left behind when one
of them fails."""

from __future__ import annotations

import threading

import pytest

from flowmerce.modules.instagram.side_by_side import together


def test_the_answers_come_in_the_order_asked() -> None:
    first_may_end = threading.Event()

    def slow() -> str:
        assert first_may_end.wait(5)
        return "slow"

    def quick() -> str:
        first_may_end.set()
        return "quick"

    assert together(slow, quick) == ["slow", "quick"]


def test_a_failed_read_leaves_no_other_read_running() -> None:
    started, may_end, ended = threading.Event(), threading.Event(), threading.Event()

    def failing() -> None:
        assert started.wait(5)
        threading.Timer(0.05, may_end.set).start()  # the other read ends after this one failed
        raise ValueError("no answer")

    def slower() -> None:
        started.set()
        assert may_end.wait(5)
        ended.set()

    with pytest.raises(ValueError, match="no answer"):
        together(failing, slower)
    assert ended.is_set()


def test_reads_inside_reads_do_not_wait_for_ever_when_one_fails() -> None:
    def failing() -> None:
        raise ValueError("no answer")

    def nested() -> list[int]:
        return together(*[lambda: 1] * 8)

    with pytest.raises(ValueError, match="no answer"):
        together(*[nested] * 8, failing)
