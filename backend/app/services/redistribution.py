"""Matches facilities that are short with facilities that can spare stock."""
import math

from ..config import (
    DONOR_KEEP_DAYS,
    MAX_DISTANCE_KM,
    TARGET_COVER_DAYS,
    TRANSPORT_KM_PER_DAY,
)
from .analysis import Position, Positions, distance_km
from .forecast import Batch, simulate


def surplus(position: Position) -> int:
    """Spare units: usable stock above the donor's reserve, plus likely waste."""
    spare = position.result.usable - position.rate * DONOR_KEEP_DAYS
    return max(0, math.floor(spare)) + position.result.total_waste


def _largest_usable(have: list[Batch], rate: float, limit: int, days_left: int) -> int:
    """Most units (up to limit) the receiver can take without creating waste.

    Waste never falls when more stock is added, so a binary search is enough.
    """
    base = simulate(have, rate).total_waste
    low, high = 0, limit
    while low < high:
        middle = (low + high + 1) // 2
        if simulate(have + [(middle, days_left)], rate).total_waste <= base:
            low = middle
        else:
            high = middle - 1
    return low


def pick_batches(
    donor_batches: list[Batch], received: list[Batch], rate: float, wanted: int, transit: int
) -> list[Batch]:
    """Take earliest-expiring stock first. Returns (amount, donor days_left)."""
    picked: list[Batch] = []
    for quantity, days_left in sorted(donor_batches, key=lambda batch: batch[1]):
        if wanted <= 0 or days_left <= transit:
            continue
        have = received + [(amount, days - transit) for amount, days in picked]
        amount = _largest_usable(have, rate, min(wanted, quantity), days_left - transit)
        if amount:
            picked.append((amount, days_left))
            wanted -= amount
    return picked


def _remove(batches: list[Batch], picked: list[Batch]) -> list[Batch]:
    remaining = list(batches)
    for amount, days_left in picked:
        for index, (quantity, days) in enumerate(remaining):
            if days == days_left and quantity >= amount:
                remaining[index] = (quantity - amount, days)
                break
    return remaining


def propose_transfers(positions: Positions, rejected: set) -> list[dict]:
    """Greedy matching: the most urgent shortage is served first."""
    proposals = []
    available = {k: surplus(p) for k, p in positions.items() if p.status == "ok"}
    donor_stock = {k: list(p.batches) for k, p in positions.items()}
    short = sorted(
        (p for p in positions.values() if p.status != "ok"), key=lambda p: p.result.cover
    )

    for receiver in short:
        medicine = receiver.medicine
        need = math.ceil(receiver.rate * TARGET_COVER_DAYS - receiver.result.usable)
        donors = [
            p for k, p in positions.items() if k[1] == medicine.id and available.get(k, 0) > 0
        ]
        # Donors with stock about to be wasted first, then the nearest.
        donors.sort(key=lambda p: (
            p.result.total_waste == 0, distance_km(p.facility, receiver.facility)
        ))
        received = list(receiver.batches)
        arriving: list[Batch] = []

        for donor in donors:
            if need <= 0:
                break
            if (medicine.id, donor.facility.id, receiver.facility.id) in rejected:
                continue
            distance = distance_km(donor.facility, receiver.facility)
            transit = max(1, math.ceil(distance / TRANSPORT_KM_PER_DAY))
            if distance > MAX_DISTANCE_KM or transit >= medicine.lead_time_days:
                continue  # too far, or no faster than ordering from the supplier

            wanted = min(need, available[donor.key])
            picked = pick_batches(
                donor_stock[donor.key], received, receiver.rate, wanted, transit
            )
            quantity = sum(amount for amount, _ in picked)
            if not quantity:
                continue

            waste_before = simulate(donor_stock[donor.key], donor.rate).total_waste
            donor_stock[donor.key] = _remove(donor_stock[donor.key], picked)
            waste_after = simulate(donor_stock[donor.key], donor.rate).total_waste
            new_stock = [(amount, days - transit) for amount, days in picked]
            received += new_stock
            arriving += new_stock
            need -= quantity
            available[donor.key] -= quantity

            proposals.append({
                "medicine_id": medicine.id,
                "from_id": donor.facility.id,
                "to_id": receiver.facility.id,
                "medicine": medicine.name,
                "from": donor.facility.name,
                "to": receiver.facility.name,
                "quantity": quantity,
                "distance_km": round(distance, 1),
                "transit_days": transit,
                "receiver_days_before": round(receiver.result.cover, 1),
                "receiver_days_after": round(
                    simulate(receiver.batches + arriving, receiver.rate).cover, 1
                ),
                "waste_avoided": max(0, waste_before - waste_after),
                "arrives_after_stockout": transit > receiver.result.cover,
                "batches": picked,
            })
    return proposals
