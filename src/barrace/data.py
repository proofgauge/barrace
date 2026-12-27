"""Data models and loaders for wide CSV, long CSV, and JSON bar-chart race datasets."""

from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from ._periods import milestone_value, period_label, period_values


@dataclass(frozen=True)
class Milestone:
    """An optional historical or economic milestone callout pinned to a period."""

    period: float
    label: str
    detail: str = ""
    period_label: str | None = None
    _period_key: str | None = field(default=None, repr=False, compare=False)


@dataclass
class RaceDataset:
    """Normalized time-series table ready for physics simulation and rendering."""

    periods: list[float]
    period_labels: list[str]
    names: list[str]
    values: np.ndarray  # shape: (n_periods, n_entities), float64
    categories: dict[str, str] = field(default_factory=dict)
    milestones: list[Milestone] = field(default_factory=list)
    title: str = "Bar Chart Race"
    subtitle: str = ""
    source: str = ""
    value_prefix: str = ""
    value_suffix: str = ""
    value_decimals: int = 1
    total_label: str = "Total"
    _input_path: Path | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        self.values = np.asarray(self.values, dtype=np.float64)
        if self.values.ndim != 2:
            raise ValueError(f"values must be 2D (periods x entities), got shape {self.values.shape}")
        n_periods, n_entities = self.values.shape
        if n_periods < 2:
            raise ValueError("Dataset requires at least 2 periods for interpolation.")
        if n_entities < 1:
            raise ValueError("Dataset requires at least 1 entity.")
        if len(self.periods) != n_periods or len(self.period_labels) != n_periods:
            raise ValueError("periods and period_labels length must match values rows.")
        if len(self.names) != n_entities:
            raise ValueError("names length must match values columns.")
        self.names = [_label(name, "name") for name in self.names]
        self.period_labels = [_label(label, "period") for label in self.period_labels]
        self.periods = [float(t) for t in self.periods]
        if len(set(self.names)) != n_entities:
            raise ValueError("Duplicate entity name. Use long records for additive contributions.")
        if not all(math.isfinite(t) for t in self.periods):
            raise ValueError("All periods must be finite.")
        if len(set(self.periods)) != n_periods or len(set(self.period_labels)) != n_periods:
            raise ValueError("Duplicate period. Use one distinct time per row in a wide table.")
        if not np.isfinite(self.values).all() or (self.values < 0).any():
            raise ValueError("Bar values must be finite and non-negative.")
        # Sort by period ascending if needed
        if any(self.periods[i] > self.periods[i + 1] for i in range(n_periods - 1)):
            order = np.argsort(self.periods)
            self.periods = [self.periods[i] for i in order]
            self.period_labels = [self.period_labels[i] for i in order]
            self.values = self.values[order]
        # Ensure all names have a category
        for name in self.names:
            self.categories.setdefault(name, "Default")

    @property
    def n_periods(self) -> int:
        return len(self.periods)

    @property
    def n_entities(self) -> int:
        return len(self.names)

    def format_value(self, value: float, decimals: int | None = None) -> str:
        dec = self.value_decimals if decimals is None else decimals
        formatted = f"{value:,.0f}" if dec <= 0 else f"{value:,.{dec}f}"
        return f"{self.value_prefix}{formatted}{self.value_suffix}"

    def format_period(self, period_value: float) -> str:
        """Format an interpolated period value smoothly using dataset period style."""
        return period_label(period_value, self.periods, self.period_labels)


def _label(raw: Any, field_name: str) -> str:
    if isinstance(raw, bool) or not isinstance(raw, str | int | float) or not str(raw).strip():
        raise ValueError(f"Missing or invalid {field_name}.")
    return str(raw).strip()


_VALUE = re.compile(
    r"[+-]?\$?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?%?"
)


def _clean_float(raw: Any) -> float:
    text = str(raw).strip()
    if not _VALUE.fullmatch(text) or ("$" in text and "%" in text):
        raise ValueError(f"Missing or invalid bar value {raw!r}.")
    value = float(text.replace(",", "").replace("$", "").removesuffix("%"))
    if not math.isfinite(value) or value < 0:
        raise ValueError(f"Bar value {raw!r} must be finite and non-negative.")
    return value


