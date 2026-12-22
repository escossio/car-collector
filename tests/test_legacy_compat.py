import copy
import unittest

from legacy_compat import normalize_file_trip


class NormalizeFileTripTests(unittest.TestCase):
    def test_current_legacy_file_matches_flat_history_contract(self):
        payload = {
            "id": "trip-example", "db_trip_id": None,
            "start_time": "2026-12-09T21:00:00+00:00",
            "end_time": "2026-12-09T21:01:00+00:00",
            "duration_seconds": 60,
            "stats": {"duration_s": 60, "speed_avg": 20, "rpm_max": 1800,
                      "coolant_temp_max": 90, "sample_count": 60,
                      "stft_b1_avg": 0, "ltft_b1_avg": -2.5},
            "track": [{"lat": -3.7, "lon": -38.5, "ts": 1, "spd": 20}],
        }
        before = copy.deepcopy(payload)
        result = normalize_file_trip(payload, include_samples=True)
        self.assertEqual(result["started_at"], payload["start_time"])
        self.assertEqual(result["ended_at"], payload["end_time"])
        self.assertEqual(result["duration_s"], 60)
        self.assertEqual(result["rpm_max"], 1800)
        self.assertEqual(result["stft_b1_avg"], 0)
        self.assertEqual(result["sample_count"], 60)
        self.assertEqual(result["route"], payload["track"])
        self.assertEqual(result["samples"], [])
        self.assertNotIn("classification", result)
        self.assertEqual(payload, before)

    def test_existing_flat_values_and_zero_take_precedence(self):
        result = normalize_file_trip({
            "id": "existing", "duration_s": 0, "speed_avg": 0,
            "started_at": "authoritative", "start_time": "legacy",
            "stats": {"duration_s": 42, "speed_avg": 15, "distance": 0},
        })
        self.assertEqual(result["duration_s"], 0)
        self.assertEqual(result["speed_avg"], 0)
        self.assertEqual(result["started_at"], "authoritative")
        self.assertEqual(result["distance_km"], 0)
        self.assertNotIn("samples", result)

    def test_old_summary_aliases_and_useful_original_fields_are_preserved(self):
        payload = {"id": "old", "duration_seconds": 0,
                   "stats": {"duration": 30, "temp_min": 30, "temp_max": 92,
                             "temp_avg": 70, "custom_stat": "retain_nested"},
                   "observations": ["Existing observation"]}
        result = normalize_file_trip(payload)
        self.assertEqual(result["duration_s"], 0)
        self.assertEqual(result["coolant_temp_max"], 92)
        self.assertEqual(result["coolant_temp_avg"], 70)
        self.assertEqual(result["stats"]["custom_stat"], "retain_nested")
        self.assertEqual(result["observations"], payload["observations"])

    def test_no_engine_samples_or_counts_invented_from_gps_track(self):
        result = normalize_file_trip({"track": [{"lat": 0, "lon": 0, "spd": 5}]}, True)
        self.assertEqual(result["samples"], [])
        self.assertNotIn("sample_count", result)
        self.assertIsNone(result["duration_s"])
        self.assertEqual(result["route"][0]["lat"], 0)

    def test_existing_samples_are_opt_in_and_not_mutated(self):
        payload = {"samples": [{"rpm": 800, "sample_time": "observed"}, None]}
        self.assertNotIn("samples", normalize_file_trip(payload))
        result = normalize_file_trip(payload, True)
        self.assertEqual(result["samples"], [{"rpm": 800, "sample_time": "observed"}])
        result["samples"][0]["rpm"] = 999
        self.assertEqual(payload["samples"][0]["rpm"], 800)

    def test_invalid_route_entries_do_not_reach_leaflet(self):
        result = normalize_file_trip({"stats": None, "track": [
            None, {"lat": None, "lon": 0}, {"lat": "nan", "lon": 1},
            {"lat": 91, "lon": 0}, {"lat": 1, "lon": float("inf")},
            {"lat": True, "lon": 1}, {"lat": "-3.7", "lon": "-38.5"},
        ]}, True)
        self.assertEqual(result["route"], [{"lat": -3.7, "lon": -38.5}])
        self.assertEqual(result["samples"], [])

    def test_invalid_top_level_payload_is_rejected(self):
        with self.assertRaises(TypeError):
            normalize_file_trip([])


if __name__ == "__main__":
    unittest.main()
