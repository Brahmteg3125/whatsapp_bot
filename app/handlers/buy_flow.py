"""
Product purchase flow handler.

Flow:
1. User selects "Buy Products" → bot sends catalog PDF + asks for model no.
2. User sends model number → bot shows product details, asks for quantity
3. User sends quantity → bot asks for customer name
4. User sends name → bot shows order summary, asks for confirmation
5. User confirms → bot asks for payment method (Razorpay / COD)
6. Payment processed → order saved to Excel
"""

from __future__ import annotations

import logging

from app import whatsapp
from app.config import (
    CATALOG_PDF_PATH,
    ORDERS_EXCEL_PATH,
    PRODUCTS_EXCEL_PATH,
)
from app.excel.reader import get_product_by_model, get_all_products
from app.excel.writer import generate_order_number, create_order
from app.state import UserSession, Flow

logger = logging.getLogger(__name__)

# Cached catalog media ID (uploaded once, reused)
_catalog_media_id: str | None = None


async def start_buy_flow(session: UserSession) -> None:
    """Send product catalog and prompt for model number."""
    session.set_flow(Flow.BUY_AWAITING_MODEL)

    # Send catalog PDF if it exists
    if CATALOG_PDF_PATH.exists():
        await _send_catalog(session.phone)
        await whatsapp.send_text(
            session.phone,
            "🛒 *Buy Products*\n\n"
            "I've sent you our product catalog above.\n\n"
            "Please enter the *Model Number* of the product you'd like to buy "
            "(e.g. GT-100).\n\n"
            "Or type *'list'* to see all available products.\n"
            "Type *'menu'* to go back.",
        )
    else:
        # No catalog PDF – show product list instead
        await _send_product_list(session.phone)
        await whatsapp.send_text(
            session.phone,
            "🛒 *Buy Products*\n\n"
            "Please enter the *Model Number* of the product you'd like to buy.\n\n"
            "Type *'menu'* to go back.",
        )


async def _send_catalog(to: str) -> None:
    """Send the catalog PDF. Tries media ID cache first, then uploads."""
    global _catalog_media_id
    try:
        if _catalog_media_id:
            await whatsapp.send_document_by_id(
                to, _catalog_media_id, "Product_Catalog.pdf",
                caption="📋 Our complete product catalog",
            )
        else:
            _catalog_media_id = await whatsapp.upload_media(CATALOG_PDF_PATH)
            await whatsapp.send_document_by_id(
                to, _catalog_media_id, "Product_Catalog.pdf",
                caption="📋 Our complete product catalog",
            )
    except Exception:
        logger.exception("Failed to send catalog PDF")
        # Fallback: send product list as text
        await _send_product_list(to)


async def _send_product_list(to: str) -> None:
    """Send a text-based product list when PDF is unavailable."""
    products = get_all_products(PRODUCTS_EXCEL_PATH)
    if not products:
        await whatsapp.send_text(to, "No products available at the moment. Please try later.")
        return

    # Group by category
    categories: dict[str, list] = {}
    for p in products:
        cat = str(p.get("category", "Other")).strip()
        categories.setdefault(cat, []).append(p)

    lines = ["🛒 *Our Products:*\n"]
    for cat, prods in categories.items():
        lines.append(f"\n*{cat}*")
        for p in prods:
            model = p.get("model no", "")
            name = p.get("product name", "")
            price = p.get("price", 0)
            stock = p.get("stock", 0)
            stock_label = "✅ In Stock" if stock and int(stock) > 0 else "❌ Out of Stock"
            lines.append(f"  • *{model}* – {name} – ₹{price} ({stock_label})")

    lines.append("\n_Enter a model number to order._")
    await whatsapp.send_text(to, "\n".join(lines))


