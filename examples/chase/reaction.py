"""Silent camera, mutual gaze and timed appearance regression scene."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "bounce" / "tools"))
import plan_story


def build():
    plan = plan_story.Plan(HERE)
    plan.p["cast"] = {"kai": "kai", "mia": "mia"}
    plan.p["beats"] = [{
        "text": "One buzz later I was bald.",
        "set": "school_front", "life": [0, 0],
        "place": {"kai": [-2.5, 0, -8], "mia": [2.5, 0, 12]},
        "do": [
            {"who": "kai", "do": "watch", "target": "actor:mia", "until": 1.1},
            {"who": "mia", "do": "watch", "target": "actor:kai"},
            {"who": "kai", "do": "hold", "item": "clippers"},
            {"who": "kai", "do": "bald", "at": 1.1},
            {"who": "kai", "do": "face", "face": "shock", "at": 1.1},
        ],
        "shots": [{"track": "actor:kai", "distance": 11, "lift": -.8,
                   "reveal": {"who": "mia", "at": 1.7, "until": 2.4}}],
    }]
    plan._time_beats()
    return plan_story.build_beat(plan, 0)
