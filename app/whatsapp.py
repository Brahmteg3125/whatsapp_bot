"""
WhatsApp Cloud API messaging utilities.

Handles sending text, interactive buttons, list messages, media (documents,
images), and marking messages as read.  Every public function is async and
uses a shared httpx.AsyncClient for connection pooling.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import httpx

from app.config import WHATSAPP_API_TOKEN, WHATSAPP_API_URL, WHATSAPP_MEDIA_URL

logger = logging.getLogger(__name__)

# Shared async HTTP client – created once, reused across requests
_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _client


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {WHATSAPP_API_TOKEN}",
        "Content-Type": "application/json",
    }


async def _send(payload: dict[str, Any]) -> dict:
    """Send a payload to the WhatsApp messages endpoint."""
    client = _get_client()
    try:
        resp = await client.post(WHATSAPP_API_URL, json=payload, headers=_headers())
        resp.raise_for_status()
        data = resp.json()
        logger.info("Message sent to %s – id: %s", payload.get("to"), data)
        return data
    except httpx.HTTPStatusError as exc:
        logger.error(
            "WhatsApp API error %s: %s",
            exc.response.status_code,
            exc.response.text,
        )
        raise
    except httpx.RequestError as exc:
        logger.error("WhatsApp request failed: %s", exc)
        raise


# ── Text ─────────────────────────────────────────────────────────────────────

async def send_text(to: str, body: str, preview_url: bool = False) -> dict:
    """Send a plain text message."""
    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "text",
        "text": {"preview_url": preview_url, "body": body},
    })


# ── Interactive Buttons (max 3 buttons) ─────────────────────────────────────

async def send_buttons(
    to: str,
    body: str,
    buttons: list[dict[str, str]],
    header: str | None = None,
    footer: str | None = None,
) -> dict:
    """
    Send an interactive button message.

    Parameters
    ----------
    buttons : list of {"id": "...", "title": "..."} (max 3, title max 20 chars)
    """
    action_buttons = [
        {"type": "reply", "reply": {"id": b["id"], "title": b["title"][:20]}}
        for b in buttons[:3]
    ]
    interactive: dict[str, Any] = {
        "type": "button",
        "body": {"text": body},
        "action": {"buttons": action_buttons},
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}

    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "interactive",
        "interactive": interactive,
    })


# ── Interactive List (up to 10 rows per section, up to 10 sections) ─────────

async def send_list(
    to: str,
    body: str,
    button_text: str,
    sections: list[dict[str, Any]],
    header: str | None = None,
    footer: str | None = None,
) -> dict:
    """
    Send an interactive list message.

    Parameters
    ----------
    sections : [{"title": "...", "rows": [{"id": "...", "title": "...", "description": "..."}]}]
    """
    interactive: dict[str, Any] = {
        "type": "list",
        "body": {"text": body},
        "action": {"button": button_text[:20], "sections": sections},
    }
    if header:
        interactive["header"] = {"type": "text", "text": header}
    if footer:
        interactive["footer"] = {"text": footer}

    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "interactive",
        "interactive": interactive,
    })


# ── Document (PDF, etc.) ────────────────────────────────────────────────────

async def send_document_by_url(
    to: str, document_url: str, filename: str, caption: str = ""
) -> dict:
    """Send a document via a publicly accessible URL."""
    payload: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "document",
        "document": {"link": document_url, "filename": filename},
    }
    if caption:
        payload["document"]["caption"] = caption
    return await _send(payload)


async def send_document_by_id(
    to: str, media_id: str, filename: str, caption: str = ""
) -> dict:
    """Send a document using a previously uploaded media ID."""
    payload: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "document",
        "document": {"id": media_id, "filename": filename},
    }
    if caption:
        payload["document"]["caption"] = caption
    return await _send(payload)


async def upload_media(file_path: Path, mime_type: str = "application/pdf") -> str:
    """
    Upload a file to WhatsApp media and return the media ID.
    The media ID can then be reused in send_document_by_id.
    """
    client = _get_client()
    headers = {"Authorization": f"Bearer {WHATSAPP_API_TOKEN}"}
    with open(file_path, "rb") as f:
        resp = await client.post(
            WHATSAPP_MEDIA_URL,
            headers=headers,
            data={"messaging_product": "whatsapp", "type": mime_type},
            files={"file": (file_path.name, f, mime_type)},
        )
    resp.raise_for_status()
    media_id = resp.json().get("id", "")
    logger.info("Uploaded media %s → id=%s", file_path.name, media_id)
    return media_id


# ── Image ────────────────────────────────────────────────────────────────────

async def send_image(to: str, image_url: str, caption: str = "") -> dict:
    """Send an image via URL."""
    payload: dict[str, Any] = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "image",
        "image": {"link": image_url},
    }
    if caption:
        payload["image"]["caption"] = caption
    return await _send(payload)


# ── Mark as Read ─────────────────────────────────────────────────────────────

async def mark_as_read(message_id: str) -> dict:
    """Mark an incoming message as read (blue ticks)."""
    return await _send({
        "messaging_product": "whatsapp",
        "status": "read",
        "message_id": message_id,
    })


# ── Location ─────────────────────────────────────────────────────────────────

async def send_location(
    to: str,
    latitude: float,
    longitude: float,
    name: str = "",
    address: str = "",
) -> dict:
    """Send a location pin."""
    loc: dict[str, Any] = {"latitude": latitude, "longitude": longitude}
    if name:
        loc["name"] = name
    if address:
        loc["address"] = address
    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "location",
        "location": loc,
    })


# ── Reaction ─────────────────────────────────────────────────────────────────

async def send_reaction(to: str, message_id: str, emoji: str) -> dict:
    """React to a message with an emoji."""
    return await _send({
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": to,
        "type": "reaction",
        "reaction": {"message_id": message_id, "emoji": emoji},
    })


# ── Cleanup ──────────────────────────────────────────────────────────────────

async def close_client() -> None:
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
        _client = None
