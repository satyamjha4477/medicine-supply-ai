"""Creates the simulated data. A function, so a reset endpoint can reuse it later."""

import random
from datetime import date, timedelta

from sqlalchemy import insert
from sqlalchemy.orm import Session

from ..database import Base, SessionLocal, db_write_lock, engine
from ..models import Batch, Consumption, Facility, Medicine, PurchaseOrder, Transfer

HISTORY_DAYS = 180

FACILITIES = [
    ("Facility A", 0, 0),
    ("Facility B", 12, 5),
    ("Facility C", 20, 18),
    ("Facility D", 35, 8),
    ("Facility E", 8, 30),
]

# (name, supplier lead time in days)
MEDICINES = [
    ("Medicine X", 7),
    ("Medicine Y", 5),
    ("Medicine Z", 6),
    ("Paracetamol 500mg", 4),
    ("Amoxicillin 250mg", 7),
    ("Metformin 500mg", 6),
    ("Amlodipine 5mg", 6),
    ("ORS Sachet", 3),
    ("Insulin Vial", 10),
    ("Azithromycin 500mg", 7),
    ("Cetirizine 10mg", 4),
    ("Omeprazole 20mg", 5),
    ("Salbutamol Inhaler", 8),
    ("Ibuprofen 400mg", 4),
    ("Atorvastatin 10mg", 6),
]

# Hand-written demo scenario.
# (facility, medicine) -> (daily usage pattern, [(quantity, days until expiry)])
SCENARIO = {
    # A: 5 units, 1.25 a day on average -> about 4 days left.
    ("Facility A", "Medicine X"): ([1, 1, 1, 2], [(5, 120)]),
    # B: 100 units, 3 a day. 40 expire in 10 days but only about 30 can be used.
    ("Facility B", "Medicine X"): ([3], [(40, 10), (60, 200)]),
    ("Facility C", "Medicine X"): ([1], [(20, 150)]),
    ("Facility A", "Medicine Y"): ([2], [(80, 180)]),
    ("Facility B", "Medicine Y"): ([1], [(10, 160)]),
    ("Facility C", "Medicine Y"): ([1], [(15, 170)]),
    ("Facility A", "Medicine Z"): ([1], [(20, 140)]),
    ("Facility B", "Medicine Z"): ([1], [(15, 130)]),
    ("Facility C", "Medicine Z"): ([2], [(120, 90)]),
}

# A demand spike: usage doubles in the last 28 days.
SPIKE = ("Facility D", "ORS Sachet")


def _clear_existing_data(db: Session) -> None:
    """Remove existing rows in foreign-key dependency order."""
    for table in (PurchaseOrder, Transfer, Consumption, Batch, Medicine, Facility):
        db.query(table).delete()


def _plan_facility_medicine(
    facility_name: str, medicine_name: str, rng: random.Random
) -> tuple[list[int], list[tuple[int, int]]]:
    """Build 180-day usage history and initial stock batches for one facility-medicine pair."""
    scenario = SCENARIO.get((facility_name, medicine_name))
    if scenario:
        pattern, batches = scenario
        usage = [pattern[i % len(pattern)] for i in range(HISTORY_DAYS)]
        return usage, batches

    if (facility_name, medicine_name) == SPIKE:
        usage = [4] * (HISTORY_DAYS - 28) + [8] * 28
        return usage, [(32, 200)]

    rate = rng.randint(2, 12)
    usage = [max(0, round(rng.gauss(rate, rate * 0.25))) for _ in range(HISTORY_DAYS)]
    stock = rate * rng.randint(3, 60)  # 3 to 60 days of cover
    first = stock // 3
    batches = [
        (first, rng.randint(15, 90)),
        (stock - first, rng.randint(120, 365)),
    ]
    return usage, batches


def _insert_pair_records(
    db: Session,
    facility_id: int,
    medicine_id: int,
    today: date,
    usage: list[int],
    batches: list[tuple[int, int]],
) -> None:
    """Insert historical daily consumption and starting inventory batches for one pair."""
    db.execute(
        insert(Consumption),
        [
            {
                "facility_id": facility_id,
                "medicine_id": medicine_id,
                "day": today - timedelta(days=HISTORY_DAYS - idx),
                "quantity": quantity,
            }
            for idx, quantity in enumerate(usage)
        ],
    )
    for quantity, days_left in batches:
        db.add(
            Batch(
                facility_id=facility_id,
                medicine_id=medicine_id,
                quantity=quantity,
                expiry_date=today + timedelta(days=days_left),
                available_on=None,
            )
        )


def seed_database() -> None:
    """Delete everything and rebuild it with dates relative to today."""
    rng = random.Random(42)  # fixed seed: the same random numbers every run
    today = date.today()

    with db_write_lock:
        Base.metadata.create_all(engine)

        # One transaction: if anything fails, the old data stays as it was.
        with SessionLocal.begin() as db:
            _clear_existing_data(db)

            facilities = [
                Facility(name=name, x_km=x_km, y_km=y_km) for name, x_km, y_km in FACILITIES
            ]
            medicines = [Medicine(name=name, lead_time_days=days) for name, days in MEDICINES]
            db.add_all(facilities + medicines)
            db.flush()

            for facility in facilities:
                for medicine in medicines:
                    usage, batches = _plan_facility_medicine(facility.name, medicine.name, rng)
                    _insert_pair_records(db, facility.id, medicine.id, today, usage, batches)
