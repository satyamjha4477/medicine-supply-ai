"""Turns database rows into one Position per facility and medicine."""

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import EXPIRY_ALERT_DAYS, FORECAST_WINDOW_DAYS, TARGET_COVER_DAYS
from ..models import Batch, Consumption, Facility, Medicine
from .forecast import BatchSlot, Simulation, daily_demand, demand_std, simulate, trend_percent


@dataclass(frozen=True)
class Position:
    """The stock situation of one medicine at one facility."""

    facility: Facility
    medicine: Medicine
    rate: float
    std_dev: float
    trend: int
    batches: list[BatchSlot]
    result: Simulation

    @property
    def key(self) -> tuple[int, int]:
        """Composite (facility_id, medicine_id) lookup key."""
        return (self.facility.id, self.medicine.id)

    @property
    def stock(self) -> int:
        """Unexpired on-hand stock currently available at the facility."""
        return sum(b.quantity for b in self.batches if b.days_left > 0 and b.arrives_in == 0)

    @property
    def in_transit_stock(self) -> int:
        """Unexpired stock approved and currently in transit to this facility."""
        return sum(b.quantity for b in self.batches if b.days_left > 0 and b.arrives_in > 0)

    @property
    def status(self) -> str:
        """Risk severity ('ok', 'warning', or 'critical') derived from days of cover."""
        cover = self.result.cover
        if cover is None or cover >= TARGET_COVER_DAYS:
            return "ok"
        # Critical: runs out before a new supplier order could arrive.
        return "critical" if cover < self.medicine.lead_time_days else "warning"


Positions = dict[tuple[int, int], Position]


def load_positions(
    db: Session,
    *,
    medicine_id: int | None = None,
    today: date | None = None,
) -> Positions:
    """Load positions with four bounded queries; optionally scoped to one medicine."""
    today = today or date.today()
    facilities = db.scalars(select(Facility)).all()

    med_query = select(Medicine)
    if medicine_id is not None:
        med_query = med_query.where(Medicine.id == medicine_id)
    medicines = db.scalars(med_query).all()

    history: dict[tuple[int, int], list[int]] = defaultdict(list)
    since = today - timedelta(days=2 * FORECAST_WINDOW_DAYS)
    usage = (
        select(Consumption.facility_id, Consumption.medicine_id, Consumption.quantity)
        .where(Consumption.day >= since)
        .order_by(Consumption.day)
    )
    if medicine_id is not None:
        usage = usage.where(Consumption.medicine_id == medicine_id)
    for facility_id, med_id, quantity in db.execute(usage):
        history[(facility_id, med_id)].append(quantity)

    batches: dict[tuple[int, int], list[BatchSlot]] = defaultdict(list)
    stock = select(
        Batch.id,
        Batch.facility_id,
        Batch.medicine_id,
        Batch.quantity,
        Batch.expiry_date,
        Batch.available_on,
    ).where(Batch.quantity > 0)
    if medicine_id is not None:
        stock = stock.where(Batch.medicine_id == medicine_id)
    for batch_id, facility_id, med_id, quantity, expiry, available_on in db.execute(stock):
        arrives_in = max(0, (available_on - today).days) if available_on else 0
        batches[(facility_id, med_id)].append(
            BatchSlot(
                id=batch_id,
                quantity=quantity,
                days_left=(expiry - today).days,
                arrives_in=arrives_in,
            )
        )

    positions: Positions = {}
    for facility in facilities:
        for medicine in medicines:
            key = (facility.id, medicine.id)
            series = history[key]
            rate = daily_demand(series)
            ordered_batches = sorted(batches[key], key=lambda b: (b.days_left, b.arrives_in))
            positions[key] = Position(
                facility=facility,
                medicine=medicine,
                rate=rate,
                std_dev=demand_std(series),
                trend=trend_percent(series),
                batches=ordered_batches,
                result=simulate(ordered_batches, rate, pre_sorted=True),
            )
    return positions


def distance_km(a: Facility, b: Facility) -> float:
    """Euclidean distance in kilometers between two facilities."""
    return math.hypot(a.x_km - b.x_km, a.y_km - b.y_km)


def shortage_rows(positions: Positions) -> list[dict]:
    """Build API rows for all non-'ok' positions sorted by fewest days of cover."""
    rows = [
        {
            "facility_id": p.facility.id,
            "medicine_id": p.medicine.id,
            "facility": p.facility.name,
            "medicine": p.medicine.name,
            "stock": p.stock,
            "in_transit": p.in_transit_stock,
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
