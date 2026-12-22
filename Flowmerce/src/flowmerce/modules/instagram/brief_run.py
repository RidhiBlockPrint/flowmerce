"""Writing one edit brief, from the clips in Dropbox to a checked plan (owner, 22 Dec 2026;
docs/plans/instagram-edit-brief.md, section 5). brief.py decides when; this does one run.

  1 copy the clips Google has not watched, one at a time   2 watch them   3 look closely
  4 Claude writes the plan   5 the rules check it, one send-back   5b another model times the key
  moments again   6 the plan is stored; the page lays it out

Google's copies are deleted when the run ends, however it ends. What is learnt about a clip is
stored at once, so Try again and the next reel do not pay for it twice.

Error strategy
  * loud: StoppedError with plain words, stored on the brief and shown on the post;
  * the recheck never stops a brief: without it every key moment says "not rechecked". The checked
    plan is stored before it, so a restart meanwhile does not pay Claude twice;
  * before every paid call the run checks, in the database, that the brief is still its own, and
    sets the call's estimate aside there. The real cost replaces it; a call that never answered
    keeps its estimate. A brief taken over (TakenOverError) spends and stores nothing more;
  * the log names the brief by number, never a link, a clip, a key or a person.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from ..seo.config import config as seo_config
from ..seo.integrations import claude, dropbox, gemini_video
from ..seo.integrations.dropbox import DropboxError
from ..seo.integrations.gemini_video import Copied, GeminiVideoError
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import brief_budget as money
from . import brief_data, brief_log, brief_plan, brief_rules
from .brief_rules import Clip
from .config import edit_brief_on

log = logging.getLogger(__name__)

Row = dict[str, Any]
MAX_SECONDS: Final = 600.0
SAY_EVERY: Final = timedelta(minutes=1)
COPYING, WATCHING, LOOKING, WRITING, RECHECKING = (
    "copying clips",
    "watching clips",
    "checking key moments",
    "writing the brief",
    "timing key moments again",
)
NOT_PAID: Final = ("rate_limit", "auth", "invalid_request", "connection")


class StoppedError(Exception):
    """The brief cannot be finished; the words are for the page."""


class TakenOverError(Exception):
    """The brief is no longer this run's: stop, and store nothing."""


@dataclass
class Run:
    """What one run knows so far."""

    row: Row
    brand: str
    logs: dict[str, Row]  # by clip code
    lengths: dict[str, float] = field(default_factory=dict)
    copies: dict[str, Copied] = field(default_factory=dict)
    at_google: list[str] = field(default_factory=list)

    @property
    def files(self) -> dict[str, Row]:
        return {c["code"]: c for c in self.row["clips"]}

    @property
    def workspace(self) -> str:
        return str(self.row["workspace_id"])


def write_brief(claimed: Row, brand: str) -> None:
    """One whole run. Whatever happens, the brief ends as ready or failed, unless it was taken
    over."""
    run = Run(claimed, brand, {})
    try:
        _know(run)
        if not _is_planned(run):
            _learn(run)
            choice, plan = _planned(run)
            _save(run, {"choice": choice, "plan": plan})  # Try again goes on from here, unpaid
        _save(run, {"state": brief_data.READY, "plan": _rechecked(run), **_ended()})
        log.info("Edit brief %s is ready.", claimed["id"])
    except TakenOverError:
        log.info("Edit brief %s was taken over; this run stopped.", claimed["id"])
    except (StoppedError, DropboxError, GeminiVideoError, brief_log.LogError, HttpError) as e:
        _failed(run, str(e))
    except claude.ClaudeError as e:
        _failed(run, f"Claude could not write the brief: {e}")
    except SupabaseError as e:
        log.error("Edit brief %s: the database refused (%s)", claimed["id"], e.state)
        _failed(run, "The database did not answer. Press Try again.")
    except Exception:
        log.exception("Edit brief %s failed unexpectedly", claimed["id"])
        _failed(run, "Something went wrong while writing the brief. Press Try again.")
    finally:
        for name in run.at_google:
            gemini_video.remove(name)


