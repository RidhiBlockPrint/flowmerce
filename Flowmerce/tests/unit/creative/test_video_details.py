"""Creative > what happens in an ad's video (owner, 22 Dec 2026): finding the file, the money, one
reading from Dropbox to checked notes, and where the notes are used. Google, Dropbox and the
database are stand-ins; ads, files and people are made up."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from flowmerce.modules.creative import (
    config,
    creative_groups,
    products,
    prompts,
    service,
    tagging,
    video_budget,
    video_details,
    video_files,
)
from flowmerce.modules.creative.versions import NotReadyError
from flowmerce.modules.creative.video_budget import VideoError
from flowmerce.modules.seo.integrations import dropbox, gemini_video
from flowmerce.modules.seo.integrations.gemini_video import Copied, GeminiVideoError
from flowmerce.modules.seo.services import dropbox_picker
from flowmerce.modules.shipping.supabase import Page, SupabaseError

HASH = "a" * 64
INDIA = timedelta(minutes=330)
SHOTS = [
    {"from": 0, "to": 5, "seen": "Hands lay a cloth.", "text": "Guests at 7?", "said": ""},
    {"from": 5, "to": 10, "seen": "A table is set.", "text": "", "said": "Pure cotton."},
    {"from": 10, "to": 20, "seen": "The logo.", "text": "Shop now", "said": ""},
]
ANSWER = {
    "opening": "Hands lay a cloth.",
    "voice": "voiceover",
    "music": "soft",
    "ending": "Logo.",
    "shots": SHOTS,
}
ADS = {
    "11": {"name": "CR420 | V6", "format": "video", "headline": "Slow made"},
    "12": {"name": "CR420 | copy", "format": "video", "headline": "Slow made"},
    "30": {"name": "CR9 | other", "format": "video", "headline": "Slow made"},
}


class Table:
    """creative_video as PostgREST answers it."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.fails: str | None = None
        self.lost: dict[str, int] = {}  # saves that fail before (or "after") they are made

    def _check(self) -> None:
        if self.fails:
            raise SupabaseError(self.fails, "no")

    def _hits(self, params: list[tuple[str, str]]) -> list[dict[str, Any]]:
        same = [(k, v[3:]) for k, v in params if v.startswith("eq.")]
        since = [(k, v[4:]) for k, v in params if v.startswith("gte.")]
        return [
            r
            for r in self.rows
            if all(str(r[k]) == v for k, v in same) and all(str(r[k]) >= v for k, v in since)
        ]

    def select(self, table: str, params: Any, *, limit: int = 1000, **_: Any) -> Page:
        self._check()
        found = sorted(self._hits(params), key=lambda r: r["updated_at"], reverse=True)
        return Page(rows=[dict(r) for r in found][:limit], total=None)

    def insert_returning(self, table: str, row: dict[str, Any]) -> dict[str, Any]:
        self._check()
        if any((r["store"], r["ad_id"]) == (row["store"], row["ad_id"]) for r in self.rows):
            raise SupabaseError("conflict", "there")
        at = datetime.now(UTC).isoformat()
        self.rows.append({"id": f"v{len(self.rows)}", "updated_at": at, "created_at": at, **row})
        return dict(self.rows[-1])

    def update_returning(self, table: str, filters: Any, values: Any) -> list[dict[str, Any]]:
        self._check()
        if self.lost.get("skip", 0) > 0:
            self.lost["skip"] -= 1
        elif self.lost.get("before", 0) > 0:
            self.lost["before"] -= 1
            raise SupabaseError("connection_failed", "gone")
        elif self.lost.get("after", 0) > 0:
            self.lost["after"] -= 1
            for r in self._hits(filters):
                r.update(values)
            raise SupabaseError("connection_failed", "gone")
        hit = self._hits(filters)
        for r in hit:
            r.update(values)
        return [dict(r) for r in hit]


