"""
In-memory conversation state manager.

Tracks where each user (by phone number) is in a multi-step flow, stores
temporary data (e.g. selected model, quantity), and auto-expires stale
sessions to prevent memory leaks.

Thread-safe via asyncio (single event loop) – no explicit locks needed.
"""

from __future__ import annotations

import time
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from app.config import CONVERSATION_TIMEOUT_SECONDS

logger = logging.getLogger(__name__)


class Flow(str, Enum):
    """All possible conversation flows."""
    NONE = "none"
    MAIN_MENU = "main_menu"

    # Order tracking
    ORDER_TRACK_AWAITING_NUMBER = "order_track_awaiting_number"

    # Buy flow
    BUY_CATALOG_SENT = "buy_catalog_sent"
    BUY_AWAITING_MODEL = "buy_awaiting_model"
    BUY_AWAITING_QTY = "buy_awaiting_qty"
    BUY_AWAITING_NAME = "buy_awaiting_name"
    BUY_CONFIRM = "buy_confirm"
    BUY_AWAITING_PAYMENT_CHOICE = "buy_awaiting_payment_choice"
    BUY_AWAITING_PAYMENT = "buy_awaiting_payment"

    # Dealer locator
    DEALER_AWAITING_STATE = "dealer_awaiting_state"
    DEALER_AWAITING_CITY = "dealer_awaiting_city"

    # AI product advisor
    ADVISOR_AWAITING_WORK_TYPE = "advisor_awaiting_work_type"
    ADVISOR_AWAITING_GARDEN_SIZE = "advisor_awaiting_garden_size"
    ADVISOR_AWAITING_BUDGET = "advisor_awaiting_budget"
    ADVISOR_PROCESSING = "advisor_processing"

    # AI troubleshooting
    TROUBLESHOOT_AWAITING_MODEL = "troubleshoot_awaiting_model"
    TROUBLESHOOT_AWAITING_PROBLEM = "troubleshoot_awaiting_problem"
    TROUBLESHOOT_CONVERSATION = "troubleshoot_conversation"

    # Live agent
    LIVE_AGENT_ACTIVE = "live_agent_active"


@dataclass
class UserSession:
    """Holds the current state and temporary data for one user."""
    phone: str
    flow: Flow = Flow.NONE
    data: dict[str, Any] = field(default_factory=dict)
    last_activity: float = field(default_factory=time.time)
    message_count: int = 0

    def is_expired(self) -> bool:
        return (time.time() - self.last_activity) > CONVERSATION_TIMEOUT_SECONDS

    def touch(self) -> None:
        self.last_activity = time.time()
        self.message_count += 1

    def reset(self) -> None:
        self.flow = Flow.NONE
        self.data.clear()
        self.touch()

    def set_flow(self, flow: Flow, **extra_data: Any) -> None:
        self.flow = flow
        if extra_data:
            self.data.update(extra_data)
        self.touch()


# ── Session store ────────────────────────────────────────────────────────────

_sessions: dict[str, UserSession] = {}

# Track processed message IDs to prevent duplicate processing
_processed_messages: dict[str, float] = {}


def get_session(phone: str) -> UserSession:
    """Get or create a session for a phone number.  Expired sessions are reset."""
    session = _sessions.get(phone)
    if session is None:
        session = UserSession(phone=phone)
        _sessions[phone] = session
        logger.debug("New session for %s", phone)
    elif session.is_expired():
        logger.debug("Session expired for %s – resetting", phone)
        session.reset()
    else:
        session.touch()
    return session


def reset_session(phone: str) -> None:
    """Explicitly reset a user's session (e.g. when they type 'menu')."""
    session = _sessions.get(phone)
    if session:
        session.reset()


def is_in_live_agent(phone: str) -> bool:
    """Check if a user is currently in a live-agent handoff."""
    session = _sessions.get(phone)
    return session is not None and session.flow == Flow.LIVE_AGENT_ACTIVE


def set_live_agent(phone: str, active: bool) -> None:
    """Toggle live-agent mode for a user."""
    session = get_session(phone)
    if active:
        session.set_flow(Flow.LIVE_AGENT_ACTIVE)
    else:
        session.reset()


# ── Deduplication ────────────────────────────────────────────────────────────

def is_duplicate_message(message_id: str) -> bool:
    """Return True if we've already processed this message ID recently."""
    from app.config import DEDUP_WINDOW_SECONDS
    now = time.time()
    # Clean old entries
    stale = [mid for mid, ts in _processed_messages.items() if now - ts > DEDUP_WINDOW_SECONDS * 6]
    for mid in stale:
        del _processed_messages[mid]

    if message_id in _processed_messages:
        return True
    _processed_messages[message_id] = now
    return False


# ── Cleanup ──────────────────────────────────────────────────────────────────

def cleanup_expired_sessions() -> int:
    """Remove expired sessions.  Returns count of removed sessions."""
    expired = [phone for phone, s in _sessions.items() if s.is_expired()]
    for phone in expired:
        del _sessions[phone]
    if expired:
        logger.info("Cleaned up %d expired sessions", len(expired))
    return len(expired)


def get_active_session_count() -> int:
    return len(_sessions)
