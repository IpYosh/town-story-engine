"""Multi-speaker dialogue pipeline: per-character voices with exact per-line sync.

    python audio_tools/multivoice.py <clip_dir> [--target 60] [--redo]

Input:  <clip>/script_multivoice.json =
        [{"speaker": "NARRATOR", "emotion": "deadpan", "text": "...", "trigger_fall": false}, ...]
        (also accepts {"turns": [...]} or {"lines": [...]})
Cast:   settings.json -> "voice" -> "cast": {"SPEAKER": {"voice_id": ..., "provider": "elevenlabs",
        "speed": 1.4, "pitch": 1.4, "stability": ..., "similarity_boost": ...}}
        Falls back to settings.json "voice" defaults, then CPU Edge voices.
Output: <clip>/audio/vo.wav (48kHz mono, same as vo_prep.py),
        <clip>/timings.json = {"words": [...], "times": [[s,e],...], "duration": ...}  (engine-compatible),
        <clip>/lines.json = [{"speaker","emotion","text","trigger_fall","start","end","word_start","word_end"}],
        <clip>/audio/turns/turn_NNN.wav (per-turn audio, kept for inspection).

Sync guarantee: each turn is generated, tidied, pitched/speeded and force-aligned
independently (pocketsphinx candidate, syllable-weight fallback), so word times
inside a turn are exact and turn boundaries are exact by construction.
"""
import json, os, re, subprocess, sys, urllib.request, wave
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.join(ROOT, "audio_tools"))
import settings  # noqa: E402
import narrate as N  # noqa: E402
from audio_tools import qwen_tts as Q
SR = N.SR
LEAD = 0.15
GAP_TURN = {"default": 0.18, "yell": 0.08}
EMOTION = {  # emotion -> (stability, similarity_boost, speed_mult, gap_after)
    "deadpan": (0.55, 0.80, 1.00, 0.18), "neutral": (0.50, 0.80, 1.00, 0.18),
    "yelling": (0.25, 0.90, 1.05, 0.10), "yell": (0.25, 0.90, 1.05, 0.10),
    "shouting": (0.25, 0.90, 1.05, 0.10), "shout": (0.25, 0.90, 1.05, 0.10),
    "scream": (0.20, 0.90, 1.10, 0.10), "screaming": (0.20, 0.90, 1.10, 0.10),
    "panicked": (0.32, 0.85, 1.15, 0.12), "panic": (0.32, 0.85, 1.15, 0.12),
    "whisper": (0.60, 0.70, 0.92, 0.18), "whispering": (0.60, 0.70, 0.92, 0.18),
    "happy": (0.42, 0.82, 1.05, 0.16), "joy": (0.38, 0.82, 1.08, 0.16),
    "angry": (0.30, 0.88, 1.08, 0.12), "annoyed": (0.38, 0.84, 1.02, 0.14),
    "worried": (0.42, 0.82, 1.03, 0.16), "scared": (0.32, 0.85, 1.12, 0.12),
    "surprised": (0.35, 0.85, 1.10, 0.12), "shock": (0.35, 0.85, 1.10, 0.12),
    "smug": (0.58, 0.78, 0.97, 0.18), "confused": (0.48, 0.80, 1.00, 0.16),
    "sad": (0.58, 0.78, 0.94, 0.20), "tired": (0.60, 0.75, 0.92, 0.20),
    "excited": (0.35, 0.85, 1.12, 0.12), "calm": (0.62, 0.75, 0.98, 0.18),
}
SHOUT_EMOTIONS = {"yelling", "yell", "shouting", "shout", "scream", "screaming"}
def shoutify(text):
    """Shout text formatting (Gemini QA): uppercase the shouted word(s) so TTS reads it loud.
    Applied ONLY to short trigger lines (<= 4 words) to avoid ALL-CAPS-everything reads."""
    words = text.split()
    if len(words) <= 4:
        return text.upper()
    return text
EDGE_FALLBACK = {"MOM": "en-US-JennyNeural", "MIA": "en-US-AvaNeural", "LEO": "en-US-EricNeural",
                 "TEACHER": "en-US-AriaNeural", "LUNCHLADY": "en-US-JennyNeural",
                 "PRINCIPAL": "en-US-ChristopherNeural", "DOCTOR": "en-GB-RyanNeural",
                 "DAD": "en-US-ChristopherNeural", "NARRATOR": "en-US-ChristopherNeural"}
