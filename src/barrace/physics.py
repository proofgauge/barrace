"""Smooth physics simulation: monotone cubic interpolation, spring-damped rank swaps, and dynamic axis scaling."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .data import Milestone, RaceDataset


@dataclass(frozen=True)
class BarState:
    """Computed state of a single entity bar at one animation frame."""

    entity_index: int
    name: str
    category: str
    value: float
    rank: int  # 0-based current rank
    rank_pos: float  # spring-smoothed vertical slot (0.0 = top)
    alpha: float  # 0.0..1.0 visibility fade
    delta_rank: float  # positive when climbing upward


@dataclass(frozen=True)
class GridTick:
    """A vertical x-axis gridline with smooth cross-fade opacity."""

    value: float
    label: str
    alpha: float


@dataclass(frozen=True)
class ActiveMilestone:
    """An active milestone banner with animation progress and opacity."""

    milestone: Milestone
    alpha: float  # 0.0..1.0
    slide: float  # 0.0 (settled) .. 1.0 (entering)


@dataclass(frozen=True)
class FrameState:
    """Complete physical state of one animation frame ready for rendering."""

    frame_index: int
    total_frames: int
    progress: float  # 0.0..1.0
    period: float
    period_label: str
    axis_max: float
    rolling_total: float
    bars: list[BarState]
    grid_ticks: list[GridTick]
    active_milestone: ActiveMilestone | None


@dataclass(frozen=True)
class SimulationConfig:
    """Parameters controlling animation pacing and physical feel."""

    fps: int = 30
    duration: float = 12.0  # seconds of active timeline
    hold_end: float = 1.5  # seconds to hold final frame
    top_n: int = 10
    interpolation: str = "cubic"  # "cubic" (PCHIP monotone) or "linear"
    spring_stiffness: float = 85.0
    spring_damping: float = 16.5
    axis_smoothing: float = 8.0
    axis_headroom: float = 1.14
    milestone_window_ratio: float = 0.09  # fraction of timeline a milestone stays visible


def _pchip_slopes(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Fritsch-Carlson monotone cubic Hermite slopes (no overshoot/ringing)."""
    n = len(x)
    h = np.diff(x)
    delta = np.diff(y, axis=0) / h[:, None]

    m = np.zeros_like(y)
    if n == 2:
        m[0] = delta[0]
        m[1] = delta[0]
        return m

    # Interior points: weighted harmonic mean when slopes have same sign
    for k in range(1, n - 1):
        d0 = delta[k - 1]
        d1 = delta[k]
        same_sign = (d0 * d1) > 0.0
        w1 = 2.0 * h[k] + h[k - 1]
        w2 = h[k] + 2.0 * h[k - 1]
        denom = np.where(same_sign, (w1 / np.where(same_sign, d0, 1.0)) + (w2 / np.where(same_sign, d1, 1.0)), 1.0)
        m[k] = np.where(same_sign, (w1 + w2) / denom, 0.0)

    # Endpoints: shape-preserving non-centered 3-point formula
    m0 = ((2.0 * h[0] + h[1]) * delta[0] - h[0] * delta[1]) / (h[0] + h[1])
    m0 = np.where(m0 * delta[0] <= 0.0, 0.0, m0)
    m0 = np.where((delta[0] * delta[1] <= 0.0) & (np.abs(m0) > 3.0 * np.abs(delta[0])), 3.0 * delta[0], m0)
    m[0] = m0

    mn = ((2.0 * h[-1] + h[-2]) * delta[-1] - h[-1] * delta[-2]) / (h[-1] + h[-2])
    mn = np.where(mn * delta[-1] <= 0.0, 0.0, mn)
    mn = np.where((delta[-1] * delta[-2] <= 0.0) & (np.abs(mn) > 3.0 * np.abs(delta[-1])), 3.0 * delta[-1], mn)
    m[-1] = mn

    return m


def interpolate_values(
    periods: np.ndarray,
    values: np.ndarray,
    query_periods: np.ndarray,
    mode: str = "cubic",
) -> np.ndarray:
    """Evaluate entity values at arbitrary query periods."""
    q = np.clip(query_periods, periods[0], periods[-1])
    n_q = len(q)
    n_ent = values.shape[1]

    if mode == "linear" or len(periods) < 2:
        out = np.empty((n_q, n_ent), dtype=np.float64)
        for j in range(n_ent):
            out[:, j] = np.interp(q, periods, values[:, j])
        return np.maximum(out, 0.0)

    slopes = _pchip_slopes(periods, values)
    idx = np.searchsorted(periods, q, side="right") - 1
    idx = np.clip(idx, 0, len(periods) - 2)

    h = periods[idx + 1] - periods[idx]
    t = (q - periods[idx]) / h
    t2 = t * t
    t3 = t2 * t

    h00 = (2.0 * t3 - 3.0 * t2 + 1.0)[:, None]
    h10 = (t3 - 2.0 * t2 + t)[:, None]
    h01 = (-2.0 * t3 + 3.0 * t2)[:, None]
    h11 = (t3 - t2)[:, None]

    out = (
        h00 * values[idx]
        + h10 * (h[:, None] * slopes[idx])
        + h01 * values[idx + 1]
        + h11 * (h[:, None] * slopes[idx + 1])
    )
    return np.maximum(out, 0.0)


