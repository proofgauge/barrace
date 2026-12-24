"""Tests for built-in themes and curated sample datasets."""

from __future__ import annotations

import pytest

from barrace.samples import get_sample, list_samples
from barrace.themes import get_theme, list_themes


def test_all_four_required_themes_exist() -> None:
    names = {t.name for t in list_themes()}
    assert {"ft-salmon", "economist-red", "bloomberg-dark", "vox-bold"}.issubset(names)


def test_unknown_theme_raises() -> None:
    with pytest.raises(KeyError, match="Unknown theme"):
        get_theme("nonexistent-theme")


def test_all_three_samples_valid() -> None:
    keys = {k for k, _ in list_samples()}
    assert {"world-gdp", "historical-empires", "tech-market-cap"}.issubset(keys)
    for key in keys:
        ds = get_sample(key)
        assert ds.n_periods >= 8
        assert ds.n_entities >= 10
        assert len(ds.milestones) >= 3
        assert ds.title


def test_unknown_sample_raises() -> None:
    with pytest.raises(KeyError, match="Unknown sample"):
        get_sample("does-not-exist")