SFX_WORDS = {"crash": "bodyfall", "thud": "thud", "bump": "hit_soft", "bang": "bodyfall",
             "boom": "bodyfall", "splat": "hit_soft", "whoosh": "whoosh"}
def _is_sfx_only(text):
    """A turn that is ONLY a sound effect word (e.g. 'Thud!'): never spoken, routed to SFX."""
    w = re.sub(r"[^a-z]", "", text.lower())
    return w in SFX_WORDS
def load_turns(clip):
    p = os.path.join(clip, "script_multivoice.json")
    d = json.load(open(p, encoding="utf8"))
    turns = d["turns"] if isinstance(d, dict) and "turns" in d else d["lines"] if isinstance(d, dict) and "lines" in d else d
    out = []
    for t in turns:
        text = re.sub(r"\s+", " ", str(t.get("text", ""))).strip()
        if text:
            out.append(dict(speaker=str(t.get("speaker", "NARRATOR")).upper().strip(),
                            qwen_voice=t.get("qwen_voice"), instruct=t.get("instruct"),
                            emotion=str(t.get("emotion", "neutral")).lower().strip(), text=text,
                            trigger_fall=bool(t.get("trigger_fall", False)),
                            sfx=str(t.get("sfx", "")).strip() or (SFX_WORDS[re.sub(r"[^a-z]", "", text.lower())] if _is_sfx_only(text) else "")))
    if not out:
        sys.exit("no dialogue turns in %s" % p)
    return out
def cast_for(speaker, cfg):
    """Merged per-speaker config: settings voice.cast[speaker] over voice defaults."""
    base = cfg.get("voice", {})
    cast = (base.get("cast") or {}).get(speaker) or {}
    prov = cast.get("provider") or base.get("provider", "kokoro")
    el_id = cast.get("elevenlabs_voice_id") or (cast.get("voice_id") if prov == "elevenlabs" else "") or base.get("elevenlabs_voice", "")
    vid = cast.get("voice_id") or (base.get("elevenlabs_voice") if prov == "elevenlabs" else base.get(prov + "_voice", ""))
    return dict(provider=prov, voice_id=str(vid).split(" ")[0], elevenlabs_id=str(el_id).split(" ")[0],
                speed=float(cast.get("speed", base.get("speed", 1.0))),
                pitch=float(cast.get("pitch", 1.0)), stability=cast.get("stability"), similarity=cast.get("similarity_boost", cast.get("similarity")))
def _read_wav_bytes(data):
    open_tmp = data
    return open_tmp
def _decode_to_array(path_or_bytes, tag):
    """mp3/wav bytes-or-path -> float32 mono array at SR (via ffmpeg)."""
    import tempfile
    is_bytes = isinstance(path_or_bytes, (bytes, bytearray))
    fd, tmp = tempfile.mkstemp(suffix=".mp3" if is_bytes else (os.path.splitext(path_or_bytes)[1] or ".wav"))
    try:
        if is_bytes:
            with os.fdopen(fd, "wb") as fh: fh.write(path_or_bytes)
        else:
            os.close(fd)
        wav = tmp + ".wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp if is_bytes else path_or_bytes, "-ar", str(SR), "-ac", "1", wav], check=True)
        f = wave.open(wav); a = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768; f.close()
        return a
    finally:
        for p in (tmp, tmp + ".wav"):
            if os.path.exists(p): os.remove(p)
def synth_elevenlabs(text, voice_id, stability, similarity, speed):
    key = settings.key("ELEVENLABS_API_KEY")
    if not key: raise RuntimeError("no ELEVENLABS_API_KEY in keys.env")
    vs = dict(stability=stability, similarity_boost=similarity, speed=max(0.7, min(1.2, speed)))
    req = urllib.request.Request("https://api.elevenlabs.io/v1/text-to-speech/%s" % voice_id,
        data=json.dumps(dict(text=text, model_id="eleven_multilingual_v2", voice_settings=vs)).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    try:
        data = urllib.request.urlopen(req, timeout=300).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("ElevenLabs HTTP %d: %s" % (e.code, e.read()[:300].decode("utf8", "replace")))
    return _decode_to_array(data, "el")
def synth_edge(text, voice, speed):
    import asyncio, tempfile
    import edge_tts
    fd, tmp = tempfile.mkstemp(suffix=".mp3"); os.close(fd)
    try:
        rate = "%+d%%" % round((float(speed) - 1.0) * 100)
        asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(tmp))
        if os.path.getsize(tmp) < 2000: raise RuntimeError("Edge returned empty audio")
        return _decode_to_array(tmp, "edge")
    finally:
        if os.path.exists(tmp): os.remove(tmp)
