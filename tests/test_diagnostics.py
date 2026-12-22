import importlib.util
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch


MODULE_PATH = Path(__file__).resolve().parents[1] / "diagnostics.py"
spec = importlib.util.spec_from_file_location("diagnostics", MODULE_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
DiagnosticStore = module.DiagnosticStore


class DiagnosticStoreTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = DiagnosticStore(Path(self.directory.name))

    def ingest(self, extra=(), second=0):
        pairs = [("id", "private-device"), ("session", "1796571600000"),
                 ("time", str(1796571600000 + second * 1000))] + list(extra)
        return self.store.ingest(pairs, 1796571601 + second)

    def test_raw_duplicates_unknown_blanks_transport_are_durable(self):
        pairs = [("id", "private"), ("session", "session"), ("kc", "0"),
                 ("kc", "0"), ("unknown", ""), ("token", "SECRET"), ("K0C", "0.0")]
        transport = {"query_base64": "a2M9MA==", "body_base64": "", "content_type": "example"}
        response = self.store.ingest(pairs, 1796571601, transport=transport)
        with sqlite3.connect(self.store.path) as connection:
            row = connection.execute("SELECT raw_pairs_json,transport_json FROM diagnostic_requests").fetchone()
        self.assertEqual(json.loads(row[0]), [list(pair) for pair in pairs])
        self.assertEqual(json.loads(row[1]), transport)
        self.assertTrue(response["persisted"])
        row = self.store.samples(response["session_id"])["items"][0]
        self.assertEqual(row["metrics"]["rpm"], 0)
        self.assertEqual(row["alias_conflicts"], [])
        self.assertNotIn("SECRET", json.dumps(row))

    def test_metadata_only_and_event_only_do_not_create_samples(self):
        first = self.ingest([("userFullName0c", "Engine RPM"), ("defaultUnit0c", "rpm")])
        self.assertFalse(first["has_samples"])
        event = self.ingest([("notice", "P0304 user@example.com token=SECRET"), ("noticeClass", "alarm")], 1)
        self.assertFalse(event["has_samples"])
        self.assertEqual(self.store.status()["sample_count"], 0)
        public = self.store.events(first["session_id"])["items"]
        self.assertEqual(public[0]["reported_codes"], ["P0304"])
        self.assertFalse(public[0]["ecu_dtc_confirmed"])
        self.assertNotIn("SECRET", json.dumps(public))
        self.assertNotIn("user@example.com", json.dumps(public))
        status = self.store.status()
        self.assertEqual(status["metadata_packet_count"], 1)
        self.assertEqual(status["metadata_entry_count"], 2)
        self.ingest([("noticeClass", "another event")], 2)
        last = self.store.events(first["session_id"], limit=1, order="desc")
        self.assertEqual(last["items"][0]["id"], 2)
        self.assertTrue(last["has_more"])
        self.assertIsNone(last["next_after"])

    def test_storage_failure_rolls_back_and_does_not_ack(self):
        with sqlite3.connect(self.store.path) as connection:
            connection.execute("""CREATE TRIGGER reject_sample BEFORE INSERT ON diagnostic_samples
                                  BEGIN SELECT RAISE(ABORT,'simulated persistence failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.ingest([("kc", "800")])
        self.assertEqual(self.store.status()["request_count"], 0)
        with sqlite3.connect(self.store.path) as connection:
            self.assertEqual(connection.execute("SELECT count(*) FROM diagnostic_requests").fetchone()[0], 0)
            self.assertEqual(connection.execute("SELECT count(*) FROM diagnostic_sessions").fetchone()[0], 0)

    def test_alias_conflict_and_pid_010c_is_not_rpm(self):
        response = self.ingest([("kc", "800"), ("k0c", "900"), ("k010c", "1200")])
        sample = self.store.samples(response["session_id"])["items"][0]
        self.assertIsNone(sample["values"]["kc"])
        self.assertEqual(sample["alias_conflicts"], ["kc"])
        self.assertNotIn("k10c", sample["values"])
        fields = {row["pid"]: row for row in self.store.fields(response["session_id"])["items"]}
        self.assertEqual(fields["kc"]["alias_conflict_count"], 1)
        self.assertIn("k10c", fields)
        self.assertIsNone(fields["k10c"]["max"])

    def test_invalid_numbers_preserve_zero_and_coverage(self):
        session = None
        for i, value in enumerate(("0", "", "NaN", "Infinity", "-Infinity", "-", "2")):
            session = self.ingest([("kc", value)], i)["session_id"]
        fields = self.store.fields(session)["items"][0]
        self.assertEqual(fields["numeric_count"], 2)
        self.assertEqual(fields["zero_count"], 1)
        self.assertEqual(fields["invalid_count"], 5)
        self.assertEqual(fields["min"], 0)
        self.assertEqual(fields["max"], 2)
        json.dumps(self.store.samples(session), allow_nan=False)

    def test_restart_persistence_and_complete_pagination_beyond_500(self):
        session = None
        for i in range(605):
            session = self.ingest([("kc", str(i))], i)["session_id"]
        reopened = DiagnosticStore(Path(self.directory.name))
        self.assertEqual(reopened.status()["sample_count"], 605)
        cursor, rows = 0, []
        while True:
            page = reopened.samples(session, after=cursor, limit=200)
            rows.extend(page["items"])
            if not page["has_more"]:
                break
            cursor = page["next_after"]
        self.assertEqual(len(rows), 605)
        self.assertEqual(len({row["id"] for row in rows}), 605)
        self.assertEqual(rows[0]["metrics"]["rpm"], 0)
        self.assertEqual(rows[-1]["metrics"]["rpm"], 604)
        self.assertEqual(reopened.samples(session, limit=2, order="desc")["items"][0]["metrics"]["rpm"], 604)

    def test_public_privacy_including_arbitrary_metadata_and_unknown_pids(self):
        response = self.ingest([("kc", "0"), ("eml", "private@example.com"),
                               ("token", "VERY_SECRET"), ("kff1005", "-38.123456"),
                               ("kff1006", "-3.123456"), ("kff1001", "99"), ("kff1007", "270"),
                               ("profileName", "PRIVATE_PROFILE"), ("kabcdef", "123456789012"),
                               ("userFullNameabcdef", "private@example.com VERY_SECRET"),
                               ("defaultUnitabcdef", "PRIVATE_PROFILE"),
                               ("userFullName0c", "private@example.com")])
        sid = response["session_id"]
        public = json.dumps([self.store.status(), self.store.sessions(), self.store.fields(sid),
                             self.store.samples(sid), self.store.events(sid)])
        for secret in ("private-device", "private@example.com", "VERY_SECRET", "PRIVATE_PROFILE",
                       "-38.123456", "-3.123456", "123456789012", "kff1001", "kff1007"):
            self.assertNotIn(secret, public)

    def test_metadata_interpretation_and_conflict_fail_closed(self):
        response = self.ingest([("k14", "7.8125"), ("defaultUnit14", "%"),
                               ("userFullName14", "Fuel trim Bank 1 Sensor 1"),
                               ("kb", "100"), ("userUnit0b", "psi"),
                               ("k44", "1"), ("kff124d", "14.7"), ("k10", "3")])
        sid = response["session_id"]
        metrics = self.store.samples(sid)["items"][0]["metrics"]
        self.assertEqual(metrics["fuel_trim_b1s1"], 7.8125)
        self.assertNotIn("o2_b1s1_voltage", metrics)
        self.assertNotIn("map_kpa", metrics)
        self.assertEqual(metrics["equivalence_ratio"], 1)
        self.assertEqual(metrics["afr_commanded"], 14.7)
        self.assertEqual(metrics["maf_gs"], 3)
        self.ingest([("defaultUnit0b", "kPa")], 1)
        self.assertEqual(self.store.samples(sid)["items"][0]["metrics"]["map_kpa"], 100)
        self.ingest([("defaultUnit14", "V")], 2)
        fields = {row["pid"]: row for row in self.store.fields(sid)["items"]}
        self.assertEqual(fields["k14"]["metadata_conflict_count"], 1)
        self.assertFalse(fields["k14"]["semantic_valid"])
        self.assertNotIn("fuel_trim_b1s1", self.store.samples(sid)["items"][0]["metrics"])

    def test_new_obd_counters_and_throttle_b_reproject_history(self):
        sid = self.ingest([("kc", "800"), ("k21", "0"), ("k31", "11"), ("k47", "14.901960784313726"), ("kff1010", "123456")])["session_id"]
        self.ingest([("kc", "800")], 1)
        samples = self.store.samples(sid)["items"]
        first = samples[0]["metrics"]
        self.assertEqual(first["distance_mil_on_km"], 0)
        self.assertEqual(first["distance_since_dtc_clear_km"], 11)
        self.assertAlmostEqual(first["throttle_absolute_b"], 14.901960784313726)
        self.assertNotIn("distance_mil_on_km", samples[1]["metrics"])
        self.assertNotIn("kff1010", samples[0]["values"])
        self.ingest([("defaultUnit21", "km"), ("defaultUnit31", "km"), ("defaultUnit47", "%")], 2)
        fields = {row["pid"]: row for row in self.store.fields(sid)["items"]}
        self.assertEqual(fields["k21"]["unit"], "km")
        self.assertEqual(fields["k21"]["zero_count"], 1)
        self.assertEqual(fields["k31"]["numeric_count"], 1)
        self.assertTrue(fields["k47"]["semantic_valid"])
        self.ingest([("defaultUnit47", "V")], 3)
        self.assertNotIn("throttle_absolute_b", self.store.samples(sid)["items"][0]["metrics"])
        self.assertFalse({row["pid"]: row for row in self.store.fields(sid)["items"]}["k47"]["semantic_valid"])

    def test_clocks_missing_session_and_empty_store(self):
        self.assertEqual(self.store.status()["state"], "waiting")
        response = self.store.ingest([("time", "1796571600000"), ("kc", "0")], 1796500000)
        sample = self.store.samples(response["session_id"])["items"][0]
        self.assertEqual(sample["acquired_at"], 1796571600)
        self.assertEqual(sample["received_at"], 1796500000)
        self.assertTrue(sample["clock_incoherent"])
        self.assertTrue(self.store.sessions()["items"][0]["missing_session"])
        self.assertTrue(self.store.sessions()["items"][0]["missing_id"])
        response = self.ingest([("kc", "0"), ("time", "bad")])
        sample = self.store.samples(response["session_id"])["items"][0]
        self.assertIsNone(sample["acquired_at"])
        self.assertEqual(sample["acquisition_state"], "conflicting")

    def test_torque_extended_signals_use_distinct_confirmed_semantics(self):
        response = self.ingest([
            ("kff1214", "0.45"), ("kff1215", "0.46"), ("defaultUnitff1214", "V"),
            ("userShortNameff1214", "O2 1x1"), ("kff1238", "12.2"), ("k42", "12.5"),
            ("kff1240", "1.01"), ("kff1249", "14.8")])
        metrics = self.store.samples(response["session_id"])["items"][0]["metrics"]
        self.assertEqual(metrics["o2_b1s1_voltage"], 0.45)
        self.assertNotIn("o2_b1s2_voltage", metrics)
        self.assertEqual(metrics["adapter_voltage"], 12.2)
        self.assertEqual(metrics["battery_voltage"], 12.5)
        self.assertEqual(metrics["equivalence_ratio_measured_b1s1"], 1.01)
        self.assertEqual(metrics["afr_measured_b1s1"], 14.8)
        with sqlite3.connect(self.store.path) as connection:
            self.assertEqual(connection.execute(
                "SELECT count(*) FROM diagnostic_metadata WHERE kind='usershortname'").fetchone()[0], 1)

    def test_observed_additional_signals_use_default_units_and_explicit_sources(self):
        # Parameter names/units match the received catalog; values here are
        # synthetic fixtures, not measurements from the user's vehicle.
        fixtures = [
            ("ff1202", "psi", -11.9, "torque_boost_vacuum_psi", "psi", "torque_reported"),
            ("ff1203", "kpl", 0, "torque_economy_instant_km_l", "km/L", "torque_calculated"),
            ("ff125a", "cc/min", 13.5, "torque_fuel_flow_cc_min", "cc/min", "torque_calculated"),
            ("ff125d", "l/hr", 0.81, "torque_fuel_flow_l_h", "L/h", "torque_calculated"),
            ("ff126b", "%", 45, "torque_fuel_remaining_calculated_pct", "%", "torque_calculated"),
            ("ff1271", "l", 0.2, "torque_fuel_used_trip_l", "L", "torque_calculated"),
            ("ff5202", "kpl", 7.4, "torque_economy_long_term_km_l", "km/L", "torque_calculated"),
            ("ff1220", "g", -0.1, "phone_acceleration_x_g", "g", "phone_sensor"),
            ("ff1221", "g", 0.2, "phone_acceleration_y_g", "g", "phone_sensor"),
            ("ff1222", "g", 1, "phone_acceleration_z_g", "g", "phone_sensor"),
            ("ff1223", "g", 1.02, "phone_acceleration_total_g", "g", "phone_sensor"),
            ("ff1239", "m", 6, "phone_gps_accuracy_m", "m", "phone_gnss"),
            ("ff1226", "hp", 20, "torque_wheel_power_hp", "hp", "torque_calculated"),
            ("ff1273", "kW", 14.914, "torque_wheel_power_kw", "kW", "torque_calculated"),
        ]
        pairs = []
        for pid, raw_unit, value, _, _, _ in fixtures:
            pairs.extend([("k" + pid, str(value)), ("defaultUnit" + pid, raw_unit)])
        # Display preference must not reinterpret the transmitted flow or boost.
        pairs.extend([("userUnitff125d", "gal/hr"), ("userUnitff1202", "kPa")])
        sid = self.ingest(pairs)["session_id"]
        sample = self.store.samples(sid)["items"][0]
        fields = {row["pid"]: row for row in self.store.fields(sid)["items"]}
        for pid, _, value, metric, unit, source in fixtures:
            with self.subTest(pid=pid):
                self.assertEqual(sample["values"]["k" + pid], value)
                self.assertEqual(sample["metrics"][metric], value)
                self.assertEqual(fields["k" + pid]["unit"], unit)
                self.assertEqual(fields["k" + pid]["source"], source)
                self.assertTrue(fields["k" + pid]["source_label"])
                self.assertTrue(fields["k" + pid]["semantic_valid"])
        self.assertNotIn("map_kpa", sample["metrics"])
        self.assertNotIn("maf_gs", sample["metrics"])
        self.assertNotIn("rpm", sample["metrics"])
        self.assertEqual(self.store.status()["sample_count"], 1)

    def test_additional_signal_projection_recovers_existing_rows_without_migration(self):
        old_catalog = {pid: value for pid, value in module._KNOWN.items()
                       if pid not in module._SIGNAL_SOURCES}
        with patch.dict(module._KNOWN, old_catalog, clear=True):
            response = self.ingest([("kff125d", "0.81"), ("defaultUnitff125d", "l/hr"),
                                    ("kff126b", "45"), ("defaultUnitff126b", "%")])
            sid = response["session_id"]
            self.assertEqual(self.store.samples(sid)["items"][0]["values"], {})
        with sqlite3.connect(self.store.path) as connection:
            before_requests = connection.execute("SELECT * FROM diagnostic_requests").fetchall()
            before_values = connection.execute("SELECT * FROM diagnostic_pid_values").fetchall()
            before_version = connection.execute("PRAGMA user_version").fetchone()[0]
        reopened = DiagnosticStore(Path(self.directory.name))
        sample = reopened.samples(sid)["items"][0]
        self.assertEqual(sample["metrics"]["torque_fuel_flow_l_h"], 0.81)
        self.assertEqual(sample["metrics"]["torque_fuel_remaining_calculated_pct"], 45)
        self.assertEqual(reopened.status()["sample_count"], 1)
        self.assertEqual(sample["request_id"], response["request_id"])
        with sqlite3.connect(reopened.path) as connection:
            self.assertEqual(connection.execute("SELECT * FROM diagnostic_requests").fetchall(), before_requests)
            self.assertEqual(connection.execute("SELECT * FROM diagnostic_pid_values").fetchall(), before_values)
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], before_version)

    def test_additional_signal_requires_compatible_default_unit(self):
        sid = self.ingest([("kff125d", "0.81"), ("userUnitff125d", "l/hr")])["session_id"]
        sample = self.store.samples(sid)["items"][0]
        self.assertEqual(sample["values"]["kff125d"], 0.81)
        self.assertNotIn("torque_fuel_flow_l_h", sample["metrics"])
        self.ingest([("defaultUnitff125d", "l/hr")], 1)
        self.assertEqual(self.store.samples(sid)["items"][0]["metrics"]["torque_fuel_flow_l_h"], 0.81)
        self.assertEqual(self.store.status()["sample_count"], 1)
        wrong = self.store.ingest([("id", "test"), ("session", "wrong-unit"),
                                   ("kff125d", "0.81"), ("defaultUnitff125d", "kPa"),
                                   ("userUnitff125d", "l/hr")], 1796571601)
        fields = self.store.fields(wrong["session_id"])["items"][0]
        self.assertFalse(fields["semantic_valid"])
        self.assertNotIn("torque_fuel_flow_l_h", self.store.samples(wrong["session_id"])["items"][0]["metrics"])

    def test_additional_signal_invalid_values_remain_null_not_zero(self):
        sid = self.ingest([("defaultUnitff125d", "l/hr")])["session_id"]
        for i, value in enumerate(("0", "", "NaN", "Infinity", "-Infinity", "-", "0.81"), 1):
            self.ingest([("kff125d", value)], i)
        rows = self.store.samples(sid)["items"]
        self.assertEqual([r["metrics"]["torque_fuel_flow_l_h"] for r in rows],
                         [0, None, None, None, None, None, 0.81])
        field = self.store.fields(sid)["items"][0]
        self.assertEqual(field["numeric_count"], 2)
        self.assertEqual(field["zero_count"], 1)
        self.assertEqual(field["invalid_count"], 5)
        json.dumps(rows, allow_nan=False)

    def test_additional_signals_keep_coordinates_unknowns_and_profile_private(self):
        sid = self.ingest([
            ("kff1239", "6"), ("defaultUnitff1239", "m"),
            ("kff126b", "45"), ("defaultUnitff126b", "%"),
            ("userFullNameff126b", "PROFILE_SECRET private@example.com"),
            ("profileName", "PROFILE_SECRET"), ("profileFuelType", "FUEL_SECRET"),
            ("kff1005", "-38.123456"), ("kff1006", "-3.123456"),
            ("kff1001", "99"), ("kff1007", "270"),
            ("kabcdef", "123456789012"), ("defaultUnitabcdef", "l/hr"),
            ("userFullNameabcdef", "PROFILE_SECRET")])["session_id"]
        sample = self.store.samples(sid)["items"][0]
        self.assertEqual(set(sample["values"]), {"kff1239", "kff126b"})
        self.assertEqual(sample["metrics"]["phone_gps_accuracy_m"], 6)
        self.assertEqual(sample["metrics"]["torque_fuel_remaining_calculated_pct"], 45)
        public = json.dumps([self.store.fields(sid), self.store.samples(sid), self.store.sessions()])
        for secret in ("PROFILE_SECRET", "FUEL_SECRET", "private@example.com", "-38.123456",
                       "-3.123456", "123456789012", "kff1001", "kff1007"):
            self.assertNotIn(secret, public)

    def test_pending_notice_compact_spaced_multiple_codes_and_private_text(self):
        raw = ("Encontrado código de avarias pendente.  P  0  3  0  4 . "
               "Cylinder 4 Misfire Detected; P0301; p\t0\t3\t0\t4; "
               "private@example.com token=VERY_SECRET")
        response = self.ingest([
            ("notice", raw),
            ("noticeClass", "org.prowl.torque.map.notices.PendingFaultLogNotice")])
        event = self.store.events(response["session_id"])["items"][0]
        self.assertEqual(event["reported_codes"], ["P0301", "P0304"])
        self.assertEqual(event["kind"], "torque_reported_pending_dtc")
        self.assertEqual(event["notice_class"], "pending_fault_log")
        self.assertEqual(event["message"], "Torque informou códigos pendentes P0301, P0304")
        self.assertFalse(event["ecu_dtc_confirmed"])
        self.assertEqual(event["source"], "Torque notice/alarm")
        self.assertNotIn("VERY_SECRET", json.dumps(event))
        self.assertNotIn("private@example.com", json.dumps(event))
        self.assertNotIn("Cylinder 4", json.dumps(event))

    def test_real_spaced_pending_notice_is_recovered_without_mutating_old_rows(self):
        response = self.ingest([
            ("notice", "Encontrado código de avarias pendente.  P  0  3  0  4 . Cylinder 4 Misfire Detected"),
            ("noticeClass", "org.prowl.torque.map.notices.PendingFaultLogNotice")])
        with sqlite3.connect(self.store.path) as connection:
            connection.execute("UPDATE diagnostic_events SET reported_codes_json='[]'")
            before = connection.execute("SELECT raw_pairs_json FROM diagnostic_requests WHERE id=?", (response["request_id"],)).fetchone()[0]
        event = self.store.events(response["session_id"])["items"][0]
        self.assertEqual(event["reported_codes"], ["P0304"])
        self.assertEqual(event["message"], "Torque informou código pendente P0304")
        with sqlite3.connect(self.store.path) as connection:
            after = connection.execute("SELECT raw_pairs_json FROM diagnostic_requests WHERE id=?", (response["request_id"],)).fetchone()[0]
            cached = connection.execute("SELECT reported_codes_json FROM diagnostic_events").fetchone()[0]
        self.assertEqual(before, after)
        self.assertEqual(cached, "[]")

    def test_partial_invalid_and_unrelated_numbers_do_not_become_dtc(self):
        invalid = ["0 3 0 4", "P 0 3 0", "P 4 3 0 4", "X 0 3 0 4", "AP0304",
                   "P03040", "P 0 3 0 4 5", "P alpha 0 3 0 4", "P\n0\n3\n0\n4"]
        for i, text in enumerate(invalid):
            response = self.ingest([("notice", text)], i)
        events = self.store.events(response["session_id"])["items"]
        self.assertEqual(len(events), len(invalid))
        for event in events:
            self.assertEqual(event["reported_codes"], [], event)

    def test_temperature_notice_translation_and_unknown_class_privacy(self):
        response = self.ingest([
            ("notice", "Temperature ready; private@example.com"),
            ("noticeClass", "org.prowl.torque.map.notices.OperatingTemperatureNotice")])
        event = self.store.events(response["session_id"])["items"][0]
        self.assertEqual(event["kind"], "torque_reported_operating_temperature")
        self.assertEqual(event["notice_class"], "operating_temperature")
        self.assertEqual(event["message"], "Torque informou temperatura operacional atingida")
        self.assertFalse(event["ecu_dtc_confirmed"])
        self.ingest([("notice", "P0304"), ("noticeClass", "secret.private@example.com")], 1)
        event = self.store.events(response["session_id"], order="desc", limit=1)["items"][0]
        self.assertEqual(event["kind"], "torque_reported_event")
        self.assertEqual(event["notice_class"], "unknown")
        self.assertNotIn("private@example.com", json.dumps(event))


if __name__ == "__main__":
    unittest.main()
