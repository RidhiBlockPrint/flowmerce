"""Where video ads keep and lose people, and what the editors are told to make. Arithmetic only."""

from __future__ import annotations

from datetime import date
from typing import Any

from flowmerce.modules.creative import agent_budget, agent_facts, prompts, service, watch
from flowmerce.modules.seo.db import run
from flowmerce.modules.seo.services import ai_budget

USUAL = (0.30, 0.50, 0.60, 0.70)


def video(
    ad_id: str,
    shares: tuple[float, ...] = USUAL,
    *,
    verdict: str = "average",
    value: float = 1000.0,
    day: str = "2026-12-03",
    plays: int = 20_000,
    **more: Any,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """One ad as creative_patterns gives it, and its ad-day row."""
    left = [float(plays)]
    for s in shares:
        left.append(left[-1] * s)
    ad = {
        "adId": ad_id,
        "name": f"CR{ad_id} | Video",
        "verdict": verdict,
        "tags": {"category": "quilts", "hook_type": "gift_idea", **more.pop("tags", {})},
        "sums": {"spend": 500.0, "value": value},
        "rates": {"roas": round(value / 500, 2), "hookRate": 40.0},
        **more,
    }
    row = {"ad_id": ad_id, "day": day, "ad_format": "video", "impressions": plays}
    keys = ("video_plays", "video_p25", "video_p50", "video_p75", "video_p95")
    row.update(zip(keys, left, strict=True))
    return ad, row


def page(*made: tuple[dict[str, Any], dict[str, Any]]) -> dict[str, Any]:
    """These videos among twelve ordinary ones that earn nothing (so they are never suggested)."""
    plain = [
        video(str(900 + n), tuple(s + (n - 6) / 200 for s in USUAL), verdict="loser", value=0)
        for n in range(12)
    ]
    ads, rows = zip(*plain, *made, strict=True)
    return watch.build({"ads": list(ads)}, rows)


def levels(seen: dict[str, Any], ad_id: str) -> dict[str, str]:
    v = next(v for v in seen["videos"] if v["adId"] == ad_id)
    return {k: x["level"] for k, x in v["parts"].items()}


def test_each_part_is_the_share_of_those_who_reached_it() -> None:
    seen = page(video("1", (0.5, 0.3, 0.6, 0.7)))
    parts = next(v for v in seen["videos"] if v["adId"] == "1")["parts"]
    assert [parts[k]["share"] for k in ("p1", "p2", "p3", "p4")] == [50, 30, 60, 70]
    assert levels(seen, "1") == {"p1": "strong", "p2": "weak", "p3": "normal", "p4": "normal"}
    assert 29 <= seen["usual"]["p1"] <= 31


def test_chance_and_a_small_store_make_nothing_strong_or_weak() -> None:
    seen = page(video("1", (0.36, 0.5, 0.6, 0.7), plays=120))  # 43 of 120 people: could be luck
    assert levels(seen, "1") == {"p1": "normal"}  # too few people reached the other parts
    ads, rows = zip(*[video(str(n), (0.1 * n, 0.5, 0.6, 0.7)) for n in range(1, 6)], strict=True)
    few = watch.build({"ads": list(ads)}, rows)
    assert few["usual"]["p1"] is None and few["next"] == []


def test_the_editors_fix_the_weak_part_of_what_sells_and_learn_from_what_holds() -> None:
    seen = page(
        video("1", (0.5, 0.3, 0.6, 0.7), verdict="winner", value=5000),
        video("2", (0.3, 0.7, 0.6, 0.7), value=800),
        video("3", (0.3, 0.75, 0.6, 0.7), value=900, tags={"category": "napkins"}),
        video("4", (0.1, 0.3, 0.6, 0.7), verdict="loser", value=100),  # does not sell
        video("5", (0.1, 0.5, 0.6, 0.7), value=9000, day="2026-11-10"),  # already off
        video("6", (0.1, 0.5, 0.6, 0.7), value=9000, linkUrl="https://amzn.to/x"),
    )
    assert [s["adId"] for s in seen["next"]] == ["1"]
    s = seen["next"][0]
    assert (s["kind"], s["part"], s["keep"]) == ("fix", "p2", ["p1"])
    assert s["learnFrom"] == "2"  # the same category before a higher share


def test_a_winner_without_a_weak_part_is_made_again_and_copies_count_once() -> None:
    good = (0.5, 0.7, 0.6, 0.7)
    seen = page(
        video("1", good, verdict="winner", value=3000),
        video("2", good, verdict="winner", value=2000, name="CR1 | copy"),
        video("3", good, verdict="average", value=9000),
    )
    assert [(s["kind"], s["adId"]) for s in seen["next"]] == [("repeat", "1")]


def test_what_goes_with_a_strong_part() -> None:
    tags = {"hook_type": "craft_story"}
    seen = page(*[video(str(n), (0.5, 0.5, 0.6, 0.7), tags=tags) for n in range(1, 4)])
    assert {"part": "p1", "tag": "hook_type", "value": "craft_story", "share": 50, "ads": 3} in seen["groups"]  # noqa: E501
    assert all(g["part"] == "p1" for g in seen["groups"])


def test_a_video_opens_as_its_facebook_post() -> None:
    made = video("1")
    made[1]["post_id"] = "1022_1494"
    urls = {v["adId"]: v["postUrl"] for v in page(made, video("2"))["videos"]}
    assert (urls["1"], urls["2"]) == ("https://www.facebook.com/1022_1494", None)


def test_claude_reads_the_suggestions_as_facts() -> None:
    seen = page(
        video("1", (0.5, 0.3, 0.6, 0.7), verdict="winner", value=5000, headline="Black Friday"),
        video("2", (0.3, 0.7, 0.6, 0.7)),
    )
    ((text, ad_id),) = watch.told(seen)
    assert ad_id == "1" and "0-25% 50% (strong" in text and "25-50% 30% (weak" in text
    assert "Rebuild the second quarter (25-50%) first" in text and '"CR2 | Video" keeps 70%' in text
    assert "name Black Friday" in text
    ads = [video("1", verdict="winner")[0]]
    built = agent_facts.build({"ads": ads}, {}, [], [], [], date(2026, 12, 4), [], [(text, "1")])
    assert next(f for f in built if f["text"] == text)["adId"] == "1"
    assert "<video_parts>" in prompts.pack_prompt({}, "ridhi", "", None, [text])
    assert "<video_parts>" not in prompts.pack_prompt({}, "ridhi")


def test_the_page_in_the_demo_has_no_video_figures(monkeypatch: Any) -> None:
    monkeypatch.setenv("CREATIVE_DEMO", "true")
    seen = service.video_hooks("ridhi", 28)
    assert seen["source"] == "demo" and seen["videos"] == [] and seen["next"] == []


def test_who_used_claude_this_week() -> None:
    run("DELETE FROM claude_usage")
    for kind, tokens in (("creative_agent_plan", 5), ("creative_pack", 10), ("auto_blog", 20)):
        used = {"model": "claude-opus-5-5", "outputTokens": tokens * 10_000}
        ai_budget.record(used, "ridhi", kind)
    assert agent_budget.uses() == [
        {"name": "Blogs and SEO", "usd": 4.0},
        {"name": "Creative buttons", "usd": 2.0},
        {"name": "Weekly agent", "usd": 1.0},
    ]
    run("DELETE FROM claude_usage")
