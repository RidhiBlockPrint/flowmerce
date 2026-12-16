"""CRO Homepage ideas, phase 1 (owner, 11 Dec 2026; docs/plans/cro-homepage-ideas.md): read our
own homepage and the homepages of the brands we watch, once a week, from the public page only.

Nobody can see another brand's clicks (only tools on its own site record them), so this reads
what each brand puts on its homepage: the sections top to bottom, with their headings, buttons and
prices, and the top bar. A section that stays week after week is probably working for that brand;
the screen shows what changed since the last read.

* One plain web request per site per week (no browser), named as Flowmerce in USER_AGENT, with a
  time limit and at most ATTEMPTS tries for a network failure or a 5xx. A site whose robots.txt
  forbids the homepage is not read ("refused"), nor is one that answers 401, 403 or 429; nothing
  is worked around.
* Shopify themes mark each section with id="shopify-section-...", so the sections come from the
  HTML with Python's own html.parser. A page with fewer than MIN_SECTIONS of them is built in the
  visitor's browser (Les Indiennes, tested 11 Dec 2026) and is stored as "not_readable".
* The brand lists (at most SITES_MAX per store) are kept in the app's settings table, like CRO's
  team notes; Ridhi starts from the owner's playbook (DEFAULT_SITES) until the team saves a list.
* Only public websites are read (reviewer, 11 Dec 2026): a saved address must be a host name with a
  letter top-level domain (no IP address, no localhost or .local/.internal name), every host the
  read reaches (redirects included, followed by hand, at most MAX_REDIRECTS) must resolve to public
  addresses only, and each new host's robots.txt is checked before its page is asked for. The
  whole read of one page stops after TOTAL_LIMIT seconds.
* Cost on the server (measured 11 Dec 2026): a homepage is 140 KB to 1.6 MB of HTML, read and
  dropped one at a time (MAX_BYTES caps it), 0.6-11 s each.

Error strategy: nothing here fails loudly (no screen waits on these reads). A site that cannot be
read is stored with its status and reason and shown as such; the weekly round goes on to the next
site. read_home never raises: an unexpected error is logged with its trace and stored as
"failed". Saving a brand list with a value that is not a website is refused with a 400 naming it.
"""

from __future__ import annotations

import codecs
import ipaddress
import json
import logging
import re
import socket
import time
import urllib.robotparser
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

import httpx

from ..seo.db import get, now, run
from ..seo.util import HttpError

log = logging.getLogger(__name__)

