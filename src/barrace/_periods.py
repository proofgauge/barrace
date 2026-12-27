"""Convert a single period convention to a strictly ordered timeline."""

from __future__ import annotations

import math
import re
from bisect import bisect_left
from datetime import UTC, date, datetime, timedelta

_QUARTER = re.compile(r"(\d{3,4})[-/ ]?Q([1-4])", re.I)
_MONTH = re.compile(r"(\d{4})[-/](\d{1,2})")
_DATE = re.compile(r"(\d{4})([-/])(\d{1,2})\2(\d{1,2})")
_CLOCK = re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d)?(?:Z|[+-]\d\d:[0-5]\d)?")
_YEAR = re.compile(r"([+-]?\d+)\s*(CE|AD)", re.I)
_EPOCH = datetime(1970, 1, 1)


def _point(label: str) -> tuple[str, float | None]:
    """Periods in one table must have compatible units and timezone conventions."""
    if match := _QUARTER.fullmatch(label):
        return "quarter", int(match[1]) + (int(match[2]) - 1) / 4
    if match := _MONTH.fullmatch(label):
        year, month = map(int, match.groups())
        date(year, month, 1)  # Validate rather than clip or wrap into another year.
        return "month", year + (month - 1) / 12
    if match := _DATE.fullmatch(label):
        day = date(int(match[1]), int(match[3]), int(match[4]))
        return "date", float(day.toordinal())
    if _CLOCK.fullmatch(label):
        instant = datetime.fromisoformat(label)
        kind = "local"
        if instant.tzinfo is not None:
            instant = instant.astimezone(UTC).replace(tzinfo=None)
            kind = "utc"
        return kind, (instant - _EPOCH).total_seconds()
    if match := _YEAR.fullmatch(label):
        return match[2].upper(), float(match[1])
    if re.match(r"^\d{3,4}(?:[-/]\d|[-/ ]?Q)", label, re.I):
        raise ValueError(f"Invalid calendar period {label!r}.")
    try:
        value = float(label)
    except ValueError:
        return "text", None
    if not math.isfinite(value):
        raise ValueError(f"Non-finite period {label!r}.")
    return "number", value


def period_values(labels: list[str]) -> list[float]:
    result = []
    kind = None
    for index, label in enumerate(labels):
        try:
            current, value = _point(label)
        except (OverflowError, ValueError) as exc:
            raise ValueError(f"Invalid period {label!r} ({exc})") from exc
        if kind is not None and kind != current:
            raise ValueError(f"Mixed period conventions at {label!r}. Use a single time unit.")
        kind = current
        result.append(float(index) if value is None else value)
    return result


def milestone_value(label: str, labels: list[str], periods: list[float]) -> float:
    if label in labels:
        return periods[labels.index(label)]
    kind, value = _point(label)
    if value is None or kind != _point(labels[0])[0] or not math.isfinite(value):
        raise ValueError(f"Milestone period {label!r} does not match the timeline.")
    return value


def period_label(period: float, periods: list[float], labels: list[str]) -> str:
    """Keep exact input labels and interpolate between the two adjacent labels."""
    if not math.isfinite(period):
        raise ValueError("A finite period is required.")
    right = bisect_left(periods, period)
    if right == len(periods):
        return labels[-1]
    if not right or periods[right] == period:
        return labels[right]
    left = right - 1
    fraction = (period - periods[left]) / (periods[right] - periods[left])
    first, last = labels[left], labels[right]
    nearest = first if fraction <= 0.5 else last
    kind, a = _point(first)
    other, b = _point(last)
    if a is None or b is None or kind != other:
        return nearest
    value = a + fraction * (b - a)
    if kind == "number":
        return str(round(value)) if a.is_integer() and b.is_integer() else nearest
    if kind in {"CE", "AD"}:
        return f"{round(value)} {kind}"
    if kind == "quarter":
        year, quarter = divmod(round(value * 4), 4)
        return f"{year} Q{quarter + 1}"
    if kind == "month":
        year, month = divmod(round(value * 12), 12)
        return f"{year:04d}-{month + 1:02d}"
    if kind == "date":
        return date.fromordinal(round(value)).isoformat()
    stamp = _EPOCH + timedelta(seconds=round(value))
    return stamp.isoformat() + ("Z" if kind == "utc" else "")
