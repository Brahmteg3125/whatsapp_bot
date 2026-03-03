"""
Payment handler – Razorpay payment link generation and webhook processing.

Generates short-lived payment links via Razorpay API.  When Razorpay sends
a webhook on successful payment, we update the order in Excel and notify
the customer + admin.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET, ORDERS_EXCEL_PATH
from app.excel.writer import update_payment_status

logger = logging.getLogger(__name__)

RAZORPAY_API_BASE = "https://api.razorpay.com/v1"


async def create_payment_link(
    amount: float,
    order_no: str,
    customer_name: str,
    customer_phone: str,
    description: str = "",
) -> str | None:
    """
    Create a Razorpay payment link and return the short URL.
    Returns None if Razorpay is not configured or the request fails.
    """
    if (
        not RAZORPAY_KEY_ID
        or RAZORPAY_KEY_ID.startswith("your_")
        or not RAZORPAY_KEY_SECRET
        or RAZORPAY_KEY_SECRET.startswith("your_")
    ):
        logger.warning("Razorpay not configured – cannot create payment link")
        return None

    # Razorpay expects amount in paise (1 INR = 100 paise)
    amount_paise = int(amount * 100)

    # Normalize phone: strip leading +91 or 91, keep last 10 digits
    phone_clean = customer_phone[-10:] if len(customer_phone) >= 10 else customer_phone

    payload: dict[str, Any] = {
        "amount": amount_paise,
        "currency": "INR",
        "description": description or f"Order {order_no}",
        "customer": {
            "name": customer_name,
            "contact": f"+91{phone_clean}",
        },
        "notify": {"sms": True, "email": False, "whatsapp": False},
        "reminder_enable": True,
        "notes": {"order_no": order_no},
        "callback_url": "",
        "callback_method": "get",
        "expire_by": _expire_timestamp(),
    }

    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{RAZORPAY_API_BASE}/payment_links",
                json=payload,
                auth=(RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET),
            )
            resp.raise_for_status()
            data = resp.json()
            short_url = data.get("short_url", "")
            logger.info("Razorpay link created for %s: %s", order_no, short_url)
            return short_url
    except httpx.HTTPStatusError as exc:
        logger.error(
            "Razorpay API error %s: %s", exc.response.status_code, exc.response.text
        )
        return None
    except httpx.RequestError as exc:
        logger.error("Razorpay request failed: %s", exc)
        return None


def _expire_timestamp() -> int:
    """Return a Unix timestamp 30 minutes from now."""
    import time
    return int(time.time()) + 30 * 60


async def handle_razorpay_webhook(payload: dict[str, Any]) -> bool:
    """
    Process a Razorpay webhook event.

    Called from the main FastAPI app when Razorpay POSTs to /razorpay-webhook.
    Returns True if the event was handled successfully.
    """
    event = payload.get("event", "")

    if event == "payment_link.paid":
        return await _handle_payment_link_paid(payload)

    logger.info("Ignoring Razorpay event: %s", event)
    return False


async def _handle_payment_link_paid(payload: dict[str, Any]) -> bool:
    """Handle a successful payment link payment."""
    try:
        pl = payload.get("payload", {}).get("payment_link", {}).get("entity", {})
        notes = pl.get("notes", {})
        order_no = notes.get("order_no", "")

        payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
        razorpay_payment_id = payment.get("id", "")

        if not order_no:
            logger.warning("Razorpay webhook: no order_no in notes")
            return False

        # Update Excel
        updated = update_payment_status(
            ORDERS_EXCEL_PATH, order_no, "Paid", razorpay_payment_id
        )

        if updated:
            logger.info("Payment confirmed for %s (Razorpay ID: %s)", order_no, razorpay_payment_id)

            # Notify customer
            from app.excel.reader import get_order_by_number
            order = get_order_by_number(ORDERS_EXCEL_PATH, order_no)
            if order:
                phone = str(order.get("phone", ""))
                if phone:
                    from app import whatsapp
                    await whatsapp.send_text(
                        phone,
                        f"✅ *Payment Received!*\n\n"
                        f"📦 Order No: *{order_no}*\n"
                        f"💰 Amount: ₹{order.get('amount', 'N/A')}\n"
                        f"🆔 Payment ID: {razorpay_payment_id}\n\n"
                        f"Your order is now being processed. "
                        f"You can track it anytime by sending the order number.\n\n"
                        f"Thank you for your purchase! 🌿",
                    )

                    # Notify admin
                    from app.handlers.notifications import notify_payment_received
                    await notify_payment_received(order, razorpay_payment_id)

            return True
        else:
            logger.warning("Could not update order %s – not found in Excel", order_no)
            return False

    except Exception:
        logger.exception("Error processing Razorpay webhook")
        return False
