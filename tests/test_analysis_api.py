"""Read-only correlation API exercised against isolated, real SQLite storage."""

import importlib.util
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest import mock

from fastapi.testclient import TestClient

import diagnostics


class AnalysisApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        env = mock.patch.dict(os.environ, {
            "CAR_COLLECTOR_DATA_DIR": self.temp.name,
            "CAR_DATA_DIR": self.temp.name,
            "CAR_DB_DSN": "",
            "GOOGLE_MAPS_API_KEY": "",
        })
        env.start()
        self.addCleanup(env.stop)
        spec = importlib.util.spec_from_file_location(
            "_collector_analysis_test", Path(__file__).resolve().parents[1] / "car_collector.py")
        self.backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.backend)
        self.client = TestClient(self.backend.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.start = 1_800_000_000.0

    def add(self, second, values=(), *, session="synthetic-analysis", timed=True):
        pairs = [("id", "PRIVATE_DEVICE"), ("session", session),
                 ("eml", "PRIVATE_EMAIL@example.invalid")]
        if timed:
            pairs.append(("time", str(round((self.start + second) * 1000))))
        pairs.extend((key, str(value)) for key, value in values)
        result = self.backend.diagnostics.ingest(pairs, self.start + 2000)
        self.sid = result["session_id"]
        return result

    def notice(self, second, *, session="synthetic-analysis", timed=True):
        result = self.add(second, [("notice", "PRIVATE_TEXT P 0 3 0 4"),
                                  ("noticeClass", "PendingFaultLogNotice")],
                          session=session, timed=timed)
        events = self.backend.diagnostics.events(result["session_id"])["items"]
        return events[-1]

    def url(self, sid=None, event_id=None):
        url = "/api/diagnostics/sessions/" + (sid or self.sid) + "/analysis"
        return url + ("?event_id=" + str(event_id) if event_id is not None else "")

    def test_time_correlation_is_private_read_only_and_excludes_rpm_zero_from_stats(self):
        # Deliberately arrive out of acquisition order.
        near = self.add(100.25, [("kc", 1225), ("k5", 84), ("k42", 14.159),
                                ("k6", 0), ("kff1006", 987654.321), ("kffdead", 123456.789)])
        self.add(99, [("kc", 800), ("k5", 82), ("k6", -3)])
        self.add(101, [("kc", 1300), ("k5", 84), ("k6", 0)])
        self.add(102, [("kc", 0), ("k5", 1000), ("k6", 99)])
        event = self.notice(100)
        with closing(sqlite3.connect(self.backend.diagnostics.path)) as db:
            before = db.execute("SELECT id,raw_pairs_json,transport_json FROM diagnostic_requests ORDER BY id").fetchall()
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertEqual(payload["selected_event_id"], event["id"])
        self.assertEqual(payload["scope"]["total_samples"], 4)
        self.assertEqual(payload["session"]["counts"]["running"], 3)
        self.assertEqual(payload["session"]["counts"]["rpm_zero"], 1)
        selected = payload["selected_event"]
        self.assertEqual(selected["nearest_sample"]["id"], near["sample_id"])
        self.assertAlmostEqual(selected["nearest_sample"]["delta_seconds"], .25)
        self.assertEqual(selected["nearest_sample"]["metrics"]["coolant_temp"], 84)
        self.assertEqual(selected["after_stats"]["coolant_temp"]["max"], 84)
        self.assertFalse(selected["event"]["ecu_dtc_confirmed"])
        self.assertEqual(selected["event"]["reported_codes"], ["P0304"])
        for secret in ("PRIVATE_", "987654.321", "123456.789", "raw_pairs", "transport_json"):
            self.assertNotIn(secret, response.text)
        # A repeated read can use cache, but must not append observations to ingest.
        self.assertEqual(self.client.get(self.url()).status_code, 200)
        with closing(sqlite3.connect(self.backend.diagnostics.path)) as db:
            after = db.execute("SELECT id,raw_pairs_json,transport_json FROM diagnostic_requests ORDER BY id").fetchall()
        self.assertEqual(before, after)

    def test_metadata_only_session_and_no_notice_have_explicit_empty_analysis(self):
        self.add(0, [("defaultUnitb", "kPa"), ("userFullNameb", "Intake pressure")])
        response = self.client.get(self.url())
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertIsNone(payload["selected_event"])
        self.assertEqual(payload["session"]["counts"]["total"], 0)
        self.assertEqual(payload["session"]["chart"]["points"], [])

    def test_event_without_acquisition_does_not_borrow_receipt_timestamp(self):
        self.add(1999, [("kc", 800)])
        event = self.notice(0, timed=False)
        response = self.client.get(self.url(event_id=event["id"]))
        self.assertEqual(response.status_code, 200, response.text)
        selected = response.json()["selected_event"]
        self.assertEqual(selected["status"], "no_acquisition_time")
        self.assertIsNone(selected["nearest_sample"])

    def test_event_and_session_boundaries_are_checked(self):
        self.add(0, [("kc", 800)])
        first_sid = self.sid
        other = self.notice(1, session="different-session")
        self.assertEqual(self.client.get(self.url(first_sid, other["id"])).status_code, 404)
        self.assertEqual(self.client.get(self.url("not-a-session")).status_code, 404)
        self.assertEqual(self.client.get(self.url(first_sid, -1)).status_code, 422)

    def test_metadata_changes_invalidate_analysis_without_new_engine_sample(self):
        self.add(0, [("kc", 800), ("kff1214", .72)])
        self.notice(0)
        first = self.client.get(self.url())
        self.assertEqual(first.status_code, 200, first.text)
        self.assertNotIn("o2_b1s1_voltage", first.json()["selected_event"]["nearest_sample"]["metrics"])
        self.add(1, [("defaultUnitff1214", "V")])
        second = self.client.get(self.url())
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["selected_event"]["nearest_sample"]["metrics"]["o2_b1s1_voltage"], .72)
        self.assertEqual(second.json()["scope"]["total_samples"], 1)

    def test_historical_event_window_is_independent_from_bounded_session_overview(self):
        self.add(0, [("kc", 812), ("k5", 50)])
        event = self.notice(.1)
        for second in (1000, 1001, 1002, 1003):
            self.add(second, [("kc", 900), ("k5", 80)])
        with mock.patch.object(diagnostics, "ANALYSIS_SAMPLE_LIMIT", 3):
            response = self.client.get(self.url(event_id=event["id"]))
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertTrue(payload["scope"]["truncated"])
        self.assertEqual(payload["scope"]["total_samples"], 5)
        self.assertEqual(payload["scope"]["analyzed_samples"], 3)
        self.assertEqual(payload["selected_event"]["nearest_sample"]["metrics"]["rpm"], 812)

    def test_default_coded_event_can_precede_the_bounded_event_list(self):
        self.add(0, [("kc", 800)])
        coded = self.notice(.1)
        for second in (1, 2, 3):
            self.add(second, [("notice", "Temperature"), ("noticeClass", "OperatingTemperatureNotice")])
        with mock.patch.object(diagnostics, "ANALYSIS_EVENT_LIMIT", 2):
            response = self.client.get(self.url())
            self.assertEqual(response.status_code, 200, response.text)
            payload = response.json()
            self.assertEqual(payload["selected_event_id"], coded["id"])
            self.assertEqual(len(payload["events"]), 2)
            self.assertIn(coded["id"], [event["id"] for event in payload["events"]])
            self.assertTrue(payload["scope"]["events_truncated"])
            # A new engine sample invalidates analysis but not event selection.
            self.add(4, [("kc", 900)])
            self.assertEqual(self.client.get(self.url()).json()["selected_event_id"], coded["id"])


if __name__ == "__main__":
    unittest.main()
