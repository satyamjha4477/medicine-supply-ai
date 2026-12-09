"""Request and response schemas accepted and returned by the API."""

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class LoginRequest(StrictRequest):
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
    status: Literal["ok"]


class UserInfo(BaseModel):
    username: str
    name: str
    role: Literal["viewer", "approver", "admin"]


class AuthMeResponse(BaseModel):
    authenticated: bool
    user: UserInfo | None = None
    demo_mode: bool


class ShortageRow(BaseModel):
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
    quantity: int
    expires_in_days: int


class TransferProposalRow(BaseModel):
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
    facility: str
    medicine: str
    quantity: int
    expires_in_days: int
    likely_wasted: int
    action: str


class ProcurementRow(BaseModel):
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
    id: int
    facility: str
    medicine: str
    quantity: int
    status: Literal["ordered", "received"]
    ordered_by: str
    ordered_on: date
    expected_arrival: date


class DashboardResponse(BaseModel):
    shortages: list[ShortageRow]
    transfers: list[TransferProposalRow]
    expiry: list[ExpiryRow]
    procurement: list[ProcurementRow]
    history: list[HistoryRow]
    open_orders: list[OpenOrderRow]
    demo_mode: bool


class InventoryRow(BaseModel):
    facility: str
    medicine: str
    on_hand: int
    in_transit: int
    stock: int
    earliest_expiry: date


class ExplanationResponse(BaseModel):
    text: str
    source: Literal["gemini", "rules"]


class DecisionResponse(BaseModel):
    id: int
    status: Literal["in_transit", "received", "rejected"]
    arrival_date: date | None = None


class PurchaseOrderResponse(BaseModel):
    id: int
    status: Literal["ordered"]
    expected_arrival: date


class StatusResponse(BaseModel):
    status: str
