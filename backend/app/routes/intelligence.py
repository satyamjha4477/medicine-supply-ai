"""HTTP endpoints. The decision logic lives in app/services."""
import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Facility, Medicine, Transfer
from ..schemas import Decision
from ..security import RateLimit
from ..services.analysis import expiry_rows, load_positions, shortage_rows
from ..services.explain import explain, template_explanation
from ..services.procurement import purchase_plan
from ..services.seed import seed_database
from ..services.transfers import StaleProposal, current_proposals, decide

router = APIRouter()
explain_limit = RateLimit(30)
reset_limit = RateLimit(30)


def demo_mode() -> bool:
    return os.getenv("DEMO_MODE") == "true"


def decision_history(db: Session) -> list[dict]:
    facilities = dict(db.execute(select(Facility.id, Facility.name)).all())
    medicines = dict(db.execute(select(Medicine.id, Medicine.name)).all())
    return [
        {"medicine": medicines[t.medicine_id], "from": facilities[t.from_id],
         "to": facilities[t.to_id], "quantity": t.quantity, "status": t.status,
         "decided_by": t.decided_by}
        for t in db.scalars(select(Transfer).order_by(Transfer.id.desc()).limit(50))
    ]


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)) -> dict:
    positions = load_positions(db)
    return {
        "shortages": shortage_rows(positions),
        "transfers": current_proposals(db, positions),
        "expiry": expiry_rows(positions),
        "procurement": purchase_plan(positions),
        "history": decision_history(db),
        "demo_mode": demo_mode(),
    }


@router.get("/explain/{facility_id}/{medicine_id}", dependencies=[Depends(explain_limit)])
def explain_shortage(facility_id: int, medicine_id: int, db: Session = Depends(get_db)) -> dict:
    positions = load_positions(db)
    key = (facility_id, medicine_id)
    position = positions.get(key)
    if not position or position.status == "ok":
        raise HTTPException(404, "No predicted shortage for this item")
    others = [p.facility.name for k, p in positions.items()
              if k[1] == medicine_id and k != key and p.status != "ok"]
    transfers = [t for t in current_proposals(db, positions)
                 if (t["to_id"], t["medicine_id"]) == key]
    order = next((o for o in purchase_plan(positions)
                  if (o["facility_id"], o["medicine_id"]) == key), None)
    return explain(template_explanation(position, others, transfers, order))


def _record(db: Session, decision: Decision, status: str) -> dict:
    try:
        decide(db, decision, status)
    except StaleProposal as error:
        raise HTTPException(409, "This proposal is out of date. Refresh the page.") from error
    return {"status": status}


@router.post("/transfers/approve")
def approve(decision: Decision, db: Session = Depends(get_db)) -> dict:
    return _record(db, decision, "approved")


@router.post("/transfers/reject")
def reject(decision: Decision, db: Session = Depends(get_db)) -> dict:
    return _record(db, decision, "rejected")


@router.post("/demo/reset", dependencies=[Depends(reset_limit)])
def reset_demo() -> dict:
    if not demo_mode():
        raise HTTPException(403, "Reset is only available in demo mode")
    seed_database()
    return {"status": "reset"}
