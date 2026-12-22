"""Hidden / View only / Full per section (owner, 11 Dec 2026): seo/section_access.py,
without a server or network."""

from __future__ import annotations

import pytest

from flowmerce.modules.seo import section_access as sa

ADS_TEAM = {
    "workspace_id": "w",
    "role": "viewer",
    "sections": ["home"],
    "section_levels": {"ads": "full", "shipping": "view"},
}


def access_for(levels: dict[str, str], role: str = "viewer") -> dict:
    return {"role": role, "levels": {s: levels.get(s, sa.HIDDEN) for s in sa.SECTIONS}}


# ---------------- every API address belongs to a section ----------------


def all_api_paths() -> list[str]:
    from flowmerce.modules.ads.api import ads
    from flowmerce.modules.creative.api import creative
    from flowmerce.modules.cro.api import cro
    from flowmerce.modules.seo.api import api
    from flowmerce.modules.seo.bundles import bundles
    from flowmerce.modules.shipping.api import shipping

    return sorted(
        {r.path for router in (api, bundles, shipping, cro, ads, creative) for r in router.routes}
    )


def test_every_api_address_belongs_to_a_section() -> None:
    # A new address (or module) must be added to ADDRESS_SECTIONS, or only owners and admins
    # can use it.
    missing = [p for p in all_api_paths() if sa.section_of(p) is None]
    assert missing == []


@pytest.mark.parametrize(
    ("path", "section"),
    [
        ("/api/shipping/overview", "shipping"),
        ("/api/cro", "cro"),
        ("/api/ads/rules", "ads"),
        ("/api/creative/to-tag", "creative"),
        ("/api/home/page", "home"),
        ("/api/home", "home"),
        ("/api/articles/7", "seo"),
        ("/api/tasks", "seo"),
        ("/api/data/export/articles", "seo"),
        ("/api/data/export/audit", sa.SETTINGS),
        ("/api/users/3", sa.SETTINGS),
        ("/api/audit", sa.SETTINGS),
        ("/api/integrations/test", sa.SETTINGS),
        ("/api/auth/me", sa.OPEN),
        ("/api/batch", sa.OPEN),
        ("/api/brands/ridhi/products", sa.OPEN),
    ],
)
def test_addresses_map_to_their_section(path: str, section: str) -> None:
    assert sa.section_of(path) == section


def test_a_prefix_only_matches_whole_address_parts() -> None:
    assert sa.section_of("/api/adsx") is None and sa.section_of("/api/homepage") is None


# ---------------- levels from the database ----------------


def test_levels_come_from_the_named_role_and_left_out_sections_are_hidden() -> None:
    assert sa.levels_from_access_row(ADS_TEAM, "viewer") == {
        "home": "hidden",
        "seo": "hidden",
        "shipping": "view",
        "cro": "hidden",
        "ads": "full",
        "creative": "hidden",
        "creators": "hidden",
        "instagram": "hidden",
    }


def test_owners_and_admins_have_every_section_in_full_whatever_the_row_says() -> None:
    for role in ("owner", "admin"):
        assert set(
            sa.levels_from_access_row({**ADS_TEAM, "section_levels": {}}, role).values()
        ) == {"full"}


def test_a_level_this_version_does_not_know_counts_as_hidden() -> None:
    row = {
        "section_levels": {
            "ads": "edit",
            "cro": "FULL",
            "shipping": None,
            "settings": "full",
            "seo": "view",
        }
    }
    levels = sa.levels_from_access_row(row, "editor")
    assert levels == {
        "home": "hidden",
        "seo": "view",
        "shipping": "hidden",
        "cro": "hidden",
        "ads": "hidden",
        "creative": "hidden",
        "creators": "hidden",
        "instagram": "hidden",
    }


@pytest.mark.parametrize("role", ["member", "viewer", "editor"])
def test_a_row_without_levels_opens_nothing_whatever_sections_it_lists(role: str) -> None:
    # The old Supabase-era fallback (each listed section full) is gone: no levels, no access.
    row = {"sections": ["home", "ads", "junk"]}
    assert set(sa.levels_from_access_row(row, role).values()) == {"hidden"}
    assert set(sa.levels_from_access_row({"section_levels": None}, role).values()) == {"hidden"}


