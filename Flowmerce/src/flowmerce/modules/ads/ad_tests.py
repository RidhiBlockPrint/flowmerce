"""The media buyer's copy tests and audience tests, as plain rules (owner, 9 Dec 2026, from the
"Media buyer action plan" sheet, steps 3 to 5): which winners are worth one, and how the running
ones are doing. No database, no network: Ads > Today (today_service.py) hands in the ad rows of the
last 7 days and the rules, and shows the candidates and the answers as cards.

A running test is recognised by the ad set names the sheet tells the media buyer to use:
  "CR396 | Copy test | 12-Dec-26"            the same winning ad with 3 texts
  "CR396 | CONTROL | 12-Dec-26"              the unchanged copy of a winner's ad set
  "CR396 | TEST - Placements | 12-Dec-26"    the copy with one setting changed
so nothing has to be typed into Flowmerce for the results to show.

Errors: nothing here fails; an ad set whose name does not follow the pattern is simply not a test.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from typing import Any

# The sheet named 6 winners for copy tests; more would not get a fair budget in one week.
MOST_COPY_CANDIDATES = 6
# The three audience tests of STEP 5, each changing one setting of the TEST copy: its key and the
# label its ad set name carries.
AUDIENCE_TESTS: tuple[tuple[str, str], ...] = (
    ("placements", "Placements"),
    ("purchases", "Optimise for purchases"),
    ("suggestions", "Audience suggestions"),
)
AUDIENCE_LABEL = dict(AUDIENCE_TESTS)

_PART = re.compile(r"\s*\|\s*")
_TEST = re.compile(r"^test\s*[-–—:]?\s*(.*)$", re.I)


def read_ad_set(name: str) -> dict[str, str] | None:
    """What a test ad set's name says: {kind: copy|control|test, code, test} or None."""
    parts = [p for p in _PART.split(name.strip()) if p]
    if len(parts) < 2:
        return None
    code, label = parts[0].upper(), parts[1]
    if label.lower() == "copy test":
        return {"kind": "copy", "code": code, "test": ""}
    if label.upper() == "CONTROL":
        return {"kind": "control", "code": code, "test": ""}
    m = _TEST.match(label)
    if m and m.group(1):
        return {"kind": "test", "code": code, "test": _audience_key(m.group(1))}
    return None


def _audience_key(words: str) -> str:
    """'TEST - Optimise for Purchases' -> 'purchases'; an unknown test keeps its own words."""
    w = words.lower()
    for key, label in AUDIENCE_TESTS:
        if key in w or label.lower() in w:
            return key
    return words.strip()


# ------------------------------------------------------------------ copy tests
def copy_candidates(rows: Iterable[dict[str, Any]], r: dict[str, float]) -> list[dict[str, Any]]:
    """Live winners with enough sales for a copy test that have none running yet, most sales
    first."""
    rows = list(rows)
    busy = _codes_in_test(rows, "copy")
    wins = [
        a
        for a in _one_per_creative(rows)
        if a["code"] not in busy
        and a["lifetime"]["purchases"] >= r["copy_winner_purchases"]
        and (a["lifetime"]["roas"] or 0) >= r["win_roas"]
    ]
    return wins[:MOST_COPY_CANDIDATES]


def copy_results(rows: Iterable[dict[str, Any]], r: dict[str, float]) -> list[dict[str, Any]]:
    """Each running copy test with its texts' figures and the answer so far."""
    groups = _test_groups(rows, "copy")
    out = []
    for (code, ad_set), ads in groups.items():
        days = max((a["days_live"] or 0) for a in ads)
        texts = sorted((_figures(a) for a in ads), key=lambda t: -(t["roas"] or 0))
        out.append(
            {
                "code": code,
                "ad_set": ad_set,
                "days": days,
                "texts": texts,
                **copy_answer(texts, days, r),
            }
        )
    return out


def copy_answer(texts: list[dict[str, Any]], days: int, r: dict[str, float]) -> dict[str, str]:
    """After copy_test_days, the text with the best ROAS wins if it has copy_min_purchases."""
    if days < r["copy_test_days"]:
        return {"state": "running", "answer": f"Day {days} of {r['copy_test_days']:g}: too early."}
    able = [t for t in texts if t["purchases"] >= r["copy_min_purchases"]]
    if not able:
        return {
            "state": "unclear",
            "answer": f"No text has {r['copy_min_purchases']:g} purchases yet: no winner.",
        }
    best = max(able, key=lambda t: t["roas"] or 0)
    return {
        "state": "won",
        "answer": (
            f"{best['name']} wins at ROAS {best['roas']:.2f}. Use this text in the new versions; "
            "turn the other texts off."
        ),
    }


