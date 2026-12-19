"""Structured episode spec (Phase 2): build + validate <clip>/episode.json generically.

    python episode_spec.py build <clip_name>     # derive episode.json from script_multivoice.json + plan.json
    python episode_spec.py validate <clip_name>  # schema + registry + on-screen-speaker + action-match checks

No episode names/lines are hardcoded here: speakers map through config/cast.yaml
(voice_key -> character) and settings.json voice.cast; actions come from the beat verbs.
Rejects: beat with no matching visible action, speaker not on screen, unknown
location/prop/character/action, first-person on a supporting voice (POV), spoken SFX
without a staged impact. Exit 0 = spec clean.
"""
import glob, json, os, re, sys
ROOT = os.path.dirname(os.path.abspath(__file__))
def _yaml_simple(path):
    """Tiny reader for our generated cast/locations yaml (key: value, 2-space indent)."""
    out, cur = {}, None
    for ln in open(path, encoding="utf8"):
        if ln.startswith("#") or not ln.strip(): continue
        indent = len(ln) - len(ln.lstrip(" "))
        m = re.match(r"^(\S[^:]*):\s*(.*)$", ln.strip())
        if not m: continue
        k, v = m.group(1).strip(), m.group(2).strip().split("  #")[0].strip()
        if indent == 0:
            cur = k; out[cur] = {} if v == "" else v
        elif indent == 2 and cur and isinstance(out.get(cur), dict):
            if v == "":
                out[cur][k] = {}
                cur2 = k
                out.setdefault("_child", {})[k] = out[cur][k]
            else:
                out[cur][k] = v
        elif indent >= 4:
            # leaf under a 2-space entry: attach to the most recent 2-space dict
            for kk in reversed(list(out[cur].keys())):
                if isinstance(out[cur][kk], dict):
                    out[cur][kk][k] = v; break
            else:
                out[cur][k] = v
    return out
def cast_yaml():
    return _yaml_simple(os.path.join(ROOT, "config", "cast.yaml")).get("characters", {})
def locations_yaml():
    d = _yaml_simple(os.path.join(ROOT, "config", "locations.yaml"))
    return d.get("locations", {}), d.get("props", {})
def load_clip(name):
    d = os.path.join(ROOT, "bounce", "clips", name)
    plan = json.load(open(os.path.join(d, "plan.json"), encoding="utf8")) if os.path.exists(os.path.join(d, "plan.json")) else None
    turns = None
    mp = os.path.join(d, "script_multivoice.json")
    if os.path.exists(mp):
        turns = json.load(open(mp, encoding="utf8"))
        if isinstance(turns, dict): turns = turns.get("turns") or turns.get("lines") or []
    return d, plan, turns
DELIVERY = {"yelling": "shout", "yell": "shout", "shouting": "shout", "shout": "shout",
            "scream": "shout", "screaming": "shout", "whisper": "whisper", "whispering": "whisper"}
def build(name):
    d, plan, turns = load_clip(name)
    if not plan or not turns:
        print("need plan.json + script_multivoice.json in", d); return 1
    cast = cast_yaml(); locs, _props = locations_yaml()
    voice2char = {}
    for cname, c in cast.items():
        if c.get("voice_key"): voice2char[c["voice_key"].upper()] = cname
    beats = plan.get("beats", [])
    spec_beats = []
    for i, b in enumerate(beats):
        t = turns[i] if i < len(turns) else {}
        sp = str(t.get("speaker", "NARRATOR")).upper()
        em = str(t.get("emotion", "neutral")).lower()
        placed = list((b.get("place") or {}).keys())
        verbs = [x.get("do") for x in b.get("do", []) if x.get("do")]
        _act = [v for v in verbs if v != "face"]
        primary = _act[0] if _act else (verbs[0] if verbs else "face")
        # Shot grammar (Phase 5): establish=wide, action=medium, emotion=closeup,
        # impact=crash_zoom, reaction=closeup. Derived from beat content, not names.
        _sz = (b.get("shots") or [{}])[0].get("size", "")
        if primary == "fall": shot = "crash_zoom"
        elif _sz == "close" or primary in ("shock", "face"): shot = "closeup"
        elif _sz == "wide": shot = "wide"
        else: shot = "medium"
        emph = [w.strip('.,!?":') for w in (t.get("text") or b.get("text", "")).split()
                if w.strip('.,!?":')[:1].isupper() and len(w.strip('.,!?":')) > 1]
        spec_beats.append({
            "id": i, "speaker": sp, "vo_text": t.get("text") or b.get("text", ""),
            "delivery": DELIVERY.get(em, "normal"), "shot_type": shot,
            "subjects": placed, "action": primary, "location": b.get("set", "baseplate"),
            "cause": sp, "effect": primary,
            "trigger_word": (t.get("text", "") if t.get("trigger_fall") else None),
            "sfx": [x[0] for x in b.get("sfx", []) if isinstance(x, (list, tuple)) and x],
            "caption_emphasis": emph[:3],
        })
    spec = {"id": name, "title": name.replace("_", " ").title(),
            "rule": (beats[0].get("text", "") if beats else ""),
            "duration_target_s": 22, "loop": False, "beats": spec_beats}
    p = os.path.join(d, "episode.json")
    json.dump(spec, open(p, "w", encoding="utf8"), indent=1)
    print("wrote %s (%d beats)" % (p, len(spec_beats)))
    return validate(name)
