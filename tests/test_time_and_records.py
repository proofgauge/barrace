"""Small, synthetic regressions for timeline labels, contribution totals and exports."""

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import barrace.export as writer
from barrace.cli import main
from barrace.data import RaceDataset, load_dataset, parse_csv, parse_json, to_json, to_long_csv
from barrace.physics import SimulationConfig, simulate
from barrace.studio import _configs_from_payload

_THREE = SimulationConfig(fps=3, duration=1, hold_end=0, top_n=1)


@pytest.mark.parametrize(
    ("start", "middle", "end"),
    [
        ("2000", "2005", "2010"),
        ("1500 CE", "1505 CE", "1510 CE"),
        ("2024 Q4", "2025 Q1", "2025 Q2"),
        ("2024-11", "2024-12", "2025-01"),
        ("2024-02-28", "2024-02-29", "2024-03-01"),
        ("2024/01/31", "2024-02-01", "2024/02/02"),
        ("2024-12-31T23:59:50Z", "2025-01-01T00:00:00Z", "2025-01-01T00:00:10Z"),
        ("2024-12-31 23:59", "2025-01-01T00:00:00", "2025-01-01 00:01"),
    ],
)
def test_unsorted_inputs_keep_value_and_period_paired(start, middle, end):
    ds = parse_csv(f"period,X\n{end},8\n{start},2\n")
    frames = simulate(ds, _THREE)
    assert [frame.period_label for frame in frames] == [start, middle, end]
    assert [frame.rolling_total for frame in frames] == pytest.approx([2, 5, 8])
    assert ds.format_period(ds.periods[0] - 1) == start
    assert ds.format_period(ds.periods[-1] + 1) == end


def test_uneven_quarters_use_elapsed_time_and_anchor_custom_numeric_axes():
    ds = parse_csv("period,X\n2024 Q4,8\n2024 Q1,2\n2024 Q2,4\n")
    frames = simulate(ds, SimulationConfig(fps=4, duration=1, hold_end=0))
    assert [frame.period_label for frame in frames] == [f"2024 Q{i}" for i in range(1, 5)]
    assert [frame.rolling_total for frame in frames] == pytest.approx([2, 4, 6, 8])
    custom = RaceDataset([0, 1], ["1990", "2000"], ["A"], np.array([[1], [2]]))
    assert custom.format_period(0.5) == "1995"


def test_timezones_use_elapsed_seconds():
    ds = parse_csv("period,X\n2024-12-31T23:30:00Z,8\n2025-01-01T00:00:00+01:00,2\n")
    assert ds.periods[1] - ds.periods[0] == 1800
    assert ds.values[:, 0].tolist() == [2, 8]
    assert simulate(ds, _THREE)[1].period_label == "2024-12-31T23:15:00Z"


def test_milestone_uses_period_keys_and_relative_window():
    ds = parse_json(
        json.dumps(
            {
                "periods": ["2025-01", "2024-11"],
                "series": {"X": [8, 2]},
                "milestones": [{"period": "2024-12", "period_label": "Launch", "label": "Event"}],
            }
        )
    )
    for race in (ds, parse_json(to_json(ds))):
        first, mid, last = simulate(race, _THREE)
        assert first.active_milestone is last.active_milestone is None
        assert mid.active_milestone.milestone.period_label == "Launch"
        assert mid.active_milestone.milestone.period == pytest.approx(mid.period)


