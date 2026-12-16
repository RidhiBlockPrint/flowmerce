"""CRO Homepage ideas, phase B: Claude's weekly ideas for our homepage, held to evidence (owner's
"Haan, (a) banao", 14 Dec 2026; docs/plans/cro-homepage-ideas.md section 17).

Once a week, after a store's weekly homepage read is complete (homepage_ideas.read_week), and when
the team presses "Make new ideas" (at most once a day per store), Claude gets:
* the newest good read of our homepage and of each watched brand (the last READ_DAYS days): each
  section's headings, buttons, prices and the start of its text;
* "They do it, we don't" (homepage_signals.gaps) over those reads;
* our homepage's own figures (GA4 and Clarity, from the newest stored week), each with a short name
  (`our_figures`), so the answer can be checked against them;
* the team's marks: what we did and what is not for us.
No customer data is sent: the reads are public page text and the figures are totals.

Claude answers at most MAX_IDEAS ideas. `check` then keeps only ideas that:
* quote at least one watched brand that was read (not us), and every quote is really in that
  brand's stored words, as whole words (spaces, capitals, double quote marks and invisible marks
  ignored; at least MIN_QUOTE_WORDS words and MIN_QUOTE_CHARS characters). This stops made-up
  quotes; it cannot tell a strong idea from a weak one built on true words;
* name at least one of our figures, and every figure matches the stored one (to FIGURE_SLACK);
* measure the result with something Flowmerce reads (MEASURES); a next-page share names one of the
  pages in our figures;
* are not about a signal the team already marked "We did this" or "Not for us";
* promise no delivery date: no order-by date, shipping cut-off or delivery in time for Christmas
  (owner, 9 Dec 2026, until a real date is set from the shipping times; the signal `order_by` and
  any idea worded that way, DEADLINE_WORDS, are dropped as "order_by_promise").
Dropped ideas are counted by reason in the log and on the page, never shown.

The answer is saved in the newest stored week's row (cro_homepage_idea.ideas, an object with
`items`; `cost_usd` adds up the week's calls). An idea about one of the ten signals carries that
signal's key, so its "We did this" / "Not for us" is the same mark as in "They do it, we don't";
another idea's key is `idea-<made, UTC YYYYMMDDHHMMSS>-<n>`, new each time ideas are made, so a
mark never moves to a different idea (homepage_ideas.mark accepts both).

Behind CRO_HOMEPAGE_IDEAS (off by default, because it spends money; it also needs
CRO_HOMEPAGE_READ). Cost: one Claude call per store per week, through SEO & Blog's Claude
connection and its budget (`seo/services/ai_budget.py`, kind KIND), about $0.10-0.15 a call.

Error strategy: the button fails loudly before anything is spent (either switch off, Claude not
set up, already made or tried today, too few brands read, no figures, the week's budget used up);
pressed while ideas are being made, it answers that they are. Falls back quietly (logged): the
weekly call when not ready (too few brands, no figures: that week gets no ideas by itself; the
button can ask once it is ready), while the button's call runs, over budget or Claude failing (the
error is kept with the week's row and shown in Updates; the last ideas made stay on the page; not
tried again that week, so a failure never spends twice). Log only: the cost and the dropped
ideas.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from collections import Counter
from datetime import UTC, date, datetime, timedelta
from typing import Any, Final

from ..seo.config import config
from ..seo.integrations import claude
from ..seo.services import ai_budget
from ..seo.util import HttpError
from ..shipping.supabase import SupabaseClient, SupabaseError
from . import clarity, data, homepage_ideas, homepage_read, homepage_signals
from .config import STORE_BRAND, cro_client, store_for, switch_on

log = logging.getLogger(__name__)

KIND: Final = "cro_homepage"  # the Claude budget's kind (ai_budget.ESTIMATE_USD)
MAX_IDEAS: Final = 5
MIN_BRANDS: Final = 2  # watched brands read before ideas are asked for
MIN_QUOTE_WORDS: Final = 2
MIN_QUOTE_CHARS: Final = 8
FIGURE_SLACK: Final = 0.1  # a quoted figure may differ from the stored one by this much (rounding)
# Owner, 9 Dec 2026: no order-by date or Christmas delivery promise in anything Flowmerce writes,
# until a real date is set from the shipping times (printed items and quilts cannot arrive by 24
# Dec). Claude is told so, and an idea that still says it is dropped. Brands' quotes may say it:
# only our ideas' own words are checked. Same rule as Creative's claims guard
# (creative/version_words.py), plus "order-by", cut-off and deadline wording.
NO_PROMISE_SIGNAL: Final = "order_by"
# A date, weekday, month, holiday or a blank to fill in ("Dec __", "[date]"): "arrive by phone",
# "in order by price" or "delivered by DHL" are not promises (reviewer, 16 Dec 2026).
_WHEN: Final = (
    r"(?:(?:the\s+)?\d{1,2}(?:st|nd|rd|th)?\b|\[|_"
    r"|(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
    r"|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?"
    r"|(?:mon|tues|wednes|thurs|fri|satur|sun)day\b|christmas\b|xmas\b|the\s+holidays?\b"
    r"|thanksgiving\b|hanukkah\b|new\s+year)"
)
DEADLINE_WORDS: Final = re.compile(
    r"\b(?:order|ship|shop)-by\b|\bship\s+by\s+date\b"
    r"|\b(?:order|shop|buy|ship(?:s|ped)?|arrive[sd]?|deliver(?:s|ed|y)?|get\s+it)\s+(?:by|before)\s+"
    + _WHEN
    + r"|\b(?:arrive[sd]?|deliver(?:s|ed|y)?|ship(?:s|ped)?|get\s+it|ready)\s+in\s+time\b"
    r"|\bin\s+time\s+for\s+(?:christmas|xmas|the\s+holidays?|thanksgiving|hanukkah)\b"
    r"|\blast\s+(?:day|date|chance)\s+to\s+(?:order|ship|buy)\b"
    r"|\blast\s+(?:shipping|order(?:ing)?|delivery)\s+(?:day|date)\b"
    r"|\bdeadlines?\b|\bcut[\s-]?off\s+date\b"
    r"|\b(?:christmas|xmas|holiday|shipping|order|delivery)\s+cut[\s-]?offs?\b"
    r"|\bchristmas\s+delivery\b|\bbefore\s+christmas\b",
    re.I,
)
OWN_WORDS: Final = ("title", "where", "change", "why", "confidence_why")
READ_DAYS: Final = 28  # each site's newest good read from the last four weeks
SECTIONS_SENT: Final = 20  # sections per homepage sent to Claude
MEASURES: Final = ("home_order_rate", "next_page_share", "scroll")
CONFIDENCE: Final = ("high", "medium", "low")
DEVICE_NAMES: Final = {"mobile": "phone", "desktop": "computer"}
EFFORT: Final = "medium"
MAX_TOKENS: Final = 16000
TEXT_MAX: Final = {"title": 120, "where": 160, "change": 600, "why": 400, "confidence_why": 300}

_running: set[str] = set()
_lock = threading.Lock()


class IdeasError(ValueError):
    """Ideas cannot be asked for now; the message says why and what to do."""


def switched_on() -> bool:
    """CRO_HOMEPAGE_IDEAS=on (or true, 1, yes): Claude's homepage ideas are made (off by default,
    as it spends money)."""
    return switch_on("CRO_HOMEPAGE_IDEAS")


# ----------------------------------------------------------------------------- pure
def _pct(x: Any) -> float:
    return round(float(x) * 100, 1)


def our_figures(figures: dict[str, Any] | None) -> dict[str, float]:
    """Our homepage's stored figures as name -> value, the names Claude must quote (pure). Shares
    and rates are percentages with one decimal."""
    out: dict[str, float] = {}
    f = figures or {}
    ga4 = f.get("ga4") or {}
    clarity_devices = (f.get("clarity") or {}).get("devices") or {}
    for device, name in DEVICE_NAMES.items():
        v = (ga4.get("visits") or {}).get(device) or {}
        if v.get("home_rate") is not None:
            out[f"{name}.home_order_rate_pct"] = _pct(v["home_rate"])
        if v.get("store_rate") is not None:
            out[f"{name}.store_order_rate_pct"] = _pct(v["store_rate"])
        if v.get("home_visits"):
            out[f"{name}.home_visits"] = float(v["home_visits"])
        for p in ((ga4.get("next") or {}).get(device) or {}).get("pages") or []:
            if p.get("share") is not None and p.get("path"):
                out[f"{name}.next_share_pct:{p['path']}"] = _pct(p["share"])
        cl = clarity_devices.get(device) or {}
        if cl.get("scroll") is not None:
            out[f"{name}.scroll_pct"] = round(float(cl["scroll"]), 1)
        for problem in ("quick_backs", "script_errors"):
            rate = ((cl.get("problems") or {}).get(problem) or {}).get("rate")
            if rate is not None:
                out[f"{name}.{problem}_pct"] = _pct(rate)
    return out


# double quote marks are left out (a quote may or may not copy them); the rest made plain
_MARKS = str.maketrans(
    {
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": "",
        "\u201d": "",
        '"': "",
        "\u2013": "-",
        "\u2014": "-",
        "\u00a0": " ",
        "\u200b": "",
        "\u00ad": "",
        "\ufeff": "",
    }
)
_EDGES = re.compile(r"^[\s\"'.,;:!?\u2026-]+|[\s\"'.,;:!?\u2026-]+$")


def words_of(text: Any) -> str:
    """Text as the evidence check compares it: double quote marks left out, dashes made plain,
    spaces collapsed, capitals ignored, punctuation and '...' trimmed at the ends (pure)."""
    plain = " ".join(str(text or "").translate(_MARKS).split()).casefold()
    return _EDGES.sub("", plain)


def _has(part: str, quote: str) -> bool:
    """Whether `quote` is in `part` as whole words (pure): "ee shipping" is not found in
    "free shipping"."""
    return re.search(r"(?<!\w)" + re.escape(quote) + r"(?!\w)", part) is not None


def site_words(sections: list[dict[str, Any]]) -> list[str]:
    """A homepage's stored words, one entry per text, heading, button and price (pure)."""
    out: list[str] = []
    for s in sections:
        parts = [s.get("text")] + list(s.get("headings") or []) + list(s.get("buttons") or [])
        parts += list(s.get("prices") or [])
        out += [w for p in parts if (w := words_of(p))]
    return out