def _ended() -> Row:
    return {"step": "", "error": None, "finished_at": _now().isoformat()}


def _now() -> datetime:
    return datetime.now(UTC)


def _save(run: Run, values: Row) -> None:
    if not brief_data.save_try(run.row, values, _now()):
        raise TakenOverError
    run.row.update(values)


def _failed(run: Run, why: str) -> None:
    log.warning("Edit brief %s stopped at: %s", run.row["id"], run.row.get("step") or "the start")
    try:
        _save(run, {"state": brief_data.FAILED, **_ended(), "error": why[:400]})
    except TakenOverError, SupabaseError:
        log.warning("Edit brief %s: its failure could not be stored", run.row["id"])


def _step(run: Run, step: str) -> None:
    """Say where the run is; it stops here once the switch is off."""
    if not edit_brief_on():
        raise StoppedError("Edit briefs were switched off.")
    _save(run, {"step": step})


# ---------------------------------------------------------------------------------- paying calls
def _paid[T](run: Run, service: str, most_usd: float, call: Callable[[], tuple[T, float]]) -> T:
    """Make one paid call: set its estimate aside on the brief first, then put in the real cost.
    Afterwards the estimate stays when the call may have been charged but never answered."""
    _affordable(run, service, most_usd)
    calls = [*(run.row.get("calls") or [])]
    mine = {"at": _now().isoformat(), "service": service, "usd": round(most_usd, 6)}
    _save(run, {"calls": [*calls, {**mine, "answered": False}]})
    try:
        answer, usd = call()
    except GeminiVideoError as e:
        if not e.paid:
            _save(run, {"calls": calls})
        raise
    except claude.ClaudeError as e:
        if e.kind in NOT_PAID and not e.ambiguous:
            _save(run, {"calls": calls})
        raise
    _save(run, {"calls": [*calls, {**mine, "usd": usd, "answered": True}]})
    return answer


def _affordable(run: Run, service: str, most_usd: float) -> None:
    """Refuse a call that does not fit the week beside what the other briefs count for."""
    now = _now()
    since = money.week_start(now)
    others = [
        r
        for r in brief_data.since(since)
        if r["id"] != run.row["id"] and r["state"] != brief_data.QUEUED
    ]
    need = {money.GEMINI: 0.0, money.CLAUDE: 0.0, service: most_usd}
    mine = {"state": brief_data.FAILED, "calls": run.row.get("calls")}  # only its calls so far
    money.check([*others, mine], need, now)


def _ask_google(run: Run, q: brief_log.Question) -> Any:
    def call() -> tuple[Any, float]:
        return gemini_video.ask(q.model, q.looks, q.text, q.most_out)

    return _paid(run, money.GEMINI, q.most_usd, call)


# ------------------------------------------------------------------------ 1 to 3: know the clips
def _know(run: Run) -> None:
    """Fill `logs` and `lengths` with what earlier briefs learnt about the clips."""
    by_hash = {c["hash"]: code for code, c in run.files.items()}
    known = brief_data.logs(run.workspace, list(by_hash))
    run.logs = {by_hash[h]: r for h, r in known.items()}
    run.lengths = {code: float(r["seconds"]) for code, r in run.logs.items()}


def _is_planned(run: Run) -> bool:
    """Whether an earlier try already got a checked plan and only the recheck is left."""
    plan = run.row.get("plan")
    return plan is not None and brief_rules.still_fits(plan, _clips(run))


def _learn(run: Run) -> None:
    """Watch and look at every confirmed clip that is not known, paying only for those."""
    unwatched = [c for c in run.files if c not in run.logs]
    unlooked = [c for c in run.files if c not in run.logs or not run.logs[c]["looked"]]
    if not unlooked:
        _refuse_long(run)
        return
    _step(run, COPYING)
    for code in unwatched:
        seconds = _as_confirmed(run, code)
        if seconds:
            run.lengths[code] = seconds
    _refuse_long(run)
    _copy(run, unlooked)
    _refuse_long(run)
    if unwatched:
        _watch(run, unwatched)
    _look(run, unlooked)


