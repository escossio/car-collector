#!/usr/bin/env python3
import base64, json, math, os, re, time, uuid
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import parse_qsl
from diagnostics import DiagnosticStore
from legacy_compat import normalize_file_trip

try:
    from db import create_trip, finish_trip, get_trip as get_db_trip, insert_telemetry, list_trips as list_db_trips
except Exception as e:
    print("DB INIT ERROR:", e)
    def create_trip(logical_trip_id: str, started_ts: float | None = None, vehicle_id: int = 1):
        return None
    def finish_trip(db_trip_id: int | None, ended_ts: float | None, summary: dict):
        return None
    def get_db_trip(trip_id):
        return None
    def insert_telemetry(sample: dict):
        return None
    def list_db_trips(limit: int = 50):
        return None

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

DATA_DIR = Path(os.getenv("CAR_COLLECTOR_DATA_DIR", os.getenv("CAR_DATA_DIR", "/var/lib/car-collector")))
TRIPS_DIR = DATA_DIR / "trips"
NDJSON_PATH = DATA_DIR / "torque-requests.ndjson"
diagnostics = DiagnosticStore(DATA_DIR)
MAX_REQUEST_BYTES = 1024 * 1024
IDLE_OFF_TIMEOUT_SECONDS = 90
GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "").strip()
GOOGLE_MAPS_MAP_ID = os.getenv("GOOGLE_MAPS_MAP_ID", "").strip()
GOOGLE_MAPS_ENABLED_RAW = os.getenv("GOOGLE_MAPS_ENABLED", "").strip().lower()
GOOGLE_MAPS_ENABLED = (
    GOOGLE_MAPS_ENABLED_RAW not in {"0", "false", "no", "off"}
    if GOOGLE_MAPS_ENABLED_RAW
    else bool(GOOGLE_MAPS_API_KEY)
)

def new_trip_state():
    return {
        "active": False,
        "id": None,
        "db_trip_id": None,
        "start_time": None,
        "start_ts": None,
        "last_movement": None,
        "last_sample_ts": None,
        "last_speed": None,
        "idle_off_since": None,
        "track": [],
        "stats": {
            "speed_values": [],
            "rpm_values": [],
            "coolant_temp_values": [],
            "intake_temp_values": [],
            "stft_b1_values": [],
            "ltft_b1_values": [],
            "fuel_trim_total_values": [],
            "rich_event_count": 0,
            "lean_event_count": 0,
            "distance": 0,
            "sample_count": 0,
        },
    }


# Estado da viagem atual (em memoria)
current_trip = new_trip_state()

PID_MAP = {
    "k5": "temp_motor", "kf": "temp_admissao", "k46": "temp_ambiente",
    "k3c": "temp_catalisador_b1s1", "kc": "rpm", "kd": "velocidade_obd",
    "k4": "carga_motor", "ke": "avanco_ignicao", "k11": "posicao_acelerador",
    "kb": "pressao_map", "k33": "pressao_barometrica", "k6": "stft_b1",
    "k7": "ltft_b1", "k44": "relacao_equivalencia_comandada",
    "k10": "fluxo_maf", "k3": "estado_sistema_combustivel",
    "kff124d": "afr_comandado",
    "k42": "voltagem_bateria", "kff1005": "gps_lon", "kff1006": "gps_lat",
    "kff1007": "gps_direcao", "kff1001": "gps_velocidade"
}

def canonical_pid(key):
    match = re.fullmatch(r"k([0-9a-f]+)", key.lower())
    return "k" + (match.group(1).lstrip("0") or "0") if match else None

def append_record(record):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(NDJSON_PATH, "a", encoding="utf-8") as stream:
        stream.write(json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())

