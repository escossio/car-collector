"""Durable, private Torque audit store with a sanitized read API.

Integration: ``DiagnosticStore(Path(data_dir)).ingest(pairs, received_at, method,
transport=None)`` commits before returning. ``pairs`` preserves order, repeats,
empty values and unknown keys. Optional transport holds original request bytes
(e.g. query_base64/body_base64/content_type); neither is returned by read methods.

Public methods return JSON-safe dictionaries. ``sessions`` and ``fields`` have
``items``. ``samples``/``events`` use an exclusive integer ID cursor ``after``;
``next_after`` is the last returned ID, and ``has_more`` controls pagination.
``samples(order='desc')`` is a latest-N view; export uses ascending order.
Times are epoch seconds and accompanying ISO UTC strings. Acquisition and
receipt are separate; missing acquisition is never invented from receipt.

Only an explicit allowlist of non-location PIDs exposes numerical values.
Unknown PIDs retain presence/quality counts, but values and arbitrary metadata
remain private. Known metadata names/units are mapped to fixed labels, never
echoed. Notice text stays private; public events describe source and observed
code strings, without treating them as an ECU-confirmed DTC.
Field descriptors include fixed ``source``/``source_label`` for explicitly
classified Torque calculations, reported signals and phone sensors; other
fields return null for these labels. New extended metrics require a compatible
``defaultUnit``. A display preference (``userUnit``) cannot supply that unit.
"""

from __future__ import annotations

import hashlib
import copy
import json
import math
import os
import re
import sqlite3
import time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any

from torque_pid_extensions import (
    CUSTOM_GUARDS, EXTENDED_KNOWN, EXTENDED_SAFE_UNITS, EXTENDED_SOURCES,
    FIELD_NOTES, PRIVATE_LOCATION_PIDS, PRIVATE_VALUE_PIDS, UNIT_STATUS,
)


# Bounds apply only to read-side correlation; ingestion and exports stay complete.
ANALYSIS_SAMPLE_LIMIT = 20_000
ANALYSIS_EVENT_LIMIT = 200
ANALYSIS_WINDOW_LIMIT = 5_000
WINDOW_SAMPLE_LIMIT = 100_000
WINDOW_EVENT_LIMIT = 5_000


_PID = re.compile(r"^k([0-9a-f]{1,8})$", re.I)
_META = re.compile(r"^(userFullName|userShortName|defaultUnit|userUnit)([0-9a-f]{1,8})$", re.I)
# Match one complete DTC token. Torque's notices may spell it as "P  0  3  0  4".
# Only horizontal whitespace is allowed inside the token: do not concatenate
# arbitrary text, line breaks, bare numbers, or a truncated longer digit group.
_CODE = re.compile(
    r"(?<!\w)([PCBU][ \t\u00a0]*[0-3](?:[ \t\u00a0]*[0-9A-F]){3})"
    r"(?!\w)(?![ \t\u00a0]+[0-9](?!\w))", re.I)
_NOTICE_CLASSES = {
    "org.prowl.torque.map.notices.pendingfaultlognotice": "pending_fault_log",
    "pendingfaultlognotice": "pending_fault_log",
    "org.prowl.torque.map.notices.faultlognotice": "fault_log",
    "faultlognotice": "fault_log",
    "org.prowl.torque.map.notices.tripnotice": "trip",
    "tripnotice": "trip",
    "org.prowl.torque.map.notices.operatingtemperaturenotice": "operating_temperature",
    "operatingtemperaturenotice": "operating_temperature",
}
_GPS_PIDS = {"kff1001", "kff1005", "kff1006", "kff1007", "kff1008", "kff1009", "kff100a", "kff100b"}
# pid: public metric, fixed label, standard transmitted unit
_KNOWN = {
    "k3": ("fuel_system_status", "Estado do sistema de combustível", "code"),
    "k4": ("engine_load", "Carga calculada", "%"),
    "k5": ("coolant_temp", "Temperatura de arrefecimento", "°C"),
    "k6": ("stft_b1", "STFT banco 1", "%"),
    "k7": ("ltft_b1", "LTFT banco 1", "%"),
    "k8": ("stft_b2", "STFT banco 2", "%"),
    "k9": ("ltft_b2", "LTFT banco 2", "%"),
    "kb": ("map_kpa", "Pressão MAP", "kPa"),
    "kc": ("rpm", "Rotação do motor", "rpm"),
    "kd": ("obd_speed", "Velocidade OBD", "km/h"),
    "ke": ("ignition_advance", "Avanço de ignição", "°"),
    "kf": ("intake_temp", "Temperatura do ar de admissão", "°C"),
    "k10": ("maf_gs", "Massa de ar MAF", "g/s"),
    "k11": ("throttle_absolute", "Borboleta absoluta", "%"),
    "k1f": ("engine_runtime_seconds", "Tempo de funcionamento desde a partida", "s"),
    "k21": ("distance_mil_on_km", "Distância percorrida com MIL ligada", "km"),
    "k31": ("distance_since_dtc_clear_km", "Distância desde a limpeza dos códigos", "km"),
    "k14": (None, "PID 0x14 · semântica não confirmada", None),
    "k15": (None, "PID 0x15 · semântica não confirmada", None),
    "k33": ("barometric_pressure", "Pressão barométrica", "kPa"),
    "k3c": ("catalyst_temp_b1s1", "Temperatura do catalisador B1S1", "°C"),
    "k42": ("battery_voltage", "Tensão da ECU", "V"),
    "k43": ("absolute_load", "Carga absoluta", "%"),
    "k44": ("equivalence_ratio", "Lambda comandado", "ratio"),
    "k45": ("throttle_relative", "Borboleta relativa", "%"),
    "k46": ("ambient_temp", "Temperatura ambiente", "°C"),
    "k47": ("throttle_absolute_b", "Borboleta absoluta B", "%"),
    "kff1214": ("o2_b1s1_voltage", "Sonda B1S1 · tensão", "V"),
    "kff1215": ("o2_b1s2_voltage", "Sonda B1S2 · tensão", "V"),
    "kff1238": ("adapter_voltage", "Tensão informada pelo adaptador OBD", "V"),
    "kff1240": ("equivalence_ratio_measured_b1s1", "Razão de equivalência medida B1S1", "ratio"),
    "kff1249": ("afr_measured_b1s1", "AFR medido B1S1", ":1"),
    "kff124d": ("afr_commanded", "AFR comandado", ":1"),
    "kff1202": ("torque_boost_vacuum_psi", "Boost/vácuo informado pelo Torque", "psi"),
    "kff1203": ("torque_economy_instant_km_l", "Rendimento instantâneo calculado pelo Torque", "km/L"),
    "kff125a": ("torque_fuel_flow_cc_min", "Vazão de combustível por minuto estimada pelo Torque", "cc/min"),
    "kff125d": ("torque_fuel_flow_l_h", "Vazão de combustível por hora estimada pelo Torque", "L/h"),
    "kff126b": ("torque_fuel_remaining_calculated_pct", "Combustível restante calculado pelo Torque a partir do perfil", "%"),
    "kff1271": ("torque_fuel_used_trip_l", "Combustível usado na viagem calculado pelo Torque", "L"),
    "kff5202": ("torque_economy_long_term_km_l", "Rendimento médio de longo prazo calculado pelo Torque", "km/L"),
    "kff1220": ("phone_acceleration_x_g", "Aceleração do celular · eixo X", "g"),
    "kff1221": ("phone_acceleration_y_g", "Aceleração do celular · eixo Y", "g"),
    "kff1222": ("phone_acceleration_z_g", "Aceleração do celular · eixo Z", "g"),
    "kff1223": ("phone_acceleration_total_g", "Aceleração do celular · total", "g"),
    "kff1239": ("phone_gps_accuracy_m", "Precisão GPS informada pelo celular", "m"),
    "kff1226": ("torque_wheel_power_hp", "Potência estimada nas rodas pelo Torque · hp", "hp"),
    "kff1273": ("torque_wheel_power_kw", "Potência estimada nas rodas pelo Torque · kW", "kW"),
}
# These additions were identified from received Torque metadata. Keep their
# provenance explicit and require a compatible transmitted (default) unit.
# A reported boost value does not establish the producer's calculation method,
# an ECU sensor reading, MAP, or fuel-rail pressure.
_SIGNAL_SOURCES = {
    "kff1202": ("torque_reported", "Informado pelo Torque; método não confirmado"),
    "kff1203": ("torque_calculated", "Calculado pelo Torque"),
    "kff125a": ("torque_calculated", "Vazão estimada pelo Torque; não é leitura de um sensor de vazão"),
    "kff125d": ("torque_calculated", "Vazão estimada pelo Torque; não é leitura de um sensor de vazão"),
    "kff126b": ("torque_calculated", "Calculado pelo Torque a partir do perfil; não é leitura do nível do tanque"),
    "kff1271": ("torque_calculated", "Calculado pelo Torque"),
    "kff5202": ("torque_calculated", "Calculado pelo Torque"),
    "kff1220": ("phone_sensor", "Sensor do celular via Torque"),
    "kff1221": ("phone_sensor", "Sensor do celular via Torque"),
    "kff1222": ("phone_sensor", "Sensor do celular via Torque"),
    "kff1223": ("phone_sensor", "Sensor do celular via Torque"),
    "kff1239": ("phone_gnss", "Precisão do GPS do celular via Torque; sem coordenadas"),
    "kff1226": ("torque_calculated", "Estimativa do Torque; não é medição de dinamômetro"),
    "kff1273": ("torque_calculated", "Estimativa do Torque; não é medição de dinamômetro"),
}
_SAFE_UNITS = {
    "": "ratio", "ratio": "ratio", "lambda": "ratio", "rpm": "rpm",
    "%": "%", "v": "V", "volt": "V", "volts": "V", "kpa": "kPa",
    "psi": "psi", "g/s": "g/s", "g/sec": "g/s", "km/h": "km/h",
    "mph": "mph", "°c": "°C", "c": "°C", "°f": "°F", "f": "°F",
    "°": "°", "deg": "°", ":1": ":1", "code": "code",
    "kpl": "km/L", "km/l": "km/L", "cc/min": "cc/min",
    "l/hr": "L/h", "l/h": "L/h", "l": "L", "g": "g",
    "m": "m", "hp": "hp", "kw": "kW",
    "km": "km", "kilometer": "km", "kilometers": "km", "kilometre": "km", "kilometres": "km",
    "s": "s", "sec": "s", "second": "s", "seconds": "s", "segundos": "s",
}

