"""Demand forecast and first-expiry-first-out (FEFO) simulation.

Pure functions with no database access, so they are easy to test.
"""
from dataclasses import dataclass

from ..config import FORECAST_WINDOW_DAYS

Batch = tuple[int, int]  # (quantity, days until expiry)


@dataclass(frozen=True)
class Simulation:
    cover: float | None  # days until stock runs out; None if there is no demand
    usable: float  # units that will be used before they expire
    waste: list[tuple[int, int, int]]  # (quantity, days_left, units_wasted)

    @property
    def total_waste(self) -> int:
        return sum(wasted for _, _, wasted in self.waste)


def daily_demand(history: list[int]) -> float:
    """Average daily use over the recent window. History is oldest first."""
    recent = history[-FORECAST_WINDOW_DAYS:]
    return sum(recent) / len(recent) if recent else 0.0


def trend_percent(history: list[int]) -> int:
    """Recent window compared with the window before it."""
    previous = history[-2 * FORECAST_WINDOW_DAYS:-FORECAST_WINDOW_DAYS]
    if not previous or sum(previous) == 0:
        return 0
    return round((daily_demand(history) / (sum(previous) / len(previous)) - 1) * 100)


def simulate(batches: list[Batch], rate: float) -> Simulation:
    """Use the earliest-expiring batch first and see what is used or wasted."""
    day = 0.0  # how far into the future stock has been consumed
    usable = 0.0
    waste = []
    for quantity, days_left in sorted(batches, key=lambda batch: batch[1]):
        used = min(quantity, rate * max(0.0, days_left - day))
        usable += used
        if rate > 0:
            day += used / rate
        # The small addition absorbs floating point error before rounding down.
        waste.append((quantity, days_left, int(quantity - used + 1e-9)))
    return Simulation(cover=day if rate > 0 else None, usable=usable, waste=waste)
