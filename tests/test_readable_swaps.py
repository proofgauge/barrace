"""Check the geometry of rank changes and the actual text anchors."""

from dataclasses import replace
from itertools import pairwise

import pytest
from PIL import ImageDraw

from barrace.physics import BarState, SimulationConfig, simulate
from barrace.renderer import RenderConfig, _row_positions, render_frame
from barrace.samples import SAMPLES, get_sample
from barrace.studio import _configs_from_payload


def _row(index, position):
    return BarState(index, str(index), "A", 10 - index, index, position, 1.0, 0.0)


@pytest.mark.parametrize("sample", sorted(SAMPLES))
def test_swaps_clear_neighboring_rows_throughout_the_movie(sample):
    frames = simulate(get_sample(sample), SimulationConfig(hold_end=0))
    assert len(frames) == 360
    for frame in frames:
        original = list(frame.bars)
        before = {bar.entity_index: bar.rank_pos for bar in frame.bars}
        placed = _row_positions(frame.bars, 10)
        assert len(placed) == min(10, len(frame.bars))
        assert placed.keys() <= before.keys()
        assert placed == _row_positions(frame.bars[::-1], 10)
        assert frame.bars == original
        positions = sorted(placed.values())
        assert 0 <= positions[0] <= positions[-1] <= 9
        # The painted bars are 0.66 slots tall.
        assert all(b - a > 0.66 for a, b in pairwise(positions))


def test_exact_crossing_breaks_ties_by_rank_and_keeps_other_rows_still():
    bars = [_row(i, pos) for i, pos in enumerate([0, 1.5, 1.5, 3, 4.02, 4.99])]
    positions = _row_positions(bars[::-1], 6)
    assert positions == pytest.approx({0: 0, 1: 1.14, 2: 1.86, 3: 3, 4: 4.02, 5: 4.99})


@pytest.mark.parametrize("position", [-0.1, 0.1, 1.6, 3.4])
def test_tied_group_fits_at_either_boundary(position):
    bars = [_row(i, position) for i in range(4)]
    rows = _row_positions(bars, 4)
    assert 0 <= rows[0] < rows[3] <= 3
    assert [rows[i + 1] - rows[i] for i in range(3)] == pytest.approx([0.72] * 3)


def test_last_slot_prefers_the_new_leader_even_midway_through_a_swap():
    assert _row_positions([], 1) == {}
    assert _row_positions([_row(1, 0.75), _row(0, 0.9)], 1) == {0: 0}


@pytest.mark.parametrize("width,height,ss", [(1280, 720, 2), (640, 360, 1), (540, 960, 1)])
def test_gdp_crossing_keeps_both_labels_with_their_own_rank_and_value(
    monkeypatch, width, height, ss
):
    data = get_sample("world-gdp")
    frame = simulate(data, SimulationConfig(hold_end=0))[223]
    left, right = sorted(frame.bars, key=lambda b: b.rank)[5:7]
    assert (left.name, right.name) == ("China", "Italy")
    assert abs(left.rank_pos - right.rank_pos) < 0.015
    drawn = {}
    original = ImageDraw.ImageDraw.text

    def capture(draw, xy, text, *args, **kwargs):
        if text in {"China", "Italy", "6", "7", "$1.26T", "$1.16T"}:
            bounds = draw.textbbox(xy, text, font=kwargs["font"], anchor=kwargs["anchor"])
            drawn[text] = (xy[1], bounds)
        return original(draw, xy, text, *args, **kwargs)

    monkeypatch.setattr(ImageDraw.ImageDraw, "text", capture)
    render_frame(data, frame, RenderConfig(width=width, height=height, supersample=ss))
    for first, second in [("6", "7"), ("China", "Italy"), ("$1.26T", "$1.16T")]:
        assert drawn[first][0] == drawn["China"][0]
        assert drawn[second][0] == drawn["Italy"][0]
        assert drawn[first][1][3] < drawn[second][1][1]


@pytest.mark.parametrize("fps", [24, 30, 60])
def test_studio_uses_export_sample_times_and_simulation_positions(fps):
    settings = {"fps": fps, "duration": 2.0, "progress": 0.62}
    preview, _, progress = _configs_from_payload(settings, preview=True)
    export, _, _ = _configs_from_payload(settings)
    assert preview.fps == fps
    data = get_sample("world-gdp")
    previews = simulate(data, preview)
    stills = simulate(data, replace(export, hold_end=0))
    index = round((len(previews) - 1) * progress)
    assert previews[index] == stills[index]