_KOKORO = {}
KOKORO_DIR = os.path.join(os.path.expanduser("~"), ".cache", "kokoro")
KOKORO_FILES = {"kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
                "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"}
def _kokoro_model():
    if "m" in _KOKORO: return _KOKORO["m"]
    os.makedirs(KOKORO_DIR, exist_ok=True)
    for name, url in KOKORO_FILES.items():
        dst = os.path.join(KOKORO_DIR, name)
        if not os.path.exists(dst):
            print("downloading Kokoro model %s (one time)..." % name)
            urllib.request.urlretrieve(url, dst + ".part"); os.replace(dst + ".part", dst)
    from kokoro_onnx import Kokoro
    _KOKORO["m"] = Kokoro(os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx"), os.path.join(KOKORO_DIR, "voices-v1.0.bin"))
    return _KOKORO["m"]
KOKORO_FALLBACK = {"MOM": "af_heart", "MIA": "af_bella", "LEO": "am_puck", "TEACHER": "af_nicole",
                   "LUNCHLADY": "af_heart", "PRINCIPAL": "bm_george", "DOCTOR": "am_michael",
                   "DAD": "am_michael", "NARRATOR": "am_adam", "BELLA": "af_bella", "NOAH": "am_puck",
                   "COACH": "am_adam", "TOMMY": "am_puck", "NANA": "af_nicole", "MSROSE": "af_heart"}
def synth_kokoro(text, voice, speed):
    samples, sr = _kokoro_model().create(text, voice=voice, speed=float(max(0.7, min(1.5, speed))), lang="en-us")
    a = np.asarray(samples, dtype=np.float32)
    if sr != SR:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        try:
            w = wave.open(tmp, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
            return _decode_to_array(tmp, "kokoro")
        finally:
            if os.path.exists(tmp): os.remove(tmp)
    return a
def synth_chatterbox(text, voice, speed):
    """Chatterbox Turbo turn -> float32 mono at SR. voice = ref name/path/'default' (built-in)."""
    import make_voice as MV
    model = MV._chatterbox_model()
    ref = MV._chatterbox_ref(voice or "default")
    sr = int(model.sr)
    gap = np.zeros(int(0.18 * sr), dtype=np.float32)
    pieces = []
    for i, chunk in enumerate(MV._chatterbox_chunks(text)):
        wav = model.generate(chunk, audio_prompt_path=ref)
        try:
            a = wav.squeeze(0).detach().cpu().numpy()
        except Exception:
            a = np.asarray(wav).reshape(-1)
        a = np.asarray(a, dtype=np.float32).reshape(-1)
        if i:
            pieces.append(gap.copy())
        pieces.append(a)
    a = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    if sr != SR:
        import tempfile
        fd, tmp = tempfile.mkstemp(suffix=".wav"); os.close(fd)
        try:
            w = wave.open(tmp, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
            w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
            a = _decode_to_array(tmp, "chatterbox")
        finally:
            if os.path.exists(tmp): os.remove(tmp)
    try:
        spd = float(speed or 1.0)
    except Exception:
        spd = 1.0
    if abs(spd - 1.0) > 0.02:  # Turbo has no speed knob: pitch-preserving tempo change
        a = fx_chain(a, SR, "atempo=%.4f" % max(0.5, min(2.0, spd)))
    return a
def pitch_shift(a, sr, factor):
    """Pitch-only shift (factor>1 = higher/younger): asetrate raises pitch but also
    shortens the clip, so atempo=1/factor stretches it back — same spoken duration,
    higher pitch. The voice is NOT sped up."""
    if abs(factor - 1.0) < 0.01: return a
    import tempfile
    fd, tin = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    tout = tin + ".out.wav"
    try:
        w = wave.open(tin, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tin, "-filter:a",
                        "asetrate=%d,aresample=%d,atempo=%.4f" % (int(sr * factor), sr, 1.0 / factor), tout], check=True)
        f = wave.open(tout); b = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768; f.close()
        return b
    finally:
        for p in (tin, tout):
            if os.path.exists(p): os.remove(p)
def fx_chain(a, sr, chain):
    """Apply an ffmpeg filter chain string to a float32 mono array at sr (Gemini FX spec)."""
    if not chain: return a
    import tempfile
    fd, tin = tempfile.mkstemp(suffix=".wav"); os.close(fd)
    tout = tin + ".fx.wav"
    try:
        w = wave.open(tin, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tin, "-filter:a", chain, tout], check=True)
        f = wave.open(tout); b = np.frombuffer(f.readframes(f.getnframes()), np.int16).astype(np.float32) / 32768; f.close()
        return b if len(b) else a
    finally:
        for p in (tin, tout):
            if os.path.exists(p): os.remove(p)
def turn_fx(turn, cfg):
    """Per-turn FX chain (Gemini spec 2026-12-13):
    NARRATOR: punchy Shorts chain (highpass 90 + presence treble + gentle compression).
    PRINCIPAL / intercom: PA bandpass (450-2800 Hz). whisper: -10dB + highpass (hushed).
    Shouts: +2dB gain + short room reverb on top of the speaker chain
    (pitch +5% handled in synth_turn). Whispers: -10dB + close-mic presence lift."""
    sp, em = turn["speaker"], turn["emotion"]
    if em in ("whisper", "whispering"):
        return "highpass=f=300,treble=g=3:f=6000,volume=-10dB"
    if sp == "PRINCIPAL" or em in ("announcement", "pa", "megaphone"):
        base = "highpass=f=450,lowpass=f=2800,acompressor=threshold=-16dB:ratio=4"
        return base + ",volume=+2dB,aecho=0.8:0.7:40:0.25" if em in SHOUT_EMOTIONS else base
    if sp == "NARRATOR":
        base = "highpass=f=90,treble=g=4:f=3500,acompressor=threshold=-18dB:ratio=3"
        return base + ",volume=+2dB,aecho=0.8:0.7:40:0.25" if em in SHOUT_EMOTIONS else base
    return "volume=+2dB,highpass=f=80,aecho=0.8:0.7:40:0.25" if em in SHOUT_EMOTIONS else "highpass=f=80"
def synth_turn(turn, cfg):
    """One turn -> tidied float32 array at SR with its character styling applied."""
    if turn.get("sfx") and _is_sfx_only(turn["text"]):
        return np.zeros(int(0.45 * SR), dtype=np.float32)  # silent beat; real impact comes from sfx.json routing in make()
    c = cast_for(turn["speaker"], cfg)
    stab_d, sim_d, spd_m, _gap = EMOTION.get(turn["emotion"], EMOTION["neutral"])
    stability = float(c["stability"]) if c["stability"] is not None else stab_d
    similarity = float(c["similarity"]) if c["similarity"] is not None else sim_d
    speed = c["speed"] * spd_m
    text = turn["text"]
    if turn["emotion"] in SHOUT_EMOTIONS:
        text = shoutify(text)
        speed = speed * 1.05  # +5% pitch/energy on shouts (elevenlabs speed param, clamped later)
    if turn["speaker"] == "NARRATOR" and turn["emotion"] in ("whisper", "whispering"):
        text = text  # narrator whispering Leo's name: same voice, quieter styling below
    a = None; used = None
    if c["provider"] == "chatterbox":
        order = ["chatterbox", "kokoro", "elevenlabs", "edge"]
    else:
        order = [c["provider"]] + [p for p in ("kokoro", "elevenlabs", "edge") if p != c["provider"]]
    for i, prov in enumerate(order):
        try:
            if prov == "elevenlabs":
                vid = (c["voice_id"] if i == 0 and c["provider"] == "elevenlabs" else c.get("elevenlabs_id")) or (cfg.get("voice", {}).get("elevenlabs_voice") or settings.load()["voice"].get("elevenlabs_voice", ""))
                if not vid: continue
                a = synth_elevenlabs(text, vid, stability, similarity, speed); used = "elevenlabs/%s" % vid[:8]
            elif prov == "kokoro":
                v = (c["voice_id"] if i == 0 else KOKORO_FALLBACK.get(turn["speaker"], "am_adam"))
                a = synth_kokoro(text, v, speed); used = "kokoro/%s" % v
            elif prov == "chatterbox":
                v = ((c["voice_id"] if i == 0 else "default") or "default")
                a = synth_chatterbox(text, v, speed); used = "chatterbox/%s" % v
            elif prov == "edge":
                v = EDGE_FALLBACK.get(turn["speaker"], "en-US-ChristopherNeural") if i else (c["voice_id"] or EDGE_FALLBACK.get(turn["speaker"], "en-US-ChristopherNeural"))
                a = synth_edge(text, v, speed); used = "edge/%s" % v
            if a is not None and len(a) > int(0.05 * SR): break
        except Exception as e:  # noqa: BLE001
            print("  turn voice %s failed (%s: %s), trying next" % (prov, turn["speaker"], e))
            a = None
    if a is None: sys.exit("no voice could be made for %s turn: %r" % (turn["speaker"], turn["text"][:60]))
    a = N.tidy(a, SR, max_pause=0.22)
    if c["pitch"] and abs(c["pitch"] - 1.0) >= 0.01:
        a = pitch_shift(a, SR, c["pitch"]); a = N.tidy(a, SR, max_pause=0.22)
    a = fx_chain(a, SR, turn_fx(turn, cfg))
    a = N.tidy(a, SR, max_pause=0.22)
    turn["_voice_used"] = used
    return a
def qwen_turns(turns, cfg, adir, redo=False):
    """Generate one batch in model order, then let make() align it in story order."""
    indices, jobs = [], []
    base = cfg["voice"]
    for i, turn in enumerate(turns):
        if turn.get("sfx") and _is_sfx_only(turn["text"]):
            continue
        who = turn["speaker"]
        cast = (base.get("cast") or {}).get(who, {})
        voice = (turn.get("qwen_voice") or cast.get("qwen_voice")
                 or (base.get("qwen_voice") if who == "NARRATOR" else None)
                 or Q.CAST.get(who, "ryan"))
        note = turn.get("instruct") or cast.get("qwen_instruct") or turn["emotion"]
        indices.append(i)
        jobs.append((turn["text"], voice, note))
    result = {}
    if not jobs:
        return result
    wavs = Q.batch(jobs, os.path.join(adir, "qwen_cache"), redo)
    for i, job, wav in zip(indices, jobs, wavs):
        turn = turns[i]
        turn["_voice_used"] = "qwen/" + job[1]
        samples = N.tidy(Q.at_rate(wav, SR), SR, max_pause=.45)
        result[i] = fx_chain(samples, SR, turn_fx(turn, cfg))
    return result


def make(clip, target=None, provider=None, redo=False):
    cfg = settings.load()
    turns = load_turns(clip)
    adir = os.path.join(clip, "audio"); tdir = os.path.join(adir, "turns"); os.makedirs(tdir, exist_ok=True)
    align = N.aligner()
    rendered = {}
    base = cfg["voice"]
    if Q.selected(provider) or (not provider and Q.selected(base.get("provider"))):
        try:
            rendered = qwen_turns(turns, cfg, adir, redo)
        except Q.QwenError as exc:
            sys.exit(f"{exc} Resume when ready or select another provider.")
    elif provider:
        for who in {t["speaker"] for t in turns}:
            cast = base.setdefault("cast", {}).setdefault(who, {})
            previous = cast.get("provider") or base.get("provider")
            if provider == "elevenlabs":
                cast["voice_id"] = cast_for(who, cfg)["elevenlabs_id"]
            elif previous != provider:
                fallback = {"edge": EDGE_FALLBACK, "kokoro": KOKORO_FALLBACK}.get(provider, {})
                cast["voice_id"] = fallback.get(who) or base.get(provider + "_voice", "")
            cast["provider"] = provider
    pieces, words_all, times_all, lines = [], [], [], []
    sfx_events = []  # [t, sample_name, gain] for SFX-only turns (never spoken) + trigger-fall impacts
    pos = LEAD
    pieces.append(np.zeros(int(LEAD * SR), dtype=np.float32))
    for idx, turn in enumerate(turns):
        toks = turn["text"].split()
        a = rendered[idx] if idx in rendered else synth_turn(turn, cfg)
        dur = len(a) / SR
        is_sfx = bool(turn.get("sfx")) and _is_sfx_only(turn["text"])
        if is_sfx:
            sfx_events.append([round(pos + 0.05, 3), turn["sfx"], 0.9])
        if turn["trigger_fall"]:
            sfx_events.append([round(pos + 0.05, 3), "bodyfall", 0.8])
        T = N.fill(align(a, toks), toks, dur)
        w0 = len(words_all)
        if is_sfx:
            # word exists for staging/caption shape but carries no speech timing:
            # give it the silent-beat slot so downstream word indices stay aligned.
            for tok in toks:
                words_all.append(tok); times_all.append([round(pos, 3), round(pos + dur, 3)])
        else:
            for tok, (s, e) in zip(toks, T):
                words_all.append(tok); times_all.append([round(pos + s, 3), round(pos + e, 3)])
        fade = int(0.004 * SR)
        if len(a) > fade * 2: a[:fade] *= np.linspace(0, 1, fade); a[-fade:] *= np.linspace(1, 0, fade)
        tpath = os.path.join(tdir, "turn_%03d.wav" % idx)
        w = wave.open(tpath, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
        lines.append(dict(speaker=turn["speaker"], emotion=turn["emotion"], text=turn["text"],
                          trigger_fall=turn["trigger_fall"], sfx=turn.get("sfx", ""), voice_used=turn.get("_voice_used", "sfx-silent" if is_sfx else ""),
                          start=round(pos, 3), end=round(pos + dur, 3), word_start=w0, word_end=len(words_all)))
        gap = EMOTION.get(turn["emotion"], EMOTION["neutral"])[3]
        if idx < len(turns) - 1:
            pieces.append(a); pieces.append(np.zeros(int(gap * SR), dtype=np.float32)); pos += dur + gap
        else:
            pieces.append(a); pos += dur
        print("turn %d %s/%s %.2fs words %d-%d: %r" % (idx, turn["speaker"], turn["emotion"], dur, w0, len(words_all), turn["text"][:60]))
    audio = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    # end buffer: never cut off mid-word / before the final fall lands (Gemini QA)
    audio = np.concatenate([audio, np.zeros(int(0.9 * SR), dtype=np.float32)])
    # global speed-up to target (uniform, keeps relative sync; per-turn styling already applied)
    total = len(audio) / SR
    if target and total > target * 1.02:
        k = min(1.25, total / float(target))
        import tempfile
        fd, tin = tempfile.mkstemp(suffix=".wav"); os.close(fd); tout = os.path.join(adir, "vo.wav")
        w = wave.open(tin, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tin, "-filter:a", "atempo=%.4f" % k, "-ar", "48000", "-ac", "1", tout], check=True)
        os.remove(tin)
        times_all = [[round(s / k, 3), round(e / k, 3)] for s, e in times_all]
        for L in lines: L["start"] = round(L["start"] / k, 3); L["end"] = round(L["end"] / k, 3)
        sfx_events = [[round(t / k, 3), n, g] for t, n, g in sfx_events]
        print("global speed x%.3f to hit target %.1fs" % (k, target))
    else:
        from scipy.signal import resample_poly
        peak = np.abs(audio).max() or 1
        a48 = resample_poly(np.asarray(audio, dtype=np.float32) / peak * 0.89, 2, 1)
        w = wave.open(os.path.join(adir, "vo.wav"), "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes((np.clip(a48, -1, 1) * 32767).astype(np.int16).tobytes()); w.close()
    dur = len(audio) / SR
    json.dump(dict(words=words_all, times=times_all, duration=round(dur, 3)), open(os.path.join(clip, "timings.json"), "w", encoding="utf8"), indent=0)
    json.dump(lines, open(os.path.join(clip, "lines.json"), "w", encoding="utf8"), indent=1)
    json.dump(sorted(sfx_events), open(os.path.join(clip, "sfx_turns.json"), "w", encoding="utf8"), indent=0)
    # Phase 4 artifact: per-word timestamps the renderer/captions/SFX all trigger from.
    wt = []
    for L in lines:
        for wi in range(L["word_start"], L["word_end"]):
            wt.append({"word": words_all[wi], "start": times_all[wi][0], "end": times_all[wi][1],
                       "speaker": L["speaker"], "emotion": L["emotion"], "turn": lines.index(L) if False else None})
    for idx, L in enumerate(lines):
        for wi in range(L["word_start"], L["word_end"]):
            wt[wi]["turn"] = idx
    json.dump(wt, open(os.path.join(clip, "word_timestamps.json"), "w", encoding="utf8"), indent=0)
    json.dump(dict(text=" ".join(words_all)), open(os.path.join(clip, "script_from_turns.json"), "w", encoding="utf8"))
    nf = sum(1 for L in lines if L["trigger_fall"])
    print("multivoice: %d turns, %d words, %.2fs (+0.9s end buffer), %d trigger_fall, %d sfx events -> vo.wav + timings.json + lines.json + sfx_turns.json + word_timestamps.json" % (len(lines), len(words_all), dur, nf, len(sfx_events)))
    return lines
def main():
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("clip"); ap.add_argument("--target", type=float, default=None); ap.add_argument("--redo", action="store_true")
    ap.add_argument("--provider", choices=["qwen", "qwen3-tts", "elevenlabs", "kokoro", "edge", "chatterbox"])
    a = ap.parse_args()
    make(a.clip, a.target, a.provider, a.redo)
if __name__ == "__main__":
    main()