def _record_columns(fields: dict[str, str]) -> tuple[str, str, str, str | None] | None:
    groups = [
        ("period", "year", "date", "time"),
        ("name", "entity", "label", "item", "country"),
        ("value", "amount", "score", "gdp", "population"),
        ("category", "group", "region", "sector"),
    ]
    matches = [[fields[k] for k in group if k in fields] for group in groups]
    if not all(matches[:3]):
        return None
    for group, columns in zip(groups, matches, strict=True):
        if len(columns) > 1:
            raise ValueError(f"Multiple {group[0]} fields in long records ({columns!r}).")
    return matches[0][0], matches[1][0], matches[2][0], matches[3][0] if matches[3] else None


def _validate_rows(reader: csv.DictReader) -> list[dict[str, str]]:
    rows = []
    for row in reader:
        if None in row or None in row.values():
            raise ValueError(f"CSV row {reader.line_num} does not match the header width.")
        rows.append(row)
    if not rows:
        raise ValueError("CSV has no data rows.")
    return rows


def parse_csv(
    text: str,
    *,
    title: str = "Bar Chart Race",
    subtitle: str = "",
    source: str = "",
    value_prefix: str = "",
    value_suffix: str = "",
    value_decimals: int = 1,
) -> RaceDataset:
    """Parse either long CSV (period,name,value[,category]) or wide CSV (period,A,B,...)."""
    cleaned = text.removeprefix("\ufeff").strip()
    if not cleaned:
        raise ValueError("CSV input is empty.")

    reader = csv.DictReader(io.StringIO(cleaned), strict=True)
    try:
        if not reader.fieldnames or any(not col.strip() for col in reader.fieldnames):
            raise ValueError("CSV must have non-empty column names.")
        fields_lower = {f.strip().lower(): f for f in reader.fieldnames}
        if len(fields_lower) != len(reader.fieldnames):
            raise ValueError("Duplicate CSV column. Give each column a unique name.")
        rows = _validate_rows(reader)
    except csv.Error as exc:
        raise ValueError(f"Invalid CSV near row {reader.line_num} ({exc}).") from exc

    columns = _record_columns(fields_lower)
    if columns:
        period_col, name_col, value_col, cat_col = columns
        return _parse_long_rows(
            rows,
            period_col=period_col,
            name_col=name_col,
            value_col=value_col,
            cat_col=cat_col,
            title=title,
            subtitle=subtitle,
            source=source,
            value_prefix=value_prefix,
            value_suffix=value_suffix,
            value_decimals=value_decimals,
        )

    # Otherwise treat as wide CSV: first column is period, remaining columns are entities
    wide_period_col = next(
        (fields_lower[k] for k in ("period", "year", "date", "time") if k in fields_lower),
        reader.fieldnames[0],
    )
    entity_cols = [c for c in reader.fieldnames if c != wide_period_col]
    if not entity_cols:
        raise ValueError("Wide CSV must have at least one entity column.")

    period_labels: list[str] = []
    matrix: list[list[float]] = []

    for idx, row in enumerate(rows, start=2):
        try:
            period_labels.append(_label(row[wide_period_col], "period"))
            matrix.append([_clean_float(row[col]) for col in entity_cols])
        except ValueError as exc:
            raise ValueError(f"CSV row {idx} ({exc})") from exc

    names = [c.strip() for c in entity_cols]
    return RaceDataset(
        periods=period_values(period_labels),
        period_labels=period_labels,
        names=names,
        values=np.asarray(matrix, dtype=np.float64),
        categories={n: "Default" for n in names},
        title=title,
        subtitle=subtitle,
        source=source,
        value_prefix=value_prefix,
        value_suffix=value_suffix,
        value_decimals=value_decimals,
    )


