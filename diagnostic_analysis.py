"""Pure, bounded-scope correlation of public Torque projections.

Only explicitly catalogued ``metrics`` supply numbers. The keys of ``values``
may establish presence for coverage; their values are never read. All outputs
are newly allocated and JSON-safe. No persistence, network, ECU commands, or
vehicle-specific failure thresholds are involved.

Counts classify RPM only for timed, clock-coherent samples. ``timed`` includes
the timed samples subsequently excluded for their clock; ``total`` counts the
input selection, not a wider database session. Coverage describes that input
selection, while statistics and charts exclude unusable acquisition clocks.
Arrival inversions use ascending technical IDs when these are available.

Operational rules: STFT-zero intervals require >=10 samples and >=9 seconds;
gaps exceed max(1.5 seconds, 1.5 * median positive acquisition interval);
the nearest event snapshot is at most 5 seconds away; comparisons use 30
seconds on each side and flag fewer than 5 readings. These are presentation
and evidence-coverage rules, never manufacturer diagnostic criteria.
The categorical fuel-system status remains available in snapshots/coverage,
but is not assigned a numeric median or a before/after numeric difference.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import math
import re
from statistics import median


# metric: fixed Portuguese label, normalized unit, possible producer PIDs.
METRICS = {
    "rpm": ("Rotação do motor", "rpm", ("kc",)),
    "engine_runtime_seconds": ("Tempo de funcionamento desde a partida", "s", ("k1f",)),
    "obd_speed": ("Velocidade OBD", "km/h", ("kd",)),
    "engine_load": ("Carga calculada", "%", ("k4",)),
    "absolute_load": ("Carga absoluta", "%", ("k43",)),
    "throttle_absolute": ("Borboleta absoluta", "%", ("k11",)),
    "throttle_absolute_b": ("Borboleta absoluta B", "%", ("k47",)),
    "distance_mil_on_km": ("Distância percorrida com MIL ligada", "km", ("k21",)),
    "distance_since_dtc_clear_km": ("Distância desde a limpeza dos códigos", "km", ("k31",)),
    "throttle_relative": ("Borboleta relativa", "%", ("k45",)),
    "stft_b1": ("STFT banco 1", "%", ("k6",)),
    "ltft_b1": ("LTFT banco 1", "%", ("k7",)),
    "stft_b2": ("STFT banco 2", "%", ("k8",)),
    "ltft_b2": ("LTFT banco 2", "%", ("k9",)),
    "fuel_trim_b1s1": ("Correção B1S1", "%", ("k14",)),
    "fuel_trim_b1s2": ("Correção B1S2", "%", ("k15",)),
    "fuel_system_status": ("Estado do sistema de combustível", "code", ("k3",)),
    "coolant_temp": ("Temperatura de arrefecimento", "°C", ("k5",)),
    "intake_temp": ("Temperatura do ar de admissão", "°C", ("kf",)),
    "ambient_temp": ("Temperatura ambiente", "°C", ("k46",)),
    "battery_voltage": ("Tensão informada pela ECU", "V", ("k42",)),
    "adapter_voltage": ("Tensão informada pelo adaptador", "V", ("kff1238",)),
    "maf_gs": ("Massa de ar MAF", "g/s", ("k10",)),
    "map_kpa": ("Pressão MAP", "kPa", ("kb",)),
    "barometric_pressure": ("Pressão barométrica", "kPa", ("k33",)),
    "ignition_advance": ("Avanço de ignição", "°", ("ke",)),
    "catalyst_temp_b1s1": ("Temperatura do catalisador B1S1", "°C", ("k3c",)),
    "o2_b1s1_voltage": ("Sonda informada B1S1 · tensão", "V", ("k14", "kff1214")),
    "o2_b1s2_voltage": ("Sonda informada B1S2 · tensão", "V", ("k15", "kff1215")),
    "equivalence_ratio": ("Razão de equivalência comandada", "ratio", ("k44",)),
    "equivalence_ratio_measured_b1s1": ("Razão de equivalência medida B1S1", "ratio", ("kff1240",)),
    "afr_measured_b1s1": ("AFR medido B1S1", ":1", ("kff1249",)),
    "afr_commanded": ("AFR comandado apresentado pelo Torque", ":1", ("kff124d",)),
    "torque_boost_vacuum_psi": ("Boost/vácuo informado pelo Torque", "psi", ("kff1202",)),
    "torque_economy_instant_km_l": ("Rendimento instantâneo calculado pelo Torque", "km/L", ("kff1203",)),
    "torque_fuel_flow_cc_min": ("Vazão estimada pelo Torque · minuto", "cc/min", ("kff125a",)),
    "torque_fuel_flow_l_h": ("Vazão estimada pelo Torque · hora", "L/h", ("kff125d",)),
    "torque_fuel_remaining_calculated_pct": ("Combustível restante calculado pelo Torque", "%", ("kff126b",)),
    "torque_fuel_used_trip_l": ("Combustível usado calculado pelo Torque", "L", ("kff1271",)),
    "torque_economy_long_term_km_l": ("Rendimento médio calculado pelo Torque", "km/L", ("kff5202",)),
    "phone_acceleration_x_g": ("Aceleração do celular · X", "g", ("kff1220",)),
    "phone_acceleration_y_g": ("Aceleração do celular · Y", "g", ("kff1221",)),
    "phone_acceleration_z_g": ("Aceleração do celular · Z", "g", ("kff1222",)),
    "phone_acceleration_total_g": ("Aceleração do celular · total", "g", ("kff1223",)),
    "phone_gps_accuracy_m": ("Precisão GPS do celular · sem coordenadas", "m", ("kff1239",)),
    "torque_wheel_power_hp": ("Potência estimada nas rodas pelo Torque", "hp", ("kff1226",)),
    "torque_wheel_power_kw": ("Potência estimada nas rodas pelo Torque", "kW", ("kff1273",)),
}
_PIDS = {pid for _, _, pids in METRICS.values() for pid in pids}
_PID = re.compile(r"k([0-9a-f]{1,8})", re.I)
_CODE = re.compile(r"[PCBU][0-3][0-9A-F]{3}")
_CHART_METRICS = ("rpm", "obd_speed", "engine_load", "stft_b1", "ltft_b1",
                  "coolant_temp", "intake_temp", "battery_voltage", "adapter_voltage",
                  "o2_b1s1_voltage", "o2_b1s2_voltage", "maf_gs",
                  "throttle_absolute", "throttle_absolute_b", "distance_mil_on_km",
                  "distance_since_dtc_clear_km")


def _number(value):
    if value is None or isinstance(value, bool) or (isinstance(value, str) and not value.strip()):
        return None
    try:
        result = float(value)
    except (ValueError, TypeError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _time(value):
    result = _number(value)
    if result is None or result < 0:
        return None
    try:
        datetime.fromtimestamp(result, timezone.utc)
    except (ValueError, OverflowError, OSError):
        return None
    return result


def _id(value):
    if isinstance(value, int) and not isinstance(value, bool):
        return value if value >= 0 else None
    result = _number(value)
    return int(result) if result is not None and result >= 0 and result.is_integer() else None


def _pid(value):
    match = _PID.fullmatch(value) if isinstance(value, str) else None
    return "k" + format(int(match[1], 16), "x") if match else None


def _field_context(fields):
    by_pid = {}
    for field in fields or []:
        if not isinstance(field, dict):
            continue
        pid = _pid(field.get("pid"))
        if pid in _PIDS:
            by_pid.setdefault(pid, []).append(field)
    context = {}
    for metric, (_, _, candidates) in METRICS.items():
        sources, related = set(), []
        for pid in candidates:
            descriptors = by_pid.get(pid, [])
            declared = {d.get("metric") for d in descriptors
                        if isinstance(d.get("metric"), str) and d.get("metric") in METRICS}
            if declared and metric not in declared:
                continue  # e.g. k14 as fuel trim is not an O2-voltage source.
            sources.add(pid)
            related.extend(descriptors)
        context[metric] = {
            "pids": sources,
            "metadata": any(d.get("metadata_present") is True or d.get("default_unit") is not None
                            for d in related),
            "blocked": bool(related) and all(d.get("semantic_valid") is False for d in related),
        }
    return context


def _normalize(samples, context):
    result = []
    for ordinal, sample in enumerate(samples or []):
        if not isinstance(sample, dict):
            sample = {}
        t, received = _time(sample.get("acquired_at")), _time(sample.get("received_at"))
        if sample.get("acquisition_state") in {"missing", "invalid", "conflicting"}:
            t = None
        clock = sample.get("clock_incoherent") is True or (
            t is not None and received is not None and t > received + 5)
        invalid = set()
        for key in ("invalid_pids", "alias_conflicts"):
            entries = sample.get(key, [])
            if isinstance(entries, (list, tuple, set)):
                invalid.update(_pid(v) for v in entries)
        incoming = sample.get("metrics")
        incoming = incoming if isinstance(incoming, dict) else {}
        metrics = {}
        for metric, value in incoming.items():
            if metric not in METRICS:
                continue
            metrics[metric] = (None if context[metric]["blocked"] or context[metric]["pids"] & invalid
                               else _number(value))
        # Presence only: never read or publish values from this dictionary.
        raw = sample.get("values")
        raw_keys = {_pid(key) for key in raw if _pid(key) in _PIDS} if isinstance(raw, dict) else set()
        result.append({"id": _id(sample.get("id")), "t": t, "received_at": received,
                       "metrics": metrics, "_raw_keys": raw_keys, "_clock": clock,
                       "_ordinal": ordinal, "_barrier": False})
    return result


def _prepare(rows):
    # IDs are ingestion cursors, so sorting the input before calling us cannot
    # accidentally erase evidence of delayed/out-of-order uploads.
    if rows and all(r["id"] is not None for r in rows) and len({r["id"] for r in rows}) == len(rows):
        arrival = sorted(rows, key=lambda r: r["id"])
    else:
        arrival = rows
    previous, out_of_order, barrier = None, 0, False
    for row in arrival:
        if row["t"] is None or row["_clock"]:
            barrier = True
            continue
        row["_barrier"] = barrier
        barrier = False
        if previous is not None and row["t"] < previous:
            out_of_order += 1
        previous = row["t"]
    usable = sorted((r for r in rows if r["t"] is not None and not r["_clock"]),
                    key=lambda r: (r["t"], r["id"] if r["id"] is not None else r["_ordinal"]))
    positive_deltas = [b["t"] - a["t"] for a, b in zip(usable, usable[1:]) if b["t"] > a["t"]]
    cadence = median(positive_deltas) if positive_deltas else None
    gap_threshold = max(1.5, 1.5 * cadence) if cadence is not None else 1.5
    times = Counter(r["t"] for r in usable)
    gaps = []
    for index, row in enumerate(usable):
        row["_duplicate"] = times[row["t"]] > 1
        prev = usable[index-1] if index else None
        gap = prev is not None and row["t"] - prev["t"] > gap_threshold
        row["_break"] = (prev is None or row["_barrier"] or row["_duplicate"] or
                         bool(prev and prev.get("_duplicate")) or gap)
        if gap:
            gaps.append({"kind": "gap", "start": prev["t"], "end": row["t"], "count": 0,
                         "duration_seconds": row["t"] - prev["t"]})
    quality = {"median_interval_seconds": cadence, "max_gap_seconds": max(positive_deltas, default=None),
               "gap_count": len(gaps), "out_of_order_count": out_of_order,
               "untimed_count": sum(r["t"] is None for r in rows),
               "incoherent_count": sum(r["_clock"] for r in rows)}
    return usable, quality, gaps, gap_threshold


def _stats(rows):
    running = [r for r in rows if r["metrics"].get("rpm") is not None and r["metrics"]["rpm"] > 0]
    result = {}
    for metric in METRICS:
        if metric == "fuel_system_status":
            continue
        values = [r["metrics"][metric] for r in running if r["metrics"].get(metric) is not None]
        if values:
            values.sort()
            middle = len(values) // 2
            center = values[middle] if len(values) % 2 else values[middle-1]/2 + values[middle]/2
            result[metric] = {"n": len(values), "min": values[0], "median": center, "max": values[-1]}
    return result


def _coverage(rows, context):
    result = []
    for metric, (label, unit, _) in METRICS.items():
        present = sum(metric in row["metrics"] or bool(context[metric]["pids"] & row["_raw_keys"])
                      for row in rows)
        valid = sum(row["metrics"].get(metric) is not None for row in rows)
        state = ("received" if valid else "uninterpreted" if present else
                 "metadata_only" if context[metric]["metadata"] else "absent")
        result.append({"metric": metric, "label": label, "unit": unit, "state": state,
                       "sample_count": present, "valid_count": valid})
    return result


def _intervals(rows, gaps):
    result = list(gaps)
    for kind in ("stft_zero", "rpm_zero"):
        run = []

        def finish():
            if not run:
                return
            duration = run[-1]["t"] - run[0]["t"]
            if kind == "stft_zero" and (len(run) < 10 or duration < 9):
                return
            item = {"kind": kind, "start": run[0]["t"], "end": run[-1]["t"],
                    "count": len(run), "duration_seconds": duration}
            if kind == "stft_zero":
                item["other_signals_changed"] = any(
                    len({r["metrics"][m] for r in run if r["metrics"].get(m) is not None}) > 1
                    for m in METRICS if m != "stft_b1")
            result.append(item)

        for row in rows:
            rpm, stft = row["metrics"].get("rpm"), row["metrics"].get("stft_b1")
            matches = rpm == 0 if kind == "rpm_zero" else rpm is not None and rpm > 0 and stft == 0
            if row["_break"] or not matches or row["_duplicate"]:
                finish()
                run = []
            if matches and not row["_duplicate"]:
                run.append(row)
        finish()
    return sorted(result, key=lambda i: (i["start"], i["end"], i["kind"]))


def _chart(rows, gap_threshold, max_points):
    n = len(rows)
    maximum = _id(max_points)
    maximum = max(1, maximum) if maximum is not None else 3000
    if n <= maximum:
        indices = list(range(n))
    elif maximum == 1:
        indices = [n-1]
    else:
        chosen = {0, n-1}
        active = [m for m in _CHART_METRICS if any(r["metrics"].get(m) is not None for r in rows)]
        per_bucket = 2 + 2 * len(active)
        buckets = (maximum - 2) // max(2, per_bucket)
        for bucket in range(buckets):
            begin = 1 + (n-2) * bucket // buckets
            end = 1 + (n-2) * (bucket+1) // buckets
            if end <= begin:
                continue
            chosen.update((begin, end-1))
            for metric in active:
                candidates = [i for i in range(begin, end) if rows[i]["metrics"].get(metric) is not None]
                if candidates:
                    chosen.add(min(candidates, key=lambda i: rows[i]["metrics"][metric]))
                    chosen.add(max(candidates, key=lambda i: rows[i]["metrics"][metric]))
        # Fill remaining visual slots deterministically. Statistics never use
        # this reduced set. First and last valid acquisitions are retained.
        for i in (round(k * (n-1) / (maximum-1)) for k in range(maximum)):
            if len(chosen) >= maximum:
                break
            chosen.add(i)
        indices = sorted(chosen)
    points, previous = [], None
    for index in indices:
        row = rows[index]
        broken = previous is None or row["_break"]
        if previous is not None and index > previous + 1:
            skipped = rows[previous:index+1]
            broken |= any(r["_break"] for r in skipped[1:])
            endpoint_metrics = {m for m in METRICS if rows[previous]["metrics"].get(m) is not None
                                or row["metrics"].get(m) is not None}
            broken |= any(any(r["metrics"].get(m) is None for r in skipped) for m in endpoint_metrics)
        points.append({"id": row["id"], "t": row["t"], "received_at": row["received_at"],
                       "metrics": dict(row["metrics"]), "break_before": bool(broken)})
        previous = index
    return {"points": points, "source_count": n, "point_count": len(points),
            "downsampled": len(points) < n, "gap_threshold_seconds": gap_threshold}


def _observation(rule, title, text, level="limitation"):
    return {"rule": rule, "title": title, "text": text, "level": level}


def _observations(rows, usable, quality, coverage, intervals):
    result = [_observation("snapshot_timing", "Os sensores não têm horário individual",
                           "O horário do pacote não comprova consultas simultâneas nem uma nova leitura de cada sensor. "
                           "Os valores não são um freeze-frame da ECU.")]
    if quality["untimed_count"]:
        result.append(_observation("untimed_excluded", "Aquisição ausente ou inválida",
                                   f"{quality['untimed_count']} amostras não têm aquisição utilizável. "
                                   "O recebimento não substituiu esse horário nas correlações."))
    if quality["incoherent_count"]:
        result.append(_observation("clock_excluded", "Relógios incoerentes",
                                   f"{quality['incoherent_count']} amostras têm indicação de relógio incoerente "
                                   "e foram excluídas das estatísticas temporais e dos gráficos."))
    if quality["out_of_order_count"]:
        result.append(_observation("arrival_order", "Chegadas fora de ordem",
                                   f"Foram identificadas {quality['out_of_order_count']} inversões de aquisição na ordem "
                                   "de chegada. As correlações usam a ordem de aquisição.", "observation"))
    if quality["gap_count"]:
        result.append(_observation("acquisition_gaps", "Lacunas na seleção",
                                   f"Há {quality['gap_count']} lacunas pelo limiar operacional de cadência. "
                                   "As curvas e os intervalos não atravessam essas lacunas."))
    duplicates = sum(c-1 for c in Counter(r["t"] for r in usable).values())
    if duplicates:
        result.append(_observation("duplicate_acquisitions", "Horários de aquisição repetidos",
                                   f"Há {duplicates} registros adicionais com horário repetido. "
                                   "Eles interrompem os intervalos; contagens não representam consultas independentes comprovadas."))
    zero_rpm = sum(r["metrics"].get("rpm") == 0 for r in usable)
    if zero_rpm:
        result.append(_observation("rpm_zero_excluded", "RPM zero separado do motor girando",
                                   f"{zero_rpm} amostras informam RPM zero e não entram nas estatísticas do motor girando. "
                                   "Isso não comprova que a chave foi retirada.", "observation"))
    positive_flow_at_zero = [r for r in usable if r["metrics"].get("rpm") == 0 and any(
        r["metrics"].get(m) is not None and r["metrics"][m] > 0
        for m in ("torque_fuel_flow_l_h", "torque_fuel_flow_cc_min"))]
    if positive_flow_at_zero:
        count = len(positive_flow_at_zero)
        noun = "amostra" if count == 1 else "amostras"
        text = (f"Em {count} {noun} com RPM zero, o Torque informou vazão estimada positiva. "
                "Esse cálculo não comprova combustível sendo injetado nem vazamento com o motor sem giro informado.")
        cumulative = [r["metrics"].get("torque_fuel_used_trip_l") for r in positive_flow_at_zero]
        if count >= 2 and all(value is not None for value in cumulative) and len(set(cumulative)) == 1:
            text += f" Nas mesmas {count} amostras, o consumo acumulado informado permaneceu igual; isso não determina a causa da discrepância."
        result.append(_observation("rpm_zero_positive_estimated_flow", "Vazão estimada positiva com RPM zero", text, "observation"))
    if not any(r["metrics"].get("rpm") is not None and r["metrics"]["rpm"] > 0 for r in usable):
        result.append(_observation("no_running_samples", "Sem amostra utilizável com RPM positivo",
                                   "Esta seleção não permite estatísticas do motor girando; ausência ou invalidade não foi convertida em zero."))
    zero_intervals = [i for i in intervals if i["kind"] == "stft_zero"]
    if zero_intervals:
        longest = max(zero_intervals, key=lambda i: (i["duration_seconds"], i["count"]))
        changed = "Outros sinais variaram no maior trecho." if longest["other_signals_changed"] else "Não foi comprovada variação de outros sinais no maior trecho."
        result.append(_observation("stft_zero_interval", "Trechos de STFT exatamente zero",
                                   f"Foram identificados {len(zero_intervals)} trechos; o maior tem {longest['count']} amostras "
                                   f"e dura {longest['duration_seconds']:.3f} s. {changed} "
                                   "A regra operacional exige ao menos 10 amostras e 9 s, sem lacunas, duplicatas ou ausências; "
                                   "não é um critério de fabricante.", "observation"))
        if not any(r["metrics"].get("fuel_system_status") is not None for r in usable):
            result.append(_observation("fuel_status_missing", "Estado da malha não observado",
                                       "Sem estado do sistema de combustível, STFT zero não distingue estratégia de controle, "
                                       "suspensão da correção ou retenção específica do parâmetro. Não comprova mistura correta, corte ou falha de sonda."))
    by_metric = {c["metric"]: c for c in coverage}
    if by_metric["maf_gs"]["valid_count"] == 0:
        result.append(_observation("maf_unavailable", "MAF sem valor normalizado na seleção",
                                   "Não há curva utilizável de massa de ar para correlacionar aqui. Isso não comprova defeito "
                                   "nem ausência de consulta do sensor pelo aplicativo."))
    if any(c["valid_count"] and (c["metric"].startswith("torque_") or c["metric"] == "afr_commanded") for c in coverage):
        result.append(_observation("derived_values", "Valores comandados ou calculados têm limites",
                                   "AFR comandado não é mistura medida. Consumo e vazão estimados pelo Torque não são ensaio de injetor; "
                                   "boost/vácuo informado não mede pressão da flauta. Valores derivados não condenam uma peça."))
    return result


def analyze_session(samples, events, fields, *, total_samples=None, total_events=None, max_chart_points=3000):
    """Summarize exactly this selection; database-wide totals only flag limits."""
    context = _field_context(fields)
    rows = _normalize(samples, context)
    usable, quality, gaps, threshold = _prepare(rows)
    coverage = _coverage(rows, context)
    intervals = _intervals(usable, gaps)
    positive = [r for r in usable if r["metrics"].get("rpm") is not None and r["metrics"]["rpm"] > 0]
    zero = [r for r in usable if r["metrics"].get("rpm") == 0]
    first_zero = next((r["t"] for r in zero if positive and r["t"] > positive[0]["t"]), None)
    observations = _observations(rows, usable, quality, coverage, intervals)
    supplied_total = _id(total_samples)
    if supplied_total is not None and supplied_total > len(rows):
        observations.append(_observation("session_truncated", "Sessão parcialmente analisada",
                                         f"A análise usa {len(rows)} das {supplied_total} amostras informadas. "
                                         "As contagens e estatísticas descrevem apenas esta seleção."))
    event_count = len(events or [])
    if not event_count:
        observations.append(_observation("no_events", "Sem avisos fornecidos nesta seleção",
                                         "Isso não equivale a confirmar que a ECU esteja sem códigos ou sem avaria."))
    if _id(total_events) is not None and _id(total_events) > event_count:
        observations.append(_observation("events_truncated", "Lista de avisos parcial",
                                         "Nem todos os avisos da sessão foram fornecidos a esta análise."))
    return {"counts": {"total": len(rows), "timed": sum(r["t"] is not None for r in rows),
                       "running": len(positive), "rpm_zero": len(zero),
                       "rpm_unknown": len(usable) - len(positive) - len(zero),
                       "excluded_clock": sum(r["t"] is not None and r["_clock"] for r in rows)},
            "time": {"start": usable[0]["t"] if usable else None, "end": usable[-1]["t"] if usable else None,
                     "first_positive": positive[0]["t"] if positive else None,
                     "last_positive": positive[-1]["t"] if positive else None,
                     "first_zero_after_running": first_zero},
            "quality": quality, "running_stats": _stats(usable), "coverage": coverage,
            "intervals": intervals, "observations": observations,
            "chart": _chart(usable, threshold, max_chart_points)}


def _public_event(event):
    event = event if isinstance(event, dict) else {}
    acquired, received = _time(event.get("acquired_at")), _time(event.get("received_at"))
    if event.get("acquisition_state") in {"missing", "invalid", "conflicting"}:
        acquired = None
    clock = event.get("clock_incoherent") is True or (acquired is not None and received is not None and acquired > received+5)
    codes = event.get("reported_codes", [])
    codes = sorted({c.upper() for c in codes if isinstance(c, str) and _CODE.fullmatch(c.upper())}) if isinstance(codes, list) else []
    kind = event.get("kind")
    allowed_kinds = {"torque_reported_pending_dtc", "torque_reported_dtc", "torque_reported_trip",
                     "torque_reported_operating_temperature", "torque_reported_event"}
    kind = kind if kind in allowed_kinds else "torque_reported_event"
    if kind == "torque_reported_pending_dtc":
        message = "Torque informou código pendente" + (": " + ", ".join(codes) if codes else "; código não identificado no aviso")
    elif kind == "torque_reported_dtc":
        if codes:
            message = ("Torque informou código de avaria " if len(codes) == 1
                       else "Torque informou códigos de avaria ") + ", ".join(codes)
        else:
            message = "Torque informou código de avaria; código não identificado no aviso"
    elif kind == "torque_reported_trip":
        message = "Torque informou marcador de viagem"
    elif kind == "torque_reported_operating_temperature":
        message = "Torque informou temperatura operacional atingida"
    else:
        message = "Aviso informado pelo Torque; não é um freeze-frame da ECU."
    return {"id": _id(event.get("id", event.get("event_id"))), "request_id": _id(event.get("request_id")),
            "acquired_at": acquired, "received_at": received, "clock_incoherent": clock,
            "reported_codes": codes, "kind": kind, "message": message,
            "source": "Torque notice/alarm", "ecu_dtc_confirmed": False}


def analyze_event(event, samples, fields, *, before_seconds=150, after_seconds=120,
                  session_latest_acquired=None, window_truncated=False, max_chart_points=3000):
    """Correlate one public notice; deltas are descriptions, never causality."""
    before, after = _number(before_seconds), _number(after_seconds)
    if before is None or after is None or before < 0 or after < 0:
        raise ValueError("event window durations must be finite and nonnegative")
    public_event = _public_event(event)
    t = public_event["acquired_at"]
    eligible_event = t is not None and not public_event["clock_incoherent"]
    start, end = (t-before, t+after) if eligible_event else (None, None)
    context = _field_context(fields)
    normalized = _normalize(samples, context)
    rows = [r for r in normalized if eligible_event and r["t"] is not None and start <= r["t"] <= end]
    usable, quality, gaps, threshold = _prepare(rows)
    coverage = _coverage(rows, context)
    intervals = _intervals(usable, gaps)
    nearest = min(usable, key=lambda r: (abs(r["t"]-t), r["t"], r["id"] if r["id"] is not None else r["_ordinal"])) if usable else None
    if nearest is not None and abs(nearest["t"]-t) > 5:
        nearest = None
    if t is None:
        status = "no_acquisition_time"
    elif public_event["clock_incoherent"]:
        status = "incoherent_clock"
    else:
        status = "analyzed" if nearest else "no_nearby_samples"
    before_stats = _stats([r for r in usable if t-30 <= r["t"] < t]) if eligible_event else {}
    after_stats = _stats([r for r in usable if t <= r["t"] <= t+30]) if eligible_event else {}
    comparison = []
    for metric, (label, unit, _) in METRICS.items():
        a, b = before_stats.get(metric), after_stats.get(metric)
        if a is None and b is None:
            continue
        comparison.append({"metric": metric, "label": label, "unit": unit,
                           "before_n": a["n"] if a else 0, "before_median": a["median"] if a else None,
                           "after_n": b["n"] if b else 0, "after_median": b["median"] if b else None,
                           "delta_median": _number(b["median"]-a["median"]) if a and b else None})
    observations = _observations(rows, usable, quality, coverage, intervals)
    containing_zero = next((interval for interval in intervals
                            if eligible_event and interval["kind"] == "stft_zero"
                            and interval["start"] <= t <= interval["end"]), None)
    if containing_zero is not None:
        antecedence = f"{t - containing_zero['start']:.3f}".replace(".", ",")
        observations.insert(0, _observation(
            "stft_zero_contains_event", "Aviso dentro de trecho observado de STFT zero",
            f"O horário informado do aviso está dentro de um trecho de STFT zero com {containing_zero['count']} amostras. "
            f"O primeiro registro disponível desse trecho está {antecedence} s antes do aviso. "
            "Essa relação entre horários não identifica o início da falha nem demonstra que o STFT zero a causou.",
            "observation"))
    observations.append(_observation("event_is_notice", "Horário do aviso, não início comprovado da falha",
                                     "O registro veio do Torque. O snapshot próximo não é freeze-frame, e uma mudança antes/depois "
                                     "não identifica a causa nem confirma um componente defeituoso."))
    if status != "analyzed":
        texts = {"no_acquisition_time": "O aviso não tem aquisição válida; recebimento não foi usado como substituto.",
                 "incoherent_clock": "O horário do aviso está incoerente; não foi usado para correlacionar sensores.",
                 "no_nearby_samples": "Não há amostra utilizável a até 5 segundos do aviso. O contexto disponível não substitui um snapshot próximo."}
        observations.append(_observation(status, "Correlação limitada", texts[status]))
    if not comparison or any(c["before_n"] < 5 or c["after_n"] < 5 for c in comparison):
        observations.append(_observation("low_sample_count", "Poucos registros para comparar",
                                         "Pelo menos um lado de uma comparação tem menos de 5 valores utilizáveis, ou não há comparação. "
                                         "Esse é um limiar operacional de cobertura, não critério de defeito. As janelas são de 30 s e usam apenas RPM positivo."))
    latest = _time(session_latest_acquired)
    complete = eligible_event and latest is not None and latest >= end
    if eligible_event and not complete:
        observations.append(_observation("post_window_partial", "Janela posterior ainda incompleta",
                                         "O último horário informado da sessão ainda não cobre o fim pedido, ou não está disponível. "
                                         "Mesmo uma janela completa pode conter lacunas."))
    if window_truncated:
        observations.append(_observation("event_window_truncated", "Janela de evento recortada",
                                         "O limite de amostras recortou a janela. Estatísticas e intervalos descrevem apenas os registros fornecidos."))
    snapshot = None
    if nearest:
        rpm = nearest["metrics"].get("rpm")
        state = "rpm_positive" if rpm is not None and rpm > 0 else "rpm_zero" if rpm == 0 else "unknown"
        snapshot = {"id": nearest["id"], "acquired_at": nearest["t"], "received_at": nearest["received_at"],
                    "delta_seconds": nearest["t"]-t, "engine_state": state, "metrics": dict(nearest["metrics"])}
    return {"event": public_event, "time": t, "status": status,
            "window": {"requested_start": start, "requested_end": end,
                       "observed_start": usable[0]["t"] if usable else None,
                       "observed_end": usable[-1]["t"] if usable else None,
                       "sample_count": len(rows), "post_window_complete": bool(complete), "truncated": bool(window_truncated)},
            "nearest_sample": snapshot, "before_stats": before_stats, "after_stats": after_stats,
            "comparison": comparison, "intervals": intervals, "observations": observations,
            "coverage": coverage, "chart": _chart(usable, threshold, max_chart_points)}
