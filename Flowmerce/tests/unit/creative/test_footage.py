"""Creative > To make: the footage and the product of a brief (owner, 22 Dec 2026, redesign step 4
part B). Dropbox, Shopify and the database are stand-ins; made-up files, products and orders."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tests.unit.creative.test_cards import Table, change, start_version, started, table  # noqa: F401

from flowmerce.modules.creative import cards, config, footage, product_facts, products
from flowmerce.modules.creative.board import BoardError
from flowmerce.modules.creative.versions import NotReadyError
from flowmerce.modules.seo.integrations import dropbox, shopify
from flowmerce.modules.seo.util import HttpError
from flowmerce.modules.shipping.supabase import Page, SupabaseError

FILES = {
    "/ads/hem.mp4": "video",
    "/ads/table.jpg": "image",
    "/ads/notes.pdf": "other",
    "/ads": "folder",
}
DETAILS = {
    "id": "gid://shopify/Product/7",
    "currency": "USD",
    "priceFrom": "79.0",
    "priceTo": "129.0",
    "more": False,
    "photos": [f"https://x/{n}.jpg" for n in range(8)],
    "variants": [
        {
            "title": "60x90 / Blue",
            "price": "89.99",
            "options": [{"name": "Size", "value": "60x90"}],
        },
        {"title": "60x90 / Red", "price": "79.00", "options": [{"name": "Size", "value": "60x90"}]},
        {"title": "60x120", "price": "129", "options": [{"name": "Table Size", "value": "60x120"}]},
    ],
}


class Store(Table):
    """The cards of test_cards, with part B's columns, the store's products and its orders."""

    def __init__(self) -> None:
        super().__init__()
        self.rows["product"] = [
            {
                "store": config.store_for("ridhi"),
                "handle": "floral",
                "title": "Floral Tablecloth",
                "image_url": "https://x/p.jpg",
                "url": "https://shop/floral",
                "active": "true",
                "facts": None,
                "facts_at": None,
            }
        ]
        self.rows["order_line"] = []
        self.orders_fail = False
        self.asked: list[Any] = []

    def select(self, name: str, params: Any, *, limit: int = 1000, **more: Any) -> Page:
        self.asked.append((name, params))
        if name == "order_line":
            if self.orders_fail:
                raise SupabaseError("connection_failed", "gone")
            return Page(rows=[dict(r) for r in self.rows[name]], total=None)
        return super().select(name, params, limit=limit, **more)

    def insert_returning(self, name: str, row: dict[str, Any]) -> dict[str, Any]:
        return super().insert_returning(name, {"footage": [], "product_handle": None, **row})

    def update(self, name: str, filters: Any, values: dict[str, Any]) -> None:
        self.update_returning(name, filters, values)


@pytest.fixture
def store(table: Table, monkeypatch: pytest.MonkeyPatch) -> Store:  # noqa: F811
    monkeypatch.setenv("CREATIVE_FOOTAGE", "on")
    s = Store()
    monkeypatch.setattr(products, "client", lambda: s)
    monkeypatch.setattr(products, "by_handle", lambda _b: {})
    monkeypatch.setattr(dropbox, "configured", lambda: True)
    monkeypatch.setattr(dropbox, "metadata", lambda p: entry(p))
    monkeypatch.setattr(dropbox, "search", lambda _q, _p: [entry(p) for p in FILES])
    monkeypatch.setattr(dropbox, "thumbnail", lambda p, _s: p.encode())
    monkeypatch.setattr(shopify, "configured", lambda _b: True)
    monkeypatch.setattr(shopify, "product_details", lambda _b, _h: DETAILS)
    return s


def entry(path: str) -> dict[str, Any]:
    if path not in FILES:
        raise dropbox.DropboxError("No such file.", "path")
    return {"path": path, "name": path.rsplit("/", 1)[1], "type": FILES[path], "size": 1}


def line(days_ago: float, quantity: int = 2, **order: Any) -> dict[str, Any]:
    at = datetime.now(UTC) - timedelta(days=days_ago)
    return {
        "quantity": quantity,
        "shop_order": {
            "src_created_at": at.isoformat(),
            "financial_status": "PAID",
            "store": {"timezone": "America/New_York"},
            **order,
        },
    }


# ----------------------------------------------------------------------------------- footage
def test_only_pictures_and_videos_are_found(store: Store) -> None:
    assert [f["name"] for f in footage.search("hem")] == ["hem.mp4", "table.jpg"]


def test_a_clip_is_attached_once_and_taken_off(store: Store) -> None:
    card = started()
    page = change(card, footage={"add": "/ads/hem.mp4"})
    assert [f["path"] for f in page["material"]["files"]] == ["/ads/hem.mp4"]
    assert page["material"]["files"][0]["by"] == "ravi"
    with pytest.raises(BoardError, match="already"):
        change(card, footage={"add": "/ads/hem.mp4"})
    page = change(card, footage={"remove": "/ads/hem.mp4"})
    assert page["material"]["files"] == []
    with pytest.raises(BoardError, match="any more"):
        change(card, footage={"remove": "/ads/hem.mp4"})
    said = [h["what"] for h in store.rows["card_history"]]
    assert said[-2:] == ["Attached: hem.mp4", "Taken off: hem.mp4"]


@pytest.mark.parametrize("path", ["/ads/notes.pdf", "/ads"])
def test_other_files_and_folders_are_not_attached(store: Store, path: str) -> None:
    with pytest.raises(BoardError, match="picture or a video"):
        change(started(), footage={"add": path})


def test_a_file_dropbox_does_not_have_is_refused(store: Store) -> None:
    with pytest.raises(HttpError):
        change(started(), footage={"add": "/ads/gone.mp4"})


def test_only_the_pickers_folder_is_opened(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(footage.dropbox_picker, "root", lambda: "/ads")
    with pytest.raises(HttpError, match="only show"):
        change(started(), footage={"add": "/payroll/x.jpg"})
    with pytest.raises(HttpError, match="only show"):
        footage.picture("ridhi", started(), "/payroll/x.jpg", True)


def test_a_brief_holds_thirty_files(store: Store) -> None:
    card = started()
    store.rows["card"][0]["footage"] = [
        {"path": f"/ads/{n}.jpg", "name": f"{n}.jpg", "type": "image"} for n in range(footage.MOST)
    ]
    with pytest.raises(BoardError, match="holds 30"):
        change(card, footage={"add": "/ads/hem.mp4"})


def test_finished_work_keeps_its_material(store: Store) -> None:
    card = started()
    change(card, move="dropped")
    with pytest.raises(BoardError, match="finished"):
        change(card, footage={"add": "/ads/hem.mp4"})
    with pytest.raises(BoardError, match="finished"):
        change(card, product="floral")


def test_who_only_reads_the_board_sees_only_attached_files(store: Store) -> None:
    card = started()
    change(card, footage={"add": "/ads/hem.mp4"})
    assert footage.picture("ridhi", card, "/ads/hem.mp4", False) == b"/ads/hem.mp4"
    with pytest.raises(BoardError, match="not on this brief"):
        footage.picture("ridhi", card, "/ads/table.jpg", False)
    assert footage.picture("ridhi", card, "/ads/table.jpg", True) == b"/ads/table.jpg"
    with pytest.raises(BoardError, match="not a picture"):
        footage.picture("ridhi", card, "/ads/notes.pdf", True)


# ----------------------------------------------------------------------------------- product
def test_a_chosen_product_brings_price_sizes_photos_and_units(store: Store) -> None:
    store.rows["order_line"] = [line(1), line(3, 5)]
    product = change(started(), product="floral")["material"]["product"]
    assert (product["title"], product["page"]) == ("Floral Tablecloth", "https://shop/floral")
    assert (product["priceFrom"], product["priceTo"], product["currency"]) == (7900, 12900, "USD")
    assert product["sizes"] == [
        {"size": "60x90", "price": 7900},
        {"size": "60x120", "price": 12900},
    ]
    assert len(product["photos"]) == 6 and product["readAt"]
    assert (product["sold"], product["soldDays"]) == (7, 90)


def test_no_product_is_not_a_choice(store: Store) -> None:
    with pytest.raises(products.NotFoundError):
        change(started(), product=None)


def test_a_versions_product_stands_on_its_brief(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.creative.test_cards import BLOCK

    monkeypatch.setitem(BLOCK, "product_handle", "floral")
    product = cards.one("ridhi", start_version(monkeypatch))["material"]["product"]
    assert product["title"] == "Floral Tablecloth"
    assert product["photos"] == ["https://x/p.jpg"], "its one known photo until it is read"
    assert (product["readAt"], product["sold"], product["sizes"]) == (None, None, [])


def test_a_print_swap_shows_the_print_to_use(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    stripe = {**store.rows["product"][0], "handle": "stripe", "title": "Stripe"}
    store.rows["product"].append(stripe)
    swap = {"type": "print_swap", "words_by": "rule", "words": "Print to use: Stripe"}
    page = cards.one("ridhi", start_version(monkeypatch, **swap))
    assert page["material"]["product"]["title"] == "Stripe"
    assert [p["title"] for p in page["brief"]["photos"]] == ["Stripe", "Floral"]


def test_a_swap_to_a_print_that_is_gone_does_not_show_the_old_one_as_the_product(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    swap = {"type": "print_swap", "words_by": "rule", "words": "Print to use: Gone"}
    page = cards.one("ridhi", start_version(monkeypatch, **swap))
    assert page["material"]["product"] is None
    assert [p["title"] for p in page["brief"]["photos"]] == ["Floral"]


def test_a_product_of_another_store_is_refused(store: Store) -> None:
    store.rows["product"][0]["store"] = config.store_for("cpc")
    with pytest.raises(products.NotFoundError, match="not in the store"):
        change(started(), product="floral")


@pytest.mark.parametrize(
    ("answer", "said"),
    [(None, "no longer in the store"), (RuntimeError("busy"), "did not give Floral")],
)
def test_a_product_shopify_does_not_give_is_not_saved(
    store: Store, monkeypatch: pytest.MonkeyPatch, answer: Any, said: str
) -> None:
    def asked(_b: Any, _h: str) -> Any:
        if answer:
            raise answer
        return None

    monkeypatch.setattr(shopify, "product_details", asked)
    with pytest.raises(Exception, match=said):
        change(started(), product="floral")
    assert store.rows["card"][0]["product_handle"] is None


def test_a_product_without_choices_has_no_sizes() -> None:
    one = [{"title": "Default Title", "price": "10", "options": [{"name": "Title", "value": "x"}]}]
    found = product_facts.facts({**DETAILS, "variants": one})
    assert found["sizes"] == [] and found["moreSizes"] is False


def test_sizes_that_are_left_out_are_said() -> None:
    def sized(n: int) -> list[dict[str, Any]]:
        return [{"title": f"{i} in", "price": "10", "options": []} for i in range(n)]

    full = product_facts.facts({**DETAILS, "variants": sized(20)})
    assert len(full["sizes"]) == 20 and full["moreSizes"] is False
    cut = product_facts.facts({**DETAILS, "variants": sized(21)})
    assert len(cut["sizes"]) == 20 and cut["moreSizes"] is True
    assert product_facts.facts({**DETAILS, "more": True})["moreSizes"] is True


def test_refunded_orders_and_older_days_do_not_count() -> None:
    now = datetime(2026, 12, 22, 3, 0, tzinfo=UTC)  # still 21 Dec in New York
    first = product_facts.first_day(now, "America/New_York")
    assert first.isoformat() == "2026-09-23T00:00:00-04:00", "90 days with 21 Dec, across the clock"

    def at(moment: datetime, status: str = "paid") -> dict[str, Any]:
        zone = {"timezone": "America/New_York"}
        order = {"src_created_at": moment.isoformat(), "financial_status": status, "store": zone}
        return {"quantity": 1, "shop_order": order}

    lines = [at(first), at(first - timedelta(seconds=1)), at(now, "REFUNDED"), at(now)]
    assert product_facts.units(lines, now) == 2


def test_units_that_cannot_be_read_hide_only_themselves(store: Store) -> None:
    store.orders_fail = True
    product = change(started(), product="floral")["material"]["product"]
    assert product["sold"] is None and product["priceFrom"] == 7900


def test_orders_are_asked_without_test_cancelled_and_reshipped_ones(store: Store) -> None:
    change(started(), product="floral")
    asked = next(dict(p) for t, p in store.asked if t == "order_line")
    assert "shop_order!inner(src_created_at,financial_status,store(timezone))" in asked["select"]
    assert asked["product_external_id"] == "eq.gid://shopify/Product/7"
    assert asked["shop_order.cancelled_at"] == "is.null"
    assert asked["shop_order.is_test"] == asked["shop_order.is_reship"] == "not.is.true"


def test_the_products_search_keeps_wildcards_out(store: Store) -> None:
    product_facts.search("ridhi", "50% floral*")
    asked = next(dict(p) for t, p in store.asked if t == "product")
    assert asked["title"] == "ilike.*50*floral*"
    assert product_facts.search("ridhi", "%") == []


# ----------------------------------------------------------------------- the switch and the SQL
def test_switched_off_the_brief_has_no_material(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = started()
    monkeypatch.setenv("CREATIVE_FOOTAGE", "")
    assert not config.footage_on()
    assert cards.one("ridhi", card)["material"] is None
    with pytest.raises(BoardError, match="switched off"):
        change(card, footage={"add": "/ads/hem.mp4"})


def test_before_the_sql_has_run_the_brief_opens_and_a_save_names_the_file(store: Store) -> None:
    card = started()
    del store.rows["card"][0]["footage"]
    assert cards.one("ridhi", card)["material"]["ready"] is False
    with pytest.raises(NotReadyError, match=r"creative_footage\.sql"):
        change(card, footage={"add": "/ads/hem.mp4"})


def test_material_names_no_money_but_the_price(store: Store) -> None:
    product = change(started(), product="floral")["material"]["product"]
    assert not {"spend", "revenue", "roas", "sales"} & set(product)