def test_text_periods_keep_first_seen_order_and_milestones_use_that_order():
    obj = {
        "periods": ["Start", "Later", "End"],
        "series": {"X": [1, 2, 3]},
        "milestones": [{"period": "End", "label": "Complete"}],
    }
    ds = parse_json(json.dumps(obj))
    assert ds.period_labels == obj["periods"]
    assert ds.milestones[0].period == 2
    obj["milestones"][0]["period"] = "Missing"
    with pytest.raises(ValueError, match="Milestone"):
        parse_json(json.dumps(obj))


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("2024-01", "2024-1"),
        ("2024-12", "2024-13"),
        ("2023-02-29", "2023-03-01"),
        ("2024 Q5", "2024 Q1"),
        ("2024 Q2", "2024-06"),
        ("2024", "2024.0"),
        ("A", "2024"),
        ("2024-01-01T00:00", "2024-01-01T00:00Z"),
        ("2024-01-01T00:00Z", "2024-01-01T01:00+01:00"),
        ("NaN", "2000"),
        ("inf", "2000"),
    ],
)
def test_malformed_or_ambiguous_periods_fail_before_interpolation(a, b):
    with pytest.raises(ValueError, match="period"):
        parse_csv(f"period,A\n{a},1\n{b},2\n")


def test_long_csv_and_json_sum_contributions_and_fill_only_absent_entities():
    csv_data = '\ufeffperiod,name,value,category\nB,K,20,C\nA,K,3,C\nA,K,7,C\nA,L,"1,000",D\n'
    records = [
        {"period": p, "name": n, "value": v, "category": c}
        for p, n, v, c in [
            ("B", "K", 20, "C"),
            ("A", "K", 3, "C"),
            ("A", "K", 7, "C"),
            ("A", "L", "1,000", "D"),
        ]
    ]
    for ds in (parse_csv(csv_data), parse_json(json.dumps(records))):
        assert ds.period_labels == ["B", "A"]
        assert ds.names == ["K", "L"]
        assert ds.values.tolist() == [[20, 0], [10, 1000]]
        assert [f.rolling_total for f in simulate(ds, _THREE)] == [20, 515, 1010]


def test_numeric_precision_survives_csv_and_json():
    ds = parse_csv('period,A,B\n1,"$1,234,567.890123",0.000000001\n2,1.25%,2e3\n')
    assert ds.values.tolist() == [[1234567.890123, 1e-9], [1.25, 2000]]
    for restored in (parse_csv(to_long_csv(ds)), parse_json(to_json(ds))):
        np.testing.assert_array_equal(restored.values, ds.values)


@pytest.mark.parametrize(
    "text",
    [
        "period,X,X\nA,3,7\nB,4,6",
        "period,X, x \nA,3,7\nB,4,6",
        "period,X,\nA,3,7\nB,4,6",
        "period,X\nA,1,000\nB,6",
        'period,X\nA,"1,25"\nB,6',
        "period,X\nA,2\nB",
        "period,X\nA,2\nB,",
        "period,X\nA,2\n,5\nB,6",
        "period,X\nA,2\nB,NaN",
        "period,X\nA,2\nB,1e500",
        "period,X\nA,2\nB,-1",
        "period,name,value\nA,X,2\nA,,3\nB,X,4",
        "period,name,value,category\nA,X,2,C\nA,X,3,D\nB,X,4,C",
    ],
)
def test_invalid_csv_cannot_silently_lose_a_column_row_or_value(text):
    with pytest.raises(ValueError):
        parse_csv(text)


@pytest.mark.parametrize(
    "text",
    [
        '{"periods":[0,1],"series":{"X":[3,4],"X":[7,6]}}',
        '{"periods":[0,1],"series":[{"name":"X","values":[3,4]},{"name":" X ","values":[7,6]}]}',
        '{"periods":[0,1],"series":{"X":[false,true]}}',
        '{"periods":[0,1],"series":{"X":[1,null]}}',
        '{"periods":[0,1],"series":{"X":"34"}}',
        '{"periods":[0,1],"series":{"X":[1]}}',
        '[{"period":0,"name":"X","value":1},{"period":1,"name":null,"value":2}]',
    ],
)
def test_malformed_json_rejected(text):
    with pytest.raises(ValueError):
        parse_json(text)


def test_png_selection_excludes_movie_hold(tmp_path, monkeypatch):
    ds = parse_csv("period,X\n2000,2\n2010,8\n")
    cfg = SimulationConfig(fps=3, duration=1, hold_end=2)
    frames = simulate(ds, cfg)
    assert [f.progress for f in frames] == [0, 0.5, 1] + [1] * 6
    assert _configs_from_payload({}, preview=True)[0].hold_end == 0

    def capture(dataset, frame, render_config):
        assert frame.period_label == "2005"
        return Image.new("RGB", (4, 4))

    monkeypatch.setattr(writer, "render_frame", capture)
    writer.export_png(ds, tmp_path / "frame.png", sim_config=cfg, progress=0.5)


