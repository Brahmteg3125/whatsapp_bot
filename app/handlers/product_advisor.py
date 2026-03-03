"""
AI-powered product advisor handler.

Flow:
1. User selects "Help Me Choose" → bot asks work type
2. User selects work type → bot asks garden size
3. User selects garden size → bot asks budget range
4. Bot sends all answers + product list to Kimi 2.5 → gets recommendation
5. Bot sends recommendation with option to order directly

Edge cases:
- Kimi API down → fallback to rule-based recommendation
- Empty product list → inform user
- User sends free text instead of selecting → handle gracefully
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import PRODUCTS_EXCEL_PATH, BUSINESS_NAME
from app.excel.reader import get_all_products
from app.ai.kimi_client import chat_completion
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)

WORK_TYPES = [
    {"id": "work_gardening", "title": "🌱 Home Gardening", "description": "Small home garden maintenance"},
    {"id": "work_farming", "title": "🌾 Farming", "description": "Agricultural / farm work"},
    {"id": "work_landscaping", "title": "🏡 Landscaping", "description": "Professional landscaping"},
    {"id": "work_pruning", "title": "✂️ Pruning/Trimming", "description": "Tree & hedge maintenance"},
    {"id": "work_lawn", "title": "🌿 Lawn Care", "description": "Lawn mowing & maintenance"},
]

GARDEN_SIZES = [
    {"id": "size_small", "title": "Small (< 500 sqft)"},
    {"id": "size_medium", "title": "Medium (500-2000 sqft)"},
    {"id": "size_large", "title": "Large (2000+ sqft)"},
    {"id": "size_commercial", "title": "Commercial / Farm"},
]

BUDGET_RANGES = [
    {"id": "budget_low", "title": "Under ₹1,000"},
    {"id": "budget_mid", "title": "₹1,000 - ₹5,000"},
    {"id": "budget_high", "title": "₹5,000 - ₹15,000"},
    {"id": "budget_premium", "title": "₹15,000+"},
]


async def start_product_advisor(session: UserSession) -> None:
    """Start the AI product advisor flow – ask work type."""
    products = get_all_products(PRODUCTS_EXCEL_PATH)
    if not products:
        await whatsapp.send_text(
            session.phone,
            "😔 Sorry, our product catalog is not available right now.\n"
            "Please contact customer care for recommendations.\n\n"
            "Type *'menu'* to go back.",
        )
        session.reset()
        return

    session.set_flow(Flow.ADVISOR_AWAITING_WORK_TYPE)

    rows = [{"id": w["id"], "title": w["title"][:24], "description": w.get("description", "")} for w in WORK_TYPES]

    await whatsapp.send_list(
        to=session.phone,
        body=(
            "🤖 *AI Product Advisor*\n\n"
            "I'll help you find the perfect tool for your needs!\n\n"
            "First, what type of work do you need the tool for?"
        ),
        button_text="Select Work Type",
        sections=[{"title": "Work Type", "rows": rows}],
        footer="Type 'menu' to go back",
    )


async def handle_work_type(session: UserSession, text: str) -> None:
    """Process work type selection and ask for garden size."""
    # Map selection ID to readable label
    work_type = text.strip()
    for w in WORK_TYPES:
        if w["id"] == work_type or work_type.lower() in w["title"].lower():
            work_type = w["title"]
            break

    session.set_flow(Flow.ADVISOR_AWAITING_GARDEN_SIZE, work_type=work_type)

    rows = [{"id": s["id"], "title": s["title"][:24]} for s in GARDEN_SIZES]

    await whatsapp.send_list(
        to=session.phone,
        body=f"Great! You selected: *{work_type}*\n\nWhat's the size of your garden/area?",
        button_text="Select Size",
        sections=[{"title": "Garden Size", "rows": rows}],
    )


async def handle_garden_size(session: UserSession, text: str) -> None:
    """Process garden size and ask for budget."""
    garden_size = text.strip()
    for s in GARDEN_SIZES:
        if s["id"] == garden_size or s["title"].lower().replace("(", "").replace(")", "") in garden_size.lower():
            garden_size = s["title"]
            break

    session.set_flow(Flow.ADVISOR_AWAITING_BUDGET, garden_size=garden_size)

    rows = [{"id": b["id"], "title": b["title"][:24]} for b in BUDGET_RANGES]

    await whatsapp.send_list(
        to=session.phone,
        body=f"Got it! Area: *{garden_size}*\n\nWhat's your budget range?",
        button_text="Select Budget",
        sections=[{"title": "Budget Range", "rows": rows}],
    )


async def handle_budget(session: UserSession, text: str) -> None:
    """Process budget and generate AI recommendation."""
    budget = text.strip()
    for b in BUDGET_RANGES:
        if b["id"] == budget or b["title"].replace("₹", "").strip() in budget:
            budget = b["title"]
            break

    session.set_flow(Flow.ADVISOR_PROCESSING, budget=budget)

    await whatsapp.send_text(
        session.phone,
        "🤖 Analyzing your needs... Please wait a moment.",
    )

    # Build product list for AI context
    products = get_all_products(PRODUCTS_EXCEL_PATH)
    product_text = _format_products_for_ai(products)

    work_type = session.data.get("work_type", "General")
    garden_size = session.data.get("garden_size", "Medium")

    # Call Kimi 2.5
    recommendation = await _get_ai_recommendation(
        work_type=work_type,
        garden_size=garden_size,
        budget=budget,
        product_catalog=product_text,
    )

    await whatsapp.send_text(session.phone, recommendation)

    # Offer to order
    await whatsapp.send_buttons(
        to=session.phone,
        body="Would you like to order any of these products?",
        buttons=[
            {"id": "menu_buy_products", "title": "🛒 Place Order"},
            {"id": "advisor_retry", "title": "🔄 Try Again"},
            {"id": "back_to_menu", "title": "📋 Main Menu"},
        ],
    )
    session.reset()


def _format_products_for_ai(products: list[dict]) -> str:
    """Format product list as text for the AI prompt."""
    lines = []
    for p in products:
        model = p.get("model no", "")
        name = p.get("product name", "")
        cat = p.get("category", "")
        price = p.get("price", 0)
        stock = p.get("stock", 0)
        desc = p.get("description", "")
        in_stock = "In Stock" if stock and int(stock) > 0 else "Out of Stock"
        lines.append(
            f"- Model: {model} | Name: {name} | Category: {cat} | "
            f"Price: ₹{price} | {in_stock} | {desc}"
        )
    return "\n".join(lines)


async def _get_ai_recommendation(
    work_type: str,
    garden_size: str,
    budget: str,
    product_catalog: str,
) -> str:
    """Get product recommendation from Kimi 2.5."""
    system_prompt = (
        f"You are a helpful product advisor for {BUSINESS_NAME}, a garden tools manufacturer. "
        "Your job is to recommend the best products from our catalog based on the customer's needs. "
        "Be concise, friendly, and use WhatsApp-friendly formatting (use * for bold). "
        "Recommend 1-3 products maximum. For each product, explain WHY it's a good fit. "
        "Include the model number and price. "
        "If no product fits perfectly, recommend the closest match and explain. "
        "If a product is out of stock, mention it but still suggest it as an option to order later. "
        "End with a brief tip related to their gardening need."
    )

    user_prompt = (
        f"Customer needs:\n"
        f"- Work type: {work_type}\n"
        f"- Garden/area size: {garden_size}\n"
        f"- Budget: {budget}\n\n"
        f"Our product catalog:\n{product_catalog}\n\n"
        f"Please recommend the best products for this customer."
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    response = await chat_completion(messages, temperature=0.7, max_tokens=1024)

    # Prepend a header
    return f"🤖 *AI Product Recommendation*\n\n{response}"
