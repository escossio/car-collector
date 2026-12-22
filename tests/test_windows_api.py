"""Use-window integration against isolated SQLite and the real HTTP app."""

from contextlib import closing
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import diagnostics


class WindowsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = mock.patch.dict(os.environ, {
            "CAR_COLLECTOR_DATA_DIR": self.temp.name, "CAR_DATA_DIR": self.temp.name,
            "CAR_DB_DSN": "", "GOOGLE_MAPS_API_KEY": "",
        })
        env.start()
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location(
            "_collector_windows_test", Path(__file__).resolve().parents[1] / "car_collector.py")
        self.backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.backend)
        self.client = TestClient(self.backend.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.start = 1_800_000_000.0

    def add(self, second, values=(), *, timed=True, received_second=None):
        pairs = [("id", "PRIVATE_WINDOW_DEVICE"), ("session", "same-torque-session")]
        if timed:
            pairs.append(("time", str(round((self.start + second) * 1000))))
        pairs.extend((key, str(value)) for key, value in values)
        result = self.backend.diagnostics.ingest(
            pairs, self.start + (second + 1 if received_second is None else received_second))
        self.sid = result["session_id"]
        return result

    def notice(self, second, code):
        self.add(second, [("notice", "PRIVATE " + code), ("noticeClass", "PendingFaultLogNotice")])
        return self.backend.diagnostics.events(self.sid, order="desc", limit=1)["items"][0]["id"]

    def url(self, suffix="windows", **params):
        from urllib.parse import urlencode
        url = "/api/diagnostics/sessions/" + self.sid + "/" + suffix
        return url + ("?" + urlencode(params) if params else "")

    def two_uses(self):
        self.add(0, [("kc", 0), ("kd", 0)])
        self.add(1, [("kc", 800), ("kd", 0), ("k5", 50)])
        self.add(2, [("kc", 1200), ("kd", 36), ("k5", 51)])
        self.add(3, [("kc", 1400), ("kd", 36), ("k5", 52)])
        first_event = self.notice(2.1, "P0304")
        for second in (4, 7, 10):
            self.add(second, [("kc", 0), ("kd", 0), ("k5", 53)])
        self.add(20, [("kc", 900), ("kd", 0), ("k5", 80)])
        self.add(21, [("kc", 950), ("kd", 0), ("k5", 81)])
        second_event = self.notice(20.1, "P0301")
        self.add(22, [("kc", 950), ("kd", 0), ("k5", 82)])
        return first_event, second_event

    def test_two_uses_in_same_torque_session_are_separate_and_correlations_cannot_cross(self):
        first_event, second_event = self.two_uses()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["schema_version"], "car-collector-windows-v1")
        self.assertEqual(len(payload["items"]), 2)
        first, second = payload["items"]
        self.assertEqual(first["engine_started_at"], self.start + 1)
        self.assertEqual(first["engine_stopped_at"], self.start + 4)
        self.assertEqual(second["engine_started_at"], self.start + 20)
        self.assertEqual(first["event_count"], 1)
        self.assertEqual(second["event_count"], 1)
        selected = self.client.get(self.url("analysis", window_id=first["id"]))
        self.assertEqual(selected.status_code, 200, selected.text)
        analysis = selected.json()
        self.assertEqual(analysis["selected_event_id"], first_event)
        self.assertEqual(analysis["window_id"], first["id"])
        self.assertEqual(analysis["selected_window"]["id"], first["id"])
        self.assertLess(analysis["selected_event"]["after_stats"]["coolant_temp"]["max"], 80)
        self.assertTrue(all(s["acquired_at"] < self.start + 20 for s in analysis["recent_samples"]))
        self.assertEqual(self.client.get(self.url("analysis", window_id=first["id"], event_id=second_event)).status_code, 404)
        whole = self.client.get(self.url("analysis")).json()
        self.assertEqual(whole["selected_event_id"], second_event)
        self.assertEqual(whole["scope"]["total_samples"], 10)

    def test_rpm_zero_only_is_a_collection_window_without_inventing_engine_use(self):
        for second in (0, 5, 10):
            self.add(second, [("kc", 0), ("kd", 0)])
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        windows = response.json()["items"]
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0]["kind"], "collection_only")
        self.assertIsNone(windows[0]["engine_started_at"])
        self.assertEqual(windows[0]["engine_running_seconds"], 0)

    def test_runtime_is_normalized_and_missing_times_are_not_assigned_by_receipt(self):
        first = self.add(0, [("kc", 800), ("k1f", 541)])
        self.add(1, [("kc", 900)], timed=False)
        self.add(2, [("kc", 900)], received_second=-10)
        sample = self.backend.diagnostics.samples(self.sid)["items"][0]
        self.assertEqual(sample["metrics"].get("engine_runtime_seconds"), 541)
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["scope"]["unassigned_samples"], 2)
        only = response.json()["items"][0]
        self.assertEqual(only["sample_count"], 1)

    def test_own_metadata_changes_revision_but_another_use_does_not(self):
        self.two_uses()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        old = response.json()["items"][0]
        self.add(23, [("kc", 950), ("kd", 0)])
        same = self.client.get(self.url()).json()["items"][0]
        self.assertEqual(old["id"], same["id"])
        self.assertEqual(old["revision"], same["revision"])
        self.add(24, [("defaultUnit1f", "s"), ("userFullName1f", "PRIVATE descriptive name")])
        changed = self.client.get(self.url()).json()["items"][0]
        self.assertNotEqual(old["revision"], changed["revision"])

    def test_late_uploads_do_not_become_an_extra_trip_and_reads_preserve_raw_history(self):
        self.add(0, [("kc", 800), ("kd", 36), ("k1f", 10)], received_second=1000)
        self.add(2, [("kc", 850), ("kd", 36), ("k1f", 12)], received_second=2000)
        self.add(1, [("kc", 820), ("kd", 36), ("k1f", 11)], received_second=3000)
        with closing(sqlite3.connect(self.backend.diagnostics.path)) as db:
            before = db.execute("SELECT * FROM diagnostic_requests ORDER BY id").fetchall()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(len(response.json()["items"]), 1)
        window = response.json()["items"][0]
        self.assertAlmostEqual(window["distance_km"], .02)
        self.assertEqual(self.client.get(self.url("analysis", window_id=window["id"])).status_code, 200)
        with closing(sqlite3.connect(self.backend.diagnostics.path)) as db:
            after = db.execute("SELECT * FROM diagnostic_requests ORDER BY id").fetchall()
        self.assertEqual(before, after)
        self.assertNotIn("PRIVATE", response.text)
        self.assertNotIn("sample_ids", response.text)
        self.assertNotIn("raw_pairs", response.text)

    def test_limits_and_invalid_selections_are_explicit(self):
        self.two_uses()
        with mock.patch.object(diagnostics, "WINDOW_SAMPLE_LIMIT", 3):
            response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["scope"]["truncated"])
        self.assertEqual(response.json()["scope"]["total_samples"], 10)
        self.assertEqual(response.json()["scope"]["segmented_samples"], 3)
        self.assertEqual(self.client.get(self.url("analysis", window_id="unknown-window")).status_code, 404)
        self.assertEqual(self.client.get("/api/diagnostics/sessions/absent/windows").status_code, 404)

    def test_incompatible_uptime_units_remain_uninterpreted(self):
        self.add(0, [("kc", 800), ("k1f", 10), ("defaultUnit1f", "V")])
        sample = self.backend.diagnostics.samples(self.sid)["items"][0]
        self.assertNotIn("engine_runtime_seconds", sample["metrics"])

    def test_cached_historical_window_keeps_current_index_limit_disclosure(self):
        self.add(0, [("kc", 800)])
        for second in (1, 4, 7):
            self.add(second, [("kc", 0)])
        self.add(8, [("kc", 800)])
        self.add(9, [("kc", 810)])
        with mock.patch.object(diagnostics, "WINDOW_EVENT_LIMIT", 2):
            response = self.client.get(self.url())
            self.assertEqual(response.status_code, 200, response.text)
            first = response.json()["items"][0]
            old = self.client.get(self.url("analysis", window_id=first["id"])).json()
            for second in (8.2, 8.4, 8.6):
                self.notice(second, "P0301")
            current = self.client.get(self.url()).json()
            self.assertEqual(current["items"][0]["revision"], first["revision"])
            cached = self.client.get(self.url("analysis", window_id=first["id"])).json()
        self.assertEqual(old["session"], cached["session"])
        self.assertEqual(cached["windows_scope"]["total_events"], 3)
        self.assertTrue(cached["windows_scope"]["events_truncated"])


if __name__ == "__main__":
    unittest.main()
