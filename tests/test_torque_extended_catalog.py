"""Synthetic public-behavior checks for the reviewed additional Torque PIDs."""

import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

from diagnostics import DiagnosticStore


class ExtendedTorqueCatalogTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = DiagnosticStore(Path(self.directory.name))
        self.start = 1_800_000_000

    def ingest(self, extra=(), second=0, session="synthetic-extended"):
        pairs = [("id", "synthetic-private-device"), ("session", session),
                 ("time", str((self.start + second) * 1000))]
        pairs.extend((key, str(value)) for key, value in extra)
        return self.store.ingest(pairs, self.start + second + 1)["session_id"]

    def fields(self, sid):
        return {field["pid"]: field for field in self.store.fields(sid)["items"]}

    def test_reviewed_non_location_fields_have_distinct_metrics_and_sources(self):
        # These are synthetic values. Expected units and identities come from
        # the reviewed producer definitions, not from the module under test.
        fixtures = [
            ("ff1204", "km", 1.25, "torque_trip_distance_km", "km", "torque_calculated"),
            ("ff1206", "kpl", 8.5, "torque_economy_trip_km_l", "km/L", "torque_calculated"),
            ("ff1208", "l/100km", 11.76, "torque_consumption_trip_l_100km", "L/100 km", "torque_calculated"),
            ("ff120c", "km", 25.0, "torque_profile_distance_km", "km", "torque_calculated"),
            ("ff1237", "km/h", -2.0, "torque_gps_obd_speed_difference_kmh", "km/h", "torque_calculated"),
            ("ff1258", "g/km", 150.0, "torque_co2_average_g_km", "g/km", "torque_calculated"),
            ("ff125c", "cost", 2.0, "torque_trip_fuel_cost", "cost", "torque_calculated"),
            ("ff1266", "s", 120.0, "torque_trip_time_seconds", "s", "torque_calculated"),
            ("ff1267", "s", 20.0, "torque_trip_stopped_seconds", "s", "torque_calculated"),
            ("ff1268", "s", 100.0, "torque_trip_moving_seconds", "s", "torque_calculated"),
            ("ff1269", "%", 22.0, "torque_volumetric_efficiency_pct", "%", "torque_calculated"),
            ("ff126a", "km", 250.0, "torque_range_estimated_km", "km", "torque_calculated"),
            ("ff1272", "km/h", 22.5, "torque_trip_average_speed_kmh", "km/h", "torque_calculated"),
            ("ff1296", "%", 35.0, "torque_city_driving_pct", "%", "torque_calculated"),
            ("ff1297", "%", 55.0, "torque_highway_driving_pct", "%", "torque_calculated"),
            ("ff1298", "%", 10.0, "torque_idle_driving_pct", "%", "torque_calculated"),
            ("ff129a", "%", 61.0, "phone_battery_pct", "%", "phone_status"),
            ("ff5203", "l/100km", 12.0, "torque_consumption_long_term_l_100km", "L/100 km", "torque_calculated"),
        ]
        pairs = []
        for pid, raw_unit, value, _, _, _ in fixtures:
            pairs.extend([("k" + pid, value), ("defaultUnit" + pid, raw_unit)])
        sid = self.ingest(pairs)
        sample = self.store.samples(sid)["items"][0]
        fields = self.fields(sid)
        for pid, _, value, metric, unit, source in fixtures:
            with self.subTest(pid=pid):
                self.assertEqual(sample["values"]["k" + pid], value)
                self.assertEqual(sample["metrics"][metric], value)
                self.assertEqual(fields["k" + pid]["unit"], unit)
                self.assertEqual(fields["k" + pid]["source"], source)
                self.assertTrue(fields["k" + pid]["semantic_valid"])
                self.assertTrue(fields["k" + pid]["source_label"])
        self.assertNotIn("engine_runtime_seconds", sample["metrics"])
        self.assertNotIn("battery_voltage", sample["metrics"])
        self.assertNotIn("map_kpa", sample["metrics"])
        self.assertNotIn("maf_gs", sample["metrics"])
        self.assertNotEqual(sample["metrics"]["torque_trip_distance_km"],
                            sample["metrics"]["torque_profile_distance_km"])
        self.assertEqual(fields["kff125c"]["unit_status"], "currency_unspecified")
        self.assertIn("Moeda", fields["kff125c"]["interpretation_note"])

    def test_mpg_is_preserved_without_guessing_gallon_or_converting_to_kpl(self):
        sid = self.ingest([
            ("kff1201", 28.25), ("defaultUnitff1201", "mpg"), ("userUnitff1201", "kpl"),
            ("kff1205", 24.5), ("defaultUnitff1205", "mpg"),
            ("kff5201", 25.0), ("defaultUnitff5201", "mpg"),
        ])
        sample = self.store.samples(sid)["items"][0]
        fields = self.fields(sid)
        for pid, metric, value in [
            ("kff1201", "torque_economy_instant_mpg", 28.25),
            ("kff1205", "torque_economy_trip_mpg", 24.5),
            ("kff5201", "torque_economy_long_term_mpg", 25.0),
        ]:
            self.assertEqual(sample["metrics"][metric], value)
            self.assertEqual(fields[pid]["unit"], "mpg")
            self.assertEqual(fields[pid]["unit_status"], "gallon_unspecified")
            self.assertIn("galão", fields[pid]["interpretation_note"])
        self.assertNotIn("torque_economy_instant_km_l", sample["metrics"])

    def test_user_units_cannot_replace_missing_or_contradictory_default_units(self):
        sid = self.ingest([("kff1206", 8.5), ("userUnitff1206", "kpl")])
        self.assertNotIn("torque_economy_trip_km_l", self.store.samples(sid)["items"][0]["metrics"])
        self.assertFalse(self.fields(sid)["kff1206"]["semantic_valid"])
        self.ingest([("defaultUnitff1206", "kpl")], 1)
        self.assertEqual(self.store.samples(sid)["items"][0]["metrics"]["torque_economy_trip_km_l"], 8.5)
        self.ingest([("defaultUnitff1206", "mpg")], 2)
        self.assertNotIn("torque_economy_trip_km_l", self.store.samples(sid)["items"][0]["metrics"])
        self.assertFalse(self.fields(sid)["kff1206"]["semantic_valid"])

    def test_unresolved_cost_units_keep_raw_values_private_and_no_normalized_metric(self):
        sid = self.ingest([
            ("kff126d", 12345.67891), ("defaultUnitff126d", "R$/km"),
            ("kff126e", 98765.43219), ("defaultUnitff126e", "R$/km"),
        ])
        sample = self.store.samples(sid)["items"][0]
        fields = self.fields(sid)
        for pid in ("kff126d", "kff126e"):
            self.assertNotIn(pid, sample["values"])
            self.assertIsNone(fields[pid]["metric"])
            self.assertIsNone(fields[pid]["unit"])
            self.assertFalse(fields[pid]["semantic_valid"])
            self.assertFalse(fields[pid]["values_available"])
            self.assertEqual(fields[pid]["unit_status"], "unit_ambiguous")
            self.assertEqual(fields[pid]["numeric_count"], 1)
            self.assertIsNone(fields[pid]["min"])
            self.assertIsNone(fields[pid]["max"])
            self.assertTrue(fields[pid]["interpretation_note"])
        public = json.dumps([fields, sample, self.store.analysis(sid)])
        self.assertNotIn("12345.67891", public)
        self.assertNotIn("98765.43219", public)

    def test_custom_pid_uses_local_definition_and_does_not_reapply_byte_equation(self):
        sid = self.ingest([
            ("k114", 0.675), ("defaultUnit114", "V"),
            ("userFullName114", "PIDEditor_TESTPID"),
            ("userShortName114", "O2 Bank 1 Sensor 1"),
            ("kff1214", 0.45), ("defaultUnitff1214", "V"),
        ])
        sample = self.store.samples(sid)["items"][0]
        self.assertEqual(sample["metrics"]["custom_o2_b1s1_voltage"], 0.675)
        self.assertEqual(sample["metrics"]["o2_b1s1_voltage"], 0.45)
        field = self.fields(sid)["k114"]
        self.assertEqual(field["source"], "custom_pid")
        self.assertIn("local", field["name"])
        self.assertIn("Definição local", field["interpretation_note"])

    def test_custom_pid_number_is_insufficient_and_a_new_definition_is_not_reused(self):
        sid = self.ingest([("k114", 24680.13579), ("defaultUnit114", "V")])
        self.assertNotIn("k114", self.store.samples(sid)["items"][0]["values"])
        self.assertFalse(self.fields(sid)["k114"]["semantic_valid"])
        self.assertNotIn("O2", self.fields(sid)["k114"]["name"])
        self.assertIn("não validada", self.fields(sid)["k114"]["interpretation_note"])
        self.ingest([("userFullName114", "PIDEditor_TESTPID"),
                     ("userShortName114", "O2 Bank 1 Sensor 1")], 1)
        self.assertTrue(self.fields(sid)["k114"]["semantic_valid"])
        other = self.ingest([
            ("k114", 24680.13579), ("defaultUnit114", "V"),
            ("userFullName114", "Different custom signal PRIVATE_METADATA"),
            ("userShortName114", "Unrelated measurement"),
        ], session="another-synthetic-profile")
        field = self.fields(other)["k114"]
        sample = self.store.samples(other)["items"][0]
        self.assertFalse(field["semantic_valid"])
        self.assertFalse(field["values_available"])
        self.assertNotIn("O2", field["name"])
        self.assertIn("não validada", field["interpretation_note"])
        self.assertNotIn("k114", sample["values"])
        public = json.dumps([field, sample, self.store.analysis(other)])
        self.assertNotIn("24680.13579", public)
        self.assertNotIn("PRIVATE_METADATA", public)
        self.ingest([("userFullName114", "Another definition")], 2)
        conflicted = self.fields(sid)["k114"]
        self.assertFalse(conflicted["semantic_valid"])
        self.assertNotIn("O2", conflicted["name"])
        self.assertIn("não validada", conflicted["interpretation_note"])

    def test_new_fields_preserve_zero_invalid_absent_and_quality_counts(self):
        sid = self.ingest([("defaultUnitff1269", "%")])
        for second, value in enumerate(("0", "", "NaN", "Infinity", "-Infinity", "22"), 1):
            self.ingest([("kff1269", value)], second)
        self.ingest([("kc", 800)], 7)
        samples = self.store.samples(sid)["items"]
        self.assertEqual([sample["metrics"]["torque_volumetric_efficiency_pct"] for sample in samples[:6]],
                         [0, None, None, None, None, 22])
        self.assertNotIn("torque_volumetric_efficiency_pct", samples[6]["metrics"])
        field = self.fields(sid)["kff1269"]
        self.assertEqual(field["numeric_count"], 2)
        self.assertEqual(field["zero_count"], 1)
        self.assertEqual(field["invalid_count"], 4)
        self.assertEqual(field["missing_count"], 1)
        json.dumps(samples, allow_nan=False)

    def test_reinterpretation_does_not_rewrite_existing_samples_or_requests(self):
        sid = self.ingest([("kff1208", 11.5), ("defaultUnitff1208", "l/100km")])
        with sqlite3.connect(self.store.path) as connection:
            before = {table: connection.execute("SELECT * FROM " + table).fetchall()
                      for table in ("diagnostic_requests", "diagnostic_samples", "diagnostic_pid_values")}
        self.assertEqual(self.store.samples(sid)["items"][0]["metrics"]["torque_consumption_trip_l_100km"], 11.5)
        self.fields(sid)
        self.store.analysis(sid)
        with sqlite3.connect(self.store.path) as connection:
            after = {table: connection.execute("SELECT * FROM " + table).fetchall() for table in before}
        self.assertEqual(before, after)

    def test_locations_and_ambiguous_values_are_private_through_public_endpoints(self):
        sid = self.ingest([
            ("kc", 800), ("kff129a", 61), ("defaultUnitff129a", "%"),
            ("kff1010", 13579.24681), ("defaultUnitff1010", "m"),
            ("kff123b", 246.813579), ("defaultUnitff123b", "°"),
            ("kff126d", 12345.67891), ("defaultUnitff126d", "R$/km"),
            ("kff126e", 98765.43219), ("defaultUnitff126e", "R$/km"),
        ])
        self.assertEqual(self.store.fields(sid)["private_location_pid_count"], 2)
        with mock.patch.dict(os.environ, {
            "CAR_COLLECTOR_DATA_DIR": self.directory.name,
            "CAR_DATA_DIR": self.directory.name,
            "CAR_DB_DSN": "", "GOOGLE_MAPS_API_KEY": "",
        }):
            spec = importlib.util.spec_from_file_location(
                "_collector_extended_test", Path(__file__).resolve().parents[1] / "car_collector.py")
            backend = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(backend)
            with TestClient(backend.app, raise_server_exceptions=False) as client:
                routes = [
                    "/api/diagnostics/fields?session_id=" + sid,
                    "/api/diagnostics/sessions/" + sid + "/samples",
                    "/api/diagnostics/sessions/" + sid + "/export",
                    "/api/diagnostics/sessions/" + sid + "/analysis",
                ]
                for route in routes:
                    with self.subTest(route=route):
                        response = client.get(route)
                        self.assertEqual(response.status_code, 200, response.text)
                        for secret in ("kff1010", "kff123b", "13579.24681", "246.813579",
                                       "12345.67891", "98765.43219"):
                            self.assertNotIn(secret, response.text)


if __name__ == "__main__":
    unittest.main()
