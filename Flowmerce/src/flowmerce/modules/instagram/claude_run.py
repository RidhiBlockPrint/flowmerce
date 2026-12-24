"""How the content engine writes one post's words with Claude in the background: the same for a
script (script.py) and a final pack (pack.py). Owner, 22 Dec 2026;
docs/plans/instagram-content-engine.md.

The row in the database is the lock (written_row.py): one try a post, and two copies of Flowmerce
never pay twice for one press. At most AT_ONCE runs talk to Claude at the same time; the rest wait.

Error strategy
  * loud, before a cent is spent: no Claude key or no brand guide on this computer (`check_set_up`);
  * a run that fails says why on the post, with Try again; what was there before stays. One cut off
    by a restart becomes Try again after 35 minutes;
  * an answer that fails a check goes back once; the better of the two is kept, also when the second
    cannot be paid for or does not arrive;
  * an answer already paid for is stored again a few times when the database does not answer.
Memory: text only, nothing kept after a run.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from ..seo.config import config as seo_config
from ..seo.integrations import claude
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseError
from . import data, engine_inputs, service, written_row

log = logging.getLogger(__name__)

Row = dict[str, Any]
SaveTry = Callable[[Row, Row], bool]
AT_ONCE: Final = 2
STORE_WAITS: Final = (2, 10, 30)  # seconds between tries to store an answer already paid for
CUT_OFF: Final = "Writing stopped half-way (Flowmerce was restarted, or the answer took too long)."

_slots = threading.BoundedSemaphore(AT_ONCE)


def check_set_up(brand: str, what: str) -> None:
    """Raise HttpError with what to do when this server cannot write a `what` ("script") at all."""
    if not claude.configured():
        raise HttpError(412, "Claude is not connected on this server.", "pending_setup")
    check_guide(brand, what)


def check_guide(brand: str, what: str) -> None:
    """Raise HttpError when the brand's guide is not on this server: nothing is written without."""
    if not engine_inputs.guide(brand):
        name = seo_config.brands[brand].name
        raise HttpError(
            412,
            f"The brand guide of {name} is not on this server, so no {what} is written: without it "
            "it would not sound like the brand.",
            "pending_setup",
        )


# ------------------------------------------------------------------------------------- starting
@dataclass(frozen=True)
class Press:
    """Somebody asking for words: the row as just read, the version on their screen (0 when there
    was no row), who and when."""

    stored: Row | None
    version: int
    by: str
    now: datetime


def claim(
    table: written_row.WrittenRow, post: Row, press: Press, order: Row, check: Callable[[], None]
) -> Row | None:
    """Check that it can be paid for, then claim the post's row; None while somebody's try is
    running: theirs is the one."""
    what = table.table.removeprefix("ig_")
    if written_row.is_writing(press.stored, press.now):
        return None
    if (press.stored or {}).get("version", 0) != press.version:
        raise service._conflict(what, press.stored or {})
    check()
    workspace = service._store_by_id(post["store_id"])["workspace_id"]
    new = {"post_id": post["id"], "workspace_id": workspace}
    claimed = table.claim(press.stored, new, order, press.by, press.now)
    if claimed is not None:
        return claimed
    fresh = table.read(post["id"])
    if written_row.is_writing(fresh, press.now):
        return None
    raise service._conflict(what, fresh or {})


def in_background(run: Callable[[Row], None], claimed: Row, what: str) -> None:
    """Run it on its own thread, so the person can leave."""
    name = f"instagram-{what}-{claimed['post_id'][:8]}"
    threading.Thread(target=run, args=(claimed,), name=name, daemon=True).start()


# -------------------------------------------------------------------------------------- one run
def run(claimed: Row, what: str, write: Callable[[Row, list[float]], None], save: SaveTry) -> None:
    """Write one claimed row; `write` notes each call's cost in the list it is given. Never raises:
    the post shows the outcome."""
    with _slots:
        spent: list[float] = []
        try:
            write(claimed, spent)
        except claude.ClaudeError as e:
            _fail(claimed, what, str(e), spent, save)
        except HttpError as e:
            _fail(claimed, what, str(e.message), spent, save)
        except SupabaseError as e:
            _fail(claimed, what, f"The database did not answer: {e.message}", spent, save)
        except Exception as e:  # noqa: BLE001 - background thread boundary; shown on the post
            log.exception("Instagram %s: writing post %s crashed", what, claimed["post_id"])
            _fail(claimed, what, f"Unexpected error: {type(e).__name__}", spent, save)


def goes_on(claimed: Row, what: str, save: SaveTry) -> bool:
    """Start the 35 minutes now; False when a newer try or a person has the row."""
    if save(claimed, {"started_at": data.now_iso()}):
        return True
    log.warning("Instagram %s: an older try for post %s stopped.", what, claimed["post_id"])
    return False


@dataclass(frozen=True)
class Written:
    """One answer: the words, whether Claude saw the product photos, and what the checks found."""

    words: Row
    seen: bool
    wrong: list[Row]


def best_of_two(
    write: Callable[[Written | None], Written], may_try_again: Callable[[], bool], label: str
) -> Written:
    """Write; send the answer back once with what was wrong; the better of the two. The first one
    stays when the second cannot be paid for or does not arrive. `label` names it in the log."""
    first = write(None)
    if not first.wrong:
        return first
    try:
        if not may_try_again():
            return first
        second = write(first)
    except (HttpError, claude.ClaudeError, SupabaseError) as e:
        log.warning("Instagram %s: no second try (%s)", label, e)
        return first
    return first if len(second.wrong) > len(first.wrong) else second


# --------------------------------------------------------------------------------------- storing
def store(claimed: Row, values: Row, what: str, save: SaveTry) -> bool:
    """Store an answer already paid for, trying again while the database does not answer: writing
    the same try twice changes nothing. False when a newer try or a person has the row."""
    for wait in STORE_WAITS:
        try:
            return _saved(claimed, values, what, save)
        except SupabaseError as e:
            log.warning(
                "Instagram %s: post %s not stored yet (%s)", what, claimed["post_id"], e.message
            )
            time.sleep(wait)
    return _saved(claimed, values, what, save)


def _saved(claimed: Row, values: Row, what: str, save: SaveTry) -> bool:
    if save(claimed, values):
        return True
    log.warning("Instagram %s: a late answer for post %s was ignored.", what, claimed["post_id"])
    return False


def cost(claimed: Row, spent: list[float]) -> float:
    """What the row has cost in all, this try included."""
    return round(float(claimed["cost_usd"] or 0) + sum(spent), 4)


def _fail(claimed: Row, what: str, message: str, spent: list[float], save: SaveTry) -> None:
    """Say on the post why nothing was written; what was there before stays."""
    log.warning("Instagram %s: post %s was not written: %s", what, claimed["post_id"], message)
    values = {
        "state": written_row.FAILED,
        "error": message[:1000],
        "cost_usd": cost(claimed, spent),
        "version": claimed["version"] + 1,
    }
    try:
        save(claimed, values)
    except SupabaseError as e:  # the row stays "writing" and counts as cut off after 35 minutes
        log.error("Instagram %s: the failure could not be stored (%s)", what, e.message)
