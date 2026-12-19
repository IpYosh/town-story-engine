"""Draw independent, pre-baked Blender shots for a custom episode like Up Top.

Each JSON is a whole shot with its own camera and actors. Output goes to
<out>/<shot stem>/frames/0001.png etc. Use separate preview and final roots.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

import render_cache


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("shots", type=Path, nargs="+")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--res", default="1080x1920")
    parser.add_argument("--samples", type=int, default=24)
    parser.add_argument("--quality", choices=("preview", "final"), default="final")
    parser.add_argument("--dof", type=float, default=0)
    parser.add_argument("--blur", type=float, default=0)
    parser.add_argument("--force-render", action="store_true")
    args = parser.parse_args()
    if args.jobs < 1 or args.samples < 1:
        parser.error("jobs and samples must be positive")
    if len({p.stem.casefold() for p in args.shots}) != len(args.shots):
        parser.error("each shot needs a unique file name")
    for shot in args.shots:
        if shot.suffix.lower() != ".json" or not shot.is_file() or shot.stem in (".", ".."):
            parser.error("expected a baked JSON shot: %s" % shot)
    shared = render_cache.shared_inputs()
    runner = Path(__file__).resolve().parents[1] / "run.py"

    def draw(shot):
        cmd = [sys.executable, str(runner), str(shot), "--segment", "--shared-inputs", shared,
               "--out", str(args.out / shot.stem), "--res", args.res, "--samples", str(args.samples),
               "--quality", args.quality, "--dof", str(args.dof), "--blur", str(args.blur)]
        if args.force_render:
            cmd.append("--force-render")
        subprocess.run(cmd, check=True)

    with ThreadPoolExecutor(args.jobs) as pool:
        list(pool.map(draw, args.shots))


if __name__ == "__main__":
    main()
