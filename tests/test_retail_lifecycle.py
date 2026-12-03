import sys
import math
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from capture_retail_lifecycle import OperatorPhases, SurveyTimeline
from summarize_retail_lifecycle import summarize


def row(identity, x=0, local=False):
    return dict(identity=identity, xyz=[x, 0, 0], basis=[1, 0, 0, 0, 1, 0, 0, 0, 1],
                registered=True, player=local, in_player_world=True)


class TimelineTest(unittest.TestCase):
    def test_operator_marker_timing_and_file_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "phases"
            reader = OperatorPhases(path)
            self.assertEqual(reader.poll(100), (0, []))
            path.write_bytes(b"dr")
            self.assertEqual(reader.poll(110), (100, []))
            path.write_bytes(b"drive\n")
            self.assertEqual(reader.poll(120), (100, ["drive"]))
            self.assertEqual(reader.poll(130), (120, []))
            with self.assertRaises(FileExistsError):
                OperatorPhases(path)
            path.write_bytes(b"turn\n")
            with self.assertRaisesRegex(ValueError,"replaced"):
                reader.poll(140)

    def test_operator_windows_turn_wrap_dormancy_and_replacement(self):
        timeline = SurveyTimeline()
        records = []
        def frame(start, target=None, angle=0, registered=True, replacement=False):
            others = []
            if target is not None:
                a = math.radians(angle)
                others.append(dict(row("target",target), registered=registered,
                    basis=[math.sin(a),0,math.cos(a),0,1,0,-math.cos(a),0,math.sin(a)]))
            if replacement:
                others.append(row("other", 80))
            snapshot = dict(pid=1,trucks=[row("local",local=True),*others])
            records.append(dict(source="chassis",window_start_ms=start,observed_ms=start+5,
                                events=timeline.sample(snapshot)))
        def mark(start,stop,name):
            records.append(dict(source="operator",phase=name,window_start_ms=start,observed_ms=stop))
        frame(0,1)
        mark(6,8,"drive")
        frame(8,1,179)
        frame(14,5,-179)
        records.append(dict(source="backend",window_start_ms=16,observed_ms=21,
                            categories=["peer_connected"],truck_events=[]))
        mark(20,22,"turn")
        frame(19,9,10)  # Crosses a marker observation.
        frame(25,5,0)
        frame(31,10,80)
        frame(38,40,140,registered=False)
        frame(45,60,150,replacement=True)
        frame(52,None,replacement=True)
        frame(59,85,0,replacement=True)  # Reused target identity gets a new alias.
        records.append(dict(source="finished",observed_ms=65))
        result = summarize(records,2,phases=True)["phase_comparison"]
        _,drive,turn = result["phases"]
        self.assertEqual(result["boundary_frames"],[4])
        self.assertEqual(result["backend_categories_across_boundaries"],{"peer_connected":1})
        self.assertEqual(drive["frames"],[2,3])
        self.assertEqual(drive["selected_truck"]["peak_displacement_m"],4)
        self.assertAlmostEqual(drive["selected_truck"]["peak_heading_change_deg"],2)
        self.assertEqual(turn["selected_truck"]["peak_displacement_m"],5)
        self.assertAlmostEqual(turn["selected_truck"]["peak_heading_change_deg"],80)
        self.assertEqual(turn["local_driver"]["peak_displacement_m"],0)
        self.assertEqual(turn["local_driver"]["peak_heading_change_deg"],0)
        self.assertEqual([c["registered_together_frames"] for c in turn["other_registered_candidates"]],[1,0])
        self.assertNotIn("xyz",str(result))

    def test_log_aliases_do_not_establish_physical_arrival(self):
        actor = row("local", local=True)
        del actor["identity"]
        event = dict(actor=1, kind="baseline", **actor)
        records = [dict(source="chassis", observed_ms=100, window_start_ms=0, events=[event]),
                   dict(source="backend", observed_ms=110, categories=[], truck_events=[
                       dict(event=kind, log_truck_alias=alias) for alias, kind in
                       (("a", "replicated"), ("b", "loaded"), ("b", "unloaded"),
                        ("a", "loaded"), ("a", "unloaded"))]),
                   dict(source="finished", observed_ms=111)]
        result = summarize(records)
        self.assertEqual(result["logged_trucks_with_ordered_lifecycle"], 1)
        self.assertEqual(result["registered_nonplayer_arrivals"], 0)
        with self.assertRaises(ValueError):
            summarize(records[:-1])

    def test_arrival_motion_departure_and_reused_address(self):
        timeline = SurveyTimeline()
        player = row("local", local=True)

        def sample(*others):
            return timeline.sample(dict(pid=1, trucks=[player, *others]))

        self.assertEqual(sample()[0]["kind"], "baseline")
        added, = sample(row("remote"))
        changed, = sample(row("remote", 3))
        gone, = sample()
        reused, = sample(row("remote", 3))
        self.assertEqual(["appeared", "changed", "absent_from_survey"],
                         [e["kind"] for e in (added, changed, gone)])
        self.assertEqual(added["actor"], changed["actor"])
        self.assertEqual(gone["actor"], changed["actor"])
        self.assertNotEqual(reused["actor"], gone["actor"])

    def test_refuses_to_bridge_changed_player_or_process(self):
        timeline = SurveyTimeline()
        timeline.sample(dict(pid=1, trucks=[row("local", local=True)]))
        for pid, identity in ((2, "local"), (1, "different")):
            with self.assertRaises(ValueError):
                timeline.sample(dict(pid=pid, trucks=[row(identity, local=True)]))

    def test_tracks_baseline_chassis_independently_of_arrivals(self):
        timeline = SurveyTimeline()
        player = row("driver", local=True)
        frames = [
            [row("parked", 2)], [row("parked", 2)],
            [dict(row("parked", 20), registered=False)], [row("parked", 5)],
            [], [row("parked", 90)],
        ]
        records = []
        for now, others in enumerate(frames):
            events = timeline.sample(dict(pid=1, trucks=[player, *others]))
            records.append(dict(source="chassis", observed_ms=now, window_start_ms=now, events=events))
        end = dict(source="finished", observed_ms=len(frames))
        stationary = summarize(records[:2] + [end], baseline_actor=2)["selected_baseline_chassis"]
        self.assertTrue(stationary["present_in_final_survey"])
        self.assertEqual(stationary["maximum_displacement_m"], 0.0)
        result = summarize(records + [end], baseline_actor=2)
        self.assertEqual(result["registered_nonplayer_arrivals"], 1)
        self.assertEqual(result["selected_baseline_chassis"], dict(
            surveys_present=4, surveys_registered_in_player_world=3,
            present_in_final_survey=False, maximum_displacement_m=3.0))
        for alias in (1, 3):
            with self.assertRaises(ValueError):
                summarize(records + [end], baseline_actor=alias)
        with self.assertRaises(ValueError):
            summarize(records, baseline_actor=2)