def public_latest_record(record):
    """Keep the daily dashboard contract without publishing uploaded credentials/profile."""
    if not record:
        return {"data": {}}
    numerical = set(PID_MAP.values()) | {"o2_b1s1_volt", "velocidade_filtrada"}
    allowed = {
        "trip_active", "trip_id", "db_trip_id", "trip_stats",
        "velocidade_filtrada", "trip_ended_reason", "trip_ended_at",
    }
    data = {}
    for key, value in record.get("data", {}).items():
        if key in numerical or canonical_pid(key) in PID_MAP:
            data[key] = get_val({"value": value}, "value")
        elif key in allowed:
            data[key] = value
    return {key: value for key, value in record.items() if key != "data"} | {"data": data}

def get_val(d, *keys):
    for k in keys:
        if k in d and d[k] is not None:
            try:
                value = float(d[k])
                if math.isfinite(value):
                    return value
            except: pass
    return None

def add_numeric(values, value):
    if value is not None:
        values.append(value)

def avg(values):
    return sum(values) / len(values) if values else None

def max_or_none(values):
    return max(values) if values else None

def min_or_none(values):
    return min(values) if values else None

def parse_record_ts(record):
    ts = record.get("ts")
    if ts is not None:
        try:
            return float(ts)
        except Exception:
            pass

    ts_iso = record.get("ts_iso")
    if ts_iso:
        try:
            return datetime.fromisoformat(str(ts_iso).replace("Z", "+00:00")).timestamp()
        except Exception:
            pass

    return None

def read_latest_record():
    p = DATA_DIR / "latest_creta.json"
    if not p.exists():
        return None
    return json.loads(p.read_text())

def write_latest_record(record):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temporary = DATA_DIR / "latest_creta.json.tmp"
    with open(temporary, "w", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, allow_nan=False))
        f.flush()
        os.fsync(f.fileno())
    temporary.replace(DATA_DIR / "latest_creta.json")

def latest_idle_off(record):
    data = record.get("data", {}) if isinstance(record, dict) else {}
    speed = get_val(data, "velocidade_filtrada")
    rpm_raw = get_val(data, "rpm", "kc", "k0c")
    return speed is not None and rpm_raw is not None and speed <= 0 and rpm_raw <= 0

def mark_latest_trip_closed(reason, ended_ts):
    record = read_latest_record()
    if not record:
        return None

    data = record.setdefault("data", {})
    data["trip_active"] = False
    data["trip_id"] = None
    data["db_trip_id"] = None
    data["trip_ended_reason"] = reason
    data["trip_ended_at"] = datetime.fromtimestamp(ended_ts).isoformat()
    data.pop("trip_stats", None)
    write_latest_record(record)
    return record

def build_trip_summary(end_ts=None):
    s = current_trip["stats"]
    end_ts = end_ts or time.time()
    duration_s = None
    if current_trip.get("start_ts"):
        duration_s = int(max(0, end_ts - current_trip["start_ts"]))

    return {
        "duration_s": duration_s,
        "distance_km": s["distance"] or None,
        "speed_max": max_or_none(s["speed_values"]),
        "speed_avg": avg(s["speed_values"]),
        "rpm_max": max_or_none(s["rpm_values"]),
        "rpm_avg": avg(s["rpm_values"]),
        "coolant_temp_max": max_or_none(s["coolant_temp_values"]),
        "coolant_temp_avg": avg(s["coolant_temp_values"]),
        "intake_temp_max": max_or_none(s["intake_temp_values"]),
        "intake_temp_avg": avg(s["intake_temp_values"]),
        "stft_b1_avg": avg(s["stft_b1_values"]),
        "stft_b1_min": min_or_none(s["stft_b1_values"]),
        "stft_b1_max": max_or_none(s["stft_b1_values"]),
        "ltft_b1_avg": avg(s["ltft_b1_values"]),
        "ltft_b1_min": min_or_none(s["ltft_b1_values"]),
        "ltft_b1_max": max_or_none(s["ltft_b1_values"]),
        "fuel_trim_total_avg": avg(s["fuel_trim_total_values"]),
        "rich_event_count": s["rich_event_count"],
        "lean_event_count": s["lean_event_count"],
        "sample_count": s["sample_count"],
    }

