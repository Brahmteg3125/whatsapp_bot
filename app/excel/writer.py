"""
Thread-safe Excel writing utilities.

Uses filelock so concurrent webhook requests don't corrupt the workbook.
If the target file doesn't exist it is created with the correct headers.
"""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from filelock import FileLock
from openpyxl import Workbook, load_workbook

logger = logging.getLogger(__name__)

_LOCK_TIMEOUT = 10

# ── Header definitions ───────────────────────────────────────────────────────

ORDERS_HEADERS = [
    "Order No",
    "Customer Name",
    "Phone",
    "Model No",
    "Product Name",
    "Qty",
    "Unit Price",
    "Amount",
    "Payment Mode",
    "Payment Status",
    "Order Status",
    "Razorpay Link",
    "Razorpay Payment ID",
    "Date",
    "Last Updated",
]

PRODUCTS_HEADERS = [
    "Model No",
    "Product Name",
    "Category",
    "Price",
    "Stock",
    "Description",
]

DEALERS_HEADERS = [
    "Dealer Name",
    "State",
    "City",
    "Address",
    "Phone",
    "Google Maps Link",
]


def _lock_path(excel_path: Path) -> Path:
    return excel_path.with_suffix(".xlsx.lock")


def _ensure_workbook(excel_path: Path, headers: list[str]) -> None:
    """Create the workbook with headers if it doesn't exist."""
    if excel_path.exists():
        return
    excel_path.parent.mkdir(parents=True, exist_ok=True)
    wb = Workbook()
    ws = wb.active
    ws.append(headers)
    wb.save(excel_path)
    wb.close()
    logger.info("Created new workbook: %s", excel_path)


# ── Generic append ───────────────────────────────────────────────────────────

def _append_row(excel_path: Path, headers: list[str], row_data: dict[str, Any]) -> None:
    """Append a single row to the sheet.  Keys in row_data should match headers (case-insensitive)."""
    _ensure_workbook(excel_path, headers)
    lock = FileLock(_lock_path(excel_path), timeout=_LOCK_TIMEOUT)
    with lock:
        wb = load_workbook(excel_path)
        ws = wb.active
        row = []
        header_lower = [h.lower() for h in headers]
        data_lower = {k.lower(): v for k, v in row_data.items()}
        for h in header_lower:
            row.append(data_lower.get(h, ""))
        ws.append(row)
        wb.save(excel_path)
        wb.close()
    logger.info("Appended row to %s: %s", excel_path.name, row_data.get("order no", row_data))


def _update_row(
    excel_path: Path,
    headers: list[str],
    match_col: str,
    match_val: str,
    updates: dict[str, Any],
) -> bool:
    """
    Update the first row where ``match_col == match_val`` (case-insensitive).
    Returns True if a row was updated, False otherwise.
    """
    if not excel_path.exists():
        return False

    lock = FileLock(_lock_path(excel_path), timeout=_LOCK_TIMEOUT)
    match_val_clean = str(match_val).strip().upper()

    with lock:
        wb = load_workbook(excel_path)
        ws = wb.active

        # Build header index
        header_row = [str(c.value).strip().lower() if c.value else "" for c in ws[1]]
        match_col_lower = match_col.strip().lower()
        if match_col_lower not in header_row:
            wb.close()
            return False
        col_idx = header_row.index(match_col_lower)

        updated = False
        for row in ws.iter_rows(min_row=2):
            cell_val = str(row[col_idx].value).strip().upper() if row[col_idx].value else ""
            if cell_val == match_val_clean:
                updates_lower = {k.lower(): v for k, v in updates.items()}
                for key, value in updates_lower.items():
                    if key in header_row:
                        idx = header_row.index(key)
                        row[idx].value = value
                updated = True
                break

        if updated:
            wb.save(excel_path)
        wb.close()

    if updated:
        logger.info("Updated row in %s where %s=%s", excel_path.name, match_col, match_val)
    return updated


# ── Order-specific helpers ───────────────────────────────────────────────────

def generate_order_number(excel_path: Path) -> str:
    """Generate the next order number like ORD-00001."""
    _ensure_workbook(excel_path, ORDERS_HEADERS)
    lock = FileLock(_lock_path(excel_path), timeout=_LOCK_TIMEOUT)
    with lock:
        wb = load_workbook(excel_path, read_only=True)
        ws = wb.active
        max_row = ws.max_row or 1
        wb.close()
    next_num = max(max_row, 1)  # row 1 is header, so row count = order count + 1
    return f"ORD-{next_num:05d}"


