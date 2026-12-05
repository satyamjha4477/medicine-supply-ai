"""Explains one shortage. Numbers come from our code; Gemini only rewords them."""
import json
import logging
import os
import urllib.request
from functools import lru_cache

from ..config import RISING_DEMAND_PERCENT
from .analysis import Position

logger = logging.getLogger(__name__)
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
PROMPT = (
    "You help a hospital pharmacist. In under 90 words of plain English, explain why "
    "this shortage may occur, who is affected and what to do. Use only these facts "
    "and do not change any number. Do not give medical advice.\n\n"
)


def template_explanation(
    position: Position, others: list[str], transfers: list[dict], order: dict | None
) -> str:
    """A plain explanation built only from computed numbers."""
    medicine = position.medicine
    if position.trend >= RISING_DEMAND_PERCENT:
        cause = f"Demand rose {position.trend}% compared with the previous 28 days."
    else:
        cause = "Demand has not risen sharply; current stock is low for the usual rate of use."
    text = [
        f"{position.facility.name} has {position.stock} units of {medicine.name} and uses "
        f"about {position.rate:.2f} a day, which lasts about {position.result.cover:.1f} days.",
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
        text.append(f"Suggested purchase order: {order['order_quantity']} units.")
    return " ".join(text)


@lru_cache(maxsize=128)
def ask_gemini(facts: str, key: str) -> str:
    """Cached, so repeated clicks do not repeat a paid call. Errors are not cached."""
    request = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps({"contents": [{"parts": [{"text": PROMPT + facts}]}]}).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": key},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        parts = json.load(response)["candidates"][0]["content"]["parts"]
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        raise ValueError("Gemini returned no text")
    return text


def explain(facts: str) -> dict:
    key = os.getenv("GEMINI_API_KEY")
    if key:
        try:
            return {"text": ask_gemini(facts, key), "source": "gemini"}
        except Exception:  # the app must keep working if the AI call fails
            logger.exception("Gemini call failed")
    return {"text": facts, "source": "rules"}
