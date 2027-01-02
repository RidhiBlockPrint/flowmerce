"""Creative Strategist routes, mounted under /api/creative. Nothing is published: concepts, briefs,
tags and rules are stored in Flowmerce only, and Meta and Shopify are only read.

Every route checks the `view` permission like the rest of Flowmerce. Errors the page can explain
come back with a `code`: 400 bad_request, 404 not_found, 503 for a Supabase problem.
`brand` is 'ridhi' or 'cpc' on every route.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, date, datetime
from typing import Any

from fastapi import APIRouter, Body, Request, Response
from starlette.concurrency import run_in_threadpool

from ..seo.audit import audit
from ..seo.auth import require_perm
from ..seo.integrations.claude import ClaudeError
from ..seo.section_access import refusal
from ..seo.util import HttpError, read_limited
from ..shipping.supabase import SupabaseError
from . import (
    about_ad,
    agent,
    cards,
    competitor_ads,
    creators,
    footage,
    generate,
    google_page,
    makers,
    product_facts,
    products,
    review,
    review_themes,
    reviews,
    screenshots,
    service,
    tagging,
    taxonomy,
    tracking,
    versions,
    video_details,
    video_files,
)
from .config import (
    NEW_DB_SCHEMA,
    competitor_ads_on,
    creative_client,
    creative_schema,
    creators_on,
    faded_on,
    footage_on,
    google_on,
    reviews_on,
    store_for,
    tag_details_on,
    to_make_on,
    video_details_on,
    winners_on,
)

creative = APIRouter(prefix="/api/creative")
# Product fields the Products and Tags tabs never show (GET /products leaves them out; the server
# still reads them, e.g. for tagging and the AI pack).
_PAGE_SKIPS = frozenset(
    {"note", "url", "workspace_id", "store_id", "synced_at", "tagged_at", "model"}
    | {"facts", "facts_at"}
)

# One shared JSON-body marker for the write routes (FastAPI reads the request body into it).
_BODY: Any = Body(default={})

_SUPABASE_STATUS = {
    "not_configured": 503,
    "schema_missing": 503,
    "permission_denied": 503,
    "connection_failed": 503,
    "bad_request": 400,
    "not_found": 404,
    "conflict": 409,
}


def _call[T](fn: Callable[[], T]) -> T:
    """Run a service call and turn its known failures into explained HTTP errors."""
    try:
        return fn()
    except service.InputError as exc:
        raise HttpError(400, str(exc), "bad_request") from None
    except versions.NotReadyError as exc:
        raise HttpError(503, str(exc), "not_ready") from None
    except products.NotFoundError as exc:
        raise HttpError(404, str(exc), "not_found") from None
    except products.NotConfiguredError as exc:
        raise HttpError(412, str(exc), "pending_setup") from None
    except ValueError as exc:  # unknown brand from store_for()
        raise HttpError(400, str(exc), "bad_request") from None
    except ClaudeError as exc:
        # Claude's own failures (no key, overloaded, refused) are already explained; 502 because
        # the problem is upstream of Flowmerce, not in the request.
        raise HttpError(502, str(exc), "claude_error") from None
    except SupabaseError as exc:
        message = exc.message
        if exc.state == "schema_missing" and creative_schema() == NEW_DB_SCHEMA:
            message = (
                "A Creative or Ads table is missing in the new database (schema `flowmerce`): run "
                "the files in new-database-sql/ (cro_ads_creative_columns.sql, ads_functions.sql) "
                "first."
            )
        elif exc.state == "schema_missing":
            message = (
                "The Creative tables are missing, or the `creative` schema is not exposed in "
                "Supabase (Project Settings -> Data API -> Exposed schemas). Run "
                "db/central/115_ads.sql, 116_creative.sql and 120_creative_tags.sql first."
            )
        raise HttpError(_SUPABASE_STATUS.get(exc.state, 502), message, exc.state) from None


def _int(value: str | None, default: int, low: int, high: int) -> int:
    try:
        return max(low, min(high, int(value or default)))
    except (TypeError, ValueError):
        return default


def _date(value: str | None) -> date | None:
    """A `?from=`/`?to=` query value as a date, or None when it is absent."""
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise HttpError(400, "Dates must be in YYYY-MM-DD form.", "bad_request") from None


@creative.get("/insights")
def insights(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """What the ads showed over the period: formats, hooks and platforms.

    The period is `?from=`/`?to=` (the page's own date picker) when both are given, else the last
    `?days=` complete days. Answers from sample ads while no ad platform is connected; `source`
    says which it was.
    """
    require_perm(request, "view")
    days = _int(request.query_params.get("days"), 0, 0, 400) or None
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: service.findings(brand, days, since, until))


@creative.get("/trend")
def trend(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Day-by-day spend, CTR and ROAS over the period, for a chart.

    Same period rule as `/insights`: `?from=`/`?to=` win over `?days=`.
    """
    require_perm(request, "view")
    days = _int(request.query_params.get("days"), 0, 0, 400) or None
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: service.trend(brand, days, since, until))