def test_the_flowmerce_role_follows_the_seo_level_for_everyone_but_admins() -> None:
    assert (
        sa.flowmerce_role("owner", {}) == "admin"
        and sa.flowmerce_role("admin", {"seo": "view"}) == "admin"
    )
    assert (
        sa.flowmerce_role("viewer", {"seo": "full"}) == "seo_manager"
    )  # choice A: database role says nothing
    assert sa.flowmerce_role("editor", {"seo": "view"}) == "viewer"
    assert sa.flowmerce_role("editor", {"shipping": "full"}) == "viewer"


def test_open_sections_keep_menu_order() -> None:
    assert sa.open_sections(
        {"ads": "full", "home": "view", "shipping": "hidden", "cro": "view"}
    ) == ["home", "cro", "ads"]


# ---------------- the lock ----------------


def test_hidden_refuses_reading_view_reads_only_full_changes() -> None:
    a = access_for({"ads": "full", "shipping": "view"})
    assert "have not been given the CRO section" in (
        sa.refusal(a, "GET", "/api/cro/overview") or ""
    )
    assert sa.refusal(a, "GET", "/api/shipping/overview") is None
    assert (
        sa.refusal(a, "HEAD", "/api/shipping/overview") is None
        and sa.refusal(a, "OPTIONS", "/api/shipping") is None
    )
    for method in ("POST", "PATCH", "PUT", "DELETE", "post"):
        assert (sa.refusal(a, method, "/api/shipping/refresh") or "").startswith(
            "You can look at Shipping"
        ), method
    assert sa.refusal(a, "PATCH", "/api/ads/rules") is None


def test_settings_and_unlisted_addresses_are_for_owners_and_admins_only() -> None:
    member, admin = access_for({s: "full" for s in sa.SECTIONS}), access_for({}, role="admin")
    assert sa.refusal(member, "GET", "/api/users") == "Only owners and admins can open Settings."
    assert "not been given a section yet" in (
        sa.refusal(member, "GET", "/api/brand-new-module") or ""
    )
    assert (
        sa.refusal(admin, "POST", "/api/users") is None
        and sa.refusal(admin, "GET", "/api/brand-new-module") is None
    )


def test_the_audit_log_export_is_for_owners_and_admins_like_the_audit_log() -> None:
    """A person with SEO & Blog at full has "audit:view" through their Flowmerce role, and the
    other exports are SEO & Blog's, so only this row keeps the audit workbook with Settings."""
    seo_team, admin = access_for({"seo": "full"}), access_for({}, role="admin")
    refused = "Only owners and admins can open Settings."
    assert sa.refusal(seo_team, "GET", "/api/data/export/audit") == refused
    assert sa.refusal(seo_team, "GET", "/api/data/export/articles") is None
    assert sa.refusal(admin, "GET", "/api/data/export/audit") is None


def test_open_addresses_need_no_section() -> None:
    nobody = access_for({})
    for method, path in (
        ("GET", "/api/auth/me"),
        ("POST", "/api/auth/logout"),
        ("GET", "/api/brands"),
        ("GET", "/api/batch"),
    ):
        assert sa.refusal(nobody, method, path) is None, path


def test_no_supabase_access_is_never_refused() -> None:
    # The owner's own computer and the earlier local accounts carry no access.
    assert sa.refusal(None, "DELETE", "/api/users/1") is None and sa.can_open(None, "cro")


def test_a_session_saved_before_levels_existed_opens_nothing_until_it_is_read_again() -> None:
    old = {
        "role": "viewer",
        "sections": ["ads"],
    }  # no "levels": read again from Supabase within a minute
    assert not sa.can_open(old, "ads") and sa.refusal(old, "GET", "/api/ads/overview") is not None


# ---------------- Creative > My creatives, a section of its own (owner, 14 Dec 2026) ----------------


