"""Tests for frame rendering across themes, aspect ratios, transparency, and proof sheet."""

from __future__ import annotations

import numpy as np
import pytest

from barrace.physics import SimulationConfig, simulate
from barrace.renderer import RenderConfig, render_frame, render_proof_sheet
from barrace.samples import get_sample


@pytest.mark.parametrize("theme", ["ft-salmon", "economist-red", "bloomberg-dark", "vox-bold"])
def test_render_frame_all_themes(theme: str) -> None:
    ds = get_sample("world-gdp")
    frames = simulate(ds, SimulationConfig(fps=10, duration=3.0, hold_end=0.0, top_n=8))
    img = render_frame(ds, frames[-1], RenderConfig(width=640, height=360, theme=theme, top_n=8, supersample=1))
    assert img.size == (640, 360)
    assert img.mode == "RGB"
    arr = np.asarray(img)
    # Not a blank solid image
    assert float(arr.std()) > 10.0


def test_render_vertical_9_16() -> None:
    ds = get_sample("tech-market-cap")
    frames = simulate(ds, SimulationConfig(fps=10, duration=2.0, hold_end=0.0, top_n=8))
    img = render_frame(ds, frames[-1], RenderConfig(width=540, height=960, theme="bloomberg-dark", top_n=8, supersample=1))
    assert img.size == (540, 960)
    assert img.mode == "RGB"


def test_render_transparent_rgba() -> None:
    ds = get_sample("world-gdp")
    frames = simulate(ds, SimulationConfig(fps=10, duration=2.0, hold_end=0.0, top_n=6))
    img = render_frame(ds, frames[-1], RenderConfig(width=640, height=360, theme="vox-bold", top_n=6, supersample=1, transparent=True))
    assert img.mode == "RGBA"
    alpha = np.asarray(img)[:, :, 3]
    # Both transparent background pixels and opaque foreground pixels exist
    assert int(alpha.min()) == 0
    assert int(alpha.max()) == 255


def test_render_proof_sheet() -> None:
    sheet = render_proof_sheet(output_width=1200, output_height=740)
    assert sheet.size == (1200, 740)
    assert sheet.mode == "RGB"
