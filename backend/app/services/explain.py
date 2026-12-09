"""Explains one shortage. Numbers come from our code; Gemini only rewords them."""

import logging
import os
import re
from collections import OrderedDict

import httpx

from ..config import RISING_DEMAND_PERCENT
from .analysis import Position

logger = logging.getLogger(__name__)

DEFAULT_MODEL = "gemini-2.5-flash"
MODEL_PATTERN = re.compile(r"^gemini-[a-z0-9.\-]+$")
CACHE_MAX_SIZE = 128

PROMPT = (
    "You help a hospital pharmacist. In under 90 words of plain English, explain why "
    "this shortage may occur, who is affected and what to do. Use only these facts "
    "and do not change any number. Do not give medical advice.\n\n"
)

# Cache keyed ONLY by (model, facts) -- never stores API keys in memory.
_explanation_cache: OrderedDict[tuple[str, str], str] = OrderedDict()
_http_client: httpx.AsyncClient | None = None


def get_model_name() -> str:
    """Validate and return the configured Gemini model identifier."""
    candidate = os.getenv("GEMINI_MODEL", DEFAULT_MODEL).strip()
    if MODEL_PATTERN.match(candidate):
        return candidate
    logger.warning("Invalid GEMINI_MODEL %r; falling back to %s", candidate, DEFAULT_MODEL)
    return DEFAULT_MODEL


def clear_cache() -> None:
    """Clear all cached Gemini explanations."""
    _explanation_cache.clear()


def set_http_client(client: httpx.AsyncClient | None) -> None:
    """Register or clear the shared async HTTP client used for Gemini requests."""
    global _http_client
    _http_client = client


def template_explanation(
    position: Position, others: list[str], transfers: list[dict], order: dict | None
) -> str:
    """A plain explanation built only from computed numbers."""
    medicine = position.medicine
    if position.trend >= RISING_DEMAND_PERCENT:
        cause = f"Demand rose {position.trend}% compared with the previous 28 days."
    else:
        cause = "Demand has not risen sharply; current stock is low for the usual rate of use."

    transit_note = (
        f" ({position.in_transit_stock} units already in transit)"
        if position.in_transit_stock
        else ""
    )
    text = [
        f"{position.facility.name} has {position.stock} units on hand{transit_note} of "
        f"{medicine.name} and forecasts {position.rate:.2f} units/day (damped trend), "
        f"leaving about {position.result.cover:.1f} days of cover.",
        cause,
        f"A supplier order takes {medicine.lead_time_days} days.",
    ]
    if others:
        text.append(f"Also short of this medicine: {', '.join(others)}.")
    text += [
        f"Proposed: move {t['quantity']} units from {t['from']} ({t['transit_days']} day transit)."
        for t in transfers
    ] or ["No transfer is currently proposed."]
    if order:
        text.append(
            f"Suggested purchase order: {order['order_quantity']} units "
            f"(includes {order['safety_stock_days']} d volatility safety stock)."
        )
    return " ".join(text)


async def ask_gemini(facts: str, key: str, client: httpx.AsyncClient | None = None) -> str:
    """Non-blocking Gemini call with secret-free LRU caching. Errors are not cached."""
    model = get_model_name()
    cache_key = (model, facts)
    cached = _explanation_cache.get(cache_key)
    if cached is not None:
        _explanation_cache.move_to_end(cache_key)
        return cached

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {"contents": [{"parts": [{"text": PROMPT + facts}]}]}
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}

    active_client = client or _http_client
    if active_client is not None:
        response = await active_client.post(url, json=payload, headers=headers, timeout=20.0)
    else:
        async with httpx.AsyncClient(timeout=20.0) as temp_client:
            response = await temp_client.post(url, json=payload, headers=headers)

    response.raise_for_status()
    parts = response.json()["candidates"][0]["content"]["parts"]
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise ValueError("Gemini returned no text")

    _explanation_cache[cache_key] = text
    if len(_explanation_cache) > CACHE_MAX_SIZE:
        _explanation_cache.popitem(last=False)
    return text


async def explain(facts: str) -> dict:
    """Return a Gemini-reworded explanation when configured, falling back to rules."""
    key = os.getenv("GEMINI_API_KEY")
    if key:
        try:
            return {"text": await ask_gemini(facts, key), "source": "gemini"}
        except (httpx.HTTPError, KeyError, IndexError, ValueError):
            logger.exception("Gemini call failed")
    return {"text": facts, "source": "rules"}
