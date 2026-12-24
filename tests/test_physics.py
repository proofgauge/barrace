"""Tests for monotone cubic interpolation, spring rank swaps, dynamic gridlines, and milestones."""

from __future__ import annotations

import numpy as np

from barrace.data import RaceDataset
from barrace.physics import (
    SimulationConfig,
    compute_dynamic_gridlines,
    interpolate_values,
    simulate,
)
from barrace.samples import get_sample


def test_pchip_cubic_interpolation_is_monotone_and_non_negative() -> None:
    periods = np.array([2000.0, 2005.0, 2010.0, 2015.0])
    values = np.array([[0.0], [0.0], [100.0], [100.0]])
    q = np.linspace(2000.0, 2015.0, 151)
    out = interpolate_values(periods, values, q, mode="cubic")
    # Must never overshoot above 100 or dip below 0
    assert float(out.min()) >= 0.0
    assert float(out.max()) <= 100.0 + 1e-9
    # Must be monotonically non-decreasing
    assert np.all(np.diff(out[:, 0]) >= -1e-9)


def test_linear_interpolation_matches_midpoint() -> None:
    periods = np.array([0.0, 10.0])
    values = np.array([[10.0, 50.0], [30.0, 10.0]])
    q = np.array([5.0])
    out = interpolate_values(periods, values, q, mode="linear")
    assert np.allclose(out[0], [20.0, 30.0])


def test_spring_damped_rank_swap_is_smooth() -> None:
    # A starts ahead of B, then B overtakes A cleanly
    ds = RaceDataset(
        periods=[0.0, 5.0, 10.0],
        period_labels=["2000", "2005", "2010"],
        names=["Alpha", "Beta"],
        values=np.array([[100.0, 20.0], [60.0, 60.0], [20.0, 100.0]]),
    )
    frames = simulate(ds, SimulationConfig(fps=20, duration=4.0, hold_end=0.5, top_n=2))
    beta_positions = [next(b.rank_pos for b in f.bars if b.name == "Beta") for f in frames]
    # Starts at rank slot 1.0, ends near rank slot 0.0
    assert abs(beta_positions[0] - 1.0) < 1e-6
    assert beta_positions[-1] < 0.05
    # No single-frame teleportation (max step < 0.25 slots/frame)
    max_jump = max(abs(beta_positions[i + 1] - beta_positions[i]) for i in range(len(beta_positions) - 1))
    assert max_jump < 0.25


def test_dynamic_gridlines_nice_ticks() -> None:
    ticks = compute_dynamic_gridlines(34.5, "$", "T")
    assert len(ticks) >= 3
    assert ticks[0].value == 0.0
    assert ticks[0].label == "$0T"
    assert all(0.0 < t.alpha <= 1.0 for t in ticks)


def test_milestones_activate_near_period() -> None:
    ds = get_sample("world-gdp")
    frames = simulate(ds, SimulationConfig(fps=12, duration=6.0, hold_end=0.5, top_n=8))
    active_labels = {f.active_milestone.milestone.label for f in frames if f.active_milestone is not None}
    assert "Plaza Accord" in active_labels
    assert "China Overtakes Japan" in active_labels


def test_rolling_total_matches_sum_of_values() -> None:
    ds = get_sample("historical-empires")
    frames = simulate(ds, SimulationConfig(fps=10, duration=3.0, hold_end=0.0, top_n=10))
    assert frames[0].rolling_total == float(np.sum(ds.values[0]))
    assert abs(frames[-1].rolling_total - float(np.sum(ds.values[-1]))) < 1e-6