def _format_tick_value(val: float, prefix: str, suffix: str) -> str:
    if val == 0:
        return f"{prefix}0{suffix}"
    if val >= 1000 and val % 1 == 0:
        return f"{prefix}{val:,.0f}{suffix}"
    if abs(val - round(val)) < 1e-6:
        return f"{prefix}{int(round(val)):,}{suffix}"
    if abs(val * 10 - round(val * 10)) < 1e-6:
        return f"{prefix}{val:,.1f}{suffix}"
    return f"{prefix}{val:,.2f}{suffix}"


def compute_dynamic_gridlines(axis_max: float, prefix: str, suffix: str) -> list[GridTick]:
    """Compute nice-number gridlines that smoothly fade in/out as axis_max scales."""
    if axis_max <= 0:
        return []

    # Target ~4-6 major ticks
    raw_step = axis_max / 4.8
    exp = math.floor(math.log10(raw_step))
    base = 10.0**exp
    norm = raw_step / base

    # Candidate nice steps in sequence: 1, 2, 5, 10
    if norm <= 1.4:
        major_step = 1.0 * base
        sub_step = 0.5 * base
    elif norm <= 3.0:
        major_step = 2.0 * base
        sub_step = 1.0 * base
    elif norm <= 7.0:
        major_step = 5.0 * base
        sub_step = 2.5 * base
    else:
        major_step = 10.0 * base
        sub_step = 5.0 * base

    ticks: list[GridTick] = []
    # Emit major ticks with strong visibility and smooth fade near right edge
    n_major = int(math.floor(axis_max / major_step))
    seen: set[int] = set()
    for k in range(0, n_major + 1):
        v = round(k * major_step, 10)
        if v > axis_max * 0.995:
            continue
        # Fade gently if right near the far right edge
        edge_fade = min(1.0, max(0.0, (axis_max - v) / (0.08 * axis_max))) if v > 0 else 1.0
        ticks.append(GridTick(value=v, label=_format_tick_value(v, prefix, suffix), alpha=0.85 * edge_fade + 0.15))
        seen.add(int(round(v * 1e6)))

    # If few major ticks (< 4), softly fade in half-step gridlines
    if n_major < 4:
        sub_alpha = max(0.0, min(0.55, (4.0 - axis_max / major_step) * 0.35))
        if sub_alpha > 0.08:
            n_sub = int(math.floor(axis_max / sub_step))
            for k in range(1, n_sub + 1):
                v = round(k * sub_step, 10)
                key = int(round(v * 1e6))
                if key in seen or v > axis_max * 0.96:
                    continue
                ticks.append(GridTick(value=v, label=_format_tick_value(v, prefix, suffix), alpha=sub_alpha))

    ticks.sort(key=lambda t: t.value)
    return ticks


def _resolve_active_milestone(
    milestones: list[Milestone],
    period: float,
    period_span: float,
    window_ratio: float,
) -> ActiveMilestone | None:
    if not milestones or period_span <= 0:
        return None
    # Keep the window relative to the timeline, even over a fraction of a year.
    half_win = period_span * window_ratio
    if half_win <= 0:
        return None
    best: ActiveMilestone | None = None
    for m in milestones:
        # Show slightly before milestone and hold slightly after
        start = m.period - half_win * 0.25
        end = m.period + half_win * 1.15
        if start <= period <= end:
            fade_in = half_win * 0.22
            fade_out = half_win * 0.28
            if period < start + fade_in:
                u = (period - start) / fade_in
                alpha = u * u * (3.0 - 2.0 * u)
                slide = 1.0 - alpha
            elif period > end - fade_out:
                u = (end - period) / fade_out
                alpha = u * u * (3.0 - 2.0 * u)
                slide = 0.0
            else:
                alpha = 1.0
                slide = 0.0
            candidate = ActiveMilestone(milestone=m, alpha=float(alpha), slide=float(slide))
            if best is None or abs(m.period - period) < abs(best.milestone.period - period):
                best = candidate
    return best