SITES_MAX = 12  # was 6; 12 since 12 Dec 2026 so all the direct competitors read fit (owner)
# The direct competitors of the owner's "Competitor creative playbook V2" (block print & table
# linen) whose homepages are Shopify pages this reader can read (checked in a browser on 12 Dec
# 2026), plus Block Shop. Saffron Marigold, D'Ascoli and Pottery Barn are not Shopify pages, Les
# Indiennes is built in the browser and Julia Amory now sells mostly clothing, so they are left
# out. Cotton Print Club's list is the owner's to choose.
DEFAULT_SITES: dict[str, tuple[str, ...]] = {
    "ridhi": (
        "johnrobshaw.com",
        "heathertaylorhome.com",
        "pomegranateinc.com",
        "augusttable.com",
        "juliska.com",
        "kimseybert.com",
        "furbishstudio.com",
        "maisondhermine.com",
        "amandalindroth.com",
        "blockshoptextiles.com",
    ),
    "cpc": (),
}
USER_AGENT = (
    "Mozilla/5.0 (compatible; FlowmerceHomepageCheck/1.0; weekly read of the public homepage)"
)
ROBOTS_AGENT = "FlowmerceHomepageCheck"  # the name robots.txt rules are matched against
TIMEOUT = 25.0  # seconds per network step
TOTAL_LIMIT = 60.0  # seconds for one page, retries included
MAX_REDIRECTS = 5
ATTEMPTS = 2  # tries for a network failure or a 5xx
RETRY_WAIT = 5.0  # seconds, times the attempt number
MAX_BYTES = 4_000_000  # a larger homepage is not read
MIN_SECTIONS = 3  # fewer Shopify sections: the page is built in the browser
HEADINGS, BUTTONS, PRICES, TEXT = 4, 6, 6, 240  # kept per section
# Link targets kept per section (owner, 12 Dec 2026: "Where our homepage visitors go" matches GA4's
# next pages to the parts that link to them). Only our own homepage keeps them when saved; 20 covers
# a product grid (Ridhi's best sellers had 13 on 12 Dec 2026).
LINKS, LINK_CHARS = 20, 200
HOST = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.([a-z]{2,63}|xn--[a-z0-9-]{1,59})$")
PRIVATE_NAME = re.compile(r"(^|\.)(localhost|localdomain|local|internal|intranet|lan|home|corp)$")
PRICE = re.compile(r"[$£€]\s?\d{1,3}(?:,\d{3})*(?:\.\d{2})?(?![\d,])|[$£€]\s?\d+(?:\.\d{2})?")
# A theme's chrome, not homepage content (the top bar is kept apart as `top_bar`).
CHROME = re.compile(
    r"(^|[-_])(header|footer|cart|drawer|popup|modal|predictive[-_]search|store[-_]locator"
    r"|age[-_]verification|password|navigation|nav|mobile[-_]menu|quick[-_]view|settings|form)"
    r"([-_]|$)"
)
TOP_BAR = re.compile(r"announcement|nanobar|promo-?bar|top-?bar")
RANDOM_TAIL = re.compile(r"_(?=[A-Za-z0-9]*[A-Z0-9])[A-Za-z0-9]{6}$")
VOID = frozenset(
    "area base br col embed hr img input link meta source track wbr param keygen".split()
)
HIDDEN = frozenset({"script", "style", "noscript", "template", "svg", "head"})
CAPTURED = {
    "h1": "headings",
    "h2": "headings",
    "h3": "headings",
    "a": "buttons",
    "button": "buttons",
}
SECTION_PREFIX = "shopify-section-"


# ----------------------------------------------------------------------------- brand lists
def _key(brand: str) -> str:
    return f"cro_homepage_sites:{brand}"


def clean_host(value: Any) -> str:
    """'https://www.Brooklinen.com/pages/x' -> 'brooklinen.com'; '' when it is not a website
    (pure)."""
    s = str(value or "").strip().lower()
    if not s:
        return ""
    host = urlparse(s if "://" in s else f"https://{s}").hostname or ""
    host = host.removeprefix("www.")
    if len(host) > 200 or not HOST.match(host) or PRIVATE_NAME.search(host):
        return ""
    return host


class NotPublicError(Exception):
    """A host the read reached resolves to an address that is not on the public internet."""


def _addresses(host: str) -> list[str]:
    """The IP addresses `host` resolves to (DNS). Raises OSError when the name is not found."""
    return [str(i[4][0]) for i in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]


def _check_public(host: str) -> None:
    """Raise NotPublicError unless `host` is a website name whose every address is public; a name
    that does not resolve is a network failure (httpx.ConnectError), tried again later."""
    if not clean_host(host):
        raise NotPublicError(host)
    try:
        found = _addresses(host)
    except OSError as e:
        raise httpx.ConnectError(f"{host} not found: {e}") from e
    if not found or not all(ipaddress.ip_address(a.split("%")[0]).is_global for a in found):
        raise NotPublicError(host)


def sites(brand: str) -> dict[str, Any]:
    """The brands watched for a store, with who saved the list and when; DEFAULT_SITES until a list
    is saved (`saved` False)."""
    row = get("SELECT value_json FROM app_settings WHERE key = ?", _key(brand))
    try:
        saved = json.loads(row["value_json"]) if row else None
    except ValueError:
        saved = None
    if isinstance(saved, dict) and isinstance(saved.get("sites"), list):
        return {
            "sites": [str(s) for s in saved["sites"]][:SITES_MAX],
            "saved": True,
            "updated_at": saved.get("updated_at"),
            "updated_by": saved.get("updated_by"),
            "max": SITES_MAX,
        }
    return {
        "sites": list(DEFAULT_SITES.get(brand, ())),
        "saved": False,
        "updated_at": None,
        "updated_by": None,
        "max": SITES_MAX,
    }


