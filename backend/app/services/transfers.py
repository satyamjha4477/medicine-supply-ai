"""Current proposals, transfer decisions, in-transit tracking, and supplier orders."""

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import REJECTION_COOLDOWN_DAYS
from ..database import db_write_lock
from ..models import Batch, Medicine, PurchaseOrder, Transfer
from ..schemas import Decision
from .analysis import Positions, load_positions
from .procurement import pending_order_totals, purchase_plan
from .redistribution import propose_transfers


class StaleProposal(Exception):
    """The requested transfer or order is not one the system currently proposes."""


def current_proposals(
    db: Session,
    positions: Positions,
    *,
    medicine_id: int | None = None,
    today: date | None = None,
) -> list[dict]:
    """Compute active transfer proposals while excluding routes in rejection cooldown."""
    today = today or date.today()
    cutoff = today - timedelta(days=REJECTION_COOLDOWN_DAYS)
    query = select(Transfer.medicine_id, Transfer.from_id, Transfer.to_id).where(
        Transfer.status == "rejected", Transfer.decided_on >= cutoff
    )
    if medicine_id is not None:
        query = query.where(Transfer.medicine_id == medicine_id)
    rejected = {tuple(row) for row in db.execute(query)}
    return propose_transfers(positions, rejected)


def _find_transfer(db: Session, decision: Decision, today: date) -> dict:
    wanted = (decision.medicine_id, decision.from_id, decision.to_id, decision.quantity)
    positions = load_positions(db, medicine_id=decision.medicine_id, today=today)
    for p in current_proposals(db, positions, medicine_id=decision.medicine_id, today=today):
        if (p["medicine_id"], p["from_id"], p["to_id"], p["quantity"]) == wanted:
            return p
    raise StaleProposal


def _move_stock_to_transit(
    db: Session, decision: Decision, proposal: dict, arrival_date: date
) -> None:
    """Deduct exact donor Batch IDs, remove empty rows, and schedule receiver arrival."""
    for batch_id, amount, _days_left in proposal["batches"]:
        batch = db.scalars(
            select(Batch).where(
                Batch.id == batch_id,
                Batch.facility_id == decision.from_id,
                Batch.medicine_id == decision.medicine_id,
                Batch.quantity >= amount,
            )
        ).first()
        if batch is None:
            raise StaleProposal

        expiry_date = batch.expiry_date
        batch.quantity -= amount
        if batch.quantity == 0:
            db.delete(batch)

        # Merge into an existing matching destination lot to prevent table bloat.
        existing = db.scalars(
            select(Batch).where(
                Batch.facility_id == decision.to_id,
                Batch.medicine_id == decision.medicine_id,
                Batch.expiry_date == expiry_date,
                Batch.available_on == arrival_date,
            )
        ).first()
        if existing:
            existing.quantity += amount
        else:
            db.add(
                Batch(
                    facility_id=decision.to_id,
                    medicine_id=decision.medicine_id,
                    quantity=amount,
                    expiry_date=expiry_date,
                    available_on=arrival_date,
                )
            )


def decide(
    db: Session,
    decision: Decision,
    status: str,
    *,
    actor: str | None = None,
    reason: str | None = None,
) -> dict:
    """Record an approve (in_transit) or reject decision atomically."""
    with db_write_lock:
        today = date.today()
        proposal = _find_transfer(db, decision, today)
        transit_days = proposal["transit_days"]
        arrival_date = today + timedelta(days=transit_days) if status == "approved" else None
        recorded_status = "in_transit" if status == "approved" else "rejected"

        if status == "approved":
            _move_stock_to_transit(db, decision, proposal, arrival_date)

        transfer = Transfer(
            medicine_id=decision.medicine_id,
            from_id=decision.from_id,
            to_id=decision.to_id,
            quantity=decision.quantity,
            status=recorded_status,
            transit_days=transit_days,
            arrival_date=arrival_date,
            decided_by=actor or decision.decided_by,
            decided_on=today,
            reason=reason,
        )
        db.add(transfer)
        db.commit()
        return {"id": transfer.id, "status": recorded_status, "arrival_date": arrival_date}


def mark_transfer_received(db: Session, transfer_id: int) -> dict:
    """Mark an in-transit transfer as arrived and make its stock immediately available."""
    with db_write_lock:
        today = date.today()
        transfer = db.get(Transfer, transfer_id)
        if not transfer or transfer.status != "in_transit":
            raise StaleProposal

        # Make matching in-transit batches available immediately.
        incoming = db.scalars(
            select(Batch).where(
                Batch.facility_id == transfer.to_id,
                Batch.medicine_id == transfer.medicine_id,
                Batch.available_on == transfer.arrival_date,
            )
        ).all()
        for batch in incoming:
            batch.available_on = None

        transfer.status = "received"
        transfer.arrival_date = today
        db.commit()
        return {"id": transfer.id, "status": "received"}


def place_purchase_order(
    db: Session,
    facility_id: int,
    medicine_id: int,
    quantity: int,
    ordered_by: str,
) -> dict:
    """Verify a current procurement recommendation and record an open PurchaseOrder."""
    with db_write_lock:
        today = date.today()
        positions = load_positions(db, medicine_id=medicine_id, today=today)
        pending = pending_order_totals(db, medicine_id=medicine_id)
        plan = purchase_plan(positions, pending)
        match = next(
            (
                row
                for row in plan
                if (row["facility_id"], row["medicine_id"], row["order_quantity"])
                == (facility_id, medicine_id, quantity)
            ),
            None,
        )
        if not match:
            raise StaleProposal

        medicine = db.get(Medicine, medicine_id)
        expected = today + timedelta(days=medicine.lead_time_days)
        order = PurchaseOrder(
            facility_id=facility_id,
            medicine_id=medicine_id,
            quantity=quantity,
            status="ordered",
            ordered_by=ordered_by,
            ordered_on=today,
            expected_arrival=expected,
        )
        db.add(order)
        db.commit()
        return {"id": order.id, "status": "ordered", "expected_arrival": expected}
