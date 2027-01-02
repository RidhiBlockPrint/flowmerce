"""Settings → Team rules (owner, 11 Dec 2026): seo/team.py's checks, without a server or network."""

import pytest

from flowmerce.modules.seo import team
from flowmerce.modules.seo.util import HttpError


@pytest.fixture(autouse=True)
def _switched_sections_off(monkeypatch):
    """Team lists My creatives only while CREATIVE_CREATORS is on, and Instagram only while
    INSTAGRAM_CALENDAR is on; these tests pin the list without them, whatever .env says."""
    monkeypatch.delenv("CREATIVE_CREATORS", raising=False)
    monkeypatch.delenv("INSTAGRAM_CALENDAR", raising=False)

ROLES = [
    {
        "id": "r1",
        "name": "Ads team",
        "section_levels": {"ads": "full", "shipping": "view", "cro": "hidden"},
    }
]
STORES = [
    {"id": "s-rbp", "code": "RBP", "name": "Ridhi"},
    {"id": "s-cpc", "code": "CPC", "name": "CPC"},
]


def person(user_id, role="viewer", active=True, name=None):
    return {"user_id": user_id, "role": role, "is_active": active, "display_name": name or user_id}


def test_one_active_owner_or_admin_always_remains():
    people = [person("a", "admin"), person("b", "admin"), person("c")]
    assert team.keeps_an_admin(people, "b", {"role": "viewer"})
    alone = [person("a", "admin"), person("b", "admin", active=False), person("c")]
    assert not team.keeps_an_admin(alone, "a", {"role": "viewer"})
    assert not team.keeps_an_admin(alone, "a", {"is_active": False})
    assert team.keeps_an_admin(
        [person("o", "owner"), person("a", "admin")], "a", {"is_active": False}
    )


def test_the_last_admin_cannot_be_demoted_by_another_admin_whose_access_is_switched_off():
    people = [person("a", "admin", name="Asha"), person("b", "admin", active=False)]
    with pytest.raises(HttpError, match="Asha is the last active owner or admin"):
        team.person_changes(people[0], {"access": "r1"}, roles=ROLES, people=people, you="b")


def test_a_named_role_makes_a_viewer_with_the_roles_open_sections():
    assert team.access_columns("r1", ROLES) == {
        "role": "viewer",
        "access_role_id": "r1",
        "sections": ["shipping", "ads"],
    }
    assert team.access_columns("admin", ROLES)["sections"] == [
        "home",
        "seo",
        "shipping",
        "cro",
        "ads",
        "creative",
    ]
    with pytest.raises(HttpError, match="Choose a role"):
        team.access_columns("r9", ROLES)


def test_all_stores_is_none_and_chosen_stores_are_sorted_without_repeats():
    assert team.chosen_stores("all", STORES) is None
    assert team.chosen_stores(["s-rbp", "s-cpc", "s-rbp"], STORES) == ["s-cpc", "s-rbp"]


def test_left_out_sections_are_hidden():
    assert team.levels_from({}) == dict.fromkeys(
        ["home", "seo", "shipping", "cro", "ads", "creative"], "hidden"
    )


@pytest.mark.parametrize("name", ["", "   ", "x" * 61])
def test_a_role_name_is_one_to_sixty_characters(name):
    with pytest.raises(HttpError, match="up to 60 characters"):
        team.role_name(name)
    assert team.role_name("x" * 60) == "x" * 60


def test_a_role_with_unknown_levels_shows_them_hidden():
    assert team.role_levels({"section_levels": {"ads": "edit", "cro": "view"}})["ads"] == "hidden"
    assert team.role_levels({"section_levels": None})["cro"] == "hidden"


def test_the_last_active_admin_cannot_be_deleted():
    people = [person("a", "admin", name="Asha"), person("b", "admin", active=False)]
    with pytest.raises(HttpError, match="Asha is the last active owner or admin"):
        team.check_may_delete(people[0], people, you="b")
    team.check_may_delete(people[1], people, you="a")  # switched off already: may go
