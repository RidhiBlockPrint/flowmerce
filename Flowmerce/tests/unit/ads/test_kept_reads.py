"""How long Ads keeps the rows that rarely change (data._small_read), with the time passed in.

When Flowmerce fills Ads itself (NEW_DB_FLOWMERCE_FILLS lists "ads"), the account row and the
team's rules are kept until a save, at most an hour (owner, 14 Dec 2026); other small rows, and
every row when the database team fills Ads, are kept five minutes.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable, Iterator
from datetime import date
from typing import Any

import pytest

from flowmerce.modules.ads import data, metrics, service

RIDHI_META = "meta:ridhi"
HOUR = 3600


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Iterator[dict[str, float]]:
    """The kept rows' time in seconds, with Flowmerce filling Ads; memory starts and ends empty."""
    now = {"t": 5_000.0}
    monkeypatch.setattr(data, "_clock", lambda: now["t"])
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "dhl,ads")
    data.forget()
    yield now
    data.forget()


class Database:
    """Counts the reads of a row and answers a new value each time."""

    def __init__(self) -> None:
        self.reads = 0

    def read(self) -> int:
        self.reads += 1
        return self.reads


def kept(key: Hashable, db: Database) -> Any:
    return data._small_read(key, None, db.read)


# ------------------------------------------------------------------------- how long
def test_the_newest_saved_day_is_kept_five_minutes(clock: dict[str, float]) -> None:
    db = Database()
    kept(("latest", RIDHI_META), db)
    clock["t"] += 299
    assert kept(("latest", RIDHI_META), db) == 1
    clock["t"] += 1  # exactly five minutes: read again
    assert kept(("latest", RIDHI_META), db) == 2


@pytest.mark.parametrize("key", [("account", RIDHI_META), ("rules", "ridhi")])
def test_the_account_and_rules_are_kept_an_hour(clock: dict[str, float], key: Hashable) -> None:
    db = Database()
    kept(key, db)
    clock["t"] += HOUR - 1
    assert kept(key, db) == 1
    clock["t"] += 1  # exactly an hour: read again
    assert kept(key, db) == 2


def test_when_the_database_team_fills_ads_the_account_is_kept_five_minutes(
    clock: dict[str, float], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NEW_DB_FLOWMERCE_FILLS", "dhl,fedex")  # no save here clears it
    db = Database()
    kept(("account", RIDHI_META), db)
    clock["t"] += 300
    assert kept(("account", RIDHI_META), db) == 2


def test_the_account_and_rules_ask_to_be_kept_under_their_own_kind(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: list[Any] = []

    def capture(key: Hashable, c: Any, read: Any) -> Any:
        asked.append(key)
        return {}

    monkeypatch.setattr(data, "_small_read", capture)
    data.account(RIDHI_META)
    data.rules("ridhi")
    assert asked == [("account", RIDHI_META), ("rules", "ridhi")]


def test_a_tests_own_client_is_never_kept(clock: dict[str, float]) -> None:
    db = Database()
    own: Any = object()
    data._small_read(("account", RIDHI_META), own, db.read)
    data._small_read(("account", RIDHI_META), own, db.read)
    assert db.reads == 2


# ------------------------------------------------------------------------- saves clear it
class OldDatabase:
    """A client for the old `ads` schema that accepts every write and answers nothing."""

    def upsert(self, *a: Any, **k: Any) -> None:
        return None

    def update(self, *a: Any, **k: Any) -> None:
        return None

    def rpc(self, *a: Any, **k: Any) -> list[dict[str, Any]]:
        return []


SAVES: dict[str, Callable[[Any], Any]] = {
    "save_account": lambda c: data.save_account({"key": RIDHI_META}, c),
    "begin_sync": lambda c: data.begin_sync(RIDHI_META, c),
    "end_sync": lambda c: data.end_sync(RIDHI_META, True, None, False, None, c),
    "mark_loaded_from": lambda c: data.mark_loaded_from(RIDHI_META, date(2025, 12, 1), c),
    "save_rules": lambda c: data.save_rules("ridhi", {"min_roas": 2.5}, "Asha", c),
}


@pytest.mark.parametrize("save", SAVES, ids=list(SAVES))
def test_every_save_of_the_account_or_rules_clears_them_within_the_hour(
    clock: dict[str, float], save: str
) -> None:
    account, rules = Database(), Database()
    kept(("account", RIDHI_META), account)
    kept(("rules", "ridhi"), rules)
    clock["t"] += 60
    SAVES[save](OldDatabase())
    assert kept(("account", RIDHI_META), account) == 2
    assert kept(("rules", "ridhi"), rules) == 2


def test_a_row_read_while_a_save_happened_is_not_kept(clock: dict[str, float]) -> None:
    reads = {"n": 0}

    def read_overtaken_by_a_sync() -> str:
        reads["n"] += 1
        if reads["n"] == 1:
            data.forget(RIDHI_META)  # the sync ends while this read is under way
            return "before the sync"
        return "after the sync"

    assert data._small_read(("account", RIDHI_META), None, read_overtaken_by_a_sync) == (
        "before the sync"
    )
    assert data._small_read(("account", RIDHI_META), None, read_overtaken_by_a_sync) == (
        "after the sync"
    )


# ------------------------------------------------------------------------- saving rules
def test_saving_rules_builds_on_the_saved_rules_not_a_kept_copy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved: list[dict[str, Any]] = []

    class Ctx:
        rules: dict[str, Any] = {}
        account = {"currency": "USD"}
        key = RIDHI_META

    monkeypatch.setattr(service, "_recent", lambda brand: Ctx())
    monkeypatch.setattr(service, "rules", lambda brand: {})
    monkeypatch.setattr(data, "rules", lambda brand, c=None: {"min_roas": 2.0})  # kept, old
    monkeypatch.setattr(data, "rules_as_saved", lambda brand, c=None: {"min_roas": 3.0})
    monkeypatch.setattr(data, "save_rules", lambda brand, values, by, c=None: saved.append(values))
    monkeypatch.setattr(data, "forget", lambda key=None: None)
    monkeypatch.setattr(metrics, "check_rule_changes", lambda changes, now: dict(changes))
    service.save_rules("ridhi", {"stop_roas": 1.4}, "owner")
    assert saved == [{"min_roas": 3.0, "stop_roas": 1.4}]  # another copy's 3.0 is not undone