def summary_from_latest(record, end_ts=None):
    data = record.get("data", {}) if isinstance(record, dict) else {}
    trip_stats = data.get("trip_stats") or {}
    end_ts = end_ts or time.time()
    start_ts = current_trip.get("start_ts")
    if start_ts is not None:
        duration_s = int(max(0, end_ts - start_ts))
    else:
        duration_s = trip_stats.get("duration")

    return {
        "duration_s": duration_s,
        "distance_km": None,
        "speed_max": trip_stats.get("speed_max"),
        "speed_avg": trip_stats.get("speed_avg"),
        "rpm_max": trip_stats.get("rpm_max"),
        "rpm_avg": trip_stats.get("rpm_avg"),
        "coolant_temp_max": trip_stats.get("coolant_temp_max"),
        "coolant_temp_avg": trip_stats.get("coolant_temp_avg"),
        "intake_temp_max": trip_stats.get("intake_temp_max"),
        "intake_temp_avg": trip_stats.get("intake_temp_avg"),
        "stft_b1_avg": None,
        "stft_b1_min": None,
        "stft_b1_max": None,
        "ltft_b1_avg": None,
        "ltft_b1_min": None,
        "ltft_b1_max": None,
        "fuel_trim_total_avg": None,
        "rich_event_count": 0,
        "lean_event_count": 0,
        "sample_count": None,
    }

def restore_current_trip_from_latest(record):
    if current_trip["active"]:
        return False

    data = record.get("data", {}) if isinstance(record, dict) else {}
    if not data.get("trip_active") or not data.get("trip_id"):
        return False

    record_ts = parse_record_ts(record) or time.time()
    duration = (data.get("trip_stats") or {}).get("duration")
    try:
        start_ts = record_ts - float(duration) if duration is not None else None
    except Exception:
        start_ts = None

    current_trip["active"] = True
    current_trip["id"] = data.get("trip_id")
    current_trip["db_trip_id"] = data.get("db_trip_id")
    current_trip["start_ts"] = start_ts
    current_trip["start_time"] = (
        datetime.fromtimestamp(start_ts).isoformat() if start_ts is not None else None
    )
    current_trip["last_sample_ts"] = record_ts
    current_trip["last_speed"] = get_val(data, "velocidade_filtrada") or 0
    if latest_idle_off(record):
        current_trip["idle_off_since"] = record_ts

    return True

def start_trip(now):
    current_trip["active"] = True
    current_trip["id"] = str(uuid.uuid4())[:8]
    current_trip["start_time"] = datetime.now().isoformat()
    current_trip["start_ts"] = now
    current_trip["idle_off_since"] = None
    current_trip["db_trip_id"] = create_trip(current_trip["id"], now)
    print(f"🚗 Nova viagem iniciada: {current_trip['id']} db_id={current_trip['db_trip_id']}")

def update_trip_stats(now, speed, rpm, coolant_temp, intake_temp, stft, ltft, lat, lon):
    s = current_trip["stats"]
    s["sample_count"] += 1

    if current_trip.get("last_sample_ts") is not None and current_trip.get("last_speed") is not None:
        dt = now - current_trip["last_sample_ts"]
        if 0 < dt <= 300:
            s["distance"] += ((current_trip["last_speed"] + speed) / 2) * dt / 3600
    current_trip["last_sample_ts"] = now
    current_trip["last_speed"] = speed

    add_numeric(s["speed_values"], speed)
    add_numeric(s["rpm_values"], rpm)
    if coolant_temp and coolant_temp > 0:
        add_numeric(s["coolant_temp_values"], coolant_temp)
    if intake_temp and intake_temp > 0:
        add_numeric(s["intake_temp_values"], intake_temp)
    if stft is not None:
        add_numeric(s["stft_b1_values"], stft)
    if ltft is not None:
        add_numeric(s["ltft_b1_values"], ltft)
    if stft is not None and ltft is not None:
        fuel_trim_total = stft + ltft
        add_numeric(s["fuel_trim_total_values"], fuel_trim_total)
        if fuel_trim_total < -10:
            s["rich_event_count"] += 1
        elif fuel_trim_total > 10:
            s["lean_event_count"] += 1

    if lat and lon:
        current_trip["track"].append({"lat": lat, "lon": lon, "ts": now, "spd": speed})