def _sections_sent(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        {
            "n": i + 1,
            "part": "top bar" if s.get("role") == "top_bar" else str(s.get("kind") or "section"),
            "headings": list(s.get("headings") or []),
            "buttons": list(s.get("buttons") or []),
            "prices": list(s.get("prices") or []),
            "text": str(s.get("text") or ""),
        }
        for i, s in enumerate(sections[:SECTIONS_SENT])
    ]


def facts(
    store_name: str,
    ours: str,
    reads: dict[str, dict[str, Any]],
    figures: dict[str, float],
    marks: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """What Claude is given (pure): the homepages read, the signal table, our named figures and the
    team's marks. `reads` is each site's newest good read (site -> row with sections)."""
    views = [
        {
            "site": site,
            "is_ours": site == ours,
            "status": "read",
            "week_start": str(r.get("week_start")),
            "signals": homepage_signals.signals(list(r.get("sections") or [])),
        }
        for site, r in reads.items()
    ]
    gaps = homepage_signals.gaps(views)
    mine = reads.get(ours)
    return {
        "store": store_name,
        "our_homepage": {
            "site": ours,
            "sections": _sections_sent(list(mine.get("sections") or [])) if mine else [],
        },
        "brands": [
            {
                "site": site,
                "read_week": str(r.get("week_start")),
                "sections": _sections_sent(list(r.get("sections") or [])),
            }
            for site, r in reads.items()
            if site != ours
        ],
        "signals": [
            {
                "key": r["key"],
                "label": r["label"],
                "we_show_it": (r["ours"] or {}).get("words"),
                "brands": [{"site": b["site"], "words": b["words"]} for b in r["brands"]],
            }
            for r in gaps["rows"]
        ],
        "our_figures": figures,
        "marked_done": [
            {"key": k, "label": m.get("label"), "live": m.get("live"), "note": m.get("note")}
            for k, m in marks.items()
            if m.get("state") == "done"
        ],
        "marked_not_for_us": [
            {"key": k, "label": m.get("label")}
            for k, m in marks.items()
            if m.get("state") == "not_for_us"
        ],
    }


SYSTEM = """You are a conversion (CRO) specialist for a small online shop of hand block printed \
home textiles (tablecloths, napkins, quilts, pillow covers) that sells to the United States.

You get our homepage and the homepages of brands we watch, as read this month from their public \
pages (each section's headings, buttons, prices and the start of its text), a table of ten things \
a homepage can do to sell and which brands do them, our homepage's own figures and what the team \
already did or turned down.

Suggest at most 5 changes to OUR homepage, the most money at stake first. Rules:
- Every idea copies, word for word, at least one short quote (2 to 12 words) from a watched \
brand's homepage as given to you: in `evidence`, the brand's site exactly as given and its words \
exactly as written there. Never quote our own site as evidence. Never paraphrase a quote.
- Every idea names at least one of our figures in `figures`: the name exactly as given in \
our_figures and its value exactly as given. Explain in `why` how that figure makes the change \
worth doing for us.
- `where` names the place on our homepage in our own terms: the top bar, or section n with its \
heading as given in our_homepage.
- `change` says exactly what to put there, in one to three plain sentences a shop owner can act \
on.
- `measure`: "home_order_rate" (how many visits that start on the homepage order), \
"next_page_share" with `page` set to one of the page paths in our_figures (the share of homepage \
visitors who open that page next), or "scroll" (how far down visitors scroll). `page` is "" \
unless the measure is next_page_share.
- `signal`: the key of the signal the idea is about, or "other".
- Nothing generic: no idea without a brand that does it and a figure of ours behind it. Nothing \
that needs setup or data you cannot see. Do not suggest what marked_done or marked_not_for_us \
already covers.
- A brand showing something is a sign it may work, not proof; say how sure you are and why in \
plain words.
- Never suggest an order-by date, a last day to order, a shipping cut-off or deadline, or any \
promise that an order arrives by Christmas, the holidays or a date: we have set no such date and \
our shipping times cannot promise one. Never use the order_by signal."""


def schema() -> dict[str, Any]:
    """The answer's shape (structured output)."""
    keys = [s.key for s in homepage_signals.SIGNALS] + ["other"]

    def text() -> dict[str, str]:
        return {"type": "string"}

    evidence = {
        "type": "object",
        "additionalProperties": False,
        "required": ["site", "words"],
        "properties": {"site": text(), "words": text()},
    }
    figure = {
        "type": "object",
        "additionalProperties": False,
        "required": ["name", "value"],
        "properties": {"name": text(), "value": {"type": "number"}},
    }
    measure = {
        "type": "object",
        "additionalProperties": False,
        "required": ["kind", "page"],
        "properties": {"kind": {"type": "string", "enum": list(MEASURES)}, "page": text()},
    }
    idea = {
        "type": "object",
        "additionalProperties": False,
        "required": [
            "title",
            "where",
            "change",
            "signal",
            "evidence",
            "figures",
            "why",
            "measure",
            "confidence",
            "confidence_why",
        ],
        "properties": {
            "title": text(),
            "where": text(),
            "change": text(),
            "signal": {"type": "string", "enum": keys},
            "evidence": {"type": "array", "items": evidence},
            "figures": {"type": "array", "items": figure},
            "why": text(),
            "measure": measure,
            "confidence": {"type": "string", "enum": list(CONFIDENCE)},
            "confidence_why": text(),
        },
    }
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["ideas"],
        "properties": {"ideas": {"type": "array", "items": idea}},
    }