async def handle_model_input(session: UserSession, text: str) -> None:
    """Process model number input."""
    text_clean = text.strip()

    # User wants to see product list
    if text_clean.lower() in ("list", "products", "all", "show", "catalog"):
        await _send_product_list(session.phone)
        return

    # Look up product
    product = get_product_by_model(PRODUCTS_EXCEL_PATH, text_clean)

    if product is None:
        await whatsapp.send_text(
            session.phone,
            f"❌ No product found with model number *{text_clean.upper()}*.\n\n"
            "Please check the model number and try again.\n"
            "Type *'list'* to see all available products.\n"
            "Type *'menu'* to go back.",
        )
        return

    # Check stock
    stock = product.get("stock", 0)
    try:
        stock = int(stock)
    except (ValueError, TypeError):
        stock = 0

    if stock <= 0:
        await whatsapp.send_text(
            session.phone,
            f"😔 Sorry, *{product.get('product name', '')}* ({text_clean.upper()}) "
            "is currently *out of stock*.\n\n"
            "Would you like to try another product?\n"
            "Type *'list'* to see available products.\n"
            "Type *'menu'* to go back.",
        )
        return

    # Store product in session and ask for quantity
    session.set_flow(
        Flow.BUY_AWAITING_QTY,
        selected_product=product,
        selected_model=text_clean.upper(),
    )

    name = product.get("product name", "")
    price = product.get("price", 0)
    desc = product.get("description", "")

    msg = (
        f"✅ *Product Found:*\n\n"
        f"🏷️ *{name}*\n"
        f"📋 Model: {text_clean.upper()}\n"
        f"💰 Price: ₹{price} per unit\n"
        f"📦 In Stock: {stock} units\n"
    )
    if desc:
        msg += f"📝 {desc}\n"
    msg += f"\nHow many units would you like to order? (Max: {stock})"

    await whatsapp.send_text(session.phone, msg)


async def handle_quantity_input(session: UserSession, text: str) -> None:
    """Process quantity input."""
    text_clean = text.strip()

    # Validate quantity
    try:
        qty = int(text_clean)
    except ValueError:
        await whatsapp.send_text(
            session.phone,
            "❌ Please enter a valid number for quantity.\n"
            "Example: *5*",
        )
        return

    if qty <= 0:
        await whatsapp.send_text(
            session.phone,
            "❌ Quantity must be at least 1. Please try again.",
        )
        return

    product = session.data.get("selected_product", {})
    try:
        stock = int(product.get("stock", 0) or 0)
    except (ValueError, TypeError):
        stock = 0

    if qty > stock:
        await whatsapp.send_text(
            session.phone,
            f"❌ Sorry, only *{stock}* units are available.\n"
            f"Please enter a quantity of {stock} or less.",
        )
        return

    # Store quantity and ask for name
    session.set_flow(Flow.BUY_AWAITING_NAME, quantity=qty)
    await whatsapp.send_text(
        session.phone,
        "👤 Please enter your *full name* for the order:",
    )


async def handle_name_input(session: UserSession, text: str) -> None:
    """Process customer name and show order summary for confirmation."""
    name = text.strip()
    if len(name) < 2:
        await whatsapp.send_text(
            session.phone,
            "❌ Please enter a valid name (at least 2 characters).",
        )
        return

    if len(name) > 100:
        await whatsapp.send_text(
            session.phone,
            "❌ Name is too long. Please enter a shorter name.",
        )
        return

    product = session.data.get("selected_product", {})
    qty = session.data.get("quantity", 1)
    price = float(product.get("price", 0))
    total = round(qty * price, 2)

    session.set_flow(Flow.BUY_CONFIRM, customer_name=name, total_amount=total)

    summary = (
        f"📋 *Order Summary*\n"
        f"{'─' * 28}\n"
        f"👤 *Name:* {name}\n"
        f"🏷️ *Product:* {product.get('product name', '')}\n"
        f"📋 *Model:* {session.data.get('selected_model', '')}\n"
        f"📊 *Quantity:* {qty}\n"
        f"💰 *Unit Price:* ₹{price}\n"
        f"💵 *Total:* ₹{total}\n"
        f"{'─' * 28}\n\n"
        "Please confirm your order:"
    )

    await whatsapp.send_buttons(
        to=session.phone,
        body=summary,
        buttons=[
            {"id": "buy_confirm_yes", "title": "✅ Confirm Order"},
            {"id": "buy_confirm_no", "title": "❌ Cancel"},
        ],
    )


