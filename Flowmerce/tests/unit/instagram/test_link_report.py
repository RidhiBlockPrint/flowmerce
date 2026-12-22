"""Reading Amazon Attribution's report and checking a pasted link (link_report.py; owner, 22 Dec
2026, part 4). The column names are those of real files the earlier creator app was built on; every
figure here is made up."""

from __future__ import annotations

import io
import zipfile
from datetime import date
from typing import Any

import pytest
from openpyxl import Workbook

from flowmerce.modules.instagram import link_report
from flowmerce.modules.instagram.link_report import MAX_BYTES, read_report, tagged_link
from flowmerce.modules.instagram.service import InputError

FIRST, LAST = date(2026, 12, 14), date(2026, 12, 20)
HEAD = "Campaign,Click-throughs,Total purchases,Total units sold,Total product sales"
GIFT = "RBP-GIFT-20261214-01"


def read(*lines: str, head: str = HEAD) -> dict[str, Any]:
    return read_report("\n".join([head, *lines]).encode(), FIRST, LAST)


def excel(*rows: list[Any]) -> bytes:
    book, out = Workbook(), io.BytesIO()
    for r in rows:
        book.active.append(r)
    book.save(out)
    return out.getvalue()


def test_a_campaign_report_gives_each_gift_its_figures() -> None:
    out = read(f'{GIFT} linen,120,3,4,"$1,017.50"', "Spring,5,0,0,0")

    assert out["rows"][0] == {
        "name": GIFT,
        "gift": GIFT,
        "clicks": 120,
        "purchases": 3,
        "units": 4,
        "sales_cents": 101750,
    }
    assert (out["rows"][1]["name"], out["rows"][1]["gift"]) == ("Spring", None)


def test_the_gift_number_may_stand_in_the_campaign_beside_a_plain_ad_group() -> None:
    head = "Campaign,Ad group,Clicks,Purchases,Units sold,Product sales"

    out = read(f"{GIFT},Reel,1,1,1,10", "Spring,Reel two,1,1,1,10", head=head)

    assert [r["name"] for r in out["rows"]] == [GIFT, "Reel two"]


def test_daily_rows_of_a_gift_are_added_up_and_title_lines_skipped() -> None:
    head = f"Attribution report\n\n{HEAD},Date"

    out = read(
        f"{GIFT},1,1,1,0.105,12/14/2026", f"{GIFT.lower()},2,0,0,0.10,2026-12-20", head=head
    )

    assert [(r["clicks"], r["sales_cents"]) for r in out["rows"]] == [(3, 21)]  # rounded once


def test_total_rows_and_names_without_data_are_left_out() -> None:
    totals = ("Total,9,9,9,900", "Grand total,9,9,9,900", "Totals (3),9,9,9,900")

    out = read(f"{GIFT},1,1,1,10", "Quiet,-,--,n/a,", *totals)

    assert len(out["rows"]) == 1
    assert out["empty"] == 1


def test_a_campaign_whose_name_starts_like_total_is_kept() -> None:
    assert read("Totally Cotton,1,1,1,10")["rows"][0]["sales_cents"] == 1000


@pytest.mark.parametrize("gone", ["Click-throughs", "Total purchases", "Total units sold"])
def test_a_report_without_one_of_the_figures_is_refused_naming_it(gone: str) -> None:
    kind = {"Click-throughs": "Clicks", "Total purchases": "Purchases"}.get(gone, "Units sold")

    with pytest.raises(InputError, match=f"no {kind} column"):
        read(f"{GIFT},1,1,1,10", head=HEAD.replace(gone, "Something new"))


def test_the_days_amazon_counts_may_stand_behind_a_column_name() -> None:
    head = "Campaign,Click-throughs (14d),Purchases (14 days),Units sold (14d),Product sales (14d)"

    (row,) = read(f"{GIFT},5,2,3,10", head=head)["rows"]

    assert (row["clicks"], row["purchases"], row["units"]) == (5, 2, 3)


@pytest.mark.parametrize(
    ("cell", "cents"),
    [("($12.00)", -1200), ("-12", -1200), ("-$12.5", -1250), ("$-12", -1200), ("US$ 12", 1200)]
    + [("0", 0), ("0.30000000000000004", 30), ("1e3", None), ("1,00", None), ("NaN", None)]
    + [("error", None)],
)
def test_money_is_read_exactly_or_refused_naming_the_row(cell: str, cents: int | None) -> None:
    if cents is None:
        with pytest.raises(InputError, match="Row 2"):
            read(f'{GIFT},1,1,1,"{cell}"')
        return
    assert read(f'{GIFT},1,1,1,"{cell}"')["rows"][0]["sales_cents"] == cents


def test_another_currency_is_not_added_and_named() -> None:
    out = read(f"{GIFT},1,1,1,10", "London,1,1,1,£10")
    by_column = read(f"{GIFT},1,1,1,10,USD", "Paris,1,1,1,10,EUR", head=f"{HEAD},Currency")

    assert (len(out["rows"]), out["other_currency"]) == (1, ["London"])
    assert (len(by_column["rows"]), by_column["other_currency"]) == (1, ["Paris"])


