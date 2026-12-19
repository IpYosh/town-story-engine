"""One-command episode builder (Phase 8).

    python run.py --idea "In this town, ..." [--slug name] [--retries 3] [--final]

Pipeline: script_generate (Gemini critic, needs GEMINI_API_KEY) -> episode_spec build ->
first plan staging is MANUAL (plan.json beats) — this command then runs the full gated
chain: preflight -> voice (Kokoro default) -> spec validate -> check -> preview/final ->
qa/check_video -> cover.png + post.txt. Without a Gemini key it prints the paste-ready
prompt and stops (you supply script_multivoice.json, then re-run with --from-script).
Outputs: bounce/clips/<slug>/out.mp4, cover.png, post.txt, episode.json,
word_timestamps.json, qa_report.md. No episode names are hardcoded here.
"""
import argparse, json, os, subprocess, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
def sh(args):
    print("+", " ".join(args), flush=True)
    r = subprocess.run([sys.executable] + args, cwd=ROOT)
    return r.returncode
def cover_post(slug):
    d = os.path.join(ROOT, "bounce", "clips", slug)
    mp4 = os.path.join(d, "out.mp4")
    if not os.path.exists(mp4): return
    cover = os.path.join(d, "cover.png")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", "1.0", "-i", mp4, "-frames:v", "1", "-vf", "scale=1080:1920", cover], check=False)
    title = slug.replace("_", " ").title()
    hook = ""
    ep = os.path.join(d, "episode.json")
    if os.path.exists(ep):
        try:
            spec = json.load(open(ep, encoding="utf8"))
            if spec.get("beats"): hook = spec["beats"][0].get("vo_text", "")
        except Exception: pass
    open(os.path.join(d, "post.txt"), "w", encoding="utf8").write(
        "%s\n\n#roblox #shorts #townstory #viral\nPinned comment idea: What would YOU do? Comment your town rule!\n" % (hook or title))
    print("cover+post ->", d)
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--idea"); ap.add_argument("--slug", default="ep_new")
    ap.add_argument("--retries", type=int, default=3); ap.add_argument("--final", action="store_true")
    ap.add_argument("--from-script", action="store_true", help="script_multivoice.json already exists; skip generation")
    a = ap.parse_args()
    d = os.path.join(ROOT, "bounce", "clips", a.slug)
    if not a.from_script:
        if not a.idea:
            print('give --idea "..." (or --from-script)'); return 2
        if sh(["script_generate.py", a.idea, "--slug", a.slug, "--retries", str(a.retries)]) != 0:
            print("script generation failed/stopped (add GEMINI_API_KEY or paste a draft, then --from-script)"); return 1
        if not os.path.exists(os.path.join(d, "script_multivoice.json")):
            print("no script yet (paste-ready prompt printed above). Add script_multivoice.json + plan.json, then re-run with --from-script."); return 1
    if not os.path.exists(os.path.join(d, "plan.json")):
        print("plan.json missing in %s — stage beats first (see .claude/skills/make-town-video)." % d); return 1
    steps = [["episode_spec.py", "build", a.slug], ["make_video.py", "voice", a.slug],
             ["make_video.py", "check", a.slug],
             ["make_video.py", "final" if a.final else "preview", a.slug],
             ["qa/check_video.py", a.slug]]
    for s in steps:
        rc = sh(s)
        print("rc", rc, s[0], flush=True)
        if rc != 0 and s[0] in ("preflight_check.py", "episode_spec.py", "make_video.py"):
            print("STOPPED at", s); return rc
    cover_post(a.slug)
    print("outputs ->", d)
    return 0
if __name__ == "__main__":
    sys.exit(main())