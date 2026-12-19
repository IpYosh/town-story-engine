"""Engine-upgrade checks (ponytail: one small file, bake-level asserts only).
Run from the project root: python examples/chase/test_engine_upgrade.py"""
import math
import unittest

from story import HERE, build, plan_story
import shot_check
import tracking


def _plan(**beat):
    plan = plan_story.Plan(HERE)
    plan.p["beats"][0].update(beat)
    plan._time_beats()
    return plan_story.build_beat(plan, 0)


def _az(cam, t):
    s = cam.sample(t)
    return math.degrees(math.atan2(-(s["pos"][0] - s["target"][0]), s["pos"][1] - s["target"][1]))


class EngineUpgradeTests(unittest.TestCase):
    def test_mutual_watch_actor_camera_and_appearance(self):
        import reaction
        scene = reaction.build()
        self.assertEqual(shot_check.check(scene), [])
        self.assertEqual(shot_check.report(scene)["shots"][0]["tracked"], "kai")
        frames = scene.bake(24)["frames"]
        self.assertNotIn("bare_head", frames[20]["actors"]["kai"])
        self.assertTrue(frames[30]["actors"]["kai"]["bare_head"])
        self.assertLess(frames[10]["cam"]["target"][0], -2)
        self.assertGreater(frames[-1]["cam"]["target"][0], 2)

    def test_missing_visual_payoffs(self):
        import picture_check
        beat = dict(text="Mirrors show bald people holding clippers.", set="bedroom")
        self.assertEqual({word for word, _ in picture_check.check_beat(beat)[0]},
                         {"mirrors", "bald", "clippers"})
        beat.update(props=[dict(prop="mirror")], do=[dict(do="bald"), dict(do="hold", item="clippers")])
        self.assertEqual(picture_check.check_beat(beat)[0], [])

    def test_actor_target_and_watch(self):
        scene = _plan(place={"leo": [-4, 0, 0], "mia": [4, -1, 90]}, do=[], life=[0, 0],
                      turkeys=[], shots=[], text="Leo and Mia stood there.")
        leo = next(a for a in scene.actors if a.name == "leo")
        sample, who = tracking.target(scene, "actor:mia")
        self.assertEqual(who.name, "mia")
        scene.prepare()
        for got, want in zip(sample(0.5), who.bounds(0.5)["head"]):
            self.assertAlmostEqual(got, want, places=5)
        tracking.watch(leo, sample, 0.2, 1.5)
        frames = scene.bake(24)["frames"]
        self.assertTrue(any(abs(f["actors"]["leo"]["joints"]["Head"][2]) > .1   # [2] = head.turn (rad)
                            for f in frames[5:36]), "leo should turn his head toward mia")
        with self.assertRaises(ValueError):
            tracking.target(scene, "actor:nobody")

    def test_auto_shots_keep_one_side(self):
        scene = _plan(place={"leo": [0, 0, 0]}, do=[], life=[0, 0], turkeys=[], shots=[],
                      text="One two three four five six seven eight nine ten eleven twelve.")
        signs = {1 if _az(cam, t + .05) > 3 else -1 for t, cam in scene.cuts if abs(_az(cam, t + .05)) > 3}
        self.assertLessEqual(len(signs), 1, "auto coverage flipped screen direction mid-beat")
        self.assertGreaterEqual(len(scene.cuts), 2)   # the test is meaningless on a single shot

    def test_reactions_are_staggered(self):
        scene = _plan(place={"leo": [-4, 0, 0], "mia": [0, 1.5, 0], "jax": [4, -1, 0]},
                      do=[], life=[0, 0], turkeys=[], shots=[], text="Everyone stared at him in silence.")
        times = []
        for a in scene.actors:
            ft = [round(t, 3) for t, _f in a.face_keys if t > 0.05]
            if ft:
                times.append(ft[0])
        self.assertEqual(len(set(times)), 3, "reaction faces should land at 3 different times: %s" % times)
        self.assertGreater(max(times) - min(times), 0.2)

    def test_report(self):
        rep = shot_check.report(build(0))
        self.assertGreaterEqual(rep["n_shots"], 3)
        self.assertGreater(rep["longest"], 0)
        self.assertFalse([f for f in rep["flags"] if f.startswith("REPEAT")], rep["flags"])

    def test_gaze_demo_head_tracks_actor(self):
        plan = plan_story.Plan(HERE.parent / "gaze")
        scene = plan_story.build_beat(plan, 0)
        self.assertEqual(shot_check.check(scene), [])
        frames = scene.bake(24)["frames"]
        turn = [f["actors"]["leo"]["joints"]["Head"][2] for f in frames]   # rad, + = look left
        early = max(turn[int(t * 24)] for t in (0.5, 0.8, 1.1))
        late = min(turn[int(t * 24)] for t in (2.6, 3.0, 3.4))
        self.assertGreater(early, 0.15, "leo should look left as mia passes on his left: %s" % turn[:30])
        self.assertLess(late, -0.15, "leo should look right as mia passes on his right")


if __name__ == "__main__":
    unittest.main()
