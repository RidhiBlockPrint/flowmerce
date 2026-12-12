"""Stock for each item of an order on the order journey (owner, 12 Dec 2026), from made-up view rows. No network.

India stock (planning.india_stock) and Amazon stock (flowmerce.fba_stock), each with the date of its source; a SKU a
source does not list is "not found", never 0; a failed read is a quiet fallback that is logged."""
from __future__ import annotations

import unittest
import unittest.mock
from typing import Any

from flowmerce.modules.shipping import api, order_stock
from flowmerce.modules.shipping.supabase import SupabaseError


def line(**kw: Any) -> dict[str, Any]:
    """One row of the view flowmerce.order_stock: a cushion cover found in both stock lists."""
    base = {"line_id": "L1", "sku": "CC-101", "title": "Cushion cover", "variant_title": "Indigo / 16 in",
            "quantity": 2, "fulfilled_quantity": 0, "india_qty": 12, "india_pack": 1, "india_pieces": 12, "india_status": "Listed",
            "india_as_of": "2026-11-14T10:00:00+00:00", "india_rows": 1, "amazon_fulfillable": 5,
            "amazon_inbound": 3, "amazon_reserved": 1, "amazon_as_of": "2026-12-11T08:00:00+00:00", "amazon_rows": 1}
    return {**base, **kw}


class StockCardTest(unittest.TestCase):
    def test_each_item_carries_both_stocks_with_their_dates(self) -> None:
        item = order_stock.stock_card([line()])["items"][0]
        self.assertEqual((item["title"], item["variant"], item["quantity"], item["sent"]),
                         ("Cushion cover", "Indigo / 16 in", 2, 0))
        self.assertEqual(item["india"], {"qty": 12, "pack": 1, "pieces": 12, "status": "Listed",
                                         "asOf": "2026-11-14T10:00:00Z", "rows": 1})
        self.assertEqual(item["amazon"], {"fulfillable": 5, "inbound": 3, "reserved": 1,
                                          "asOf": "2026-12-11T08:00:00Z", "rows": 1})

    def test_a_sku_a_list_does_not_hold_is_not_found_rather_than_zero(self) -> None:
        item = order_stock.stock_card([line(india_qty=None, india_rows=None, amazon_fulfillable=None,
                                            amazon_rows=None)])["items"][0]
        self.assertEqual((item["india"], item["amazon"]), (None, None))

    def test_an_item_sold_in_sets_keeps_its_set_size_and_pieces(self) -> None:
        india = order_stock.stock_card([line(india_qty=3, india_pack=4, india_pieces=14)])["items"][0]["india"]
        self.assertEqual((india["qty"], india["pack"], india["pieces"]), (3, 4, 14))

    def test_a_figure_from_two_stock_rows_says_so(self) -> None:
        self.assertEqual(order_stock.stock_card([line(amazon_rows=2)])["items"][0]["amazon"]["rows"], 2)

    def test_none_in_stock_is_zero_not_missing(self) -> None:
        item = order_stock.stock_card([line(india_qty=0, amazon_fulfillable=0, amazon_inbound=0)])["items"][0]
        self.assertEqual((item["india"]["qty"], item["amazon"]["fulfillable"]), (0, 0))

    def test_items_come_in_a_steady_order(self) -> None:
        # by product name first (any case), then SKU: never in the order the database happened to send
        rows = [line(line_id="2", title="table runner", sku="AA-2"), line(line_id="1", title="Cushion cover", sku="CC-9"),
                line(line_id="3", title="Cushion cover", sku="CC-1")]
        self.assertEqual([i["sku"] for i in order_stock.stock_card(rows)["items"]], ["CC-1", "CC-9", "AA-2"])

    def test_an_item_without_sku_or_name_still_shows(self) -> None:
        item = order_stock.stock_card([line(sku="", title=None, india_rows=None, amazon_rows=None)])["items"][0]
        self.assertEqual((item["sku"], item["title"]), (None, "Item without a name"))

    def test_an_order_with_no_lines_has_no_items(self) -> None:
        self.assertEqual(order_stock.stock_card([]), {"items": []})


class FakeClient:
    """Answers the view's read with fixed rows, or fails like Supabase down; keeps what was asked."""

    def __init__(self, rows: list[dict[str, Any]], fail: bool = False) -> None:
        self.rows, self.fail = rows, fail
        self.asked: list[tuple[str, list[tuple[str, str]], int]] = []

    def select(self, table: str, params: list[tuple[str, str]], *, offset: int = 0, limit: int = 1000) -> Any:
        self.asked.append((table, params, limit))
        if self.fail:
            raise SupabaseError("connection_failed", "Could not reach Supabase (ConnectError).")
        return unittest.mock.Mock(rows=self.rows)


class ReadOrderStockTest(unittest.TestCase):
    def read(self, fake: FakeClient, store: str = "RBP") -> dict[str, Any] | None:
        with unittest.mock.patch.object(api, "client", lambda: fake):
            return api._read_order_stock(store, "#RBP8602")

    def test_asks_for_one_order_of_one_store(self) -> None:
        fake = FakeClient([line()])
        self.assertEqual(len(self.read(fake)["items"]), 1)  # type: ignore[index]
        table, params, limit = fake.asked[0]
        self.assertEqual(table, "order_stock")
        self.assertIn(("store", "eq.RBP"), params)
        self.assertIn(("order_name", "eq.#RBP8602"), params)
        self.assertEqual(limit, api.ORDER_STOCK_MAX_LINES)

    def test_a_failed_read_gives_none_and_is_logged(self) -> None:
        with self.assertLogs("flowmerce.modules.shipping.api", "WARNING") as log:
            self.assertIsNone(self.read(FakeClient([], fail=True)))
        self.assertIn("RBP #RBP8602 not read (connection_failed)", log.output[0])

    def test_an_order_without_a_known_store_reads_nothing(self) -> None:
        fake = FakeClient([line()])
        self.assertIsNone(self.read(fake, store=""))
        self.assertEqual(fake.asked, [])


if __name__ == "__main__":
    unittest.main()