def simulate(dataset: RaceDataset, config: SimulationConfig | None = None) -> list[FrameState]:
    """Run the full physics simulation across all frames of the race."""
    cfg = config or SimulationConfig()
    if not math.isfinite(cfg.fps) or cfg.fps <= 0:
        raise ValueError("FPS must be positive and finite.")
    if not math.isfinite(cfg.duration) or cfg.duration <= 0:
        raise ValueError("Duration must be positive and finite.")
    if not math.isfinite(cfg.hold_end) or cfg.hold_end < 0:
        raise ValueError("Final hold must be non-negative and finite.")
    if cfg.top_n < 1:
        raise ValueError("At least one bar must be visible.")
    active_frames = max(2, int(round(cfg.duration * cfg.fps)))
    hold_frames = max(0, int(round(cfg.hold_end * cfg.fps)))
    total_frames = active_frames + hold_frames

    periods_arr = np.asarray(dataset.periods, dtype=np.float64)
    p_start = float(periods_arr[0])
    p_end = float(periods_arr[-1])
    p_span = p_end - p_start

    # Timeline periods for every frame (clamped at p_end during hold_end)
    active_q = np.linspace(p_start, p_end, active_frames)
    if hold_frames > 0:
        query_periods = np.concatenate([active_q, np.full(hold_frames, p_end)])
    else:
        query_periods = active_q

    interp_vals = interpolate_values(periods_arr, dataset.values, query_periods, mode=cfg.interpolation)
    n_ent = dataset.n_entities
    top_n = min(cfg.top_n, n_ent)

    # Initialize spring state from frame 0 rankings
    init_order = np.argsort(-interp_vals[0], kind="stable")
    rank_pos = np.empty(n_ent, dtype=np.float64)
    for slot, ent_idx in enumerate(init_order):
        rank_pos[ent_idx] = float(slot) if slot < top_n else float(top_n) + 0.65
    rank_vel = np.zeros(n_ent, dtype=np.float64)

    init_top_val = float(np.max(interp_vals[0])) if n_ent > 0 else 1.0
    axis_max = max(init_top_val * cfg.axis_headroom, 1e-3)

    dt = 1.0 / cfg.fps
    substeps = max(4, math.ceil(dt * 30))
    sub_dt = dt / substeps

    frames: list[FrameState] = []
    for f_idx in range(total_frames):
        vals = interp_vals[f_idx]
        order = np.argsort(-vals, kind="stable")

        ranks = np.empty(n_ent, dtype=np.int32)
        target_pos = np.empty(n_ent, dtype=np.float64)
        for slot, ent_idx in enumerate(order):
            ranks[ent_idx] = slot
            if slot < top_n and vals[ent_idx] > 0.0:
                target_pos[ent_idx] = float(slot)
            else:
                target_pos[ent_idx] = float(top_n) + 0.65

        # Spring-damped rank-swap integration (limit step size at low frame rates)
        if f_idx > 0:
            for _ in range(substeps):
                acc = cfg.spring_stiffness * (target_pos - rank_pos) - cfg.spring_damping * rank_vel
                rank_vel += acc * sub_dt
                rank_pos += rank_vel * sub_dt

        # Smooth axis auto-scaling
        cur_max = float(np.max(vals)) if n_ent > 0 else 1.0
        target_axis = max(cur_max * cfg.axis_headroom, 1e-3)
        if f_idx == 0:
            axis_max = target_axis
        else:
            blend = 1.0 - math.exp(-cfg.axis_smoothing * dt)
            axis_max += (target_axis - axis_max) * blend

        # Build visible BarStates
        bars: list[BarState] = []
        for ent_idx in range(n_ent):
            pos = float(rank_pos[ent_idx])
            val = float(vals[ent_idx])
            if pos >= top_n + 0.45 or val <= 0.0:
                continue
            # Smooth opacity near bottom boundary
            alpha = 1.0 if pos <= top_n - 0.5 else max(0.0, min(1.0, (top_n + 0.45 - pos) / 0.95))
            if alpha <= 0.01:
                continue
            bars.append(
                BarState(
                    entity_index=ent_idx,
                    name=dataset.names[ent_idx],
                    category=dataset.categories.get(dataset.names[ent_idx], "Default"),
                    value=val,
                    rank=int(ranks[ent_idx]),
                    rank_pos=pos,
                    alpha=alpha,
                    delta_rank=float(pos - target_pos[ent_idx]),
                )
            )

        # Draw lower-ranked bars first so climbing bars glide cleanly over overtaken bars
        bars.sort(key=lambda b: (-b.rank, b.entity_index))

        cur_period = float(query_periods[f_idx])
        grid_ticks = compute_dynamic_gridlines(axis_max, dataset.value_prefix, dataset.value_suffix)
        active_ms = _resolve_active_milestone(
            dataset.milestones,
            cur_period,
            p_span,
            cfg.milestone_window_ratio,
        )

        frames.append(
            FrameState(
                frame_index=f_idx,
                total_frames=total_frames,
                progress=min(1.0, f_idx / (active_frames - 1)),
                period=cur_period,
                period_label=dataset.format_period(cur_period),
                axis_max=axis_max,
                rolling_total=float(np.sum(vals)),
                bars=bars,
                grid_ticks=grid_ticks,
                active_milestone=active_ms,
            )
        )

    return frames