def _parse_long_rows(
    rows: list[dict[str, Any]],
    *,
    period_col: str,
    name_col: str,
    value_col: str,
    cat_col: str | None,
    title: str,
    subtitle: str,
    source: str,
    value_prefix: str,
    value_suffix: str,
    value_decimals: int,
) -> RaceDataset:
    row_indexes: dict[str, int] = {}
    col_indexes: dict[str, int] = {}
    categories: dict[str, str] = {}
    lookup: dict[tuple[str, str], list[float]] = {}

    for idx, row in enumerate(rows, start=1):
        try:
            p_raw = _label(row.get(period_col), "period")
            n_raw = _label(row.get(name_col), "name")
            value = _clean_float(row.get(value_col))
        except ValueError as exc:
            raise ValueError(f"Record {idx} ({exc})") from exc
        row_indexes.setdefault(p_raw, len(row_indexes))
        col_indexes.setdefault(n_raw, len(col_indexes))
        lookup.setdefault((p_raw, n_raw), []).append(value)
        if cat_col and row.get(cat_col) is not None:
            c_raw = str(row.get(cat_col)).strip()
            if c_raw and categories.setdefault(n_raw, c_raw) != c_raw:
                raise ValueError(f"Conflicting categories for {n_raw!r} in record {idx}.")

    period_order = list(row_indexes)
    periods = period_values(period_order)
    values = np.zeros((len(row_indexes), len(col_indexes)), dtype=np.float64)
    for (label, name), contributions in lookup.items():
        try:
            values[row_indexes[label], col_indexes[name]] = math.fsum(contributions)
        except OverflowError as exc:
            raise ValueError(f"Value overflow for {name!r} in {label!r}.") from exc

    return RaceDataset(
        periods=periods,
        period_labels=period_order,
        names=list(col_indexes),
        values=values,
        categories=categories,
        title=title,
        subtitle=subtitle,
        source=source,
        value_prefix=value_prefix,
        value_suffix=value_suffix,
        value_decimals=value_decimals,
    )


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("Duplicate JSON key.")
    return obj


def _read_milestones(raw: Any, dataset: RaceDataset) -> list[Milestone]:
    if not isinstance(raw, list) or not all(isinstance(m, dict) for m in raw):
        raise ValueError("Milestones must be a list of objects.")
    result = []
    for m in raw:
        key = _label(m.get("period"), "milestone period")
        result.append(
            Milestone(
                period=milestone_value(key, dataset.period_labels, dataset.periods),
                label=str(m.get("label", "")),
                detail=str(m.get("detail", "")),
                period_label=str(m.get("period_label") or key),
                _period_key=key,
            )
        )
    return result


def _column(values: Any, length: int, name: str) -> list[float]:
    if not isinstance(values, list) or len(values) != length:
        raise ValueError(f"Expected one value per period for {name!r}.")
    return [_clean_float(v) for v in values]


