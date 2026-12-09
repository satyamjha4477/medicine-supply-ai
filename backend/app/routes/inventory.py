"""Read-only network inventory endpoint."""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Batch, Facility, Medicine
from ..schemas import InventoryRow
from ..security import RateLimit

router = APIRouter()
inventory_limit = RateLimit(120)


@router.get(
    "/inventory",
    response_model=list[InventoryRow],
    dependencies=[Depends(inventory_limit)],
)
def get_inventory(db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    """Return active on-hand stock, in-transit stock, total stock, and earliest expiry."""
    today = date.today()
    is_on_hand = or_(Batch.available_on.is_(None), Batch.available_on <= today)
    query = (
        select(
            Facility.name.label("facility"),
            Medicine.name.label("medicine"),
            func.sum(case((is_on_hand, Batch.quantity), else_=0)).label("on_hand"),
            func.sum(case((is_on_hand, 0), else_=Batch.quantity)).label("in_transit"),
            func.sum(Batch.quantity).label("stock"),
            func.min(Batch.expiry_date).label("earliest_expiry"),
        )
        .join(Facility, Batch.facility_id == Facility.id)
        .join(Medicine, Batch.medicine_id == Medicine.id)
        .where(Batch.quantity > 0)
        .group_by(Facility.id, Medicine.id)
        .order_by(Medicine.id, Facility.id)
    )
    return [dict(row._mapping) for row in db.execute(query)]
