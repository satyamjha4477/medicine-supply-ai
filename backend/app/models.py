"""Table definitions. One class = one table."""

from datetime import date

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Facility(Base):
    """Healthcare facility with 2D map coordinates used for transfer distance."""

    __tablename__ = "facilities"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    # Position on a simple map in km, used for transport distance.
    x_km: Mapped[float]
    y_km: Mapped[float]


class Medicine(Base):
    """Tracked essential medicine and its supplier replenishment lead time."""

    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    # Days between ordering from a supplier and receiving the stock.
    lead_time_days: Mapped[int]


class Batch(Base):
    """Stock is stored per batch because each batch has its own expiry and arrival date."""

    __tablename__ = "batches"
    __table_args__ = (Index("ix_batches_med_fac_qty", "medicine_id", "facility_id", "quantity"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    quantity: Mapped[int]
    expiry_date: Mapped[date]
    # None or <= today means on-hand; future date means currently in transit.
    available_on: Mapped[date | None] = mapped_column(default=None)


class Consumption(Base):
    """Units used per day. The forecast learns demand level, trend, and volatility from this."""

    __tablename__ = "consumption"
    __table_args__ = (
        Index("ix_consumption_day", "day"),
        Index("ix_consumption_med_day", "medicine_id", "day"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    day: Mapped[date]
    quantity: Mapped[int]


class Transfer(Base):
    """Every approve, receive, or reject decision, kept as an audit trail."""

    __tablename__ = "transfers"
    __table_args__ = (
        Index("ix_transfers_status_route", "status", "medicine_id", "from_id", "to_id"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    from_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    to_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    quantity: Mapped[int]
    status: Mapped[str]  # "in_transit", "received", or "rejected"
    transit_days: Mapped[int] = mapped_column(default=1)
    arrival_date: Mapped[date | None] = mapped_column(default=None)
    decided_by: Mapped[str]
    decided_on: Mapped[date]
    reason: Mapped[str | None] = mapped_column(default=None)


class PurchaseOrder(Base):
    """Approved supplier orders, preventing duplicate procurement alerts."""

    __tablename__ = "purchase_orders"
    __table_args__ = (Index("ix_po_status_fac_med", "status", "facility_id", "medicine_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    quantity: Mapped[int]
    status: Mapped[str]  # "ordered" or "received"
    ordered_by: Mapped[str]
    ordered_on: Mapped[date]
    expected_arrival: Mapped[date]
