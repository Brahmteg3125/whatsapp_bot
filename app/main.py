"""
FastAPI application – WhatsApp webhook receiver and message router.

Endpoints:
  GET  /webhook          – Meta webhook verification (challenge-response)
  POST /webhook          – Incoming WhatsApp messages
  POST /razorpay-webhook – Razorpay payment notifications
  GET  /health           – Health check

The router inspects the user's current conversation state and dispatches
to the appropriate handler.  Unknown / unhandled messages get a friendly
fallback.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from contextlib import asynccontextmanager
from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI, Query, Request, Response

from app import whatsapp
from app.ai.kimi_client import close_client as close_kimi_client
from app.config import (
    ADMIN_PHONE_NUMBER,
    CUSTOMER_CARE_PHONES,
    DEALERS_EXCEL_PATH,
    HOST,
    ORDERS_EXCEL_PATH,
    PORT,
    PRODUCTS_EXCEL_PATH,
    RAZORPAY_KEY_SECRET,
    WHATSAPP_VERIFY_TOKEN,
)
from app.excel.writer import ensure_sample_data
from app.handlers import (
    about_us,
    buy_flow,
    dealer_locator,
    live_agent,
    menu,
    notifications,
    order_track,
    product_advisor,
    troubleshoot,
)
from app.handlers.payment import handle_razorpay_webhook
from app.state import (
    Flow,
    UserSession,
    cleanup_expired_sessions,
    get_session,
    is_duplicate_message,
    is_in_live_agent,
)

# ── Logging ──────────────────────────────────────────────────────────────────

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger(__name__)

# ── Scheduler ────────────────────────────────────────────────────────────────

scheduler = AsyncIOScheduler(timezone="Asia/Kolkata")


# ── App lifecycle ────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown logic."""
    # Startup
    logger.info("Starting WhatsApp Bot server …")
    ensure_sample_data(ORDERS_EXCEL_PATH, PRODUCTS_EXCEL_PATH, DEALERS_EXCEL_PATH)

    # Schedule daily summary at 8 PM IST
    scheduler.add_job(
        notifications.send_daily_summary,
        "cron",
        hour=20,
        minute=0,
        id="daily_summary",
        replace_existing=True,
    )
    # Schedule session cleanup every 15 minutes
    scheduler.add_job(
        cleanup_expired_sessions,
        "interval",
        minutes=15,
        id="session_cleanup",
        replace_existing=True,
    )
    scheduler.start()
    logger.info("Scheduler started – daily summary at 8 PM IST")

    yield

    # Shutdown
    scheduler.shutdown(wait=False)
    await whatsapp.close_client()
    await close_kimi_client()
    logger.info("Server shut down cleanly.")


app = FastAPI(title="WhatsApp Garden Tools Bot", lifespan=lifespan)


# ── Health check ─────────────────────────────────────────────────────────────

@app.get("/health")
async def health():
    return {"status": "ok"}


# ── WhatsApp Webhook Verification ────────────────────────────────────────────

@app.get("/webhook")
async def verify_webhook(
    hub_mode: str = Query(None, alias="hub.mode"),
    hub_verify_token: str = Query(None, alias="hub.verify_token"),
    hub_challenge: str = Query(None, alias="hub.challenge"),
):
    """Meta sends a GET to verify the webhook URL."""
    if hub_mode == "subscribe" and hub_verify_token == WHATSAPP_VERIFY_TOKEN:
        logger.info("Webhook verified successfully")
        return Response(content=hub_challenge, media_type="text/plain")
    logger.warning("Webhook verification failed – token mismatch")
    return Response(content="Forbidden", status_code=403)


# ── WhatsApp Incoming Messages ───────────────────────────────────────────────

@app.post("/webhook")
async def receive_webhook(request: Request):
    """Process incoming WhatsApp messages."""
    try:
        body = await request.json()
    except Exception:
        return {"status": "error", "message": "Invalid JSON"}

    # Extract message data from the webhook payload
    messages = _extract_messages(body)

    for msg_data in messages:
        try:
            await _process_message(msg_data)
        except Exception:
            logger.exception("Error processing message: %s", msg_data)

    return {"status": "ok"}


# ── Razorpay Webhook ─────────────────────────────────────────────────────────