def checked_sites(raw: Any, own_hosts: frozenset[str]) -> list[str]:
    """The cleaned list to save, in the order given, repeats dropped (pure). Raises HttpError 400
    naming a value that is not a website, our own store, or a list longer than SITES_MAX."""
    if not isinstance(raw, list):
        raise HttpError(400, "Send the websites as a list.", "bad_request")
    out: list[str] = []
    own = {h.removeprefix("www.") for h in own_hosts}
    for value in raw:
        host = clean_host(value)
        if not host:
            raise HttpError(400, f"“{str(value)[:80]}” is not a website.", "bad_request")
        if host in own:
            raise HttpError(400, f"{host} is our own store; it is always read.", "bad_request")
        if host not in out:
            out.append(host)
    if len(out) > SITES_MAX:
        raise HttpError(400, f"Watch at most {SITES_MAX} brands per store.", "bad_request")
    return out


def set_sites(brand: str, raw: Any, own_hosts: frozenset[str], by: str) -> dict[str, Any]:
    """Save a store's list of watched brands (an empty list watches none)."""
    clean = checked_sites(raw, own_hosts)
    run(
        """INSERT INTO app_settings (key, value_json, updated_at, updated_by)
           VALUES (?, ?, ?, NULL)
           ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,
           updated_at=excluded.updated_at""",
        _key(brand),
        json.dumps({"sites": clean, "updated_at": now(), "updated_by": by[:200]}),
        now(),
    )
    return sites(brand)


# ----------------------------------------------------------------------------- parsing (pure)
def kind_of(section_id: str) -> str:
    """'template--2288__best_sellers' -> 'best_sellers'; '…__blocks_product_carousel_aXwnHA' ->
    'product_carousel'; 'announcement-bar' -> 'announcement-bar' (pure). The random six-letter tail
    a theme adds to a repeated section is dropped, so one kind reads the same every week."""
    raw = section_id.removeprefix(SECTION_PREFIX)
    kind = raw.rsplit("__", 1)[-1]
    kind = RANDOM_TAIL.sub("", kind)
    kind = re.sub(r"(_\d+)+$", "", kind).removeprefix("blocks_")
    return kind or raw


def _clean(text: str) -> str:
    """Spaces collapsed; a text a theme repeats for phone and computer ('Sale Sale') kept once."""
    words = re.sub(r"\s+", " ", text).strip().split(" ")
    half = len(words) // 2
    if len(words) % 2 == 0 and half and words[:half] == words[half:]:
        words = words[:half]
    return " ".join(words)


@dataclass
class _Open:
    tag: str
    section: bool = False
    hidden: bool = False
    capture: str | None = None  # 'headings' or 'buttons'
    text: list[str] = field(default_factory=list)


