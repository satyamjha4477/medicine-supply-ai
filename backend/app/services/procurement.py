"""How much to order from the supplier."""
import math

from ..config import REVIEW_PERIOD_DAYS, SAFETY_STOCK_DAYS
from .analysis import Positions


def purchase_plan(positions: Positions) -> list[dict]:
    """Approved transfers are already in stock; unapproved ones are not counted."""
    rows = []
    for p in positions.values():
        lead = p.medicine.lead_time_days
        cover = p.result.cover
        if cover is None or cover >= lead + SAFETY_STOCK_DAYS:
            continue  # above the reorder point
        target = p.rate * (lead + REVIEW_PERIOD_DAYS + SAFETY_STOCK_DAYS)
        quantity = math.ceil(target - p.result.usable)
        if quantity <= 0:
            continue
        rows.append({
            "facility_id": p.facility.id,
            "medicine_id": p.medicine.id,
            "facility": p.facility.name,
            "medicine": p.medicine.name,
            "order_quantity": quantity,
            "lead_time_days": lead,
            "days_left": round(cover, 1),
            "urgency": "urgent" if cover < lead else "normal",
        })
    return sorted(rows, key=lambda row: row["days_left"])
