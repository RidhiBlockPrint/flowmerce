"""The rules of Instagram > Gift orders (modules/instagram/gifts.py): the order number, which rounds
may get a gift, the shipping speed, the packing-slip note, the delivery address and the items. Every
error names a field and never repeats what was typed. Made-up test data only."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from flowmerce.modules.instagram import gifts
from flowmerce.modules.instagram.service import InputError

# A made-up address (no real person or place).
ADDRESS = {
    "name": "Testa Gifting",
    "line1": "1 Sample Street",
    "line2": "",
    "city": "Exampleville",
    "state": "NY",
    "zip": "10001",
    "phone": "",
}
WHO = "Round 1 with @linen.home"


def choice(**changes: Any) -> dict[str, Any]:
    """One size of a print at Amazon, as the stock view gives it."""
    return {
        "handle": "indigo-quilt",
        "product_title": "Indigo Quilt",
        "variant_id": "v-queen",
        "size": "Queen",
        "sku": "IQ-Q",
        "seller_sku": "IQ-Q",
        "fulfillable": 4,
        "as_of": "2026-12-17T00:00:00+00:00",
        **changes,
    }


def address(**changes: Any) -> dict[str, Any]:
    return {**ADDRESS, **changes}


# ---------------------------------------------------------------------------------- order number
def test_the_order_number_is_store_gift_store_day_and_count() -> None:
    assert gifts.order_ref("RBP", date(2026, 12, 16), 1) == "RBP-GIFT-20261216-01"
    assert gifts.order_ref("CPC", date(2026, 12, 31), 12) == "CPC-GIFT-20261231-12"


def test_the_hundredth_order_of_a_day_still_fits_amazons_40_characters() -> None:
    ref = gifts.order_ref("RBP", date(2026, 12, 16), 100)

    assert ref == "RBP-GIFT-20261216-100"
    assert len(ref) <= gifts.REF_LIMIT


def test_the_next_count_follows_the_days_highest_number() -> None:
    prefix = gifts.ref_prefix("RBP", date(2026, 12, 16))

    assert gifts.next_count([], prefix) == 1
    refs = [prefix + "01", prefix + "03", "RBP-GIFT-20261215-07"]
    assert gifts.next_count(refs, prefix) == 4


# ------------------------------------------------------------------------- rounds that get a gift
@pytest.mark.parametrize(
    ("changes", "why"),
    [
        ({"creator_id": None}, "forgotten"),
        ({"creator": {"handle": "x", "do_not_work": True}}, "Do not work with"),
        ({"archived": True}, "archived"),
        ({"stage": "declined"}, "ended"),
        ({"stage": "no_reply"}, "ended"),
        ({"stage": "closed"}, "ended"),
        ({"stages": {"closed": {"on": "2026-12-01"}}}, "ended"),
    ],
)
def test_a_round_that_has_ended_gets_no_gift(changes: dict[str, Any], why: str) -> None:
    r = {"creator_id": "c1", "creator": {"handle": "x"}, "stage": "agreed", "stages": {}, **changes}

    assert why in (gifts.why_no_gift(r) or "")


@pytest.mark.parametrize("stage", ["shortlisted", "agreed", "print_chosen", "gift_sent"])
def test_an_open_round_at_any_earlier_stage_can_get_a_gift(stage: str) -> None:
    r = {"creator_id": "c1", "creator": {"handle": "x"}, "stage": stage, "stages": {}}

    assert gifts.why_no_gift(r) is None


# --------------------------------------------------------------------------------- speed and note
def test_the_speed_is_standard_unless_another_is_chosen() -> None:
    assert gifts.speed(None) == "Standard"
    assert gifts.speed("") == "Standard"
    assert gifts.speed("Priority") == "Priority"
    with pytest.raises(InputError, match="shipping speed"):
        gifts.speed("Overnight")


@pytest.mark.parametrize("note", [None, "", "   ", 42])
def test_a_packing_slip_note_is_required(note: Any) -> None:
    with pytest.raises(InputError, match="packing slip"):
        gifts.check_note(note)


def test_a_packing_slip_note_may_be_750_characters_but_not_751() -> None:
    gifts.check_note("a" * 750)

    with pytest.raises(InputError, match="750 characters"):
        gifts.check_note("a" * 751)


# -------------------------------------------------------------------------------------- address
def test_a_full_us_address_passes() -> None:
    gifts.check_address(address(line2="Apt 2", phone="+1 (212) 555-0100"))


@pytest.mark.parametrize(
    ("field", "label"),
    [
        ("name", "Name"),
        ("line1", "Address line 1"),
        ("city", "City"),
        ("state", "State"),
        ("zip", "ZIP code"),
    ],
)
def test_each_required_address_field_is_named_when_missing(field: str, label: str) -> None:
    with pytest.raises(InputError, match=f"^{label}: fill this in"):
        gifts.check_address(address(**{field: ""}))


def test_a_blank_line_of_spaces_counts_as_missing() -> None:
    with pytest.raises(InputError, match="^City: fill this in"):
        gifts.check_address(address(city="   "))


@pytest.mark.parametrize("zip_code", ["10001", "10001-1234", "100011234"])
def test_a_zip_code_of_5_or_9_digits_passes(zip_code: str) -> None:
    gifts.check_address(address(zip=zip_code))


# The last case is 10001 in Arabic-Indic digits: Python counts them as digits, Amazon does not.
@pytest.mark.parametrize(
    "zip_code", ["1000", "1000112345", "ABCDE", "10001-12", "\u0661\u0660\u0660\u0660\u0661"]
)
def test_a_zip_code_of_4_or_10_digits_is_refused_without_repeating_it(zip_code: str) -> None:
    with pytest.raises(InputError, match="ZIP code") as e:
        gifts.check_address(address(zip=zip_code))

    assert zip_code not in str(e.value)


def test_a_state_must_be_a_us_code() -> None:
    gifts.check_address(address(state="ca"))
    with pytest.raises(InputError, match="State: use the two-letter code") as e:
        gifts.check_address(address(state="ZZ"))

    assert "ZZ" not in str(e.value)


def test_an_address_outside_the_us_is_refused() -> None:
    with pytest.raises(InputError, match="United States only"):
        gifts.check_address(address(country="GB"))


@pytest.mark.parametrize("odd", [10001, ["10001"], {"zip": 1}, True])
def test_a_value_that_is_not_text_is_refused_by_field_without_a_crash(odd: Any) -> None:
    with pytest.raises(InputError, match="^ZIP code: type it as text"):
        gifts.check_address(address(zip=odd))


def test_a_very_long_line_is_refused_without_repeating_it() -> None:
    long_line = "Sample Street " * 10

    with pytest.raises(InputError, match="Address line 1: keep it to 100") as e:
        gifts.check_address(address(line1=long_line))

    assert "Sample" not in str(e.value)


def test_a_phone_is_optional_but_must_look_like_one() -> None:
    gifts.check_address(address(phone=None))
    with pytest.raises(InputError, match="Phone") as e:
        gifts.check_address(address(phone="call me maybe"))

    assert "call me" not in str(e.value)


def test_no_address_at_all_is_refused() -> None:
    with pytest.raises(InputError, match="Fill in the delivery address"):
        gifts.check_address("1 Sample Street, Exampleville")


# ---------------------------------------------------------------------------------------- items
def pick(**changes: Any) -> dict[str, Any]:
    return {"variant_id": "v-queen", "seller_sku": "IQ-Q", "quantity": 1, **changes}


def test_a_line_keeps_the_print_size_seller_sku_and_quantity() -> None:
    lines = gifts.items([pick(quantity="2")], [choice()], WHO)

    assert lines == [
        {
            "product": "Indigo Quilt",
            "handle": "indigo-quilt",
            "variant_id": "v-queen",
            "size": "Queen",
            "seller_sku": "IQ-Q",
            "quantity": 2,
        }
    ]


def test_no_lines_and_six_lines_are_refused() -> None:
    sizes = [choice(variant_id=f"v{i}", seller_sku=f"S{i}") for i in range(6)]
    with pytest.raises(InputError, match="at least one size"):
        gifts.items([], sizes, WHO)
    five = [pick(variant_id=f"v{i}", seller_sku=f"S{i}") for i in range(5)]
    assert len(gifts.items(five, sizes, WHO)) == 5

    with pytest.raises(InputError, match="at most 5 sizes"):
        gifts.items([*five, pick(variant_id="v5", seller_sku="S5")], sizes, WHO)


@pytest.mark.parametrize("quantity", [0, 4, -1, "two", None, True, 1.5])
def test_a_quantity_must_be_1_to_3(quantity: Any) -> None:
    with pytest.raises(InputError, match="quantity of 1 to 3"):
        gifts.items([pick(quantity=quantity)], [choice()], WHO)


def test_three_of_a_size_pass_when_amazon_holds_them() -> None:
    assert gifts.items([pick(quantity=3)], [choice(fulfillable=3)], WHO)[0]["quantity"] == 3


def test_more_than_amazon_holds_is_refused_naming_the_size() -> None:
    with pytest.raises(InputError, match="Amazon has 1 of Queen of Indigo Quilt"):
        gifts.items([pick(quantity=2)], [choice(fulfillable=1)], WHO)


def test_a_size_not_at_amazon_cannot_be_ordered() -> None:
    not_there = choice(seller_sku=None, fulfillable=None)

    with pytest.raises(InputError, match="not at Amazon"):
        gifts.items([pick(seller_sku=None)], [not_there], WHO)


def test_a_size_under_two_seller_skus_orders_the_one_chosen() -> None:
    both = [choice(seller_sku="IQ-Q-OLD", fulfillable=0), choice(seller_sku="IQ-Q", fulfillable=2)]

    lines = gifts.items([pick(seller_sku="IQ-Q")], both, WHO)

    assert [x["seller_sku"] for x in lines] == ["IQ-Q"]
    with pytest.raises(InputError, match="Amazon has 0"):
        gifts.items([pick(seller_sku="IQ-Q-OLD")], both, WHO)


def test_the_same_size_twice_is_refused() -> None:
    with pytest.raises(InputError, match="chosen twice"):
        gifts.items([pick(), pick()], [choice()], WHO)


def test_odd_values_from_the_page_are_refused_without_a_crash() -> None:
    with pytest.raises(InputError, match="not at Amazon"):
        gifts.items([pick(variant_id=["v-queen"])], [choice()], WHO)
    with pytest.raises(InputError, match="choose the sizes again"):
        gifts.items(["v-queen"], [choice()], WHO)