_KNOWN.update(EXTENDED_KNOWN)
_SIGNAL_SOURCES.update(EXTENDED_SOURCES)
_SAFE_UNITS.update(EXTENDED_SAFE_UNITS)
_GPS_PIDS.update(PRIVATE_LOCATION_PIDS)


def canonical_pid(key: str) -> str | None:
    match = _PID.fullmatch(key)
    return "k" + format(int(match[1], 16), "x") if match else None


def _notice_projection(raw_pairs: list) -> dict:
    """Translate only recognized event classes; never echo arbitrary notice text."""
    codes, classes = set(), set()
    for pair in raw_pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            continue
        key, value = pair
        if not isinstance(key, str) or not isinstance(value, str):
            continue
        if key.lower() in {"notice", "alarm"}:
            for match in _CODE.finditer(value):
                codes.add(re.sub(r"[ \t\u00a0]", "", match[1]).upper())
        elif key.lower() in {"noticeclass", "alarmclass"}:
            classes.add(value.strip().lower())
    notice_class = _NOTICE_CLASSES.get(next(iter(classes)), "unknown") if len(classes) == 1 else "unknown"
    reported_codes = sorted(codes)
    kind = "torque_reported_event"
    message = "Aviso enviado pelo Torque; texto bruto preservado privadamente."
    if notice_class == "pending_fault_log":
        kind = "torque_reported_pending_dtc"
        if reported_codes:
            message = ("Torque informou código pendente " if len(reported_codes) == 1
                       else "Torque informou códigos pendentes ") + ", ".join(reported_codes)
        else:
            message = "Torque informou código pendente; código não identificado no aviso"
    elif notice_class == "fault_log":
        kind = "torque_reported_dtc"
        if reported_codes:
            message = ("Torque informou código de avaria " if len(reported_codes) == 1
                       else "Torque informou códigos de avaria ") + ", ".join(reported_codes)
        else:
            message = "Torque informou código de avaria; código não identificado no aviso"
    elif notice_class == "trip":
        kind = "torque_reported_trip"
        message = "Torque informou marcador de viagem"
    elif notice_class == "operating_temperature":
        kind = "torque_reported_operating_temperature"
        message = "Torque informou temperatura operacional atingida"
    return {"kind": kind, "notice_class": notice_class,
            "reported_codes": reported_codes, "message": message}


def _number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _iso(value: float | None) -> str | None:
    if value is None:
        return None
    try:
        return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")
    except (ValueError, OverflowError, OSError):
        return None


def _epoch(value: Any) -> float | None:
    number = _number(value)
    if number is None or number < 0:
        return None
    seconds = number / 1000 if number > 100_000_000_000 else number
    return seconds if _iso(seconds) is not None else None


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _safe_unit(value: str | None) -> str | None:
    return _SAFE_UNITS.get(value.strip().lower()) if value is not None else None


def _clamp_limit(value: int, maximum: int = 5000) -> int:
    return max(1, min(int(value), maximum))