@pytest.mark.parametrize("kwargs", [{"fps": 0}, {"duration": float("nan")}, {"hold_end": -1}])
def test_invalid_timing_is_rejected(kwargs):
    ds = parse_csv("period,X\n2000,2\n2010,8\n")
    with pytest.raises(ValueError):
        simulate(ds, SimulationConfig(**kwargs))


def test_low_fps_swaps_do_not_throw_bars_off_screen():
    ds = parse_csv("period,X,Y\n2000,2,8\n2010,8,2\n")
    cfg = SimulationConfig(fps=1, duration=5, hold_end=2, top_n=2)
    frames = simulate(ds, cfg)
    assert all(len(f.bars) == 2 for f in frames)
    assert min(frames[-1].bars, key=lambda b: b.rank_pos).name == "X"


@pytest.mark.parametrize("suffix", ["png", "gif", "mp4", "webm"])
def test_export_refuses_input_and_hard_links_before_render(tmp_path, monkeypatch, suffix):
    source = tmp_path / "table.csv"
    original = b"period,A\n2000,3\n2010,7\n"
    source.write_bytes(original)
    alias = tmp_path / f"output.{suffix}"
    alias.hardlink_to(source)
    ds = load_dataset(source)
    monkeypatch.setattr(writer, "_require_ffmpeg", lambda: pytest.fail("Encoder lookup"))
    monkeypatch.setattr(writer, "simulate", lambda *_: pytest.fail("Simulation"))
    with pytest.raises(ValueError, match="input dataset"):
        writer.export_auto(ds, alias)
    hidden = alias.parent / "new" / ".." / alias.name
    with pytest.raises(ValueError, match="input"):
        writer.export_auto(ds, hidden)
    assert not (alias.parent / "new").exists()
    with pytest.raises(ValueError, match="input dataset"):
        writer.export_png(ds, source)
    assert alias.samefile(source)
    assert source.read_bytes() == original
    assert str(source) not in to_json(ds)


def test_cli_protects_input_even_with_a_supported_output_extension(tmp_path: Path, capsys):
    path = tmp_path / "table.png"
    original = b"period,A\n2000,3\n2010,7\n"
    path.write_bytes(original)
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "render",
                "-i",
                str(path),
                "-o",
                str(path),
                "--resolution",
                "320x180",
                "--duration",
                "1",
                "--fps",
                "3",
            ]
        )
    assert exc.value.code == 2
    assert "input dataset" in capsys.readouterr().err
    assert path.read_bytes() == original


def test_reject_duplicate_value_aliases_before_losing_a_measurement():
    with pytest.raises(ValueError, match="Multiple value"):
        parse_csv("period,name,value,amount\n1,X,3,7\n2,X,4,6\n")
    with pytest.raises(ValueError, match="unique"):
        parse_json(
            '[{"period":1,"name":"A","value":3,"Value":7},{"period":2,"name":"A","value":4}]'
        )


def test_record_wrapper_preserves_labels_after_round_trip():
    ds = parse_json(
        json.dumps(
            {
                "records": [
                    {"period": "2024-12", "name": "A", "value": "5"},
                    {"period": "2024-11", "name": "A", "value": 1, "category": "Zone"},
                    {"period": "2024-11", "name": "A", "value": 3},
                ],
                "title": "Totals",
                "milestones": [{"period": "2024-12", "label": "Complete"}],
            }
        )
    )
    for dataset in (ds, parse_json(to_json(ds))):
        assert dataset.title == "Totals"
        assert dataset.categories["A"] == "Zone"
        assert dataset.values.tolist() == [[4], [5]]
        assert dataset.milestones[0].period == dataset.periods[-1]
