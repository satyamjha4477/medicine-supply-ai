"""Request and response schemas accepted and returned by the API."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    """Base request model that strips whitespace and rejects unknown fields."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class LoginRequest(StrictRequest):
    """Username and password credentials submitted for session login."""

    username: str = Field(min_length=2, max_length=40)
    password: str = Field(min_length=4, max_length=128)


class Decision(StrictRequest):
    """Approve or reject one proposed transfer. Approver identity comes from session."""

    medicine_id: int = Field(gt=0)
    from_id: int = Field(gt=0)
    to_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    reason: str | None = Field(default=None, max_length=200)


class PurchaseOrderRequest(StrictRequest):
    """Place a supplier purchase order matching a current recommendation."""

    facility_id: int = Field(gt=0)
    medicine_id: int = Field(gt=0)
    quantity: int = Field(gt=0)


class HealthResponse(BaseModel):
    """Liveness check response payload."""

    status: Literal["ok"]


class UserInfo(BaseModel):
    """Public profile and RBAC role for an authenticated user."""

    username: str
    name: str
    role: Literal["viewer", "approver", "admin"]


class AuthMeResponse(BaseModel):
    """Current session authentication state and demo mode status."""

    authenticated: bool
    user: UserInfo | None = None
    demo_mode: bool


class ShortageRow(BaseModel):
    """Predicted stockout warning or critical shortage for one facility-medicine pair."""

    facility_id: int
    medicine_id: int
    facility: str
    medicine: str
    stock: int
    in_transit: int
    daily_demand: float
    trend_percent: int
    days_left: float
    lead_time_days: int
    status: Literal["critical", "warning"]


class LotDetail(BaseModel):
    """Public summary of one source batch included in a transfer proposal."""

    quantity: int
    expires_in_days: int


class TransferProposalRow(BaseModel):
    """Recommended inter-facility stock transfer with transit and waste impact."""

    medicine_id: int
    from_id: int
    to_id: int
    medicine: str
    from_facility: str = Field(alias="from")
    to_facility: str = Field(alias="to")
    quantity: int
    distance_km: float
    transit_days: int
    receiver_days_before: float
    receiver_days_after: float
    waste_avoided: int
    arrives_after_stockout: bool
    lots: list[LotDetail]

    model_config = ConfigDict(populate_by_name=True)


class ExpiryRow(BaseModel):
    """Batch projected to waste stock or expire within the alert window."""

    facility: str
    medicine: str
    quantity: int
    expires_in_days: int
    likely_wasted: int
    action: str


class ProcurementRow(BaseModel):
    """Supplier reorder recommendation adjusted for lead time and open orders."""

    facility_id: int
    medicine_id: int
    facility: str
    medicine: str
    order_quantity: int
    lead_time_days: int
    safety_stock_days: float
    days_left: float
    urgency: Literal["urgent", "normal"]


class HistoryRow(BaseModel):
    """Recorded approve, receive, or reject decision in the transfer audit trail."""

    id: int
    medicine: str
    from_facility: str = Field(alias="from")
    to_facility: str = Field(alias="to")
    quantity: int
    status: Literal["in_transit", "received", "rejected"]
    transit_days: int
    arrival_date: date | None
    decided_by: str
    decided_on: date
    reason: str | None = None

    model_config = ConfigDict(populate_by_name=True)


class OpenOrderRow(BaseModel):
    """Open supplier purchase order awaiting delivery."""

    id: int
    facility: str
    medicine: str
    quantity: int
    status: Literal["ordered", "received"]
    ordered_by: str
    ordered_on: date
    expected_arrival: date


class DashboardResponse(BaseModel):
    """Aggregated payload powering the supply intelligence dashboard."""

    shortages: list[ShortageRow]
    transfers: list[TransferProposalRow]
    expiry: list[ExpiryRow]
    procurement: list[ProcurementRow]
    history: list[HistoryRow]
    open_orders: list[OpenOrderRow]
    demo_mode: bool


class InventoryRow(BaseModel):
    """Aggregated on-hand and in-transit stock per facility and medicine."""

    facility: str
    medicine: str
    on_hand: int
    in_transit: int
    stock: int
    earliest_expiry: date


class ExplanationResponse(BaseModel):
    """Plain-English shortage explanation and whether it came from Gemini or rules."""

    text: str
    source: Literal["gemini", "rules"]


class DecisionResponse(BaseModel):
    """Confirmation returned after approving, receiving, or rejecting a transfer."""

    id: int
    status: Literal["in_transit", "received", "rejected"]
    arrival_date: date | None = None


class PurchaseOrderResponse(BaseModel):
    """Confirmation returned after recording a supplier purchase order."""

    id: int
    status: Literal["ordered"]
    expected_arrival: date


class StatusResponse(BaseModel):
    """Generic status confirmation payload."""

    status: str
