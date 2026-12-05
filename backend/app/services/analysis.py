"""Turns database rows into one Position per facility and medicine."""
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import EXPIRY_ALERT_DAYS, FORECAST_WINDOW_DAYS, TARGET_COVER_DAYS
from ..models import Batch, Consumption, Facility, Medicine
from .forecast import Simulation, daily_demand, simulate, trend_percent


@dataclass(frozen=True)
class Position:
    """The stock situation of one medicine at one facility."""

    facility: Facility
    medicine: Medicine
    rate: float
    trend: int
    batches: list[tuple[int, int]]
    result: Simulation

    @property
    def key(self) -> tuple[int, int]:
        return (self.facility.id, self.medicine.id)

    @property
    def stock(self) -> int:
        return sum(quantity for quantity, days_left in self.batches if days_left > 0)

    @property
    def status(self) -> str:
        cover = self.result.cover
        if cover is None or cover >= TARGET_COVER_DAYS:
            return "ok"
        # Critical: runs out before a new supplier order could arrive.
        return "critical" if cover < self.medicine.lead_time_days else "warning"


Positions = dict[tuple[int, int], Position]


def load_positions(db: Session) -> Positions:
    """Load everything with four queries, reading only the columns needed."""
    today = date.today()
    facilities = db.scalars(select(Facility)).all()
    medicines = db.scalars(select(Medicine)).all()

    history: dict[tuple[int, int], list[int]] = defaultdict(list)
    since = today - timedelta(days=2 * FORECAST_WINDOW_DAYS)
    usage = (
        select(Consumption.facility_id, Consumption.medicine_id, Consumption.quantity)
        .where(Consumption.day >= since)
        .order_by(Consumption.day)
    )
    for facility_id, medicine_id, quantity in db.execute(usage):
        history[(facility_id, medicine_id)].append(quantity)

    batches: dict[tuple[int, int], list[tuple[int, int]]] = defaultdict(list)
    stock = select(
        Batch.facility_id, Batch.medicine_id, Batch.quantity, Batch.expiry_date
    ).where(Batch.quantity > 0)
    for facility_id, medicine_id, quantity, expiry in db.execute(stock):
        batches[(facility_id, medicine_id)].append((quantity, (expiry - today).days))

    positions: Positions = {}
    for facility in facilities:
        for medicine in medicines:
            key = (facility.id, medicine.id)
            rate = daily_demand(history[key])
            positions[key] = Position(
                facility=facility,
                medicine=medicine,
                rate=rate,
                trend=trend_percent(history[key]),
                batches=batches[key],
                result=simulate(batches[key], rate),
            )
    return positions


def distance_km(a: Facility, b: Facility) -> float:
    return math.hypot(a.x_km - b.x_km, a.y_km - b.y_km)


def shortage_rows(positions: Positions) -> list[dict]:
    rows = [
        {
            "facility_id": p.facility.id,
            "medicine_id": p.medicine.id,
            "facility": p.facility.name,
            "medicine": p.medicine.name,
            "stock": p.stock,
            "daily_demand": round(p.rate, 2),
            "trend_percent": p.trend,
            "days_left": round(p.result.cover, 1),
            "lead_time_days": p.medicine.lead_time_days,
            "status": p.status,
        }
        for p in positions.values()
        if p.status != "ok"
    ]
    return sorted(rows, key=lambda row: row["days_left"])


def _expiry_action(days_left: int, wasted: int) -> str:
    if days_left <= 0:
        return "Expired: remove from stock"
    if wasted:
        return "Move surplus to a facility that can use it; pause reordering"
    return "Use this batch first"


def expiry_rows(positions: Positions) -> list[dict]:
    """Batches that will partly go to waste, or expire soon."""
    rows = [
        {
            "facility": p.facility.name,
            "medicine": p.medicine.name,
            "quantity": quantity,
            "expires_in_days": days_left,
            "likely_wasted": wasted,
            "action": _expiry_action(days_left, wasted),
        }
        for p in positions.values()
        for quantity, days_left, wasted in p.result.waste
        if wasted > 0 or days_left <= EXPIRY_ALERT_DAYS
    ]
    return sorted(rows, key=lambda row: (-row["likely_wasted"], row["expires_in_days"]))
