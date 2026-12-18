"""A read-only client for the Meta Marketing API (Graph API), using httpx (already a project
dependency).

* Only GET requests: nothing here can change a budget, a status or anything else in an ad account.
* The access token is sent in the Authorization header, never in a URL, and never appears in a log
  line, an error message or a return value (`_scrub` removes it from Meta's own error text too).
* Errors become `MetaError` with a plain `state` the page can explain: token_expired, rate_limited,
  permission, bad_request, connection_failed, error.
* Meta's request limits: every answer carries the account's usage; at 90% or more the client stops
  with rate_limited instead of being blocked, and the next round carries on.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Any

import httpx

from .config import META_API_VERSION, META_BASE_URL, MetaAccount

log = logging.getLogger(__name__)

# Insights fields read per ad per day. Purchases are Meta's `purchase` action and add-to-cart /
# checkout started its combined website + app counts (`omni_*`): these are the ones that reproduce
# the Daily sheet (checked 2026-11-24).
# ThruPlays (owner, 10 Dec 2026, for the media buyer's hold rate) are one more field of the same
# request, not another request.
# The ad's own name, ad set and campaign come along too: Meta's lists of campaigns, ad sets and ads
# leave out archived and deleted ones, but their days still have figures. The new database keeps
# figures only for ads it knows, so it makes a placeholder from these (ads_replace_daily).
INSIGHT_FIELDS = (
    "ad_id,ad_name,adset_id,adset_name,campaign_id,campaign_name,"
    "date_start,spend,impressions,inline_link_clicks,outbound_clicks,actions,action_values,"
    "video_play_actions,video_p25_watched_actions,video_p50_watched_actions,video_p75_watched_actions,"
    "video_p95_watched_actions,video_avg_time_watched_actions,video_thruplay_watched_actions"
)
MIN_PAGE = 25
# Seconds to wait before asking again after a network failure or a Meta server error (the last
# value is not used: the request has failed by then). Rides out a short outage of this computer's
# internet connection (seen 2026-11-24, about 6 minutes) together with the job's 5-minute retry.
RETRY_PAUSES = (5, 15, 45, 0)
RATE_LIMIT_CODES = {4, 17, 32, 613, *range(80000, 80015)}
USAGE_LIMIT_PCT = 90
THUMBNAIL_PX = 600  # width and height asked for an ad's picture
AD_FIELDS = "id,name,campaign_id,adset_id,effective_status,created_time"
IDS_PER_REQUEST = 50  # ads whose creative is read in one request (Meta's filter takes a list)


class MetaError(Exception):
    """A Meta request that failed, with a `state` the page can explain and a message without
    secrets."""

    def __init__(self, state: str, message: str, status: int = 0) -> None:
        super().__init__(message)
        self.state = state
        self.message = message
        self.status = status


@dataclass(frozen=True)
class TokenInfo:
    """When the access token stops working (None: never, or Meta did not say). `known` is False
    when the check itself failed (a limit, the network): the saved expiry is then kept, so the
    "sign-in expires" warning does not vanish for an hour (tester review, 18 Dec 2026)."""

    valid: bool
    expires_at: datetime | None
    known: bool = True


class MetaClient:
    """Read-only access to one brand's Meta ad account."""

    def __init__(
        self,
        account: MetaAccount,
        transport: httpx.BaseTransport | None = None,
        timeout: float = 90.0,
    ) -> None:
        self.account = account
        self.limited = False  # Meta's limit was reached in this round (see get)
        self._http = httpx.Client(
            base_url=f"{META_BASE_URL}/{META_API_VERSION}",
            headers={"Authorization": f"Bearer {account.token}", "User-Agent": "flowmerce-ads/1.0"},
            # A connection that cannot be opened in 15 s is retried (see get) rather than waited on.
            timeout=httpx.Timeout(timeout, connect=15.0),
            transport=transport,
        )

    def close(self) -> None:
        """Close the connection pool."""
        self._http.close()

    def __enter__(self) -> MetaClient:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ------------------------------------------------------------------ low level
    def _scrub(self, text: str) -> str:
        return text.replace(self.account.token, "<hidden>") if self.account.token else text

    def get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        """One GET. `path` is relative to the pinned API version, or a full `paging.next` URL from
        Meta. Once Meta's limit was reached in this round, nothing more is asked: the later steps
        (snapshot, audiences, pictures) only log their own failure, so without this each kept
        calling an account Meta had already blocked (tester review, 18 Dec 2026)."""
        if self.limited:
            raise MetaError(
                "rate_limited",
                "Meta's request limit was reached earlier in this round; the next round goes on.",
            )
        try:
            return self._get(path, params)
        except MetaError as e:
            if e.state == "rate_limited":
                self.limited = True
            raise

    def _get(self, path: str, params: dict[str, Any] | None) -> dict[str, Any]:
        last: Exception | None = None
        for attempt, pause in enumerate(RETRY_PAUSES):
            final = attempt == len(RETRY_PAUSES) - 1
            try:
                r = self._http.get(path, params=params)
            except httpx.HTTPError as e:  # a network blip: wait a little longer each time
                last = e
                if not final:
                    time.sleep(pause)
                    continue
                raise MetaError(
                    "connection_failed", f"Could not reach Meta ({type(e).__name__})."
                ) from None
            # A server error is asked again, except "too much data", which asking again the same
            # way cannot fix (rows() and daily() split the request instead).
            if r.status_code >= 500 and not final and b"reduce the amount of data" not in r.content:
                time.sleep(pause)
                continue
            return self._answer(r)
        raise MetaError("connection_failed", f"Could not reach Meta ({type(last).__name__}).")

    def _answer(self, r: httpx.Response) -> dict[str, Any]:
        try:
            body = r.json()
        except ValueError:
            raise MetaError(
                "error", f"Meta answered HTTP {r.status_code} without JSON.", r.status_code
            ) from None
        if not isinstance(body, dict):
            raise MetaError("error", "Meta answered with an unexpected shape.", r.status_code)
        if "error" in body:
            raise self._error(r.status_code, body["error"])
        self._check_usage(r.headers.get("x-business-use-case-usage"))
        # Meta also limits the ad account and the app as a whole (tester review, 18 Dec 2026).
        self._check_flat_usage(r.headers.get("x-ad-account-usage"), ("acc_id_util_pct",))
        self._check_flat_usage(
            r.headers.get("x-app-usage"), ("call_count", "total_cputime", "total_time")
        )
        return body

    def _error(self, status: int, err: Any) -> MetaError:
        e = err if isinstance(err, dict) else {}
        code = e.get("code")
        msg = self._scrub(str(e.get("message") or "")[:300])
        if code == 190:
            return MetaError(
                "token_expired",
                "The Meta access token has expired or was revoked. Create a new "
                "token and put it in .env (RIDHI_/CPC_META_ACCESS_TOKEN).",
                status,
            )
        if code in RATE_LIMIT_CODES:
            return MetaError(
                "rate_limited",
                "Meta's request limit for this ad account is reached for now. The "
                "next round tries again.",
                status,
            )
        if code in (10, 200, 294) or (code == 100 and "permission" in msg.lower()):
            return MetaError("permission", f"Meta refused access: {msg}", status)
        if "reduce the amount of data" in msg.lower():
            return MetaError("too_much", f"Meta asked for smaller requests: {msg}", status)
        if code == 2635:
            # Lasting: retrying every few minutes cannot fix it, and each retry re-reads the whole
            # account (tester review, 18 Dec 2026).
            return MetaError(
                "bad_request", f"Meta no longer accepts API {META_API_VERSION}: {msg}", status
            )
        if status == 400:
            return MetaError("bad_request", f"Meta rejected the request: {msg}", status)
        return MetaError("error", f"Meta error {status}: {msg}", status)

    def _check_usage(self, header: str | None) -> None:
        """Stop before Meta blocks the account: any usage figure at USAGE_LIMIT_PCT or more."""
        if not header:
            return
        try:
            usage = json.loads(header)
        except ValueError:
            return
        for entries in usage.values() if isinstance(usage, dict) else []:
            for u in entries if isinstance(entries, list) else []:
                worst = max(
                    float(u.get(k) or 0) for k in ("call_count", "total_cputime", "total_time")
                )
                if (
                    worst >= USAGE_LIMIT_PCT
                    or float(u.get("estimated_time_to_regain_access") or 0) > 0
                ):
                    raise MetaError(
                        "rate_limited",
                        f"Meta's request limit for this ad account is {worst:.0f}% "
                        "used. The sync stops here and carries on next round.",
                    )

    def _check_flat_usage(self, header: str | None, keys: tuple[str, ...]) -> None:
        """As _check_usage, for Meta's one-level usage headers ({"call_count": 28, ...})."""
        if not header:
            return
        try:
            usage = json.loads(header)
        except ValueError:
            return
        if not isinstance(usage, dict):
            return
        worst = max((float(usage.get(k) or 0) for k in keys), default=0.0)
        if worst >= USAGE_LIMIT_PCT:
            raise MetaError(
                "rate_limited",
                f"Meta's request limit is {worst:.0f}% used. The sync stops here and carries on "
                "next round.",
            )

    def rows(self, path: str, params: dict[str, Any]) -> Iterator[dict[str, Any]]:
        """Every row of a list answer, following Meta's `paging.next` links. When Meta asks for
        smaller requests, the page size is halved (down to MIN_PAGE) and the same page asked
        again."""
        body = self._page(path, params)
        while True:
            yield from body.get("data") or []
            nxt = (body.get("paging") or {}).get("next")
            if not nxt:
                return
            body = self._page(str(nxt), None)

    def _page(self, path: str, params: dict[str, Any] | None) -> dict[str, Any]:
        while True:
            try:
                return self.get(path, params)
            except MetaError as e:
                if e.state != "too_much":
                    raise
                if params is not None and int(params.get("limit") or 0) > MIN_PAGE:
                    params = {**params, "limit": int(params["limit"]) // 2}
                    continue
                m = re.search(r"([?&]limit=)(\d+)", path)
                if params is None and m and int(m.group(2)) > MIN_PAGE:
                    path = path[: m.start(2)] + str(int(m.group(2)) // 2) + path[m.end(2) :]
                    continue
                raise

    # ------------------------------------------------------------------ reads
    def account_info(self) -> dict[str, Any]:
        """Name, currency, time zone and status of the ad account."""
        return self.get(
            self.account.account_id,
            {"fields": "account_id,name,currency,timezone_name,account_status"},
        )

    def token_info(self) -> TokenInfo:
        """When the token stops working. A token that cannot be inspected counts as valid, expiry
        unknown."""
        try:
            d = self.get("debug_token", {"input_token": self.account.token}).get("data") or {}
        except MetaError as e:
            if e.state == "token_expired":
                return TokenInfo(False, None)
            return TokenInfo(True, None, known=False)
        ts = d.get("expires_at")
        expires = datetime.fromtimestamp(int(ts), UTC) if isinstance(ts, int) and ts > 0 else None
        return TokenInfo(bool(d.get("is_valid", True)), expires)

    def campaigns(self) -> list[dict[str, Any]]:
        """Every campaign with its status and budget."""
        return list(
            self.rows(
                f"{self.account.account_id}/campaigns",
                {
                    "fields": "id,name,objective,effective_status,daily_budget,lifetime_budget,"
                    "bid_strategy,created_time",
                    "limit": 200,
                },
            )
        )

    def ad_sets(self) -> list[dict[str, Any]]:
        """Every ad set with its campaign, status and budget."""
        return list(
            self.rows(
                f"{self.account.account_id}/adsets",
                {
                    "fields": "id,name,campaign_id,effective_status,daily_budget,optimization_goal",
                    "limit": 500,
                },
            )
        )

    def ads(self, ids: list[str] | None = None) -> list[dict[str, Any]]:
        """Every ad with its campaign, ad set, status and creative (post, video, thumbnail, and
        the copy and link that `ad_copy` reads); only the ads in `ids` when given (read
        IDS_PER_REQUEST at a time).

        Meta's thumbnails are 64 x 64 unless a size is asked for, too small to see a print in. If
        Meta rejects the size, the ads are read without it, so the sync never fails for a picture.
        The size goes on the request (as documented for creatives) and on the nested creative.
        This is the costly read (9 Dec 2026: all 1,050 CPC ads used 86% of Meta's hourly processing
        time); `ad_list` is the cheap one.
        """
        if ids is None:
            return self._ads_with_creative({})
        out: list[dict[str, Any]] = []
        for i in range(0, len(ids), IDS_PER_REQUEST):
            chunk = ids[i : i + IDS_PER_REQUEST]
            filtering = [{"field": "id", "operator": "IN", "value": chunk}]
            out += self._ads_with_creative({"filtering": json.dumps(filtering)})
        return out

    def _ads_with_creative(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        def read(size: str, sizes: dict[str, int]) -> list[dict[str, Any]]:
            return list(
                self.rows(
                    f"{self.account.account_id}/ads",
                    {
                        "fields": f"{AD_FIELDS},creative{size}{{id,object_type,video_id,"
                        "effective_object_story_id,thumbnail_url,body,title,object_story_spec,"
                        "asset_feed_spec}",
                        "limit": 100,
                        **params,
                        **sizes,
                    },
                )
            )

        try:
            return read(
                f".thumbnail_width({THUMBNAIL_PX}).thumbnail_height({THUMBNAIL_PX})",
                {"thumbnail_width": THUMBNAIL_PX, "thumbnail_height": THUMBNAIL_PX},
            )
        except MetaError as e:
            if e.state != "bad_request":
                raise
            log.warning("Ads: Meta refused the bigger ad pictures; reading the small ones.")
            return read("", {})

    def ad_list(self) -> list[dict[str, Any]]:
        """Every ad with its campaign, ad set, status and creative id only: no picture or copy, so
        Meta does little work for it. `light_ads.ads_to_read` compares the creative ids with the
        saved ones to find the ads whose creative must be read with `ads`."""
        return list(
            self.rows(
                f"{self.account.account_id}/ads",
                {"fields": f"{AD_FIELDS},creative{{id}}", "limit": 500},
            )
        )

    def daily(self, since: date, until: date) -> list[dict[str, Any]]:
        """One row per ad per account day with delivery between `since` and `until`, as ads.daily
        rows. When Meta asks for smaller requests, the days are read in two halves."""
        try:
            return [
                daily_row(r)
                for r in self.rows(
                    f"{self.account.account_id}/insights",
                    {
                        "level": "ad",
                        "time_increment": 1,
                        "fields": INSIGHT_FIELDS,
                        "limit": 500,
                        "time_range": json.dumps(
                            {"since": since.isoformat(), "until": until.isoformat()}
                        ),
                    },
                )
            ]
        except MetaError as e:
            if e.state != "too_much" or since >= until:
                raise
            mid = since + (until - since) // 2
            return self.daily(since, mid) + self.daily(mid + timedelta(days=1), until)

    def lifetime(self) -> list[dict[str, Any]]:
        """Each ad's totals since it started: {ad_id, spend, purchases, value}."""
        out = []
        for r in self.rows(
            f"{self.account.account_id}/insights",
            {
                "level": "ad",
                "date_preset": "maximum",
                "fields": "ad_id,spend,actions,action_values",
                "limit": 500,
            },
        ):
            acts, vals = _by_type(r.get("actions")), _by_type(r.get("action_values"))
            out.append(
                {
                    "ad_id": str(r.get("ad_id")),
                    "spend": _num(r.get("spend")),
                    "purchases": acts.get("purchase", 0.0),
                    "value": vals.get("purchase", 0.0),
                }
            )
        return out

    def snapshot(self, since: date, until: date) -> list[dict[str, Any]]:
        """Reach, frequency, ThruPlays and Meta's rankings for since..until as a whole (reach and
        frequency cannot be added up from days), for the account, every ad set and every ad with
        delivery; plus the learning status of every active ad set (rows of flowmerce.ads_snapshot,
        spend in the account's currency)."""
        span = json.dumps({"since": since.isoformat(), "until": until.isoformat()})
        out: list[dict[str, Any]] = []
        for level, id_field, extra in (
            ("account", "account_id", ""),
            ("adset", "adset_id", ""),
            ("ad", "ad_id", f",{RANKING_FIELDS}"),
        ):
            for r in self.rows(
                f"{self.account.account_id}/insights",
                {
                    "level": level,
                    "time_range": span,
                    "fields": f"{id_field},{SNAPSHOT_FIELDS}{extra}",
                    "limit": 500,
                },
            ):
                out.append(snapshot_row("ad_set" if level == "adset" else level, id_field, r))
        learning = self.learning()
        seen = {r["external_id"] for r in out if r["level"] == "ad_set"}
        for r in out:
            if r["level"] == "ad_set":
                r["learning_status"] = learning.get(r["external_id"])
        for set_id, status in learning.items():  # active, but no delivery in the window
            if set_id not in seen:
                out.append(
                    {
                        **snapshot_row("ad_set", "adset_id", {"adset_id": set_id}),
                        "learning_status": status,
                    }
                )
        return out

    def audience(self, since: date, until: date) -> list[dict[str, Any]]:
        """Ads > Audiences (team feedback, 12 Dec 2026): each campaign's spend and purchases for
        since..until by age and gender, and by platform, placement and device. One request per
        split (rows of flowmerce.ads_audience, amounts in the account's currency)."""
        span = json.dumps({"since": since.isoformat(), "until": until.isoformat()})
        out: list[dict[str, Any]] = []
        for split, breakdowns in AUDIENCE_SPLITS:
            for r in self.rows(
                f"{self.account.account_id}/insights",
                {
                    "level": "campaign",
                    "time_range": span,
                    "breakdowns": ",".join(breakdowns),
                    "fields": AUDIENCE_FIELDS,
                    "limit": 500,
                },
            ):
                out.append(audience_row(split, breakdowns, r))
        return out

    def image_sizes(self, hashes: list[str]) -> dict[str, tuple[int, int]]:
        """Ads > Checks (point 7, 12 Dec 2026): width and height of the account's images by hash,
        IDS_PER_REQUEST at a time. A hash Meta does not return is left out."""
        out: dict[str, tuple[int, int]] = {}
        for i in range(0, len(hashes), IDS_PER_REQUEST):
            got = self.get(
                f"{self.account.account_id}/adimages",
                {
                    "hashes": json.dumps(hashes[i : i + IDS_PER_REQUEST]),
                    "fields": "hash,width,height",
                },
            )
            for im in got.get("data") or []:
                if im.get("hash") and im.get("width") and im.get("height"):
                    out[str(im["hash"])] = (int(im["width"]), int(im["height"]))
        return out

    def video_sizes(self, ids: set[str]) -> dict[str, tuple[int, int]]:
        """Width and height of the given videos, from the ad account's video library, newest first,
        stopping once all are found or after MEDIA_VIDEO_PAGES pages (live check, 12 Dec 2026:
        Meta refuses a single video's details to this app and no longer takes a list of ids, but
        the library gives each video's sizes). A video not found is left out."""
        out: dict[str, tuple[int, int]] = {}
        if not ids:
            return out
        seen = 0
        for v in self.rows(
            f"{self.account.account_id}/advideos",
            {"fields": "id,format", "limit": VIDEOS_PER_PAGE},
        ):
            seen += 1
            if str(v.get("id")) in ids and (size := video_size(v.get("format"))):
                out[str(v["id"])] = size
            if len(out) == len(ids) or seen >= MEDIA_VIDEO_PAGES * VIDEOS_PER_PAGE:
                break
        return out

    def learning(self) -> dict[str, str | None]:
        """{ad set id: LEARNING | SUCCESS | FAIL (learning limited) | None} for active ad sets."""
        return {
            str(s["id"]): (s.get("learning_stage_info") or {}).get("status")
            for s in self.rows(
                f"{self.account.account_id}/adsets",
                {
                    "fields": "id,learning_stage_info",
                    "effective_status": json.dumps(["ACTIVE"]),
                    "limit": 500,
                },
            )
        }

    def budget_changes(self, since: datetime) -> dict[str, datetime]:
        """Campaigns whose budget changed since `since`, from the account's activity log: {campaign
        id: when}."""
        out: dict[str, datetime] = {}
        for r in self.rows(
            f"{self.account.account_id}/activities",
            {
                "fields": "event_type,event_time,object_id",
                "since": int(since.timestamp()),
                "limit": 200,
            },
        ):
            if "budget" not in str(r.get("event_type") or ""):
                continue
            at = _when(r.get("event_time"))
            oid = str(r.get("object_id") or "")
            if at and oid and (oid not in out or at > out[oid]):
                out[oid] = at
        return out


# ------------------------------------------------------------------ parsing (pure)
def _num(v: Any) -> float:
    try:
        return float(v)
    except TypeError, ValueError:
        return 0.0


def _by_type(items: Any) -> dict[str, float]:
    """Meta's [{action_type, value}, ...] lists as {action_type: value}."""
    return {
        str(a.get("action_type")): _num(a.get("value")) for a in items or [] if isinstance(a, dict)
    }


# The 7-day snapshot (Diagnosis phase 3): fields for every level, and Meta's rankings (ads only).
SNAPSHOT_FIELDS = (
    "impressions,reach,frequency,spend,inline_link_clicks,actions,video_thruplay_watched_actions"
)
RANKING_FIELDS = "quality_ranking,engagement_rate_ranking,conversion_rate_ranking"


# Ads > Audiences: the two splits Meta reports purchases for (checked on Ridhi, 12 Dec 2026:
# both add up to the same purchases). Meta gives no purchases by region or city, so states come
# from Shopify's sales report instead.
AUDIENCE_SPLITS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("age_gender", ("age", "gender")),
    ("placement", ("publisher_platform", "platform_position", "impression_device")),
)
AUDIENCE_FIELDS = (
    "campaign_id,campaign_name,spend,impressions,inline_link_clicks,actions,action_values"
)


# Ads > Checks (point 7): the video library is read newest first, at most this many pages a run.
VIDEOS_PER_PAGE = 100
MEDIA_VIDEO_PAGES = 5


def media_of(creative: dict[str, Any] | None) -> list[tuple[str, str]]:
    """The images (by hash) and videos (by id) an ad's creative uses, each once: ("image", hash) or
    ("video", id). Empty for an ad shown from an existing post, whose pictures are in the post, and
    for a carousel, whose cards are square by design (neither is judged for a vertical version)."""
    cr = creative or {}
    spec = cr.get("object_story_spec") or {}
    link = spec.get("link_data") or {}
    feed = cr.get("asset_feed_spec") or {}
    video_data = spec.get("video_data") or {}
    found = [
        ("image", link.get("image_hash")),
        ("image", (spec.get("photo_data") or {}).get("image_hash")),
        *[("image", i.get("hash")) for i in feed.get("images") or []],
        ("video", cr.get("video_id")),
        ("video", video_data.get("video_id")),
        *[("video", v.get("video_id")) for v in feed.get("videos") or []],
    ]
    # A video's cover picture (video_data.image_hash) is not a picture of its own on the placements.
    out: list[tuple[str, str]] = []
    for kind, key in found:
        if key and (kind, str(key)) not in out:
            out.append((kind, str(key)))
    return out


def video_size(formats: Any) -> tuple[int, int] | None:
    """A video's width and height from Meta's list of its renditions (the largest)."""
    sized = [f for f in formats or [] if isinstance(f, dict) and f.get("width") and f.get("height")]
    if not sized:
        return None
    best = max(sized, key=lambda f: int(f["width"]) * int(f["height"]))
    return int(best["width"]), int(best["height"])


def audience_row(split: str, breakdowns: tuple[str, ...], r: dict[str, Any]) -> dict[str, Any]:
    """One campaign's figures for one segment ('65+|female', 'instagram|feed|iphone')."""
    return {
        "campaign_id": str(r.get("campaign_id") or ""),
        "campaign_name": str(r.get("campaign_name") or ""),
        "split": split,
        "segment": "|".join(str(r.get(b) or "unknown") for b in breakdowns),
        "spend": round(_num(r.get("spend")), 4),
        "impressions": int(_num(r.get("impressions"))),
        "link_clicks": int(_num(r.get("inline_link_clicks"))),
        "purchases": round(_by_type(r.get("actions")).get("purchase", 0.0), 2),
        "purchase_value": round(_by_type(r.get("action_values")).get("purchase", 0.0), 4),
    }


def _ranking(v: Any) -> str | None:
    """A ranking Meta actually gave (it says UNKNOWN below ~500 impressions)."""
    s = str(v or "").strip().upper()
    return s if s and s != "UNKNOWN" else None


def snapshot_row(level: str, id_field: str, r: dict[str, Any]) -> dict[str, Any]:
    """One insights row of a 7-day snapshot as an ads_snapshot row (no ids of the database)."""
    acts = _by_type(r.get("actions"))
    imp = int(_num(r.get("impressions")))
    reach = int(_num(r.get("reach")))
    freq = _num(r.get("frequency")) or (imp / reach if reach else 0.0)
    return {
        "level": level,
        "external_id": str(r.get(id_field) or ""),
        "impressions": imp,
        "reach": reach,
        "frequency": round(freq, 4) if freq else None,
        "spend": round(_num(r.get("spend")), 4),
        "link_clicks": int(_num(r.get("inline_link_clicks"))),
        "video_3s": int(acts.get("video_view", 0.0)),
        "thruplays": int(_by_type(r.get("video_thruplay_watched_actions")).get("video_view", 0.0)),
        "quality_ranking": _ranking(r.get("quality_ranking")),
        "engagement_ranking": _ranking(r.get("engagement_rate_ranking")),
        "conversion_ranking": _ranking(r.get("conversion_rate_ranking")),
        "learning_status": None,
    }


def _when(v: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(v).replace("+0000", "+00:00"))
    except ValueError:
        return None


def daily_row(r: dict[str, Any]) -> dict[str, Any]:
    """One Meta insights row (level=ad, one day) as an ads.daily row (amounts in the account's
    currency)."""
    acts, vals = _by_type(r.get("actions")), _by_type(r.get("action_values"))
    plays = _by_type(r.get("video_play_actions")).get("video_view", 0.0)
    avg_watch = _by_type(r.get("video_avg_time_watched_actions")).get("video_view", 0.0)

    def video(field: str) -> int:
        return int(_by_type(r.get(field)).get("video_view", 0.0))

    return {
        "ad_id": str(r.get("ad_id")),
        # Where the ad sits, for a placeholder when Meta's lists leave it out (archived or deleted).
        # The old database's replace_daily ignores these keys.
        "ad_name": str(r.get("ad_name") or ""),
        "ad_set_id": str(r.get("adset_id") or ""),
        "ad_set_name": str(r.get("adset_name") or ""),
        "campaign_id": str(r.get("campaign_id") or ""),
        "campaign_name": str(r.get("campaign_name") or ""),
        "day": str(r.get("date_start")),
        "spend": round(_num(r.get("spend")), 2),
        "impressions": int(_num(r.get("impressions"))),
        "clicks": int(_by_type(r.get("outbound_clicks")).get("outbound_click", 0.0)),
        "link_clicks": int(_num(r.get("inline_link_clicks"))),
        "lpv": int(acts.get("landing_page_view", 0.0)),
        "atc": int(acts.get("omni_add_to_cart", acts.get("add_to_cart", 0.0))),
        "ic": int(acts.get("omni_initiated_checkout", acts.get("initiate_checkout", 0.0))),
        "purchases": acts.get("purchase", 0.0),
        "value": round(vals.get("purchase", 0.0), 2),
        "v3": int(acts.get("video_view", 0.0)),
        "p25": video("video_p25_watched_actions"),
        "p50": video("video_p50_watched_actions"),
        "p75": video("video_p75_watched_actions"),
        "p95": video("video_p95_watched_actions"),
        "plays": int(plays),
        "watch_s": round(avg_watch * plays, 1),
        "thruplays": video("video_thruplay_watched_actions"),
    }


def minor_to_major(v: Any) -> float | None:
    """Meta's budgets are in the currency's smallest unit (cents, paise): '2000000' -> 20000.0. None
    when unset."""
    if v in (None, "", "0", 0):
        return None
    return round(_num(v) / 100, 2)


def ad_row(account_key: str, a: dict[str, Any]) -> dict[str, Any]:
    """One Meta ad as an ads.ads row (structure only; lifetime totals and video length are kept
    separately)."""
    cr = a.get("creative") or {}
    video_id = cr.get("video_id")
    return {
        "id": str(a["id"]),
        "account_key": account_key,
        "campaign_id": str(a.get("campaign_id") or ""),
        "ad_set_id": str(a.get("adset_id") or ""),
        "name": str(a.get("name") or ""),
        "status": str(a.get("effective_status") or ""),
        "created_time": a.get("created_time"),
        "post_id": cr.get("effective_object_story_id"),
        "format": "video"
        if video_id or str(cr.get("object_type") or "").upper() == "VIDEO"
        else "image",
        "video_id": str(video_id) if video_id else None,
        "thumbnail_url": cr.get("thumbnail_url"),
        "creative_id": str(cr["id"]) if cr.get("id") else None,  # the new database keeps creatives
    }


def _first(*values: Any) -> str | None:
    for v in values:
        if isinstance(v, str) and v.strip():
            return v.strip()
    return None


def _feed_text(feed: dict[str, Any], key: str) -> str | None:
    for entry in feed.get(key) or []:
        if isinstance(entry, dict) and str(entry.get("text") or "").strip():
            return str(entry["text"]).strip()
    return None


def ad_copy(a: dict[str, Any]) -> dict[str, str | None]:
    """The ad's own words and link, wherever this kind of creative keeps them: primary text,
    headline and destination URL. Kept apart from `ad_row` so the sync can still save an ad when
    the database does not have these columns yet (before 120_creative_tags.sql is run)."""
    cr = a.get("creative") or {}
    spec = cr.get("object_story_spec") or {}
    link_data = spec.get("link_data") or {}
    video_data = spec.get("video_data") or {}
    feed = cr.get("asset_feed_spec") or {}
    children = [c for c in link_data.get("child_attachments") or [] if isinstance(c, dict)]
    cta = ((video_data.get("call_to_action") or {}).get("value") or {}).get("link")
    feed_link = next(
        (
            str(e["website_url"])
            for e in feed.get("link_urls") or []
            if isinstance(e, dict) and e.get("website_url")
        ),
        None,
    )
    return {
        "primary_text": _first(
            cr.get("body"),
            link_data.get("message"),
            video_data.get("message"),
            _feed_text(feed, "bodies"),
        ),
        "headline": _first(
            cr.get("title"),
            link_data.get("name"),
            video_data.get("title"),
            _feed_text(feed, "titles"),
            *(c.get("name") for c in children),
        ),
        "link_url": _first(
            link_data.get("link"), *(c.get("link") for c in children), cta, feed_link
        ),
    }
