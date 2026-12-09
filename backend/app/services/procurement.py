"""How much to order from the supplier, accounting for volatility and open orders."""

import math

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import REVIEW_PERIOD_DAYS
from ..models import PurchaseOrder
from .analysis import Positions
from .forecast import safety_stock_days


def pending_order_totals(
    db: Session, *, medicine_id: int | None = None
) -> dict[tuple[int, int], int]:
    """Sum of currently open supplier orders per (facility_id, medicine_id)."""
    query = (
        select(
            PurchaseOrder.facility_id,
            PurchaseOrder.medicine_id,
            func.sum(PurchaseOrder.quantity),
        )
        .where(PurchaseOrder.status == "ordered")
        .group_by(PurchaseOrder.facility_id, PurchaseOrder.medicine_id)
    )
    if medicine_id is not None:
        query = query.where(PurchaseOrder.medicine_id == medicine_id)
    return {(fac_id, med_id): int(total) for fac_id, med_id, total in db.execute(query)}


def purchase_plan(
    positions: Positions,
    pending_orders: dict[tuple[int, int], int] | None = None,
) -> list[dict]:
    """Approved transfers and open purchase orders are counted; unapproved ones are not."""
    pending = pending_orders or {}
    rows = []
    for p in positions.values():
        lead = p.medicine.lead_time_days
        cover = p.result.cover
        if cover is None or p.rate <= 0:
            continue

        safety_days = safety_stock_days(p.rate, p.std_dev, lead)
        on_order = pending.get(p.key, 0)
        effective_usable = p.result.usable + on_order
        effective_cover = effective_usable / p.rate
        if effective_cover >= lead + safety_days:
            continue  # above the reorder point once open orders are counted

        target = p.rate * (lead + REVIEW_PERIOD_DAYS + safety_days)
        quantity = math.ceil(target - effective_usable)
        if quantity <= 0:
            continue
        rows.append(
            {
                "facility_id": p.facility.id,
                "medicine_id": p.medicine.id,
                "facility": p.facility.name,
                "medicine": p.medicine.name,
                "order_quantity": quantity,
                "lead_time_days": lead,
                "safety_stock_days": round(safety_days, 1),
                "days_left": round(cover, 1),
                "urgency": "urgent" if cover < lead else "normal",
            }
        )
    return sorted(rows, key=lambda row: row["days_left"])
