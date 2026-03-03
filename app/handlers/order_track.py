"""
Order tracking handler.

Flow:
1. User selects "Track Order" from menu
2. Bot asks for order number
3. User sends order number
4. Bot looks up Excel and replies with status details
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import ORDERS_EXCEL_PATH
from app.excel.reader import get_order_by_number, get_orders_by_phone
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)


async def start_order_tracking(session: UserSession) -> None:
    """Prompt the user for their order number."""
    session.set_flow(Flow.ORDER_TRACK_AWAITING_NUMBER)
    await whatsapp.send_text(
        session.phone,
        "📦 *Order Tracking*\n\n"
        "Please enter your *Order Number* (e.g. ORD-00001).\n\n"
        "Or type *'my orders'* to see all your recent orders.\n"
        "Type *'menu'* to go back.",
    )


async def handle_order_number(session: UserSession, text: str) -> None:
    """Process the order number input and return status."""
    text_clean = text.strip()

    # Check if user wants to see all their orders
    if text_clean.lower() in ("my orders", "my order", "all orders", "all"):
        await _show_user_orders(session)
        return

    # Look up the specific order
    order = get_order_by_number(ORDERS_EXCEL_PATH, text_clean)

    if order is None:
        await whatsapp.send_text(
            session.phone,
            f"❌ No order found with number *{text_clean.upper()}*.\n\n"
            "Please check the order number and try again.\n"
            "Or type *'my orders'* to see all orders linked to your phone.\n"
            "Type *'menu'* to go back.",
        )
        return

    # Format and send order details
    msg = _format_order_details(order)
    await whatsapp.send_text(session.phone, msg)

    # Offer follow-up options
    await whatsapp.send_buttons(
        to=session.phone,
        body="What would you like to do next?",
        buttons=[
            {"id": "track_another", "title": "Track Another"},
            {"id": "back_to_menu", "title": "Main Menu"},
        ],
    )
    # Keep in tracking flow for "track another"
    session.set_flow(Flow.ORDER_TRACK_AWAITING_NUMBER)


async def _show_user_orders(session: UserSession) -> None:
    """Show all orders linked to the user's phone number."""
    orders = get_orders_by_phone(ORDERS_EXCEL_PATH, session.phone)

    if not orders:
        await whatsapp.send_text(
            session.phone,
            "No orders found linked to your phone number.\n\n"
            "If you have an order number, please enter it directly.\n"
            "Type *'menu'* to go back.",
        )
        return

    # Show last 10 orders (most recent first)
    recent = orders[-10:][::-1]
    lines = ["📦 *Your Recent Orders:*\n"]
    for o in recent:
        order_no = o.get("order no", "N/A")
        status = o.get("order status", "N/A")
        product = o.get("product name", "N/A")
        date = str(o.get("date", "N/A"))[:10]
        emoji = _status_emoji(str(status))
        lines.append(f"{emoji} *{order_no}* – {product}\n   Status: {status} | Date: {date}")

    lines.append("\nSend an order number for full details.")
    await whatsapp.send_text(session.phone, "\n".join(lines))


def _format_order_details(order: dict) -> str:
    """Format a single order into a readable WhatsApp message."""
    order_no = order.get("order no", "N/A")
    name = order.get("customer name", "N/A")
    product = order.get("product name", "N/A")
    model = order.get("model no", "N/A")
    qty = order.get("qty", "N/A")
    amount = order.get("amount", "N/A")
    payment_mode = order.get("payment mode", "N/A")
    payment_status = order.get("payment status", "N/A")
    order_status = order.get("order status", "N/A")
    date = str(order.get("date", "N/A"))[:10]
    updated = str(order.get("last updated", "N/A"))[:16]

    emoji = _status_emoji(str(order_status))

    return (
        f"📦 *Order Details – {order_no}*\n"
        f"{'─' * 28}\n"
        f"👤 *Customer:* {name}\n"
        f"🏷️ *Product:* {product} ({model})\n"
        f"📊 *Quantity:* {qty}\n"
        f"💰 *Amount:* ₹{amount}\n"
        f"💳 *Payment:* {payment_mode} – {payment_status}\n"
        f"{emoji} *Status:* {order_status}\n"
        f"📅 *Ordered:* {date}\n"
        f"🔄 *Last Updated:* {updated}\n"
    )


def _status_emoji(status: str) -> str:
    status_lower = status.lower()
    if "deliver" in status_lower or "complete" in status_lower:
        return "✅"
    elif "ship" in status_lower or "dispatch" in status_lower:
        return "🚚"
    elif "process" in status_lower:
        return "⏳"
    elif "cancel" in status_lower:
        return "❌"
    elif "receiv" in status_lower:
        return "📥"
    else:
        return "📋"
