"""CRO Homepage ideas, "Where our homepage visitors go" (owner, 12 Dec 2026; docs/plans/
cro-homepage-ideas.md section 15): which parts of our homepage send visitors onwards.

GA4 says which page visitors opened after the homepage (homepage_ideas.next_pages: the NEXT_SHOWN
most-opened pages per device, each with its share of all onward page views), not which link they
pressed. Our weekly homepage read keeps each part's link targets (homepage_read.parse, `links`), so
each of those pages is shown with the parts of the page that link to it; a page no part links to
was reached another way (the menu, search, the footer). The parts whose links lead to none of those
pages are listed apart: they send few visitors on. Clarity's export has no click positions, so
this is the closest the page can come to a heatmap; Clarity's own heatmap screen shows the clicks.

Pure: works on the stored read and the stored figures, no outside call, no clock.

Error strategy: nothing fails loudly. A read without links (read before 12 Dec 2026) or no GA4
figures gives a `state` the card explains in words; nothing is logged because nothing went wrong.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .landing import norm_path

PRODUCT = re.compile(r"^/collections/[^/]+(/products/[^/]+)$")
# A Shopify market's language folder before a page: '/en-us/collections/x' is '/collections/x'.
MARKET = re.compile(r"^/[a-z]{2}(?:-[a-z]{2})?(?=/(?:collections|products|pages|blogs|search)\b)")
KIND_WORDS = re.compile(r"[-_]+")
# A part with no heading or button, named the way the team speaks of it.
KIND_NAMES = {"hero": "Main photo", "slideshow": "Main photo", "announcement-bar": "Top bar"}
MADE_UP = re.compile(r"^[0-9a-f]{8,}$")  # a theme's random section key, no name for people


def same_page(path: str) -> str:
    """One name for one page, used on both sides of the match (pure): a product is one page however
    it was reached ('/collections/linens/products/x' -> '/products/x', as GA4 may report either),
    and a market's language folder is dropped ('/en-us/pages/a/' -> '/pages/a')."""
    p = MARKET.sub("", norm_path(path)) or "/"
    m = PRODUCT.match(p)
    return m.group(1) if m else p


def page_of(link: str, host: str) -> str | None:
    """A stored link target as the page it opens (same_page), or None when it leads to another site
    (pure). Our own address with or without www, and the store's myshopify.com address, are ours."""
    if "://" in link:
        site = (urlparse(link).hostname or "").lower().removeprefix("www.")
        ours = host.lower().removeprefix("www.")
        if not (ours and site == ours) and not site.endswith(".myshopify.com"):
            return None
    return same_page(link)


def part_name(section: dict[str, Any], at: int) -> str:
    """What the team calls a part of the page: its first heading, else its first button, else a
    plain name for its kind ('hero' -> 'Main photo', 'featured_collection' -> 'Featured
    collection'), else 'Part N' (pure)."""
    for key in ("headings", "buttons"):
        words = section.get(key) or []
        if words:
            return str(words[0])[:80]
    raw = str(section.get("kind") or "")
    if raw in KIND_NAMES:
        return KIND_NAMES[raw]
    kind = "" if MADE_UP.match(raw) else KIND_WORDS.sub(" ", raw).strip()
    return kind[:1].upper() + kind[1:80] if kind else f"Part {at}"


def onward(
    sections: list[dict[str, Any]] | None, next_pages: dict[str, Any] | None, host: str
) -> dict[str, Any]:
    """Per device, the pages most opened after our homepage, each with the parts of the homepage
    that link to it, and the parts with links that lead to none of them (pure). `sections` is our
    newest good read, `next_pages` homepage_ideas.next_pages' answer, `host` our store's address.
    A page is shown per page, not summed per part: the same page is often linked from several
    parts (Ridhi's quilts from four on 12 Dec 2026), and GA4 cannot say which link was pressed.
    `state` is 'ok', 'no_read' (no good read of our homepage), 'no_links' (the read is older than
    the links) or 'no_ga4' (no next pages)."""
    parts = [s for s in sections or [] if s.get("role") in ("section", "top_bar")]
    if not parts:
        return {"state": "no_read", "devices": {}}
    if not any("links" in s for s in parts):
        return {"state": "no_links", "devices": {}}
    if not next_pages:
        return {"state": "no_ga4", "devices": {}}
    targets: list[set[str]] = []
    for s in parts:
        found = {page_of(str(link), host) for link in s.get("links") or []}
        targets.append({p for p in found if p and p != "/"})
    where = [
        {"at": i + 1, "top_bar": s.get("role") == "top_bar", "name": part_name(s, i + 1)}
        for i, s in enumerate(parts)
    ]
    devices: dict[str, Any] = {}
    for device, got in next_pages.items():
        got = got or {}
        pages = [p for p in got.get("pages") or [] if p.get("share") is not None]
        rows = [
            {
                "path": p["path"],
                "share": p["share"],
                "parts": [
                    where[i] for i in range(len(parts)) if same_page(p["path"]) in targets[i]
                ],
            }
            for p in pages
        ]
        used = {part["at"] for r in rows for part in r["parts"]}
        devices[device] = {
            "views": got.get("views"),
            "covered": round(sum(float(p["share"]) for p in pages), 4),
            "pages": rows,
            # parts with links that lead to none of those pages (a part with nothing to press,
            # such as a trust strip, is left out)
            "quiet": [
                where[i]
                for i, s in enumerate(parts)
                if s.get("role") == "section" and targets[i] and where[i]["at"] not in used
            ],
        }
    return {"state": "ok", "parts": len(parts), "devices": devices}
