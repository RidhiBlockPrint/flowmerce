"""A carousel's picture prompts (instagram/picture_prompts.py; owner, 29 Dec 2026): one a slide,
only from the post's own products and their real photos, and never without one. Posts, products and
photo addresses are made up."""

from __future__ import annotations

from typing import Any

import pytest

from flowmerce.modules.instagram import picture_prompts
from flowmerce.modules.seo.services.blog_scenes import REALISM

STRIPE = {"id": "stripe-scallop-tablecloth", "title": "Stripe Scallop Tablecloth"}
NAPKIN = {"id": "border-napkins", "title": "Border Napkins"}
RUNNER = {"id": "olive-runner", "title": "Olive Table Runner"}
QUILT = {"id": "indigo-quilt", "title": "Indigo Quilt"}
PHOTOS = {p["id"]: f"https://cdn.example/{p['id']}.jpg" for p in (STRIPE, NAPKIN, RUNNER, QUILT)}
SCRIPT = """Big Idea: one table, three looks.
Slide 1 (cover): the bare table by the window.
Slide 2: Look 1, Sunday lunch: the Stripe Scallop Tablecloth with plain plates.
Slide 3: Look 2, supper for two."""
SHOT_LIST = "Camera at a seated guest's eye height. Daylight from one window at the side."


def carousel(**changes: Any) -> dict[str, Any]:
    return {
        "format": "carousel",
        "script": SCRIPT,
        "shot_list": SHOT_LIST,
        "products": [STRIPE, NAPKIN],
        **changes,
    }


def built(**changes: Any) -> dict[str, Any]:
    return picture_prompts.build(carousel(**changes), "Ridhi Block Print", PHOTOS)


# ------------------------------------------------------------------------------------ the prompts
def test_every_slide_gets_one_prompt_in_order() -> None:
    answer = built()

    assert answer["available"] is True and answer["why"] == ""
    assert [s["n"] for s in answer["slides"]] == [1, 2, 3]
    assert answer["slides"][0]["scene"] == "the bare table by the window."
    assert answer["slides"][0]["prompt"].startswith(
        "A photograph for slide 1 of 3 of an Instagram carousel by Ridhi Block Print.\n\n"
        "What it shows: the bare table by the window.\n\n"
        "How it is taken: Camera at a seated guest's eye height."
    )


def test_every_prompt_carries_the_owners_two_picture_rules() -> None:
    for slide in built()["slides"]:
        assert (
            "STRICT RULE: the attached reference photos show real products sold by"
            in (slide["prompt"])
        )
        assert "Never invent a design." in slide["prompt"]
        assert REALISM in slide["prompt"]
        assert "aspect ratio 4:5, 1080 x 1350 pixels" in slide["prompt"]
        assert "Do not draw any words" in slide["prompt"]
        assert "Show no person's face." in slide["prompt"]


def test_a_slide_that_names_a_product_shows_only_that_one() -> None:
    second = built()["slides"][1]

    assert second["products"] == [{"title": STRIPE["title"], "photo": PHOTOS[STRIPE["id"]]}]
    assert "“Stripe Scallop Tablecloth”" in second["prompt"]
    assert "Border Napkins" not in second["prompt"]


def test_a_slide_that_names_none_shows_the_posts_first_three() -> None:
    first = built(products=[STRIPE, NAPKIN, RUNNER, QUILT])["slides"][0]

    assert [p["title"] for p in first["products"]] == [
        STRIPE["title"],
        NAPKIN["title"],
        RUNNER["title"],
    ]
    assert "Indigo Quilt" not in first["prompt"]


def test_a_product_named_in_the_shot_list_counts_too() -> None:
    answer = built(shot_list="Slide 1: the Border Napkins folded on the plate.\nSlide 2: wide.")

    assert [p["title"] for p in answer["slides"][0]["products"]] == [NAPKIN["title"]]
    assert (
        "How it is taken: the Border Napkins folded on the plate."
        in (answer["slides"][0]["prompt"])
    )
    assert "How it is taken" not in answer["slides"][2]["prompt"]  # no line for slide 3