async def handle_order_confirmation(session: UserSession, confirmed: bool) -> None:
    """Handle order confirmation – ask for payment method or cancel."""
    if not confirmed:
        session.reset()
        await whatsapp.send_text(
            session.phone,
            "❌ Order cancelled.\n\nType *'menu'* to start over.",
        )
        return

    # Ask for payment method
    session.set_flow(Flow.BUY_AWAITING_PAYMENT_CHOICE)
    await whatsapp.send_buttons(
        to=session.phone,
        body="💳 *Choose Payment Method:*",
        buttons=[
            {"id": "pay_online", "title": "💳 Pay Online (UPI)"},
            {"id": "pay_cod", "title": "🚚 Cash on Delivery"},
        ],
        footer="Online payment via Razorpay (UPI/Card/NetBanking)",
    )


async def handle_payment_choice(session: UserSession, choice: str) -> None:
    """Process payment method selection and create the order."""
    product = session.data.get("selected_product", {})
    qty = session.data.get("quantity", 1)
    price = float(product.get("price", 0))
    name = session.data.get("customer_name", "Customer")
    model = session.data.get("selected_model", "")
    product_name = product.get("product name", "")

    order_no = generate_order_number(ORDERS_EXCEL_PATH)

    if choice == "pay_cod":
        # Create COD order immediately
        order_data = create_order(
            excel_path=ORDERS_EXCEL_PATH,
            order_no=order_no,
            customer_name=name,
            phone=session.phone,
            model_no=model,
            product_name=product_name,
            qty=qty,
            unit_price=price,
            payment_mode="COD",
        )
        session.reset()

        await whatsapp.send_text(
            session.phone,
            f"✅ *Order Placed Successfully!*\n\n"
            f"📦 *Order No:* {order_no}\n"
            f"🏷️ *Product:* {product_name} ({model})\n"
            f"📊 *Quantity:* {qty}\n"
            f"💵 *Total:* ₹{order_data['amount']}\n"
            f"💳 *Payment:* Cash on Delivery\n\n"
            f"You can track your order anytime by sending the order number.\n"
            f"Type *'menu'* to return to the main menu.",
        )

        # Notify admin about new order
        from app.handlers.notifications import notify_new_order
        await notify_new_order(order_data)

    elif choice == "pay_online":
        # Generate Razorpay payment link
        from app.handlers.payment import create_payment_link

        total = round(qty * price, 2)
        payment_link = await create_payment_link(
            amount=total,
            order_no=order_no,
            customer_name=name,
            customer_phone=session.phone,
            description=f"{product_name} ({model}) x {qty}",
        )

        if payment_link:
            order_data = create_order(
                excel_path=ORDERS_EXCEL_PATH,
                order_no=order_no,
                customer_name=name,
                phone=session.phone,
                model_no=model,
                product_name=product_name,
                qty=qty,
                unit_price=price,
                payment_mode="Online",
                razorpay_link=payment_link,
            )
            session.set_flow(Flow.BUY_AWAITING_PAYMENT, order_no=order_no)

            await whatsapp.send_text(
                session.phone,
                f"✅ *Order Created – Awaiting Payment*\n\n"
                f"📦 *Order No:* {order_no}\n"
                f"💵 *Amount:* ₹{total}\n\n"
                f"💳 *Pay here:* {payment_link}\n\n"
                f"⏰ Please complete payment within 30 minutes.\n"
                f"Your order will be confirmed once payment is received.\n\n"
                f"Type *'menu'* to return to the main menu.",
            )

            from app.handlers.notifications import notify_new_order
            await notify_new_order(order_data)
        else:
            # Razorpay failed – offer COD fallback
            await whatsapp.send_buttons(
                to=session.phone,
                body=(
                    "⚠️ Sorry, we couldn't generate a payment link right now.\n\n"
                    "Would you like to place the order as Cash on Delivery instead?"
                ),
                buttons=[
                    {"id": "pay_cod", "title": "🚚 Cash on Delivery"},
                    {"id": "buy_confirm_no", "title": "❌ Cancel Order"},
                ],
            )
    else:
        await whatsapp.send_text(
            session.phone,
            "❌ Invalid choice. Please select a payment method.",
        )
