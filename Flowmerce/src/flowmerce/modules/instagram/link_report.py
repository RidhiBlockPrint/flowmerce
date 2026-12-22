"""Reads Amazon Attribution's report (owner, 22 Dec 2026; docs/plans/instagram-gift-go-live.md, 2.6
and 4.6) and checks a pasted Attribution link: plain functions, no database and no network.

Amazon's column names change now and then, so columns are found by name, never by place. The names
are the ones the earlier creator app (Setu) found in files the brand's Amazon team sent in December
2026: the Campaigns tab (one row per campaign), a campaign's Ad groups tab, or the daily campaign
report. The file is only ever read as data: no formula runs and nothing in it is opened.

Everything that cannot be read is refused loudly, naming the row, so no sale is lost silently. Rows
in another currency are not added, and their names are given back. A file without one of the figures
is refused too: 0 orders would look like a fact.
"""

from __future__ import annotations

import csv
import io
import re
import zipfile
import zlib
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Final
from urllib.parse import parse_qs, urlsplit
from xml.etree.ElementTree import ParseError

from openpyxl import load_workbook  # type: ignore[import-untyped]
from openpyxl.utils.exceptions import (  # type: ignore[import-untyped]
    InvalidFileException,
)

from .service import InputError

MAX_BYTES: Final = 5 * 1024 * 1024
MAX_UNPACKED: Final = 60 * 1024 * 1024  # an Excel file is a zip: what it may grow to when opened
MAX_ROWS: Final = 20_000
HEADER_WITHIN: Final = 15  # title lines may stand above the table
NAME_LIMIT: Final = 200
GIFT_IN_NAME: Final = re.compile(r"[A-Z]{2,5}-GIFT-[0-9]{8}-[0-9]{2,4}(?![0-9])")
AMAZON_HOSTS: Final = ("amazon.com", "www.amazon.com")

COLUMNS: Final[dict[str, tuple[str, ...]]] = {
    "ad_group": ("ad group", "ad group name", "adgroup", "adgroup name", "line item"),
    "campaign": ("campaign", "campaigns", "campaign name", "order", "order name"),
    "day": ("date", "day", "report date"),
    "currency": ("currency", "currency code"),
    "clicks": ("clicks", "click throughs", "clickthroughs", "total clicks", "total click throughs"),
    "purchases": ("purchases", "purchase", "total purchases"),
    "units": ("units sold", "total units sold"),
    "sales": ("product sales", "total product sales", "sales", "total sales"),
}
FIGURES: Final = ("clicks", "purchases", "units", "sales")
FIGURE_NAMES: Final = ("Clicks", "Purchases", "Units sold", "Product sales")
TOTAL_ROW: Final = re.compile(r"(grand )?totals?(\s*[:(\-–].*)?", re.IGNORECASE)
DAYS_COUNTED: Final = re.compile(r"\(\s*[0-9]+\s*d(ays?)?\s*\)", re.IGNORECASE)  # "Purchases (14d)"
LONGEST_FIGURE: Final = 30  # Excel can store 0.30000000000000004
EMPTY: Final = ("", "-", "--", "—", "n/a", "na", "null", "none")
NUMBER: Final = re.compile(r"[0-9]{1,3}(,[0-9]{3})+(\.[0-9]+)?|[0-9]+(\.[0-9]+)?|\.[0-9]+")
DOLLARS: Final = re.compile(r"^(us\$|usd|\$)|usd$")
# A currency sign or code beside a number: "£10", "ca$10", "10eur". Anything else is unreadable.
OTHER_MONEY: Final = re.compile(
    r"([a-z]{0,3}[£€¥₹$]|[a-z]{3})-?[0-9.,]+|[0-9.,]+([£€¥₹]|[a-z]{3})"
)
DAY_FORMATS: Final = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y", "%Y%m%d")

Row = dict[str, Any]


