"""Pure, conservative engine-use windows over immutable public samples.

The beginning is collection time; engine_started_at is the first observed
positive RPM, not a back-calculated ignition time. Engine stop is an observed
RPM-zero pattern, never a statement about key position. Counts retain member
records; durations/integration operate on unique acquisition timestamps.
Only normalized rpm, obd_speed and engine_runtime_seconds are read. Raw
values, location, profiles, free metadata and notice text are never used.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
import re


RULE_VERSION = "engine-use-windows-v1"
_RULES = {
    "time_source": "acquired_at",
    "stop_min_unique_samples": 3,
    "stop_min_span_seconds": 5.0,
    "evidence_max_interval_seconds": 5.0,
    "context_gap_seconds": 120.0,
    "uptime_max_seconds": 65535.0,
    "uptime_wrap_modulus_seconds": 65536.0,
    "uptime_tolerance_seconds": 3.0,
    "uptime_confirmation_seconds": 10.0,
    "integration_max_interval_seconds": 5.0,
    "speed_max_kmh": 300.0,
    "speed_change_max_mps2": 15.0,
    "distance_method": "trapezoidal_obd_speed_on_covered_running_intervals",
    "threshold_scope": "operational_evidence_filters_not_manufacturer_diagnostic_limits",
}
_CHANNELS = {"rpm": "kc", "obd_speed": "kd", "engine_runtime_seconds": "k1f"}
_PID = re.compile(r"k([0-9a-f]{1,8})", re.I)
_DTC = re.compile(r"[PCBU][0-3][0-9A-F]{3}")


def _number(value):
    if value is None or isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _id(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value if value >= 0 else None
    n = _number(value)
    return int(n) if n is not None and n >= 0 and n.is_integer() else None


def _time(value):
    n = _number(value)
    if n is None or n < 0:
        return None
    try:
        datetime.fromtimestamp(n, timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return n


def _pid(value):
    match = _PID.fullmatch(value) if isinstance(value, str) else None
    return "k" + format(int(match[1], 16), "x") if match else None


def _clock(data):
    t, received = _time(data.get("acquired_at")), _time(data.get("received_at"))
    if data.get("acquisition_state") in {"missing", "invalid", "conflicting"}:
        t = None
    bad = data.get("clock_incoherent") is True or (t is not None and received is not None and t > received + 5)
    return t, received, bad


def _sample_rows(samples):
    by_id, rejected_ids, rejected_count, conflicted_ids = {}, set(), 0, set()
    for data in samples or []:
        if not isinstance(data, dict):
            rejected_count += 1
            continue
        ident = _id(data.get("id"))
        t, received, bad_clock = _clock(data)
        if ident is None or t is None or bad_clock or ident in conflicted_ids:
            rejected_count += 1
            if ident is not None:
                rejected_ids.add(ident)
            continue
        invalid = set()
        for key in ("invalid_pids", "alias_conflicts"):
            if isinstance(data.get(key), (list, tuple, set)):
                invalid.update(_pid(v) for v in data[key])
        incoming = data.get("metrics")
        incoming = incoming if isinstance(incoming, dict) else {}
        metrics = {}
        for key, pid in _CHANNELS.items():
            value = None if pid in invalid else _number(incoming.get(key))
            if value is not None and (value < 0 or (key == "engine_runtime_seconds" and value > 65535)):
                value = None
            metrics[key] = value
        row = {"id": ident, "t": t, "received": received, **metrics}
        if ident in by_id:
            if row == by_id[ident]:
                rejected_count += 1  # an already represented technical record
            else:
                rejected_count += 2
                rejected_ids.add(ident)
                conflicted_ids.add(ident)
                del by_id[ident]
            continue
        by_id[ident] = row
    return sorted(by_id.values(), key=lambda r: (r["t"], r["id"])), sorted(rejected_ids), rejected_count


def _points(rows, rejected_ids):
    grouped = defaultdict(list)
    for row in rows:
        grouped[row["t"]].append(row)
    result = []
    for t, members in sorted(grouped.items()):
        item = {"t": t, "rows": members, "conflicts": set(), "barrier": False}
        for channel in _CHANNELS:
            values = {r[channel] for r in members if r[channel] is not None}
            item[channel] = next(iter(values)) if len(values) == 1 else None
            if len(values) > 1:
                item["conflicts"].add(channel)
        if result:
            previous = result[-1]
            lo, hi = sorted((min(r["id"] for r in previous["rows"]), min(r["id"] for r in members)))
            missing_between = bisect_right(rejected_ids, lo) < bisect_left(rejected_ids, hi)
            item["barrier"] = bool(item["conflicts"] or previous["conflicts"] or missing_between)
        else:
            item["barrier"] = bool(item["conflicts"])
        item["index"] = len(result)
        result.append(item)
    return result


def _positive(point):
    return point["rpm"] is not None and point["rpm"] > 0


def _runtime_progress(previous, current):
    """Counter-compatible elapsed time, including a possible 16-bit wrap."""
    if previous is None or not _positive(previous) or not _positive(current):
        return False
    a, b = previous["engine_runtime_seconds"], current["engine_runtime_seconds"]
    dt = current["t"] - previous["t"]
    if a is None or b is None or not 0 < dt <= 65535 + 3:
        return False
    delta = b-a
    if delta < 0:
        delta += 65536
    return abs(delta-dt) <= _RULES["uptime_tolerance_seconds"]


def _next_runtime_changes(points):
    # Corroboration cannot come from a later engine use, or bridge unknown RPM.
    # Build continuous positive-RPM chains before looking ahead in the counter.
    chains, current, previous = [], [], None
    for point in points:
        valid = _positive(point) and not point["conflicts"]
        broken = (not valid or previous is None or point["barrier"]
                  or point["t"]-previous["t"] > _RULES["evidence_max_interval_seconds"])
        if broken:
            if current:
                chains.append(current)
            current = []
        if valid and point["engine_runtime_seconds"] is not None:
            current.append(point)
        previous = point if valid else None
    if current:
        chains.append(current)
    result = {}
    for candidates in chains:
        next_changed = None
        for i in range(len(candidates)-1, -1, -1):
            if i+1 < len(candidates) and candidates[i+1]["engine_runtime_seconds"] != candidates[i]["engine_runtime_seconds"]:
                next_changed = candidates[i+1]
            result[candidates[i]["index"]] = next_changed
    return result


def _runtime_reset(previous, current, later):
    if previous is None or later is None or current["conflicts"] or current["barrier"]:
        return False
    if not (_positive(previous) and _positive(current) and _positive(later)):
        return False
    a, b, c = (p["engine_runtime_seconds"] for p in (previous, current, later))
    if a is None or b is None or c is None:
        return False
    dt, confirmation_dt = current["t"]-previous["t"], later["t"]-current["t"]
    return (dt > 0 and a-b > 3 and b <= dt+3 and not _runtime_progress(previous, current)
            and 0 < confirmation_dt <= 10 and c > b
            and abs((c-b)-confirmation_dt) <= 3)


def _new_window(reason, confidence):
    return {"points": [], "start_reason": reason, "end_reason": None, "confidence": confidence,
            "engine_started_at": None, "engine_stopped_at": None, "zero_run": [],
            "last_runtime": None, "forced_end": False, "events": []}


def _divide(points):
    windows, current = [], None
    next_changes = _next_runtime_changes(points)
    for point in points:
        if current is None:
            current = _new_window("collection_start", "observed")
            windows.append(current)
        elif current["engine_stopped_at"] is not None:
            if _positive(point):
                current = _new_window("rpm_restart", "observed")
                windows.append(current)
            # A stopped tail stays context of this use until a new positive RPM.
        else:
            prev = current["points"][-1]
            reset = _runtime_reset(current["last_runtime"], point, next_changes.get(point["index"]))
            gap = point["t"]-prev["t"] >= _RULES["context_gap_seconds"]
            continues = _runtime_progress(current["last_runtime"], point)
            if reset or (gap and not continues):
                reason = "uptime_reset" if reset else "gap_without_continuity"
                confidence = "inferred" if reset else "uncertain"
                current["end_reason"] = reason
                current["confidence"] = confidence
                current["forced_end"] = True
                current = _new_window(reason, confidence)
                windows.append(current)
        current["points"].append(point)
        if _positive(point):
            if current["engine_started_at"] is None:
                current["engine_started_at"] = point["t"]
            current["zero_run"] = []
            if point["engine_runtime_seconds"] is not None:
                baseline = current["last_runtime"]
                if baseline is None or _runtime_progress(baseline, point):
                    current["last_runtime"] = point
        elif current["engine_stopped_at"] is None and current["engine_started_at"] is not None:
            zeros = current["zero_run"]
            if point["rpm"] != 0 or point["conflicts"]:
                current["zero_run"] = []
            else:
                if point["barrier"] or (zeros and point["t"]-zeros[-1]["t"] > 5):
                    zeros = []
                    current["zero_run"] = zeros
                zeros.append(point)
                if len(zeros) >= 3 and point["t"]-zeros[0]["t"] >= 5:
                    current["engine_stopped_at"] = zeros[0]["t"]
                    current["end_reason"] = "rpm_zero_sustained"
    return windows


def _events(events):
    result, unassigned, seen = [], 0, set()
    for raw in events or []:
        if not isinstance(raw, dict):
            unassigned += 1
            continue
        ident = _id(raw.get("id", raw.get("event_id")))
        t, received, bad = _clock(raw)
        if ident is None or t is None or bad or ident in seen:
            unassigned += 1
            continue
        seen.add(ident)
        codes = raw.get("reported_codes", [])
        codes = sorted({c.upper() for c in codes if isinstance(c, str) and _DTC.fullmatch(c.upper())}) if isinstance(codes, list) else []
        kind = raw.get("kind")
        kind = kind if kind in ("torque_reported_pending_dtc", "torque_reported_operating_temperature") else "torque_reported_event"
        result.append({"id": ident, "t": t, "received": received, "codes": codes, "kind": kind})
    return sorted(result, key=lambda e: (e["t"], e["id"])), unassigned


def _integrate(points, end):
    engine, moving, stationary, distance, covered = 0.0, 0.0, 0.0, 0.0, 0.0
    for a, b in zip(points, points[1:]):
        if b["t"] > end:
            break
        dt = b["t"]-a["t"]
        if not 0 < dt <= 5 or b["barrier"] or a["conflicts"] or b["conflicts"] or not (_positive(a) and _positive(b)):
            continue
        engine += dt
        va, vb = a["obd_speed"], b["obd_speed"]
        if va is None or vb is None or not (0 <= va <= 300 and 0 <= vb <= 300):
            continue
        if abs(vb-va)/3.6/dt > 15:
            continue
        distance += (va/2+vb/2) * dt/3600
        covered += dt
        if va > 0 and vb > 0:
            moving += dt
        elif va == 0 and vb == 0:
            stationary += dt
    return engine, moving, stationary, distance if covered else None, covered


def _item(window, session_id):
    points = window["points"]
    first, last = points[0]["t"], points[-1]["t"]
    stopped, started = window["engine_stopped_at"], window["engine_started_at"]
    rows = [r for p in points for r in p["rows"]]
    ident = "use-" + hashlib.sha256((session_id + "\0" + str(min(r["id"] for r in rows))).encode()).hexdigest()[:24]
    engine, moving, stationary, distance, covered = _integrate(points, stopped if stopped is not None else last)
    duration = max(0.0, (stopped if stopped is not None else last)-first)
    running, zero, unknown = 0, 0, 0
    for p in points:
        for row in p["rows"]:
            rpm = None if "rpm" in p["conflicts"] else row["rpm"]
            if rpm is None:
                unknown += 1
            elif rpm > 0:
                running += 1
            else:
                zero += 1
    if window["forced_end"]:
        status = "ended_uncertain"
    elif stopped is not None:
        status = "engine_stopped"
    elif started is None:
        status = "collecting"
    elif _positive(points[-1]):
        status = "engine_running"
    elif points[-1]["rpm"] == 0:
        status = "stop_pending"
    else:
        status = "signal_unknown"
    post_samples = [r["id"] for p in points if stopped is not None and p["t"] >= stopped for r in p["rows"]]
    post_events = [e["id"] for e in window["events"] if stopped is not None and e["t"] >= stopped]
    membership = {"sample_ids": [r["id"] for r in rows], "event_ids": [e["id"] for e in window["events"]],
                  "post_stop_sample_ids": post_samples, "post_stop_event_ids": post_events}
    notes = ["Horários são de aquisição. A primeira rotação positiva é observada, não o instante físico comprovado da partida.",
             "RPM zero sustentado indica parada observada do motor; não comprova posição da chave.",
             "Tempos e distância usam somente pares próximos e coerentes. Lacunas e transições não são preenchidas; distância não equivale ao odômetro."]
    if started is None:
        notes.append("Coleta sem RPM positivo observado: não foi inventado um percurso ou funcionamento do motor.")
    if window["start_reason"] == "gap_without_continuity" or window["end_reason"] == "gap_without_continuity":
        notes.append("Limite de contexto por lacuna sem continuidade verificável do contador; não é prova de desligamento ou nova partida.")
    if window["start_reason"] == "uptime_reset" or window["end_reason"] == "uptime_reset":
        notes.append("Delimitação inferida por reinício coerente e corroborado do contador de funcionamento; a parada física não foi observada.")
    if any(p["conflicts"] for p in points):
        notes.append("Há valores conflitantes no mesmo horário de aquisição; esses pontos não confirmam paradas nem integram tempo ou distância.")
    if any(len(p["rows"]) > 1 for p in points):
        notes.append("Horários repetidos contam como registros, mas uma única observação temporal para confirmação e integração.")
    if post_samples:
        notes.append("A cauda após a parada permanece como contexto desta janela, sem aumentar sua duração operacional ou distância. Avisos nessa cauda têm associação apenas temporal.")
    item = {"id": ident, "kind": "engine_use" if started is not None else "collection_only",
            "start_at": first, "last_acquired_at": last, "engine_started_at": started, "engine_stopped_at": stopped,
            "status": status, "start_reason": window["start_reason"], "end_reason": window["end_reason"],
            "confidence": window["confidence"], "sample_count": len(rows), "event_count": len(window["events"]),
            "running_sample_count": running, "zero_sample_count": zero, "unknown_sample_count": unknown,
            "post_stop_sample_count": len(post_samples), "duration_seconds": duration,
            "engine_running_seconds": engine, "moving_seconds": moving, "stationary_running_seconds": stationary,
            "distance_km": distance, "distance_covered_seconds": covered,
            "uncovered_seconds": max(0.0, duration-covered), "notes": notes}
    digest = hashlib.sha256()
    digest.update(json.dumps([RULE_VERSION, item], ensure_ascii=False, sort_keys=True, allow_nan=False).encode())
    for row in rows:
        digest.update(json.dumps([row["id"], row["t"], row["received"], row["rpm"], row["obd_speed"],
                                  row["engine_runtime_seconds"]], allow_nan=False).encode())
    for event in window["events"]:
        digest.update(json.dumps(event, sort_keys=True, allow_nan=False).encode())
    item["revision"] = digest.hexdigest()
    return item, membership


def segment_windows(samples, events, *, session_id):
    """Return derived windows and internal memberships, without mutations."""
    if not isinstance(session_id, str) or not session_id:
        raise ValueError("session_id must be a nonempty opaque string")
    rows, rejected_ids, rejected_samples = _sample_rows(samples)
    points = _points(rows, rejected_ids)
    windows = _divide(points)
    public_events, rejected_events = _events(events)
    starts = [w["points"][0]["t"] for w in windows]
    for event in public_events:
        index = bisect_right(starts, event["t"])-1
        if index < 0 or event["t"] > windows[index]["points"][-1]["t"]:
            rejected_events += 1
        else:
            windows[index]["events"].append(event)
    items, memberships = [], {}
    for window in windows:
        item, membership = _item(window, session_id)
        items.append(item)
        memberships[item["id"]] = membership
    return {"rule_version": RULE_VERSION, "items": items, "memberships": memberships,
            "unassigned": {"sample_count": rejected_samples, "event_count": rejected_events},
            "rules": dict(_RULES)}