def save_trip(reason=None, end_ts=None):
    global current_trip
    if not current_trip["active"] or not current_trip["id"]:
        return None

    end_ts = end_ts or time.time()
    latest_record = read_latest_record()
    if current_trip["stats"]["sample_count"] > 0:
        summary = build_trip_summary(end_ts)
    elif latest_record:
        summary = summary_from_latest(latest_record, end_ts)
    else:
        summary = build_trip_summary(end_ts)
    
    TRIPS_DIR.mkdir(parents=True, exist_ok=True)
    trip_data = {
        "id": current_trip["id"],
        "db_trip_id": current_trip["db_trip_id"],
        "start_time": current_trip["start_time"],
        "end_time": datetime.now().isoformat(),
        "duration_seconds": summary["duration_s"],
        "track": current_trip["track"][-500:],
        "stats": summary,
    }
    
    filename = f"trip_{current_trip['id']}.json"
    with open(TRIPS_DIR / filename, "w") as f:
        json.dump(trip_data, f, indent=2)
    
    if reason:
        print(reason)
    print(f"💾 Viagem {current_trip['id']} salva!")
    finish_trip(current_trip["db_trip_id"], end_ts, summary)
    mark_latest_trip_closed(reason or "trip ended", end_ts)
    reset_trip()
    return trip_data

def _read_trip_files(limit: int = 50):
    TRIPS_DIR.mkdir(parents=True, exist_ok=True)
    trips = []
    for f in sorted(TRIPS_DIR.glob("trip_*.json"), reverse=True)[:limit]:
        try:
            trips.append(json.loads(f.read_text()))
        except Exception:
            pass
    return trips

def reset_trip():
    global current_trip
    current_trip = new_trip_state()

def evaluate_idle_off_timeout(speed, rpm_raw, now, observed_ts=None, reason="trip ended by idle/off timeout"):
    if not current_trip["active"]:
        return None

    idle_off = speed is not None and rpm_raw is not None and speed <= 0 and rpm_raw <= 0
    if not idle_off:
        current_trip["idle_off_since"] = None
        return None

    if current_trip.get("idle_off_since") is None:
        current_trip["idle_off_since"] = observed_ts or now

    if now - current_trip["idle_off_since"] >= IDLE_OFF_TIMEOUT_SECONDS:
        return save_trip(reason, end_ts=now)

    return None

@app.get("/")
def root(): return {"status": "online", "version": "diagnostics-v1", "diagnostics": "diagnostico"}

@app.get("/health")
def health():
    status = diagnostics.status()
    return {"ok": True, "storage": "sqlite+ndjson", "collector": status["state"],
            "request_count": status["request_count"], "sample_count": status["sample_count"]}

@app.get("/diagnostico")
def diagnostic_dashboard():
    return FileResponse(Path(__file__).with_name("diagnostic_dashboard.html"),
                        media_type="text/html", headers={"Cache-Control": "no-store"})

@app.get("/api/diagnostics/status")
def diagnostic_status():
    return diagnostics.status()

@app.get("/api/diagnostics/sessions")
def diagnostic_sessions(limit: int = Query(50, ge=1, le=500)):
    return diagnostics.sessions(limit=limit)

@app.get("/api/diagnostics/fields")
def diagnostic_fields(session_id: str | None = None):
    return diagnostics.fields(session_id=session_id)

@app.get("/api/diagnostics/sessions/{session_id}/samples")
def diagnostic_samples(session_id: str, after: int = Query(0, ge=0),
                       limit: int = Query(1000, ge=1, le=5000), order: str = "asc"):
    if order not in {"asc", "desc"}:
        raise HTTPException(422, "order must be asc or desc")
    return diagnostics.samples(session_id, after=after, limit=limit, order=order)

