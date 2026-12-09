"""Matches facilities that are short with facilities that can spare on-hand stock."""

import math

from ..config import (
    DONOR_KEEP_DAYS,
    MAX_DISTANCE_KM,
    TARGET_COVER_DAYS,
    TRANSPORT_KM_PER_DAY,
)
from .analysis import Position, Positions, distance_km
from .forecast import BatchSlot, simulate


def _insert_sorted(batches: list[BatchSlot], item: BatchSlot) -> list[BatchSlot]:
    """Insert one BatchSlot into an already-sorted list in O(B) without re-sorting."""
    key = (item.days_left, item.arrives_in)
    result = list(batches)
    for idx, existing in enumerate(result):
        if (existing.days_left, existing.arrives_in) > key:
            result.insert(idx, item)
            return result
    result.append(item)
    return result


def _on_hand(batches: list[BatchSlot]) -> list[BatchSlot]:
    return [b for b in batches if b.arrives_in == 0 and b.quantity > 0]


def surplus(position: Position) -> int:
    """Spare on-hand units: usable stock above the donor's reserve, plus likely waste."""
    on_hand = _on_hand(position.batches)
    sim = simulate(on_hand, position.rate, pre_sorted=True)
    spare = sim.usable - position.rate * DONOR_KEEP_DAYS
    return max(0, math.floor(spare)) + sim.total_waste


def _largest_usable(
    have: list[BatchSlot], rate: float, limit: int, days_left: int, transit: int
) -> int:
    """Most units (up to limit) the receiver can take without creating waste."""
    base = simulate(have, rate, pre_sorted=True).total_waste
    low, high = 0, limit
    while low < high:
        middle = (low + high + 1) // 2
        candidate = _insert_sorted(
            have, BatchSlot(id=None, quantity=middle, days_left=days_left, arrives_in=transit)
        )
        if simulate(candidate, rate, pre_sorted=True).total_waste <= base:
            low = middle
        else:
            high = middle - 1
    return low


def pick_batches(
    donor_batches: list[BatchSlot],
    received: list[BatchSlot],
    rate: float,
    wanted: int,
    transit: int,
) -> list[tuple[int | None, int, int]]:
    """Take earliest-expiring on-hand stock first. Returns (batch_id, amount, days_left)."""
    picked: list[tuple[int | None, int, int]] = []
    have = sorted(received, key=lambda b: (b.days_left, b.arrives_in))
    for batch in sorted(donor_batches, key=lambda b: (b.days_left, b.arrives_in)):
        if wanted <= 0 or batch.arrives_in > 0 or batch.quantity <= 0:
            continue
        if batch.days_left <= transit:
            continue
        amount = _largest_usable(have, rate, min(wanted, batch.quantity), batch.days_left, transit)
        if amount:
            picked.append((batch.id, amount, batch.days_left))
            have = _insert_sorted(
                have,
                BatchSlot(id=None, quantity=amount, days_left=batch.days_left, arrives_in=transit),
            )
            wanted -= amount
    return picked


def _remove(batches: list[BatchSlot], picked: list[tuple[int | None, int, int]]) -> list[BatchSlot]:
    remaining = list(batches)
    for batch_id, amount, days_left in picked:
        for idx, b in enumerate(remaining):
            matches = (batch_id is not None and b.id == batch_id) or (
                batch_id is None and b.days_left == days_left and b.arrives_in == 0
            )
            if matches and b.quantity >= amount:
                new_qty = b.quantity - amount
                if new_qty == 0:
                    remaining.pop(idx)
                else:
                    remaining[idx] = BatchSlot(
                        id=b.id, quantity=new_qty, days_left=b.days_left, arrives_in=b.arrives_in
                    )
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
        if need <= 0:
            continue
        donors = [
            p for k, p in positions.items() if k[1] == medicine.id and available.get(k, 0) > 0
        ]
        # Donors with stock about to be wasted first, then the nearest.
        donors.sort(
            key=lambda p: (
                p.result.total_waste == 0,
                distance_km(p.facility, receiver.facility),
            )
        )
        received = list(receiver.batches)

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
            picked = pick_batches(donor_stock[donor.key], received, receiver.rate, wanted, transit)
            quantity = sum(amount for _, amount, _ in picked)
            if not quantity:
                continue

            waste_before = simulate(
                _on_hand(donor_stock[donor.key]), donor.rate, pre_sorted=True
            ).total_waste
            donor_stock[donor.key] = _remove(donor_stock[donor.key], picked)
            waste_after = simulate(
                _on_hand(donor_stock[donor.key]), donor.rate, pre_sorted=True
            ).total_waste

            for _, amount, days_left in picked:
                received = _insert_sorted(
                    received,
                    BatchSlot(id=None, quantity=amount, days_left=days_left, arrives_in=transit),
                )
            need -= quantity
            available[donor.key] -= quantity
            after_sim = simulate(received, receiver.rate, pre_sorted=True)

            proposals.append(
                {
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
                    "receiver_days_after": round(after_sim.cover, 1),
                    "waste_avoided": max(0, waste_before - waste_after),
                    "arrives_after_stockout": transit > receiver.result.cover,
                    "batches": picked,
                }
            )
    return proposals
