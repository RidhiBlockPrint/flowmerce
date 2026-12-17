"""CRO tap checks, the facts (owner, 16 Dec 2026; see docs/plans/cro-tap-checks.md): what runs on
our own phone pages, named tool by tool, and saving it for tap_checks.py.

* Google's daily lab test (speed_tests.read_lab, CRO_LAB_TEST_READ): from each phone test, the
  script time and download size per tool, page elements, files loaded more than once, and the Meta
  pixel and Tag Manager ids Google saw (`lab_summary`), merged over the day's pages (`merge_lab`).
* Our own homepage, already read once a week (homepage_ideas.read_week, CRO_HOMEPAGE_READ): pixel
  and Tag Manager ids, and the chat, session recorder and affiliate apps it names (`home_found`);
  plus Meta's public settings file of each pixel id found (2-3 small reads a week, through
  homepage_read.read_file), which says whether automatic events are on (`automatic_events`).
Both are saved in flowmerce.cro_site_check (new-database-sql/cro_site_check.sql), one row per
store, only while CRO_TAP_CHECKS is on. Flowmerce only reads the stores (owner, 30 Nov and 16 Dec
2026): nothing here changes a store, pixel or tag.

Tools are named from each file's address (TOOLS, then Shopify app folders), so app scripts that
Shopify serves (Judge.me, Kaching, Propel Replays, Shopify chat) are not hidden under "Shopify".

Error strategy: nothing here fails loudly (background reads only). A summary that cannot be saved is
logged and the store's last row stays. A pixel settings file that cannot be read is kept with its
reason (its check then shows "not checked") and logged.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import urlsplit

from ..shipping.supabase import SupabaseClient, SupabaseError
from . import homepage_read

log = logging.getLogger(__name__)

TABLE = "cro_site_check"
PIXEL_FILE = "https://connect.facebook.net/signals/config/{}"
PLATFORM = ("Theme (our store)", "Shopify")  # shown in the table, never a "heavy tool" to drop


@dataclass(frozen=True)
class Tool:
    """A tool found by a piece of a file address (`marks`). `needed`: the business relies on it
    (never told "remove"). `group`: chat, recorder or affiliate (two of one group is a check)."""

    name: str
    marks: tuple[str, ...]
    needed: bool = False
    group: str = ""


# First match wins, so Shopify chat comes before the generic Shopify line. Owner, 16 Dec 2026:
# Clarity, Google tags, the Meta pixel, Klaviyo / Omnisend, Judge.me and Kaching are needed.
TOOLS: tuple[Tool, ...] = (
    Tool(
        "Freshworks chat",
        ("freshworks.com", "freshchat.com", "freshdesk.com", "fw-cdn.com", "freshworksapi.com"),
        group="chat",
    ),
    Tool("Shopify chat", ("shopify-chat", "shopify_chat"), group="chat"),
    Tool("Tidio chat", ("tidio",), group="chat"),
    Tool("Gorgias chat", ("gorgias",), group="chat"),
    Tool("Zendesk chat", ("zdassets.com", "zopim"), group="chat"),
    Tool("Tawk chat", ("tawk.to",), group="chat"),
    Tool("Microsoft Clarity", ("clarity.ms",), needed=True, group="recorder"),
    Tool("Propel Replays", ("propel-replays", "propeljs"), group="recorder"),
    Tool("Hotjar", ("hotjar",), group="recorder"),
    Tool("Lucky Orange", ("luckyorange",), group="recorder"),
    Tool("GoAffPro", ("goaffpro",), group="affiliate"),
    Tool("UpPromote (Secomapp)", ("uppromote", "secomapp"), group="affiliate"),
    Tool("Refersion", ("refersion",), group="affiliate"),
    Tool(
        "Google tags",
        (
            "googletagmanager.com",
            "google-analytics.com",
            "googleadservices.com",
            "doubleclick.net",
            "googlesyndication.com",
            "www.google.",
        ),
        needed=True,
    ),
    Tool("Meta pixel", ("connect.facebook.net", "facebook.com/tr"), needed=True),
    Tool("Klaviyo", ("klaviyo",), needed=True),
    Tool("Omnisend", ("omnisend", "omnisnippet"), needed=True),
    Tool("Judge.me", ("judge.me", "judgeme"), needed=True),
    Tool("Kaching", ("kaching",), needed=True),
    Tool("Microsoft Bing ads", ("bat.bing", "bing.com")),
    Tool("Instafeed", ("nfcube",)),
)
BY_NAME = {t.name: t for t in TOOLS}
APP_FOLDER = re.compile(r"/extensions/[^/]+/([a-z0-9_-]+?)-\d+/")
PIXEL_IDS = (
    re.compile(r"fbq\(\s*['\"]init['\"]\s*,\s*['\"](\d{6,20})"),
    re.compile(r"pixel_id\\*\"\s*:\s*\\*\"(\d{6,20})"),
)
GTM_ID = re.compile(r"GTM-[A-Z0-9]{4,10}")
LAB_PIXEL = re.compile(r"connect\.facebook\.net/signals/config/(\d{6,20})")
LAB_GTM = re.compile(r"gtm\.js\?id=(GTM-[A-Z0-9]{4,10})")
SCRIPT_SRC = re.compile(r"<script[^>]+\bsrc=[\"']([^\"']+)[\"']", re.I)
# Google's own tag files load once per id by design; two containers are their own check.
# Google's tag files are one file per tag id by design, so the twice check tells them apart by id:
# two containers are two files, the same container loaded twice is caught.
GOOGLE_TAG_FILES = ("googletagmanager.com/gtm.js", "googletagmanager.com/gtag/js")
TAG_ID = re.compile(r"(?:^|&)id=([^&#]+)")


# ----------------------------------------------------------------------------- naming tools
def tool_of(url: str, own_host: str) -> str:
    """The tool a file belongs to (pure): a TOOLS entry by its address, else a Shopify app by its
    folder, else our theme (our own address) or Shopify, else "Other (<host>)"."""
    low = url.lower()
    for t in TOOLS:
        if any(m in low for m in t.marks):
            return t.name
    app = APP_FOLDER.search(low)
    if app:
        return app.group(1).replace("-", " ").replace("_", " ").capitalize()
    host = _host(low)
    if "/cdn/shopifycloud/" in low or "/cdn/wpm/" in low or "shopify" in host:
        return "Shopify" if "/s/files/" not in low else PLATFORM[0]
    if host and own_host and host.removeprefix("www.") == own_host.removeprefix("www."):
        return PLATFORM[0]
    return f"Other ({host})" if host else "Other"


def _host(url: str) -> str:
    """A file address's host, or "" when the address cannot be read (pure, never raises)."""
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return ""


