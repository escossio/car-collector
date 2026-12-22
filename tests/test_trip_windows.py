"""Synthetic engine-use segmentation tests; never use private captures here."""

import copy
import importlib.util
import json
from pathlib import Path
import unittest


PATH = Path(__file__).resolve().parents[1] / "trip_windows.py"
SPEC = importlib.util.spec_from_file_location("trip_windows", PATH)
module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)


def point(t, rpm=800, speed=0, uptime=None, id=None):
    metrics = {"rpm": rpm, "obd_speed": speed}
    if uptime is not None:
        metrics["engine_runtime_seconds"] = uptime
    return {"id": int(t)+1 if id is None else id, "acquired_at": t,
            "received_at": t+.2, "metrics": metrics}


def notice(id, t):
    return {"id": id, "acquired_at": t, "received_at": t+.3, "reported_codes": ["P1234"]}


def segment(rows, events=()):
    return module.segment_windows(rows, list(events), session_id="synthetic-session")


class TripWindowTests(unittest.TestCase):
    def two_uses(self):
        return [point(0, 0), point(1), point(2), point(3),
                point(4, 0), point(7, 0), point(10, 0), point(20), point(21), point(22)]

    def test_collection_prefix_is_kept_and_two_uses_split_after_sustained_zero(self):
        result = segment(self.two_uses(), [notice(1, 2.1), notice(2, 20.1)])
        self.assertEqual(len(result["items"]), 2)
        a, b = result["items"]
        self.assertEqual((a["start_at"], a["engine_started_at"], a["engine_stopped_at"]), (0, 1, 4))
        self.assertEqual((a["last_acquired_at"], a["duration_seconds"]), (10, 4))
        self.assertEqual((a["running_sample_count"], a["zero_sample_count"], a["post_stop_sample_count"]), (3, 4, 3))
        self.assertEqual(a["engine_running_seconds"], 2)
        self.assertEqual(b["start_at"], 20)
        self.assertEqual(b["start_reason"], "rpm_restart")
        self.assertEqual(result["memberships"][a["id"]]["event_ids"], [1])
        self.assertEqual(result["memberships"][b["id"]]["event_ids"], [2])

    def test_zero_only_collection_does_not_invent_engine_use(self):
        result = segment([point(0, 0), point(3, 0), point(6, 0)])
        item = result["items"][0]
        self.assertEqual(item["kind"], "collection_only")
        self.assertIsNone(item["engine_started_at"])
        self.assertIsNone(item["engine_stopped_at"])
        self.assertEqual(item["engine_running_seconds"], 0)
        self.assertIsNone(item["distance_km"])

    def test_prefix_identifier_survives_start_and_late_earlier_upload(self):
        prefix = [point(100, 0, id=10), point(101, 0, id=11)]
        first = segment(prefix)["items"][0]
        started = segment(prefix + [point(102, id=12)])["items"][0]
        late = segment(prefix + [point(102, id=12), point(99, 0, id=13)])["items"][0]
        self.assertEqual(first["id"], started["id"])
        self.assertEqual(first["id"], late["id"])
        self.assertEqual(late["start_at"], 99)
        self.assertNotEqual(started["revision"], late["revision"])

    def test_stationary_engine_and_brief_zero_do_not_split_at_traffic_light(self):
        rows = [point(t) for t in range(20)]
        rows[4]["metrics"]["rpm"] = 0
        rows[5]["metrics"]["rpm"] = 0
        item = segment(rows)["items"]
        self.assertEqual(len(item), 1)
        self.assertIsNone(item[0]["engine_stopped_at"])
        self.assertEqual(item[0]["status"], "engine_running")

    def test_post_stop_tail_and_events_are_bounded_by_last_observation(self):
        rows = self.two_uses()
        events = [notice(1, 7.5), notice(2, 15), notice(3, 22.1), notice(4, 20.1)]
        result = segment(rows, events)
        a, b = result["items"]
        self.assertEqual(result["memberships"][a["id"]]["post_stop_event_ids"], [1])
        self.assertEqual(result["memberships"][b["id"]]["event_ids"], [4])
        self.assertEqual(result["unassigned"]["event_count"], 2)
        self.assertEqual(a["duration_seconds"], 4)

    def test_revision_of_closed_window_is_unchanged_by_other_window_traffic(self):
        rows = self.two_uses()
        before = segment(rows, [notice(1, 2.1)])["items"][0]
        after = segment(rows + [point(23, speed=20)], [notice(1, 2.1), notice(2, 23)])["items"][0]
        self.assertEqual(before["id"], after["id"])
        self.assertEqual(before["revision"], after["revision"])

    def test_long_gap_splits_uncertain_context_without_claiming_stop(self):
        result = segment([point(0), point(1), point(121), point(122)])
        self.assertEqual(len(result["items"]), 2)
        a, b = result["items"]
        self.assertEqual(a["end_reason"], "gap_without_continuity")
        self.assertIsNone(a["engine_stopped_at"])
        self.assertEqual(b["start_reason"], "gap_without_continuity")
        self.assertEqual(a["confidence"], "uncertain")

    def test_uptime_continuity_keeps_gap_but_does_not_fill_time_or_distance(self):
        result = segment([point(0, speed=36, uptime=100), point(130, speed=36, uptime=230),
                          point(131, speed=36, uptime=231)])
        self.assertEqual(len(result["items"]), 1)
        item = result["items"][0]
        self.assertEqual(item["duration_seconds"], 131)
        self.assertEqual(item["engine_running_seconds"], 1)
        self.assertEqual(item["distance_covered_seconds"], 1)
        self.assertAlmostEqual(item["distance_km"], .01)
        self.assertEqual(item["uncovered_seconds"], 130)

    def test_uptime_reset_requires_plausible_and_corroborated_new_counter(self):
        reset = segment([point(10, uptime=500), point(11, uptime=0), point(12, uptime=1)])
        self.assertEqual(len(reset["items"]), 2)
        self.assertEqual(reset["items"][1]["start_reason"], "uptime_reset")
        self.assertIsNone(reset["items"][0]["engine_stopped_at"])
        for rows in ([point(10, uptime=500), point(11, uptime=0)],
                     [point(10, uptime=500), point(11, uptime=20), point(12, uptime=21)],
                     [point(10, uptime=500), point(11, uptime=0), point(12, uptime=502)]):
            with self.subTest(rows=rows):
                self.assertEqual(len(segment(rows)["items"]), 1)

    def test_uptime_wrap_and_bad_values_do_not_invent_restart(self):
        for rows in ([point(10, uptime=65534), point(12, uptime=0), point(13, uptime=1)],
                     [point(10, uptime=100), point(11, uptime=65536), point(12, uptime=102)],
                     [point(10, uptime=100), point(11, uptime=-1), point(12, uptime=102)]):
            with self.subTest(rows=rows):
                self.assertEqual(len(segment(rows)["items"]), 1)
        gap_wrap = segment([point(0, uptime=65500), point(136, uptime=100), point(137, uptime=101)])
        self.assertEqual(len(gap_wrap["items"]), 1)

    def test_runtime_confirmation_cannot_cross_a_stop_or_missing_rpm(self):
        stopped = [point(0, uptime=500), point(1, uptime=0),
                   point(2, 0, uptime=0), point(4, 0, uptime=0), point(7, 0, uptime=0)]
        original = segment(stopped)["items"][0]
        continued = segment(stopped + [point(8, uptime=7), point(9, uptime=8)])["items"]
        self.assertEqual(len(continued), 2)
        self.assertEqual(original["revision"], continued[0]["revision"])
        unknown = [point(0, uptime=500), point(1, uptime=0), point(2, rpm=None), point(3, uptime=2)]
        self.assertEqual(len(segment(unknown)["items"]), 1)

    def test_distance_integrates_only_coherent_nearby_obd_pairs(self):
        item = segment([point(0, speed=36), point(5, speed=36), point(15, speed=36)])["items"][0]
        self.assertAlmostEqual(item["distance_km"], .05)
        self.assertEqual(item["distance_covered_seconds"], 5)
        self.assertEqual(item["uncovered_seconds"], 10)
        self.assertEqual(item["moving_seconds"], 5)
        spike = segment([point(0, speed=0), point(1, speed=300)])["items"][0]
        self.assertIsNone(spike["distance_km"])
        self.assertEqual(spike["engine_running_seconds"], 1)
        self.assertEqual(spike["distance_covered_seconds"], 0)

    def test_duplicate_timestamps_do_not_multiply_confirmation_or_distance(self):
        rows = [point(0), point(4, 0, id=5), point(4, 0, id=6), point(4, 0, id=7), point(10, 0)]
        item = segment(rows)["items"][0]
        self.assertIsNone(item["engine_stopped_at"])
        conflict = segment([point(0), point(4, 0, id=5), point(4, 800, id=6),
                            point(7, 0), point(10, 0), point(13, 0)])["items"][0]
        self.assertEqual(conflict["engine_stopped_at"], 7)
        self.assertEqual(conflict["unknown_sample_count"], 2)

    def test_missing_invalid_and_incoherent_do_not_become_zero_or_use_receipt_time(self):
        rows = [point(0), point(1, None), point(2, 0), point(4, None), point(6, 0), point(8, 0)]
        bad = point(50); bad["clock_incoherent"] = True
        rows.extend([bad, {"id": 99, "received_at": 100, "metrics": {"rpm": 800}}])
        ev = notice(1, 2); ev["clock_incoherent"] = True
        result = segment(rows, [ev, {"id": 2, "received_at": 8}])
        self.assertIsNone(result["items"][0]["engine_stopped_at"])
        self.assertEqual(result["unassigned"], {"sample_count": 2, "event_count": 2})

    def test_order_is_acquisition_and_ids_revisions_do_not_depend_on_input_order(self):
        rows = [point(2, uptime=102, id=1), point(0, uptime=100, id=2), point(1, uptime=101, id=3)]
        a = segment(rows)
        b = segment(list(reversed(rows)))
        self.assertEqual(a, b)
        self.assertEqual(a["items"][0]["start_at"], 0)

    def test_privacy_and_purity(self):
        rows = [point(0), point(1)]
        rows[0].update(token="PRIVATE_TOKEN", values={"k1f": 900, "kc": 0})
        rows[0]["metrics"].update(latitude=-38.123456, email="PRIVATE_EMAIL")
        events = [notice(1, .5)]
        events[0].update(message="PRIVATE_NOTICE", source="PRIVATE_SOURCE", profile="PRIVATE_PROFILE")
        before = copy.deepcopy((rows, events))
        result = segment(rows, events)
        self.assertEqual(before, (rows, events))
        public = json.dumps(result, allow_nan=False)
        self.assertNotIn("PRIVATE", public)
        self.assertNotIn("-38.123456", public)
        self.assertNotIn("sample_ids", json.dumps(result["items"]))


if __name__ == "__main__":
    unittest.main()
