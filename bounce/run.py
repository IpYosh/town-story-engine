"""Bounce engine runner: scene script -> baked JSON -> Blender frames -> captions -> MP4 + contact sheet.

    python bounce/run.py bounce/scenes/demo.py                    # 24 fps, 540x960 preview
    python bounce/run.py bounce/scenes/demo.py --fps 24 --res 1080x1920 --samples 32 --out bounce/out/demo_final
    python bounce/run.py bounce/scenes/walk.py --sheet-only        # bake + render, sheet of every frame, no mp4
    python bounce/run.py bounce/scenes/walk.py --curves            # also plot the channel curves (no Blender)

A scene script defines build() -> anim.Scene (see scenes/demo.py).
Outputs in --out (default bounce/out/<scene name>): bake.json, frames/0001.png..., sheet_NN.jpg, out.mp4,
curves.png.
"""
import argparse
import glob
import importlib.util
import json
import math
import os
import subprocess
import sys
from pathlib import Path


def _settings():
    """The project's settings.py (finds Blender on Windows, Mac and Linux)."""
    import importlib.util
    p = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "settings.py"))
    spec = importlib.util.spec_from_file_location("settings", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "core"))
sys.path.insert(0, os.path.join(HERE, "moves"))
sys.path.insert(0, os.path.join(HERE, "tools"))
import anim  # noqa: E402



def blender_exe():
    return _settings().blender_exe()


def load_scene(path):
    spec = importlib.util.spec_from_file_location("scene_mod", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.build()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scene")
    ap.add_argument("--fps", type=int, default=24)
    ap.add_argument("--res", default="540x960")
    ap.add_argument("--samples", type=int, default=12)
    ap.add_argument("--blur", type=float, default=0.0)  # reference: no motion blur
    ap.add_argument("--dof", type=float, default=0)
    ap.add_argument("--out", default=None)
    ap.add_argument("--frames", default=None, help="a-b (1-based) render only these")
    ap.add_argument("--curves", action="store_true", help="plot channel curves only, no render")
    ap.add_argument("--sheet-only", action="store_true")
    ap.add_argument("--segment", action="store_true", help="reuse completed frames, skip individual debug sheets and plots")
    ap.add_argument("--shared-inputs", help=argparse.SUPPRESS)
    ap.add_argument("--force-render", action="store_true", help="ignore saved frames")
    ap.add_argument("--quality", default=None, help="preview | final (renderer default: auto by resolution)")
    ap.add_argument("--look", default=None, help="look preset override: day | night | interior")
    args = ap.parse_args()

    if args.segment and (args.frames or args.curves):
        ap.error("--segment needs a complete shot")
    if args.scene.lower().endswith(".json"):
        if not args.segment:
            ap.error("use --segment for a baked JSON shot")
        with open(args.scene, encoding="utf8") as stream:
            data = json.load(stream)
        name = Path(args.scene).stem
    else:
        sc = load_scene(args.scene)
        name = sc.name
        data = sc.bake(args.fps)
    out = args.out or os.path.join(HERE, "out", name)
    os.makedirs(out, exist_ok=True)
    bake = os.path.join(out, "bake.json")
    if Path(bake).resolve() == Path(args.scene).resolve():
        ap.error("choose a separate output directory for the baked shot")
    anim.save(data, bake)
    if not args.segment:
        import plot_curves
        plot_curves.plot(sc, os.path.join(out, "curves.png"), fps=30)
    print("baked", len(data["frames"]), "frames ->", bake)
    if args.curves:
        return

    fdir = os.path.join(out, "frames")
    options = ["--res", args.res, "--samples", str(args.samples), "--blur", str(args.blur), "--dof", str(args.dof)]
    if args.frames:
        options += ["--frames", args.frames]
    if args.quality:
        options += ["--quality", args.quality]
    if args.look:
        options += ["--look", args.look]
    exe = blender_exe()
    manifest = Path(out) / "render-cache.json"
    if args.segment:
        import render_cache
        shared = args.shared_inputs or render_cache.shared_inputs()
        key = render_cache.shot_key(shared, bake, exe, options)
        if not args.force_render and render_cache.matches(manifest, Path(fdir), key, len(data["frames"])):
            print("reused frames, done ->", out)
            return
    manifest.unlink(missing_ok=True)
    if os.path.isdir(fdir) and not args.frames:
        for f in glob.glob(os.path.join(fdir, "*.png")):
            os.remove(f)
    cmd = [exe, "-b", "--python-exit-code", "1", "--python",
           os.path.join(HERE, "render", "blender_render.py"), "--", bake, fdir] + options
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode or "RENDERED" not in r.stdout:
        print(r.stdout[-4000:])
        print(r.stderr[-4000:])
        sys.exit("render failed")
    import post
    post.captions(fdir, data)
    if args.segment:
        render_cache.record(manifest, Path(fdir), key, len(data["frames"]))
    else:
        post.sheet(fdir, out, data["fps"])
        if not args.sheet_only:
            post.encode(fdir, os.path.join(out, "out.mp4"), data["fps"])
    print("done ->", out)


if __name__ == "__main__":
    main()