def _file(url: str) -> str:
    """A file's address without scheme or query, as the twice check compares them; Google's tag
    files keep their tag id (pure, never raises: plain text work, no address parsing)."""
    address, _, query = url.split("#", 1)[0].partition("?")
    path = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", "", address).lstrip("/").lower()
    tag = TAG_ID.search(query)
    if tag and any(path.endswith(g) for g in GOOGLE_TAG_FILES):
        return f"{path}?id={tag.group(1)}"
    return path


def _twice(urls: list[str]) -> list[dict[str, Any]]:
    """Files loaded more than once, with how many times (pure)."""
    seen: dict[str, int] = {}
    for u in urls:
        f = _file(u)
        seen[f] = seen.get(f, 0) + 1
    return [{"file": f, "times": n} for f, n in sorted(seen.items()) if n > 1]


# ----------------------------------------------------------------------------- lab summary
def lab_summary(answer: dict[str, Any], page: str, own_host: str) -> dict[str, Any]:
    """What one phone lab test shows (pure): processor time (script run + parse, ms) and download
    size (KB) per tool, page elements, files loaded twice, Meta pixel and Tag Manager ids."""
    audits = (answer.get("lighthouseResult") or {}).get("audits") or {}
    times: dict[str, float] = {}
    for item in _items(audits, "bootup-time"):
        url = str(item.get("url") or "")
        if not url.startswith("http"):
            continue  # "Unattributable": no file to name
        ms = float(item.get("scripting") or 0) + float(item.get("scriptParseCompile") or 0)
        name = tool_of(url, own_host)
        times[name] = times.get(name, 0.0) + ms
    requests = _items(audits, "network-requests")
    sizes: dict[str, float] = {}
    for item in requests:
        name = tool_of(str(item.get("url") or ""), own_host)
        sizes[name] = sizes.get(name, 0.0) + float(item.get("transferSize") or 0)
    # rounded once, per tool, after adding its files
    tools = {
        name: {"ms": round(times.get(name, 0.0)), "kb": round(sizes.get(name, 0.0) / 1024)}
        for name in times.keys() | sizes.keys()
    }
    urls = [str(i.get("url") or "") for i in requests]
    scripts = [u for i, u in zip(requests, urls, strict=True) if i.get("resourceType") == "Script"]
    joined = "\n".join(urls)
    return {
        "page": page,
        "tools": tools,
        "elements": _elements(audits),
        "twice": _twice(scripts),
        "pixels": sorted(set(LAB_PIXEL.findall(joined))),
        "gtm": sorted(set(LAB_GTM.findall(joined))),
    }


def _items(audits: dict[str, Any], audit: str) -> list[dict[str, Any]]:
    details = (audits.get(audit) or {}).get("details") or {}
    return [i for i in details.get("items") or [] if isinstance(i, dict)]


