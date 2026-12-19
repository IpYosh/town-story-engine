"""Run from the project root with python examples/chase/test_tracking.py."""
import unittest

from story import HERE, build, plan_story
import shot_check
import shots


class TrackingTests(unittest.TestCase):
    def test_chase(self):
        scene = build(0)
        self.assertEqual(shot_check.check(scene), [])
        frames = scene.bake(24)["frames"]
        self.assertEqual(frames[0]["tracked_creature"], "pip")
        self.assertEqual(frames[72]["tracked_creature"], "peach")
        self.assertGreater(frames[60]["cam"]["target"][2], 3.)
        self.assertEqual(frames[60]["actors"]["leo"]["face"], "sus")
        self.assertTrue(any(getattr(a, "extra", False) for a in scene.actors))
        self.assertGreater(abs(frames[35]["actors"]["leo"]["joints"]["Head"][0]), .25)

    def ball(self):
        plan = plan_story.Plan(HERE)
        plan.p["beats"][0].update({
            "place": {}, "do": [], "life": [0, 0], "turkeys": [],
            "props": [{"prop": "soccer_ball", "pos": [0,0,0],
                       "path": [[0,0,0,0,0], [1,6,0,0,3], [2,12,0,0,0]]}],
            "shots": [{"on": "prop:soccer_ball", "follow": True}]})
        return plan_story.build_beat(plan, 0)

    def test_ball_and_hidden_target(self):
        scene = self.ball()
        cam = scene.camera_at(0)
        self.assertEqual(shot_check.check(scene), [])
        self.assertGreater(cam.sample(1)["target"][2], 3)
        for i in range(72):
            t = i/24
            x,y,d = shots.project(cam.sample(t), cam.info["position"](t))
            self.assertTrue(.3 < x < .7 and .3 < y < .7 and d > 0)
        scene.props[0]["vis"] = [[0, True], [1, False]]
        self.assertTrue(any("target hidden" in error for error in shot_check.check(scene)))

    def test_bad_target(self):
        with self.assertRaisesRegex(ValueError, "missing"):
            plan_story.tracking.target(self.ball(), "creature:missing")

    def test_existing_demo(self):
        plan = plan_story.Plan(HERE.parent / "demo")
        for i in range(len(plan.p["beats"])):
            scene = plan_story.build_beat(plan, i)
            self.assertTrue(scene.bake(24)["frames"])


if __name__ == "__main__":
    unittest.main()
