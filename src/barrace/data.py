"""Data models and loaders for wide CSV, long CSV, and JSON bar-chart race datasets."""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass(frozen=True)
class Milestone:
    """An optional historical or economic milestone callout pinned to a period."""

    period: float
    label: str
    detail: str = ""
    period_label: str | None = None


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
        # If period labels are purely integer years (e.g. "1960", "2025"), format as integer year
        if all(re.fullmatch(r"-?d+", lbl.strip()) for lbl in self.period_labels):
            return f"{int(round(period_value))}"
        # If period labels have a year + suffix like "1500 CE", preserve suffix
        ce_match = [re.fullmatch(r"(-?d+)s*([A-Za-z]+)", lbl.strip()) for lbl in self.period_labels]
        if all(m is not None for m in ce_match):
            suffix = ce_match[0].group(2)  # type: ignore[union-attr]
            return f"{int(round(period_value))} {suffix}"
        # Otherwise pick nearest period label
        idx = int(np.argmin(np.abs(np.asarray(self.periods) - period_value)))
        return self.period_labels[idx]


def _parse_period_numeric(raw: str, fallback_index: int) -> float:
    s = raw.strip()
    try:
        return float(s)
    except ValueError:
        pass
    # Match leading year like "2020-01", "2020 Q2", "1500 CE"
    m_quarter = re.match(r"^(-?d{3,4})[-/s]?Q([1-4])$", s, re.IGNORECASE)
    if m_quarter:
        return float(m_quarter.group(1)) + (int(m_quarter.group(2)) - 1) * 0.25
    m_ym = re.match(r"^(-?d{3,4})[-/](d{1,2})(?:[-/](d{1,2}))?$", s)
    if m_ym:
        year = int(m_ym.group(1))
        month = max(1, min(12, int(m_ym.group(2))))
        day = int(m_ym.group(3)) if m_ym.group(3) else 1
        return year + (month - 1) / 12.0 + (day - 1) / 365.25
    m_year = re.match(r"^(-?d+)", s)
    if m_year:
        return float(m_year.group(1))
    return float(fallback_index)


