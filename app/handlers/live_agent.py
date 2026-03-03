"""
Live agent handoff handler.

Flow:
1. User selects "Customer Care" → bot notifies all configured agents
2. Bot sets user session to LIVE_AGENT_ACTIVE → stops auto-replying
3. Agent messages the customer directly via WhatsApp
4. When done, agent (or admin) sends a special command to release the session
5. Bot resumes normal operation for that user

Edge cases handled:
- No agents configured → fallback to business phone
- Agent notification failure → still inform user
- Session timeout → auto-release after CONVERSATION_TIMEOUT_SECONDS
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import CUSTOMER_CARE_PHONES, BUSINESS_PHONE, ADMIN_PHONE_NUMBER
from app.state import UserSession, Flow, set_live_agent

logger = logging.getLogger(__name__)

# Admin commands to end a live agent session (sent by agent, not customer)
END_AGENT_KEYWORDS = {"#close", "#end", "#done", "#resolve", "/close", "/end"}


async def start_live_agent(session: UserSession) -> None:
    """Initiate live agent handoff."""
    agent_phones = CUSTOMER_CARE_PHONES or (
        [ADMIN_PHONE_NUMBER] if ADMIN_PHONE_NUMBER else []
    )

    if not agent_phones:
        # No agents configured – give business phone as fallback
        fallback = BUSINESS_PHONE or "our support team"
        await whatsapp.send_text(
            session.phone,
            f"📞 *Customer Care*\n\n"
            f"Please contact us directly at:\n"
            f"📱 {fallback}\n\n"
            f"Our team will be happy to help you.\n"
            f"Type *'menu'* to go back.",
        )
        session.reset()
        return

    # Set user to live agent mode
    set_live_agent(session.phone, True)

    # Notify all agents
    notification_sent = False
    for agent_phone in agent_phones:
        try:
            await whatsapp.send_text(
                agent_phone,
                f"🔔 *New Customer Care Request*\n\n"
                f"📱 Customer: +{session.phone}\n"
                f"⏰ Please reach out to them on WhatsApp.\n\n"
                f"Send *#close {session.phone}* when the conversation is resolved.",
            )
            notification_sent = True
        except Exception:
            logger.exception("Failed to notify agent %s", agent_phone)

    if notification_sent:
        await whatsapp.send_text(
            session.phone,
            "📞 *Connecting to Customer Care*\n\n"
            "Our support team has been notified and will contact you shortly.\n"
            "Please wait – a real person will message you.\n\n"
            "💡 _You can type *'menu'* anytime to return to the bot._",
        )
    else:
        # All notifications failed
        fallback = BUSINESS_PHONE or "our support team"
        await whatsapp.send_text(
            session.phone,
            f"⚠️ We couldn't reach our support team right now.\n\n"
            f"Please try calling us directly at:\n"
            f"📱 {fallback}\n\n"
            f"Type *'menu'* to go back.",
        )
        set_live_agent(session.phone, False)


async def handle_agent_close_command(admin_phone: str, text: str) -> bool:
    """
    Check if an admin/agent is sending a close command for a customer session.

    Expected format: #close 919876543210
    Returns True if the command was handled.
    """
    text_lower = text.strip().lower()

    for keyword in END_AGENT_KEYWORDS:
        if text_lower.startswith(keyword):
            # Extract customer phone from the command
            parts = text.strip().split()
            if len(parts) >= 2:
                customer_phone = parts[1].strip()
                await end_live_agent(customer_phone, admin_phone)
                return True
            else:
                # No phone specified – inform agent
                await whatsapp.send_text(
                    admin_phone,
                    "⚠️ Please specify the customer phone number.\n"
                    "Format: *#close 919876543210*",
                )
                return True

    return False


async def end_live_agent(customer_phone: str, closed_by: str = "") -> None:
    """End a live agent session and resume bot for the customer."""
    set_live_agent(customer_phone, False)

    await whatsapp.send_text(
        customer_phone,
        "✅ Your customer care session has ended.\n\n"
        "Thank you for contacting us! If you need further help, "
        "type *'menu'* to return to the main menu. 🌿",
    )

    if closed_by:
        await whatsapp.send_text(
            closed_by,
            f"✅ Session closed for +{customer_phone}.\n"
            "The bot has resumed for this customer.",
        )

    logger.info("Live agent session ended for %s (closed by %s)", customer_phone, closed_by)


async def handle_live_agent_message(session: UserSession, text: str) -> None:
    """
    Handle messages from a user who is in live agent mode.
    The bot mostly stays silent, but responds to 'menu' to exit.
    """
    if text.strip().lower() == "menu":
        set_live_agent(session.phone, False)
        from app.handlers.menu import send_main_menu
        await send_main_menu(session.phone)
        return

    # Bot stays silent – the agent handles the conversation
    # But if user has been waiting too long, offer an exit
    # (The session timeout in state.py handles auto-expiry)
    pass