@app.get("/api/diagnostics/events")
def diagnostic_events(session_id: str | None = None, after: int = Query(0, ge=0),
                      limit: int = Query(1000, ge=1, le=5000), order: str = "asc"):
    if order not in {"asc", "desc"}:
        raise HTTPException(422, "order must be asc or desc")
    return diagnostics.events(session_id=session_id, after=after, limit=limit, order=order)

@app.get("/api/diagnostics/sessions/{session_id}/export")
def diagnostic_export(session_id: str):
    def records():
        after = 0
        while True:
            page = diagnostics.samples(session_id, after=after, limit=1000)
            for item in page["items"]:
                yield json.dumps(item, ensure_ascii=False, allow_nan=False) + "\n"
            if not page.get("has_more"):
                break
            after = page["next_after"]
    return StreamingResponse(records(), media_type="application/x-ndjson",
        headers={"Content-Disposition": 'attachment; filename="sessao-diagnostico.ndjson"',
                 "Cache-Control": "no-store"})

@app.get("/api/diagnostics/sessions/{session_id}/analysis")
def diagnostic_analysis(session_id: str, event_id: int | None = Query(None, ge=1),
                        window_id: str | None = Query(None, min_length=1, max_length=100)):
    try:
        result = diagnostics.analysis(session_id, event_id=event_id, window_id=window_id)
    except KeyError as error:
        messages = {"session_not_found": "Sessão não encontrada",
                    "event_not_in_session": "Evento não encontrado nesta sessão",
                    "window_not_in_session": "Janela não encontrada nesta revisão da sessão",
                    "event_not_in_window": "Evento não pertence à janela selecionada"}
        if not error.args or error.args[0] not in messages:
            raise
        raise HTTPException(404, messages[error.args[0]]) from error
    return JSONResponse(result, headers={"Cache-Control": "no-store"})

@app.get("/api/diagnostics/sessions/{session_id}/windows")
def diagnostic_windows(session_id: str):
    try:
        result = diagnostics.windows(session_id)
    except KeyError as error:
        if not error.args or error.args[0] != "session_not_found":
            raise
        raise HTTPException(404, "Sessão não encontrada") from error
    return JSONResponse(result, headers={"Cache-Control": "no-store"})

@app.get("/api/dashboard/config")
def dashboard_config():
    enabled = GOOGLE_MAPS_ENABLED and bool(GOOGLE_MAPS_API_KEY)
    return {
        "ok": True,
        "google_maps_enabled": enabled,
        "google_maps_api_key": GOOGLE_MAPS_API_KEY,
        "google_maps_map_id": GOOGLE_MAPS_MAP_ID or None,
        "provider": "google_maps" if enabled else "leaflet",
        "google_maps": {
            "enabled": enabled,
            "api_key": GOOGLE_MAPS_API_KEY,
            "map_id": GOOGLE_MAPS_MAP_ID or None,
        },
    }

