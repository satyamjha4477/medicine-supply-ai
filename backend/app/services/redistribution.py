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
    """Filter down to positive-quantity batches currently on hand."""
    return [batch for batch in batches if batch.arrives_in == 0 and batch.quantity > 0]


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
    have = sorted(received, key=lambda batch: (batch.days_left, batch.arrives_in))
    for batch in sorted(donor_batches, key=lambda item: (item.days_left, item.arrives_in)):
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
    """Subtract allocated batch quantities from a donor's in-memory batch list."""
    remaining = list(batches)
    for batch_id, amount, days_left in picked:
        for idx, batch in enumerate(remaining):
            matches = (batch_id is not None and batch.id == batch_id) or (
                batch_id is None and batch.days_left == days_left and batch.arrives_in == 0
            )
            if matches and batch.quantity >= amount:
                new_qty = batch.quantity - amount
                if new_qty == 0:
                    remaining.pop(idx)
                else:
                    remaining[idx] = BatchSlot(
                        id=batch.id,
                        quantity=new_qty,
                        days_left=batch.days_left,
                        arrives_in=batch.arrives_in,
                    )
                break
    return remaining


def _rank_donors(
    positions: Positions,
    medicine_id: int,
    available: dict[tuple[int, int], int],
    receiver: Position,
) -> list[Position]:
    """Sort eligible donors with expiring surplus first, then by shortest distance."""
    donors = [
        position
        for key, position in positions.items()
        if key[1] == medicine_id and available.get(key, 0) > 0
    ]
    donors.sort(
        key=lambda position: (
            position.result.total_waste == 0,
            distance_km(position.facility, receiver.facility),
        )
    )
    return donors


def _apply_transfer(
    donor: Position,
    receiver: Position,
    donor_stock: dict[tuple[int, int], list[BatchSlot]],
    received: list[BatchSlot],
    picked: list[tuple[int | None, int, int]],
    distance: float,
    transit: int,
) -> tuple[dict, list[BatchSlot]]:
    """Update donor/receiver stock in memory and build the transfer proposal payload."""
    waste_before = simulate(
        _on_hand(donor_stock[donor.key]), donor.rate, pre_sorted=True
    ).total_waste
    donor_stock[donor.key] = _remove(donor_stock[donor.key], picked)
    waste_after = simulate(
        _on_hand(donor_stock[donor.key]), donor.rate, pre_sorted=True
    ).total_waste

    updated_received = received
    for _, amount, days_left in picked:
        updated_received = _insert_sorted(
            updated_received,
            BatchSlot(id=None, quantity=amount, days_left=days_left, arrives_in=transit),
        )
    after_sim = simulate(updated_received, receiver.rate, pre_sorted=True)
    quantity = sum(amount for _, amount, _ in picked)

    proposal = {
        "medicine_id": receiver.medicine.id,
        "from_id": donor.facility.id,
        "to_id": receiver.facility.id,
        "medicine": receiver.medicine.name,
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
    return proposal, updated_received


def propose_transfers(positions: Positions, rejected: set) -> list[dict]:
    """Greedy matching: the most urgent shortage is served first."""
    proposals: list[dict] = []
    available = {key: surplus(pos) for key, pos in positions.items() if pos.status == "ok"}
    donor_stock = {key: list(pos.batches) for key, pos in positions.items()}
    urgent_positions = sorted(
        (pos for pos in positions.values() if pos.status != "ok"),
        key=lambda pos: pos.result.cover,
    )

    for receiver in urgent_positions:
        medicine = receiver.medicine
        need = math.ceil(receiver.rate * TARGET_COVER_DAYS - receiver.result.usable)
        if need <= 0:
            continue
        received = list(receiver.batches)

        for donor in _rank_donors(positions, medicine.id, available, receiver):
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

            proposal, received = _apply_transfer(
                donor, receiver, donor_stock, received, picked, distance, transit
            )
            need -= quantity
            available[donor.key] -= quantity
            proposals.append(proposal)
    return proposals
