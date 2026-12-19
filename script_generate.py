"""Phase 3 script generator + LLM critic (free Gemini API, graceful without a key).

    python script_generate.py "<one-line premise>" [--slug name] [--retries 3]

Writes bounce/clips/<slug>/script_multivoice.json ONLY after the critic passes
(every dimension >= 7) or retries are exhausted (best kept + scores recorded).
Template (fixed): hook w/ payoff in first 2s -> one rule (concealed loophole) ->
3 escalating beats (no repeats) -> midpoint twist -> punchline last line ->
end-card comment bait -> loop frame. Speakers/locations/props/actions restricted
to config/cast.yaml + config/locations.yaml + assets_registry.json. No episode
names are hardcoded here.
"""
import json, os, re, sys, urllib.request
ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
import settings
MODEL = "gemini-2.0-flash"
def gemini(prompt, want_json=True):
    key = settings.key("GEMINI_API_KEY")
    if not key: raise RuntimeError("no GEMINI_API_KEY in keys.env")
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.8, **({"responseMimeType": "application/json"} if want_json else {})}}
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent?key=%s" % (MODEL, key),
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=120).read())
    except urllib.error.HTTPError as e:
        raise RuntimeError("Gemini HTTP %d: %s" % (e.code, e.read()[:300].decode("utf8", "replace")))
    return r["candidates"][0]["content"]["parts"][0]["text"]
def _cast_lines():
    p = os.path.join(ROOT, "config", "cast.yaml")
    names = []
    if os.path.exists(p):
        for ln in open(p, encoding="utf8"):
            m = re.match(r"^  (\w+):", ln)
            if m: names.append(m.group(1))
    return ", ".join(names[:20]) or "(read config/cast.yaml)"
def _loc_lines():
    reg = json.load(open(os.path.join(ROOT, "assets_registry.json"), encoding="utf8"))
    return ", ".join(k for k, v in reg["locations"].items() if v.get("valid", True))
def gen_prompt(premise):
    return f"""Write a 20-second vertical Roblox comedy Short script.
Premise: {premise}

Return ONLY a JSON array of turns: [{{"speaker":"...","emotion":"...","text":"...","trigger_fall":false}}]
Rules:
- 45-55 spoken words total, first-person narration ONLY on NARRATOR. Character voices speak only direct dialogue to someone on screen.
- Speaker keys (uppercase): NARRATOR or a cast voice from: {_cast_lines()}
- Locations allowed: {_loc_lines()} (there is NO classroom set; school_front IS the bus-stop/street set).
- Structure: (1) hook showing/stating the payoff within 2 seconds. (2) ONE clear town rule, with its loophole CONCEALED at first. (3) THREE escalating beats (never repeat the same gag in the same place). (4) Midpoint twist revealing the loophole (must be logically sound, e.g. volume-triggered). (5) Punchline as the LAST line (callback/irony, resolves the opening). (6) Every speaker must be PRESENT in that scene. Every named reaction (stared/gasped) must be stageable with other characters present.
- Emotions only: deadpan, neutral, yelling, shout, scream, panicked, whisper, happy, joy, angry, annoyed, worried, scared, surprised, shock, smug, confused, sad, tired, excited, calm.
- trigger_fall=true ONLY on the exact shouted word that fires the rule. Whispered versions are false.
- Colon pause before trigger words: 'Coach shouted it: "Tommy!"' style. Preserve proper capitalization (I, names).
- Spoken SFX words (Thud!) allowed from NARRATOR only when that beat stages the impact."""
CRITIC = """Score this script 1-10 on: hook, escalation, payoff, clarity, visualizability.
Return ONLY JSON: {{"hook":n,"escalation":n,"payoff":n,"clarity":n,"visualizability":n,"note":"one sentence fix"}}
Script turns:
%s"""
def main():
    if len(sys.argv) < 2:
        print('usage: python script_generate.py "<premise>" [--slug name]'); return 2
    premise = sys.argv[1]
    slug = "ep_new"
    if "--slug" in sys.argv: slug = sys.argv[sys.argv.index("--slug") + 1]
    retries = 3
    if "--retries" in sys.argv: retries = int(sys.argv[sys.argv.index("--retries") + 1])
    if not settings.key("GEMINI_API_KEY"):
        print("SKIPPED: no GEMINI_API_KEY in keys.env. Add one (free tier: ai.google.dev) or paste a draft manually.")
        print("Prompt ready for manual paste:\n\n" + gen_prompt(premise)); return 0
    best, best_scores = None, None
    for attempt in range(retries):
        raw = gemini(gen_prompt(premise))
        try:
            turns = json.loads(raw[raw.index("["):raw.rindex("]") + 1])
        except Exception as e:
            print("attempt %d: unparseable JSON (%s)" % (attempt, e)); continue
        sc_raw = gemini(CRITIC % json.dumps(turns))
        try: scores = json.loads(sc_raw[sc_raw.index("{"):sc_raw.rindex("}") + 1])
        except Exception: scores = {}
        print("attempt %d scores: %s" % (attempt, scores))
        low = min((scores.get(k, 0) for k in ("hook", "escalation", "payoff", "clarity", "visualizability")), default=0)
        if best_scores is None or low > min(best_scores.values() or [0]):
            best, best_scores = turns, scores
        if low >= 7:
            break
    if not best:
        print("FAILED: no usable script after %d attempts" % retries); return 1
    d = os.path.join(ROOT, "bounce", "clips", slug); os.makedirs(os.path.join(d, "audio"), exist_ok=True)
    json.dump(best, open(os.path.join(d, "script_multivoice.json"), "w", encoding="utf8"), indent=1)
    open(os.path.join(d, "script.txt"), "w", encoding="utf8").write(" ".join(t["text"] for t in best if t.get("text")))
    json.dump({"premise": premise, "scores": best_scores}, open(os.path.join(d, "script_critic.json"), "w", encoding="utf8"), indent=1)
    print("wrote %s (%d turns, words=%d, scores=%s)" % (d, len(best), sum(len(t.get("text", "").split()) for t in best), best_scores))
    print("next: stage plan.json, then: python make_video.py voice %s" % slug)
    return 0
if __name__ == "__main__":
    sys.exit(main())