# ------------------------------------------------------------------------------------- the file
def read_report(content: bytes, first: date, last: date) -> Row:
    """The report's rows for the days `first` to `last`: {rows: [{name, gift, clicks, purchases,
    units, sales_cents}], empty: how many names had no data, other_currency: their names}. Rows with
    the same name (or the same gift number) are added up."""
    grid = _grid(content)
    header, at = _columns(grid)
    added: dict[str, Row] = {}
    sales: dict[str, Decimal] = {}
    empty, other = 0, []
    for n, cells in enumerate(grid[header + 1 :], start=header + 2):
        row = {k: cells[i].strip() if i < len(cells) else "" for k, i in at.items()}
        name, gift = _name_of(row)
        if not name or TOTAL_ROW.fullmatch(name):
            continue
        if all(_is_empty(row.get(f, "")) for f in FIGURES):
            empty += 1
            continue
        _check_day(row, first, last, n)
        dollars = _sales(row, n)
        if dollars is None:
            other.append(name)
            continue
        figures = {f: _whole(row.get(f, ""), f, n) for f in ("clicks", "purchases", "units")}
        key = name.casefold()
        line = added.setdefault(key, {"name": name, "gift": gift})
        sales[key] = sales.get(key, Decimal(0)) + dollars
        for f, value in figures.items():
            line[f] = line.get(f, 0) + value
    if not added:
        raise InputError(_nothing(empty, other))
    rows = [{**r, "sales_cents": _cents(sales[key])} for key, r in added.items()]
    return {"rows": rows, "empty": empty, "other_currency": sorted(set(other))}


def _nothing(empty: int, other: list[str]) -> str:
    if other:
        return "Every row of this file is in another currency than US dollars; nothing was saved."
    if empty:
        return "Every row of this file is empty: Amazon had no figures for these days."
    return "The file has no rows with a campaign or ad group name."


def _name_of(row: Mapping[str, str]) -> tuple[str, str | None]:
    """The name a row is matched by, and the gift number in it. The number may stand in the ad group
    or in the campaign; without one, the ad group's name (the campaign's in a campaign file)."""
    names = [row.get("ad_group", ""), row.get("campaign", "")]
    for name in names:
        found = GIFT_IN_NAME.search(name.upper())
        if found:
            return found.group(), found.group()
    plain = next((n for n in names if not _is_empty(n)), "")
    return " ".join(plain.split())[:NAME_LIMIT], None


def _columns(grid: list[list[str]]) -> tuple[int, dict[str, int]]:
    """The header row's place, and where each known column sits in it."""
    for i, cells in enumerate(grid[:HEADER_WITHIN]):
        keys = [_key(c) for c in cells]
        at = {
            column: next(keys.index(w) for w in words if w in keys)
            for column, words in COLUMNS.items()
            if any(w in keys for w in words)
        }
        if ("ad_group" in at or "campaign" in at) and any(f in at for f in FIGURES):
            _need_every_figure(at)
            return i, at
    raise InputError(
        "This does not look like an Amazon Attribution report: it needs a Campaign or Ad group "
        "column and a Product sales column. Upload Amazon's file unchanged (.csv or .xlsx)."
    )


def _need_every_figure(at: Mapping[str, int]) -> None:
    missing = [name for f, name in zip(FIGURES, FIGURE_NAMES, strict=True) if f not in at]
    if missing:
        raise InputError(
            f"The report has no {' and no '.join(missing)} column, so nothing was saved. Add it to "
            "the report in Amazon, or send us the file if Amazon now calls it something else."
        )


