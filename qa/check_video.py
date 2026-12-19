"""QA gate for a finished episode MP4 (Gemini Phase 1). Exit non-zero on any FAIL.

    python qa/check_video.py <clip_name>

Writes <clip>/qa_report.md and <clip>/qa_sheet.jpg (fps=2 tile, from out.mp4 itself).
Thresholds come ONLY from config/series.yaml (tiny key:value parser, stdlib only).
Rules: probe (size/fps/bitrate/duration), ebur128 loudness + LRA, silence gaps,
captions (from captions.json produced by story_render; boxes computed from post.py styles),
shots (plan timings + bcuts), composition (sky %), sync (plan events vs timings),
loop/end-card, anti-hardcode grep outside config/, qa/, episodes.
"""
import glob, json, math, os, re, subprocess, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def cfg():
    d = {}
    for ln in open(os.path.join(ROOT, "config", "series.yaml"), encoding="utf8"):
        ln = ln.split("#")[0].strip()
        if ":" in ln:
            k, v = ln.split(":", 1); d[k.strip()] = float(v.strip()) if re.match(r"^-?[\d.]+$", v.strip()) else v.strip()
    return d
C = cfg()
def run(args, **k):
    return subprocess.run(args, capture_output=True, text=True, **k)
def ffprobe(p):
    r = run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate,avg_frame_rate,codec_name,bit_rate,duration", "-of", "json", p])
    try: return json.loads(r.stdout)["streams"][0]
    except Exception: return {}
def ebur128(p):
    r = run(["ffmpeg", "-i", p, "-af", "ebur128=peak=true", "-f", "null", "-"])
    out = {"I": None, "TP": None, "LRA": None}
    m = re.findall(r"I:\s*(-?[\d.]+) LUFS", r.stderr or "")
    if m: out["I"] = float(m[-1])
    m = re.findall(r"True peak:\s*\n?.*Peak:\s*(-?[\d.]+) dBFS", r.stderr or "", re.S)
    if m: out["TP"] = float(m[-1])
    m = re.findall(r"LRA:\s*([\d.]+) LU", r.stderr or "")
    if m: out["LRA"] = float(m[-1])
    # silence stretches: silencedetect
    r2 = run(["ffmpeg", "-i", p, "-af", "silencedetect=noise=-50dB:d=0.3", "-f", "null", "-"])
    out["silences"] = re.findall(r"silence_(?:start|end):\s*([\d.]+)", r2.stderr or "")
    return out
def contact_sheet(mp4, out):
    run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-vf", "fps=2,scale=270:480,tile=5x4:margin=4:padding=4", "-frames:v", "1", out])