def _refuse_long(run: Run) -> None:
    total = sum(run.lengths.values())
    if total > MAX_SECONDS:
        raise StoppedError(
            f"These clips last {total / 60:.1f} minutes together; at most "
            f"{MAX_SECONDS / 60:.0f} minutes fit in one brief. Leave some out."
        )


def _as_confirmed(run: Run, code: str) -> float | None:
    """The clip's length as Dropbox knows it. A file changed after a person confirmed it is not
    sent."""
    clip = run.files[code]
    now = dropbox.video_details(clip["id"])
    if now["hash"] != clip["hash"]:
        raise StoppedError(
            f"{clip['name']} was replaced after the clips were confirmed. Write a new brief and "
            "confirm the clips again."
        )
    return float(now["seconds"]) if now["seconds"] else None


def _copy(run: Run, codes: Sequence[str]) -> None:
    """Pass clips on to Google, one at a time."""
    for n, code in enumerate(codes, 1):
        if code in run.copies:
            continue
        _step(run, f"{COPYING}, {n} of {len(codes)}")
        clip = run.files[code]
        _as_confirmed(run, code)
        try:
            with dropbox.pieces(clip["id"], gemini_video.PIECE, clip["hash"]) as pieces:
                name = gemini_video.copy_in(clip["name"], clip["size"], _alive(run, pieces))
            run.at_google.append(name)
            copy = gemini_video.ready(name)
        except GeminiVideoError as e:
            raise StoppedError(f"{clip['name']}: {e} You can leave this clip out.") from e
        seconds = run.lengths.get(code) or copy.seconds
        if not seconds:
            raise StoppedError(
                f"Nobody knows how long {clip['name']} is. Leave this clip out, or save it again "
                "as an MP4."
            )
        run.lengths[code] = seconds
        run.copies[code] = Copied(copy.name, copy.uri, copy.mime, seconds)


def _alive(run: Run, pieces: Iterable[bytes]) -> Iterator[bytes]:
    """The same pieces; the brief says every minute that it is still busy, so a large clip on a slow
    line is not taken for a run that was cut off."""
    told = _now()
    for piece in pieces:
        yield piece
        if _now() - told >= SAY_EVERY:
            told = _now()
            _save(run, {})


def _watch(run: Run, codes: Sequence[str]) -> None:
    _step(run, WATCHING)
    for q in brief_log.watch_questions({c: run.copies[c] for c in codes}):
        seen = brief_log.read_watch(_ask_google(run, q), {c: run.lengths[c] for c in q.clips})
        for code, clip in seen.items():
            seconds, file_hash = run.lengths[code], run.files[code]["hash"]
            run.logs[code] = {"hash": file_hash, "seconds": seconds, "looked": False, **clip}
        _keep(run, list(seen))


def _look(run: Run, codes: Sequence[str]) -> None:
    """The close look, once for each clip."""
    _step(run, LOOKING)
    found = brief_log.windows({c: run.logs[c] for c in codes}, run.lengths)
    questions = brief_log.close_questions(found, run.logs, run.copies)
    for n, q in enumerate(questions):
        mine = found[n * brief_log.WINDOWS_A_QUESTION :][: brief_log.WINDOWS_A_QUESTION]
        times = brief_log.read_times(_ask_google(run, q), mine, run.logs)
        if not times:
            raise brief_log.LogError("Google could not time the key moments.")
        for (code, i), t in times.items():
            _set_moment(run, code, i, {**t, "close": True})
        _keep(run, q.clips)
    for code in codes:
        run.logs[code] = {**run.logs[code], "looked": True}
    _keep(run, codes)


def _set_moment(run: Run, code: str, i: int, values: Row) -> None:
    clip = run.logs[code]
    moments = [{**m, **values} if n == i else m for n, m in enumerate(clip["moments"])]
    run.logs[code] = {**clip, "moments": moments}


def _keep(run: Run, codes: Sequence[str]) -> None:
    brief_data.save_logs(run.workspace, [run.logs[c] for c in codes], _now())