class _Sections(HTMLParser):
    """Collects the top-level Shopify sections of a page: their text, headings, buttons and image
    count. Tags left open (a <p> or <li> without its end) are closed with their parent."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[_Open] = []
        self.hidden = 0
        self.current: dict[str, Any] | None = None
        self.found: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.current is not None and tag == "img" and not self.hidden:
            self.current["images"] += 1
        if self.current is not None and tag == "a" and not self.hidden:
            href = next((v or "" for k, v in attrs if k == "href"), "")
            if href:
                self.current["links"].append(href)
        if tag in VOID:
            return
        sid = next((v or "" for k, v in attrs if k == "id"), "")
        entry = _Open(tag, hidden=tag in HIDDEN)
        if self.current is None and sid.startswith(SECTION_PREFIX):
            entry.section = True
            self.current = {
                "id": sid.removeprefix(SECTION_PREFIX),
                "text": [],
                "headings": [],
                "buttons": [],
                "links": [],
                "images": 0,
            }
        elif self.current is not None and tag in CAPTURED:
            entry.capture = CAPTURED[tag]
        self.hidden += entry.hidden
        self.stack.append(entry)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag: str) -> None:
        if not any(e.tag == tag for e in self.stack):
            return  # an end tag with no start: ignored
        while self.stack:
            entry = self.stack.pop()
            self._close(entry)
            if entry.tag == tag:
                return

    def handle_data(self, data: str) -> None:
        if self.current is None or self.hidden:
            return
        self.current["text"].append(data)
        for e in self.stack:
            if e.capture:
                e.text.append(data)

    def _close(self, entry: _Open) -> None:
        self.hidden -= entry.hidden
        if entry.capture and self.current is not None:
            words = _clean(" ".join(entry.text))
            if words and len(words) <= 80:
                self.current[entry.capture].append(words)
        if entry.section and self.current is not None:
            self.found.append(self.current)
            self.current = None

    def finish(self) -> list[dict[str, Any]]:
        """Close what the page left open and return the sections found."""
        self.close()
        while self.stack:
            self._close(self.stack.pop())
        return self.found


def _unique(values: list[str], n: int) -> list[str]:
    out: list[str] = []
    for v in values:
        if v not in out:
            out.append(v)
    return out[:n]


def _link(href: str) -> str:
    """A link's target without its query or fragment: '/collections/x?page=2' -> '/collections/x';
    '' for what is no page (an anchor, mail, phone or script link) or too long (pure)."""
    s = href.strip()
    if s.startswith("//"):
        s = "https:" + s
    # only a path or a web address is a page: '#reviews', 'mailto:', 'tel:', 'javascript:' and a
    # relative 'page.html' (not used by Shopify themes) are not
    if not (s.startswith("/") or s.lower().startswith(("http://", "https://"))):
        return ""
    s = s.split("#", 1)[0].split("?", 1)[0]
    return s if 0 < len(s) <= LINK_CHARS else ""


def without_links(sections: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The sections with their link targets left out (pure): a watched brand's links are not used,
    so they are not stored."""
    return [{k: v for k, v in s.items() if k != "links"} for s in sections]


def parse(html: str) -> list[dict[str, Any]]:
    """A homepage's sections top to bottom (pure): each with its id, kind, role ('top_bar' for the
    first announcement bar, else 'section'), headings, buttons, link targets, prices, image count
    and the start of its text. A theme's chrome (header, footer, cart, menus, pop-ups) and empty
    sections are left out."""
    reader = _Sections()
    reader.feed(html)
    out: list[dict[str, Any]] = []
    top_bar = False
    for s in reader.finish():
        kind = kind_of(s["id"])
        text = _clean(" ".join(s["text"]))
        if not text and not s["images"]:
            continue
        role = "section"
        if TOP_BAR.search(kind):
            if top_bar or not text:
                continue
            role, top_bar = "top_bar", True
        elif CHROME.search(kind):
            continue
        heads = _unique(s["headings"], HEADINGS)
        out.append(
            {
                "id": s["id"][:200],
                "kind": kind[:80],
                "role": role,
                "headings": heads,
                "buttons": _unique([b for b in s["buttons"] if b not in heads], BUTTONS),
                "links": _unique([t for t in map(_link, s["links"]) if t], LINKS),
                "prices": _unique(PRICE.findall(text), PRICES),
                "images": s["images"],
                "text": text[:TEXT],
            }
        )
    return out


def _same(section_id: str) -> str:
    """The part of a section id that survives a copied or republished theme: the theme's own
    template id before '__' changes then, the section's key after it does not."""
    return section_id.rsplit("__", 1)[-1]


def changes(previous: list[dict[str, Any]] | None, current: list[dict[str, Any]]) -> dict[str, Any]:
    """What changed since the last read (pure): a mark per current section id ('new' when the
    section was not there, 'changed' when its headings differ) and the sections that went away.
    With no earlier read nothing is marked."""
    if previous is None:
        return {"marks": {}, "removed": []}
    before = {_same(s["id"]): s for s in previous}
    now_ids = {_same(s["id"]) for s in current}
    marks: dict[str, str] = {}
    for s in current:
        old = before.get(_same(s["id"]))
        if old is None:
            marks[s["id"]] = "new"
        elif old.get("headings") != s.get("headings"):
            marks[s["id"]] = "changed"
    removed = [
        {"kind": s["kind"], "headings": s.get("headings", [])}
        for s in previous
        if _same(s["id"]) not in now_ids and s.get("role") != "top_bar"
    ]
    return {"marks": marks, "removed": removed}