class Google:
    """Google and Dropbox: what was sent, asked and deleted."""

    def __init__(self) -> None:
        self.hash, self.seconds = HASH, 20.0
        self.answer: Any = ANSWER
        self.fails: Exception | None = None
        self.asked: list[int] = []
        self.removed: list[str] = []

    def ask(self, model: str, looks: Any, text: str, most: int) -> tuple[Any, float]:
        self.asked.append(looks[0].fps)
        if self.fails:
            raise self.fails
        return self.answer, 0.03

    @contextmanager
    def pieces(self, path: str, size: int, fingerprint: str) -> Iterator[Iterator[bytes]]:
        yield iter([b"x"])

    def copy_in(self, name: str, size: int, pieces: Any) -> str:
        assert b"".join(pieces) == b"x"
        return "files/1"


@pytest.fixture
def table(monkeypatch: pytest.MonkeyPatch) -> Table:
    for name, value in (
        ("CREATIVE_DEMO", "false"),
        ("DEMO_MODE", "false"),
        ("CREATIVE_VIDEO_DETAILS", "on"),
    ):
        monkeypatch.setenv(name, value)
    t = Table()
    monkeypatch.setattr(products, "client", lambda: t)
    monkeypatch.setattr(
        tagging,
        "store_ads",
        lambda _b, since=None, ad_ids=None: {
            i: a for i, a in ADS.items() if ad_ids is None or i in ad_ids
        },
    )
    monkeypatch.setattr(service, "_creatives", lambda *_: creative_groups.creative_by_store_ad(ADS))
    return t


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch, table: Table) -> Google:
    g = Google()
    file = {"type": "video", "name": "CR420 9.16.mp4", "path": "/Ads/CR420 9.16.mp4", "size": 9}
    monkeypatch.setattr(dropbox, "configured", lambda: True)
    monkeypatch.setattr(dropbox, "metadata", lambda p: {**file, "path": p})
    monkeypatch.setattr(dropbox, "video_details", lambda _p: {"hash": g.hash, "seconds": g.seconds})
    monkeypatch.setattr(dropbox, "pieces", g.pieces)
    monkeypatch.setattr(dropbox_picker, "root", lambda: "")
    monkeypatch.setattr(dropbox_picker, "find", lambda _q: {"entries": [file]})
    monkeypatch.setattr(gemini_video, "configured", lambda: True)
    monkeypatch.setattr(gemini_video, "copy_in", g.copy_in)
    monkeypatch.setattr(
        gemini_video, "ready", lambda n: Copied(n, "uri", "video/mp4", g.seconds or 20.0)
    )
    monkeypatch.setattr(gemini_video, "ask", g.ask)
    monkeypatch.setattr(gemini_video, "remove", lambda n: g.removed.append(n) or True)

    class Now:  # a thread that runs at once
        def __init__(self, target: Any, args: Any, **_: Any) -> None:
            self.run = lambda: target(*args)

        def start(self) -> None:
            self.run()

    monkeypatch.setattr(video_details.threading, "Thread", Now)
    monkeypatch.setattr(video_details, "STORE_WAITS", (0, 0))
    return g


def step(ad: str = "11", brand: str = "ridhi", by: str = "asha", **what: Any) -> dict[str, Any]:
    seen = video_details.page(brand, ad)["seen"]
    video_details.change(brand, {"ad": ad, "seen": seen, **what}, by)
    return video_details.page(brand, ad)


# ------------------------------------------------------------------------------ finding the file
@pytest.mark.parametrize(
    ("name", "codes"),
    [
        ("CR177_1 | Quilt", ["CR177_1", "CR177"]),
        ("CR420 | V6", ["CR420"]),
        ("RS-7.2 | Beautiful", ["RS-7.2", "RS-7"]),
        ("TC13_4 | A day", ["TC13_4", "TC13"]),
        ("Partnership Ad | someone", []),
        ("#9 Partnership Ad | Quilt", []),
        ("", []),
    ],
)
def test_an_ads_code_is_what_dropbox_is_searched_for(name: str, codes: list[str]) -> None:
    assert video_files.codes(name) == codes


