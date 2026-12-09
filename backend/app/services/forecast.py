"""Demand forecasting (damped Holt-linear) and event-driven FEFO simulation.

Pure functions with no database access, so they are easy to test.
"""

import math
from dataclasses import dataclass

from ..config import (
    FORECAST_ALPHA,
    FORECAST_BETA,
    FORECAST_DAMPING,
    FORECAST_WINDOW_DAYS,
    MAX_SAFETY_STOCK_DAYS,
    MIN_SAFETY_STOCK_DAYS,
    SAFETY_STOCK_DAYS,
    SAFETY_Z_SCORE,
)

EPSILON = 1e-9


@dataclass(frozen=True)
class BatchSlot:
    """One batch of stock, on-hand (arrives_in == 0) or in transit (arrives_in > 0)."""

    id: int | None
    quantity: int
    days_left: int
    arrives_in: int = 0


@dataclass(frozen=True)
class Simulation:
    """Outcome of an event-driven FEFO inventory simulation."""

    cover: float | None  # days until first stockout; None if there is no demand
    usable: float  # total units used before expiry (on-hand + arriving)
    waste: list[tuple[int, int, int]]  # (quantity, days_left, units_wasted)

    @property
    def total_waste(self) -> int:
        """Total units projected to expire unused across all batches."""
        return sum(wasted for _, _, wasted in self.waste)


def daily_demand(history: list[int]) -> float:
    """Damped Holt-linear forecast over recent demand. History is oldest first."""
    recent = history[-2 * FORECAST_WINDOW_DAYS :]
    if not recent:
        return 0.0
    if len(recent) < 4:
        return sum(recent) / len(recent)

    # Initialize level from the first week (or half) to avoid single-day noise.
    init_len = min(7, len(recent))
    level = sum(recent[:init_len]) / init_len
    trend = 0.0

    for value in recent[init_len:]:
        prev_level = level
        level = FORECAST_ALPHA * value + (1 - FORECAST_ALPHA) * (level + FORECAST_DAMPING * trend)
        trend = (
            FORECAST_BETA * (level - prev_level) + (1 - FORECAST_BETA) * FORECAST_DAMPING * trend
        )

    return max(0.0, level + FORECAST_DAMPING * trend)


def demand_std(history: list[int]) -> float:
    """Sample standard deviation of daily demand over the recent window."""
    recent = history[-FORECAST_WINDOW_DAYS:]
    if len(recent) < 2:
        return 0.0
    mean = sum(recent) / len(recent)
    variance = sum((x - mean) ** 2 for x in recent) / (len(recent) - 1)
    return math.sqrt(variance)


def safety_stock_days(rate: float, std_dev: float, lead_time_days: int) -> float:
    """Variance-adjusted safety stock expressed in days of cover."""
    if rate <= 0 or std_dev <= 0:
        return float(SAFETY_STOCK_DAYS)
    sigma_units = SAFETY_Z_SCORE * std_dev * math.sqrt(max(1, lead_time_days))
    days = sigma_units / rate
    return min(float(MAX_SAFETY_STOCK_DAYS), max(float(MIN_SAFETY_STOCK_DAYS), days))


def trend_percent(history: list[int]) -> int:
    """Recent window average compared with the previous window average."""
    recent = history[-FORECAST_WINDOW_DAYS:]
    previous = history[-2 * FORECAST_WINDOW_DAYS : -FORECAST_WINDOW_DAYS]
    if not recent or not previous or sum(previous) == 0:
        return 0
    recent_avg = sum(recent) / len(recent)
    previous_avg = sum(previous) / len(previous)
    return round((recent_avg / previous_avg - 1) * 100)


def _find_active_batch(
    ordered: list[BatchSlot], remaining: list[float], elapsed_days: float
) -> int | None:
    """Index of the earliest-expiring batch currently on-hand, unexpired, and non-empty."""
    return next(
        (
            idx
            for idx, batch in enumerate(ordered)
            if remaining[idx] > EPSILON
            and batch.arrives_in <= elapsed_days + EPSILON
            and batch.days_left > elapsed_days + EPSILON
        ),
        None,
    )


def _next_consumption_end(
    ordered: list[BatchSlot],
    remaining: list[float],
    active_idx: int,
    elapsed_days: float,
    rate: float,
) -> float:
    """Timestamp when the active batch expires, depletes, or is preempted by a shorter lot."""
    active = ordered[active_idx]
    deplete_at = elapsed_days + remaining[active_idx] / rate
    end_time = min(float(active.days_left), deplete_at)
    for idx in range(active_idx):
        batch = ordered[idx]
        if remaining[idx] > EPSILON and elapsed_days + EPSILON < batch.arrives_in < end_time:
            end_time = float(batch.arrives_in)
    return end_time


def _next_valid_arrival(
    ordered: list[BatchSlot], remaining: list[float], elapsed_days: float
) -> float | None:
    """Arrival day of the next incoming batch that will still be unexpired on arrival."""
    future_arrivals = [
        float(batch.arrives_in)
        for idx, batch in enumerate(ordered)
        if remaining[idx] > EPSILON
        and batch.arrives_in > elapsed_days + EPSILON
        and batch.days_left > batch.arrives_in
    ]
    return min(future_arrivals) if future_arrivals else None


def simulate(batches: list[BatchSlot], rate: float, *, pre_sorted: bool = False) -> Simulation:
    """Event-driven FEFO simulation supporting both on-hand and in-transit batches."""
    ordered = (
        batches
        if pre_sorted
        else sorted(batches, key=lambda batch: (batch.days_left, batch.arrives_in))
    )
    if rate <= 0:
        waste = [(batch.quantity, batch.days_left, batch.quantity) for batch in ordered]
        return Simulation(cover=None, usable=0.0, waste=waste)

    remaining = [float(batch.quantity) for batch in ordered]
    elapsed_days = 0.0
    usable = 0.0
    first_stockout: float | None = None

    while True:
        active_idx = _find_active_batch(ordered, remaining, elapsed_days)
        if active_idx is not None:
            next_time = _next_consumption_end(ordered, remaining, active_idx, elapsed_days, rate)
            duration = max(0.0, next_time - elapsed_days)
            consumed = min(remaining[active_idx], duration * rate)
            remaining[active_idx] -= consumed
            if remaining[active_idx] <= EPSILON:
                remaining[active_idx] = 0.0
            usable += consumed
            elapsed_days = next_time
            continue

        if first_stockout is None:
            first_stockout = elapsed_days
        next_arrival = _next_valid_arrival(ordered, remaining, elapsed_days)
        if next_arrival is None:
            break
        elapsed_days = next_arrival

    if first_stockout is None:
        first_stockout = elapsed_days

    waste = [
        (batch.quantity, batch.days_left, int(remaining[idx] + EPSILON))
        for idx, batch in enumerate(ordered)
    ]
    return Simulation(cover=first_stockout, usable=usable, waste=waste)
