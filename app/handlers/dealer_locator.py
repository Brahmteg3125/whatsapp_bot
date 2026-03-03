"""
Dealer locator handler.

Flow:
1. User selects "Find Dealer" → bot shows list of states
2. User selects state → bot shows cities in that state
3. User selects city → bot shows dealer(s) with address, phone, maps link
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import DEALERS_EXCEL_PATH
from app.excel.reader import (
    get_dealer_states,
    get_dealer_cities_in_state,
    get_dealers_by_state_and_city,
    get_dealers_by_state,
)
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)


async def start_dealer_locator(session: UserSession) -> None:
    """Show list of available states."""
    states = get_dealer_states(DEALERS_EXCEL_PATH)

    if not states:
        await whatsapp.send_text(
            session.phone,
            "😔 Sorry, our dealer directory is not available right now.\n"
            "Please contact customer care for dealer information.\n\n"
            "Type *'menu'* to go back.",
        )
        session.reset()
        return

    session.set_flow(Flow.DEALER_AWAITING_STATE)

    # WhatsApp list supports max 10 rows per section, max 10 sections
    rows = []
    for state in states[:10]:
        rows.append({
            "id": f"dealer_state_{state.lower().replace(' ', '_')}",
            "title": state[:24],
            "description": f"Find dealers in {state}",
        })

    await whatsapp.send_list(
        to=session.phone,
        body="📍 *Find Nearest Dealer*\n\nPlease select your state:",
        button_text="Select State",
        sections=[{"title": "Available States", "rows": rows}],
        footer="Type 'menu' to go back",
    )

    # If more than 10 states, also send a text fallback
    if len(states) > 10:
        extra = ", ".join(states[10:])
        await whatsapp.send_text(
            session.phone,
            f"More states: {extra}\n\nYou can also type your state name directly.",
        )


async def handle_state_selection(session: UserSession, text: str) -> None:
    """Process state selection and show cities."""
    # Extract state name from list selection ID or plain text
    state = text.strip()
    if state.startswith("dealer_state_"):
        state = state.replace("dealer_state_", "").replace("_", " ").title()

    cities = get_dealer_cities_in_state(DEALERS_EXCEL_PATH, state)

    if not cities:
        # Maybe user typed a partial match – try finding dealers directly
        dealers = get_dealers_by_state(DEALERS_EXCEL_PATH, state)
        if dealers:
            # Show all dealers in this state directly
            await _show_dealers(session.phone, dealers, state)
            session.reset()
            return

        await whatsapp.send_text(
            session.phone,
            f"❌ No dealers found in *{state}*.\n\n"
            "Please check the state name and try again, or select from the list.\n"
            "Type *'menu'* to go back.",
        )
        return

    if len(cities) == 1:
        # Only one city – show dealers directly
        dealers = get_dealers_by_state_and_city(DEALERS_EXCEL_PATH, state, cities[0])
        await _show_dealers(session.phone, dealers, f"{cities[0]}, {state}")
        session.reset()
        return

    # Multiple cities – ask user to pick
    session.set_flow(Flow.DEALER_AWAITING_CITY, selected_state=state)

    rows = []
    for city in cities[:10]:
        rows.append({
            "id": f"dealer_city_{city.lower().replace(' ', '_')}",
            "title": city[:24],
            "description": f"Dealers in {city}",
        })

    await whatsapp.send_list(
        to=session.phone,
        body=f"📍 *Dealers in {state}*\n\nPlease select your city:",
        button_text="Select City",
        sections=[{"title": f"Cities in {state}", "rows": rows}],
        footer="Type 'menu' to go back",
    )


async def handle_city_selection(session: UserSession, text: str) -> None:
    """Process city selection and show dealers."""
    city = text.strip()
    if city.startswith("dealer_city_"):
        city = city.replace("dealer_city_", "").replace("_", " ").title()

    state = session.data.get("selected_state", "")
    dealers = get_dealers_by_state_and_city(DEALERS_EXCEL_PATH, state, city)

    if not dealers:
        await whatsapp.send_text(
            session.phone,
            f"❌ No dealers found in *{city}, {state}*.\n\n"
            "Please try another city or type *'menu'* to go back.",
        )
        return

    await _show_dealers(session.phone, dealers, f"{city}, {state}")
    session.reset()


async def _show_dealers(to: str, dealers: list[dict], location: str) -> None:
    """Format and send dealer information."""
    lines = [f"📍 *Dealers in {location}:*\n"]

    for i, d in enumerate(dealers, 1):
        name = d.get("dealer name", "N/A")
        address = d.get("address", "N/A")
        phone = d.get("phone", "N/A")
        maps_link = d.get("google maps link", "")

        lines.append(f"*{i}. {name}*")
        lines.append(f"   📫 {address}")
        lines.append(f"   📞 {phone}")
        if maps_link:
            lines.append(f"   🗺️ {maps_link}")
        lines.append("")

    lines.append("Type *'menu'* to return to the main menu.")
    await whatsapp.send_text(to, "\n".join(lines))