def parse_json(text: str) -> RaceDataset:
    """Parse JSON dataset (structured object or array of long-format records)."""
    data = json.loads(text.removeprefix("\ufeff"), object_pairs_hook=_unique_keys)

    if isinstance(data, list):
        data = {"records": data}

    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object or array.")

    title = str(data.get("title", "Bar Chart Race"))
    subtitle = str(data.get("subtitle", ""))
    source = str(data.get("source", ""))
    value_prefix = str(data.get("value_prefix", ""))
    value_suffix = str(data.get("value_suffix", ""))
    value_decimals = int(data.get("value_decimals", 1))
    total_label = str(data.get("total_label", "Total"))

    if "records" in data:
        if "series" in data:
            raise ValueError("Use either JSON records or series.")
        rows = data["records"]
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            raise ValueError("JSON array must contain record objects.")
        keys = {k for row in rows for k in row}
        normalized = {k.strip().lower(): k for k in keys}
        if len(keys) != len(normalized):
            raise ValueError("Use unique, consistent JSON record keys.")
        columns = _record_columns(normalized)
        if not columns:
            raise ValueError("JSON records must contain period, name, and value keys.")
        p_col, n_col, v_col, c_col = columns
        ds = _parse_long_rows(
            rows,
            period_col=p_col,
            name_col=n_col,
            value_col=v_col,
            cat_col=c_col,
            title=title,
            subtitle=subtitle,
            source=source,
            value_prefix=value_prefix,
            value_suffix=value_suffix,
            value_decimals=value_decimals,
        )
        ds.total_label = total_label
        ds.milestones = _read_milestones(data.get("milestones", []), ds)
        if isinstance(data.get("categories"), dict):
            ds.categories.update({str(k): str(v) for k, v in data["categories"].items()})
        return ds

    if "periods" in data and "series" in data:
        if not isinstance(data["periods"], list):
            raise ValueError("JSON periods must be a list.")
        period_labels = [_label(p, "period") for p in data["periods"]]
        periods = period_values(period_labels)
        series = data["series"]
        names: list[str] = []
        categories: dict[str, str] = {}
        cols: list[list[float]] = []

        if isinstance(series, dict):
            for name, vals in series.items():
                names.append(_label(name, "name"))
                cols.append(_column(vals, len(periods), name))
            if isinstance(data.get("categories"), dict):
                categories = {str(k): str(v) for k, v in data["categories"].items()}
        elif isinstance(series, list):
            for item in series:
                if not isinstance(item, dict):
                    raise ValueError("Each series must be an object.")
                n = _label(item.get("name"), "name")
                names.append(n)
                categories[n] = str(item.get("category", "Default"))
                cols.append(_column(item.get("values"), len(periods), n))
        else:
            raise ValueError("JSON 'series' must be a dict or list of series objects.")

        values = np.asarray(cols, dtype=np.float64).T
        ds = RaceDataset(
            periods=periods,
            period_labels=period_labels,
            names=names,
            values=values,
            categories=categories,
            title=title,
            subtitle=subtitle,
            source=source,
            value_prefix=value_prefix,
            value_suffix=value_suffix,
            value_decimals=value_decimals,
            total_label=total_label,
        )
        ds.milestones = _read_milestones(data.get("milestones", []), ds)
        return ds

    raise ValueError("JSON object must contain either 'records' or 'periods' + 'series'.")


def load_dataset(path: str | Path, **overrides: Any) -> RaceDataset:
    """Load a RaceDataset from a .csv or .json file path."""
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    suffix = p.suffix.lower()
    if suffix == ".json" or text.lstrip().startswith(("{", "[")):
        ds = parse_json(text)
    else:
        ds = parse_csv(text)

    ds._input_path = p.resolve()
    for key in ("title", "subtitle", "source", "value_prefix", "value_suffix", "value_decimals", "total_label"):
        if key in overrides and overrides[key] is not None:
            setattr(ds, key, overrides[key])
    return ds


def to_long_csv(dataset: RaceDataset) -> str:
    """Serialize a RaceDataset to long-format CSV (period,name,value,category)."""
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["period", "name", "value", "category"])
    for i, p_label in enumerate(dataset.period_labels):
        for j, name in enumerate(dataset.names):
            writer.writerow([p_label, name, float(dataset.values[i, j]), dataset.categories.get(name, "Default")])
    return buf.getvalue()


def _milestone_key(dataset: RaceDataset, milestone: Milestone) -> str:
    if milestone._period_key is not None:
        return milestone._period_key
    if milestone.period in dataset.periods:
        return dataset.period_labels[dataset.periods.index(milestone.period)]
    return str(milestone.period)


def to_json(dataset: RaceDataset, indent: int = 2) -> str:
    """Serialize a RaceDataset to structured JSON."""
    payload = {
        "title": dataset.title,
        "subtitle": dataset.subtitle,
        "source": dataset.source,
        "value_prefix": dataset.value_prefix,
        "value_suffix": dataset.value_suffix,
        "value_decimals": dataset.value_decimals,
        "total_label": dataset.total_label,
        "periods": dataset.period_labels,
        "series": [
            {
                "name": name,
                "category": dataset.categories.get(name, "Default"),
                "values": [float(dataset.values[i, j]) for i in range(dataset.n_periods)],
            }
            for j, name in enumerate(dataset.names)
        ],
        "milestones": [
            {
                "period": _milestone_key(dataset, m),
                "period_label": m.period_label,
                "label": m.label,
                "detail": m.detail,
            }
            for m in dataset.milestones
        ],
    }
    return json.dumps(payload, indent=indent, ensure_ascii=False)