def prompt(f: dict[str, Any]) -> str:
    """The user message: the facts as JSON (pure)."""
    return (
        "Here is this week's material. Answer with at most 5 ideas for our homepage.\n\n"
        + json.dumps(f, ensure_ascii=False, separators=(",", ":"))
    )


def _problem(
    idea: dict[str, Any],
    words: dict[str, list[str]],
    ours: str,
    figures: dict[str, float],
    marked: set[str],
) -> str | None:
    """Why an idea fails the evidence check, or None (pure)."""
    if promises_delivery(idea):
        return "order_by_promise"
    evidence = idea.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        return "no_brand"
    for e in evidence:
        site = homepage_read.clean_host((e or {}).get("site")) if isinstance(e, dict) else ""
        quote = words_of((e or {}).get("words")) if isinstance(e, dict) else ""
        if site == ours:
            return "own_site"
        if site not in words:
            return "brand_not_read"
        if len(quote.split()) < MIN_QUOTE_WORDS or len(quote) < MIN_QUOTE_CHARS:
            return "short_quote"
        if not any(_has(part, quote) for part in words[site]):
            return "quote_not_found"
    quoted = idea.get("figures")
    if not isinstance(quoted, list) or not quoted:
        return "no_figure"
    for q in quoted:
        name = str((q or {}).get("name") or "") if isinstance(q, dict) else ""
        if name not in figures:
            return "unknown_figure"
        try:
            value = float(q.get("value"))
        except TypeError, ValueError:
            return "figure_mismatch"
        if abs(value - figures[name]) > FIGURE_SLACK + 1e-9:
            return "figure_mismatch"
    m = _dict(idea.get("measure"))
    kind = m.get("kind")
    if kind == "next_page_share":
        if not any(n.endswith(f".next_share_pct:{m.get('page')}") for n in figures):
            return "bad_measure"
    elif kind == "scroll":
        if not any(n.endswith(".scroll_pct") for n in figures):
            return "bad_measure"
    elif kind == "home_order_rate":
        if not any(n.endswith(".home_order_rate_pct") for n in figures):
            return "bad_measure"
    else:
        return "bad_measure"
    signal = idea.get("signal")
    if signal != "other" and signal not in {s.key for s in homepage_signals.SIGNALS}:
        return "bad_signal"
    if signal in marked:
        return "marked"
    if idea.get("confidence") not in CONFIDENCE:
        return "bad_confidence"
    return None


