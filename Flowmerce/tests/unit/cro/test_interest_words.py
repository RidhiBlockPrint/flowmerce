"""CRO > Customer interest (cro/interest_words.py, owner 14 Dec 2026): sorting product names and
searches into groups, and telling a search we sell from one we don't. Pure functions, no network.
"""

from __future__ import annotations

import pytest

from flowmerce.modules.cro import interest_words as iw

VOCAB = iw.vocabulary(
    [
        "Block Print Cotton Scallop Tablecloth - Slate Blue Stripe",
        "Round Indigo Tablecloth",
        "Garnet Red Square & Rectangle Tablecloth",
        "Indigo Floral Quilt",
        "Christmas Tree Skirt - Sage Green",
        "Blush Pink Pomegranate Napkins",
    ]
)


# ----------------------------------------------------------------------------- products
def test_category_takes_the_first_rule_only() -> None:
    assert iw.groups_of("category", "Tablecloth & Napkin Set - Red") == ["Tablecloth"]
    assert iw.groups_of("category", "Indigo Floral Quilt") == ["Quilt"]
    assert iw.groups_of("category", "Mystery item") == []


def test_the_category_words_can_come_from_the_product_type() -> None:
    assert iw.groups_of("category", "Asparagus Green Quilt Bedding") == ["Quilt"]
    assert iw.groups_of("category", "Sage Green Pillow Cover") == ["Pillow cover"]


def test_shape_is_for_tablecloths_only() -> None:
    assert iw.groups_of("shape", "Round Blue Stripe Tablecloth") == ["Round"]
    assert iw.groups_of("shape", "Round Placemat Set") == []
    assert iw.groups_of("shape", "Garnet Red Square & Rectangle Table Cloth") == [
        "Square & rectangle"
    ]


def test_a_product_counts_for_every_colour_its_name_says() -> None:
    assert iw.groups_of("colour", "Ruby Red Emerald Green Tablecloth") == ["Green", "Red"]
    assert iw.groups_of("colour", "Pigeon Blue & Flamingo Pink Quilt") == ["Blue", "Pink"]


@pytest.mark.parametrize(
    ("text", "groups"),
    [
        ("Slate Blue Stripe Tablecloth", ["Stripe"]),
        ("Mughal Buta Blue Quilt", ["Mughal / buta"]),
        ("Asparagus Green Quilt", []),  # most names say only the colour
        ("Checkered Napkins", ["Check / gingham"]),
        ("Check-in gift", ["Check / gingham"]),
    ],
)
def test_print_from_the_name(text: str, groups: list[str]) -> None:
    assert iw.groups_of("print", text) == groups


def test_red_is_a_word_not_part_of_another_word() -> None:
    assert iw.groups_of("colour", "Shredded Linen Tablecloth") == ["Brown / neutral"]


# ----------------------------------------------------------------------------- searches
@pytest.mark.parametrize(
    ("word", "one"),
    [("tablecloths", "tablecloth"), ("runners", "runner"), ("dress", "dress"), ("bus", "bus")],
)
def test_plurals_become_singular(word: str, one: str) -> None:
    assert iw.singular(word) == one


@pytest.mark.parametrize(
    ("term", "words"),
    [
        ("Round Blue Stripe Tablecloth", ("round", "blue", "stripe", "tablecloth")),
        ('120" round tablecloths', ("round", "tablecloth")),
        ("xl round tablecloth", ("round", "tablecloth")),  # two-letter words say nothing
        ("block print cotton duvet cover", ("duvet", "cover")),
        ("block print", None),  # nothing left after the common words
        ("how to block print fabric", None),  # a how-to
        ("ridhi quilts", None),  # our own name
        ("riddhi block print", None),  # our own name, misspelt
        ("rhidi", None),
        ("", None),
    ],
)
def test_search_words(term: str, words: tuple[str, ...] | None) -> None:
    assert iw.search_words(term, "ridhi") == words


def test_cotton_print_club_is_cpcs_own_name() -> None:
    assert iw.search_words("cotton print club napkins", "cpc") is None
    assert iw.search_words("cpc tablecloth", "cpc") is None
    assert iw.search_words("cotton print club napkins", "ridhi") == ("club", "napkin")


@pytest.mark.parametrize(
    "words",
    [
        ("round", "blue", "stripe", "tablecloth"),
        ("table", "cloth"),  # written apart
        ("rectangular", "table", "cloth"),  # our titles say "rectangle"
        ("tabelcloth",),  # a small typo
        ("holiday", "tablecloth"),  # our titles say "Christmas"
        ("pomegranate", "napkin"),
    ],
)
def test_searches_we_sell(words: tuple[str, ...]) -> None:
    assert iw.in_catalogue(words, VOCAB) is True


@pytest.mark.parametrize(
    "words", [("duvet", "cover"), ("comforter",), ("oval", "tablecloth"), ("lampshade",)]
)
def test_searches_we_dont_sell(words: tuple[str, ...]) -> None:
    assert iw.in_catalogue(words, VOCAB) is False


def test_a_short_word_needs_to_match_exactly() -> None:
    # "rug" is not "red": short words get no shared-start or typo allowance beyond TYPO
    assert iw.in_catalogue(("rug",), VOCAB) is False


@pytest.mark.parametrize("term", ["xmas tablecloth", "circular tablecloths", "holiday napkins"])
def test_other_words_for_what_we_sell_as_searches_arrive(term: str) -> None:
    # search_words makes the words singular ("xmas" -> "xma"), so SYNONYMS must match that form
    words = iw.search_words(term, "ridhi")
    assert words is not None
    assert iw.in_catalogue(words, VOCAB) is True