def _elements(audits: dict[str, Any]) -> int | None:
    """Google's page element count (dom-size-insight's "Total elements"), or None."""
    for item in _items(audits, "dom-size-insight"):
        if item.get("statistic") != "Total elements":
            continue
        value = item.get("value")
        value = value.get("value") if isinstance(value, dict) else value
        return int(value) if isinstance(value, int | float) else None
    return None


def merge_lab(summaries: list[dict[str, Any]]) -> dict[str, Any]:
    """One day's phone tests together (pure): each tool at its worst page (most processor time),
    heaviest first; the page with the most elements; files loaded twice and ids from any page."""
    worst: dict[str, dict[str, Any]] = {}
    for s in summaries:
        for name, t in (s.get("tools") or {}).items():
            if name not in worst or t["ms"] > worst[name]["ms"]:
                worst[name] = {"name": name, "ms": t["ms"], "kb": t["kb"], "page": s["page"]}
    counted = [s for s in summaries if s.get("elements") is not None]
    big = max(counted, key=lambda s: s["elements"], default=None)
    twice = {(t["file"], t["times"], s["page"]) for s in summaries for t in s.get("twice") or []}
    return {
        "pages": [s["page"] for s in summaries],
        "tools": sorted(worst.values(), key=lambda t: (-t["ms"], -t["kb"], t["name"])),
        "elements": {"count": big["elements"], "page": big["page"]} if big else None,
        "twice": [{"file": f, "times": n, "page": p} for f, n, p in sorted(twice)],
        "pixels": sorted({p for s in summaries for p in s.get("pixels") or []}),
        "gtm": sorted({g for s in summaries for g in s.get("gtm") or []}),
    }


# ----------------------------------------------------------------------------- homepage
def home_found(html: str, own_host: str) -> dict[str, Any]:
    """What our homepage loads (pure): pixel ids (pasted in the theme or set by Shopify's Meta
    connection), Tag Manager containers, chat / recorder / affiliate apps it names, and script
    files listed twice."""
    low = html.lower()
    grouped = sorted(t.name for t in TOOLS if t.group and any(m in low for m in t.marks))
    pixels = sorted({p for rx in PIXEL_IDS for p in rx.findall(html)})
    return {
        "tools": grouped,
        "pixels": pixels,
        "gtm": sorted(set(GTM_ID.findall(html))),
        "twice": _twice([u for u in SCRIPT_SRC.findall(html) if u.startswith(("http", "//"))]),
        "own_host": own_host,
    }


def automatic_events(js: str, pixel_id: str) -> bool:
    """Whether Meta's settings file for a pixel switches automatic events on (pure): it then
    holds optIn("<id>", "InferredEvents", true) (checked 16 Dec 2026)."""
    return bool(re.search(rf'optIn\("{re.escape(pixel_id)}",\s*"InferredEvents",\s*true\)', js))


def pixel_settings(
    pixel_ids: list[str], fetch: Callable[[str], homepage_read.FileRead]
) -> dict[str, dict[str, Any]]:
    """Automatic events per pixel id from Meta's public settings file, or why it was not read.
    Never raises (a failed read is kept with its reason and logged)."""
    out: dict[str, dict[str, Any]] = {}
    for pid in pixel_ids:
        got = fetch(PIXEL_FILE.format(pid))
        if got.status != "read":
            log.warning("CRO tap checks: Meta settings of pixel %s not read: %s", pid, got.message)
            out[pid] = {"state": "not_read", "message": got.message[:200]}
            continue
        out[pid] = {"state": "read", "automatic_events": automatic_events(got.text, pid)}
    return out


# ----------------------------------------------------------------------------- saving
def save_lab(
    owner: dict[str, str], day: date, summaries: list[dict[str, Any]], c: SupabaseClient
) -> None:
    """Keep the day's merged phone tests as the store's lab facts. Never raises (logged)."""
    if not summaries:
        return
    _save(owner, {"lab": merge_lab(summaries), "lab_day": day.isoformat()}, c)


def save_home(
    owner: dict[str, str],
    day: date,
    found: dict[str, Any],
    c: SupabaseClient,
    fetch: Callable[[str], homepage_read.FileRead] | None = None,
) -> None:
    """Keep what our homepage loads, with each pixel's automatic events setting (read with
    `fetch`, homepage_read.read_file by default), as the store's homepage facts. Never raises
    (logged)."""
    read = fetch or homepage_read.read_file
    home = {**found, "pixel_settings": pixel_settings(found.get("pixels") or [], read)}
    _save(owner, {"home": home, "home_day": day.isoformat()}, c)


def _save(owner: dict[str, str], part: dict[str, Any], c: SupabaseClient) -> None:
    row = {**owner, **part, "updated_at": datetime.now(UTC).isoformat()}
    try:
        c.upsert(TABLE, [row], "store_id")  # only the columns given are overwritten
    except SupabaseError as e:
        log.warning("CRO tap checks for store %s not saved: %s", owner["store_id"], e.message)
