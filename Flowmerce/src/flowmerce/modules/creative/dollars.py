"""Creative Strategist in US dollars (owner, 11 Dec 2026: "change all the currency into dollars").

Ridhi's Meta account reports in rupees and CPC's in dollars. With CREATIVE_IN_DOLLARS on, every ad
figure Creative shows or gives Claude (spend, revenue, and so cost per purchase) and the spend
floors are in US dollars, at the rupee rate the team sets on Ads > Rules (ads fx_rates), so Ads and
Creative show the same dollars. Off by default: each account's own currency, as before.

The spend an ad needs before it is judged is set in dollars on Ads > Rules (22 Dec 2026):
`judging_spend` gives it in the money the figures are shown in.

One rate for everything: the one for today in the ad account's time zone, as the Ads pages use, so
figures and the rule are always turned at the same rate, whatever period is picked.

Error strategy: `rate` never fails loudly. An ad account or rate that cannot be read, or a rate
that was never set, keeps the account's own currency (the page labels it so) and logs why, so no
dollar figure is made up. `account_currency`, the Tracking page's label, fails as it did before.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

from ..shipping.supabase import SupabaseError
from .config import in_dollars_on

log = logging.getLogger(__name__)

USD = "USD"
MONEY_FIELDS = ("spend", "purchase_value")  # the ad rows' money; every other money figure follows


def account_currency(brand: str) -> str:
    """The currency the brand's Meta account reports in (USD before its first sync)."""
    from ..ads import data as ads_data

    return _currency_of(ads_data.account(f"meta:{brand}") or {})


def rate(brand: str) -> float | None:
    """Units of the brand's account currency for one US dollar today, when its figures are to be
    shown in dollars; None to keep them as they are (switched off, already dollars, or no rate)."""
    if not in_dollars_on():
        return None
    meta = _account_quietly(brand)
    if meta is None or _currency_of(meta) == USD:
        return None
    return _rate_of(brand, meta)


def judging_spend(brand: str, usd: float) -> float | None:
    """A spend limit set in dollars, in the money the brand's figures are shown in: dollars, or the
    account's own currency while CREATIVE_IN_DOLLARS is off. None when the account or its rate
    cannot be read, because rupees must never be judged against dollars."""
    meta = _account_quietly(brand)
    if meta is None:
        return None
    if _currency_of(meta) == USD:
        return usd
    per_dollar = _rate_of(brand, meta)
    if per_dollar is None:
        return None
    return usd if in_dollars_on() else round(usd * per_dollar, 2)


def _rate_of(brand: str, meta: Mapping[str, Any]) -> float | None:
    """Units of the account's currency for one US dollar today; None, logged, when never set."""
    from ..ads import data as ads_data
    from ..ads.sync import account_today

    currency = _currency_of(meta)
    found = ads_data.per_dollar(currency, account_today(str(meta.get("timezone") or "UTC")))
    if found is None:
        log.warning(
            "Creative %s: no %s rate from Ads > Rules; showing %s", brand, currency, currency
        )
    return found


def _currency_of(meta: Mapping[str, Any]) -> str:
    return str(meta.get("currency") or USD).strip().upper() or USD


def _account_quietly(brand: str) -> dict[str, Any] | None:
    from ..ads import data as ads_data

    try:
        return ads_data.account(f"meta:{brand}") or {}
    except SupabaseError as e:
        log.warning(
            "Creative %s: ad account not read (%s); keeping its own currency", brand, e.state
        )
        return None


def rows_in_dollars(rows: list[dict[str, Any]], per_dollar: float) -> list[dict[str, Any]]:
    """New ad rows with their money in dollars; the rows given are not changed."""
    return [row | {f: to_dollars(row.get(f), per_dollar) for f in MONEY_FIELDS} for row in rows]


def to_dollars(amount: Any, per_dollar: float) -> float | None:
    """An amount in the account's currency, in dollars (None stays None)."""
    return None if amount is None else float(amount) / per_dollar
