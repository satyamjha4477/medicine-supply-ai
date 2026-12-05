"""Read-only inventory endpoint."""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Batch, Facility, Medicine

router = APIRouter()


@router.get("/inventory")
def get_inventory(db: Session = Depends(get_db)):
    """Total stock and earliest expiry for each facility and medicine."""
    query = (
        select(
            Facility.name.label("facility"),
            Medicine.name.label("medicine"),
            func.sum(Batch.quantity).label("stock"),
            func.min(Batch.expiry_date).label("earliest_expiry"),
        )
        .join(Facility, Batch.facility_id == Facility.id)
        .join(Medicine, Batch.medicine_id == Medicine.id)
        .group_by(Facility.id, Medicine.id)
        .order_by(Medicine.id, Facility.id)
    )
    return [dict(row._mapping) for row in db.execute(query)]