@app.get("/torque")
@app.post("/torque")
async def ingest(request: Request):
    global current_trip
    
    raw_query = request.scope.get("query_string", b"")
    if len(raw_query) > MAX_REQUEST_BYTES:
        raise HTTPException(413, "Torque request too large")
    body = b""
    if request.method == "POST":
        async for chunk in request.stream():
            body += chunk
            if len(raw_query) + len(body) > MAX_REQUEST_BYTES:
                raise HTTPException(413, "Torque request too large")
    try:
        pairs = parse_qsl(raw_query.decode("utf-8", errors="replace"), keep_blank_values=True,
                          max_num_fields=10000)
        if body:
            pairs += parse_qsl(body.decode("utf-8", errors="replace"), keep_blank_values=True,
                               max_num_fields=10000)
    except ValueError:
        raise HTTPException(413, "Too many Torque parameters")

    if not pairs:
        return PlainTextResponse("OK!")
    now = time.time()
    audit = diagnostics.ingest(pairs, received_at=now, method=request.method, transport={
        "query_base64": base64.b64encode(raw_query).decode("ascii"),
        "body_base64": base64.b64encode(body).decode("ascii"),
        "content_type": request.headers.get("content-type", ""),
    })
    params = dict(pairs)  # Legacy projection only; the audit above retains every occurrence.

    processed = {}
    pid_values = {}
    conflicts = set()
    for key, value in pairs:
        pid = canonical_pid(key)
        if pid:
            if pid in pid_values and pid_values[pid] != value:
                conflicts.add(pid)
            pid_values[pid] = value
    for k, v in params.items():
        try:
            number = float(v)
            val = number if math.isfinite(number) else v
        except (ValueError, TypeError):
            val = v
        key_lower = canonical_pid(k)
        if key_lower in PID_MAP and key_lower not in conflicts:
            processed[PID_MAP[key_lower]] = val
        processed[k] = val

    if not pid_values:
        append_record({"ts": now, "ts_iso": datetime.fromtimestamp(now, timezone.utc).isoformat(),
                       "audit_request_id": audit["request_id"], "kind": "metadata_or_event", "data": processed})
        return PlainTextResponse("OK!")
    # Conflicting aliases have no single reliable value in the daily projection.
    for key in list(processed):
        if canonical_pid(key) in conflicts:
            processed.pop(key)

    # Extrair valores importantes
    # PRIORIZAR velocidade OBD (kd) sobre GPS - é mais confiável
    speed_obd = get_val(processed, "velocidade_obd", "kd")
    # GPS remains available separately; diagnosis/trips use vehicle speed from the ECU.
    if speed_obd is not None and 0 <= speed_obd <= 200:
        speed = speed_obd
    else:
        speed = None
    
    temp = get_val(processed, "temp_motor", "k5")
    intake_temp = get_val(processed, "temp_admissao", "kf")
    rpm_raw = get_val(processed, "rpm", "kc", "k0c")
    rpm = rpm_raw
    lat = get_val(processed, "gps_lat", "kff1006")
    lon = get_val(processed, "gps_lon", "kff1005")
    stft = get_val(processed, "stft_b1", "k6")
    ltft = get_val(processed, "ltft_b1", "k7")

    movement_detected = speed is not None and speed > 5

    # Lógica de viagem - USAR VELOCIDADE OBD FILTRADA
    # Iniciar viagem apenas se velocidade > 5 km/h (velocidade real do veículo)
    if movement_detected:
        if not current_trip["active"]:
            start_trip(now)
        
        current_trip["last_movement"] = now
        current_trip["idle_off_since"] = None
    
    elif current_trip["active"]:
        # Encerrar apenas quando o carro estiver parado e o motor desligado por timeout contínuo.
        evaluate_idle_off_timeout(speed, rpm_raw, now, observed_ts=now)

    if current_trip["active"] and speed is not None:
        update_trip_stats(now, speed, rpm, temp, intake_temp, stft, ltft, lat, lon)

    # Adicionar info da viagem ao registro
    processed["trip_active"] = current_trip["active"]
    processed["trip_id"] = current_trip["id"]
    processed["db_trip_id"] = current_trip["db_trip_id"] if current_trip["active"] else None
    processed["velocidade_filtrada"] = speed  # Velocidade que usamos para lógica
    
    if current_trip["active"]:
        summary = build_trip_summary(now)
        processed["trip_stats"] = {
            "speed_max": summary["speed_max"],
            "speed_avg": summary["speed_avg"],
            "rpm_max": summary["rpm_max"],
            "rpm_avg": summary["rpm_avg"],
            "coolant_temp_max": summary["coolant_temp_max"],
            "coolant_temp_avg": summary["coolant_temp_avg"],
            "speed_min": min_or_none(current_trip["stats"]["speed_values"]),
            "temp_max": summary["coolant_temp_max"],
            "temp_min": min_or_none(current_trip["stats"]["coolant_temp_values"]),
            "temp_avg": summary["coolant_temp_avg"],
            "intake_temp_max": summary["intake_temp_max"],
            "intake_temp_avg": summary["intake_temp_avg"],
            "duration": summary["duration_s"],
            "points": len(current_trip["track"])
        }

    record = {"ts": now, "ts_iso": datetime.fromtimestamp(now, timezone.utc).isoformat(),
              "audit_request_id": audit["request_id"], "data": processed}
    append_record(record)
    write_latest_record(record)
    insert_telemetry(record)
    
    return PlainTextResponse("OK!")

