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


@dataclass(frozen=True)
class BatchSlot:
    """One batch of stock, on-hand (arrives_in == 0) or in transit (arrives_in > 0)."""

    id: int | None
    quantity: int
    days_left: int
    arrives_in: int = 0


@dataclass(frozen=True)
class Simulation:
    cover: float | None  # days until first stockout; None if there is no demand
    usable: float        # total units used before expiry (on-hand + arriving)
    waste: list[tuple[int, int, int]]  # (quantity, days_left, units_wasted)

    @property
    def total_waste(self) -> int:
        return sum(wasted for _, _, wasted in self.waste)


def daily_demand(history: list[int]) -> float:
    """Damped Holt-linear forecast over recent demand. History is oldest first."""
    recent = history[-2 * FORECAST_WINDOW_DAYS:]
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
            FORECAST_BETA * (level - prev_level)
            + (1 - FORECAST_BETA) * FORECAST_DAMPING * trend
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
    if rate <= 0:
        return float(SAFETY_STOCK_DAYS)
    if std_dev <= 0:
        return float(SAFETY_STOCK_DAYS)
    sigma_units = SAFETY_Z_SCORE * std_dev * math.sqrt(max(1, lead_time_days))
    days = sigma_units / rate
    return min(float(MAX_SAFETY_STOCK_DAYS), max(float(MIN_SAFETY_STOCK_DAYS), days))


def trend_percent(history: list[int]) -> int:
    """Recent window average compared with the previous window average."""
    recent = history[-FORECAST_WINDOW_DAYS:]
    previous = history[-2 * FORECAST_WINDOW_DAYS:-FORECAST_WINDOW_DAYS]
    if not recent or not previous or sum(previous) == 0:
        return 0
    recent_avg = sum(recent) / len(recent)
    previous_avg = sum(previous) / len(previous)
    return round((recent_avg / previous_avg - 1) * 100)


def simulate(
    batches: list[BatchSlot], rate: float, *, pre_sorted: bool = False
) -> Simulation:
    """Event-driven FEFO simulation supporting both on-hand and in-transit batches."""
    ordered = batches if pre_sorted else sorted(batches, key=lambda b: (b.days_left, b.arrives_in))
    if rate <= 0:
        waste = [(b.quantity, b.days_left, b.quantity) for b in ordered]
        return Simulation(cover=None, usable=0.0, waste=waste)

    rem = [float(b.quantity) for b in ordered]
    t = 0.0
    usable = 0.0
    first_stockout: float | None = None
    eps = 1e-9

    while True:
        # Earliest-expiring batch that is currently on-hand, unexpired, and non-empty.
        active_idx = next(
            (
                i
                for i, b in enumerate(ordered)
                if rem[i] > eps and b.arrives_in <= t + eps and b.days_left > t + eps
            ),
            None,
        )
        if active_idx is not None:
            active = ordered[active_idx]
            deplete_at = t + rem[active_idx] / rate
            next_t = min(float(active.days_left), deplete_at)
            # Preempt if a shorter-expiring batch arrives before next_t.
            for i in range(active_idx):
                b = ordered[i]
                if rem[i] > eps and b.arrives_in > t + eps and b.arrives_in < next_t:
                    next_t = float(b.arrives_in)

            dt = max(0.0, next_t - t)
            used = min(rem[active_idx], dt * rate)
            rem[active_idx] -= used
            if rem[active_idx] <= eps:
                rem[active_idx] = 0.0
            usable += used
            t = next_t
        else:
            if first_stockout is None:
                first_stockout = t
            # Jump to the next arriving batch that will still be unexpired on arrival.
            future_arrivals = [
                float(b.arrives_in)
                for i, b in enumerate(ordered)
                if rem[i] > eps and b.arrives_in > t + eps and b.days_left > b.arrives_in
            ]
            if not future_arrivals:
                break
            t = min(future_arrivals)

    if first_stockout is None:
        first_stockout = t

    waste = [(b.quantity, b.days_left, int(rem[i] + eps)) for i, b in enumerate(ordered)]
    return Simulation(cover=first_stockout, usable=usable, waste=waste)