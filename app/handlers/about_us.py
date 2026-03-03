"""
About Us handler – sends company information.
"""

from __future__ import annotations

from app import whatsapp
from app.config import (
    BUSINESS_NAME,
    BUSINESS_ADDRESS,
    BUSINESS_PHONE,
    BUSINESS_EMAIL,
    BUSINESS_WEBSITE,
    BUSINESS_HOURS,
)
from app.state import UserSession


async def send_about_us(session: UserSession) -> None:
    """Send company information to the user."""
    lines = [
        f"ℹ️ *About {BUSINESS_NAME}*\n",
    ]

    if BUSINESS_ADDRESS:
        lines.append(f"📫 *Address:* {BUSINESS_ADDRESS}")
    if BUSINESS_PHONE:
        lines.append(f"📞 *Phone:* {BUSINESS_PHONE}")
    if BUSINESS_EMAIL:
        lines.append(f"📧 *Email:* {BUSINESS_EMAIL}")
    if BUSINESS_WEBSITE:
        lines.append(f"🌐 *Website:* {BUSINESS_WEBSITE}")
    if BUSINESS_HOURS:
        lines.append(f"🕐 *Working Hours:* {BUSINESS_HOURS}")

    lines.append(
        "\nWe are a leading manufacturer of high-quality garden tools, "
        "serving customers and distributors across India.\n\n"
        "Type *'menu'* to return to the main menu."
    )

    await whatsapp.send_text(session.phone, "\n".join(lines))
    session.reset()
