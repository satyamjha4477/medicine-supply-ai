"""Table definitions. One class = one table."""
from datetime import date

from sqlalchemy import ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


class Facility(Base):
    __tablename__ = "facilities"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    # Position on a simple map in km, used later for transport distance.
    x_km: Mapped[float]
    y_km: Mapped[float]


class Medicine(Base):
    __tablename__ = "medicines"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    # Days between ordering from a supplier and receiving the stock.
    lead_time_days: Mapped[int]


class Batch(Base):
    """Stock is stored per batch because each batch has its own expiry date."""
    __tablename__ = "batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    quantity: Mapped[int]
    expiry_date: Mapped[date]


class Consumption(Base):
    """Units used per day. The forecast will learn from this."""
    __tablename__ = "consumption"
    __table_args__ = (Index("ix_consumption_day", "day"),)  # forecasts filter by day
    id: Mapped[int] = mapped_column(primary_key=True)
    facility_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    day: Mapped[date]
    quantity: Mapped[int]


class Transfer(Base):
    """Every approve or reject decision, kept as an audit trail."""
    __tablename__ = "transfers"
    id: Mapped[int] = mapped_column(primary_key=True)
    medicine_id: Mapped[int] = mapped_column(ForeignKey("medicines.id"))
    from_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    to_id: Mapped[int] = mapped_column(ForeignKey("facilities.id"))
    quantity: Mapped[int]
    status: Mapped[str]  # "approved" or "rejected"
    decided_by: Mapped[str]
    decided_on: Mapped[date]