@app.get("/api/car/latest")
def latest():
    record = read_latest_record()
    if not record:
        return JSONResponse({"data": {}})

    data = record.get("data", {})
    restore_current_trip_from_latest(record)
    if current_trip["active"] and latest_idle_off(record):
        now = time.time()
        observed_ts = parse_record_ts(record) or now
        speed = get_val(data, "velocidade_filtrada") or 0
        rpm_raw = get_val(data, "rpm", "kc", "k0c")
        evaluate_idle_off_timeout(
            speed,
            rpm_raw,
            now,
            observed_ts=observed_ts,
            reason="trip ended by latest idle/off timeout",
        )
        record = read_latest_record() or record

    return public_latest_record(record)

@app.get("/api/trips/current")
def api_trips_current():
    stats = current_trip["stats"]
    return {
        "trip_active": current_trip["active"],
        "trip_id": current_trip["id"],
        "started_at_utc": current_trip["start_time"],
        "distance_km": round(stats["distance"], 3) if stats["distance"] else 0,
        "last_speed_kmh": current_trip["last_speed"] or 0,
        "speed_max": max_or_none(stats["speed_values"]),
        "rpm_min": min_or_none(stats["rpm_values"]),
        "rpm_max": max_or_none(stats["rpm_values"]),
        "coolant_min": min_or_none(stats["coolant_temp_values"]),
        "coolant_max": max_or_none(stats["coolant_temp_values"]),
        "idle_seconds": int(max(0, time.time() - current_trip["idle_off_since"])) if current_trip.get("idle_off_since") else 0,
    }

@app.get("/api/fields")
def api_fields():
    record = public_latest_record(read_latest_record())
    data = record.get("data", {}) if isinstance(record, dict) else {}
    counts = Counter()
    for key, value in data.items():
        if value is not None:
            counts[key] += 1
    return {"fields": [{"name": name, "count": count} for name, count in sorted(counts.items())]}

@app.get("/api/trips/summary")
def api_trips_summary(date: str | None = None):
    trips = _read_trip_files(200)
    if date:
        trips = [t for t in trips if str(t.get("start_time", "")).startswith(date)]
    summary = []
    for trip in trips:
        stats = trip.get("stats", {})
        summary.append({
            "trip_id": trip.get("id"),
            "samples": stats.get("sample_count") or len(trip.get("track") or []),
            "started_at_utc": trip.get("start_time"),
            "ended_at_utc": trip.get("end_time"),
            "distance_km": stats.get("distance_km") or stats.get("distance"),
            "speed_max": stats.get("speed_max"),
            "rpm_min": stats.get("rpm_min"),
            "rpm_max": stats.get("rpm_max"),
            "coolant_min": stats.get("coolant_temp_min"),
            "coolant_max": stats.get("coolant_temp_max"),
        })
    return {"trips": summary}

@app.get("/api/trips")
def list_trips(limit: int = 50):
    db_trips = list_db_trips(limit)
    if db_trips is not None:
        return {"source": "postgres", "trips": db_trips}

    trips = _read_trip_files(limit)
    return {"source": "files", "trips": [normalize_file_trip(t) for t in trips]}

@app.get("/api/trips/{trip_id}")
def get_trip(trip_id: str):
    db_trip = get_db_trip(trip_id)
    if db_trip is not None:
        return {"source": "postgres", "trip": db_trip}

    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", trip_id):
        raise HTTPException(404, "Trip not found")
    p = TRIPS_DIR / f"trip_{trip_id}.json"
    if not p.exists(): return JSONResponse({"error": "Trip not found"}, status_code=404)
    return {"source": "files", "trip": normalize_file_trip(json.loads(p.read_text()), include_samples=True)}

@app.post("/api/trips/end")
def force_end_trip():
    trip = save_trip("trip ended by api")
    return {"status": "ok", "message": "Viagem encerrada", "trip": trip}
