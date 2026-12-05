"""Current proposals, and recording a person's decision on them."""
import threading
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Batch, Transfer
from ..schemas import Decision
from .analysis import Positions, load_positions
from .redistribution import propose_transfers

# One decision at a time, so a double click cannot move the same stock twice.
_decision_lock = threading.Lock()


class StaleProposal(Exception):
    """The requested transfer is not one the system currently proposes."""


def current_proposals(db: Session, positions: Positions) -> list[dict]:
    rejected = {
        tuple(row)
        for row in db.execute(
            select(Transfer.medicine_id, Transfer.from_id, Transfer.to_id)
            .where(Transfer.status == "rejected")
        )
    }
    return propose_transfers(positions, rejected)


def _find(db: Session, decision: Decision) -> dict:
    wanted = (decision.medicine_id, decision.from_id, decision.to_id, decision.quantity)
    for p in current_proposals(db, load_positions(db)):
        if (p["medicine_id"], p["from_id"], p["to_id"], p["quantity"]) == wanted:
            return p
    raise StaleProposal


def _move_stock(db: Session, decision: Decision, proposal: dict) -> None:
    """Simulation: stock moves immediately; a real system would track it in transit."""
    today = date.today()
    for amount, days_left in proposal["batches"]:
        candidates = db.scalars(select(Batch).where(
            Batch.facility_id == decision.from_id,
            Batch.medicine_id == decision.medicine_id,
            Batch.quantity >= amount,
        )).all()
        batch = next(b for b in candidates if (b.expiry_date - today).days == days_left)
        batch.quantity -= amount
        db.add(Batch(facility_id=decision.to_id, medicine_id=decision.medicine_id,
                     quantity=amount, expiry_date=batch.expiry_date))


def decide(db: Session, decision: Decision, status: str) -> None:
    """status is 'approved' or 'rejected'. Stock and audit record save together."""
    with _decision_lock:
        proposal = _find(db, decision)
        if status == "approved":
            _move_stock(db, decision, proposal)
        db.add(Transfer(**decision.model_dump(), status=status, decided_on=date.today()))
        db.commit()
