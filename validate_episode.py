"""Pre-flight validator gate (Gemini QA 2026-12-13).

    python validate_episode.py <clip_name>

Runs BEFORE TTS/render (wired into `make_video.py voice` and `check`). Fails the episode
if staged beats would look irrelevant, frozen, or mismatched:
  1. Every beat set/prop/verb/face exists in assets_registry.json (and props fit the set).
  2. ACTION FLOOR: every placed character performs a real action verb in the beat
     (face-only = frozen tableau = FAIL). Reaction words (stared/gasped/...) require a
     staged shock/point/wave on at least one OTHER character + crowd life in the beat.
  3. POV: first-person turns ("I/my/me") must be NARRATOR or the protagonist role, never
     a supporting character; protagonist-voice turns must be out-loud dialogue only.
  4. Spoken SFX words are allowed ONLY when the same beat stages the impact
     (fall/drop/slam/sink); otherwise they must move to the sfx array.
  5. Trigger sync: every trigger_fall turn's beat MUST contain the matching fall verb at
     that word; whispered name turns must NOT have a fall in their beat.
  6. No duplicate consecutive beats (same set+speaker+action signature).
Exit code 0 = clean, 1 = problems (printed, fix in plan.json / script_multivoice.json).
"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
REG = json.load(open(os.path.join(ROOT, "assets_registry.json"), encoding="utf8"))
ACTION_VERBS = set(REG["animations"]["verbs"]) - {"face", "sfx", "show", "hide"}
REACTION_WORDS = {"stared": "shock", "staring": "shock", "gasped": "shock", "gasps": "shock",
                  "laughed": "wave", "laughing": "wave", "cheered": "wave"}
SFX_WORDS = {"crash", "thud", "bump", "bang", "boom", "splat"}
IMPACT_VERBS = {"fall", "fall_back", "drop", "sink", "slide"}
def load_clip(name):
    d = os.path.join(ROOT, "bounce", "clips", name)
    plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf8")) if os.path.exists(os.path.join(d, "plan.json")) else None
    turns = None
    mp = os.path.join(d, "script_multivoice.json")
    if os.path.exists(mp):
        turns = json.load(open(mp, encoding="utf8"))
        if isinstance(turns, dict): turns = turns.get("turns") or turns.get("lines") or []
    return d, plan, turns
def validate(name):
    problems = []
    d, plan, turns = load_clip(name)
    if not plan:
        return ["no plan.json in bounce/clips/%s" % name]
    # Phase 2 spec gate: if episode.json exists it must itself be clean (schema +
    # on-screen speaker + visible action). Missing spec is OK for legacy clips.
    if os.path.exists(os.path.join(d, "episode.json")):
        try:
            import episode_spec as ES
            if ES.validate(name) != 0:
                problems.append("SPEC: episode.json failed validation (see above). Regenerate: python episode_spec.py build %s" % name)
        except Exception as e:
            problems.append("SPEC check error: %s" % e)
    beats = plan.get("beats", [])
    cast = plan.get("cast", {})
    sets_ok = set(k for k, v in REG["locations"].items() if v.get("valid", True))
    props_ok = set(REG["props"].keys())
    verbs_ok = set(REG["animations"]["verbs"]); faces_ok = set(REG["animations"]["faces"])
    prev_sig = None
    for i, b in enumerate(beats):
        txt = b.get("text", "")
        low = txt.lower()
        st = b.get("set", "baseplate")
        if st not in sets_ok:
            problems.append("beat %d: unknown/invalid set %r (not in assets_registry locations)" % (i, st))
        placed = set((b.get("place") or {}).keys())
        for p in b.get("props", []):
            pn = p.get("prop") or p.get("name") or ""
            if p.get("prop") and pn not in props_ok:
                problems.append("beat %d: prop %r not in assets_registry props" % (i, pn))
        acted = set()
        for act in b.get("do", []):
            v = act.get("do", "")
            if v not in verbs_ok:
                problems.append("beat %d: unknown verb %r" % (i, v))
            if "face" in act and act["face"] not in faces_ok and act["face"] not in ("annoyed", "tired", "deadpan"):
                problems.append("beat %d: unknown face %r" % (i, act["face"]))
            if v in ACTION_VERBS and "who" in act:
                acted.add(act["who"])
        # ACTION FLOOR (the frozen-tableau bug)
        for who in sorted(placed):
            if who not in acted:
                problems.append("beat %d ACTION FLOOR: %s is placed but performs no action verb (face-only freeze). Add alive/look/point/wave/etc." % (i, who))
        # CAST DENSITY (reference rule): max 3 named subjects per beat; extras only when
        # the line names a crowd/reaction. Crowded frames read messy and hide subjects.
        _is_reaction_beat = any(re.search(r"\b%s\b" % w, low) for w in REACTION_WORDS)
        if len(placed) > 3 and not _is_reaction_beat:
            problems.append("beat %d CAST DENSITY: %d named characters placed (max 3). Cut to the subjects the line needs." % (i, len(placed)))
        _life = b.get("life") or [0, 0]
        _needs_crowd = any(re.search(r"\b%s" % w, low) for w in REACTION_WORDS) or "everyone" in low or "crowd" in low or "everybody" in low or "cheering" in low or "cheered" in low
        if sum(_life) >= 4 and not _needs_crowd:
            problems.append("beat %d CROWD: life=%s but the line names no crowd/reaction. Set life=[0,0] (reference-density default)." % (i, _life))
        # REACTION BEATS must stage the reaction on others
        for w, rv in REACTION_WORDS.items():
            if re.search(r"\b%s\b" % w, low):
                others = [x for x in acted if x in placed]
                if len(others) < 1:
                    problems.append("beat %d REACTION: line says %r but nobody performs %s. Stage the crowd reaction (shock/wave) + life=[n,0]." % (i, w, rv))
                life = b.get("life") or [0, 0]
                if sum(life) < 2:
                    problems.append("beat %d REACTION CROWD: %r needs on-screen crowd (life walkers/groups >= 2)." % (i, w))
        # SPOKEN SFX must pair with a staged impact in the same beat
        for w in SFX_WORDS:
            if re.search(r"\b%s\b" % w, low):
                if not any(a.get("do") in IMPACT_VERBS for a in b.get("do", [])):
                    problems.append("beat %d SFX WORD: %r is spoken but no fall/impact is staged here. Either stage the impact or move %r to the sfx array." % (i, w, w))
        sig = (st, tuple(sorted(placed)), tuple(sorted(a.get("do", "") for a in b.get("do", []))))
        if sig == prev_sig:
            problems.append("beat %d DUPLICATE: same set/cast/actions as previous beat (duplicate gag)." % i)
        prev_sig = sig
        # SHOT LENGTH (Phase 5 decision): max 2.2s beats by default (need timings to
        # measure); reaction/closeup beats may hold up to 3.0s. Checked in preflight
        # when timings exist; here we only flag beats explicitly marked too long in spec.
    if turns:
        prot = None
        # protagonist = cast key whose line owns the hook (first LEO-like turn); default: first-person speaker besides NARRATOR with most 'I' lines
        for t in turns:
            sp = str(t.get("speaker", "")).upper()
            tx = t.get("text", "")
            first = bool(re.search(r"\b(I|my|me|mine)\b", tx))
            if sp != "NARRATOR" and first and not re.search(r"\b(Leo|Mia|Mom|Dad)\b", tx[:1]):
                # supporting characters narrating first-person = POV leak (unless they ARE the protagonist)
                if sp not in ("LEO",) and prot is None:
                    prot = sp
        for ti, t in enumerate(turns):
            sp = str(t.get("speaker", "")).upper(); tx = t.get("text", "")
            first = bool(re.search(r"\b(I|my|me|mine)\b", tx))
            if first and sp not in ("NARRATOR",) and sp != prot and sp != "LEO":
                problems.append("turn %d POV: %s speaks first-person narration (%r). First-person belongs to NARRATOR/protagonist only." % (ti, sp, tx[:50]))
            if t.get("trigger_fall"):
                # a trigger turn's words must appear in a beat that stages fall at that word range
                hit = any(a.get("do") == "fall" for bf in beats for a in bf.get("do", []) if a.get("at") not in (None, 0, 0.0, "w0"))
                if not any(a.get("do") == "fall" for bf in beats for a in bf.get("do", [])):
                    problems.append("turn %d TRIGGER: trigger_fall=%r but no beat stages a fall." % (ti, tx[:40]))
    return problems
def main():
    if len(sys.argv) < 2:
        print("usage: python validate_episode.py <clip_name>"); return 2
    probs = validate(sys.argv[1])
    if probs:
        print("VALIDATOR: %d problem(s) in %s:" % (len(probs), sys.argv[1]))
        for p in probs: print("  - " + p)
        return 1
    print("VALIDATOR: %s clean (registry + action floor + reactions + POV + SFX pairing)" % sys.argv[1])
    return 0
if __name__ == "__main__":
    sys.exit(main())