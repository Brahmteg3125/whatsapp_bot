"""
AI-powered product troubleshooting handler.

Flow:
1. User selects "Product Support" → bot asks for model number
2. User sends model number → bot validates it exists
3. Bot asks user to describe the problem
4. Bot loads the product manual PDF (if available) and sends it + the
   problem description to Kimi 2.5 for a context-aware answer
5. User can ask follow-up questions (multi-turn conversation)

Edge cases:
- Manual PDF not found → AI answers from general knowledge + product info
- Kimi API down → suggest contacting customer care
- Very long manual → Kimi 128K context handles it natively
- User sends gibberish → ask to rephrase
"""

from __future__ import annotations

import logging
from pathlib import Path

from PyPDF2 import PdfReader

from app import whatsapp
from app.config import PRODUCTS_EXCEL_PATH, MANUALS_DIR_PATH, BUSINESS_NAME
from app.excel.reader import get_product_by_model, get_all_products
from app.ai.kimi_client import chat_completion
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)

# Cache extracted manual text to avoid re-reading PDFs
_manual_cache: dict[str, str] = {}

# Max characters from a manual to send to AI (safety limit)
_MAX_MANUAL_CHARS = 100_000


async def start_troubleshoot(session: UserSession) -> None:
    """Ask user for the product model number."""
    session.set_flow(Flow.TROUBLESHOOT_AWAITING_MODEL)
    await whatsapp.send_text(
        session.phone,
        "🔧 *Product Support*\n\n"
        "I can help you troubleshoot issues with your product using AI.\n\n"
        "Please enter the *Model Number* of the product you need help with "
        "(e.g. GT-100).\n\n"
        "Type *'menu'* to go back.",
    )


async def handle_model_input(session: UserSession, text: str) -> None:
    """Validate model number and ask for problem description."""
    model = text.strip().upper()

    product = get_product_by_model(PRODUCTS_EXCEL_PATH, model)
    if product is None:
        # Try partial match
        all_products = get_all_products(PRODUCTS_EXCEL_PATH)
        matches = [
            p for p in all_products
            if model in str(p.get("model no", "")).upper()
            or model in str(p.get("product name", "")).upper()
        ]
        if matches:
            lines = ["Did you mean one of these?\n"]
            for p in matches[:5]:
                lines.append(f"  • *{p.get('model no', '')}* – {p.get('product name', '')}")
            lines.append("\nPlease enter the exact model number.")
            await whatsapp.send_text(session.phone, "\n".join(lines))
            return

        await whatsapp.send_text(
            session.phone,
            f"❌ Product *{model}* not found in our catalog.\n\n"
            "Please check the model number and try again.\n"
            "Type *'menu'* to go back.",
        )
        return

    # Store product info and ask for problem
    product_name = product.get("product name", "")
    session.set_flow(
        Flow.TROUBLESHOOT_AWAITING_PROBLEM,
        troubleshoot_model=model,
        troubleshoot_product=product,
        troubleshoot_history=[],
    )

    await whatsapp.send_text(
        session.phone,
        f"✅ Product: *{product_name}* ({model})\n\n"
        "Please describe your problem or question in detail.\n"
        "For example:\n"
        "  • _\"The blade is stuck and won't move\"_\n"
        "  • _\"How do I replace the battery?\"_\n"
        "  • _\"What oil should I use for maintenance?\"_\n\n"
        "Type *'menu'* to go back.",
    )


async def handle_problem_input(session: UserSession, text: str) -> None:
    """Process the problem description and get AI help."""
    problem = text.strip()
    if len(problem) < 3:
        await whatsapp.send_text(
            session.phone,
            "Please describe your problem in more detail so I can help you better.",
        )
        return

    model = session.data.get("troubleshoot_model", "")
    product = session.data.get("troubleshoot_product", {})
    history: list[dict] = session.data.get("troubleshoot_history", [])

    await whatsapp.send_text(session.phone, "🔧 Analyzing your issue... Please wait.")

    # Load manual if available
    manual_text = _load_manual(model)

    # Build conversation for AI
    response = await _get_troubleshoot_response(
        model=model,
        product=product,
        problem=problem,
        manual_text=manual_text,
        history=history,
    )

    # Update conversation history
    history.append({"role": "user", "content": problem})
    history.append({"role": "assistant", "content": response})

    # Keep only last 6 turns to manage context size
    if len(history) > 12:
        history = history[-12:]

    session.set_flow(
        Flow.TROUBLESHOOT_CONVERSATION,
        troubleshoot_history=history,
    )

    await whatsapp.send_text(session.phone, f"🔧 *Support Response:*\n\n{response}")

    await whatsapp.send_buttons(
        to=session.phone,
        body="Was this helpful?",
        buttons=[
            {"id": "troubleshoot_followup", "title": "❓ Ask Follow-up"},
            {"id": "menu_customer_care", "title": "📞 Talk to Human"},
            {"id": "back_to_menu", "title": "📋 Main Menu"},
        ],
    )


