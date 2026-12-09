"""HTTP endpoints for forecasting, redistribution, procurement, and audit history."""

import hmac
import os
from datetime import date

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import User, current_user_optional, require_approver
from ..database import get_db
from ..models import Facility, Medicine, PurchaseOrder, Transfer
from ..schemas import (
    DashboardResponse,
    Decision,
    DecisionResponse,
    ExplanationResponse,
    PurchaseOrderRequest,
    PurchaseOrderResponse,
    StatusResponse,
)
from ..security import RateLimit, require_csrf
from ..services.analysis import expiry_rows, load_positions, shortage_rows
from ..services.explain import explain, template_explanation
from ..services.procurement import pending_order_totals, purchase_plan
from ..services.seed import seed_database
from ..services.transfers import (
    StaleProposal,
    current_proposals,
    decide,
    mark_transfer_received,
    place_purchase_order,
)

router = APIRouter()
dashboard_limit = RateLimit(120)
explain_limit = RateLimit(30)
write_limit = RateLimit(60)
reset_limit = RateLimit(20)


def demo_mode() -> bool:
    """Return True when DEMO_MODE is enabled in the environment."""
    return os.getenv("DEMO_MODE") == "true"


def _sanitize_proposal(proposal: dict) -> dict:
    """Replace internal (batch_id, qty, days_left) tuples with public lot summaries."""
    clean = {k: v for k, v in proposal.items() if k != "batches"}
    clean["lots"] = [
        {"quantity": qty, "expires_in_days": days_left}
        for _batch_id, qty, days_left in proposal.get("batches", [])
    ]
    return clean


def decision_history(db: Session) -> list[dict]:
    """Return the 50 most recent transfer decisions with facility and medicine names."""
    facilities = dict(db.execute(select(Facility.id, Facility.name)).all())
    medicines = dict(db.execute(select(Medicine.id, Medicine.name)).all())
    rows = db.scalars(select(Transfer).order_by(Transfer.id.desc()).limit(50))
    return [
        {
            "id": t.id,
            "medicine": medicines[t.medicine_id],
            "from": facilities[t.from_id],
            "to": facilities[t.to_id],
            "quantity": t.quantity,
            "status": t.status,
            "transit_days": t.transit_days,
            "arrival_date": t.arrival_date,
            "decided_by": t.decided_by,
            "decided_on": t.decided_on,
            "reason": t.reason,
        }
        for t in rows
    ]


def open_purchase_orders(db: Session) -> list[dict]:
    """Return up to 50 open supplier purchase orders awaiting delivery."""
    facilities = dict(db.execute(select(Facility.id, Facility.name)).all())
    medicines = dict(db.execute(select(Medicine.id, Medicine.name)).all())
    rows = db.scalars(
        select(PurchaseOrder)
        .where(PurchaseOrder.status == "ordered")
        .order_by(PurchaseOrder.id.desc())
        .limit(50)
    )
    return [
        {
            "id": po.id,
            "facility": facilities[po.facility_id],
            "medicine": medicines[po.medicine_id],
            "quantity": po.quantity,
            "status": po.status,
            "ordered_by": po.ordered_by,
            "ordered_on": po.ordered_on,
            "expected_arrival": po.expected_arrival,
        }
        for po in rows
    ]


@router.get(
    "/dashboard",
    response_model=DashboardResponse,
    dependencies=[Depends(dashboard_limit)],
)
def dashboard(db: Session = Depends(get_db)) -> dict:
    """Return shortages, transfer proposals, expiry risks, procurement plan, and history."""
    today = date.today()
    positions = load_positions(db, today=today)
    pending = pending_order_totals(db)
    proposals = [_sanitize_proposal(p) for p in current_proposals(db, positions, today=today)]
    return {
        "shortages": shortage_rows(positions),
        "transfers": proposals,
        "expiry": expiry_rows(positions),
        "procurement": purchase_plan(positions, pending),
        "history": decision_history(db),
        "open_orders": open_purchase_orders(db),
        "demo_mode": demo_mode(),
    }