def _clean_float(raw: Any) -> float:
    if raw is None:
        return 0.0
    if isinstance(raw, (int, float)):
        return float(raw)
    s = str(raw).strip().replace(",", "").replace("$", "").replace("%", "")
    if not s:
        return 0.0
    return float(s)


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
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("CSV input is empty.")

    reader = csv.DictReader(io.StringIO(cleaned))
    if not reader.fieldnames:
        raise ValueError("CSV must have a header row.")

    fields_lower = {f.strip().lower(): f for f in reader.fieldnames if f is not None}
    rows = list(reader)
    if not rows:
        raise ValueError("CSV has no data rows.")

    # Detect long format: has period/date/year + name/entity/label + value
    period_col = next((fields_lower[k] for k in ("period", "year", "date", "time") if k in fields_lower), None)
    name_col = next((fields_lower[k] for k in ("name", "entity", "label", "item", "country") if k in fields_lower), None)
    value_col = next((fields_lower[k] for k in ("value", "amount", "score", "gdp", "population") if k in fields_lower), None)
    cat_col = next((fields_lower[k] for k in ("category", "group", "region", "sector") if k in fields_lower), None)

    if period_col and name_col and value_col:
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
    wide_period_col = period_col or reader.fieldnames[0]
    entity_cols = [c for c in reader.fieldnames if c != wide_period_col and c is not None and c.strip()]
    if not entity_cols:
        raise ValueError("Wide CSV must have at least one entity column.")

    periods: list[float] = []
    period_labels: list[str] = []
    matrix: list[list[float]] = []

    for idx, row in enumerate(rows):
        p_raw = (row.get(wide_period_col) or "").strip()
        if not p_raw:
            continue
        periods.append(_parse_period_numeric(p_raw, idx))
        period_labels.append(p_raw)
        matrix.append([_clean_float(row.get(col)) for col in entity_cols])

    names = [c.strip() for c in entity_cols]
    return RaceDataset(
        periods=periods,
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
    period_order: list[str] = []
    period_seen: set[str] = set()
    name_order: list[str] = []
    name_seen: set[str] = set()
    categories: dict[str, str] = {}
    lookup: dict[tuple[str, str], float] = {}

    for row in rows:
        p_raw = str(row.get(period_col, "")).strip()
        n_raw = str(row.get(name_col, "")).strip()
        if not p_raw or not n_raw:
            continue
        if p_raw not in period_seen:
            period_seen.add(p_raw)
            period_order.append(p_raw)
        if n_raw not in name_seen:
            name_seen.add(n_raw)
            name_order.append(n_raw)
        lookup[(p_raw, n_raw)] = _clean_float(row.get(value_col))
        if cat_col:
            c_raw = str(row.get(cat_col, "")).strip()
            if c_raw:
                categories[n_raw] = c_raw

    periods = [_parse_period_numeric(p, idx) for idx, p in enumerate(period_order)]
    values = np.zeros((len(period_order), len(name_order)), dtype=np.float64)
    for i, p in enumerate(period_order):
        for j, n in enumerate(name_order):
            values[i, j] = lookup.get((p, n), 0.0)

    return RaceDataset(
        periods=periods,
        period_labels=period_order,
        names=name_order,
        values=values,
        categories=categories,
        title=title,
        subtitle=subtitle,
        source=source,
        value_prefix=value_prefix,
        value_suffix=value_suffix,
        value_decimals=value_decimals,
    )


def parse_json(text: str) -> RaceDataset:
    """Parse JSON dataset (structured object or array of long-format records)."""
    data = json.loads(text)

    if isinstance(data, list):
        if not data or not isinstance(data[0], dict):
            raise ValueError("JSON array must contain record objects.")
        sample = data[0]
        keys = {k.lower(): k for k in sample}
        p_col = next((keys[k] for k in ("period", "year", "date", "time") if k in keys), None)
        n_col = next((keys[k] for k in ("name", "entity", "label") if k in keys), None)
        v_col = next((keys[k] for k in ("value", "amount", "score") if k in keys), None)
        c_col = next((keys[k] for k in ("category", "group", "region", "sector") if k in keys), None)
        if not (p_col and n_col and v_col):
            raise ValueError("JSON records must contain period, name, and value keys.")
        return _parse_long_rows(
            data,
            period_col=p_col,
            name_col=n_col,
            value_col=v_col,
            cat_col=c_col,
            title="Bar Chart Race",
            subtitle="",
            source="",
            value_prefix="",
            value_suffix="",
            value_decimals=1,
        )

    if not isinstance(data, dict):
        raise ValueError("JSON root must be an object or array.")

    title = str(data.get("title", "Bar Chart Race"))
    subtitle = str(data.get("subtitle", ""))
    source = str(data.get("source", ""))
    value_prefix = str(data.get("value_prefix", ""))
    value_suffix = str(data.get("value_suffix", ""))
    value_decimals = int(data.get("value_decimals", 1))
    total_label = str(data.get("total_label", "Total"))

    milestones: list[Milestone] = []
    for idx, m in enumerate(data.get("milestones", [])):
        p_raw = str(m.get("period", ""))
        milestones.append(
            Milestone(
                period=_parse_period_numeric(p_raw, idx),
                label=str(m.get("label", "")),
                detail=str(m.get("detail", "")),
                period_label=str(m.get("period_label") or p_raw),
            )
        )

    if "records" in data and isinstance(data["records"], list):
        ds = parse_json(json.dumps(data["records"]))
        ds.title = title
        ds.subtitle = subtitle
        ds.source = source
        ds.value_prefix = value_prefix
        ds.value_suffix = value_suffix
        ds.value_decimals = value_decimals
        ds.total_label = total_label
        ds.milestones = milestones
        if isinstance(data.get("categories"), dict):
            ds.categories.update({str(k): str(v) for k, v in data["categories"].items()})
        return ds

    if "periods" in data and "series" in data:
        period_labels = [str(p) for p in data["periods"]]
        periods = [_parse_period_numeric(p, idx) for idx, p in enumerate(period_labels)]
        series = data["series"]
        names: list[str] = []
        categories: dict[str, str] = {}
        cols: list[list[float]] = []

        if isinstance(series, dict):
            for name, vals in series.items():
                names.append(str(name))
                cols.append([_clean_float(v) for v in vals])
            if isinstance(data.get("categories"), dict):
                categories = {str(k): str(v) for k, v in data["categories"].items()}
        elif isinstance(series, list):
            for item in series:
                n = str(item["name"])
                names.append(n)
                categories[n] = str(item.get("category", "Default"))
                cols.append([_clean_float(v) for v in item["values"]])
        else:
            raise ValueError("JSON 'series' must be a dict or list of series objects.")

        values = np.asarray(cols, dtype=np.float64).T
        return RaceDataset(
            periods=periods,
            period_labels=period_labels,
            names=names,
            values=values,
            categories=categories,
            milestones=milestones,
            title=title,
            subtitle=subtitle,
            source=source,
            value_prefix=value_prefix,
            value_suffix=value_suffix,
            value_decimals=value_decimals,
            total_label=total_label,
        )

    raise ValueError("JSON object must contain either 'records' or 'periods' + 'series'.")


def load_dataset(path: str | Path, **overrides: Any) -> RaceDataset:
    """Load a RaceDataset from a .csv or .json file path."""
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    suffix = p.suffix.lower()
    if suffix == ".json" or text.lstrip().startswith(("{", "[")):
        ds = parse_json(text)
    else:
        ds = parse_csv(text)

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
            writer.writerow([p_label, name, f"{dataset.values[i, j]:g}", dataset.categories.get(name, "Default")])
    return buf.getvalue()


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
                "values": [round(float(dataset.values[i, j]), 4) for i in range(dataset.n_periods)],
            }
            for j, name in enumerate(dataset.names)
        ],
        "milestones": [
            {
                "period": m.period_label or str(m.period),
                "label": m.label,
                "detail": m.detail,
            }
            for m in dataset.milestones
        ],
    }
    return json.dumps(payload, indent=indent, ensure_ascii=False)