def test_the_team_is_told_to_shoot_first_and_to_label_ai() -> None:
    answer = built()

    assert answer["shoot_first"].startswith("Shoot it if you can")
    assert '"AI-made media"' in answer["ai_label"] and "AI label on" in answer["ai_label"]


# ------------------------------------------------------------------------- no product, no prompt
@pytest.mark.parametrize("products", [[], None])
def test_a_post_without_a_product_gets_no_prompt(products: Any) -> None:
    answer = built(products=products)

    assert answer == {"available": False, "why": picture_prompts.NO_PRODUCT, "slides": []}


UNSEEN = {"id": "new-cloth", "title": "New Cloth"}


def test_a_product_without_a_photo_is_left_out_and_named() -> None:
    answer = built(products=[UNSEEN, NAPKIN])

    first = answer["slides"][0]
    assert [p["title"] for p in first["products"]] == [NAPKIN["title"]]
    assert "New Cloth" not in first["prompt"]
    assert answer["no_photo"] == ["New Cloth"]


def test_nothing_is_named_as_left_out_when_every_product_has_a_photo() -> None:
    assert built()["no_photo"] == []


def test_a_slide_that_names_a_product_without_a_photo_gets_no_prompt() -> None:
    script = "Slide 1: New Cloth on the table.\nSlide 2: the Border Napkins, folded."

    first, second = built(products=[UNSEEN, NAPKIN], script=script)["slides"]

    assert first["prompt"] == "" and first["products"] == []
    assert first["why"] == (
        "No photo of New Cloth is in the shop's product list, so this slide has no prompt. "
        "Shoot it instead."
    )
    assert second["why"] == "" and "“Border Napkins”" in second["prompt"]


def test_a_slide_naming_one_product_with_a_photo_and_one_without_gets_no_prompt() -> None:
    script = "Slide 1: New Cloth under the Border Napkins."

    (only,) = built(products=[UNSEEN, NAPKIN], script=script)["slides"]

    assert only["prompt"] == "" and "No photo of New Cloth" in only["why"]


def test_a_slide_may_name_three_products_and_no_more() -> None:
    three = "the Stripe Scallop Tablecloth, the Border Napkins and the Olive Table Runner"
    script = f"Slide 1: {three}.\nSlide 2: {three}, with the Indigo Quilt on the chair."

    first, second = built(products=[STRIPE, NAPKIN, RUNNER, QUILT], script=script)["slides"]

    assert [p["title"] for p in first["products"]] == [
        STRIPE["title"],
        NAPKIN["title"],
        RUNNER["title"],
    ]
    assert first["why"] == "" and first["prompt"]
    assert second["prompt"] == "" and second["products"] == []
    assert second["why"] == (
        "This slide names 4 products and a picture shows at most 3. Name fewer on the slide, "
        "or shoot it."
    )


def test_a_longer_title_does_not_also_name_the_shorter_one_inside_it() -> None:
    short = {"id": "stripe-cloth", "title": "Stripe Cloth"}
    long = {"id": "olive-stripe-cloth", "title": "Olive Stripe Cloth"}
    photos = {"stripe-cloth": "https://cdn.example/s.jpg", "olive-stripe-cloth": "https://o.jpg"}
    script = (
        "Slide 1: the Olive Stripe Cloth alone.\nSlide 2: Olive Stripe Cloth, then Stripe Cloth."
    )
    post = carousel(products=[short, long], script=script, shot_list="")

    first, second = picture_prompts.build(post, "Cotton Print Club", photos)["slides"]

    assert [p["title"] for p in first["products"]] == ["Olive Stripe Cloth"]
    assert [p["title"] for p in second["products"]] == ["Stripe Cloth", "Olive Stripe Cloth"]


