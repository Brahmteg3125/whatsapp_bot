import os
from pathlib import Path
from dotenv import load_dotenv

# Load .env from project root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default).strip()


# ---------------------------------------------------------------------------
# Meta WhatsApp Cloud API
# ---------------------------------------------------------------------------
WHATSAPP_API_TOKEN: str = _get("WHATSAPP_API_TOKEN")
WHATSAPP_PHONE_NUMBER_ID: str = _get("WHATSAPP_PHONE_NUMBER_ID")
WHATSAPP_BUSINESS_ACCOUNT_ID: str = _get("WHATSAPP_BUSINESS_ACCOUNT_ID")
WHATSAPP_VERIFY_TOKEN: str = _get("WHATSAPP_VERIFY_TOKEN", "my_secret_verify_token_2024")
WHATSAPP_API_URL: str = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_NUMBER_ID}/messages"
WHATSAPP_MEDIA_URL: str = f"https://graph.facebook.com/v21.0/{WHATSAPP_PHONE_NUMBER_ID}/media"

# ---------------------------------------------------------------------------
# Kimi 2.5 (Moonshot AI)
# ---------------------------------------------------------------------------
KIMI_API_KEY: str = _get("KIMI_API_KEY")
KIMI_BASE_URL: str = _get("KIMI_BASE_URL", "https://api.moonshot.cn/v1")
KIMI_MODEL: str = _get("KIMI_MODEL", "moonshot-v1-128k")

# ---------------------------------------------------------------------------
# Razorpay
# ---------------------------------------------------------------------------
RAZORPAY_KEY_ID: str = _get("RAZORPAY_KEY_ID")
RAZORPAY_KEY_SECRET: str = _get("RAZORPAY_KEY_SECRET")

# ---------------------------------------------------------------------------
# Business Info
# ---------------------------------------------------------------------------
ADMIN_PHONE_NUMBER: str = _get("ADMIN_PHONE_NUMBER")
BUSINESS_NAME: str = _get("BUSINESS_NAME", "Garden Tools Company")
BUSINESS_ADDRESS: str = _get("BUSINESS_ADDRESS")
BUSINESS_PHONE: str = _get("BUSINESS_PHONE")
BUSINESS_EMAIL: str = _get("BUSINESS_EMAIL")
BUSINESS_WEBSITE: str = _get("BUSINESS_WEBSITE")
BUSINESS_HOURS: str = _get("BUSINESS_HOURS", "Mon-Sat 9:00 AM - 6:00 PM IST")

# Customer care agent phone numbers (list)
_cc_raw = _get("CUSTOMER_CARE_PHONES")
CUSTOMER_CARE_PHONES: list[str] = [p.strip() for p in _cc_raw.split(",") if p.strip()] if _cc_raw else []

# ---------------------------------------------------------------------------
# Server
# ---------------------------------------------------------------------------
HOST: str = _get("HOST", "0.0.0.0")
PORT: int = int(_get("PORT", "8000"))
WEBHOOK_URL: str = _get("WEBHOOK_URL")

# ---------------------------------------------------------------------------
# Data Paths (resolved relative to project root)
# ---------------------------------------------------------------------------
ORDERS_EXCEL_PATH: Path = _PROJECT_ROOT / _get("ORDERS_EXCEL_PATH", "app/data/orders.xlsx")
PRODUCTS_EXCEL_PATH: Path = _PROJECT_ROOT / _get("PRODUCTS_EXCEL_PATH", "app/data/products.xlsx")
DEALERS_EXCEL_PATH: Path = _PROJECT_ROOT / _get("DEALERS_EXCEL_PATH", "app/data/dealers.xlsx")
CATALOG_PDF_PATH: Path = _PROJECT_ROOT / _get("CATALOG_PDF_PATH", "app/data/catalog.pdf")
MANUALS_DIR_PATH: Path = _PROJECT_ROOT / _get("MANUALS_DIR_PATH", "app/data/manuals")

# Ensure data directories exist
ORDERS_EXCEL_PATH.parent.mkdir(parents=True, exist_ok=True)
MANUALS_DIR_PATH.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# Conversation timeout (seconds) – reset user state after inactivity
# ---------------------------------------------------------------------------
CONVERSATION_TIMEOUT_SECONDS: int = 600  # 10 minutes

# ---------------------------------------------------------------------------
# Message deduplication window (seconds)
# ---------------------------------------------------------------------------
DEDUP_WINDOW_SECONDS: int = 10
