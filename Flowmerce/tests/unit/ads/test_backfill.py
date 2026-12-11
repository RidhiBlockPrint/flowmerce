"""The one-time Ads back-fill (modules/ads/backfill.py) and its command (scripts/ads_backfill.py).

No network and no database: the platforms are fakes that return a row per day, and the database
functions the back-fill calls are replaced by an in-memory account.
"""

from __future__ import annotations

import importlib.util
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

from flowmerce.modules.ads import backfill, data
from flowmerce.modules.ads.config import GoogleAccount, MetaAccount
from flowmerce.modules.ads.google_ads import KINDS
from flowmerce.modules.ads.meta import MetaError
from flowmerce.modules.shipping.supabase import SupabaseError

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "ads_backfill.py"
spec = importlib.util.spec_from_file_location("ads_backfill", SCRIPT)
assert spec and spec.loader
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)

JUNE_1 = date(2026, 6, 1)
DEC_1 = date(2025, 12, 1)


def each_day(a: date, b: date) -> list[date]:
    return [a + timedelta(days=i) for i in range((b - a).days + 1)]


class FakeMeta:
    """Meta with one ad spending 10 a day; `fail_from` makes reads from that day on refuse."""

    def __init__(self, fail_from: date | None = None) -> None:
        self.fail_from = fail_from
        self.read: list[tuple[date, date]] = []

    def daily(self, a: date, b: date) -> list[dict[str, Any]]:
        if self.fail_from and b >= self.fail_from:
            raise MetaError("rate_limited", "Meta asked to slow down.")
        self.read.append((a, b))
        return [{"ad_id": "a1", "day": d.isoformat(), "spend": 10.0} for d in each_day(a, b)]

    def close(self) -> None:
        pass


class FakeGoogle:
    """Google with one campaign spending 5 a day; every other kind splits the same spend."""

    def daily(self, kind: str, a: date, b: date) -> list[dict[str, Any]]:
        return [{"item": kind, "day": d.isoformat(), "spend": 5.0} for d in each_day(a, b)]

    def close(self) -> None:
        pass


class Store:
    """The account rows and saved days the back-fill touches."""

    def __init__(self, first_day: date | None = JUNE_1, busy: bool = False) -> None:
        self.first_day = first_day
        self.busy = busy
        self.saved: list[tuple[str, date, date, int]] = []
        self.ended: list[dict[str, Any]] = []

    def account(self, key: str, c: Any = None) -> dict[str, Any]:
        return {"key": key, "first_day": self.first_day.isoformat() if self.first_day else None}

    def begin_sync(self, key: str, c: Any = None) -> dict[str, Any] | None:
        return None if self.busy else {"key": key}

    def end_sync(
        self, key: str, ok: bool, error: str | None, full: bool, first: date | None, c: Any = None
    ) -> None:
        self.ended.append({"ok": ok, "error": error, "full": full, "first_day": first})
        if ok and first is not None and self.first_day is not None:
            self.first_day = min(self.first_day, first)  # as ads_end_sync does

    def replace_daily(
        self, key: str, a: date, b: date, rows: list[dict[str, Any]], c: Any = None
    ) -> int:
        self.saved.append(("daily", a, b, len(rows)))
        return len(rows)

    def g_replace(
        self, key: str, kind: str, a: date, b: date, rows: list[dict[str, Any]], c: Any = None
    ) -> int:
        self.saved.append((kind, a, b, len(rows)))
        return len(rows)


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Store:
    s = Store()
    for name in ("account", "begin_sync", "end_sync", "replace_daily", "g_replace"):
        monkeypatch.setattr(data, name, getattr(s, name))
    monkeypatch.setattr(data, "forget", lambda key=None: None)
    monkeypatch.setattr(backfill, "meta_account", lambda brand: MetaAccount(brand, "act_1", "t"))
    monkeypatch.setattr(
        backfill,
        "google_account",
        lambda brand: GoogleAccount(brand, "1234567890", "", "", "", "", ""),
    )
    return s


# ------------------------------------------------------------------ which days are missing
def test_missing_days_run_from_since_to_the_day_before_the_stored_history() -> None:
    assert backfill.missing_days(JUNE_1, DEC_1) == (DEC_1, date(2026, 5, 31))


def test_one_day_missing_when_since_is_the_day_before() -> None:
    assert backfill.missing_days(JUNE_1, date(2026, 5, 31)) == (
        date(2026, 5, 31),
        date(2026, 5, 31),
    )


@pytest.mark.parametrize("since", [JUNE_1, date(2026, 7, 1)])
def test_nothing_missing_when_the_history_already_reaches_since(since: date) -> None:
    assert backfill.missing_days(JUNE_1, since) is None


def test_nothing_missing_for_an_account_never_copied() -> None:
    # Its first sync loads its history; the back-fill must not invent a first day for it.
    assert backfill.missing_days(None, DEC_1) is None