# ------------------------------------------------------------------ audience tests
def audience_candidates(
    rows: Iterable[dict[str, Any]], r: dict[str, float]
) -> list[dict[str, Any]]:
    """Proven live winners (audience_min_purchases at audience_min_roas) without a test running."""
    rows = list(rows)
    busy = _codes_in_test(rows, "control")
    return [
        a
        for a in _one_per_creative(rows)
        if a["code"] not in busy
        and a["lifetime"]["purchases"] >= r["audience_min_purchases"]
        and (a["lifetime"]["roas"] or 0) >= r["audience_min_roas"]
    ]


def audience_results(rows: Iterable[dict[str, Any]], r: dict[str, float]) -> list[dict[str, Any]]:
    """Each running audience test: the TEST copy against its CONTROL copy."""
    rows = list(rows)
    controls = {code: ads for (code, _set), ads in _test_groups(rows, "control").items()}
    out = []
    for (code, ad_set), ads in _test_groups(rows, "test").items():
        test = _together(ads)
        control = _together(controls.get(code, []))
        days = max((a["days_live"] or 0) for a in ads)
        name = (read_ad_set(ad_set) or {}).get("test", "")
        out.append(
            {
                "code": code,
                "ad_set": ad_set,
                "test": AUDIENCE_LABEL.get(name, name),
                "days": days,
                "control": control,
                "test_figures": test,
                **audience_answer(control, test, days, r),
            }
        )
    return out


def audience_answer(
    control: dict[str, Any], test: dict[str, Any], days: int, r: dict[str, float]
) -> dict[str, str]:
    """After audience_test_days the TEST copy wins with ROAS at least audience_win_pct above the
    CONTROL and audience_test_purchases purchases; otherwise it lost. The CONTROL goes off either
    way."""
    if not control["spend"]:
        return {"state": "unclear", "answer": "No CONTROL copy found with the same code."}
    if days < r["audience_test_days"]:
        return {
            "state": "running",
            "answer": f"Day {days} of {r['audience_test_days']:g}: too early.",
        }
    bar = (control["roas"] or 0) * (1 + r["audience_win_pct"] / 100)
    if (test["roas"] or 0) >= bar and test["purchases"] >= r["audience_test_purchases"]:
        return {
            "state": "won",
            "answer": (
                f"TEST wins: ROAS {test['roas']:.2f} against {control['roas'] or 0:.2f}. Keep the "
                "TEST copy, use this setting in new ad sets, turn the CONTROL copy off."
            ),
        }
    return {
        "state": "lost",
        "answer": (
            f"No win (needs ROAS {bar:.2f} and {r['audience_test_purchases']:g} purchases). Turn "
            "both copies off."
        ),
    }


def running_audience_tests(rows: Iterable[dict[str, Any]]) -> int:
    """How many winners have an audience test running now (the sheet allows 2 at a time)."""
    return len(_codes_in_test(list(rows), "control"))


# ------------------------------------------------------------------ helpers
def _one_per_creative(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Live ads, one per ad code (the same creative runs in ABO and CBO), the copy with the most
    purchases kept; catalogue ads and ads already inside a test are left out; most sales first."""
    best: dict[str, dict[str, Any]] = {}
    for a in rows:
        if (
            a["status"] != "ACTIVE"
            or a["campaign_type"] == "catalog"
            or not a["code"]
            or read_ad_set(a["ad_set"])
        ):
            continue
        kept = best.get(a["code"])
        if kept is None or a["lifetime"]["purchases"] > kept["lifetime"]["purchases"]:
            best[a["code"]] = a
    return sorted(best.values(), key=lambda a: -a["lifetime"]["purchases"])


def _test_groups(
    rows: Iterable[dict[str, Any]], kind: str
) -> dict[tuple[str, str], list[dict[str, Any]]]:
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for a in rows:
        found = read_ad_set(a["ad_set"])
        if found and found["kind"] == kind and a["status"] == "ACTIVE":
            groups[(found["code"], a["ad_set"])].append(a)
    return groups


def _codes_in_test(rows: list[dict[str, Any]], kind: str) -> set[str]:
    return {code for code, _set in _test_groups(rows, kind)}


def _figures(a: dict[str, Any]) -> dict[str, Any]:
    life = a["lifetime"]
    return {
        "id": a["id"],
        "name": a["name"],
        "spend": life["spend"],
        "purchases": life["purchases"],
        "roas": life["roas"],
    }


def _together(ads: list[dict[str, Any]]) -> dict[str, Any]:
    """Spend, purchases and ROAS of the ads of one ad set added up (each ad's lifetime is its time
    in this fresh ad set)."""
    spend = sum(a["lifetime"]["spend"] for a in ads)
    value = sum(a["lifetime"]["spend"] * (a["lifetime"]["roas"] or 0) for a in ads)
    purchases = sum(a["lifetime"]["purchases"] for a in ads)
    return {
        "spend": round(spend, 2),
        "purchases": purchases,
        "roas": round(value / spend, 2) if spend else None,
    }