async def handle_followup(session: UserSession, text: str) -> None:
    """Handle follow-up questions in the troubleshooting conversation."""
    # Reuse the same flow as problem input
    await handle_problem_input(session, text)


def _load_manual(model: str) -> str:
    """
    Load and cache the product manual PDF text.
    Looks for files named like GT-100.pdf or gt-100.pdf in the manuals directory.
    Returns empty string if not found.
    """
    if model in _manual_cache:
        return _manual_cache[model]

    # Try different filename patterns
    patterns = [
        MANUALS_DIR_PATH / f"{model}.pdf",
        MANUALS_DIR_PATH / f"{model.lower()}.pdf",
        MANUALS_DIR_PATH / f"{model.replace('-', '_')}.pdf",
        MANUALS_DIR_PATH / f"{model.replace('-', '')}.pdf",
    ]

    for path in patterns:
        if path.exists():
            try:
                text = _extract_pdf_text(path)
                if text:
                    # Truncate if too long
                    if len(text) > _MAX_MANUAL_CHARS:
                        text = text[:_MAX_MANUAL_CHARS] + "\n\n[Manual truncated due to length]"
                    _manual_cache[model] = text
                    logger.info("Loaded manual for %s (%d chars)", model, len(text))
                    return text
            except Exception:
                logger.exception("Failed to read manual PDF: %s", path)

    logger.info("No manual found for %s", model)
    _manual_cache[model] = ""
    return ""


def _extract_pdf_text(pdf_path: Path) -> str:
    """Extract all text from a PDF file."""
    reader = PdfReader(str(pdf_path))
    pages = []
    for page in reader.pages:
        text = page.extract_text()
        if text:
            pages.append(text.strip())
    return "\n\n".join(pages)


async def _get_troubleshoot_response(
    model: str,
    product: dict,
    problem: str,
    manual_text: str,
    history: list[dict],
) -> str:
    """Get troubleshooting response from Kimi 2.5."""
    product_name = product.get("product name", model)
    product_desc = product.get("description", "")

    system_parts = [
        f"You are a helpful product support assistant for {BUSINESS_NAME}, a garden tools manufacturer.",
        f"The customer is asking about: {product_name} (Model: {model}).",
    ]
    if product_desc:
        system_parts.append(f"Product description: {product_desc}")

    if manual_text:
        system_parts.append(
            f"\nHere is the product manual for reference:\n"
            f"--- MANUAL START ---\n{manual_text}\n--- MANUAL END ---\n"
        )
        system_parts.append(
            "Use the manual to provide accurate, specific answers. "
            "Reference page numbers or sections when possible."
        )
    else:
        system_parts.append(
            "No product manual is available. Provide helpful general advice "
            "based on your knowledge of garden tools. If you're unsure, "
            "recommend the customer contact our customer care team."
        )

    system_parts.append(
        "\nGuidelines:\n"
        "- Be concise and practical\n"
        "- Use WhatsApp-friendly formatting (* for bold)\n"
        "- Provide step-by-step instructions when applicable\n"
        "- Include safety warnings where relevant\n"
        "- If the issue seems serious or dangerous, recommend professional help\n"
        "- If you can't solve the problem, suggest contacting customer care"
    )

    messages: list[dict[str, str]] = [
        {"role": "system", "content": "\n".join(system_parts)},
    ]

    # Add conversation history
    for msg in history:
        messages.append(msg)

    # Add current question
    messages.append({"role": "user", "content": problem})

    return await chat_completion(messages, temperature=0.5, max_tokens=1500)