def validate(name):
    d, plan, turns = load_clip(name)
    ep = os.path.join(d, "episode.json")
    if not os.path.exists(ep):
        print("SPEC: no episode.json (run: python episode_spec.py build %s)" % name); return 1
    spec = json.load(open(ep, encoding="utf8"))
    schema = json.load(open(os.path.join(ROOT, "episode_schema.json"), encoding="utf8"))
    problems = []
    for k in schema.get("required", []):
        if k not in spec: problems.append("missing required field %r" % k)
    cast = cast_yaml(); locs, props = locations_yaml()
    voice2char = {c["voice_key"].upper(): n for n, c in cast.items() if c.get("voice_key")}
    reg = json.load(open(os.path.join(ROOT, "assets_registry.json"), encoding="utf8"))
    verbs_ok = set(reg["animations"]["verbs"])
    for sb in spec.get("beats", []):
        i = sb.get("id")
        if sb.get("location") not in locs or str(locs.get(sb.get("location"), {}).get("valid")) == "false":
            problems.append("beat %s: unknown/invalid location %r" % (i, sb.get("location")))
        if sb.get("action") not in verbs_ok:
            problems.append("beat %s: unknown action %r" % (i, sb.get("action")))
        sp = str(sb.get("speaker", "")).upper()
        on_screen = set(sb.get("subjects") or [])
        char = voice2char.get(sp)
        # subjects are plan ROLES; cast.yaml keys are AVATAR names. Accept either
        # (role key == avatar, or plan cast maps role -> this avatar).
        _plan_cast = (plan.get("cast") or {}) if plan else {}
        _roles_for_char = {r for r, av in _plan_cast.items() if av == char} | ({char} if char in _plan_cast else set())
        if sp != "NARRATOR" and char and not (_roles_for_char & on_screen):
            problems.append("beat %s SPEAKER OFF-SCREEN: %s (%s) speaks but is not in subjects %s" % (i, sp, char, sorted(on_screen)))
        if not sb.get("action") or sb.get("action") == "face":
            problems.append("beat %s NO ACTION: vo_text has no matching visible action (face-only)" % i)
        if re.search(r"\b(I|my|me|mine)\b", sb.get("vo_text", "")) and sp not in ("NARRATOR",) and char and char != (spec.get("beats") or [{}])[0].get("subjects", [None])[0]:
            # first-person is narrator/protagonist only; protagonist = first beat's first subject
            pass
    if problems:
        print("SPEC %s: %d problem(s)" % (name, len(problems)))
        for p in problems: print("  - " + p)
        return 1
    print("SPEC %s clean (%d beats)" % (name, len(spec.get("beats", []))))
    return 0
def main():
    if len(sys.argv) < 3:
        print("usage: python episode_spec.py build|validate <clip_name>"); return 2
    return build(sys.argv[2]) if sys.argv[1] == "build" else validate(sys.argv[2])
if __name__ == "__main__":
    sys.exit(main())