# ------------------------------------------------------------------------------- 4 and 5: the plan
def _clips(run: Run) -> dict[str, Clip]:
    return {
        code: Clip(
            code,
            str(run.files[code]["name"]),
            float(clip["seconds"]),
            {f"{code}M{i}": m for i, m in enumerate(clip["moments"], 1)},
            tuple(clip["avoid"]),
        )
        for code, clip in sorted(run.logs.items(), key=lambda x: int(x[0][1:]))
    }


def _planned(run: Run) -> tuple[Row, Row]:
    """Claude's choices and the finished plan; sent back once when it breaks a rule."""
    _step(run, WRITING)
    options, words = run.row["options"], run.row["words"]
    grid = brief_rules.grid(options["seconds"], options["bpm"])
    clips = _clips(run)
    task = brief_plan.Task(
        brand=str(seo_config.brands[run.brand].name),
        words=words,
        grid=grid,
        clips=clips,
        seen={c: run.logs[c]["seen"] for c in clips},
        note=options.get("note") or "",
        change=run.row.get("change") or "",
        earlier=_earlier(run),
    )
    allowed = [words.get(f, "") for f in brief_plan.SCREEN_FIELDS]
    wrong: list[str] = []
    choice: Row | None = None
    for _ in range(2):
        choice = _ask_claude(run, task, wrong, choice)
        plan, wrong = brief_rules.built(choice, clips, grid, allowed)
        if not wrong:
            return choice, plan
        log.info("Edit brief %s: the plan broke %d rule(s)", run.row["id"], len(wrong))
    raise StoppedError(f"The plan still broke a rule after one correction: {wrong[0]}")


def _earlier(run: Run) -> Row | None:
    if not run.row.get("based_on"):
        return None
    before = brief_data.brief(run.row["based_on"])
    return before["choice"] if before else None


def _ask_claude(
    run: Run, task: brief_plan.Task, wrong: Sequence[str], answer: Mapping[str, Any] | None
) -> Row:
    def call() -> tuple[Row, float]:
        claude.take_usage()  # nothing of an earlier call on this thread is counted here
        try:
            out = brief_plan.write(task, wrong, dict(answer) if answer else None)
        except claude.ClaudeError as e:
            money.count_plan(run.brand, answered=e.kind in NOT_PAID and not e.ambiguous)
            raise
        except Exception:  # broken off in a way nobody foresaw: it may have been charged
            money.count_plan(run.brand, answered=False)
            raise
        return out, money.count_plan(run.brand, answered=True)

    return _paid(run, money.CLAUDE, money.plan_usd(), call)


# --------------------------------------------------------------------------------- 5b the recheck
def _rechecked(run: Run) -> Row:
    """The stored plan after another model timed its key moments; unchanged when that cannot be
    done."""
    plan: Row = run.row["plan"]
    asked = [
        (m["clip_code"], int(m["code"].split("M")[1]) - 1) for m in brief_rules.to_recheck(plan)
    ]
    keys = [(c, i) for c, i in asked if not run.logs[c]["moments"][i].get("checked")]
    if not keys:
        return brief_rules.retimed(plan, _clips(run))
    try:
        times = _second_times(run, keys)
    except (
        StoppedError,
        DropboxError,
        GeminiVideoError,
        brief_log.LogError,
        HttpError,
    ) as e:
        log.warning("Edit brief %s: the recheck was not done (%s)", run.row["id"], type(e).__name__)
        return {**plan, "unsure": [*plan["unsure"], f"The key moments were not rechecked: {e}"]}
    for (code, i), second in times.items():
        first = float(run.logs[code]["moments"][i]["t"])
        t, how = brief_rules.settled(first, second["t"])
        other = {"first_t": first} if how == "second" else {}
        _set_moment(run, code, i, {"t": t, "checked": how, **other})
    _keep(run, list({code for code, _ in times}))
    return brief_rules.retimed(plan, _clips(run))


def _second_times(run: Run, keys: Sequence[tuple[str, int]]) -> dict[tuple[str, int], Row]:
    _step(run, RECHECKING)
    _copy(run, list(dict.fromkeys(code for code, _ in keys)))
    question, found = brief_log.recheck_question(keys, run.logs, run.copies)
    return brief_log.read_times(_ask_google(run, question), found, run.logs)
