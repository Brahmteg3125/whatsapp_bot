"""
Kimi 2.5 (Moonshot AI) client for product recommendations and troubleshooting.

Uses the OpenAI-compatible API that Moonshot exposes.  The 128K context window
lets us feed entire product manuals without chunking.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app.config import KIMI_API_KEY, KIMI_BASE_URL, KIMI_MODEL

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            timeout=httpx.Timeout(120.0, connect=15.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
        )
    return _client


async def chat_completion(
    messages: list[dict[str, str]],
    temperature: float = 0.7,
    max_tokens: int = 2048,
) -> str:
    """
    Send a chat completion request to Kimi 2.5.

    Parameters
    ----------
    messages : list of {"role": "system"|"user"|"assistant", "content": "..."}
    temperature : creativity (0.0 = deterministic, 1.0 = creative)
    max_tokens : max response length

    Returns
    -------
    The assistant's reply text, or an error message string.
    """
    if not KIMI_API_KEY or KIMI_API_KEY.startswith("your_"):
        logger.warning("Kimi API key not configured – returning fallback")
        return (
            "I'm sorry, the AI assistant is not configured yet. "
            "Please contact customer care for help."
        )

    url = f"{KIMI_BASE_URL}/chat/completions"
    headers = {
        "Authorization": f"Bearer {KIMI_API_KEY}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": KIMI_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    client = _get_client()
    try:
        resp = await client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        logger.info("Kimi response received (%d chars)", len(content))
        return content.strip()
    except httpx.HTTPStatusError as exc:
        logger.error("Kimi API HTTP error %s: %s", exc.response.status_code, exc.response.text)
        if exc.response.status_code == 429:
            return (
                "I'm currently handling too many requests. "
                "Please try again in a minute, or contact customer care."
            )
        return "Sorry, I encountered an error. Please try again or contact customer care."
    except httpx.RequestError as exc:
        logger.error("Kimi API request error: %s", exc)
        return "Sorry, I couldn't reach the AI service. Please try again later."
    except (KeyError, IndexError) as exc:
        logger.error("Unexpected Kimi response format: %s", exc)
        return "Sorry, I received an unexpected response. Please try again."


async def close_client() -> None:
    global _client
    if _client and not _client.is_closed:
        await _client.aclose()
        _client = None