def test_a_shot_list_for_every_slide_names_products_for_none_of_them() -> None:
    answer = built(shot_list="Fold the Border Napkins on each plate. Daylight from the side.")

    first, second, _third = answer["slides"]
    assert [p["title"] for p in first["products"]] == [STRIPE["title"], NAPKIN["title"]]
    assert [p["title"] for p in second["products"]] == [STRIPE["title"]]  # its own words name it
    assert "How it is taken: Fold the Border Napkins on each plate." in first["prompt"]
    assert first["note"] == ""


def test_a_shot_list_naming_a_product_the_slide_does_not_show_is_left_out_of_its_prompt() -> None:
    answer = built(shot_list="Fold the Border Napkins on each plate. Daylight from the side.")

    second = answer["slides"][1]  # its own words name the tablecloth only
    assert "Border Napkins" not in second["prompt"] and "How it is taken" not in second["prompt"]
    assert second["why"] == "" and "“Stripe Scallop Tablecloth”" in second["prompt"]
    assert second["note"] == (
        "The Shot list box names Border Napkins, which this picture does not show, so the Shot "
        'list is left out of this prompt. Write it a slide ("Slide 1: ...") to use it here.'
    )


def test_a_shot_list_naming_a_product_without_a_photo_goes_in_no_prompt() -> None:
    answer = built(
        products=[UNSEEN, NAPKIN],
        script="Slide 1: the table.\nSlide 2: the Border Napkins, folded.",
        shot_list="Lay the New Cloth flat, daylight.",
    )

    for slide in answer["slides"]:
        assert [p["title"] for p in slide["products"]] == [NAPKIN["title"]]
        assert "New Cloth" not in slide["prompt"] and slide["prompt"]
        assert slide["note"].startswith("The Shot list box names New Cloth, which this picture")
    assert answer["no_photo"] == ["New Cloth"]


def test_a_slides_own_shot_list_line_is_always_used() -> None:
    answer = built(shot_list="Slide 2: from above, the Border Napkins beside the plates.")

    second = answer["slides"][1]
    assert [p["title"] for p in second["products"]] == [STRIPE["title"], NAPKIN["title"]]
    assert "How it is taken: from above, the Border Napkins beside the plates." in second["prompt"]
    assert second["note"] == ""


@pytest.mark.parametrize(
    "said",
    ["the New\nCloth on a table", "the NEW   cloth on a table", "the new\tcloth, on a table"],
)
def test_a_title_is_known_across_a_line_break_capitals_or_extra_spaces(said: str) -> None:
    (only,) = built(products=[UNSEEN, NAPKIN], script=f"Slide 1: {said}.", shot_list="")["slides"]

    assert only["prompt"] == "" and "No photo of New Cloth" in only["why"]


def plain(words: str) -> str:
    return " ".join(words.casefold().split())


@pytest.mark.parametrize(
    ("script", "shot_list"),
    [
        ("Slide 1: the table.", "Lay the New Cloth flat, daylight."),
        ("Slide 1: the Stripe Scallop Tablecloth.", "Fold the Border Napkins on each plate."),
        ("Slide 1: the table.\nSlide 2: New Cloth.", "Slide 1: the Olive Table Runner, close."),
        ("Slide 1: the new\ncloth and the Indigo Quilt.", ""),
        ("Slide 1: all of it.", "The Indigo Quilt on the chair, the New Cloth on the table."),
        (
            "Slide 1: the Stripe Scallop Tablecloth, Border Napkins, Olive Table Runner.",
            "The Indigo Quilt folded at the side.",
        ),
    ],
)
def test_no_prompt_ever_says_a_product_whose_photo_is_not_attached(
    script: str, shot_list: str
) -> None:
    products = [UNSEEN, STRIPE, NAPKIN, RUNNER, QUILT]
    answer = built(products=products, script=script, shot_list=shot_list)

    for slide in answer["slides"]:
        attached = {p["title"] for p in slide["products"]}
        said = plain(slide["prompt"])
        assert [p["title"] for p in products if plain(p["title"]) in said] == [
            p["title"] for p in products if p["title"] in attached and slide["prompt"]
        ]