@pytest.mark.parametrize("cell", ["£10", "10 EUR", "CA$1,000.50", "INR 10", "-€3", "(¥5)"])
def test_other_currencies_are_known_by_their_sign_or_code(cell: str) -> None:
    out = read(f"{GIFT},1,1,1,10", f'London,1,1,1,"{cell}"')

    assert out["other_currency"] == ["London"]


def test_a_day_outside_the_typed_period_is_refused() -> None:
    with pytest.raises(InputError, match="Row 3 is for 2026-12-21, outside"):
        read(f"{GIFT},1,1,1,1,2026-12-20", f"{GIFT},1,1,1,1,2026-12-21", head=f"{HEAD},Date")
    with pytest.raises(InputError, match="Row 2: its date"):
        read(f"{GIFT},1,1,1,1,soon", head=f"{HEAD},Date")


def test_half_an_order_is_refused() -> None:
    with pytest.raises(InputError, match="Row 2: purchases is not a whole number"):
        read(f"{GIFT},1,1.5,1,1")


@pytest.mark.parametrize(
    ("content", "why"),
    [
        (b"", "Choose the report file"),
        (b"SKU,Sales\nA,1", "does not look like"),
        (HEAD.encode(), "no rows"),
        (f"{HEAD}\nA,-,-,-,-".encode(), "had no figures"),
        (f"{HEAD}\nA,1,1,1,£1".encode(), "another currency"),
        (b"%PDF\x00\x01", "not a .csv"),
        (b"PK\x03\x04 broken", "could not be read"),
        (b"a" * (MAX_BYTES + 1), "larger than 5 MB"),
        (b"\n" * 20_001, "more than 20,000 rows"),
    ],
)
def test_a_file_that_is_not_a_report_is_refused_with_the_reason(content: bytes, why: str) -> None:
    with pytest.raises(InputError, match=why):
        read_report(content, FIRST, LAST)


def test_an_excel_report_reads_the_same_and_its_formulas_never_run() -> None:
    out = read_report(excel(HEAD.split(","), [GIFT, 120, 3, 4, 1017.5]), FIRST, LAST)

    assert (out["rows"][0]["clicks"], out["rows"][0]["sales_cents"]) == (120, 101750)
    for row in (
        [GIFT, 1, 1, 1, "=10*5"],
        [GIFT, 1, 1, 1, "=SUM(D2:D3)"],
        [GIFT, 1, 1, 1, "=D2*3"],
        [GIFT, 1, 1, 1, "#REF!"],
        [GIFT, "=1+1", 1, 1, 50],
    ):
        with pytest.raises(InputError, match="Row 2: .* could not be read"):
            read_report(excel(HEAD.split(","), row), FIRST, LAST)


def test_a_damaged_or_swollen_excel_file_is_refused_with_its_own_reason(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    good = excel(HEAD.split(","), [GIFT, 1, 1, 1, 10])
    broken = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(good)) as old, zipfile.ZipFile(broken, "w") as new:
        for f in old.namelist():
            new.writestr(f, b"<worksheet><broken" if "sheet1" in f else old.read(f))

    with pytest.raises(InputError, match="could not be read"):
        read_report(broken.getvalue(), FIRST, LAST)
    monkeypatch.setattr(link_report, "MAX_UNPACKED", 10)
    with pytest.raises(InputError, match="too large once opened"):
        read_report(good, FIRST, LAST)


def test_a_tab_separated_file_from_excel_reads_too() -> None:
    text = f"{HEAD}\n{GIFT},1,1,1,10".replace(",", "\t")

    assert read_report(text.encode("utf-16"), FIRST, LAST)["rows"][0]["sales_cents"] == 1000


# --------------------------------------------------------------------------------------- the link
def test_a_tagged_amazon_link_is_kept_as_pasted() -> None:
    url = "https://www.amazon.com/dp/B0TEST?maas=maas_adg_1&ref_=aa_maas&tag=maas"

    assert tagged_link(f"  {url} ") == url


@pytest.mark.parametrize(
    "url",
    [
        "https://www.amazon.com/dp/B0TEST",
        "https://www.amazon.com/dp/B0TEST?maas=",
        "https://amzn.to/abc?maas=1",
        "https://a.co/d/abc",
        "http://www.amazon.com/dp/B0TEST?maas=1",
        "https://www.amazon.com.evil.test/dp/B0TEST?maas=1",
        "https://evil.test@www.amazon.com/?maas=1",
        "https://evil.test\\@www.amazon.com/?maas=1",
        "https://www.amazon.com:8443/?maas=1",
        "https://www.amazon.com/dp/B0 TEST?maas=1",
        "https://www.amazon.com/?maas=" + "a" * 2000,
        "javascript:alert(1)",
        "",
        None,
    ],
)
def test_a_link_amazon_cannot_count_is_refused(url: Any) -> None:
    with pytest.raises(InputError):
        tagged_link(url)
