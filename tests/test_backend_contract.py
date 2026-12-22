"""API contract checks using isolated temporary storage, never the live collector."""

import base64
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest
from unittest import mock
from urllib.parse import urlencode

from fastapi.testclient import TestClient


class BackendContractTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data_dir = Path(self.temp.name)
        env = mock.patch.dict(os.environ, {
            "CAR_COLLECTOR_DATA_DIR": self.temp.name,
            "CAR_DATA_DIR": self.temp.name,
            "CAR_DB_DSN": "",
            "GOOGLE_MAPS_API_KEY": "",
        })
        env.start()
        self.addCleanup(env.stop)
        source = Path(__file__).resolve().parents[1] / "car_collector.py"
        spec = importlib.util.spec_from_file_location("_collector_contract_test", source)
        self.backend = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.backend)
        self.client = TestClient(self.backend.app, raise_server_exceptions=False)
        self.addCleanup(self.client.close)
        self.now_ms = int(time.time() * 1000)

    def request_query(self, extra=()):
        return urlencode([
            ("session", str(self.now_ms - 1000)),
            ("id", "private-device-marker"),
            ("time", str(self.now_ms)),
            *extra,
        ])

    def private_requests(self):
        with sqlite3.connect(self.backend.diagnostics.path) as connection:
            connection.row_factory = sqlite3.Row
            return connection.execute(
                "SELECT method,raw_pairs_json,transport_json FROM diagnostic_requests ORDER BY id"
            ).fetchall()

    def test_health_waits_for_real_data(self):
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["collector"], "waiting")
        self.assertEqual(payload["request_count"], 0)
        self.assertEqual(payload["sample_count"], 0)
        self.assertEqual(self.client.get("/api/car/latest").json(), {"data": {}})

    def test_get_preserves_unknown_empty_and_duplicate_values_privately(self):
        query = self.request_query([
            ("kc", "800"), ("kc", "900"), ("kffdead", "7.25"),
            ("unknown", "first"), ("unknown", "second"), ("empty", ""),
        ])
        response = self.client.get("/torque?" + query)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.text.strip(), "OK!")
        records = self.private_requests()
        self.assertEqual(len(records), 1)
        pairs = json.loads(records[0]["raw_pairs_json"])
        self.assertEqual([pair for pair in pairs if pair[0] == "kc"], [["kc", "800"], ["kc", "900"]])
        self.assertIn(["kffdead", "7.25"], pairs)
        self.assertIn(["empty", ""], pairs)
        self.assertEqual([pair[1] for pair in pairs if pair[0] == "unknown"], ["first", "second"])
        transport = json.loads(records[0]["transport_json"])
        self.assertEqual(base64.b64decode(transport["query_base64"]).decode(), query)
        latest = self.client.get("/api/car/latest").json()["data"]
        self.assertNotIn("rpm", latest, "conflicting RPM values must not pick an arbitrary winner")
        self.assertNotIn("kc", latest)

    def test_post_keeps_query_and_body_in_original_order(self):
        query = self.request_query([("unknown", "query-first")])
        body = "kc=850&unknown=body-second&unknown=body-third&empty=&kffbeef=4"
        response = self.client.post("/torque?" + query, content=body,
                                    headers={"Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(response.status_code, 200)
        record = self.private_requests()[0]
        self.assertEqual(record["method"], "POST")
        pairs = json.loads(record["raw_pairs_json"])
        self.assertEqual([pair[1] for pair in pairs if pair[0] == "unknown"],
                         ["query-first", "body-second", "body-third"])
        transport = json.loads(record["transport_json"])
        self.assertEqual(base64.b64decode(transport["body_base64"]).decode(), body)
        self.assertEqual(self.client.get("/api/car/latest").json()["data"]["rpm"], 850)

    def test_metadata_request_does_not_replace_latest_engine_reading(self):
        sample = self.request_query([("kc", "810"), ("kd", "0"), ("k5", "33")])
        self.assertEqual(self.client.get("/torque?" + sample).status_code, 200)
        before = self.client.get("/api/car/latest").json()
        metadata = self.request_query([("userFullName0c", "Engine RPM"), ("defaultUnit0c", "rpm")])
        self.assertEqual(self.client.get("/torque?" + metadata).status_code, 200)
        self.assertEqual(self.client.get("/api/car/latest").json(), before)
        health = self.client.get("/health").json()
        self.assertEqual(health["request_count"], 2)
        self.assertEqual(health["sample_count"], 1)

    def test_gps_speed_is_never_used_as_engine_rpm_or_obd_movement(self):
        response = self.client.get("/torque?" + self.request_query([("kff1001", "35"), ("kff1007", "90")]))
        self.assertEqual(response.status_code, 200)
        latest = self.client.get("/api/car/latest").json()["data"]
        self.assertNotIn("rpm", latest)
        self.assertNotIn("rpm_torque", latest)
        self.assertIsNone(latest["velocidade_filtrada"])
        self.assertFalse(latest["trip_active"])
        self.assertEqual(latest["gps_velocidade"], 35)

    def test_read_apis_do_not_echo_device_or_upload_secrets(self):
        query = self.request_query([
            ("kc", "800"), ("token", "private-secret-marker"),
            ("eml", "private-email-marker@example.invalid"),
            ("profileName", "private-profile-marker"),
        ])
        self.assertEqual(self.client.get("/torque?" + query).status_code, 200)
        for path in ("/api/car/latest", "/api/fields", "/health", "/api/diagnostics/status",
                     "/api/diagnostics/sessions", "/api/diagnostics/fields", "/api/diagnostics/events"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            for marker in ("private-device-marker", "private-secret-marker", "private-email-marker", "private-profile-marker"):
                self.assertNotIn(marker, response.text, path)

    def test_sqlite_failure_does_not_acknowledge_or_publish_sample(self):
        with mock.patch.object(self.backend.diagnostics, "ingest", side_effect=sqlite3.OperationalError("disk full")):
            response = self.client.get("/torque?" + self.request_query([("kc", "850")]))
        self.assertGreaterEqual(response.status_code, 500)
        self.assertNotIn("OK!", response.text)
        self.assertFalse((self.data_dir / "latest_creta.json").exists())
        self.assertFalse((self.data_dir / "torque-requests.ndjson").exists())

    def test_lambda_and_afr_are_distinct_and_k14_is_not_assumed_voltage(self):
        response = self.client.get("/torque?" + self.request_query([
            ("kc", "800"), ("k44", "1.02"), ("kff124d", "14.994"),
            ("k14", "-2.5"), ("userFullName14", "Fuel trim Bank 1 Sensor 1"),
            ("defaultUnit14", "%"),
        ]))
        self.assertEqual(response.status_code, 200)
        data = self.client.get("/api/car/latest").json()["data"]
        self.assertEqual(data["relacao_equivalencia_comandada"], 1.02)
        self.assertEqual(data["afr_comandado"], 14.994)
        self.assertNotIn("o2_b1s1_volt", data)

    def test_legacy_file_list_and_detail_have_frontend_envelopes(self):
        self.backend.TRIPS_DIR.mkdir(parents=True)
        trip = {"id": "legacy-example", "start_time": "2026-12-09T20:00:00+00:00",
                "end_time": "2026-12-09T20:00:30+00:00", "duration_seconds": 30,
                "stats": {"rpm_max": 1200, "sample_count": 30},
                "track": [{"lat": -3.7, "lon": -38.5, "spd": 10}]}
        (self.backend.TRIPS_DIR / "trip_legacy-example.json").write_text(json.dumps(trip))
        listing = self.client.get("/api/trips").json()
        self.assertEqual(listing["source"], "files")
        self.assertEqual(listing["trips"][0]["started_at"], trip["start_time"])
        detail = self.client.get("/api/trips/legacy-example").json()
        self.assertEqual(detail["source"], "files")
        self.assertEqual(detail["trip"]["rpm_max"], 1200)
        self.assertEqual(detail["trip"]["sample_count"], 30)
        self.assertEqual(detail["trip"]["samples"], [])
        self.assertEqual(detail["trip"]["route"], trip["track"])


if __name__ == "__main__":
    unittest.main()