# ----------------------------------------------------------------------------- reading
@dataclass(frozen=True)
class HomeRead:
    """One site's read: status ('read', 'refused', 'not_readable', 'failed'), the address read,
    the reason when not read, the sections, and the page's text (kept only until the round moves
    on: CRO tap checks look at our own homepage's scripts, tap_facts.home_found)."""

    status: str
    url: str
    message: str = ""
    sections: list[dict[str, Any]] = field(default_factory=list)
    text: str = field(default="", repr=False)


@dataclass(frozen=True)
class FileRead:
    """One public file's read (CRO tap checks: Meta's pixel settings file): status ('read',
    'refused', 'not_readable', 'failed'), the address, the reason when not read, and the text."""

    status: str
    url: str
    message: str = ""
    text: str = field(default="", repr=False)


def _get(
    client: httpx.Client,
    url: str,
    limit: int,
    sleep: Callable[[float], None],
    deadline: float,
) -> tuple[httpx.Response, bytes]:
    """GET with ATTEMPTS tries for a network failure or a 5xx; the body is cut at `limit` bytes
    (the caller treats a body that reaches it as too large). Raises httpx.HTTPError, also when the
    `deadline` (on _clock) passes."""
    for attempt in range(1, ATTEMPTS + 1):
        try:
            with client.stream("GET", url) as r:
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if _clock() > deadline:
                        raise httpx.ReadTimeout(f"{url} took longer than {TOTAL_LIMIT:.0f} s")
                    if len(body) >= limit:
                        break
            if r.status_code < 500 or attempt == ATTEMPTS:
                return r, body
        except httpx.TransportError:
            if attempt == ATTEMPTS or _clock() > deadline:  # no try after the total limit
                raise
        sleep(RETRY_WAIT * attempt)
    raise RuntimeError("unreachable")  # pragma: no cover - the loop always returns or raises


_clock: Callable[[], float] = time.monotonic  # replaced in tests


def _next(page: httpx.Response) -> str | None:
    """Where a redirect leads (http or https only), or None when `page` is not a redirect."""
    location = page.headers.get("location")
    if not page.is_redirect or not location:
        return None
    target = page.url.join(location)
    if target.scheme not in ("http", "https"):
        raise NotPublicError(str(target)[:200])
    return str(target)


def _follow(
    client: httpx.Client, url: str, limit: int, sleep: Callable[[float], None], deadline: float
) -> tuple[httpx.Response, bytes]:
    """GET `url`, following redirects by hand so every host on the way is checked as public."""
    for _ in range(MAX_REDIRECTS + 1):
        _check_public(httpx.URL(url).host)
        page, body = _get(client, url, limit, sleep, deadline)
        target = _next(page)
        if target is None:
            return page, body
        url = target
    raise httpx.TooManyRedirects(f"more than {MAX_REDIRECTS} redirects")


def _robots_stop(
    client: httpx.Client, url: str, sleep: Callable[[float], None], deadline: float
) -> HomeRead | None:
    """Read the robots.txt of `url`'s host: a HomeRead to stop with when it fails (5xx) or forbids
    `url`, else None. No robots.txt (4xx) allows everything."""
    origin = httpx.URL(url).copy_with(path="/robots.txt", query=None, fragment=None)
    robots, body = _follow(client, str(origin), 500_000, sleep, deadline)
    if robots.status_code >= 500:
        return HomeRead("failed", url, f"robots.txt answered {robots.status_code}.")
    if robots.status_code < 400:
        rules = urllib.robotparser.RobotFileParser()
        rules.parse(body.decode("utf-8", "replace").splitlines())
        if not rules.can_fetch(ROBOTS_AGENT, url):
            return HomeRead("refused", url, "The site's robots.txt does not allow it.")
    return None


def _decode(body: bytes, charset: str | None) -> str:
    """The page's text in its own character set, UTF-8 when that set is unknown to Python."""
    try:
        name = codecs.lookup(charset or "utf-8").name
    except LookupError:
        name = "utf-8"
    return body.decode(name, "replace")