# ------------------------------------------------------------------ dry run and write
def test_dry_run_reads_the_missing_days_and_writes_nothing(store: Store) -> None:
    meta = FakeMeta()
    r = backfill.backfill_meta("ridhi", date(2026, 5, 1), meta=meta)  # type: ignore[arg-type]
    assert r["state"] == "dry_run"
    assert (r["from"], r["to"]) == ("2026-05-01", "2026-05-31")
    assert r["rows"] == 31 and r["spend"] == 310.0
    assert store.saved == [] and store.ended == [] and store.first_day == JUNE_1


def test_write_saves_every_span_oldest_first_then_moves_the_first_day(store: Store) -> None:
    meta = FakeMeta()
    r = backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=meta)  # type: ignore[arg-type]
    assert r["state"] == "saved" and r["rows"] == 31
    spans = [(a, b) for _, a, b, _ in store.saved]
    assert spans[0][0] == date(2026, 5, 1) and spans[-1][1] == date(2026, 5, 31)
    assert all(len(each_day(a, b)) <= 7 for a, b in spans)  # the sync's 7-day spans
    assert store.ended == [
        {"ok": True, "error": None, "full": False, "first_day": date(2026, 5, 1)}
    ]
    assert store.first_day == date(2026, 5, 1)


def test_a_second_write_finds_nothing_missing(store: Store) -> None:
    backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=FakeMeta())  # type: ignore[arg-type]
    again = backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=FakeMeta())  # type: ignore[arg-type]
    assert again["state"] == "nothing_missing" and again["rows"] == 0


def test_a_refusal_keeps_the_first_day_and_releases_the_lock(store: Store) -> None:
    meta = FakeMeta(fail_from=date(2026, 5, 20))
    r = backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=meta)  # type: ignore[arg-type]
    assert r["state"] == "failed" and "slow down" in r["error"]
    assert r["rows"] > 0  # the spans before the refusal stay saved
    assert store.first_day == JUNE_1  # moved only when every span is saved
    assert store.ended == [
        {"ok": False, "error": "Meta asked to slow down.", "full": False, "first_day": None}
    ]


@pytest.mark.parametrize(
    ("problem", "why"),
    [
        (
            SupabaseError("network", "Supabase did not answer."),
            "The database could not be written.",
        ),
        (KeyboardInterrupt(), "The back-fill stopped before it finished."),  # stopped by hand
    ],
)
def test_any_other_stop_releases_the_lock_and_is_raised(
    store: Store, monkeypatch: pytest.MonkeyPatch, problem: BaseException, why: str
) -> None:
    def broken(key: str, a: date, b: date, rows: list[dict[str, Any]], c: Any = None) -> int:
        raise problem

    monkeypatch.setattr(data, "replace_daily", broken)
    with pytest.raises(type(problem)):
        backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=FakeMeta())  # type: ignore[arg-type]
    assert store.ended == [{"ok": False, "error": why, "full": False, "first_day": None}]
    assert store.first_day == JUNE_1


def test_a_busy_account_is_skipped_without_reading(store: Store) -> None:
    store.busy = True
    meta = FakeMeta()
    r = backfill.backfill_meta("ridhi", date(2026, 5, 1), write=True, meta=meta)  # type: ignore[arg-type]
    assert r["state"] == "locked" and meta.read == [] and store.ended == []


def test_google_saves_every_kind_and_counts_campaign_spend_once(store: Store) -> None:
    r = backfill.backfill_google("ridhi", date(2026, 5, 1), write=True, gads=FakeGoogle())  # type: ignore[arg-type]
    assert r["state"] == "saved"
    assert {kind for kind, *_ in store.saved} == set(KINDS)
    assert r["spend"] == 31 * 5.0  # not 31 * 5 * len(KINDS)
    assert store.first_day == date(2026, 5, 1)


def test_an_account_not_in_env_is_skipped(monkeypatch: pytest.MonkeyPatch, store: Store) -> None:
    monkeypatch.setattr(backfill, "google_account", lambda brand: None)
    assert backfill.backfill_google("cpc", DEC_1)["state"] == "not_configured"


# ------------------------------------------------------------------ the command
def _run(state: str) -> Any:
    def run(brand: str, since: date, *, write: bool) -> dict[str, Any]:
        return {
            "brand": brand,
            "platform": "meta",
            "state": state,
            "first_day": "2026-06-01",
            "from": since.isoformat(),
            "to": "2026-05-31",
            "rows": 3,
            "spend": 30.0,
            "error": "refused",
        }

    return run


def test_command_is_a_dry_run_unless_write_is_given(capsys: pytest.CaptureFixture[str]) -> None:
    seen: list[bool] = []

    def run(brand: str, since: date, *, write: bool) -> dict[str, Any]:
        seen.append(write)
        return _run("dry_run")(brand, since, write=write)

    assert script.main(["--since", "2025-12-01"], runs=(run,)) == 0
    assert seen and not any(seen)
    out = capsys.readouterr().out
    assert "Dry run" in out and "would save 3 rows, spend 30.00" in out


@pytest.mark.parametrize("state", ["failed", "locked"])
def test_command_exits_2_when_an_account_did_not_finish(state: str) -> None:
    assert script.main(["--since", "2025-12-01", "--write"], runs=(_run(state),)) == 2
