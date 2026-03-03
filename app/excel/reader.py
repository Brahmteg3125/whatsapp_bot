"""
Thread-safe Excel reading utilities.

Uses filelock to prevent corruption when the bot and a human both access
the same workbook.  Every public function returns plain Python dicts/lists
so the rest of the app never touches openpyxl directly.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from filelock import FileLock
from openpyxl import load_workbook

logger = logging.getLogger(__name__)

# Lock timeout in seconds – prevents deadlocks
_LOCK_TIMEOUT = 10


def _lock_path(excel_path: Path) -> Path:
    return excel_path.with_suffix(".xlsx.lock")


def _read_sheet(excel_path: Path, sheet_name: str | None = None) -> list[dict[str, Any]]:
    """
    Read an entire sheet into a list of dicts.
    The first row is treated as headers.  Returns [] if the file or sheet
    does not exist.
    """
    if not excel_path.exists():
        logger.warning("Excel file not found: %s", excel_path)
        return []

    lock = FileLock(_lock_path(excel_path), timeout=_LOCK_TIMEOUT)
    try:
        with lock:
            wb = load_workbook(excel_path, read_only=True, data_only=True)
            ws = wb[sheet_name] if sheet_name and sheet_name in wb.sheetnames else wb.active
            rows = list(ws.iter_rows(values_only=True))
            wb.close()
    except Exception:
        logger.exception("Failed to read %s", excel_path)
        return []

    if len(rows) < 2:
        return []

    headers = [str(h).strip().lower() if h else f"col_{i}" for i, h in enumerate(rows[0])]
    result = []
    for row in rows[1:]:
        if all(cell is None for cell in row):
            continue
        record = {}
        for idx, header in enumerate(headers):
            val = row[idx] if idx < len(row) else None
            record[header] = val
        result.append(record)
    return result


# ── Order helpers ────────────────────────────────────────────────────────────

def get_all_orders(excel_path: Path) -> list[dict[str, Any]]:
    """Return every order row."""
    return _read_sheet(excel_path)


def get_order_by_number(excel_path: Path, order_no: str) -> dict[str, Any] | None:
    """Look up a single order by its order number (case-insensitive)."""
    orders = _read_sheet(excel_path)
    order_no_clean = str(order_no).strip().upper()
    for order in orders:
        val = str(order.get("order no", order.get("order_no", ""))).strip().upper()
        if val == order_no_clean:
            return order
    return None


def get_orders_by_phone(excel_path: Path, phone: str) -> list[dict[str, Any]]:
    """Return all orders for a given phone number (last 10 digits match)."""
    orders = _read_sheet(excel_path)
    phone_clean = phone[-10:] if len(phone) >= 10 else phone
    results = []
    for order in orders:
        order_phone = str(order.get("phone", "")).strip()
        if order_phone[-10:] == phone_clean:
            results.append(order)
    return results


# ── Product helpers ──────────────────────────────────────────────────────────

def get_all_products(excel_path: Path) -> list[dict[str, Any]]:
    """Return every product row."""
    return _read_sheet(excel_path)


def get_product_by_model(excel_path: Path, model_no: str) -> dict[str, Any] | None:
    """Look up a product by model number (case-insensitive)."""
    products = _read_sheet(excel_path)
    model_clean = str(model_no).strip().upper()
    for product in products:
        val = str(product.get("model no", product.get("model_no", ""))).strip().upper()
        if val == model_clean:
            return product
    return None


def get_products_by_category(excel_path: Path, category: str) -> list[dict[str, Any]]:
    """Return products matching a category (case-insensitive partial match)."""
    products = _read_sheet(excel_path)
    cat_clean = category.strip().lower()
    return [
        p for p in products
        if cat_clean in str(p.get("category", "")).strip().lower()
    ]


def get_product_categories(excel_path: Path) -> list[str]:
    """Return a sorted list of unique product categories."""
    products = _read_sheet(excel_path)
    cats = set()
    for p in products:
        cat = str(p.get("category", "")).strip()
        if cat:
            cats.add(cat)
    return sorted(cats)


# ── Dealer helpers ───────────────────────────────────────────────────────────

def get_all_dealers(excel_path: Path) -> list[dict[str, Any]]:
    return _read_sheet(excel_path)


def get_dealers_by_state(excel_path: Path, state: str) -> list[dict[str, Any]]:
    """Return dealers in a given state (case-insensitive)."""
    dealers = _read_sheet(excel_path)
    state_clean = state.strip().lower()
    return [
        d for d in dealers
        if state_clean in str(d.get("state", "")).strip().lower()
    ]


def get_dealers_by_state_and_city(
    excel_path: Path, state: str, city: str
) -> list[dict[str, Any]]:
    """Return dealers matching state AND city (case-insensitive)."""
    dealers = _read_sheet(excel_path)
    state_clean = state.strip().lower()
    city_clean = city.strip().lower()
    return [
        d for d in dealers
        if state_clean in str(d.get("state", "")).strip().lower()
        and city_clean in str(d.get("city", "")).strip().lower()
    ]


def get_dealer_states(excel_path: Path) -> list[str]:
    """Return sorted unique states from dealer list."""
    dealers = _read_sheet(excel_path)
    states = set()
    for d in dealers:
        s = str(d.get("state", "")).strip()
        if s:
            states.add(s)
    return sorted(states)


def get_dealer_cities_in_state(excel_path: Path, state: str) -> list[str]:
    """Return sorted unique cities within a state."""
    dealers = get_dealers_by_state(excel_path, state)
    cities = set()
    for d in dealers:
        c = str(d.get("city", "")).strip()
        if c:
            cities.add(c)
    return sorted(cities)