def create_order(
    excel_path: Path,
    order_no: str,
    customer_name: str,
    phone: str,
    model_no: str,
    product_name: str,
    qty: int,
    unit_price: float,
    payment_mode: str,
    razorpay_link: str = "",
) -> dict[str, Any]:
    """Create a new order row and return the order data dict."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    amount = round(qty * unit_price, 2)
    order_data = {
        "order no": order_no,
        "customer name": customer_name,
        "phone": phone,
        "model no": model_no,
        "product name": product_name,
        "qty": qty,
        "unit price": unit_price,
        "amount": amount,
        "payment mode": payment_mode,
        "payment status": "Pending" if payment_mode != "COD" else "COD",
        "order status": "Received",
        "razorpay link": razorpay_link,
        "razorpay payment id": "",
        "date": now,
        "last updated": now,
    }
    _append_row(excel_path, ORDERS_HEADERS, order_data)
    return order_data


def update_order_status(excel_path: Path, order_no: str, status: str) -> bool:
    """Update the order status and last-updated timestamp."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return _update_row(
        excel_path, ORDERS_HEADERS, "order no", order_no,
        {"order status": status, "last updated": now},
    )


def update_payment_status(
    excel_path: Path, order_no: str, payment_status: str, razorpay_payment_id: str = ""
) -> bool:
    """Update payment status (and optionally Razorpay payment ID)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    updates: dict[str, Any] = {"payment status": payment_status, "last updated": now}
    if razorpay_payment_id:
        updates["razorpay payment id"] = razorpay_payment_id
    return _update_row(excel_path, ORDERS_HEADERS, "order no", order_no, updates)


# ── Bootstrap sample data ───────────────────────────────────────────────────

def ensure_sample_data(
    orders_path: Path, products_path: Path, dealers_path: Path
) -> None:
    """Create workbooks with headers (and sample rows for products/dealers) if they don't exist."""
    _ensure_workbook(orders_path, ORDERS_HEADERS)

    if not products_path.exists():
        _ensure_workbook(products_path, PRODUCTS_HEADERS)
        sample_products = [
            {"model no": "GT-100", "product name": "Hand Pruner Pro", "category": "Pruning", "price": 450, "stock": 200, "description": "Ergonomic hand pruner for small branches up to 20mm"},
            {"model no": "GT-200", "product name": "Garden Shears Deluxe", "category": "Pruning", "price": 850, "stock": 150, "description": "Heavy-duty shears for hedges and thick branches"},
            {"model no": "GT-300", "product name": "Digging Spade Classic", "category": "Digging", "price": 650, "stock": 100, "description": "Stainless steel spade for all soil types"},
            {"model no": "GT-400", "product name": "Garden Rake Multi", "category": "Raking", "price": 550, "stock": 120, "description": "Adjustable rake for leaves and soil leveling"},
            {"model no": "GT-500", "product name": "Hedge Trimmer Electric", "category": "Trimming", "price": 3500, "stock": 50, "description": "500W electric hedge trimmer with 50cm blade"},
            {"model no": "GT-600", "product name": "Lawn Mower Push", "category": "Mowing", "price": 8500, "stock": 30, "description": "Manual push reel mower for lawns up to 500 sqft"},
            {"model no": "GT-700", "product name": "Sprinkler System Basic", "category": "Irrigation", "price": 1200, "stock": 80, "description": "360-degree rotating sprinkler for medium gardens"},
            {"model no": "GT-800", "product name": "Wheelbarrow Heavy Duty", "category": "Transport", "price": 4500, "stock": 40, "description": "100L capacity steel wheelbarrow with pneumatic tire"},
        ]
        for p in sample_products:
            _append_row(products_path, PRODUCTS_HEADERS, p)

    if not dealers_path.exists():
        _ensure_workbook(dealers_path, DEALERS_HEADERS)
        sample_dealers = [
            {"dealer name": "Green Garden Supplies", "state": "Maharashtra", "city": "Mumbai", "address": "Shop 12, Andheri East, Mumbai 400069", "phone": "+91-98765-00001", "google maps link": "https://maps.google.com/?q=19.1136,72.8697"},
            {"dealer name": "Agri Tools Hub", "state": "Maharashtra", "city": "Pune", "address": "45 MG Road, Pune 411001", "phone": "+91-98765-00002", "google maps link": "https://maps.google.com/?q=18.5204,73.8567"},
            {"dealer name": "Farm Fresh Equipment", "state": "Delhi", "city": "New Delhi", "address": "B-23 Nehru Place, New Delhi 110019", "phone": "+91-98765-00003", "google maps link": "https://maps.google.com/?q=28.5494,77.2517"},
            {"dealer name": "Southern Garden Center", "state": "Karnataka", "city": "Bangalore", "address": "78 MG Road, Bangalore 560001", "phone": "+91-98765-00004", "google maps link": "https://maps.google.com/?q=12.9716,77.5946"},
            {"dealer name": "Punjab Agri Mart", "state": "Punjab", "city": "Ludhiana", "address": "GT Road, Ludhiana 141001", "phone": "+91-98765-00005", "google maps link": "https://maps.google.com/?q=30.9010,75.8573"},
            {"dealer name": "Rajasthan Tools Center", "state": "Rajasthan", "city": "Jaipur", "address": "MI Road, Jaipur 302001", "phone": "+91-98765-00006", "google maps link": "https://maps.google.com/?q=26.9124,75.7873"},
        ]
        for d in sample_dealers:
            _append_row(dealers_path, DEALERS_HEADERS, d)

    logger.info("Sample data ensured for orders, products, dealers.")