@router.get(
    "/explain/{facility_id}/{medicine_id}",
    response_model=ExplanationResponse,
    dependencies=[Depends(explain_limit)],
)
async def explain_shortage(
    facility_id: int, medicine_id: int, db: Session = Depends(get_db)
) -> dict:
    """Explain one predicted shortage using deterministic facts or Gemini rewording."""
    today = date.today()
    positions = load_positions(db, medicine_id=medicine_id, today=today)
    key = (facility_id, medicine_id)
    position = positions.get(key)
    if not position or position.status == "ok":
        raise HTTPException(404, "No predicted shortage for this item")

    others = [p.facility.name for k, p in positions.items() if k != key and p.status != "ok"]
    transfers = [
        t
        for t in current_proposals(db, positions, medicine_id=medicine_id, today=today)
        if t["to_id"] == facility_id
    ]
    pending = pending_order_totals(db, medicine_id=medicine_id)
    order = next(
        (o for o in purchase_plan(positions, pending) if o["facility_id"] == facility_id),
        None,
    )
    return await explain(template_explanation(position, others, transfers, order))


def _record(db: Session, decision: Decision, status: str, user: User) -> dict:
    try:
        return decide(db, decision, status, actor=user.name, reason=decision.reason)
    except StaleProposal as error:
        raise HTTPException(409, "This proposal is out of date. Refresh the page.") from error


@router.post(
    "/transfers/approve",
    response_model=DecisionResponse,
    dependencies=[Depends(write_limit), Depends(require_csrf)],
)
def approve(
    decision: Decision,
    user: User = Depends(require_approver),
    db: Session = Depends(get_db),
) -> dict:
    """Approve a proposed inter-facility transfer and move stock into transit."""
    return _record(db, decision, "approved", user)


@router.post(
    "/transfers/reject",
    response_model=DecisionResponse,
    dependencies=[Depends(write_limit), Depends(require_csrf)],
)
def reject(
    decision: Decision,
    user: User = Depends(require_approver),
    db: Session = Depends(get_db),
) -> dict:
    """Reject a proposed transfer with a mandatory reason and start a cooldown window."""
    return _record(db, decision, "rejected", user)


@router.post(
    "/transfers/{transfer_id}/receive",
    response_model=DecisionResponse,
    dependencies=[Depends(write_limit), Depends(require_csrf)],
)
def receive_transfer(
    transfer_id: int,
    _user: User = Depends(require_approver),
    db: Session = Depends(get_db),
) -> dict:
    """Mark an in-transit transfer as received so its batches become available on hand."""
    try:
        return mark_transfer_received(db, transfer_id)
    except StaleProposal as error:
        raise HTTPException(409, "Transfer is not currently in transit.") from error


@router.post(
    "/procurement/order",
    response_model=PurchaseOrderResponse,
    dependencies=[Depends(write_limit), Depends(require_csrf)],
)
def create_purchase_order(
    body: PurchaseOrderRequest,
    user: User = Depends(require_approver),
    db: Session = Depends(get_db),
) -> dict:
    """Record a supplier purchase order matching a current procurement recommendation."""
    try:
        return place_purchase_order(
            db, body.facility_id, body.medicine_id, body.quantity, user.name
        )
    except StaleProposal as error:
        raise HTTPException(
            409, "This purchase recommendation is out of date. Refresh the page."
        ) from error


@router.post(
    "/demo/reset",
    response_model=StatusResponse,
    dependencies=[Depends(reset_limit), Depends(require_csrf)],
)
def reset_demo(
    user: User | None = Depends(current_user_optional),
    x_demo_reset_token: str | None = Header(default=None),
) -> dict:
    """Reset simulated demo data when DEMO_MODE is enabled and caller is authorized."""
    if not demo_mode():
        raise HTTPException(403, "Reset is only available in demo mode")

    configured_token = os.getenv("DEMO_RESET_TOKEN")
    token_ok = bool(
        configured_token
        and x_demo_reset_token
        and hmac.compare_digest(x_demo_reset_token, configured_token)
    )
    if not token_ok and (user is None or user.role != "admin"):
        raise HTTPException(403, "Administrator sign-in required to reset demo data.")

    seed_database()
    return {"status": "reset"}