def read_home(
    site: str,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> HomeRead:
    """Read one site's homepage (`site` as clean_host gives it). Never raises: a failure is a
    HomeRead with its status and reason."""
    home = f"https://{site}/"
    deadline = _clock() + TOTAL_LIMIT
    try:
        with httpx.Client(
            transport=transport,
            timeout=TIMEOUT,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html"},
        ) as client:
            url, checked = home, set()
            for _ in range(MAX_REDIRECTS + 1):
                host = httpx.URL(url).host
                if host not in checked:  # a new host: its robots.txt, read via _follow, which
                    # also refuses the host unless it is public
                    stop = _robots_stop(client, url, sleep, deadline)
                    if stop is not None:
                        return stop
                    checked.add(host)
                page, body = _get(client, url, MAX_BYTES, sleep, deadline)
                target = _next(page)
                if target is None:
                    break
                url = target
            else:
                return HomeRead(
                    "failed", home, f"The site redirected more than {MAX_REDIRECTS} times."
                )
    except NotPublicError as e:
        log.warning("CRO homepage read: %s not read, not a public address: %s", site, e)
        return HomeRead("not_readable", home, "The address does not lead to a public website.")
    except httpx.HTTPError as e:
        log.warning("CRO homepage read: %s not read: %s", site, e)
        return HomeRead("failed", home, f"The site did not answer ({type(e).__name__}).")
    except Exception as e:  # noqa: BLE001 - one site must not stop the weekly round
        log.exception("CRO homepage read: %s crashed", site)
        return HomeRead("failed", home, f"The read failed ({type(e).__name__}).")
    url = str(page.url)[:500]
    if page.status_code in (401, 403, 429):
        return HomeRead("refused", url, f"The site refused the read ({page.status_code}).")
    if page.status_code != 200:
        return HomeRead("failed", url, f"The site answered {page.status_code}.")
    if "html" not in page.headers.get("content-type", "html"):
        return HomeRead("not_readable", url, "The homepage is not a web page.")
    if len(body) >= MAX_BYTES:
        return HomeRead("not_readable", url, "The homepage is too large to read.")
    text = _decode(body, page.charset_encoding)
    sections = parse(text)
    if sum(s["role"] == "section" for s in sections) < MIN_SECTIONS:
        return HomeRead(
            "not_readable",
            url,
            "No sections found in the page: it is probably built in the visitor's browser.",
        )
    return HomeRead("read", url, "", sections, text)


def read_file(
    url: str,
    transport: httpx.BaseTransport | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> FileRead:
    """Read one public text file (CRO tap checks, owner 16 Dec 2026: Meta's public settings file
    of our own pixels) with the same care as a homepage: its host's robots.txt first, every host on
    the way public, the time limit, ATTEMPTS tries for a network failure or a 5xx, at most
    MAX_BYTES. Never raises: a failure is a FileRead with its status and reason."""
    deadline = _clock() + TOTAL_LIMIT
    try:
        with httpx.Client(
            transport=transport,
            timeout=TIMEOUT,
            follow_redirects=False,
            headers={"User-Agent": USER_AGENT},
        ) as client:
            stop = _robots_stop(client, url, sleep, deadline)
            if stop is not None:
                return FileRead(stop.status, url, stop.message)
            page, body = _follow(client, url, MAX_BYTES, sleep, deadline)
    except NotPublicError as e:
        log.warning("CRO file read: %s not read, not a public address: %s", url, e)
        return FileRead("not_readable", url, "The address does not lead to a public website.")
    except httpx.HTTPError as e:
        log.warning("CRO file read: %s not read: %s", url, e)
        return FileRead("failed", url, f"The site did not answer ({type(e).__name__}).")
    except Exception as e:  # noqa: BLE001 - a background read must not stop its round
        log.exception("CRO file read: %s crashed", url)
        return FileRead("failed", url, f"The read failed ({type(e).__name__}).")
    if page.status_code in (401, 403, 429):
        return FileRead("refused", url, f"The site refused the read ({page.status_code}).")
    if page.status_code != 200:
        return FileRead("failed", url, f"The site answered {page.status_code}.")
    if len(body) >= MAX_BYTES:
        return FileRead("not_readable", url, "The file is too large to read.")
    return FileRead("read", url, "", _decode(body, page.charset_encoding))
