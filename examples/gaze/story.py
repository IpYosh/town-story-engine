"""Silent actor-gaze demo. Run with bounce/run.py (see CODEX_HANDOFF.md)."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "bounce" / "tools"))
import plan_story

FPS, SEGMENTS, frames_of, build = plan_story.load(HERE)
