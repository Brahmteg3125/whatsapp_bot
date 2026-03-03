"""
Main menu handler – greeting and top-level navigation.

Handles: initial greeting, "menu" / "hi" / "hello" keywords, and the
main menu button/list selections.
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import BUSINESS_NAME
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)

GREETING_KEYWORDS = {"hi", "hello", "hey", "menu", "start", "hola", "namaste", "help"}


def is_greeting(text: str) -> bool:
    """Check if the incoming text is a greeting or menu request."""
    return text.strip().lower() in GREETING_KEYWORDS


async def send_main_menu(to: str) -> None:
    """Send the main interactive menu to the user."""
    body = (
        f"Welcome to *{BUSINESS_NAME}*! 🌿\n\n"
        "How can we help you today? Please choose an option below:"
    )
    sections = [
        {
            "title": "Our Services",
            "rows": [
                {
                    "id": "menu_track_order",
                    "title": "📦 Track Order",
                    "description": "Check your order status",
                },
                {
                    "id": "menu_buy_products",
                    "title": "🛒 Buy Products",
                    "description": "Browse catalog & place order",
                },
                {
                    "id": "menu_help_choose",
                    "title": "🤖 Help Me Choose",
                    "description": "AI recommends the best product",
                },
                {
                    "id": "menu_troubleshoot",
                    "title": "🔧 Product Support",
                    "description": "Get help with a product issue",
                },
                {
                    "id": "menu_find_dealer",
                    "title": "📍 Find Dealer",
                    "description": "Locate nearest dealer",
                },
                {
                    "id": "menu_customer_care",
                    "title": "📞 Customer Care",
                    "description": "Talk to a real person",
                },
                {
                    "id": "menu_about_us",
                    "title": "ℹ️ About Us",
                    "description": "Company info & hours",
                },
            ],
        }
    ]
    await whatsapp.send_list(
        to=to,
        body=body,
        button_text="Choose Option",
        sections=sections,
        footer="Type 'menu' anytime to return here",
    )


async def handle_greeting(session: UserSession) -> None:
    """Handle a greeting message – send main menu and reset state."""
    session.reset()
    session.set_flow(Flow.MAIN_MENU)
    await send_main_menu(session.phone)