@creative.get("/concepts")
def concepts(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The creative ideas for a store, newest first, each with its stage, linked ads and result."""
    require_perm(request, "view")
    return _call(lambda: tracking.overview(brand))


@creative.post("/concepts")
def save_concept(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Save one concept (from the AI pack, or written by hand) so it persists and gets a brief."""
    user = require_perm(request, "view")
    who = str(user.get("email") or user.get("name") or "team")
    out = _call(lambda: service.save_concept(brand, body, who))
    audit(
        user,
        "creative.concept.save",
        "creative_store",
        None,
        brand,
        f"Saved concept: {str(body.get('title') or '')[:100]}",
    )
    return out


@creative.get("/concepts/{concept_id}/ads")
def concept_ads(
    request: Request, concept_id: str, brand: str = "ridhi", q: str = ""
) -> dict[str, Any]:
    """The Meta ads that can be linked to one idea, the likeliest first (`?q=` searches them)."""
    require_perm(request, "view")
    return _call(lambda: tracking.choices(brand, concept_id, q))


@creative.patch("/concepts/{concept_id}/tracking")
def track_concept(
    request: Request, concept_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """One change to what became of an idea: {"link": [ad ids]}, {"unlink": ad id} or
    {"dropped": true|false}. Answers like GET /concepts."""
    user = require_perm(request, "view")
    who = str(user.get("email") or user.get("name") or "team")
    if body.get("link"):
        out = _call(lambda: tracking.link(brand, concept_id, body["link"], who))
        did = f"Linked {len(body['link'])} ads to an idea"
    elif body.get("unlink"):
        out = _call(lambda: tracking.unlink(brand, concept_id, str(body["unlink"])))
        did = f"Took ad {str(body['unlink'])[:40]} off an idea"
    elif isinstance(body.get("dropped"), bool):
        out = _call(lambda: tracking.drop(brand, concept_id, body["dropped"], who))
        did = "Dropped an idea" if body["dropped"] else "Brought an idea back"
    else:
        raise HttpError(400, "Send link, unlink or dropped.", "bad_request")
    audit(user, "creative.concept.track", "creative_concept", concept_id, brand, did)
    return out


@creative.get("/concepts/{concept_id}/brief")
def brief(request: Request, concept_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """The brief for one concept, as markdown ready to send to a designer or editor. The id is a
    number (samples, old database) or a uuid (new database)."""
    require_perm(request, "view")
    cid: int | str = int(concept_id) if concept_id.isdigit() else concept_id
    return _call(lambda: service.brief_for(cid, brand))


# ------------------------------------------------------------------------------ Claude's creative
@creative.get("/pack")
def pack(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The creative pack Claude wrote for this store, and whether a new one is being written.

    Reads only: opening the page never spends money. `POST /pack` asks for a new one.
    """
    require_perm(request, "view")
    return _call(lambda: generate.state(brand))


@creative.post("/pack")
def new_pack(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Ask Claude for a new creative pack. Returns at once; the work runs in the background."""
    user = require_perm(request, "view")
    who = str(user.get("email") or user.get("name") or "team")
    out = _call(lambda: generate.start(brand, who))
    audit(user, "creative.pack", "creative_store", None, brand, "Asked Claude for a creative pack")
    return out


@creative.get("/recommendations")
def recommendations(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """What Claude read in the trend, and whether a new round is being written.

    Reads only: opening the page never spends money. `POST /recommendations` asks for a new round.
    """
    require_perm(request, "view")
    return _call(lambda: generate.state_recs(brand))


@creative.post("/recommendations")
def new_recommendations(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Ask Claude for a new round of trend recommendations. Runs in the background."""
    user = require_perm(request, "view")
    who = str(user.get("email") or user.get("name") or "team")
    out = _call(lambda: generate.start_recs(brand, who))
    audit(
        user,
        "creative.recommendations",
        "creative_store",
        None,
        brand,
        "Asked Claude for trend recommendations",
    )
    return out


@creative.post("/variations")
def variations(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Fresh variations of one concept that already works, changing a single variable.

    The concept goes in the request body as `concept`; the answer is returned, not stored.
    """
    user = require_perm(request, "view")
    concept = body.get("concept") if isinstance(body, dict) else None
    out = _call(lambda: generate.variations(brand, concept if isinstance(concept, dict) else {}))
    audit(
        user,
        "creative.variations",
        "creative_store",
        None,
        brand,
        f"Asked Claude for variations of {str((concept or {}).get('title') or 'a concept')[:100]}",
    )
    return out


# --------------------------------------------------------- what it monitors: tags and patterns
def _user(request: Request) -> tuple[dict[str, Any], str]:
    user = require_perm(request, "view")
    return user, str(user.get("email") or user.get("name") or "team")


@creative.get("/taxonomy")
def get_taxonomy(request: Request) -> dict[str, list[str]]:
    """The allowed values of every tag."""
    require_perm(request, "view")
    return taxonomy.as_dict()


@creative.get("/patterns")
def get_patterns(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Every ad's verdict and tags, and results grouped by each tag. Same period rule as
    `/insights`: `?from=`/`?to=` win over `?days=`."""
    require_perm(request, "view")
    days = _int(request.query_params.get("days"), 0, 0, 400) or None
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: service.creative_patterns(brand, days, since, until))


@creative.get("/winners")
def get_winners(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """One card per creative with its results, tags and, for a video, where viewers left. Same
    period rule as `/insights`."""
    require_perm(request, "view")
    if not winners_on():
        raise HttpError(404, "Winners is switched off (CREATIVE_WINNERS).", "switched_off")
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(
        lambda: video_details.on_winners(brand, service.winners_page(brand, since, until))
    )


@creative.get("/winners/faded")
def get_faded(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Which losing cards of `/winners` sold well before these dates, by ad id."""
    require_perm(request, "view")
    if not (winners_on() and faded_on()):
        raise HttpError(404, "Faded ads are switched off (CREATIVE_FADED).", "switched_off")
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: service.faded_page(brand, since, until))


# What happens in an ad's video (CREATIVE_VIDEO_DETAILS; video_details.py; owner 22 Dec 2026).
def _video_on() -> None:
    if not video_details_on():
        raise HttpError(404, "Video notes are off (CREATIVE_VIDEO_DETAILS).", "switched_off")


def _may_change(user: dict[str, Any]) -> bool:
    """Whether this person has Creative at full."""
    return refusal(user.get("access"), "POST", "/api/creative/video") is None


def _finder(request: Request) -> None:
    """Only people who may choose a file look through the company's Dropbox."""
    if not _may_change(require_perm(request, "view")):
        raise HttpError(403, "Looking through Dropbox needs full Creative access.", "forbidden")


@creative.get("/video")
def get_video(request: Request, ad: str, brand: str = "ridhi") -> dict[str, Any]:
    """An ad's video: its file and notes, or the Dropbox files that may be it."""
    may_choose = _may_change(require_perm(request, "view"))
    _video_on()
    return _call(lambda: video_details.page(brand, ad, may_choose))


@creative.get("/video/files")
def get_video_files(
    request: Request, ad: str, q: str = "", brand: str = "ridhi"
) -> dict[str, Any]:
    """Dropbox videos that may be this ad's: by its code, or by a name a person typed (`q`)."""
    _finder(request)
    _video_on()
    return {"files": _call(lambda: video_details.files(brand, ad, q[:200]))}


@creative.get("/video/thumb")
def get_video_thumb(request: Request, path: str) -> Response:
    """A small picture of a Dropbox video, to tell versions apart."""
    _finder(request)
    _video_on()
    data = _call(lambda: video_files.picture(path[:1000]))
    headers = {"Cache-Control": "private, max-age=3600"}
    return Response(content=data, media_type="image/jpeg", headers=headers)


@creative.post("/video")
def post_video(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """One step of an ad's video: {"ad", "seen"} with "file" (a Dropbox path), "read" (paid: at
    most $0.10) or "check"."""
    user, by = _user(request)
    _video_on()
    out = _call(lambda: video_details.change(brand, body, by))
    step = next((k for k in ("file", "read", "check") if body.get(k)), "")
    audit(user, f"creative.video.{step}", "ad", out["adId"], brand, out["file"]["name"])
    return out


def _reviews_on() -> None:
    if not reviews_on():
        raise HttpError(404, "Customer words are off (CREATIVE_REVIEWS).", "switched_off")


@creative.get("/reviews")
def get_reviews(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Customer words: why people buy, their worries and phrases, by product type."""
    require_perm(request, "view")
    _reviews_on()
    return _call(lambda: review_themes.page(brand))


@creative.post("/reviews")
def post_reviews(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """One step: {"read": page} reads the next reviews from Judge.me (free); {"sort": product
    type} asks Claude for its themes (paid)."""
    user, by = _user(request)
    _reviews_on()
    kind = str(body.get("sort") or "")
    if kind:
        out = _call(lambda: review_themes.sort(brand, kind, by))
        audit(user, "creative.reviews.sort", "product_type", kind, brand, kind)
        return out
    start = _int(str(body.get("read") or ""), 1, 1, 10_000)
    out = _call(lambda: reviews.read(brand, start))
    audit(user, "creative.reviews.read", "page", str(start), brand, f"{out['kept']} reviews")
    return out


@creative.get("/google")
def get_google(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The lines, pictures and videos of the brand's Google ads, from the last daily read. No
    request to Google and no Claude call."""
    require_perm(request, "view")
    if not google_on():
        raise HttpError(404, "Google is switched off (CREATIVE_GOOGLE).", "switched_off")
    return _call(lambda: google_page.page(brand))


@creative.post("/google/{ad_id}/words")
def write_google_lines(request: Request, ad_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Ask Claude for new lines in place of one Google ad's weak ones (costs money). Answers with
    the page; nothing is changed at Google."""
    user, _who = _user(request)
    if not google_on():
        raise HttpError(404, "Google is switched off (CREATIVE_GOOGLE).", "switched_off")
    out = _call(lambda: google_page.write_lines(brand, ad_id))
    audit(user, "creative.google.words", "creative_google_ad", ad_id, brand,
          "Asked Claude for new lines of a Google ad")
    return out


@creative.get("/video-hooks")
def get_video_hooks(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Every video ad's share of people who stay through each quarter, and what the editors should
    make next. Same period rule as `/insights`. Worked out from Meta's figures: no Claude call."""
    require_perm(request, "view")
    days = _int(request.query_params.get("days"), 0, 0, 400) or None
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: service.video_hooks(brand, days, since, until))


@creative.get("/ad-details")
def get_ad_details(request: Request, ad: str, brand: str = "ridhi") -> dict[str, Any]:
    """One ad with its ad set and campaign, read when somebody opens it on Video hooks."""
    require_perm(request, "view")
    since = _date(request.query_params.get("from"))
    until = _date(request.query_params.get("to"))
    return _call(lambda: about_ad.details(brand, ad, since, until))


# ------------------------------------------------------------------------------------------
# My creatives and who made each ad (CREATIVE_CREATORS; creators.py, makers.py; owner 14 Dec 2026).
# /creators* is its own section in Settings → Team (seo/section_access.py), so editors and
# designers can be given it without the rest of Creative, whose pages show money.
def _creators_on() -> None:
    if not creators_on():
        raise HttpError(404, "My creatives is switched off (CREATIVE_CREATORS).", "switched_off")


def _who(user: dict[str, Any]) -> dict[str, str | None]:
    """The person asking: their sign-in id and workspace, both None where nobody signs in."""
    access = user.get("access") or {}
    return {
        "me": str(access.get("auth_id") or "") or None,
        "workspace": str(access.get("workspace_id") or "") or None,
    }


@creative.get("/creators")
def get_creators(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Creative > My creatives: a page of ads with their figures beside the team's, and who made
    each. No money. Filters: format, hook (strong/usual/weak), status (running/stopped), maker
    ("me", "none" or a person's id), q, sort, page; same period rule as `/insights`."""
    user = require_perm(request, "view")
    _creators_on()
    q = request.query_params
    ask = creators.Ask(
        format=q.get("format") or "",
        hook=q.get("hook") or "",
        status=q.get("status") or "",
        maker=q.get("maker") or "",
        q=(q.get("q") or "")[:100],
        sort=q.get("sort") or "newest",
        page=_int(q.get("page"), 0, 0, 10_000),
    )
    since, until = _date(q.get("from")), _date(q.get("to"))
    return _call(lambda: service.creators_page(brand, since, until, ask, _who(user)))


@creative.get("/creators/ad")
def get_creator_ad(request: Request, ad: str, brand: str = "ridhi") -> dict[str, Any]:
    """One ad's first and last day shown over its whole life (read when its row is opened)."""
    require_perm(request, "view")
    _creators_on()
    return _call(lambda: service.creator_ad_dates(brand, ad))


@creative.get("/makers")
def get_makers(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Who made each ad and the team to pick from, for Ad tags."""
    user = require_perm(request, "view")
    _creators_on()
    people = makers.team(_who(user)["workspace"])
    return _call(lambda: {"people": people, "madeBy": makers.by_ad(brand)})


@creative.put("/makers")
def put_makers(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Give ads one maker from Settings → Team, or none: {"adIds": [...], "madeBy": id or null}."""
    user, who = _user(request)
    _creators_on()
    people = makers.team(_who(user)["workspace"])
    out = _call(lambda: makers.save(brand, body.get("adIds"), body.get("madeBy"), people, who))
    name = next((p["name"] for p in people if p["id"] == out["madeBy"]), "nobody")
    audit(
        user,
        "creative.makers.edit",
        "creative_store",
        None,
        brand,
        f"Made by {name} on {len(out['adIds'])} ads",
    )
    return out


# ------------------------------------------------------------------------------------------
# To make: the board of work (CREATIVE_TO_MAKE; board.py, cards.py; owner 22 Dec 2026). /board*
# belongs to the My creatives section (seo/section_access.py) and shows no money.
def _board_on() -> None:
    if not to_make_on():
        raise HttpError(404, "To make is switched off (CREATIVE_TO_MAKE).", "switched_off")


def _owners(user: dict[str, Any]) -> list[dict[str, Any]]:
    return cards.owners(makers.team(_who(user)["workspace"]), user)


@creative.get("/board")
def get_board(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The board: the cards by stage and the ideas."""
    require_perm(request, "view")
    _board_on()
    return _call(lambda: cards.page(brand))


@creative.get("/board/suggestions")
def get_board_suggestions(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """One suggested next version per winning ad, for the Idea column."""
    require_perm(request, "view")
    _board_on()
    return _call(lambda: cards.suggestions(brand))


@creative.get("/board/choices")
def get_board_choices(request: Request, ad: str, brand: str = "ridhi") -> dict[str, Any]:
    """The versions that can be made of one ad (Winners > Make a new version)."""
    require_perm(request, "view")
    _board_on()
    return _call(lambda: cards.choices(brand, ad))


def _footage_on(user: dict[str, Any]) -> None:
    """Only people who can change the board search Dropbox and the products (owner, 22 Dec 2026)."""
    _board_on()
    if not footage_on():
        raise HttpError(404, "Footage is switched off (CREATIVE_FOOTAGE).", "switched_off")
    if not _may_fill(user):
        raise HttpError(403, "Your role can read the board, not change it.", "forbidden")


def _asker(user: dict[str, Any]) -> cards.Asker:
    """What decides whether a person sees a test's budget and sales and may approve its words:
    Creative Strategist access, at View or Full (owner, 29 Dec 2026)."""
    access = user.get("access")
    return cards.Asker(
        _who(user)["me"], refusal(access, "GET", "/api/creative/winners") is None
    )


def _may_fill(user: dict[str, Any]) -> bool:
    return refusal(user.get("access"), "POST", "/api/creative/board") is None


@creative.get("/board/footage")
def get_board_footage(request: Request, q: str = "") -> dict[str, Any]:
    """Pictures and videos in Dropbox whose name has these words."""
    _footage_on(require_perm(request, "view"))
    return {"files": _call(lambda: footage.search(q[:200]))}


@creative.get("/board/products")
def get_board_products(request: Request, q: str = "", brand: str = "ridhi") -> dict[str, Any]:
    """The store's active products whose title has these words."""
    _footage_on(require_perm(request, "view"))
    return {"products": _call(lambda: product_facts.search(brand, q[:200]))}


@creative.get("/board/{card_id}/thumb")
def get_board_thumb(
    request: Request, card_id: str, path: str, brand: str = "ridhi"
) -> Response:
    """A small picture of a Dropbox file: any for those who may search, else an attached one."""
    user = require_perm(request, "view")
    _board_on()
    if not footage_on():
        raise HttpError(404, "Footage is switched off (CREATIVE_FOOTAGE).", "switched_off")
    data = _call(lambda: footage.picture(brand, card_id, path[:1000], _may_fill(user)))
    headers = {"Cache-Control": "private, max-age=3600"}
    return Response(content=data, media_type="image/jpeg", headers=headers)


@creative.get("/board/{card_id}")
def get_board_card(request: Request, card_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """The one-page brief of a card, with the people who can be given the work."""
    user = require_perm(request, "view")
    _board_on()
    return _call(lambda: {**cards.one(brand, card_id, _asker(user)), "people": _owners(user)})


@creative.post("/board")
def post_board(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Start an idea: {"source": version, concept, plan or pack, "id", "adId", "concept"}."""
    user, by = _user(request)
    _board_on()
    out = _call(lambda: cards.start(brand, body, by))
    audit(user, "creative.board.start", "creative_card", out["id"], brand, out["title"])
    return out


@creative.patch("/board/{card_id}")
def patch_board(
    request: Request, card_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """One change of a card: {"seen", and one of owner, due, words, note, kind, approve, move,
    liveAd, footage or product}."""
    user, by = _user(request)
    _board_on()
    owners = _owners(user)
    out = _call(lambda: cards.change(brand, card_id, body, owners, by, _asker(user)))
    done = out["history"][0]["what"] if out["history"] else out["title"]
    audit(user, "creative.board.change", "creative_card", card_id, brand, done)
    return {**out, "people": owners}


@creative.get("/new-ads")
def get_new_ads(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The ads made in the last 7 days, newest first, and how many have no tags yet."""
    require_perm(request, "view")
    return _call(lambda: service.new_ads(brand))


@creative.get("/to-tag")
def get_to_tag(request: Request, fresh: bool = False) -> list[dict[str, Any]]:
    """New ads and products without tags, for every brand (kept 5 minutes unless `fresh`)."""
    require_perm(request, "view")
    return _call(lambda: service.to_tag(fresh))


@creative.get("/rules")
def get_rules(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The store's winner / loser thresholds and season calendar."""
    require_perm(request, "view")
    return _call(lambda: service.rules(brand))


@creative.put("/rules")
def put_rules(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Change min_impressions or breakeven_roas (min_spend, target_roas: set on Ads > Rules)."""
    user, who = _user(request)
    out = _call(lambda: service.save_rule(brand, body, who))
    audit(user, "creative.rules", "creative_store", None, brand, "Changed winner/loser rules")
    return out


@creative.put("/seasons")
def put_seasons(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Change season date ranges: {"seasons": [{"season", "start", "end"}]} (MM-DD)."""
    user, _who = _user(request)
    out = _call(lambda: service.save_seasons(brand, body.get("seasons")))
    audit(user, "creative.seasons", "creative_store", None, brand, "Changed the season calendar")
    return out


@creative.get("/products")
def get_products(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The store's products with print, color, category and season fit."""
    require_perm(request, "view")

    def listed() -> dict[str, Any]:
        rows = products.listing(brand)
        # What the free rule check says, so the page can show why a product is still to review.
        # Fields the page never shows are left out: the whole catalogue was 624 KB (2 Dec 2026).
        return {
            "brand": brand,
            "products": [
                {**{k: v for k, v in p.items() if k not in _PAGE_SKIPS}, "rule": review.check(p)}
                for p in rows
            ],
        }

    return _call(listed)


@creative.post("/products/auto-confirm")
def auto_confirm_products(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Confirm every product Claude tagged whose tags the product type or title agrees with."""
    user, _who = _user(request)
    out = _call(lambda: review.auto_confirm(brand))
    audit(user, "creative.product.autoconfirm", "creative_store", None, brand,
          f"Rule check confirmed {out['confirmed']} products")
    return out


@creative.post("/products/apply-rules")
def apply_product_rules(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Take the product type / title's category where Claude chose another."""
    user, _who = _user(request)
    out = _call(lambda: review.apply_rules(brand))
    audit(user, "creative.product.applyrules", "creative_store", None, brand,
          f"Rules set the category of {out['changed']} products")
    return out


@creative.post("/products/confirm")
def confirm_products(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Confirm Claude's tags on many products at once: {"handles": [...]}."""
    user, _who = _user(request)
    out = _call(lambda: review.confirm_products(brand, body.get("handles")))
    audit(user, "creative.product.confirm", "creative_store", None, brand,
          f"Confirmed {out['confirmed']} products")
    return out


@creative.post("/tags/confirm")
def confirm_ad_tags(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Confirm Claude's tags on many ads at once: {"adIds": [...]}."""
    user, _who = _user(request)
    confirm = tagging.confirm_creatives if tag_details_on() else review.confirm_ads
    out = _call(lambda: confirm(brand, body.get("adIds")))
    audit(user, "creative.tags.confirm", "creative_store", None, brand,
          f"Confirmed tags of {out['confirmed']} ads")
    return out


@creative.post("/products/sync")
def sync_products(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Read the store's active products from Shopify (read-only)."""
    user, _who = _user(request)
    out = _call(lambda: products.sync(brand))
    audit(user, "creative.products.sync", "creative_store", None, brand,
          f"Read {out['products']} products from Shopify")
    return out


@creative.post("/products/tag")
def tag_products(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Let Claude tag up to `limit` untagged products (default 20)."""
    user, _who = _user(request)
    limit = _int(str(body.get("limit") or ""), 20, 1, tagging.MAX_BATCH)
    out = _call(lambda: tagging.tag_products(brand, limit, bool(body.get("retag"))))
    audit(user, "creative.products.tag", "creative_store", None, brand,
          f"Claude tagged {out['tagged']} products")
    return out


@creative.patch("/products/{handle}")
def patch_product(
    request: Request, handle: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Correct or confirm a product's attributes (addressed by its Shopify handle)."""
    user, _who = _user(request)
    out = _call(lambda: {"product": products.update(brand, handle, body)})
    audit(user, "creative.product.edit", "creative_store", None, brand, f"Edited product {handle}")
    return out


@creative.post("/tags/run")
def tag_ads(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Let Claude tag up to `limit` untagged ads (default 20), newest first; with
    {"retag": true, "adIds": [...]} make its old, unconfirmed tags of those ads again instead."""
    user, _who = _user(request)
    limit = _int(str(body.get("limit") or ""), 20, 1, tagging.MAX_BATCH)
    again = bool(body.get("retag"))
    out = _call(
        lambda: tagging.retag_ads(brand, body.get("adIds"), limit)
        if again
        else tagging.tag_ads(brand, limit)
    )
    audit(user, "creative.tags.run", "creative_store", None, brand,
          f"Claude {'re-tagged' if again else 'tagged'} {out['tagged']} ads")
    return out


@creative.patch("/tags/{ad_id}")
def patch_ad_tags(
    request: Request, ad_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Correct or confirm an ad's tags; while CREATIVE_TAG_DETAILS is on, for all its copies."""
    user, _who = _user(request)
    if tag_details_on():
        saved = _call(lambda: tagging.settle_creative(brand, ad_id, body))
        audit(user, "creative.tags.edit", "creative_store", None, brand,
              f"Set the tags of ad {ad_id} and its copies ({len(saved)} ads)")
        return {"saved": len(saved)}
    out = _call(lambda: {"tags": tagging.update_ad(brand, ad_id, body)})
    audit(user, "creative.tags.edit", "creative_store", None, brand, f"Edited tags of ad {ad_id}")
    return out


# ---------------------------------------------------------------------- outputs: variations, briefs
@creative.post("/ads/{ad_id}/variations")
def ad_variations(request: Request, ad_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Claude's variations of one of the store's own ads (usually a winner); not stored."""
    user, _who = _user(request)
    out = _call(lambda: generate.ad_variations(brand, ad_id))
    audit(user, "creative.ad_variations", "creative_store", None, brand,
          f"Asked Claude for variations of ad {ad_id}")
    return out


@creative.get("/concepts/{concept_id}/designer-briefs")
def designer_briefs(request: Request, concept_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """The designer briefs written for one saved concept, newest first."""
    require_perm(request, "view")
    return _call(lambda: service.briefs_for(brand, concept_id))


@creative.post("/concepts/{concept_id}/designer-brief")
def new_designer_brief(request: Request, concept_id: str, brand: str = "ridhi") -> dict[str, Any]:
    """Claude writes a designer brief for one saved concept; kept as a draft."""
    user, who = _user(request)
    out = _call(lambda: generate.designer_brief(brand, concept_id, who))
    audit(user, "creative.designer_brief", "creative_store", None, brand,
          f"Claude wrote a designer brief for concept {concept_id}")
    return out


@creative.post("/briefs/{brief_id}/approve")
def approve_brief(request: Request, brief_id: int, brand: str = "ridhi") -> dict[str, Any]:
    """Approve a draft designer brief (records who and when)."""
    user, who = _user(request)
    out = _call(lambda: {"brief": service.approve_brief(brand, brief_id, who)})
    audit(user, "creative.brief.approve", "creative_store", None, brand,
          f"Approved brief {brief_id}")
    return out


# ---------------------------------------------------------------- video and static briefs
@creative.get("/version-briefs")
def version_briefs(request: Request, brand: str = "ridhi", kind: str = "video") -> dict[str, Any]:
    """The Video briefs or Static briefs sheet (`?kind=video|static`): every winner and the versions
    to make, with the team's status and words (owner, 9 Dec 2026)."""
    require_perm(request, "view")
    return _call(lambda: versions.briefs(brand, kind))


@creative.patch("/versions/{item_id}")
def save_version(
    request: Request, item_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Save one version's status, owner, due date, note or words, or approve its words."""
    user, who = _user(request)
    out = _call(lambda: versions.save(brand, item_id, body, who))
    audit(user, "creative.version.save", "creative_version", item_id, brand,
          ", ".join(sorted(body)) if isinstance(body, dict) else "")
    return out


@creative.post("/version-briefs/{kind}/{code}/words")
def draft_version_words(
    request: Request, kind: str, code: str, brand: str = "ridhi"
) -> dict[str, Any]:
    """Ask Claude for the words of one winner's versions that have none approved (costs money)."""
    user, who = _user(request)
    out = _call(lambda: versions.draft(brand, kind, code, who))
    audit(user, "creative.version.draft", "creative_version", f"{kind}:{code}", brand,
          "Asked Claude to draft the words")
    return out


@creative.put("/version-briefs/{kind}/picks/{ad_id}")
def pick_for_briefs(
    request: Request, kind: str, ad_id: str, brand: str = "ridhi", on: bool = True
) -> dict[str, Any]:
    """Put an ad on the Video or Static briefs by hand ("Brief this ad"), or take it off again
    (`on=false`)."""
    user, who = _user(request)
    out = _call(lambda: versions.pick(brand, kind, ad_id, on, who))
    audit(user, "creative.version.pick", "creative_version", f"{kind}:{ad_id}", brand,
          "Put on the briefs by hand" if on else "Taken off the briefs")
    return out


# ---------------------------------------------------------------- tag all (background)
@creative.get("/tag-all")
def tag_all_state(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Progress of the background tag-all jobs (products and ads) for a brand."""
    require_perm(request, "view")
    return _call(lambda: tagging.jobs(brand))


@creative.post("/tag-all")
def tag_all_start(request: Request, brand: str = "ridhi", kind: str = "products") -> dict[str, Any]:
    """Start tagging every untagged product (`kind=products`) or ad (`kind=ads`) with Claude, in the
    background, until none is left or today's Claude limit is reached."""
    user, who = _user(request)
    out = _call(lambda: tagging.start_all(brand, kind, who))
    audit(user, "creative.tag_all", "creative_store", None, brand, f"Started tagging all {kind}")
    return out


# ------------------------------------------------------------------------- the weekly agent
@creative.get("/agent")
def agent_state(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """This week's plan, whether the agent is on, and what it has spent. Reads only Flowmerce's own
    database; opening the page never spends money."""
    require_perm(request, "view")
    return _call(lambda: agent.state(brand))


@creative.patch("/agent")
def agent_switch(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Switch the Monday run on or off, for both brands. Creative at Full, as every other change
    here: section_access refuses View only (owner, 31 Dec 2026; it asked for SEO & Blog before)."""
    user = require_perm(request, "view")
    on = body.get("enabled") if isinstance(body, dict) else None
    if not isinstance(on, bool):
        raise HttpError(400, "enabled must be true or false.", "bad_request")
    agent.set_enabled(on, str(user.get("email") or user.get("name") or "team"))
    audit(user, "creative.agent.switch", "app_settings", agent.SETTINGS_KEY, "",
          f"Weekly agent {'on' if on else 'off'}")
    return _call(lambda: agent.state(brand))


@creative.post("/agent/run")
def agent_run(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Write this week's plan now. Returns at once; the work runs in the background."""
    user, who = _user(request)
    out = _call(lambda: agent.start(brand, who))
    audit(user, "creative.agent.run", "creative_store", None, brand, "Asked for this week's plan")
    return out


@creative.post("/agent/decide")
def agent_decide(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Approve, skip, finish or bring back one piece of work: {id, action, reason?}."""
    user, who = _user(request)
    item, action = str(body.get("id") or "")[:80], str(body.get("action") or "")[:20]
    reason = str(body.get("reason") or "")[:40]
    out = _call(lambda: agent.decide(brand, item, action, reason, who))
    title = next((i["title"] for i in out["items"] if i["id"] == item), "")
    audit(user, f"creative.agent.{action}", "creative_store", item, brand, title)
    return out


@creative.post("/agent/brief")
def agent_brief(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:
    """Claude writes the designer brief of one approved piece of work: {id}."""
    user, who = _user(request)
    item = str(body.get("id") or "")[:80]
    out = _call(lambda: agent.write_brief(brand, item, who))
    audit(user, "creative.agent.brief", "creative_store", item, brand, "Designer brief written")
    return out


# ------------------------------------------------------------------------------------------
# Competitor ads (CREATIVE_COMPETITOR_ADS, new-database-sql/competitors.sql;
# creative/competitor_ads.py, creative/screenshots.py)
def _competitor_ads_on() -> None:
    if not competitor_ads_on():
        raise HttpError(
            404, "Competitor ads are switched off (CREATIVE_COMPETITOR_ADS).", "switched_off"
        )


def _logged[T](fn: Callable[[], T]) -> T:
    """A Competitor ads call. A value or picture that cannot be used (CompetitorAdError,
    ScreenshotError, both ValueErrors) is _call's 400 saying what to do; a storage failure is a 503
    naming the picture."""
    try:
        return _call(fn)
    except screenshots.StorageError as exc:
        raise HttpError(503, str(exc), "storage_error") from None


def _client() -> Any:
    return creative_client()


@creative.get("/competitor-ads")
def competitor_ads_view(request: Request, brand: str = "ridhi", page: str = "0") -> dict[str, Any]:
    """The Competitor ads tab in one answer: a page of the log and ours-vs-theirs tag shares."""
    require_perm(request, "view")
    _competitor_ads_on()
    return _logged(lambda: competitor_ads.ads_view(brand, _int(page, 0, 0, 10_000), _client()))


@creative.get("/competitor-ads/competitors")
def competitor_ad_choices(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """The competitors the Add form offers (loaded when the form opens)."""
    require_perm(request, "view")
    _competitor_ads_on()
    _logged(lambda: store_for(brand))  # an unknown brand is a 400
    rows = _logged(lambda: competitor_ads.competitor_choices(brand, _client()))
    return {"brand": brand, "competitors": rows}


@creative.post("/competitor-ads")
def add_competitor_ad(
    request: Request, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Log one competitor ad (manual entry; nothing is read from the competitor's site)."""
    user, who = _user(request)
    _competitor_ads_on()
    row = _logged(lambda: competitor_ads.add(brand, body, who, _client(), datetime.now(UTC)))
    audit(user, "creative.competitor_ad_add", "creative_competitor_ad", row.get("id"), brand,
          summary=f"Competitor ads: logged {str(row.get('ad_link'))[:120]}")
    return row


@creative.patch("/competitor-ads/{ad_id}")
def change_competitor_ad(
    request: Request, ad_id: str, brand: str = "ridhi", body: dict[str, Any] = _BODY
) -> dict[str, Any]:  # noqa: B008
    """Change the tags or notes of one logged competitor ad."""
    user, who = _user(request)
    _competitor_ads_on()
    row = _logged(
        lambda: competitor_ads.change(brand, ad_id, body, who, _client(), datetime.now(UTC))
    )
    audit(user, "creative.competitor_ad_change", "creative_competitor_ad", ad_id, brand,
          summary=f"Competitor ads: changed {', '.join(sorted(body))}")
    return row


@creative.post("/competitor-ads/screenshot")
async def save_competitor_screenshot(request: Request, brand: str = "ridhi") -> dict[str, Any]:
    """Keep one screenshot (the request body is the picture itself) in the private bucket; returns
    its path, which the ad is then saved with."""
    require_perm(request, "view")
    _competitor_ads_on()
    store = _logged(lambda: store_for(brand))
    # Read in chunks and stop past 2 MB, so a huge body never sits in the Droplet's memory; the
    # upload (time limit, retries) runs off the event loop so other requests never wait on it.
    data = await read_limited(request, screenshots.MAX_BYTES)
    kind = request.headers.get("content-type") or ""
    path = await run_in_threadpool(
        _logged, lambda: screenshots.save(store, data, kind, screenshots.storage())
    )
    return {"path": path}


@creative.get("/competitor-ads/screenshot/{folder}/{name}")
def competitor_screenshot(request: Request, folder: str, name: str) -> Response:
    """One stored screenshot, for the page (the bucket itself is private)."""
    require_perm(request, "view")
    _competitor_ads_on()
    content, kind = _logged(lambda: screenshots.read(f"{folder}/{name}", screenshots.storage()))
    return Response(content, media_type=kind, headers={"Cache-Control": "private, max-age=86400"})
