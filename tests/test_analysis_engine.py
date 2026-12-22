"""Synthetic contract tests; no captured vehicle data belongs in this file."""

import copy
import importlib.util
import json
from pathlib import Path
import unittest


PATH = Path(__file__).resolve().parents[1] / "diagnostic_analysis.py"
SPEC = importlib.util.spec_from_file_location("diagnostic_analysis", PATH)
analysis = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(analysis)


def sample(t, *, rpm=800, sample_id=None, **metrics):
    return {"id": sample_id if sample_id is not None else int(t) + 1,
            "acquired_at": t, "received_at": t + .4,
            "metrics": {"rpm": rpm, **metrics}}


def event(t=100, **extra):
    return {"id": 7, "request_id": 19, "acquired_at": t,
            "received_at": t + .7 if t is not None else 101,
            "reported_codes": ["P1234"], "kind": "torque_reported_pending_dtc", **extra}


class AnalysisEngineTests(unittest.TestCase):
    def test_counts_sorting_unknown_rpm_and_clock_exclusion(self):
        rows = [sample(2, rpm=2000, sample_id=1), sample(0, rpm=0, sample_id=2),
                sample(1, rpm=1000, sample_id=3), sample(3, rpm=None, sample_id=4),
                {"id": 10, "received_at": 5, "metrics": {"rpm": 800}},
                sample(4, rpm=900, coolant_temp=500, sample_id=11)]
        rows[-1]["clock_incoherent"] = True
        result = analysis.analyze_session(rows, [], [])
        self.assertEqual(result["counts"], {"total": 6, "timed": 5, "running": 2,
                                          "rpm_zero": 1, "rpm_unknown": 1, "excluded_clock": 1})
        self.assertEqual(result["quality"]["untimed_count"], 1)
        self.assertEqual(result["quality"]["out_of_order_count"], 1)
        self.assertEqual(result["running_stats"]["rpm"], {"n": 2, "min": 1000, "median": 1500, "max": 2000})
        self.assertNotIn("coolant_temp", result["running_stats"])
        self.assertEqual([p["t"] for p in result["chart"]["points"]], [0, 1, 2, 3])

    def test_only_normalized_allowlisted_metrics_are_used_and_inputs_unchanged(self):
        rows = [sample(1, rpm=None, engine_load=20, email="PRIVATE_EMAIL", latitude=-38.123456)]
        rows[0].update(values={"kc": 9000, "k10": 987654321}, token="PRIVATE_TOKEN")
        fields = [{"pid": "k10", "metric": "maf_gs", "metadata_present": True,
                   "sample_count": 9999, "name": "PRIVATE_NAME"}]
        before = copy.deepcopy((rows, fields))
        result = analysis.analyze_session(rows, [], fields)
        self.assertEqual((rows, fields), before)
        self.assertEqual(result["counts"]["rpm_unknown"], 1)
        self.assertEqual(result["running_stats"], {})
        self.assertNotIn("maf_gs", result["chart"]["points"][0]["metrics"])
        public = json.dumps(result, allow_nan=False)
        for secret in ("PRIVATE_EMAIL", "PRIVATE_TOKEN", "PRIVATE_NAME", "987654321", "9000", "-38.123456"):
            self.assertNotIn(secret, public)

    def test_conflicting_alias_invalid_numbers_and_false_values_never_become_zero(self):
        rows = [sample(1, stft_b1=0), sample(2, stft_b1=5),
                sample(3, stft_b1=float("nan")), sample(4, stft_b1=float("inf")),
                sample(5, stft_b1=""), sample(6, stft_b1=False), sample(7, stft_b1=0)]
        rows[0]["alias_conflicts"] = ["k0c"]
        rows[1]["invalid_pids"] = ["k06"]
        result = analysis.analyze_session(rows, [], [])
        self.assertEqual(result["counts"]["rpm_unknown"], 1)
        self.assertEqual(result["running_stats"]["stft_b1"], {"n": 1, "min": 0, "median": 0, "max": 0})
        self.assertIsNone(result["chart"]["points"][1]["metrics"]["stft_b1"])
        json.dumps(result, allow_nan=False)

    def test_coverage_is_local_and_metadata_does_not_create_samples(self):
        fields = [{"pid": "k10", "metric": "maf_gs", "metadata_present": True, "sample_count": 9000},
                  {"pid": "kb", "metric": "map_kpa", "metadata_present": True, "sample_count": 8000}]
        rows = [sample(1), sample(2)]
        rows[0]["values"] = {"k10": 987654321}
        coverage = {x["metric"]: x for x in analysis.analyze_session(rows, [], fields)["coverage"]}
        self.assertEqual((coverage["maf_gs"]["state"], coverage["maf_gs"]["sample_count"],
                          coverage["maf_gs"]["valid_count"]), ("uninterpreted", 1, 0))
        self.assertEqual(coverage["map_kpa"]["state"], "metadata_only")
        self.assertEqual(coverage["map_kpa"]["sample_count"], 0)
        self.assertEqual(coverage["fuel_system_status"]["state"], "absent")
        self.assertEqual(coverage["rpm"]["valid_count"], 2)

    def test_new_obd_metrics_coverage_and_event_comparison(self):
        rows = [sample(99, distance_mil_on_km=0, distance_since_dtc_clear_km=11, throttle_absolute_b=14),
                sample(100, distance_mil_on_km=10, distance_since_dtc_clear_km=12, throttle_absolute_b=15),
                sample(101)]
        result = analysis.analyze_session(rows, [], [])
        self.assertEqual(result["running_stats"]["distance_mil_on_km"]["n"], 2)
        self.assertEqual(result["running_stats"]["distance_mil_on_km"]["min"], 0)
        self.assertEqual(result["running_stats"]["throttle_absolute_b"]["max"], 15)
        coverage = {x["metric"]: x for x in result["coverage"]}
        self.assertEqual(coverage["distance_since_dtc_clear_km"]["valid_count"], 2)
        self.assertNotIn("distance_mil_on_km", result["chart"]["points"][-1]["metrics"])

    def test_stft_zero_operational_threshold_and_other_signal_change(self):
        rows = [sample(t, stft_b1=0, engine_load=t) for t in range(10)]
        result = analysis.analyze_session(rows, [], [])
        intervals = [x for x in result["intervals"] if x["kind"] == "stft_zero"]
        self.assertEqual(len(intervals), 1)
        self.assertEqual((intervals[0]["start"], intervals[0]["end"], intervals[0]["count"],
                          intervals[0]["duration_seconds"]), (0, 9, 10, 9))
        self.assertTrue(intervals[0]["other_signals_changed"])
        self.assertTrue(any(x["rule"] == "fuel_status_missing" for x in result["observations"]))
        self.assertFalse(any(x["kind"] == "stft_zero" for x in analysis.analyze_session(rows[:9], [], [])["intervals"]))

    def test_stft_intervals_break_at_missing_duplicates_gaps_and_unknown_time(self):
        original = [sample(t, stft_b1=0) for t in range(18)]
        variants = []
        missing = copy.deepcopy(original); missing[9]["metrics"].pop("stft_b1"); variants.append(missing)
        duplicate = copy.deepcopy(original); duplicate[9]["acquired_at"] = 8; variants.append(duplicate)
        gap = copy.deepcopy(original)
        for r in gap[9:]: r["acquired_at"] += 10; r["received_at"] += 10
        variants.append(gap)
        untimed = copy.deepcopy(original); untimed[9]["acquired_at"] = None; variants.append(untimed)
        for rows in variants:
            with self.subTest(rows=rows):
                self.assertFalse(any(x["kind"] == "stft_zero" for x in analysis.analyze_session(rows, [], [])["intervals"]))

    def test_rpm_zero_is_separate_from_unknown_and_from_running_stats(self):
        rows = [sample(0, rpm=800), sample(1, rpm=0, coolant_temp=200),
                sample(2, rpm=0), sample(3, rpm=None), sample(4, rpm=0)]
        result = analysis.analyze_session(rows, [], [])
        self.assertEqual(result["time"]["first_zero_after_running"], 1)
        zero = [i for i in result["intervals"] if i["kind"] == "rpm_zero"]
        self.assertEqual([i["count"] for i in zero], [2, 1])
        self.assertNotIn("coolant_temp", result["running_stats"])

    def test_event_nearest_threshold_tie_and_before_after_use_original_rows(self):
        rows = [sample(t, rpm=1000 if t < 100 else 1200, coolant_temp=80) for t in range(60, 141)]
        rows.append(sample(100.1, rpm=0, coolant_temp=200))
        result = analysis.analyze_event(event(), rows, [], session_latest_acquired=220)
        self.assertEqual(result["status"], "analyzed")
        self.assertEqual(result["nearest_sample"]["acquired_at"], 100)
        self.assertEqual(result["nearest_sample"]["delta_seconds"], 0)
        self.assertEqual(result["before_stats"]["rpm"]["n"], 30)
        self.assertEqual(result["after_stats"]["rpm"]["n"], 31)
        self.assertEqual(result["after_stats"]["coolant_temp"]["max"], 80)
        rpm = next(x for x in result["comparison"] if x["metric"] == "rpm")
        self.assertEqual(rpm["delta_median"], 200)
        self.assertTrue(result["window"]["post_window_complete"])
        tie = analysis.analyze_event(event(), [sample(95), sample(105)], [])
        self.assertEqual(tie["nearest_sample"]["acquired_at"], 95)
        self.assertEqual(analysis.analyze_event(event(), [sample(94.999)], [])["status"], "no_nearby_samples")

    def test_event_without_acquisition_never_falls_back_to_receipt(self):
        e = event(None, message="PRIVATE_NOTICE", device_id="PRIVATE_DEVICE")
        result = analysis.analyze_event(e, [sample(101)], [])
        self.assertEqual(result["status"], "no_acquisition_time")
        self.assertIsNone(result["time"])
        self.assertIsNone(result["nearest_sample"])
        self.assertEqual(result["before_stats"], {})
        self.assertNotIn("PRIVATE", json.dumps(result))

    def test_incoherent_event_and_sample_do_not_feed_correlations(self):
        result = analysis.analyze_event(event(received_at=90), [sample(100)], [])
        self.assertEqual(result["status"], "incoherent_clock")
        self.assertIsNone(result["nearest_sample"])
        self.assertEqual(result["chart"]["points"], [])
        rows = [sample(100), sample(101)]
        rows[0]["clock_incoherent"] = True
        result = analysis.analyze_event(event(), rows, [])
        self.assertEqual(result["nearest_sample"]["acquired_at"], 101)

    def test_event_window_partial_truncated_low_n_and_unknown_engine_state(self):
        rows = [sample(99, rpm=None), sample(100, rpm=0), sample(120, rpm=800), sample(500)]
        result = analysis.analyze_event(event(), rows, [], before_seconds=10, after_seconds=20,
                                        session_latest_acquired=119, window_truncated=True)
        self.assertEqual(result["window"]["sample_count"], 3)
        self.assertFalse(result["window"]["post_window_complete"])
        self.assertTrue(result["window"]["truncated"])
        self.assertEqual(result["nearest_sample"]["engine_state"], "rpm_zero")
        self.assertTrue(any(o["rule"] == "low_sample_count" for o in result["observations"]))

    def test_downsampling_keeps_stats_boundaries_and_does_not_bridge_missing_data(self):
        rows = [sample(t, rpm=t+1, stft_b1=t % 3) for t in range(101)]
        rows[50]["metrics"]["stft_b1"] = None
        result = analysis.analyze_session(rows, [], [], max_chart_points=12)
        chart = result["chart"]
        self.assertTrue(chart["downsampled"])
        self.assertLessEqual(chart["point_count"], 12)
        self.assertEqual(chart["source_count"], 101)
        self.assertEqual((chart["points"][0]["t"], chart["points"][-1]["t"]), (0, 100))
        self.assertEqual(result["running_stats"]["rpm"]["n"], 101)
        self.assertEqual(result["running_stats"]["rpm"]["max"], 101)
        for a, b in zip(chart["points"], chart["points"][1:]):
            if a["t"] <= 50 < b["t"]:
                self.assertTrue(b["break_before"])

    def test_empty_session_and_sanitized_event_codes_do_not_claim_no_fault(self):
        result = analysis.analyze_session([], [], [], total_samples=200)
        self.assertEqual(result["counts"]["total"], 0)
        self.assertEqual(result["chart"]["points"], [])
        self.assertEqual(result["running_stats"], {})
        e = event(reported_codes=["P1234", "PRIVATE_TOKEN", "p0301", "P12345"],
                  source="PRIVATE_SOURCE", message="PRIVATE_NOTICE", profile="PRIVATE_PROFILE")
        result = analysis.analyze_event(e, [sample(100)], [])
        self.assertEqual(result["event"]["reported_codes"], ["P0301", "P1234"])
        self.assertFalse(result["event"]["ecu_dtc_confirmed"])
        self.assertNotIn("PRIVATE", json.dumps(result, allow_nan=False))

    def test_numeric_boundary_inputs_still_return_json_finite_values(self):
        rows = [sample(99, rpm=1e308), sample(99.1, rpm=1e308),
                sample(100, rpm=1e308), sample(101, rpm=1e308)]
        result = analysis.analyze_event(event(), rows, [])
        self.assertEqual(result["before_stats"]["rpm"]["median"], 1e308)
        json.dumps(result, allow_nan=False)
        invalid_time = analysis.analyze_event(event(1e308), rows, [])
        self.assertEqual(invalid_time["status"], "no_acquisition_time")

    def test_fuel_system_status_codes_are_not_averaged_into_a_fictitious_state(self):
        rows = [sample(99, fuel_system_status=1), sample(99.5, fuel_system_status=2),
                sample(100, fuel_system_status=4)]
        result = analysis.analyze_event(event(), rows, [])
        self.assertEqual(result["nearest_sample"]["metrics"]["fuel_system_status"], 4)
        self.assertNotIn("fuel_system_status", result["before_stats"])
        self.assertFalse(any(c["metric"] == "fuel_system_status" for c in result["comparison"]))

    def test_positive_estimated_flow_at_zero_rpm_counts_rows_not_units(self):
        rows = [sample(0, rpm=0, torque_fuel_flow_l_h=1, torque_fuel_flow_cc_min=16,
                       torque_fuel_used_trip_l=.4),
                sample(1, rpm=0, torque_fuel_flow_cc_min=20, torque_fuel_used_trip_l=.4),
                sample(2, rpm=800, torque_fuel_flow_l_h=1),
                sample(3, rpm=None, torque_fuel_flow_l_h=1),
                sample(4, rpm=0, torque_fuel_flow_l_h=2, torque_fuel_used_trip_l=.8)]
        rows[-1]["clock_incoherent"] = True
        result = analysis.analyze_session(rows, [], [])
        matches = [o for o in result["observations"] if o["rule"] == "rpm_zero_positive_estimated_flow"]
        self.assertEqual(len(matches), 1)
        self.assertIn("2 amostras", matches[0]["text"])
        self.assertIn("consumo acumulado informado permaneceu igual", matches[0]["text"])
        self.assertIn("não comprova", matches[0]["text"])
        rows[1]["metrics"]["torque_fuel_used_trip_l"] = .5
        changed = analysis.analyze_session(rows, [], [])
        notice = next(o for o in changed["observations"] if o["rule"] == "rpm_zero_positive_estimated_flow")
        self.assertNotIn("consumo acumulado informado permaneceu igual", notice["text"])

    def test_zero_rpm_flow_observation_requires_finite_normalized_positive_flow(self):
        rows = [sample(0, rpm=0), sample(1, rpm=0, torque_fuel_flow_l_h=0),
                sample(2, rpm=0, torque_fuel_flow_l_h=float("nan")),
                sample(3, rpm=0, torque_fuel_flow_cc_min=-1),
                sample(4, rpm=0, torque_fuel_flow_l_h=2)]
        rows[0]["values"] = {"kff125d": 1000}
        rows[-1]["alias_conflicts"] = ["kff125d"]
        result = analysis.analyze_session(rows, [], [])
        self.assertFalse(any(o["rule"] == "rpm_zero_positive_estimated_flow" for o in result["observations"]))

    def test_stft_event_observation_only_when_qualified_interval_contains_notice(self):
        rows = [sample(t, stft_b1=0, engine_load=t) for t in range(90, 111)]
        result = analysis.analyze_event(event(), rows, [], session_latest_acquired=220)
        matches = [o for o in result["observations"] if o["rule"] == "stft_zero_contains_event"]
        self.assertEqual(len(matches), 1)
        self.assertIn("21 amostras", matches[0]["text"])
        self.assertIn("10,000 s", matches[0]["text"])
        self.assertIn("primeiro registro disponível", matches[0]["text"])
        outside = analysis.analyze_event(event(120), rows, [])
        self.assertFalse(any(o["rule"] == "stft_zero_contains_event" for o in outside["observations"]))
        rows[10]["metrics"]["stft_b1"] = None
        interrupted = analysis.analyze_event(event(), rows, [])
        self.assertFalse(any(o["rule"] == "stft_zero_contains_event" for o in interrupted["observations"]))


if __name__ == "__main__":
    unittest.main()