def _key(cell: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", DAYS_COUNTED.sub(" ", cell).lower()).strip()


def _grid(content: bytes) -> list[list[str]]:
    if not content:
        raise InputError("Choose the report file first.")
    if len(content) > MAX_BYTES:
        raise InputError("The file is larger than 5 MB. Choose a shorter period in Amazon.")
    grid = _excel(content) if content[:2] == b"PK" else _csv(content)
    if len(grid) > MAX_ROWS:
        raise InputError(f"The file has more than {MAX_ROWS:,} rows. Choose a shorter period.")
    return grid


def _csv(content: bytes) -> list[list[str]]:
    if b"\x00" in content[:200] and content[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise InputError("The file is not a .csv or .xlsx file.")
    for encoding in ("utf-16",) if content[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig",):
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            text = content.decode("cp1252", errors="replace")
    tabs = "\t" in text.split("\n", 1)[0]
    try:
        rows = csv.reader(io.StringIO(text, newline=""), delimiter="\t" if tabs else ",")
        return [r for _, r in zip(range(MAX_ROWS + 1), rows, strict=False)]
    except csv.Error:
        raise InputError("The file could not be read as a table. Upload Amazon's own.") from None


def _excel(content: bytes) -> list[list[str]]:
    """The first sheet. A formula stays its own text (data_only=False) and is refused as a figure:
    its value may be missing from the file, and would then look like 0."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if sum(f.file_size for f in z.infolist()) > MAX_UNPACKED:
                raise InputError("The Excel file is too large once opened. Upload the .csv file.")
        book = load_workbook(io.BytesIO(content), read_only=True, data_only=False)
        try:
            rows = book.worksheets[0].iter_rows(max_row=MAX_ROWS + 1, max_col=60, values_only=True)
            return [[_text(c) for c in r] for r in rows]
        finally:
            book.close()
    except InputError:
        raise
    except (
        zipfile.BadZipFile,
        zlib.error,
        ParseError,
        InvalidFileException,
        EOFError,
        KeyError,
        ValueError,
        IndexError,
        TypeError,
    ):
        raise InputError("The Excel file could not be read. Upload Amazon's .csv file.") from None


def _text(cell: Any) -> str:
    if isinstance(cell, datetime):
        return cell.date().isoformat()
    return "" if cell is None else str(cell)


# ------------------------------------------------------------------------------------- the cells
def _is_empty(cell: str) -> bool:
    return cell.strip().lower() in EMPTY


def _sales(row: Mapping[str, str], n: int) -> Decimal | None:
    """The row's sales in dollars; None when they are in another currency. A refund can make them
    negative."""
    if row.get("currency") and row["currency"].upper() not in ("USD", "US$", "$"):
        return None
    cell = row.get("sales", "").strip().lower().replace(" ", "")
    if _is_empty(cell):
        return Decimal(0)
    amount, sign = _unsigned(cell)
    amount, sign_inside = _unsigned(DOLLARS.sub("", amount))
    if OTHER_MONEY.fullmatch(amount):
        return None
    return sign * sign_inside * _number(amount, "Product sales", n)


def _whole(cell: str, column: str, n: int) -> int:
    if _is_empty(cell):
        return 0
    amount, sign = _unsigned(cell.strip())
    value = _number(amount, column.capitalize(), n)
    if value != value.to_integral_value():
        raise InputError(f"Row {n}: {column} is not a whole number; nothing was saved.")
    return sign * int(value)


def _unsigned(cell: str) -> tuple[str, int]:
    """"-3" and "(3)" both mean minus 3."""
    if cell.startswith("(") and cell.endswith(")"):
        return cell[1:-1], -1
    return (cell[1:], -1) if cell[:1] in ("-", "−") else (cell, 1)


def _number(cell: str, column: str, n: int) -> Decimal:
    if not NUMBER.fullmatch(cell) or len(cell) > LONGEST_FIGURE:
        raise InputError(f"Row {n}: {column} could not be read; nothing was saved.")
    return Decimal(cell.replace(",", ""))


def _cents(dollars: Decimal) -> int:
    return int((dollars * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _check_day(row: Mapping[str, str], first: date, last: date, n: int) -> None:
    """A daily report's days must lie in the period typed, or its sales would be filed wrongly."""
    if "day" not in row:
        return
    day = _day(row["day"])
    if day is None:
        raise InputError(f"Row {n}: its date could not be read; nothing was saved.")
    if not first <= day <= last:
        raise InputError(
            f"Row {n} is for {day.isoformat()}, outside {first.isoformat()} to {last.isoformat()}; "
            "nothing was saved. Type the period you chose in Amazon."
        )


def _day(cell: str) -> date | None:
    for shape in DAY_FORMATS:
        try:
            return datetime.strptime(cell, shape).date()  # noqa: DTZ007 (a calendar day, no time)
        except ValueError:
            continue
    return None


# ------------------------------------------------------------------------------------- the link
def tagged_link(value: Any) -> str:
    """The pasted Amazon Attribution link, checked: only its tag lets Amazon count what it sold."""
    url = str(value or "").strip()
    parts = urlsplit(url) if re.fullmatch(r"https://[!-Z\^-~]{1,1990}", url) else None
    if parts is None:
        raise InputError("Paste the full Amazon link, starting with https://.")
    if parts.netloc.lower() not in AMAZON_HOSTS:
        raise InputError(
            "Paste the full amazon.com link from Amazon Attribution. A short link (amzn.to, a.co) "
            "or another site cannot be followed."
        )
    if not any(v.strip() for v in parse_qs(parts.query).get("maas", [])):
        raise InputError(
            "This link has no Attribution tag (maas=...), so Amazon cannot count its sales. Copy "
            "the tag from Amazon Attribution, not the product's address."
        )
    return url


def by_gift(rows: Iterable[Mapping[str, Any]], order_ids: Mapping[str, str]) -> list[Row]:
    """The rows as they are saved, each with the id of its gift ({gift number: order id})."""
    return [
        {
            "name": r["name"],
            "order_id": order_ids.get(r["gift"] or ""),
            **{f: r[f] for f in ("clicks", "purchases", "units", "sales_cents")},
        }
        for r in rows
    ]