def test_the_last_slide_number_is_the_carousels_length_even_when_a_number_is_missing() -> None:
    answer = built(script="Slide 1: the table.\nSlide 3: the chairs.\nSlide 5: the door.")

    assert [s["n"] for s in answer["slides"]] == [1, 3, 5]
    assert answer["slides"][2]["prompt"].startswith("A photograph for slide 5 of 5 ")


def test_products_that_all_lack_a_photo_give_no_prompt_and_are_named() -> None:
    answer = built(products=[{"id": "new-cloth", "title": "New Cloth"}])

    assert answer["available"] is False and answer["slides"] == []
    assert answer["why"].startswith("No photo of New Cloth is in the shop's product list")


# ------------------------------------------------------------------------------------ the slides
@pytest.mark.parametrize("script", ["", "A finished carousel the team made.", None])
def test_a_script_without_slide_lines_gets_no_prompt(script: Any) -> None:
    assert built(script=script)["why"] == picture_prompts.NO_SLIDES


@pytest.mark.parametrize("fmt", ["reel", "story", "image", ""])
def test_only_a_carousel_gets_picture_prompts(fmt: str) -> None:
    assert built(format=fmt)["why"] == picture_prompts.NOT_A_CAROUSEL


@pytest.mark.parametrize("box", ["script", "shot_list"])
def test_a_box_that_could_not_hold_the_shot_plan_gives_no_prompt(box: str) -> None:
    answer = built(**{box: "Too long for this box: read it in the shot plan."})

    name = {"script": "Script", "shot_list": "Shot list"}[box]
    assert answer["available"] is False and answer["slides"] == []
    assert answer["why"].startswith(f"The {name} box could not hold the shot plan's words")


@pytest.mark.parametrize(
    ("heading", "said"),
    [
        ("**Slide 3:** the runner", "the runner"),
        ("**Slide 3**: the runner", "the runner"),
        ("## Slide 3\nthe runner", "the runner"),
        ("- Slide 3: the runner", "the runner"),
        ("Slide 3 \u2013 the runner", "the runner"),
        ("Slide 3 \u2014 the runner", "the runner"),
        ("Slide 3/5: the runner", "the runner"),
        ("Slide 3 of 5: the runner", "the runner"),
        ("Slide 3 of the set: the runner", "of the set: the runner"),
    ],
)
def test_a_heading_typed_or_pasted_by_hand_is_read(heading: str, said: str) -> None:
    words = f"Slide 2: the cover.\n{heading}"

    assert picture_prompts.by_slide(words) == {2: "the cover.", 3: said}


def test_slides_are_read_whatever_their_heading_looks_like() -> None:
    words = "slide 2 - close: the edge.\n  Slide 1\nthe cover\nover two lines.\nSlide 3 (last):"

    assert picture_prompts.by_slide(words) == {
        2: "close: the edge.",
        1: "the cover\nover two lines.",
    }


def test_a_heading_never_swallows_the_slides_own_words() -> None:
    assert picture_prompts.by_slide("Slide 3 shows the runner: close up.") == {
        3: "shows the runner: close up."
    }


def test_a_slide_number_written_twice_keeps_its_first_words() -> None:
    assert picture_prompts.by_slide("Slide 1: first.\nSlide 1: again.") == {1: "first."}


def test_no_more_slides_than_a_carousel_holds() -> None:
    words = "\n".join(f"Slide {n}: picture {n}." for n in range(0, 13))

    assert sorted(picture_prompts.by_slide(words)) == list(range(1, 11))


def test_the_word_slide_inside_a_sentence_starts_nothing() -> None:
    assert picture_prompts.by_slide("Slide 1: on the next slide 2 napkins.") == {
        1: "on the next slide 2 napkins."
    }
