import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from capture_retail_lifecycle import SurveyTimeline
from summarize_retail_lifecycle import summarize


def row(identity, x=0, local=False):
    return dict(identity=identity, xyz=[x, 0, 0], basis=[1, 0, 0, 0, 1, 0, 0, 0, 1],
                registered=True, player=local, in_player_world=True)


class TimelineTest(unittest.TestCase):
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
