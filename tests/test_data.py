"""Tests for CSV (wide & long) and JSON dataset loading and serialization."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from barrace.data import RaceDataset, load_dataset, parse_csv, parse_json, to_json, to_long_csv
from barrace.samples import get_sample


def test_parse_long_csv_with_categories() -> None:
    csv_text = """period,name,value,category
2000,Alpha,10,Tech
2000,Beta,20,Finance
2005,Alpha,35,Tech
2005,Beta,25,Finance
"""
    ds = parse_csv(csv_text)
    assert ds.n_periods == 2
    assert ds.n_entities == 2
    assert ds.period_labels == ["2000", "2005"]
    assert ds.categories["Alpha"] == "Tech"
    assert ds.categories["Beta"] == "Finance"
    assert np.allclose(ds.values, [[10.0, 20.0], [35.0, 25.0]])


def test_parse_wide_csv() -> None:
    csv_text = """year,USA,China,Japan
1990,5.96,0.36,3.13
2000,10.25,1.21,4.97
2010,15.05,6.09,5.76
"""
    ds = parse_csv(csv_text)
    assert ds.n_periods == 3
    assert ds.names == ["USA", "China", "Japan"]
    assert ds.values[2, 1] == pytest.approx(6.09)


def test_parse_json_records_array() -> None:
    payload = [
        {"period": "2010", "name": "A", "value": 100, "category": "X"},
        {"period": "2010", "name": "B", "value": 50, "category": "Y"},
        {"period": "2020", "name": "A", "value": 150, "category": "X"},
        {"period": "2020", "name": "B", "value": 220, "category": "Y"},
    ]
    ds = parse_json(json.dumps(payload))
    assert ds.n_periods == 2
    assert ds.names == ["A", "B"]
    assert ds.categories["B"] == "Y"
    assert ds.values[1, 1] == pytest.approx(220.0)


def test_parse_json_structured_with_milestones() -> None:
    ds_orig = get_sample("world-gdp")
    serialized = to_json(ds_orig)
    ds_back = parse_json(serialized)
    assert ds_back.title == ds_orig.title
    assert ds_back.n_periods == ds_orig.n_periods
    assert ds_back.n_entities == ds_orig.n_entities
    assert len(ds_back.milestones) == len(ds_orig.milestones)
    assert np.allclose(ds_back.values, ds_orig.values)


def test_roundtrip_long_csv() -> None:
    ds_orig = get_sample("tech-market-cap")
    csv_text = to_long_csv(ds_orig)
    ds_back = parse_csv(csv_text)
    assert ds_back.n_periods == ds_orig.n_periods
    assert ds_back.n_entities == ds_orig.n_entities
    assert ds_back.categories == ds_orig.categories
    assert np.allclose(ds_back.values, ds_orig.values)


def test_load_dataset_from_file(tmp_path: Path) -> None:
    p = tmp_path / "race.csv"
    p.write_text("period,A,B\n2020,10,5\n2021,15,20\n", encoding="utf-8")
    ds = load_dataset(p, title="Custom Title")
    assert ds.title == "Custom Title"
    assert ds.n_periods == 2


def test_unsorted_periods_are_sorted() -> None:
    ds = RaceDataset(
        periods=[2020.0, 2000.0, 2010.0],
        period_labels=["2020", "2000", "2010"],
        names=["X"],
        values=np.array([[30.0], [10.0], [20.0]]),
    )
    assert ds.periods == [2000.0, 2010.0, 2020.0]
    assert ds.values[:, 0].tolist() == [10.0, 20.0, 30.0]


def test_invalid_single_period_raises() -> None:
    with pytest.raises(ValueError, match="at least 2 periods"):
        RaceDataset(
            periods=[2020.0],
            period_labels=["2020"],
            names=["X"],
            values=np.array([[10.0]]),
        )