def promises_delivery(idea: dict[str, Any]) -> bool:
    """Whether an idea is about, or worded as, an order-by date or delivery promise (pure)."""
    if idea.get("signal") == NO_PROMISE_SIGNAL:
        return True
    return any(DEADLINE_WORDS.search(str(idea.get(k) or "")) for k in OWN_WORDS)


def check(
    answer: Any,
    words: dict[str, list[str]],
    ours: str,
    figures: dict[str, float],
    marked: set[str],
    made: str,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """The ideas that pass the evidence check, cleaned and keyed, and the dropped ones counted by
    reason (pure). `words` holds the stored words of each site read; `marked` the signal keys
    already marked done or not for us; `made` (UTC YYYYMMDDHHMMSS) makes the other ideas' keys
    new each time ideas are made."""
    ideas = answer.get("ideas") if isinstance(answer, dict) else None
    kept: list[dict[str, Any]] = []
    dropped: Counter[str] = Counter()
    seen: set[str] = set()
    for raw in ideas if isinstance(ideas, list) else []:
        if not isinstance(raw, dict):
            dropped["not_an_idea"] += 1
            continue
        why = _problem(raw, words, ours, figures, marked)
        signal = str(raw.get("signal"))
        if why is None and signal != "other" and signal in seen:
            why = "repeated"
        if why is None and len(kept) >= MAX_IDEAS:
            why = "too_many"
        if why is not None:
            dropped[why] += 1
            continue
        seen.add(signal)
        m = raw["measure"]
        kept.append(
            {
                "key": signal if signal != "other" else f"idea-{made}-{len(kept) + 1}",
                "signal": signal,
                **{k: " ".join(str(raw.get(k) or "").split())[:n] for k, n in TEXT_MAX.items()},
                "evidence": [
                    {
                        "site": homepage_read.clean_host(e["site"]),
                        "words": " ".join(str(e["words"]).split())[:300],
                    }
                    for e in raw["evidence"][:3]
                ],
                "figures": [
                    {"name": str(q["name"]), "value": figures[str(q["name"])]}
                    for q in raw["figures"][:4]
                ],
                "measure": {
                    "kind": m["kind"],
                    "page": str(m.get("page") or "") if m["kind"] == "next_page_share" else "",
                },
                "confidence": raw["confidence"],
            }
        )
    return kept, dict(dropped)


def _dict(x: Any) -> dict[str, Any]:
    return x if isinstance(x, dict) else {}


def _day_of(iso: Any, zone: Any) -> date | None:
    try:
        return datetime.fromisoformat(str(iso)).astimezone(zone).date()
    except TypeError, ValueError:
        return None


def view(rows: list[dict[str, Any]], running: bool = False) -> dict[str, Any]:
    """The page's "Ideas for this week" from the stored weeks, newest first (pure): the newest
    ideas made, and the newest try's error when it came after them."""
    made = next(
        (
            r
            for r in rows
            if isinstance(r.get("ideas"), dict) and r["ideas"].get("made_at") is not None
        ),
        None,
    )
    newest = _dict(rows[0].get("ideas")) if rows else {}
    got = _dict(made["ideas"]) if made else {}
    error = (
        newest.get("error")
        if newest.get("error") and str(newest.get("error_at")) > str(got.get("made_at") or "")
        else None
    )
    return {
        "switched_on": switched_on(),
        "running": running,
        "week": str(made["week_start"]) if made else None,
        "made_at": got.get("made_at"),
        "by": got.get("by"),
        "brands": got.get("brands") or [],
        "items": got.get("items") or [],
        "dropped": sum((got.get("dropped") or {}).values()),
        "cost_usd": made.get("cost_usd") if made else None,
        "error": error,
    }


# ----------------------------------------------------------------------------- the call
class _Inputs:
    """What one call needs, read before anything is spent."""

    def __init__(
        self,
        brand_id: str,
        store_id: str,
        zone: Any,
        rows: list[dict[str, Any]],
        ours: str,
        reads: dict[str, dict[str, Any]],
        figures: dict[str, float],
        marks: dict[str, dict[str, Any]],
    ) -> None:
        self.brand_id, self.store_id, self.zone = brand_id, store_id, zone
        self.rows, self.ours, self.reads = rows, ours, reads
        self.figures, self.marks = figures, marks

    @property
    def week(self) -> str:
        return str(self.rows[0]["week_start"])


def _inputs(store: str, c: SupabaseClient, now: datetime) -> _Inputs:
    """The stored weeks, the newest good reads and our figures for one call. Raises IdeasError
    (not ready) or SupabaseError."""
    brand_id = STORE_BRAND[store]
    brand = config.brands[brand_id]
    ours = clarity.web_address(brand).removeprefix("www.")
    listed = ([ours] if ours else []) + [
        s for s in homepage_read.sites(brand_id)["sites"] if s != ours
    ]
    row = data.store_row(store, c)
    today = homepage_ideas.store_today(row, now)
    rows = c.select(
        homepage_ideas.IDEA_TABLE,
        [
            ("select", "week_start,figures,marks,ideas,cost_usd"),
            ("store_id", f"eq.{row['id']}"),
            ("order", "week_start.desc"),
        ],
        limit=homepage_ideas.MARK_WEEKS,
    ).rows
    if not rows:
        raise IdeasError("Ideas can be made after the first weekly read of our homepage.")
    got = c.select(
        homepage_ideas.READ_TABLE,
        [
            ("select", "site,week_start,sections"),
            ("store_id", f"eq.{row['id']}"),
            ("status", "eq.read"),
            ("site", "in.(" + ",".join(f'"{s}"' for s in listed or [ours]) + ")"),
            ("week_start", f"gte.{(today - timedelta(days=READ_DAYS)).isoformat()}"),
            ("order", "week_start.desc,site.asc"),
        ],
        limit=(homepage_read.SITES_MAX + 1) * 5,
    ).rows
    reads: dict[str, dict[str, Any]] = {}
    for r in got:
        reads.setdefault(str(r["site"]), r)
    reads = {s: reads[s] for s in listed if s in reads}  # ours first, then the list's order
    brands = [s for s in reads if s != ours]
    if len(brands) < MIN_BRANDS:
        raise IdeasError(
            f"Ideas need at least {MIN_BRANDS} watched brands read in the last four weeks; "
            f"{len(brands)} {'is' if len(brands) == 1 else 'are'} read."
        )
    figures = our_figures(rows[0].get("figures"))
    if not figures:
        raise IdeasError("Our homepage's GA4 and Clarity figures are not read yet.")
    return _Inputs(
        brand_id,
        str(row["id"]),
        homepage_ideas.zone_of(row),
        rows,
        ours,
        reads,
        figures,
        homepage_ideas.merged_marks(rows),
    )


def _save(c: SupabaseClient, i: _Inputs, values: dict[str, Any]) -> None:
    c.update(
        homepage_ideas.IDEA_TABLE,
        [("store_id", f"eq.{i.store_id}"), ("week_start", f"eq.{i.week}")],
        values,
    )


def _ask(c: SupabaseClient, i: _Inputs, now: datetime, by: str) -> dict[str, Any]:
    """Ask Claude, check the answer and save it in the newest week's row. A refused budget or a
    failed call is kept with the row (`error`) and raised again (HttpError, ClaudeError); raises
    SupabaseError."""
    before = _dict(i.rows[0].get("ideas"))
    spent = float(i.rows[0].get("cost_usd") or 0)
    at = now.astimezone(UTC).isoformat()
    try:
        ai_budget.check(KIND)  # 429 when the week's Claude limit is used up: nothing is sent
    except HttpError as e:
        _save(c, i, {"ideas": {**before, "error": e.message[:300], "error_at": at}})
        raise
    claude.take_usage()  # forget any earlier call's usage on this thread
    try:
        answer, model = claude._structured(
            SYSTEM,
            prompt(facts(config.brands[i.brand_id].name, i.ours, i.reads, i.figures, i.marks)),
            schema(),
            EFFORT,
            max_tokens=MAX_TOKENS,
        )
    except (claude.ClaudeError, HttpError) as e:
        cost = ai_budget.record(claude.take_usage(), i.brand_id, KIND)  # a call that ran is paid
        message = str(getattr(e, "message", None) or e)[:300]
        _save(
            c,
            i,
            {"ideas": {**before, "error": message, "error_at": at}, "cost_usd": spent + cost},
        )
        raise
    cost = ai_budget.record(claude.take_usage(), i.brand_id, KIND)
    # our own words are there too: `check` refuses our site as evidence by name
    words = {s: site_words(list(r.get("sections") or [])) for s, r in i.reads.items()}
    marked = {k for k, m in i.marks.items() if m.get("state") in ("done", "not_for_us")}
    stamp = now.astimezone(UTC).strftime("%Y%m%d%H%M%S")
    items, dropped = check(answer, words, i.ours, i.figures, marked, stamp)
    if dropped:
        log.info("CRO homepage ideas for %s: dropped by the evidence check %s", i.brand_id, dropped)
    log.info(
        "CRO homepage ideas for %s: %d kept, cost $%.4f, model %s",
        i.brand_id,
        len(items),
        cost,
        model,
    )
    made = {
        "made_at": at,
        "by": by,
        "model": model,
        "brands": [s for s in i.reads if s != i.ours],
        "items": items,
        "dropped": dropped,
    }
    _save(c, i, {"ideas": made, "cost_usd": round(spent + cost, 4)})
    return made


def weekly(store: str, c: SupabaseClient, now: datetime) -> str:
    """The week's ideas for one store, once its homepage read is complete
    (homepage_ideas.read_week). Asked once a week: a week whose row already holds ideas or an
    error is left alone, so a failure never spends twice. Never raises; answers what happened."""
    if not switched_on():
        return "off"
    if not claude.configured():
        return "not_configured"
    try:
        i = _inputs(store, c, now)
        if i.week != homepage_ideas.week_start(now.date()).isoformat():
            return "not_ready"
        if isinstance(i.rows[0].get("ideas"), dict):
            return "done"
        brand = STORE_BRAND[store]
        with _lock:
            if brand in _running:  # the button's call is under way: it saves this week's ideas
                return "running"
            _running.add(brand)
        try:
            _ask(c, i, now, "weekly")
        finally:
            with _lock:
                _running.discard(brand)
        return "made"
    except IdeasError as e:
        log.info("CRO homepage ideas for %s not asked for yet: %s", store, e)
        return "not_ready"
    except (claude.ClaudeError, HttpError) as e:
        log.warning("CRO homepage ideas for %s not made: %s", store, getattr(e, "message", e))
        return "failed"
    except SupabaseError as e:
        log.warning("CRO homepage ideas for %s not saved: %s", store, e.message)
        return "failed"
    except Exception:  # noqa: BLE001 - the weekly read must not fail because of the ideas
        log.exception("CRO homepage ideas for %s crashed", store)
        return "failed"


def running(brand: str) -> bool:
    """Whether new ideas are being made for the brand now."""
    with _lock:
        return brand in _running


def start(brand: str, who: str, now: datetime) -> dict[str, Any]:
    """ "Make new ideas" (the button): checks everything that can stop the call, then asks Claude
    in a background thread. Raises IdeasError (what to do), HttpError (412 Claude not set up, 429
    the week's budget used up) or SupabaseError."""
    store = store_for(brand)
    if not switched_on():
        raise IdeasError(
            "Claude's homepage ideas are switched off (CRO_HOMEPAGE_IDEAS in the server's .env)."
        )
    if not homepage_ideas.switched_on():
        raise IdeasError(
            "The weekly homepage read is switched off (CRO_HOMEPAGE_READ), so the brands' pages "
            "are not current."
        )
    if not claude.configured():
        raise HttpError(
            412,
            "ANTHROPIC_API_KEY is not set on the server, so Claude cannot help.",
            "pending_setup",
        )
    with _lock:
        if brand in _running:
            return {"running": True}
        _running.add(brand)
    try:
        c = cro_client()
        i = _inputs(store, c, now)
        today = now.astimezone(i.zone).date()
        # a failed try counts too: a call that ran was paid for
        tried = [
            d
            for r in i.rows
            for key in ("made_at", "error_at")
            if (d := _day_of(_dict(r.get("ideas")).get(key), i.zone)) is not None
        ]
        if today in tried:
            raise IdeasError("Claude was already asked for ideas today. Ask again tomorrow.")
        ai_budget.check(KIND)
    except Exception:
        with _lock:
            _running.discard(brand)
        raise
    threading.Thread(
        target=_work, args=(brand, i, who, now), name=f"cro-homepage-ideas-{brand}", daemon=True
    ).start()
    return {"running": True}


def _work(brand: str, i: _Inputs, who: str, now: datetime) -> None:
    try:
        _ask(cro_client(), i, now, who)
    except (claude.ClaudeError, HttpError) as e:
        log.warning("CRO homepage ideas for %s not made: %s", brand, getattr(e, "message", e))
    except SupabaseError as e:
        log.warning("CRO homepage ideas for %s not saved: %s", brand, e.message)
    except Exception:  # noqa: BLE001 - background thread boundary: logged, the page shows no new ideas
        log.exception("CRO homepage ideas for %s crashed", brand)
    finally:
        with _lock:
            _running.discard(brand)
