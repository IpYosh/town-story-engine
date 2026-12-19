"""Thumbnail character renders: posed R6 characters, transparent background, studio light, high resolution.

    python bounce/tools/thumb.py lineup                  # every avatar in avatars_classic, neutral -> pick a cast
    python bounce/tools/thumb.py render                  # the CHARS below -> bounce/out/thumbs/<name>_full.png + _close.png
    python bounce/tools/thumb.py render --only kai --res 4000 --samples 256

Poses: named poses from moves/act.py POSES or a dict of channels (same as act.pose). Faces: assets/generated/faces.
The pose is baked by the engine (so it matches the videos) and settled for 1.2 s before the still is taken.
Output PNGs are RGBA (transparent), ready for Photoshop.
"""
import argparse
import glob
import json
import os
import subprocess
import sys


def _settings():
    """The project's settings.py (finds Blender on Windows, Mac and Linux)."""
    import importlib.util
    p = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "settings.py"))
    spec = importlib.util.spec_from_file_location("settings", p)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

HERE = os.path.dirname(os.path.abspath(__file__))
B = os.path.dirname(HERE)
ROOT = os.path.dirname(B)
sys.path[:0] = [os.path.join(B, "core"), os.path.join(B, "moves")]
import anim  # noqa: E402
import act  # noqa: E402


OUT = os.path.join(B, "out", "thumbs")

# name: avatar, pose, face, body yaw toward camera (deg, + = turns to its left), camera azimuth (deg)
CHARS = {
    "smug": dict(avatar="red", face="smug",
                 pose={"arms.swing": (72, 80), "arms.twist": (62, 58), "head.tilt": -9, "head.nod": -6,
                       "torso.roll": -4}, yaw=-12),
    "angry": dict(avatar="nora", face="angry",
                  pose={"arms.raise": (26.2, 26.2), "arms.swing": (-5.3, -5.3), "arms.twist": (22.7, 22.7),
                        "torso.roll": 5, "head.tilt": 8, "head.nod": 5}, yaw=8),
    "shock": dict(avatar="jax", face="shock",
                  pose={"arms.swing": (150, 150), "arms.twist": (30, 30), "arms.raise": (12, 12),
                        "head.nod": -6, "torso.pitch": -4}, yaw=10),
}


def blender_exe():
    return _settings().blender_exe()


def bake(specs):
    """specs: {name: dict(avatar, pose, face, yaw)} -> {name: dict(avatar, joints, face, yaw)} settled state."""
    S = anim.Scene("thumbs", duration=1.2, set_name="baseplate")
    actors = {}
    for i, (n, sp) in enumerate(specs.items()):
        a = S.actor(n, avatar=sp["avatar"], x=i * 30.0, y=0.0, yaw=sp.get("yaw", 0.0))
        act.pose(a, 0.0, sp.get("pose", "neutral"), face=sp.get("face"))
        actors[n] = a
    data = S.bake(30)
    last = data["frames"][-1]["actors"]
    out = {}
    for n, sp in specs.items():
        st = last[n]
        out[n] = dict(avatar=sp["avatar"], joints=st["joints"], face=st.get("face") or sp.get("face"),
                      yaw=st["yaw"], z=st["loc"][2], cam_az=sp.get("cam_az", 0.0))
    return out, data.get("joint_order", {})


def run_blender(job):
    os.makedirs(OUT, exist_ok=True)
    jp = os.path.join(OUT, "_job.json")
    json.dump(job, open(jp, "w"), indent=1)
    cmd = [blender_exe(), "-b", "--python", os.path.join(HERE, "thumb_blender.py"), "--", jp]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if "THUMBS DONE" not in r.stdout:
        print(r.stdout[-5000:])
        print(r.stderr[-3000:])
        sys.exit("render failed")
    for line in r.stdout.splitlines():
        if line.startswith("WROTE"):
            print(line)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["lineup", "render"])
    ap.add_argument("--only", default=None, help="comma list of CHARS names")
    ap.add_argument("--res", type=int, default=4000, help="long side of each image (px)")
    ap.add_argument("--samples", type=int, default=128)
    ap.add_argument("--engine", default="cycles", choices=["cycles", "eevee"])
    args = ap.parse_args()

    if args.mode == "lineup":
        names = sorted(os.path.basename(os.path.dirname(p))
                       for p in glob.glob(os.path.join(ROOT, "assets", "avatars_classic", "*", "avatar.json")))
        if args.only:
            names = [n for n in args.only.split(",") if n in names]
        specs = {n: dict(avatar=n, pose="rest") for n in names}
        st, order = bake(specs)
        run_blender(dict(mode="lineup", chars=st, joint_order=order, out=OUT, res=args.res,
                         samples=min(args.samples, 32), engine="eevee"))
        return
    names = args.only.split(",") if args.only else list(CHARS)
    _specs = {}
    for n in names:
        if n in CHARS:
            _specs[n] = CHARS[n]
        elif os.path.exists(os.path.join(ROOT, "assets", "avatars_classic", n, "avatar.json")):
            _specs[n] = dict(avatar=n, face="neutral", pose="rest", yaw=0)  # any roster avatar (Phase 5 QA)
        else:
            print("unknown char/avatar %r (not in CHARS, no built avatar)" % n); sys.exit(2)
    st, order = bake(_specs)
    run_blender(dict(mode="render", chars=st, joint_order=order, out=OUT, res=args.res, samples=args.samples,
                     engine=args.engine))


if __name__ == "__main__":
    main()