class DiagnosticStore:
    """One SQLite database per data_dir; independent connections per operation."""

    def __init__(self, data_dir: Path):
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path = self.data_dir / "diagnostics.sqlite3"
        self._analysis_cache = OrderedDict()
        self._analysis_event_selection_cache = OrderedDict()
        self._windows_cache = OrderedDict()
        self._analysis_cache_lock = Lock()
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS diagnostic_sessions (
                    session_id TEXT PRIMARY KEY,
                    first_received_at REAL NOT NULL, last_received_at REAL NOT NULL,
                    first_acquired_at REAL, last_acquired_at REAL,
                    missing_id INTEGER NOT NULL, missing_session INTEGER NOT NULL,
                    request_count INTEGER NOT NULL DEFAULT 0,
                    sample_count INTEGER NOT NULL DEFAULT 0,
                    event_count INTEGER NOT NULL DEFAULT 0,
                    clock_incoherent_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS diagnostic_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    received_at REAL NOT NULL, acquired_at REAL,
                    acquisition_state TEXT NOT NULL,
                    identity_conflict INTEGER NOT NULL,
                    method TEXT NOT NULL,
                    raw_pairs_json TEXT NOT NULL, transport_json TEXT
                );
                CREATE INDEX IF NOT EXISTS diagnostic_requests_session
                    ON diagnostic_requests(session_id, id);
                CREATE TABLE IF NOT EXISTS diagnostic_samples (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER NOT NULL UNIQUE,
                    session_id TEXT NOT NULL,
                    received_at REAL NOT NULL, acquired_at REAL,
                    clock_incoherent INTEGER NOT NULL,
                    acquisition_state TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS diagnostic_samples_session
                    ON diagnostic_samples(session_id, id);
                CREATE INDEX IF NOT EXISTS diagnostic_samples_time
                    ON diagnostic_samples(session_id, acquired_at);
                CREATE TABLE IF NOT EXISTS diagnostic_pid_values (
                    sample_id INTEGER NOT NULL,
                    session_id TEXT NOT NULL, pid TEXT NOT NULL,
                    value REAL, occurrences INTEGER NOT NULL,
                    invalid_count INTEGER NOT NULL, alias_conflict INTEGER NOT NULL,
                    PRIMARY KEY(sample_id, pid)
                );
                CREATE INDEX IF NOT EXISTS diagnostic_pid_session
                    ON diagnostic_pid_values(session_id, pid, sample_id);
                CREATE TABLE IF NOT EXISTS diagnostic_metadata (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER NOT NULL,
                    session_id TEXT NOT NULL, pid TEXT NOT NULL,
                    kind TEXT NOT NULL, raw_value TEXT NOT NULL,
                    received_at REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS diagnostic_metadata_session
                    ON diagnostic_metadata(session_id, pid, kind);
                CREATE INDEX IF NOT EXISTS diagnostic_metadata_request
                    ON diagnostic_metadata(request_id);
                CREATE TABLE IF NOT EXISTS diagnostic_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER NOT NULL,
                    session_id TEXT NOT NULL,
                    received_at REAL NOT NULL, acquired_at REAL,
                    reported_codes_json TEXT NOT NULL,
                    has_notice INTEGER NOT NULL, has_notice_class INTEGER NOT NULL
                );
                CREATE INDEX IF NOT EXISTS diagnostic_events_session
                    ON diagnostic_events(session_id, id);
                PRAGMA user_version=1;
            """)
        os.chmod(self.path, 0o600)

    @contextmanager
    def _connect(self):
        connection = sqlite3.connect(self.path, timeout=30)
        try:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA synchronous=FULL")
            connection.execute("PRAGMA busy_timeout=30000")
            with connection:
                yield connection
        finally:
            connection.close()

    def ingest(self, pairs: list[tuple[str, str]], received_at: float,
               method: str = "GET", transport: dict | None = None) -> dict:
        """Commit the complete request and derived observations; propagate errors."""
        received = _number(received_at)
        if received is None or _iso(received) is None:
            raise ValueError("received_at must be a finite epoch timestamp")
        raw_pairs = [(str(key), str(value)) for key, value in pairs]
        grouped: dict[str, list[str]] = {}
        for key, value in raw_pairs:
            grouped.setdefault(key.lower(), []).append(value)
        identity_values = []
        identity_conflict = False
        for name in ("id", "session"):
            values = grouped.get(name, [])
            identity_values.append(next((v for v in values if v.strip()), None))
            identity_conflict |= len(set(values)) > 1
        session_id = hashlib.sha256(_json(identity_values).encode("utf-8")).hexdigest()[:32]
        times = grouped.get("time", [])
        parsed_times = [_epoch(value) for value in times]
        if not times:
            acquired, acquisition_state = None, "missing"
        elif len(set(times)) > 1 and len(set(parsed_times)) > 1:
            acquired, acquisition_state = None, "conflicting"
        elif any(value is None for value in parsed_times):
            acquired, acquisition_state = None, "invalid"
        else:
            acquired, acquisition_state = parsed_times[0], "provided"
        clock_incoherent = acquired is not None and received + 5 < acquired
        observations: dict[str, list[tuple[str, str]]] = {}
        metadata = []
        for key, value in raw_pairs:
            pid = canonical_pid(key)
            if pid:
                observations.setdefault(pid, []).append((key, value))
            match = _META.fullmatch(key)
            if match:
                metadata.append(("k" + format(int(match[2], 16), "x"), match[1].lower(), value))
        event_keys = {"notice", "noticeclass", "alarm", "alarmclass"}
        has_event = bool(event_keys.intersection(grouped))
        reported_codes = _notice_projection(raw_pairs)["reported_codes"]
        transport_json = _json(transport) if transport is not None else None
        sample_id = None
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute("""
                INSERT OR IGNORE INTO diagnostic_sessions
                (session_id,first_received_at,last_received_at,missing_id,missing_session)
                VALUES (?,?,?,?,?)
            """, (session_id, received, received, int(identity_values[0] is None), int(identity_values[1] is None)))
            request_id = connection.execute("""
                INSERT INTO diagnostic_requests
                (session_id,received_at,acquired_at,acquisition_state,identity_conflict,
                 method,raw_pairs_json,transport_json) VALUES (?,?,?,?,?,?,?,?)
            """, (session_id, received, acquired, acquisition_state, int(identity_conflict),
                  method, _json(raw_pairs), transport_json)).lastrowid
            if observations:
                sample_id = connection.execute("""
                    INSERT INTO diagnostic_samples
                    (request_id,session_id,received_at,acquired_at,clock_incoherent,acquisition_state)
                    VALUES (?,?,?,?,?,?)
                """, (request_id, session_id, received, acquired, int(clock_incoherent), acquisition_state)).lastrowid
                for pid, entries in observations.items():
                    numeric = [_number(value) for _, value in entries]
                    comparable = {("number", value) if value is not None else ("invalid", raw)
                                  for (_, raw), value in zip(entries, numeric)}
                    conflict = len(comparable) > 1
                    value = numeric[0] if not conflict else None
                    connection.execute("""
                        INSERT INTO diagnostic_pid_values
                        (sample_id,session_id,pid,value,occurrences,invalid_count,alias_conflict)
                        VALUES (?,?,?,?,?,?,?)
                    """, (sample_id, session_id, pid, value, len(entries),
                          sum(value is None for value in numeric), int(conflict)))
            connection.executemany("""
                INSERT INTO diagnostic_metadata
                (request_id,session_id,pid,kind,raw_value,received_at) VALUES (?,?,?,?,?,?)
            """, [(request_id, session_id, pid, kind, value, received)
                  for pid, kind, value in metadata])
            if has_event:
                connection.execute("""
                    INSERT INTO diagnostic_events
                    (request_id,session_id,received_at,acquired_at,reported_codes_json,
                     has_notice,has_notice_class) VALUES (?,?,?,?,?,?,?)
                """, (request_id, session_id, received, acquired, _json(reported_codes),
                      int(bool({"notice", "alarm"}.intersection(grouped))),
                      int(bool({"noticeclass", "alarmclass"}.intersection(grouped)))))
            connection.execute("""
                UPDATE diagnostic_sessions SET
                  first_received_at=min(first_received_at,?),
                  last_received_at=max(last_received_at,?),
                  first_acquired_at=CASE WHEN ? IS NULL THEN first_acquired_at
                    WHEN first_acquired_at IS NULL THEN ? ELSE min(first_acquired_at,?) END,
                  last_acquired_at=CASE WHEN ? IS NULL THEN last_acquired_at
                    WHEN last_acquired_at IS NULL THEN ? ELSE max(last_acquired_at,?) END,
                  request_count=request_count+1, sample_count=sample_count+?,
                  event_count=event_count+?, clock_incoherent_count=clock_incoherent_count+?
                WHERE session_id=?
            """, (received, received, acquired, acquired, acquired, acquired, acquired, acquired,
                  int(bool(observations)), int(has_event), int(clock_incoherent), session_id))
        return {"request_id": request_id, "session_id": session_id,
                "sample_id": sample_id, "has_samples": bool(observations),
                "has_events": has_event, "metadata_count": len(metadata),
                "clock_incoherent": clock_incoherent, "acquisition_state": acquisition_state,
                "identity_conflict": identity_conflict, "persisted": True}

    def status(self) -> dict:
        with self._connect() as connection:
            row = connection.execute("""
                SELECT count(*) AS session_count,coalesce(sum(request_count),0) AS request_count,
                coalesce(sum(sample_count),0) AS sample_count,
                coalesce(sum(event_count),0) AS event_count,
                coalesce(sum(clock_incoherent_count),0) AS clock_incoherent_count,
                max(last_received_at) AS last_received_at FROM diagnostic_sessions
            """).fetchone()
            metadata = connection.execute("""
                SELECT count(DISTINCT request_id) AS packets,count(*) AS entries
                FROM diagnostic_metadata
            """).fetchone()
        result = dict(row)
        age = max(0, time.time() - row["last_received_at"]) if row["last_received_at"] is not None else None
        result.update(storage="sqlite", timezone="UTC", schema_version=1,
                      state="waiting" if age is None else ("receiving" if age <= 30 else "stale"),
                      age_seconds=age, last_received_iso=_iso(row["last_received_at"]),
                      metadata_count=metadata["packets"], metadata_packet_count=metadata["packets"],
                      metadata_entry_count=metadata["entries"],
                      privacy="raw requests are private; public values are allowlisted")
        return result

    def sessions(self, limit: int = 50) -> dict:
        limit = _clamp_limit(limit, 200)
        with self._connect() as connection:
            rows = connection.execute("""
                SELECT * FROM diagnostic_sessions ORDER BY last_received_at DESC,session_id LIMIT ?
            """, (limit,)).fetchall()
            total = connection.execute("SELECT count(*) FROM diagnostic_sessions").fetchone()[0]
        items = []
        for row in rows:
            item = dict(row)
            item["missing_id"] = bool(item["missing_id"])
            item["missing_session"] = bool(item["missing_session"])
            for key in ("first_received_at", "last_received_at", "first_acquired_at", "last_acquired_at"):
                item[key.replace("_at", "_iso")] = _iso(item[key])
            items.append(item)
        return {"items": items, "total_count": total, "limit": limit, "timezone": "UTC"}

    def _metadata(self, connection: sqlite3.Connection, session_id: str | None) -> dict:
        where, args = ("WHERE session_id=?", (session_id,)) if session_id else ("", ())
        rows = connection.execute(f"""
            SELECT session_id,pid,kind,raw_value FROM diagnostic_metadata {where}
            GROUP BY session_id,pid,kind,raw_value
        """, args).fetchall()
        result: dict[str, dict[str, set[str]]] = {}
        for row in rows:
            result.setdefault(row["pid"], {}).setdefault(row["kind"], set()).add(row["raw_value"])
        return result

    @staticmethod
    def _descriptor(pid: str, metadata: dict) -> dict:
        by_kind = metadata.get(pid, {})
        conflicts = sum(max(0, len(values) - 1) for values in by_kind.values())
        single = lambda kind: next(iter(by_kind.get(kind, set()))) if len(by_kind.get(kind, set())) == 1 else None
        default_raw, user_raw = single("defaultunit"), single("userunit")
        default_unit, user_unit = _safe_unit(default_raw), _safe_unit(user_raw)
        known = pid in _KNOWN
        metric, name, unit = _KNOWN.get(pid, (None, "PID não classificado · valores privados", None))
        source, source_label = _SIGNAL_SOURCES.get(pid, (None, None))
        if pid in {"k21", "k31", "k47"}:
            source, source_label = "obd_standard", ("PID OBD-II via Torque; contador histórico, não indica MIL atual" if pid in {"k21", "k31"} else "PID OBD-II via Torque; posição B da borboleta, não do pedal")
        semantic_valid = known
        scale, offset = 1.0, 0.0
        full_name = (single("userfullname") or "").lower()
        if pid in {"k14", "k15"}:
            sensor = "1" if pid == "k14" else "2"
            metric, unit, semantic_valid = None, None, False
            if default_unit == "%" and "fuel trim" in full_name:
                metric, name, unit, semantic_valid = "fuel_trim_b1s" + sensor, "Correção B1S" + sensor, "%", True
            elif default_unit == "V" and "trim" not in full_name:
                metric, name, unit, semantic_valid = "o2_b1s" + sensor + "_voltage", "Sonda B1S" + sensor + " · tensão", "V", True
        elif pid == "kb":
            semantic_valid = default_unit in {"kPa", "psi"}
            if default_unit == "psi":
                scale = 6.894757293168
        elif pid in {"kff1214", "kff1215"}:
            semantic_valid = default_unit == "V"
        elif pid in _SIGNAL_SOURCES:
            semantic_valid = default_unit == unit
        elif default_raw is not None:
            if default_unit == unit:
                pass
            elif unit == "°C" and default_unit == "°F":
                scale, offset = 5 / 9, -32 * 5 / 9
            elif unit == "km/h" and default_unit == "mph":
                scale = 1.609344
            elif unit == "kPa" and default_unit == "psi":
                scale = 6.894757293168
            else:
                semantic_valid = False
        if pid == "k10" and ("pressure" in full_name or "pressão" in full_name):
            semantic_valid = False
        custom_valid = True
        if pid in CUSTOM_GUARDS:
            guard = CUSTOM_GUARDS[pid]
            custom_valid = default_unit == guard["default_unit"] and all(
                (single(kind) or "").strip().casefold() in guard[kind]
                for kind in ("userfullname", "usershortname")
            )
            semantic_valid = semantic_valid and custom_valid
        if conflicts:
            semantic_valid = False
        values_available = (known and pid not in _GPS_PIDS and pid not in PRIVATE_VALUE_PIDS
                            and (pid not in CUSTOM_GUARDS or custom_valid and not conflicts))
        if not values_available:
            semantic_valid = False
        unit_status = UNIT_STATUS.get(pid)
        if pid in EXTENDED_KNOWN and not semantic_valid and pid not in PRIVATE_VALUE_PIDS:
            unit_status = ("metadata_conflict" if conflicts else
                           "custom_definition_unverified" if not custom_valid else "unit_unverified")
        interpretation_note = FIELD_NOTES.get(pid)
        if pid in CUSTOM_GUARDS and not semantic_valid:
            name = "PID personalizado · definição não validada nesta sessão"
            interpretation_note = ("Definição não validada nesta sessão; os nomes e a unidade "
                                   "precisam corresponder à configuração auditada. Valores mantidos privados.")
        return {"pid": pid, "name": name, "metric": metric if semantic_valid else None,
                "unit": (None if pid in PRIVATE_VALUE_PIDS else
                         unit if semantic_valid else default_unit if known else None),
                "default_unit": default_unit if known else None,
                "user_unit": user_unit if known else None,
                "values_available": values_available, "semantic_valid": semantic_valid,
                "metadata_present": bool(by_kind), "metadata_conflict_count": conflicts,
                "source": source, "source_label": source_label,
                "unit_status": unit_status, "interpretation_note": interpretation_note,
                "_scale": scale, "_offset": offset}

    def fields(self, session_id: str | None = None) -> dict:
        where, args = ("WHERE session_id=?", (session_id,)) if session_id else ("", ())
        with self._connect() as connection:
            total = connection.execute(f"SELECT count(*) FROM diagnostic_samples {where}", args).fetchone()[0]
            metadata = self._metadata(connection, session_id)
            rows = connection.execute(f"""
                SELECT pid,count(*) AS sample_count,sum(occurrences) AS occurrence_count,
                count(value) AS numeric_count,sum(CASE WHEN value IS NULL THEN 1 ELSE 0 END) AS invalid_count,
                sum(invalid_count) AS invalid_occurrence_count,
                sum(CASE WHEN value=0 THEN 1 ELSE 0 END) AS zero_count,
                min(value) AS min,max(value) AS max,sum(alias_conflict) AS alias_conflict_count
                FROM diagnostic_pid_values {where} GROUP BY pid
            """, args).fetchall()
            rows_by_pid = {row["pid"]: dict(row) for row in rows}
            cadence = connection.execute(f"""
                WITH ordered AS (
                    SELECT acquired_at-lag(acquired_at) OVER
                    (PARTITION BY session_id ORDER BY acquired_at,id) AS delta
                    FROM diagnostic_samples {where}{' AND' if where else ' WHERE'} acquired_at IS NOT NULL
                ) SELECT avg(delta) AS mean_interval_seconds,min(delta) AS min_interval_seconds,
                  max(delta) AS max_interval_seconds,sum(CASE WHEN delta=0 THEN 1 ELSE 0 END) AS duplicate_timestamps
                FROM ordered WHERE delta>=0
            """, args).fetchone()
        items = []
        for pid in sorted(set(rows_by_pid) | set(metadata)):
            if pid in _GPS_PIDS:
                continue
            descriptor = self._descriptor(pid, metadata)
            row = rows_by_pid.get(pid, {"pid": pid, "sample_count": 0, "occurrence_count": 0,
                                      "numeric_count": 0, "invalid_count": 0,
                                      "invalid_occurrence_count": 0, "zero_count": 0,
                                      "min": None, "max": None, "alias_conflict_count": 0})
            if not descriptor["values_available"]:
                row["min"] = row["max"] = None
            scale, offset = descriptor.pop("_scale"), descriptor.pop("_offset")
            if descriptor["semantic_valid"]:
                for key in ("min", "max"):
                    if row[key] is not None:
                        row[key] = row[key] * scale + offset
            row.update(descriptor)
            row.update(missing_count=total - row["sample_count"],
                       coverage=row["numeric_count"] / total if total else 0.0,
                       value_basis="normalized" if descriptor["semantic_valid"] else "raw_pid_uninterpreted")
            items.append(row)
        return {"session_id": session_id, "items": items, "total_samples": total,
                "cadence": dict(cadence), "timezone": "UTC",
                "private_location_pid_count": len((set(rows_by_pid) | set(metadata)) & _GPS_PIDS),
                "privacy_policy": "Unknown PID values and arbitrary metadata remain private; known location PIDs are omitted."}

    def samples(self, session_id: str, after: int = 0, limit: int = 1000,
                order: str = "asc") -> dict:
        limit, after = _clamp_limit(limit), max(0, int(after))
        order = "desc" if str(order).lower() == "desc" else "asc"
        with self._connect() as connection:
            metadata = self._metadata(connection, session_id)
            rows = connection.execute(f"""
                SELECT * FROM diagnostic_samples WHERE session_id=? AND id>?
                ORDER BY id {order.upper()} LIMIT ?
            """, (session_id, after, limit + 1)).fetchall()
            total = connection.execute("SELECT count(*) FROM diagnostic_samples WHERE session_id=?", (session_id,)).fetchone()[0]
            has_more = len(rows) > limit
            rows = rows[:limit]
            items = self._project_samples(connection, rows, metadata)
        return {"session_id": session_id, "items": items, "total_count": total,
                "next_after": items[-1]["id"] if items and order == "asc" else None,
                "has_more": has_more, "order": order, "timezone": "UTC"}

    def _project_samples(self, connection, rows, metadata, pids=None) -> list[dict]:
        """Reuse the established public projection, also for bounded time windows."""
        values = {}
        allowed = (set(_KNOWN) if pids is None else set(pids) & set(_KNOWN)) - _GPS_PIDS
        descriptors = {pid: self._descriptor(pid, metadata) for pid in allowed}
        allowed = {pid for pid in allowed if descriptors[pid]["values_available"]}
        # Chunk IDs so the analysis bound also works with SQLite variable limits.
        for offset in range(0, len(rows), 400):
            ids = [row["id"] for row in rows[offset:offset + 400]]
            placeholders = ",".join("?" for _ in ids)
            pid_clause, parameters = "", ids
            if pids is not None:
                selected_pids = sorted(allowed)
                pid_clause = " AND pid IN (" + ",".join("?" for _ in selected_pids) + ")"
                parameters = ids + selected_pids
            for observation in connection.execute(
                    f"SELECT * FROM diagnostic_pid_values WHERE sample_id IN ({placeholders})" + pid_clause,
                    parameters):
                if observation["pid"] in allowed:
                    values.setdefault(observation["sample_id"], []).append(observation)
        items = []
        for row in rows:
            item = dict(row)
            item["sample_time"] = _iso(item["acquired_at"])
            item["received_iso"] = _iso(item["received_at"])
            item["clock_incoherent"] = bool(item["clock_incoherent"])
            item["values"], item["metrics"] = {}, {}
            item["invalid_pids"], item["alias_conflicts"] = [], []
            for observation in values.get(row["id"], []):
                pid = observation["pid"]
                if pid not in _KNOWN:
                    continue
                value = observation["value"]
                item["values"][pid] = value
                if value is None:
                    item["invalid_pids"].append(pid)
                if observation["alias_conflict"]:
                    item["alias_conflicts"].append(pid)
                descriptor = descriptors[pid]
                if descriptor["metric"]:
                    item["metrics"][descriptor["metric"]] = (
                        value * descriptor["_scale"] + descriptor["_offset"] if value is not None else None)
            items.append(item)
        return items

    def events(self, session_id: str | None = None, after: int = 0,
               limit: int = 1000, order: str = "asc") -> dict:
        limit, after = _clamp_limit(limit), max(0, int(after))
        order = "desc" if str(order).lower() == "desc" else "asc"
        clause = "id>?" + (" AND session_id=?" if session_id else "")
        args = (after, session_id) if session_id else (after,)
        with self._connect() as connection:
            # Re-project this bounded page from its original private requests.
            # Existing rows from older parsers are corrected without a migration,
            # rewriting the audit trail, or scanning unrelated request bodies.
            rows = connection.execute(f"""
                SELECT event.*,request.raw_pairs_json
                FROM (
                    SELECT * FROM diagnostic_events WHERE {clause}
                    ORDER BY id {order.upper()} LIMIT ?
                ) AS event
                LEFT JOIN diagnostic_requests AS request ON request.id=event.request_id
                ORDER BY event.id {order.upper()}
            """, (*args, limit + 1)).fetchall()
        has_more, items = len(rows) > limit, []
        for row in rows[:limit]:
            items.append(self._project_event(row))
        return {"session_id": session_id, "items": items,
                "next_after": items[-1]["id"] if items and order == "asc" else None,
                "has_more": has_more, "order": order, "timezone": "UTC"}

    @staticmethod
    def _project_event(row) -> dict:
        try:
            raw_pairs = json.loads(row["raw_pairs_json"])
            if not isinstance(raw_pairs, list):
                raw_pairs = []
        except (TypeError, ValueError):
            raw_pairs = []
        projection = _notice_projection(raw_pairs)
        if not raw_pairs:
            try:
                cached_codes = json.loads(row["reported_codes_json"])
            except (TypeError, ValueError):
                cached_codes = []
            projection["reported_codes"] = sorted({code.upper() for code in cached_codes
                if isinstance(code, str) and re.fullmatch(r"[PCBU][0-3][0-9A-F]{3}", code, re.I)}) if isinstance(cached_codes, list) else []
        return {"id": row["id"], "request_id": row["request_id"],
                "session_id": row["session_id"], "source": "Torque notice/alarm",
                "ecu_dtc_confirmed": False, **projection,
                "has_notice": bool(row["has_notice"]), "has_notice_class": bool(row["has_notice_class"]),
                "acquired_at": row["acquired_at"], "sample_time": _iso(row["acquired_at"]),
                "received_at": row["received_at"], "received_iso": _iso(row["received_at"])}

    @staticmethod
    def _analysis_fields(metadata):
        result = []
        for pid in _KNOWN:
            descriptor = DiagnosticStore._descriptor(pid, metadata)
            descriptor.pop("_scale")
            descriptor.pop("_offset")
            result.append(descriptor)
        return result

    @staticmethod
    def _event_with_clock(event):
        acquired, received = event["acquired_at"], event["received_at"]
        event["clock_incoherent"] = acquired is not None and acquired > received + 5
        return event

    def _window_index(self, connection, session, metadata):
        """Derived index from a consistent read; never changes collected records.

        Only three normalized metrics are loaded for segmentation. The cached
        index retains membership IDs and sanitized notices, not full raw packets
        or all sample values. Its limits are independent of chart limits.
        """
        from trip_windows import segment_windows

        session_id = session["session_id"]
        key = (session_id, session["request_count"], WINDOW_SAMPLE_LIMIT, WINDOW_EVENT_LIMIT)
        with self._analysis_cache_lock:
            if key in self._windows_cache:
                self._windows_cache.move_to_end(key)
                return self._windows_cache[key]
        rows = connection.execute("""
            SELECT * FROM diagnostic_samples WHERE session_id=?
            ORDER BY acquired_at DESC,id DESC LIMIT ?
        """, (session_id, WINDOW_SAMPLE_LIMIT)).fetchall()
        samples = self._project_samples(connection, rows, metadata, pids={"kc", "kd", "k1f"})
        event_rows = connection.execute("""
            SELECT event.*,request.raw_pairs_json FROM diagnostic_events AS event
            LEFT JOIN diagnostic_requests AS request ON request.id=event.request_id
            WHERE event.session_id=? ORDER BY event.acquired_at DESC,event.id DESC LIMIT ?
        """, (session_id, WINDOW_EVENT_LIMIT)).fetchall()
        events = [self._event_with_clock(self._project_event(row)) for row in event_rows]
        result = segment_windows(samples, events, session_id=session_id)
        fields = self._analysis_fields(metadata)
        # Metadata may change interpretation without a new engine sample. A
        # sibling window's ordinary telemetry does not change this fingerprint.
        metadata_revision = hashlib.sha256(_json(fields).encode()).hexdigest()[:20]
        for item in result["items"]:
            revision = _json([item["revision"], metadata_revision])
            item["revision"] = hashlib.sha256(revision.encode()).hexdigest()[:24]
        scope = {
            "total_samples": session["sample_count"], "segmented_samples": len(samples),
            "sample_limit": WINDOW_SAMPLE_LIMIT, "truncated": session["sample_count"] > len(samples),
            "total_events": session["event_count"], "segmented_events": len(events),
            "event_limit": WINDOW_EVENT_LIMIT, "events_truncated": session["event_count"] > len(events),
            "unassigned_samples": result["unassigned"]["sample_count"],
            "unassigned_events": result["unassigned"]["event_count"],
        }
        public = {
            "schema_version": "car-collector-windows-v1", "rule_version": result["rule_version"],
            "session_id": session_id, "generated_at": _iso(time.time()),
            "revision": hashlib.sha256(_json(key).encode()).hexdigest()[:24],
            "items": result["items"], "scope": scope, "rules": result["rules"],
            "notes": [
                "Janelas derivadas dos horários de aquisição; a sessão original do Torque é preservada.",
                "RPM zero sustentado indica parada registrada do motor, sem confirmar a posição da chave.",
                "Uma lacuna sem evidência de continuidade cria limite incerto, não prova desligamento.",
                "A distância é estimada da velocidade OBD somente nos intervalos com cobertura; não é o odômetro.",
                "Novos dados atrasados podem corrigir limites; amostras sem aquisição utilizável ficam sem janela.",
            ],
        }
        indexed = {"public": public, "memberships": result["memberships"],
                   "events": {event["id"]: event for event in events}, "fields": fields}
        with self._analysis_cache_lock:
            self._windows_cache[key] = indexed
            self._windows_cache.move_to_end(key)
            while len(self._windows_cache) > 4:
                self._windows_cache.popitem(last=False)
        return indexed

    def windows(self, session_id: str) -> dict:
        with self._connect() as connection:
            connection.execute("BEGIN")
            session = connection.execute(
                "SELECT * FROM diagnostic_sessions WHERE session_id=?", (session_id,)).fetchone()
            if session is None:
                raise KeyError("session_not_found")
            index = self._window_index(connection, session, self._metadata(connection, session_id))
        return copy.deepcopy(index["public"])

    def _window_analysis(self, session_id, window_id, event_id):
        """Same analysis contract, restricted to one derived use window."""
        from diagnostic_analysis import analyze_event, analyze_session

        with self._connect() as connection:
            connection.execute("BEGIN")
            session = connection.execute(
                "SELECT * FROM diagnostic_sessions WHERE session_id=?", (session_id,)).fetchone()
            if session is None:
                raise KeyError("session_not_found")
            metadata = self._metadata(connection, session_id)
            index = self._window_index(connection, session, metadata)
            window = next((item for item in index["public"]["items"] if item["id"] == window_id), None)
            if window is None:
                raise KeyError("window_not_in_session")
            cache_key = ("window", session_id, window_id, event_id, window["revision"],
                         index["public"]["scope"]["truncated"],
                         ANALYSIS_SAMPLE_LIMIT, ANALYSIS_EVENT_LIMIT, ANALYSIS_WINDOW_LIMIT)
            with self._analysis_cache_lock:
                cached = self._analysis_cache.get(cache_key)
                if cached is not None:
                    self._analysis_cache.move_to_end(cache_key)
                    result = copy.deepcopy(cached)
                    # The historical calculations can remain cached while the
                    # session index grows or its event limit becomes active.
                    # Never hide the current index's limits in the envelope.
                    result["windows_scope"] = copy.deepcopy(index["public"]["scope"])
                    return result
            membership = index["memberships"][window_id]
            sample_ids = set(membership["sample_ids"])
            all_events = [index["events"][eid] for eid in membership["event_ids"]]
            all_events.sort(key=lambda event: (event["acquired_at"], event["id"]))
            if event_id is not None:
                selected = next((event for event in all_events if event["id"] == event_id), None)
                if selected is None:
                    raise KeyError("event_not_in_window")
            else:
                selected = next((event for event in reversed(all_events) if event["reported_codes"]),
                                all_events[-1] if all_events else None)
            events = all_events[-ANALYSIS_EVENT_LIMIT:]
            if selected and selected not in events:
                events = ([selected] + events[-(ANALYSIS_EVENT_LIMIT - 1):]) if ANALYSIS_EVENT_LIMIT > 1 else [selected]
                events.sort(key=lambda event: (event["acquired_at"], event["id"]))

            def selected_rows(start, end, order_sql, args, limit):
                # Filter membership before applying the result limit. Incoherent
                # rows or duplicate timestamps at a boundary cannot leak across.
                cursor = connection.execute("""
                    SELECT * FROM diagnostic_samples
                    WHERE session_id=? AND acquired_at>=? AND acquired_at<=?
                    ORDER BY """ + order_sql, (session_id, start, end, *args))
                rows = []
                for row in cursor:
                    if row["id"] in sample_ids:
                        rows.append(row)
                        if len(rows) >= limit:
                            break
                return rows

            overview_rows = selected_rows(window["start_at"], window["last_acquired_at"],
                                          "acquired_at DESC,id DESC", (), ANALYSIS_SAMPLE_LIMIT)
            samples = self._project_samples(connection, sorted(overview_rows, key=lambda row: row["id"]), metadata)
            event_samples, window_truncated = [], False
            if selected:
                t = selected["acquired_at"]
                event_rows = selected_rows(t - 150, t + 120, "abs(acquired_at-?),id", (t,),
                                           ANALYSIS_WINDOW_LIMIT + 1)
                window_truncated = len(event_rows) > ANALYSIS_WINDOW_LIMIT
                event_samples = self._project_samples(connection,
                    sorted(event_rows[:ANALYSIS_WINDOW_LIMIT], key=lambda row: row["id"]), metadata)
            scope = {
                "kind": "use_window", "total_samples": len(sample_ids), "analyzed_samples": len(samples),
                "sample_limit": ANALYSIS_SAMPLE_LIMIT, "truncated": len(sample_ids) > len(samples),
                "total_events": len(all_events), "returned_events": len(events),
                "events_truncated": len(all_events) > len(events),
            }

        payload = {
            "schema_version": "car-collector-analysis-v1", "rule_version": "2026-12-09.1",
            "session_id": session_id, "window_id": window_id, "selected_window": copy.deepcopy(window),
            "windows_scope": copy.deepcopy(index["public"]["scope"]),
            "window_rule_version": index["public"]["rule_version"],
            "generated_at": _iso(time.time()), "scope": scope,
            "session": analyze_session(samples, events, index["fields"],
                                       total_samples=len(sample_ids), total_events=len(all_events)),
            "events": events, "selected_event_id": selected["id"] if selected else None,
            "selected_event": analyze_event(selected, event_samples, index["fields"],
                session_latest_acquired=window["last_acquired_at"], window_truncated=window_truncated) if selected else None,
            "recent_samples": sorted(samples, key=lambda sample: (sample["acquired_at"], sample["id"]))[-300:],
            "notes": [
                "Gráficos, avisos e comparação antes/depois estão restritos à janela de uso selecionada.",
                "Amostras após a parada registrada permanecem como contexto; não ampliam o tempo de motor funcionando.",
                "Correlação temporal não identifica a causa mecânica nem confirma a peça defeituosa.",
                "O horário do aviso não é o início exato da falha nem o freeze-frame da ECU.",
                "Um horário por pacote não comprova atualização simultânea de todos os sensores.",
            ],
        }
        with self._analysis_cache_lock:
            self._analysis_cache[cache_key] = payload
            self._analysis_cache.move_to_end(cache_key)
            while len(self._analysis_cache) > 4:
                self._analysis_cache.popitem(last=False)
        return copy.deepcopy(payload)

    def analysis(self, session_id: str, event_id: int | None = None,
                 window_id: str | None = None) -> dict:
        """Correlate a consistent, private read snapshot without modifying history.

        Event windows are independent of the bounded session overview. The cache
        uses the request counter, so late metadata and delayed uploads invalidate
        it even when they do not create an engine sample. No write-side hook,
        analysis table, network lookup, or command to the vehicle is involved.
        """
        if window_id is not None:
            return self._window_analysis(session_id, window_id, event_id)
        from diagnostic_analysis import analyze_event, analyze_session

        with self._connect() as connection:
            connection.execute("BEGIN")
            session = connection.execute(
                "SELECT * FROM diagnostic_sessions WHERE session_id=?", (session_id,)).fetchone()
            if session is None:
                raise KeyError("session_not_found")
            cache_key = (session_id, event_id, session["request_count"],
                         ANALYSIS_SAMPLE_LIMIT, ANALYSIS_EVENT_LIMIT, ANALYSIS_WINDOW_LIMIT)
            with self._analysis_cache_lock:
                cached = self._analysis_cache.get(cache_key)
                if cached is not None:
                    self._analysis_cache.move_to_end(cache_key)
                    return copy.deepcopy(cached)

            metadata = self._metadata(connection, session_id)
            fields = []
            for pid in _KNOWN:
                descriptor = self._descriptor(pid, metadata)
                descriptor.pop("_scale")
                descriptor.pop("_offset")
                fields.append(descriptor)

            overview_rows = connection.execute("""
                SELECT * FROM diagnostic_samples WHERE session_id=?
                ORDER BY acquired_at DESC,id DESC LIMIT ?
            """, (session_id, ANALYSIS_SAMPLE_LIMIT)).fetchall()
            # The pure analyzer reorders by acquisition; preserving receipt IDs
            # here lets it report genuine out-of-order uploads as well.
            overview_rows = sorted(overview_rows, key=lambda row: row["id"])
            samples = self._project_samples(connection, overview_rows, metadata)

            event_query = """
                SELECT event.*,request.raw_pairs_json
                FROM diagnostic_events AS event
                LEFT JOIN diagnostic_requests AS request ON request.id=event.request_id
                WHERE event.session_id=?
            """
            event_rows = connection.execute(
                event_query + " ORDER BY event.id DESC LIMIT ?",
                (session_id, ANALYSIS_EVENT_LIMIT)).fetchall()
            events = [self._project_event(row) for row in event_rows]

            def event_clock(event):
                acquired, received = event["acquired_at"], event["received_at"]
                event["clock_incoherent"] = acquired is not None and acquired > received + 5
                return event

            events = [event_clock(event) for event in events]
            events.sort(key=lambda event: (event["acquired_at"] is not None,
                                           event["acquired_at"] or 0, event["id"]))
            selected = None
            if event_id is not None:
                event_row = connection.execute(event_query + " AND event.id=?",
                                               (session_id, event_id)).fetchone()
                if event_row is None:
                    raise KeyError("event_not_in_session")
                selected = event_clock(self._project_event(event_row))
            elif session["event_count"]:
                # Selection searches the full event history, independently from
                # the bounded dropdown. Cache by event revision, not sample count:
                # a long run of ordinary telemetry must not rescan old notices.
                selection_key = (session_id, session["event_count"])
                with self._analysis_cache_lock:
                    has_selection = selection_key in self._analysis_event_selection_cache
                    if has_selection:
                        selected = copy.deepcopy(self._analysis_event_selection_cache[selection_key])
                        self._analysis_event_selection_cache.move_to_end(selection_key)
                if not has_selection:
                    fallback = None
                    cursor = connection.execute(event_query +
                        " ORDER BY event.acquired_at DESC,event.id DESC", (session_id,))
                    for event_row in cursor:
                        candidate = event_clock(self._project_event(event_row))
                        if fallback is None:
                            fallback = candidate
                        if candidate["reported_codes"]:
                            selected = candidate
                            break
                    selected = selected or fallback
                    with self._analysis_cache_lock:
                        self._analysis_event_selection_cache[selection_key] = copy.deepcopy(selected)
                        while len(self._analysis_event_selection_cache) > 16:
                            self._analysis_event_selection_cache.popitem(last=False)

            if selected and not any(event["id"] == selected["id"] for event in events):
                if len(events) >= ANALYSIS_EVENT_LIMIT:
                    events.pop(0)
                events.append(selected)
                events.sort(key=lambda event: (event["acquired_at"] is not None,
                                               event["acquired_at"] or 0, event["id"]))

            latest = connection.execute("""
                SELECT max(acquired_at) FROM diagnostic_samples
                WHERE session_id=? AND clock_incoherent=0
            """, (session_id,)).fetchone()[0]
            event_samples, window_truncated = [], False
            if selected and selected["acquired_at"] is not None and not selected["clock_incoherent"]:
                event_time = selected["acquired_at"]
                window_rows = connection.execute("""
                    SELECT * FROM diagnostic_samples
                    WHERE session_id=? AND acquired_at>=? AND acquired_at<=?
                    ORDER BY abs(acquired_at-?),id LIMIT ?
                """, (session_id, event_time - 150, event_time + 120,
                      event_time, ANALYSIS_WINDOW_LIMIT + 1)).fetchall()
                window_truncated = len(window_rows) > ANALYSIS_WINDOW_LIMIT
                event_samples = self._project_samples(connection,
                    sorted(window_rows[:ANALYSIS_WINDOW_LIMIT], key=lambda row: row["id"]), metadata)

            scope = {"total_samples": session["sample_count"], "analyzed_samples": len(samples),
                     "sample_limit": ANALYSIS_SAMPLE_LIMIT,
                     "truncated": session["sample_count"] > len(samples),
                     "total_events": session["event_count"], "returned_events": len(events),
                     "events_truncated": session["event_count"] > len(events)}

        # SQLite snapshot is released before calculations, so it cannot hold a
        # long read transaction while the live collector receives new packets.
        payload = {
            "schema_version": "car-collector-analysis-v1", "rule_version": "2026-12-09.1",
            "session_id": session_id, "generated_at": _iso(time.time()), "scope": scope,
            "session": analyze_session(samples, events, fields,
                                       total_samples=scope["total_samples"], total_events=scope["total_events"]),
            "events": events, "selected_event_id": selected["id"] if selected else None,
            "selected_event": analyze_event(selected, event_samples, fields,
                                session_latest_acquired=latest, window_truncated=window_truncated) if selected else None,
            "notes": [
                "Correlação temporal não identifica a causa mecânica nem confirma a peça defeituosa.",
                "O horário do aviso do Torque não é o início exato da falha nem o freeze-frame da ECU.",
                "Estatísticas do motor usam somente RPM positivo com aquisição válida. RPM zero e ausências são separados.",
                "Um horário por pacote não comprova consulta simultânea ou atualização de todos os sensores.",
                "Avisos do Torque não são leitura independente do estado atual dos códigos na ECU.",
            ],
        }
        with self._analysis_cache_lock:
            self._analysis_cache[cache_key] = payload
            self._analysis_cache.move_to_end(cache_key)
            while len(self._analysis_cache) > 4:
                self._analysis_cache.popitem(last=False)
        return copy.deepcopy(payload)