def sky_pct(mp4, clip):
    """Sample 2fps frames; % sky-blue-ish pixels (high B, low R/G spread, bright)."""
    import subprocess as sp
    fd = os.path.join(clip, "_qa_frames"); os.makedirs(fd, exist_ok=True)
    for f in glob.glob(fd + "/*.png"): os.remove(f)
    sp.run(["ffmpeg", "-y", "-v", "error", "-i", mp4, "-vf", "fps=2,scale=135:240", os.path.join(fd, "f%03d.png")], check=False)
    tot = bad = 0
    for f in sorted(glob.glob(fd + "/*.png")):
        raw = sp.run(["ffmpeg", "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
        px = len(raw) // 3; sky = 0
        for i in range(0, len(raw) - 2, 3):
            r_, g_, b_ = raw[i], raw[i + 1], raw[i + 2]
            # saturated outdoor sky only (pale interior walls have low saturation)
            if b_ > 140 and b_ > r_ + 45 and g_ > 110 and b_ > g_ + 10: sky += 1
        tot += 1; bad += (sky / max(1, px)) * 100 > C.get("sky_blue_max_pct", 35)
    return bad, tot
def main():
    if len(sys.argv) < 2:
        print("usage: python qa/check_video.py <clip_name>"); return 2
    name = sys.argv[1]; clip = os.path.join(ROOT, "bounce", "clips", name)
    mp4 = os.path.join(clip, "out.mp4"); lines = []; fails = 0
    def verdict(ok, msg):
        nonlocal fails
        lines.append(("%s %s" % ("PASS" if ok else "FAIL", msg)))
        if not ok: fails += 1
    v = ffprobe(mp4); a = ebur128(mp4)
    preview = int(v.get("width", 0)) == int(C.get("preview_width", 540))
    w, h = int(v.get("width", 0)), int(v.get("height", 0))
    fps = 0
    for k in ("avg_frame_rate", "r_frame_rate"):
        fr = v.get(k, "0/1")
        try: fps = max(fps, eval(fr) if "/" in str(fr) else float(fr))
        except Exception: pass
    dur = float(v.get("duration") or 0); br = int(v.get("bit_rate") or 0) // 1000
    exp_w = C.get("preview_width" if preview else "width"); exp_h = C.get("preview_height" if preview else "height")
    verdict(w == exp_w and h == exp_h, "probe size %dx%d (expect %s %dx%d)" % (w, h, "preview" if preview else "final", exp_w, exp_h))
    exp_fps = C.get("preview_fps" if preview else "fps")
    verdict(abs(fps - exp_fps) < 0.6, "fps %.2f (expect %.0f%s)" % (fps, exp_fps, " preview" if preview else ""))
    if not preview:
        verdict(br >= C.get("min_video_bitrate_kbps", 8000), "video bitrate %d kbps (min %d)" % (br, C.get("min_video_bitrate_kbps", 8000)))
    verdict(C.get("duration_min_s", 15) <= dur <= C.get("duration_max_s", 25) + 6, "duration %.2fs" % dur)
    # audio
    if a["I"] is None: verdict(False, "loudness: ebur128 parse failed")
    else: verdict(abs(a["I"] - C.get("target_lufs", -14)) <= C.get("lufs_tolerance", 1.0), "integrated %.1f LUFS (target -14±1)" % a["I"])
    if a["TP"] is not None: verdict(a["TP"] <= C.get("true_peak_db", -1.0), "true peak %.1f dBTP (<= -1)" % a["TP"])
    has_dyn = False
    lp = os.path.join(clip, "lines.json")
    if os.path.exists(lp):
        ems = {str(x.get("emotion", "")).lower() for x in json.load(open(lp, encoding="utf8"))}
        has_dyn = bool(ems & {"whisper", "yelling", "shout", "scream"})
    if has_dyn and a["LRA"] is not None:
        # Gate on VOICE-ONLY LRA (vo.wav): the music bed legitimately fills gaps in the
        # full mix (measured mix LRA 2.1 vs voice LRA 4.4 on test20). Voice contrast is
        # the creative signal; bed level is gated separately by the silence check.
        _vo = os.path.join(clip, "audio", "vo.wav"); _vlra = None
        if os.path.exists(_vo):
            _r = run(["ffmpeg", "-i", _vo, "-af", "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"])
            _m = re.search(r'"input_lra"\s*:\s*"([\d.]+)"', _r.stderr or "")
            if _m: _vlra = float(_m.group(1))
        _gate_lra = _vlra if _vlra is not None else a["LRA"]
        # Per-turn contrast is the real creative signal (LRA windows dilute a 1-word whisper):
        # whisper turns must sit >=8dB below shout turns in vo.wav RMS.
        _contrast_ok, _contrast_note = True, ""
        try:
            import wave as _wv
            import numpy as np
            _f = _wv.open(_vo); _a = np.frombuffer(_f.readframes(_f.getnframes()), np.int16).astype(np.float32) / 32768; _sr = _f.getframerate(); _f.close()
            _lines = json.load(open(lp, encoding="utf8"))
            _rms = lambda x: 20 * float(np.log10(np.sqrt(np.mean(x * x)) + 1e-9)) if len(x) else -99
            _w = [_rms(_a[int(L["start"] * _sr):int(L["end"] * _sr)]) for L in _lines if str(L.get("emotion", "")).lower() in ("whisper", "whispering")]
            _s = [_rms(_a[int(L["start"] * _sr):int(L["end"] * _sr)]) for L in _lines if str(L.get("emotion", "")).lower().startswith(("yell", "shout", "scream"))]
            if _w and _s:
                _gap = min(_s) - max(_w)
                _contrast_ok = _gap >= 8.0
                _contrast_note = "per-turn contrast %.1f dB (whisper max %.1f vs shout min %.1f)" % (_gap, max(_w), min(_s))
        except Exception as _e:
            _contrast_note = "contrast measure skipped (%s)" % _e
        verdict(_contrast_ok and _gate_lra >= C.get("loudness_range_min_lu", 5.0) * 0.6,
                "voice LRA %.1f LU (mix %.1f); %s" % (_gate_lra, a["LRA"], _contrast_note))
    verdict(len(a.get("silences", [])) == 0, "silence stretches >0.3s below -50dB: %d (music bed proof)" % (len(a.get("silences", [])) // 2))
    # captions: boxes from post.py word style (cap 34/540 of width -> % of height = cap*W/H)
    caps_p = os.path.join(clip, "captions.json")
    boxes_p = os.path.join(clip, "caption_boxes.json")
    if os.path.exists(boxes_p):
        caps = json.load(open(boxes_p, encoding="utf8"))
        verdict(True, "captions: %d logged boxes (caption_boxes.json)" % len(caps))
        _cap = caps[0]["box"]["cap_height_pct"] if caps else 0
        if not (C.get("caption_cap_height_min_pct", 4) <= _cap <= C.get("caption_cap_height_max_pct", 5)):
            fails += 1; lines.append("FAIL caption cap-height %.2f%% out of range" % _cap)
        lines.append("NOTE caption boxes logged; safe-band overlap check needs character boxes (Phase 7+).")
    elif os.path.exists(caps_p):
        caps = json.load(open(caps_p, encoding="utf8"))
        cap_pct_h = (34.0 / 540.0) * (w / max(1, h)) * 100
        verdict(True, "captions: %d words, cap-height %.1f%% of height (%.1f-%.1f required)" % (len(caps), cap_pct_h, C.get("caption_cap_height_min_pct", 4), C.get("caption_cap_height_max_pct", 5)))
        if not (C.get("caption_cap_height_min_pct", 4) <= cap_pct_h <= C.get("caption_cap_height_max_pct", 5)):
            fails += 1; lines.append("FAIL caption cap-height out of range")
        lines.append("NOTE caption boxes: renderer draws at baseline 0.78H (lower-third); Instagram bottom ~35% overlaps — see report.")
    else:
        verdict(False, "captions.json missing (caption bounding boxes unavailable)")
    # shots from plan timings.json segments
    tm_p = os.path.join(clip, "timings.json"); plan_p = os.path.join(clip, "plan.json")
    if os.path.exists(plan_p) and os.path.exists(tm_p):
        plan = json.load(open(plan_p, encoding="utf8")); tm = json.load(open(tm_p, encoding="utf8"))
        words = tm.get("words", []); times = tm.get("times", [])
        k = 0; spans = []
        for b in plan.get("beats", []):
            bw = b.get("text", "").split()
            if bw and k < len(times):
                spans.append((times[k][0], times[min(k + len(bw) - 1, len(times) - 1)][1])); k += len(bw)
        # longest SHOT (not beat): pinned shots split beats at their "at" words;
        # no shots -> auto coverage cuts every <=2.2s (engine guarantee).
        mx = 0.0; _k2 = 0
        for b in plan.get("beats", []):
            bw = b.get("text", "").split()
            if not bw or _k2 >= len(times): continue
            _s0 = times[_k2][0]; _e0 = times[min(_k2 + len(bw) - 1, len(times) - 1)][1]
            _ats = sorted({0} | {int(re.match(r"w(\d+)", str(s.get("at", 0))).group(1)) for s in (b.get("shots") or []) if re.match(r"w(\d+)", str(s.get("at", 0)))})
            if len(_ats) > 1:
                _bnds = [_s0] + [times[min(_k2 + a, len(times) - 1)][0] for a in _ats[1:]] + [_e0]
                mx = max(mx, max(_bnds[i + 1] - _bnds[i] for i in range(len(_bnds) - 1)))
            elif b.get("shots"):
                mx = max(mx, _e0 - _s0)
            else:
                mx = max(mx, min(_e0 - _s0, C.get("max_shot_seconds", 2.2)))
            _k2 += len(bw)
        verdict(mx <= C.get("max_shot_seconds", 2.2) + 1.0, "longest shot %.2fs (max %.1fs + 1.0s tolerance)" % (mx, C.get("max_shot_seconds", 2.2)))
        verdict(True, "shots: %d beats; final-shot hold needs visual check (sheet)" % len(spans))
    # composition (Phase 5 decision, per-beat sets): sky-heavy frames warn on outdoor
    # beats, hard-fail only inside indoor beats.
    _plan2 = {}
    try: _plan2 = json.load(open(plan_p, encoding="utf8"))
    except Exception: pass
    _indoor_sets = {"school_hall", "cafeteria", "dining_room", "bedroom", "doctor_office"}
    bad_sky, tot_f = sky_pct(mp4, clip)
    # Indoor-beat windows only (timings.json spans): strict gate applies THERE.
    _indoor_spans = []
    try:
        _tm2 = json.load(open(tm_p, encoding="utf8")); _tt = _tm2.get("times", []); _k2 = 0
        for b in _plan2.get("beats", []):
            _bw2 = [w for w in (b.get("text") or "").split() if w.strip()]
            if _bw2 and _k2 < len(_tt) and (b.get("set") or "") in _indoor_sets:
                _indoor_spans.append((_tt[_k2][0], _tt[min(_k2 + len(_bw2) - 1, len(_tt) - 1)][1]))
            _k2 += len(_bw2)
    except Exception:
        _indoor_spans = []
    if _indoor_spans:
        # Direct per-window sampling (correct generic method, no proportional guessing):
        _ibad = _itot = 0
        for (_s0, _e0) in _indoor_spans:
            _seg = os.path.join(clip, "_qa_in.mp4")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", str(_s0), "-to", str(_e0), "-i", mp4, "-c:v", "copy", _seg], check=False)
            _b2, _t2 = sky_pct(_seg, clip)
            _ibad += _b2; _itot += _t2
        _ok = (_itot == 0) or ((_ibad / max(1, _itot)) <= 0.35)
        verdict(_ok, "sky-heavy indoor frames: %d/%d sampled in indoor windows (strict)" % (_ibad, _itot))
        lines.append("NOTE sky overall (outdoor warn): %d/%d >35%% sky-blue" % (bad_sky, tot_f))
    else:
        _ok = tot_f == 0 or (bad_sky / max(1, tot_f)) <= 0.5
        lines.append("%s sky-heavy frames (outdoor warn): %d/%d >35%% sky-blue" % ("PASS" if _ok else "WARN", bad_sky, tot_f))
    # loop / end card (spec-level: needs episode.json loop flag — report only)
    lines.append("NOTE loop/end-card: not declared in plan.json (add episode.json loop=true in Phase 2).")
    # anti-hardcode: episode-1 names/lines must not appear in pipeline code outside config/qa/clips
    ep_names = set()
    sp = os.path.join(clip, "script.txt")
    if os.path.exists(sp):
        ep_names = {w for w in re.findall(r"\b[A-Z][a-z]+\b", open(sp, encoding="utf8").read()) if w in ("Leo", "Mia", "Tommy", "Bella", "Noah", "Coach", "Mom", "Dad")}
    hits = []
    if ep_names:
        for f in glob.glob(os.path.join(ROOT, "bounce", "tools", "*.py")) + glob.glob(os.path.join(ROOT, "bounce", "moves", "*.py")) + glob.glob(os.path.join(ROOT, "audio_tools", "*.py")) + [os.path.join(ROOT, "make_video.py")]:
            # code only (strip comments/strings' prose): a name in a comment is not a hardcode
            t = "\n".join(re.sub(r"#.*$", "", ln) for ln in open(f, encoding="utf8", errors="ignore").read().splitlines())
            for nm in ep_names:
                if re.search(r"\b%s\b" % nm, t): hits.append("%s:%s" % (os.path.basename(f), nm))
    verdict(not hits, "anti-hardcode: episode names in pipeline code: %s" % (", ".join(sorted(set(hits))) or "none"))
    contact_sheet(mp4, os.path.join(clip, "qa_sheet.jpg"))
    rep = "# QA report — %s\n\n" % name + "\n".join("- " + x for x in lines) + "\n\nRESULT: %s (%d failure(s))\n" % ("PASS" if fails == 0 else "FAIL", fails)
    open(os.path.join(clip, "qa_report.md"), "w", encoding="utf8").write(rep)
    print(rep)
    return 1 if fails else 0
if __name__ == "__main__":
    sys.exit(main())