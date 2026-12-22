"""Adapt legacy trip JSON to the existing history frontend contract.

This adapter does not read files, query a database, or infer engine samples from
GPS track points. Original fields are retained; normalized fields are aliases.
"""

from collections.abc import Mapping
import math


_SUMMARY_FIELDS = (
    "duration_s", "distance_km", "speed_min", "speed_max", "speed_avg",
    "rpm_min", "rpm_max", "rpm_avg", "coolant_temp_min", "coolant_temp_max",
    "coolant_temp_avg", "intake_temp_min", "intake_temp_max", "intake_temp_avg",
    "stft_b1_avg", "stft_b1_min", "stft_b1_max", "ltft_b1_avg", "ltft_b1_min",
    "ltft_b1_max", "fuel_trim_total_avg", "rich_event_count", "lean_event_count",
    "sample_count",
)


def _first_present(*values):
    """Keep legitimate zero values; only None means an absent field."""
    return next((value for value in values if value is not None), None)


def _route_points(points):
    if not isinstance(points, list):
        return []
    route = []
    for point in points:
        if not isinstance(point, Mapping):
            continue
        lat, lon = point.get("lat"), point.get("lon")
        if isinstance(lat, bool) or isinstance(lon, bool):
            continue
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError, OverflowError):
            continue
        if not (math.isfinite(lat) and math.isfinite(lon)):
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            route.append({**point, "lat": lat, "lon": lon})
    return route


def normalize_file_trip(payload, include_samples=False) -> dict:
    """Return history-compatible aliases without manufacturing observations.

    ``include_samples`` only exposes an existing sample list. Legacy ``track``
    contains GPS points, so it can populate ``route`` but never ``samples`` or
    ``sample_count``. Missing times, summary values and classifications remain
    unknown. Existing flat fields take precedence over nested legacy values.
    """
    if not isinstance(payload, Mapping):
        raise TypeError("trip payload must be a mapping")

    result = dict(payload)
    stats = payload.get("stats")
    stats = stats if isinstance(stats, Mapping) else {}
    for field in _SUMMARY_FIELDS:
        if result.get(field) is None and field in stats:
            result[field] = stats[field]

    aliases = {
        "started_at": (payload.get("start_time"),),
        "ended_at": (payload.get("end_time"),),
        "duration_s": (payload.get("duration_seconds"), stats.get("duration")),
        "distance_km": (stats.get("distance"),),
        "coolant_temp_min": (stats.get("temp_min"),),
        "coolant_temp_max": (stats.get("temp_max"),),
        "coolant_temp_avg": (stats.get("temp_avg"),),
    }
    for field, alternatives in aliases.items():
        result[field] = _first_present(result.get(field), *alternatives)

    route = payload.get("route")
    if not isinstance(route, list):
        route = payload.get("track")
    result["route"] = _route_points(route)

    # Do not turn sparse GPS points into alleged OBD measurements.
    if include_samples:
        samples = payload.get("samples")
        result["samples"] = [dict(item) for item in samples if isinstance(item, Mapping)] if isinstance(samples, list) else []
    else:
        result.pop("samples", None)
    return result
