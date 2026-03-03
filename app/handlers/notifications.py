"""
Notification handlers – admin alerts and scheduled reports.

Features:
- New order alert → instant WhatsApp to admin
- Payment received alert → instant WhatsApp to admin
- Daily summary → scheduled at 8 PM IST with day's stats
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from app import whatsapp
from app.config import ADMIN_PHONE_NUMBER, ORDERS_EXCEL_PATH, BUSINESS_NAME
from app.excel.reader import get_all_orders

logger = logging.getLogger(__name__)


async def notify_new_order(order_data: dict[str, Any]) -> None:
    """Send instant notification to admin about a new order."""
    if not ADMIN_PHONE_NUMBER or ADMIN_PHONE_NUMBER.startswith("your_"):
        logger.warning("Admin phone not configured – skipping new order notification")
        return

    order_no = order_data.get("order no", "N/A")
    name = order_data.get("customer name", "N/A")
    phone = order_data.get("phone", "N/A")
    product = order_data.get("product name", "N/A")
    model = order_data.get("model no", "N/A")
    qty = order_data.get("qty", "N/A")
    amount = order_data.get("amount", "N/A")
    payment = order_data.get("payment mode", "N/A")

    msg = (
        f"🔔 *New Order Received!*\n\n"
        f"📦 *{order_no}*\n"
        f"👤 {name} (+{phone})\n"
        f"🏷️ {product} ({model}) × {qty}\n"
        f"💰 ₹{amount} – {payment}\n"
        f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}"
    )

    try:
        await whatsapp.send_text(ADMIN_PHONE_NUMBER, msg)
    except Exception:
        logger.exception("Failed to send new order notification to admin")


async def notify_payment_received(order: dict[str, Any], payment_id: str) -> None:
    """Send instant notification to admin about a successful payment."""
    if not ADMIN_PHONE_NUMBER or ADMIN_PHONE_NUMBER.startswith("your_"):
        return

    order_no = order.get("order no", "N/A")
    name = order.get("customer name", "N/A")
    amount = order.get("amount", "N/A")

    msg = (
        f"💰 *Payment Received!*\n\n"
        f"📦 Order: *{order_no}*\n"
        f"👤 {name}\n"
        f"💵 ₹{amount}\n"
        f"🆔 Razorpay ID: {payment_id}\n"
        f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}"
    )

    try:
        await whatsapp.send_text(ADMIN_PHONE_NUMBER, msg)
    except Exception:
        logger.exception("Failed to send payment notification to admin")


async def send_daily_summary() -> None:
    """
    Send a daily summary of orders to the admin.
    Called by the APScheduler job at 8 PM IST.
    """
    if not ADMIN_PHONE_NUMBER or ADMIN_PHONE_NUMBER.startswith("your_"):
        logger.warning("Admin phone not configured – skipping daily summary")
        return

    orders = get_all_orders(ORDERS_EXCEL_PATH)
    if not orders:
        await whatsapp.send_text(
            ADMIN_PHONE_NUMBER,
            f"📊 *{BUSINESS_NAME} – Daily Summary*\n\n"
            f"📅 {datetime.now().strftime('%d %b %Y')}\n\n"
            "No orders in the system yet.",
        )
        return

    today = datetime.now().strftime("%Y-%m-%d")

    # Filter today's orders
    today_orders = []
    for o in orders:
        date_str = str(o.get("date", ""))[:10]
        if date_str == today:
            today_orders.append(o)

    # Calculate stats
    total_orders = len(today_orders)
    total_amount = 0
    paid_count = 0
    pending_count = 0
    cod_count = 0

    for o in today_orders:
        try:
            total_amount += float(o.get("amount", 0) or 0)
        except (ValueError, TypeError):
            pass

        payment_status = str(o.get("payment status", "")).lower()
        if "paid" in payment_status:
            paid_count += 1
        elif "cod" in payment_status:
            cod_count += 1
        else:
            pending_count += 1

    # Overall stats
    all_pending = [
        o for o in orders
        if str(o.get("order status", "")).lower() in ("received", "processing")
    ]
    all_payment_pending = [
        o for o in orders
        if str(o.get("payment status", "")).lower() == "pending"
    ]

    msg = (
        f"📊 *{BUSINESS_NAME} – Daily Summary*\n"
        f"📅 {datetime.now().strftime('%d %b %Y, %I:%M %p')}\n"
        f"{'─' * 28}\n\n"
        f"*Today's Orders:* {total_orders}\n"
        f"💰 *Revenue:* ₹{total_amount:,.2f}\n"
        f"✅ Paid: {paid_count} | 🚚 COD: {cod_count} | ⏳ Pending: {pending_count}\n\n"
        f"{'─' * 28}\n"
        f"*Overall Pending:*\n"
        f"📦 Orders to process: {len(all_pending)}\n"
        f"💳 Payments pending: {len(all_payment_pending)}\n"
        f"📋 Total orders (all time): {len(orders)}\n"
    )

    try:
        await whatsapp.send_text(ADMIN_PHONE_NUMBER, msg)
        logger.info("Daily summary sent to admin")
    except Exception:
        logger.exception("Failed to send daily summary")