def test_the_ads_own_version_comes_first_and_another_code_never() -> None:
    names = [
        "RS 07 - C - 9.16.mp4",
        "RS - 16 - 4.5.mp4",
        "Final RS-16 9.16.mp4",
        "RS - 16 - 9.16.mp4",
        "RS-160.mp4",
    ]
    files = [{"type": "video", "name": n, "path": f"/{n}"} for n in names]
    files.append({"type": "image", "name": "RS-16.png", "path": "/x"})
    found = [f["name"] for f in video_files.ranked(files, ["RS-16"])]
    assert found == ["RS - 16 - 9.16.mp4", "RS - 16 - 4.5.mp4", "Final RS-16 9.16.mp4"]
    both = [{"type": "video", "name": n, "path": n} for n in ("CR177_4 A.mp4", "CR177_1 B.mp4")]
    assert video_files.ranked(both, ["CR177_1", "CR177"])[0]["name"] == "CR177_1 B.mp4"


def test_only_a_video_of_a_sensible_size_can_be_chosen(
    google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw = {"type": "video", "name": "raw.mov", "path": "/raw.mov", "size": 501 * 1024 * 1024}
    monkeypatch.setattr(dropbox, "metadata", lambda _p: raw)
    with pytest.raises(VideoError, match="larger than 500 MB"):
        video_files.chosen("/raw.mov")
    monkeypatch.setattr(dropbox, "metadata", lambda _p: {**raw, "type": "image", "size": 5})
    with pytest.raises(VideoError, match="video file"):
        video_files.chosen("/raw.png")
    with pytest.raises(VideoError, match="not a video"):
        video_files.picture("/salary.pdf")


# ------------------------------------------------------------------------------------- the money
@pytest.mark.parametrize(("seconds", "pictures"), [(15, 5), (64, 5), (80, 3), (120, 2), (230, 1)])
def test_a_longer_video_is_looked_at_with_fewer_pictures(seconds: float, pictures: int) -> None:
    assert video_budget.pictures_for(seconds) == pictures
    assert video_budget.most_usd(seconds, pictures) <= 0.10


def test_a_video_too_long_for_its_price_is_refused() -> None:
    with pytest.raises(VideoError, match=r"4\.5 minutes"):
        video_budget.pictures_for(270)


def test_the_week_starts_on_monday_in_india() -> None:
    sunday_night = datetime(2026, 12, 20, 18, 29, tzinfo=UTC)  # 23:59 in India
    assert video_budget.week_start(sunday_night, INDIA) == datetime(
        2026, 12, 13, 18, 30, tzinfo=UTC
    )
    monday = sunday_night + timedelta(minutes=1)
    assert video_budget.week_start(monday, INDIA) == monday


def test_money_of_an_earlier_week_does_not_count() -> None:
    since = datetime(2026, 12, 20, 18, 30, tzinfo=UTC)
    calls = [
        {"at": (since - timedelta(seconds=1)).isoformat(), "usd": 1.0},
        {"at": since.isoformat(), "usd": 0.1},
    ]
    assert video_budget.spent([{"calls": calls}, {"calls": None}], since) == 0.1


def test_the_last_video_of_the_week_fits_and_the_next_does_not(google: Google) -> None:
    now = datetime.now(UTC).isoformat()
    step(file="/a.mp4")
    [row] = video_details.products.client().rows  # type: ignore[attr-defined]
    row["calls"] = [{"at": now, "usd": 2.95, "answered": True}]
    with pytest.raises(VideoError, match="limit for reading videos is used"):
        step(read=True)
    assert google.asked == [], "nothing was sent"
    assert row["state"] == "file" and len(row["calls"]) == 1, "nothing stays set aside"
    row["calls"] = [{"at": now, "usd": 2.90, "answered": True}]
    assert step(read=True)["state"] == "ready"


def test_the_other_brand_uses_the_same_week(google: Google, table: Table) -> None:
    step(brand="cpc", file="/b.mp4")
    table.rows[0]["calls"] = [{"at": datetime.now(UTC).isoformat(), "usd": 2.95}]
    step(file="/a.mp4")
    with pytest.raises(VideoError, match="limit"):
        step(read=True)


# --------------------------------------------------------------------------------- one reading
def test_a_video_goes_from_file_to_checked_notes(google: Google, table: Table) -> None:
    assert video_details.page("ridhi", "11")["files"][0]["name"] == "CR420 9.16.mp4"
    assert step(file="/a.mp4")["state"] == "file"
    out = step(read=True)
    assert out["state"] == "ready" and len(out["details"]["shots"]) == 3
    assert out["checkedBy"] is None, "Google's notes start unchecked"
    assert out["budget"]["spentUsd"] == 0.03, "the real cost took the place of the most"
    assert google.removed == ["files/1"], "Google's copy is deleted"
    assert step(check=True, by="ravi")["checkedBy"] == "ravi"


def test_a_copy_of_the_ad_has_the_same_video(google: Google, table: Table) -> None:
    step(file="/a.mp4")
    assert video_details.page("ridhi", "12")["file"]["path"] == "/a.mp4"
    assert video_details.page("ridhi", "30")["file"] is None
    step(ad="12", read=True)
    assert len(table.rows) == 1


def test_the_same_file_is_never_paid_twice(google: Google) -> None:
    step(file="/a.mp4")
    step(read=True)
    step(check=True)
    other = step(ad="30", file="/a.mp4")
    assert other["state"] == "ready" and other["details"] and other["checkedBy"] is None
    assert len(google.asked) == 1


def test_one_file_chosen_for_two_ads_is_read_once(google: Google, table: Table) -> None:
    step(file="/a.mp4")
    step(ad="30", file="/a.mp4")
    step(brand="cpc", file="/a.mp4")
    assert step(read=True)["state"] == "ready"
    assert step(ad="30", read=True)["details"] and step(brand="cpc", read=True)["details"]
    assert len(google.asked) == 1


def test_a_file_being_read_for_another_ad_is_not_read_again(google: Google, table: Table) -> None:
    step(file="/a.mp4")
    step(ad="30", file="/a.mp4")
    table.rows[0].update(state="reading", updated_at=datetime.now(UTC).isoformat())
    with pytest.raises(VideoError, match="same file for another ad"):
        step(ad="30", read=True)
    assert google.asked == [] and table.rows[1]["calls"] == []


def test_a_file_moved_in_dropbox_keeps_its_notes_and_check(google: Google) -> None:
    step(file="/a.mp4")
    step(read=True)
    step(check=True)
    out = step(file="/new/a.mp4")
    assert (out["file"]["path"], out["checkedBy"], out["state"]) == (
        "/new/a.mp4",
        "asha",
        "ready",
    )


def test_a_file_gone_from_its_place_says_to_choose_again(
    google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    step(file="/a.mp4")

    def gone(_p: str) -> None:
        raise dropbox.DropboxError("No such file.", "path")

    monkeypatch.setattr(dropbox, "video_details", gone)
    out = step(read=True)
    assert "no longer at its place" in out["error"] and out["budget"]["spentUsd"] == 0


def test_a_refused_reading_after_a_cut_off_one_does_not_look_busy(
    google: Google, table: Table
) -> None:
    step(file="/a.mp4")
    old = datetime.now(UTC) - video_details.CUT_OFF_AFTER - timedelta(seconds=1)
    spent = [{"at": datetime.now(UTC).isoformat(), "usd": 2.95}]
    table.rows[0].update(state="reading", calls=spent, updated_at=old.isoformat())
    table.rows.append({**table.rows[0], "id": "x", "ad_id": "99", "file_hash": "z" * 64})
    table.rows[1].update(state="ready", updated_at=datetime.now(UTC).isoformat())
    with pytest.raises(VideoError, match="limit"):
        step(read=True)
    out = video_details.page("ridhi", "11")
    assert out["state"] == "failed" and "cut off" in out["error"]


@pytest.mark.parametrize("lost", ["before", "after"])
def test_a_paid_answer_survives_a_short_database_failure(
    google: Google, table: Table, lost: str
) -> None:
    step(file="/a.mp4")
    # claim, still ours, just before the question; then the save of the answer is lost
    table.lost = {"skip": 3, lost: 1}
    out = step(read=True)
    assert out["state"] == "ready" and out["budget"]["spentUsd"] == 0.03
    assert len(google.asked) == 1 and table.lost[lost] == 0


def test_a_lost_answer_of_the_database_does_not_leave_the_reading_running(
    google: Google, table: Table
) -> None:
    google.answer = {}
    step(file="/a.mp4")
    table.lost = {"skip": 3, "after": 1}
    out = step(read=True)
    assert out["state"] == "failed" and "could not be used" in out["error"]


@pytest.mark.parametrize("step_no", [1, 2, 3])
@pytest.mark.parametrize("lost", ["before", "after"])
def test_one_lost_answer_of_the_database_at_any_step_costs_nothing_extra(
    google: Google, table: Table, step_no: int, lost: str
) -> None:
    step(file="/a.mp4")
    table.lost = {"skip": step_no, lost: 1}
    out = step(read=True)
    assert out["state"] == "ready" and out["budget"]["spentUsd"] == 0.03
    assert len(google.asked) == 1


def test_a_database_gone_before_the_question_asks_and_costs_nothing(
    google: Google, table: Table
) -> None:
    step(file="/a.mp4")
    table.lost = {"skip": 2, "before": 3}
    out = step(read=True)
    assert out["state"] == "failed" and google.asked == []
    assert out["budget"]["spentUsd"] == 0


def test_notes_that_arrive_while_the_reading_is_claimed_are_used(
    google: Google, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    step(file="/a.mp4")
    step(ad="30", file="/a.mp4")
    keep = video_details._keep

    def other_reading_ends_first(row: Any, values: Any) -> Any:
        done = keep(row, values)
        table.rows[0].update(state="ready", seconds=30.0, details={"opening": "x", "shots": []})
        return done

    monkeypatch.setattr(video_details, "_keep", other_reading_ends_first)
    out = step(ad="30", read=True)
    assert out["state"] == "ready" and google.asked == []
    assert table.rows[1]["calls"] == []


def test_another_file_takes_the_old_notes_away_but_not_their_cost(
    google: Google, table: Table
) -> None:
    step(file="/a.mp4")
    step(read=True)
    step(check=True)
    assert step(file="/a.mp4")["checkedBy"] == "asha", "the same file changes nothing"
    google.hash = "b" * 64
    out = step(file="/b.mp4")
    assert (out["state"], out["details"], out["checkedBy"]) == ("file", None, None)
    assert out["budget"]["spentUsd"] == 0.03


@pytest.mark.parametrize(
    ("failure", "cost"),
    [
        (GeminiVideoError("Google refused."), 0.0),
        (GeminiVideoError("No answer.", paid=True), 0.10),
    ],
)
def test_a_failed_reading_says_why_and_counts_what_may_be_charged(
    google: Google, failure: Exception, cost: float
) -> None:
    google.fails = failure
    step(file="/a.mp4")
    out = step(read=True)
    assert (out["state"], out["error"]) == ("failed", str(failure))
    assert out["budget"]["spentUsd"] == cost and google.removed == ["files/1"]
    google.fails = None
    assert step(read=True)["state"] == "ready", "Read again works"


@pytest.mark.parametrize("answer", [None, [], {}, {"shots": [{"from": 3, "to": 2, "seen": "x"}]}])
def test_notes_that_cannot_be_used_are_paid_and_said(google: Google, answer: Any) -> None:
    google.answer = answer
    step(file="/a.mp4")
    out = step(read=True)
    assert out["state"] == "failed" and "could not be used" in out["error"]
    assert out["budget"]["spentUsd"] == 0.03


def test_a_file_replaced_after_it_was_chosen_is_not_sent(google: Google) -> None:
    step(file="/a.mp4")
    google.hash = "c" * 64
    out = step(read=True)
    assert out["state"] == "failed" and "replaced in Dropbox" in out["error"]
    assert google.asked == [] and out["budget"]["spentUsd"] == 0


def test_two_people_cannot_overwrite_or_read_at_once(google: Google, table: Table) -> None:
    old = step(file="/a.mp4")["seen"]
    table.rows[0]["updated_at"] = datetime.now(UTC).isoformat()
    with pytest.raises(VideoError, match="changed by somebody else"):
        video_details.change("ridhi", {"ad": "11", "seen": old, "read": True}, "ravi")
    table.rows[0]["state"] = "reading"
    with pytest.raises(VideoError, match="watching this video now"):
        step(read=True)


def test_a_reading_that_was_cut_off_can_be_started_again(google: Google, table: Table) -> None:
    step(file="/a.mp4")
    before = datetime.now(UTC) - video_details.CUT_OFF_AFTER - timedelta(seconds=1)
    table.rows[0].update(state="reading", updated_at=before.isoformat())
    out = video_details.page("ridhi", "11")
    assert out["state"] == "failed" and "cut off" in out["error"]
    assert step(read=True)["state"] == "ready"


def test_a_reading_taken_over_spends_and_stores_nothing(google: Google, table: Table) -> None:
    step(file="/a.mp4")
    claimed = dict(table.rows[0])
    table.rows[0]["updated_at"] = datetime.now(UTC).isoformat()
    video_details.read(claimed, "ridhi")
    assert google.asked == [] and table.rows[0]["state"] == "file"


def test_switching_off_stops_a_reading_before_it_costs(
    google: Google, monkeypatch: pytest.MonkeyPatch
) -> None:
    step(file="/a.mp4")
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", "")
    assert step(read=True)["error"] == "Video notes were switched off."
    assert google.asked == []


def test_steps_out_of_order_are_refused(google: Google) -> None:
    with pytest.raises(VideoError, match="Choose the video file first"):
        step(read=True)
    step(file="/a.mp4")
    with pytest.raises(VideoError, match="no notes to check"):
        step(check=True)
    with pytest.raises(products.NotFoundError):
        step(ad="77", file="/a.mp4")


def test_a_missing_table_names_its_sql_file(google: Google, table: Table) -> None:
    table.fails = "schema_missing"
    with pytest.raises(NotReadyError, match=r"creative_video_details\.sql"):
        video_details.page("ridhi", "11")


def test_who_only_looks_is_shown_no_dropbox_files(google: Google) -> None:
    assert video_details.page("ridhi", "11", may_choose=False)["files"] == []


# ------------------------------------------------------------------------------- Google's answer
def test_the_answer_is_kept_in_order_and_inside_the_video() -> None:
    shots = [
        {"from": 8, "to": 99, "seen": "late", "text": None},
        {"from": -1, "to": 2, "seen": " first\n shot ", "text": "x" * 900, "said": 5},
        {"from": 3, "to": 4, "seen": ""},
        "nonsense",
    ]
    out = video_details.clean({"shots": shots, "opening": ["no"], "extra": 1}, 10.0)
    assert [(s["from"], s["to"], s["seen"]) for s in out["shots"]] == [
        (0.0, 2.0, "first shot"),
        (8.0, 10.0, "late"),
    ]
    assert len(out["shots"][0]["text"]) == 400 and out["shots"][0]["said"] == ""
    assert out["opening"] == "" and "extra" not in out


# ----------------------------------------------------------------------- where the notes are used
def winners(part: str | None = "p2") -> dict[str, Any]:
    gap = {"part": part} if part else None
    card = {"adId": "12", "adIds": ["12", "11"], "video": {"gap": gap}}
    return {"source": "live", "cards": [card, {"adId": "30", "adIds": ["30"], "video": None}]}


def test_winners_say_what_was_on_screen_where_viewers_left(google: Google) -> None:
    step(file="/a.mp4")
    step(read=True)
    kept = winners()
    out = video_details.on_winners("ridhi", kept)
    notes = out["cards"][0]["notes"]
    assert notes["left"] == {"from": 5.0, "to": 10.0, "seen": ["A table is set."]}
    assert (notes["state"], notes["checked"], notes["opening"]) == (
        "ready",
        False,
        "Hands lay a cloth.",
    )
    assert out["cards"][1]["notes"] is None and out["videoDetails"] is True
    assert "adIds" not in out["cards"][0] and "adIds" in kept["cards"][0], "the kept one stays"
    assert video_details.on_winners("ridhi", winners(None))["cards"][0]["notes"]["left"] is None


def test_winners_work_without_the_notes(
    google: Google, table: Table, monkeypatch: pytest.MonkeyPatch
) -> None:
    table.fails = "schema_missing"
    assert video_details.on_winners("ridhi", winners())["cards"][0]["notes"] is None
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", "")
    monkeypatch.setattr(products, "client", lambda: pytest.fail("read while off"))
    off = video_details.on_winners("ridhi", winners())
    assert off["videoDetails"] is False and "adIds" not in off["cards"][0]
    assert video_details.of_original("ridhi", "11") is None and video_details.told("ridhi") == []


def test_a_brief_shows_the_original_shot_by_shot(google: Google, table: Table) -> None:
    assert video_details.of_original("ridhi", "11") is None
    step(file="/a.mp4")
    assert video_details.of_original("ridhi", "11") is None, "no notes yet"
    step(read=True)
    shown = video_details.of_original("ridhi", "12")
    assert shown and shown["seconds"] == 20.0 and shown["checked"] is False
    assert "calls" not in shown, "no money on a brief"
    table.fails = "connection_failed"
    assert video_details.of_original("ridhi", "11") is None, "the brief still opens"


def test_claude_is_told_only_what_a_person_checked(google: Google) -> None:
    step(file="/a.mp4")
    step(read=True)
    assert video_details.told("ridhi") == []
    assert "<our_videos>" not in prompts.agent_prompt([], [], [], [], "ridhi")
    step(check=True)
    for asked in (prompts.agent_prompt([], [], [], [], "ridhi"), prompts.pack_prompt({}, "ridhi")):
        assert '0-5s Hands lay a cloth. [on screen: "Guests at 7?"]' in asked


def test_ads_without_a_headline_share_tags_only_under_the_same_name() -> None:
    def of(name: str, headline: str | None) -> str:
        return creative_groups.creative_of(name, "image", headline)

    assert of("CR251 | Rectangle | 16-Oct", None) != of("CR251 | Rectangle | 07-Dec", "")
    assert of("CR251 | Rectangle | 16-Oct", None) == of("cr251 | Rectangle | 16-Oct", "")
    assert of("CR251 | Rectangle | 16-Oct", "Slow") == of("CR251 | Rectangle | 07-Dec", "slow")


@pytest.mark.parametrize(("value", "on"), [("", False), ("off", False), ("on", True)])
def test_the_switch(monkeypatch: pytest.MonkeyPatch, value: str, on: bool) -> None:
    monkeypatch.setenv("CREATIVE_VIDEO_DETAILS", value)
    assert config.video_details_on() is on
