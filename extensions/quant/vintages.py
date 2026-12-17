"""Point-in-time snapshots and a small rolling forecast check for observed data."""

from collections.abc import Iterable, Mapping
from datetime import date
from itertools import groupby
from math import isfinite
from statistics import mean
from typing import Any

Row = dict[str, Any]
Rows = Iterable[Mapping[str, Any]]


def _text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a nonempty string")
    return value.strip()


def _day(value: Any, field: str) -> str:
    try:
        if isinstance(value, str) and date.fromisoformat(value).isoformat() == value:
            return value
    except ValueError:
        pass
    raise ValueError(f"{field} must be a calendar date in YYYY-MM-DD format")


def _releases(rows: Rows, cutoff: str, series: str | None) -> list[Row]:
    _day(cutoff, "cutoff")
    if not isinstance(rows, Iterable) or isinstance(rows, (str, bytes, Mapping)):
        raise ValueError("rows must be an iterable of observations")
    releases = {}
    units = {}
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError("each observation must be an object")
        name = _text(row.get("series"), "series")
        if series is not None and series != name:
            continue
        day = _day(row.get("available_on"), "available_on")
        period = _day(row.get("period"), "period")
        if day > cutoff or period > cutoff:
            continue
        if day < period:
            raise ValueError("an observation cannot be published before its period")
        unit = _text(row.get("unit"), "unit")
        if units.setdefault(name, unit) != unit:
            raise ValueError(f"mixed units in series {name}")
        value = row.get("value")
        if type(value) not in (float, int):
            raise ValueError("value must be numeric")
        try:
            value = float(value)
        except OverflowError as exc:
            raise ValueError("value exceeds the numeric range") from exc
        if not isfinite(value):
            raise ValueError("value must be finite")
        record = {
            "series": name,
            "period": period,
            "available_on": day,
            "value": value,
            "unit": unit,
            "source": _text(row.get("source"), "source"),
        }
        key = (day, name, period)
        if releases.setdefault(key, record) != record:
            raise ValueError(f"ambiguous same-day release for {name} {period} on {day}")
    return [releases[key] for key in sorted(releases)]


def as_of(rows: Rows, cutoff: str, *, series: str | None = None) -> list[Row]:
    """Return the latest known vintage per series and period through cutoff day."""
    if series is not None:
        series = _text(series, "series")
    latest = {(r["series"], r["period"]): r for r in _releases(rows, cutoff, series)}
    return [latest[key] for key in sorted(latest)]


def evaluate(rows: Rows, series: str, cutoff: str, *, window: int = 3) -> Row:
    """Score forecasts made at the close of days that advance the latest period.

    Each forecast uses a fixed trailing window of observations as published then.
    The target is the first release of the next period to advance the series.
    Late backfills and revisions can influence subsequent forecasts only.
    """
    series = _text(series, "series")
    if type(window) is not int or window < 1:
        raise ValueError("window must be a positive integer")
    releases = _releases(rows, cutoff, series)
    latest: dict[str, Row] = {}
    training: list[Row] = []
    predictions = []
    for day, group in groupby(releases, key=lambda row: row["available_on"]):
        batch = list(group)  # Sorted by period within each publication day.
        previous = max(latest, default="")
        target = next((r for r in batch if r["period"] > previous), None)
        if target and training:
            forecast = mean(row["value"] for row in training)
            naive = training[-1]["value"]
            actual = target["value"]
            error, naive_error = abs(forecast - actual), abs(naive - actual)
            if not isfinite(error) or not isfinite(naive_error):
                raise ValueError("forecast error exceeds the numeric range")
            predictions.append({
                "origin": training[-1]["available_on"],
                "training": training,
                "period": target["period"],
                "available_on": day,
                "source": target["source"],
                "actual": actual,
                "forecast": forecast,
                "naive": naive,
                "absolute_error": error,
                "naive_absolute_error": naive_error,
            })

        # Replace records instead of mutating the frozen inputs of earlier forecasts.
        latest.update((row["period"], row) for row in batch)
        if target and len(latest) >= window:
            training = [latest[p] for p in sorted(latest)[-window:]]

    return {
        "series": series,
        "unit": releases[0]["unit"] if releases else None,
        "cutoff": cutoff,
        "window": window,
        "status": "ok" if predictions else "unavailable",
        "reason": None if predictions else (
            f"Need {window} observed periods and a later release of a new period."
        ),
        "n": len(predictions),
        "mae": mean(p["absolute_error"] for p in predictions) if predictions else None,
        "naive_mae": mean(p["naive_absolute_error"] for p in predictions) if predictions else None,
        "predictions": predictions,
        "limitations": [
            "The trailing mean and last observation are simple historical benchmarks.",
            "The horizon is the next new period released, so elapsed time may vary.",
            "Only the first new period on a publication day is scored, at first release.",
            "Results depend on reliable vintage dates. Small samples can be misleading.",
        ],
    }