def test_my_creatives_addresses_are_their_own_section_and_the_rest_of_creative_is_not() -> None:
    assert sa.section_of("/api/creative/creators") == "creators"
    assert sa.section_of("/api/creative/creators/ad") == "creators"
    assert sa.section_of("/api/creative/creatorsx") == "creative"
    # To make (owner, 22 Dec 2026): no money there, so the people who make the ads open it.
    assert sa.section_of("/api/creative/board") == "creators"
    assert sa.section_of("/api/creative/board/suggestions") == "creators"
    assert sa.section_of("/api/creative/boardx") == "creative"
    assert sa.section_of("/api/creative/makers") == "creative"
    assert sa.section_of("/api/creative/insights") == "creative"


def test_a_designer_with_only_my_creatives_is_refused_the_pages_that_show_money() -> None:
    row = {"section_levels": {"creators": "view"}}
    designer = {"role": "viewer", "levels": sa.levels_from_access_row(row, "viewer")}
    assert sa.refusal(designer, "GET", "/api/creative/creators") is None
    assert sa.refusal(designer, "GET", "/api/creative/creators/ad") is None
    assert sa.refusal(designer, "GET", "/api/creative/board") is None
    assert sa.refusal(designer, "PATCH", "/api/creative/board/x"), "View only looks"
    for path in ("/api/creative/insights", "/api/creative/patterns", "/api/creative/makers"):
        assert "Creative Strategist section" in (sa.refusal(designer, "GET", path) or ""), path
    assert "Creative Strategist section" in (
        sa.refusal(designer, "PUT", "/api/creative/makers") or ""
    )


@pytest.mark.parametrize(
    ("creative", "creators", "opened"),
    [
        ("full", "hidden", "full"),
        ("view", "hidden", "view"),
        ("view", "full", "full"),
        ("hidden", "view", "view"),
        ("hidden", "hidden", "hidden"),
    ],
)
def test_creative_also_opens_my_creatives_at_the_higher_of_the_two_levels(
    creative: str, creators: str, opened: str
) -> None:
    row = {"section_levels": {"creative": creative, "creators": creators}}
    assert sa.levels_from_access_row(row, "editor")["creators"] == opened


def test_team_lists_my_creatives_only_while_its_switch_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("CREATIVE_CREATORS", raising=False)
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    assert "creators" not in sa.team_sections()
    assert sa.team_sections()[-2:] == ("creative", "instagram")
    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    assert sa.team_sections() == sa.SECTIONS


# ---------------- Instagram, a section of its own (owner, 17 Dec 2026) ----------------


def test_instagram_addresses_belong_to_the_instagram_section() -> None:
    assert sa.section_of("/api/instagram") == "instagram"
    assert sa.section_of("/api/instagram/posts/1/steps/script") == "instagram"
    assert sa.section_of("/api/instagramx") is None  # not a prefix match: refused


def test_view_only_on_instagram_reads_but_cannot_change_a_post() -> None:
    row = {"section_levels": {"instagram": "view"}}
    reader = {"role": "viewer", "levels": sa.levels_from_access_row(row, "viewer")}
    assert sa.refusal(reader, "GET", "/api/instagram/calendar") is None
    for method, path in (
        ("PATCH", "/api/instagram/posts/1"),
        ("PATCH", "/api/instagram/posts/1/steps/script"),
        ("POST", "/api/instagram/ideas"),
        ("PUT", "/api/instagram/lists"),
        ("POST", "/api/instagram/lists/open-steps"),
        ("POST", "/api/instagram/shoot-days/move"),
        ("POST", "/api/instagram/posts/1/edit-brief"),  # these three spend money
        ("POST", "/api/instagram/edit-briefs/1/change"),
        ("POST", "/api/instagram/edit-briefs/1/again"),
    ):
        assert sa.refusal(reader, method, path) is not None, (method, path)


def test_full_on_instagram_may_change_posts() -> None:
    row = {"section_levels": {"instagram": "full"}}
    team_member = {"role": "editor", "levels": sa.levels_from_access_row(row, "editor")}
    assert sa.refusal(team_member, "PATCH", "/api/instagram/posts/1") is None


def test_team_lists_instagram_only_while_its_switch_is_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CREATIVE_CREATORS", "on")
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)
    assert "instagram" not in sa.team_sections()
    monkeypatch.setenv("INSTAGRAM_CALENDAR", "on")
    assert "instagram" in sa.team_sections()