@app.post("/razorpay-webhook")
async def razorpay_webhook(request: Request):
    """Process Razorpay payment notifications."""
    try:
        body_bytes = await request.body()
        body = json.loads(body_bytes)
    except Exception:
        return {"status": "error"}

    # Verify signature if secret is configured
    if RAZORPAY_KEY_SECRET and not RAZORPAY_KEY_SECRET.startswith("your_"):
        signature = request.headers.get("X-Razorpay-Signature", "")
        expected = hmac.new(
            RAZORPAY_KEY_SECRET.encode(),
            body_bytes,
            hashlib.sha256,
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            logger.warning("Razorpay webhook signature mismatch")
            return Response(content="Unauthorized", status_code=401)

    await handle_razorpay_webhook(body)
    return {"status": "ok"}


# ── Message extraction ───────────────────────────────────────────────────────

def _extract_messages(body: dict) -> list[dict[str, Any]]:
    """
    Extract message data from the Meta webhook payload.

    Returns a list of dicts with keys:
      phone, message_id, type, text, button_id, list_id
    """
    results = []
    try:
        for entry in body.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages = value.get("messages", [])
                contacts = value.get("contacts", [])

                for msg in messages:
                    phone = msg.get("from", "")
                    message_id = msg.get("id", "")
                    msg_type = msg.get("type", "")

                    data: dict[str, Any] = {
                        "phone": phone,
                        "message_id": message_id,
                        "type": msg_type,
                        "text": "",
                        "button_id": "",
                        "list_id": "",
                        "contact_name": "",
                    }

                    # Extract contact name
                    if contacts:
                        profile = contacts[0].get("profile", {})
                        data["contact_name"] = profile.get("name", "")

                    # Extract content based on type
                    if msg_type == "text":
                        data["text"] = msg.get("text", {}).get("body", "")

                    elif msg_type == "interactive":
                        interactive = msg.get("interactive", {})
                        itype = interactive.get("type", "")
                        if itype == "button_reply":
                            reply = interactive.get("button_reply", {})
                            data["button_id"] = reply.get("id", "")
                            data["text"] = reply.get("title", "")
                        elif itype == "list_reply":
                            reply = interactive.get("list_reply", {})
                            data["list_id"] = reply.get("id", "")
                            data["text"] = reply.get("title", "")

                    elif msg_type == "button":
                        data["text"] = msg.get("button", {}).get("text", "")

                    results.append(data)
    except Exception:
        logger.exception("Error extracting messages from webhook payload")

    return results


# ── Message processing / routing ─────────────────────────────────────────────

async def _process_message(msg: dict[str, Any]) -> None:
    """Route an incoming message to the correct handler based on session state."""
    phone = msg.get("phone", "")
    message_id = msg.get("message_id", "")
    text = msg.get("text", "").strip()
    button_id = msg.get("button_id", "")
    list_id = msg.get("list_id", "")

    if not phone:
        return

    # Deduplicate
    if message_id and is_duplicate_message(message_id):
        logger.debug("Duplicate message %s – skipping", message_id)
        return

    # Mark as read
    if message_id:
        try:
            await whatsapp.mark_as_read(message_id)
        except Exception:
            pass  # Non-critical

    # Determine the effective input (button/list ID takes priority)
    effective_input = button_id or list_id or text
    if not effective_input:
        return

    logger.info("Message from %s: %s (button=%s, list=%s)", phone, text, button_id, list_id)

    # ── Check if this is an admin/agent command ──────────────────────────
    all_agent_phones = set(CUSTOMER_CARE_PHONES)
    if ADMIN_PHONE_NUMBER:
        all_agent_phones.add(ADMIN_PHONE_NUMBER)

    if phone in all_agent_phones:
        handled = await live_agent.handle_agent_close_command(phone, effective_input)
        if handled:
            return

    # ── Check if user is in live agent mode ──────────────────────────────
    if is_in_live_agent(phone):
        session = get_session(phone)
        await live_agent.handle_live_agent_message(session, effective_input)
        return

    # ── Global commands (work from any state) ────────────────────────────
    if effective_input.lower() in ("menu", "hi", "hello", "hey", "start", "help", "namaste", "hola"):
        session = get_session(phone)
        await menu.handle_greeting(session)
        return

    # ── Get session and route by state ───────────────────────────────────
    session = get_session(phone)

    # ── Menu selections (button/list from main menu) ─────────────────────
    menu_id = button_id or list_id
    if menu_id:
        await _handle_menu_selection(session, menu_id)
        return

    # ── Flow-specific routing ────────────────────────────────────────────
    flow = session.flow

    # Order tracking
    if flow == Flow.ORDER_TRACK_AWAITING_NUMBER:
        await order_track.handle_order_number(session, effective_input)
        return

    # Buy flow
    if flow == Flow.BUY_AWAITING_MODEL:
        await buy_flow.handle_model_input(session, effective_input)
        return
    if flow == Flow.BUY_AWAITING_QTY:
        await buy_flow.handle_quantity_input(session, effective_input)
        return
    if flow == Flow.BUY_AWAITING_NAME:
        await buy_flow.handle_name_input(session, effective_input)
        return

    # Dealer locator
    if flow == Flow.DEALER_AWAITING_STATE:
        await dealer_locator.handle_state_selection(session, effective_input)
        return
    if flow == Flow.DEALER_AWAITING_CITY:
        await dealer_locator.handle_city_selection(session, effective_input)
        return

    # AI Product Advisor
    if flow == Flow.ADVISOR_AWAITING_WORK_TYPE:
        await product_advisor.handle_work_type(session, effective_input)
        return
    if flow == Flow.ADVISOR_AWAITING_GARDEN_SIZE:
        await product_advisor.handle_garden_size(session, effective_input)
        return
    if flow == Flow.ADVISOR_AWAITING_BUDGET:
        await product_advisor.handle_budget(session, effective_input)
        return

    # Buy flow – confirmation & payment (user typed text instead of clicking button)
    if flow == Flow.BUY_CONFIRM:
        lower = effective_input.lower()
        if lower in ("yes", "confirm", "ok", "y"):
            await buy_flow.handle_order_confirmation(session, confirmed=True)
        elif lower in ("no", "cancel", "n"):
            await buy_flow.handle_order_confirmation(session, confirmed=False)
        else:
            await whatsapp.send_text(
                session.phone,
                "Please tap *✅ Confirm Order* or *❌ Cancel* above,\n"
                "or type *yes* / *no*.",
            )
        return
    if flow == Flow.BUY_AWAITING_PAYMENT_CHOICE:
        lower = effective_input.lower()
        if lower in ("online", "upi", "pay", "razorpay", "card"):
            await buy_flow.handle_payment_choice(session, "pay_online")
        elif lower in ("cod", "cash", "cash on delivery", "delivery"):
            await buy_flow.handle_payment_choice(session, "pay_cod")
        else:
            await whatsapp.send_text(
                session.phone,
                "Please tap a payment button above,\n"
                "or type *online* / *cod*.",
            )
        return

    # Troubleshooting
    if flow == Flow.TROUBLESHOOT_AWAITING_MODEL:
        await troubleshoot.handle_model_input(session, effective_input)
        return
    if flow in (Flow.TROUBLESHOOT_AWAITING_PROBLEM, Flow.TROUBLESHOOT_CONVERSATION):
        await troubleshoot.handle_followup(session, effective_input)
        return

    # ── No active flow – treat as first-time / unrecognized ──────────────
    await _handle_unrecognized(session, effective_input)


async def _handle_menu_selection(session: UserSession, selection_id: str) -> None:
    """Route a main menu selection to the appropriate handler."""
    # Map menu IDs to handlers
    if selection_id == "menu_track_order" or selection_id == "track_another":
        await order_track.start_order_tracking(session)

    elif selection_id == "menu_buy_products":
        await buy_flow.start_buy_flow(session)

    elif selection_id == "menu_help_choose" or selection_id == "advisor_retry":
        await product_advisor.start_product_advisor(session)

    elif selection_id == "menu_troubleshoot":
        await troubleshoot.start_troubleshoot(session)

    elif selection_id == "menu_find_dealer":
        await dealer_locator.start_dealer_locator(session)

    elif selection_id == "menu_customer_care":
        await live_agent.start_live_agent(session)

    elif selection_id == "menu_about_us":
        await about_us.send_about_us(session)

    elif selection_id == "back_to_menu":
        await menu.handle_greeting(session)

    # Buy flow confirmations
    elif selection_id == "buy_confirm_yes":
        await buy_flow.handle_order_confirmation(session, confirmed=True)

    elif selection_id == "buy_confirm_no":
        await buy_flow.handle_order_confirmation(session, confirmed=False)

    # Payment choices
    elif selection_id == "pay_online":
        await buy_flow.handle_payment_choice(session, "pay_online")

    elif selection_id == "pay_cod":
        await buy_flow.handle_payment_choice(session, "pay_cod")

    # Troubleshoot follow-up
    elif selection_id == "troubleshoot_followup":
        session.set_flow(Flow.TROUBLESHOOT_CONVERSATION)
        await whatsapp.send_text(
            session.phone,
            "Please describe your follow-up question:",
        )

    else:
        logger.warning("Unknown menu selection: %s", selection_id)
        await menu.handle_greeting(session)


async def _handle_unrecognized(session: UserSession, text: str) -> None:
    """Handle messages that don't match any flow or command."""
    # If this is the user's first message ever, send the menu
    if session.message_count <= 2:
        await menu.handle_greeting(session)
        return

    await whatsapp.send_text(
        session.phone,
        "🤔 I didn't understand that.\n\n"
        "Type *'menu'* to see all available options.",
    )


# ── Run with uvicorn ─────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=HOST, port=PORT, reload=True)
