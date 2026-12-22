"""Torque notice semantics through ingest, public events and public analysis."""

import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from diagnostics import DiagnosticStore


class TorqueNoticeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = DiagnosticStore(Path(self.directory.name))
        self.start = 1_800_000_000
        self.sequence = 0

    def ingest_notice(self, notice_class, text, *, extra=()):
        self.sequence += 1
        timestamp = self.start + self.sequence
        result = self.store.ingest([
            ("id", "PRIVATE_DEVICE"), ("session", "notice-contract"),
            ("time", str(timestamp * 1000)),
            ("notice", text), ("noticeClass", notice_class), *extra,
        ], timestamp + .5)
        self.assertFalse(result["has_samples"])
        sid = result["session_id"]
        event = self.store.events(sid, order="desc", limit=1)["items"][0]
        return sid, event

    def assert_public_semantics(self, sid, event, kind, codes, message):
        analysis = self.store.analysis(sid, event_id=event["id"])
        analyzed_event = analysis["selected_event"]["event"]
        for projected in (event, analyzed_event):
            self.assertEqual(projected["kind"], kind)
            self.assertEqual(projected["reported_codes"], codes)
            self.assertEqual(projected["message"], message)
            self.assertFalse(projected["ecu_dtc_confirmed"])
            self.assertEqual(projected["source"], "Torque notice/alarm")
        return analysis

    def test_fault_notice_compact_and_spaced_codes_reach_analysis(self):
        for notice_class in ("FaultLogNotice", "org.prowl.torque.map.notices.FaultLogNotice"):
            for code in ("P0354", "P  0  3  5  4"):
                with self.subTest(notice_class=notice_class, code=code):
                    sid, event = self.ingest_notice(notice_class,
                        "Encontrado código de avarias. " + code +
                        ' . Ignition Coil "D" Primary/Secondary Circuit; PRIVATE_TEXT')
                    self.assertEqual(event["notice_class"], "fault_log")
                    analysis = self.assert_public_semantics(sid, event,
                        "torque_reported_dtc", ["P0354"],
                        "Torque informou código de avaria P0354")
                    public = json.dumps([event, analysis])
                    self.assertNotIn("PRIVATE_TEXT", public)
                    self.assertNotIn("Primary/Secondary", public)

    def test_fault_notice_without_recognizable_code_keeps_unknown_code(self):
        sid, event = self.ingest_notice("FaultLogNotice", "PRIVATE_TEXT P 0 3 5")
        self.assertEqual(event["notice_class"], "fault_log")
        self.assert_public_semantics(sid, event, "torque_reported_dtc", [],
            "Torque informou código de avaria; código não identificado no aviso")

    def test_trip_notice_is_operational_marker_without_ignition_inference(self):
        for notice_class in ("TripNotice", "org.prowl.torque.map.notices.TripNotice"):
            with self.subTest(notice_class=notice_class):
                sid, event = self.ingest_notice(notice_class, "Viagem iniciada PRIVATE_TEXT")
                self.assertEqual(event["notice_class"], "trip")
                analysis = self.assert_public_semantics(sid, event, "torque_reported_trip", [],
                    "Torque informou marcador de viagem")
                self.assertEqual(analysis["session"]["counts"]["total"], 0)
                self.assertEqual(analysis["session"]["counts"]["running"], 0)
                self.assertNotIn("PRIVATE_TEXT", json.dumps(analysis))

    def test_historical_fault_is_reprojected_without_rewriting_storage(self):
        sid, event = self.ingest_notice("FaultLogNotice", "P 0 3 5 4 PRIVATE_TEXT")
        with sqlite3.connect(self.store.path) as connection:
            connection.execute("UPDATE diagnostic_events SET reported_codes_json='[]'")
            before = list(connection.iterdump())
        event = self.store.events(sid)["items"][0]
        self.assert_public_semantics(sid, event, "torque_reported_dtc", ["P0354"],
            "Torque informou código de avaria P0354")
        with sqlite3.connect(self.store.path) as connection:
            after = list(connection.iterdump())
            cached_codes = connection.execute("SELECT reported_codes_json FROM diagnostic_events").fetchone()[0]
        self.assertEqual(cached_codes, "[]")
        self.assertEqual(before, after)

    def test_unknown_and_conflicting_classes_remain_private_and_unclassified(self):
        cases = [("PRIVATE_CLASS@example.invalid", ()),
                 ("FaultLogNotice", (("alarmClass", "PendingFaultLogNotice"),))]
        for notice_class, extra in cases:
            with self.subTest(notice_class=notice_class):
                sid, event = self.ingest_notice(notice_class,
                    "P0354 PRIVATE_TEXT token=PRIVATE_TOKEN email=PRIVATE_EMAIL@example.invalid", extra=extra)
                self.assertEqual(event["notice_class"], "unknown")
                analysis = self.store.analysis(sid, event_id=event["id"])
                for projected in (event, analysis["selected_event"]["event"]):
                    self.assertEqual(projected["kind"], "torque_reported_event")
                    self.assertEqual(projected["reported_codes"], ["P0354"])
                    self.assertFalse(projected["ecu_dtc_confirmed"])
                self.assertNotIn("PRIVATE_", json.dumps([event, analysis]))

    def test_pending_and_temperature_notices_preserve_existing_semantics(self):
        cases = [
            ("PendingFaultLogNotice", "P0304", "torque_reported_pending_dtc", ["P0304"]),
            ("PendingFaultLogNotice", "PRIVATE_TEXT", "torque_reported_pending_dtc", []),
            ("OperatingTemperatureNotice", "PRIVATE_TEXT", "torque_reported_operating_temperature", []),
        ]
        for notice_class, text, kind, codes in cases:
            with self.subTest(notice_class=notice_class, text=text):
                sid, event = self.ingest_notice(notice_class, text)
                analysis = self.store.analysis(sid, event_id=event["id"])
                for projected in (event, analysis["selected_event"]["event"]):
                    self.assertEqual(projected["kind"], kind)
                    self.assertEqual(projected["reported_codes"], codes)
                    self.assertFalse(projected["ecu_dtc_confirmed"])
                self.assertNotIn("PRIVATE_TEXT", json.dumps([event, analysis]))

    def test_repeated_fault_notices_preserve_separate_observations(self):
        sid, first = self.ingest_notice("FaultLogNotice", "P0354")
        sid, second = self.ingest_notice("FaultLogNotice", "P0354")
        events = self.store.events(sid)["items"]
        self.assertEqual(len(events), 2)
        self.assertEqual([event["id"] for event in events], [first["id"], second["id"]])
        self.assertNotEqual(first["acquired_at"], second["acquired_at"])
        for event in events:
            self.assert_public_semantics(sid, event, "torque_reported_dtc", ["P0354"],
                "Torque informou código de avaria P0354")


if __name__ == "__main__":
    unittest.main()
