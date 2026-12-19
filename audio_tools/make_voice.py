"""Make the narration for a video: <clip>/audio/vo_raw.(mp3|wav), from the clip's script.txt.

    python audio_tools/make_voice.py <clip_dir>                 use the voice picked in settings.json
    python audio_tools/make_voice.py <clip_dir> --provider kokoro --voice am_puck
    python audio_tools/make_voice.py --list [provider]          show some voices you can pick

Voice providers (pick one with --provider):
    qwen        Colab Qwen3-TTS. Automatic when QWEN_TTS_URL is set.

    edge        FREE. Microsoft's online voices (no account, no key). Needs internet.     (default)
    kokoro      FREE. Runs on your own computer, works offline. Downloads ~340 MB the first time.
    chatterbox  FREE. Chatterbox Turbo: a realistic voice on your own computer, works offline.
                Copies a voice from a short recording (5-15 seconds in assets/voices/), or
                uses its built-in voice. Downloads ~1-2 GB the first time.
    elevenlabs  The best voices. Needs an ElevenLabs key in keys.env (free plan: about 10 minutes a month).

If the picked one fails, the free ones are tried next, so you always get a voice.
"""
import argparse
import asyncio
import json
import os
import re
import sys
import tempfile
from pathlib import Path
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import settings  # noqa: E402
from audio_tools import qwen_tts as Q

DEFAULT_VOICE = {"qwen": "adam", "edge": "en-US-AndrewNeural", "kokoro": "am_puck", "chatterbox": "default", "elevenlabs": "TX3LPaxmHKxFdv7VOQHJ"}
SOME_VOICES = {
    "qwen": Q.VOICES,
    "edge": ["en-US-AndrewNeural (young man, default)", "en-US-BrianNeural (relaxed man)",
             "en-US-ChristopherNeural (deep man)", "en-US-EricNeural (bright man)", "en-US-AvaNeural (young woman)",
             "en-US-JennyNeural (friendly woman)", "en-US-AnaNeural (kid girl)", "en-GB-RyanNeural (British man)",
             "...all of them: python -m edge_tts --list-voices"],
    "kokoro": ["am_puck (young man, default)", "am_michael (man)", "am_adam (deep man)", "am_echo (man)",
               "af_heart (woman)", "af_bella (woman)", "af_nicole (soft woman)", "bm_george (British man)"],
    "chatterbox": ["default (built-in Turbo voice, no recording needed)",
                   "any name = assets/voices/<name>.wav (your recording: 5-15 seconds, one clear voice)",
                   "or a full path to a .wav file. Set \"chatterbox_ref\" in settings.json for the normal chatterbox voice."],
    "elevenlabs": ["TX3LPaxmHKxFdv7VOQHJ (Liam, default)", "pNInz6obpgDQGcFmaJgB (Adam)",
                   "ErXwobaYiN019PkySvjV (Antoni)", "...or paste any voice id from elevenlabs.io/app/voice-library"],
}
KOKORO_DIR = os.path.join(os.path.expanduser("~"), ".cache", "kokoro")
KOKORO_FILES = {
    "kokoro-v1.0.onnx": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx",
    "voices-v1.0.bin": "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin",
}
CHATTERBOX_REF_DIR = os.path.join(ROOT, "assets", "voices")


def edge(text, voice, speed, out_dir):
    import edge_tts
    rate = "%+d%%" % round((speed - 1.0) * 100)
    path = os.path.join(out_dir, "vo_raw.mp3")
    asyncio.run(edge_tts.Communicate(text, voice, rate=rate).save(path))
    if os.path.getsize(path) < 2000:
        raise RuntimeError("Microsoft sent back an empty voice file")
    return path


def kokoro_ready():
    return all(os.path.exists(os.path.join(KOKORO_DIR, f)) for f in KOKORO_FILES)


def kokoro_download():
    os.makedirs(KOKORO_DIR, exist_ok=True)
    for name, url in KOKORO_FILES.items():
        dst = os.path.join(KOKORO_DIR, name)
        if not os.path.exists(dst):
            print("downloading the free Kokoro voice model (%s, one time only)..." % name)
            urllib.request.urlretrieve(url, dst + ".part")
            os.replace(dst + ".part", dst)


def kokoro(text, voice, speed, out_dir):
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    kokoro_download()
    tts = Kokoro(os.path.join(KOKORO_DIR, "kokoro-v1.0.onnx"), os.path.join(KOKORO_DIR, "voices-v1.0.bin"))
    samples, sr = tts.create(text, voice=voice, speed=float(speed), lang="en-us")
    path = os.path.join(out_dir, "vo_raw.wav")
    sf.write(path, np.asarray(samples, dtype=np.float32), sr)
    return path


_CHATTERBOX = {}


def chatterbox_ready():
    try:
        import chatterbox.tts_turbo  # noqa: F401
        return True
    except Exception:
        return False


def _chatterbox_device(cfg=None):
    cfg = cfg or settings.load().get("voice", {})
    want = str(cfg.get("chatterbox_device", "auto")).lower()
    if want in ("cpu", "cuda", "mps"):
        return want
    try:
        import torch
        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


def _chatterbox_model(device=None):
    if "m" in _CHATTERBOX and (device is None or _CHATTERBOX.get("device") == device):
        return _CHATTERBOX["m"]
    _chatterbox_patch_perth()
    from chatterbox.tts_turbo import ChatterboxTurboTTS
    dev = device or _chatterbox_device()
    print("loading Chatterbox Turbo on %s (first time downloads ~1-2 GB)..." % dev)
    _CHATTERBOX["m"] = ChatterboxTurboTTS.from_pretrained(device=dev)
    _CHATTERBOX["device"] = dev
    return _CHATTERBOX["m"]


def _chatterbox_patch_perth():
    """Make the installed perth watermarker usable by chatterbox-tts 0.1.7.

    On modern setuptools (>=81) pkg_resources is gone, so
    perth.perth_net fails to import and perth.PerthImplicitWatermarker ends
    up as None (chatterbox then crashes calling it). Provide a tiny
    pkg_resources shim (resource_filename via importlib.resources) before
    importing perth.perth_net, then alias the real class into place.
    Watermarking stays ON; this only repairs the import path."""
    try:
        import perth
    except Exception:
        return
    if getattr(perth, "PerthImplicitWatermarker", None) is not None:
        return
    # 1) pkg_resources shim (only if the real one is missing)
    try:
        import pkg_resources  # noqa: F401
    except Exception:
        try:
            import importlib.resources as _ir
            import types as _types
            shim = _types.ModuleType("pkg_resources")

            def _resource_filename(package, resource):
                ref = _ir.files(package)
                for part in str(resource).replace("\\", "/").split("/"):
                    if part:
                        ref = ref.joinpath(part)
                return str(ref)

            shim.resource_filename = _resource_filename
            sys.modules.setdefault("pkg_resources", shim)
        except Exception:
            pass
    # 2) import the submodule that holds the real class
    try:
        import perth.perth_net as _pn
        for attr in ("PerthImplicitWatermarker", "ImplicitWatermarker", "Watermarker"):
            cand = getattr(_pn, attr, None)
            if isinstance(cand, type):
                perth.PerthImplicitWatermarker = cand
                return
    except Exception:
        pass
    # 3) last resort: scan submodules for the class
    real = None
    for modname in ("perth", "perth.watermarker", "perth.perth", "perth.models"):
        try:
            mod = __import__(modname, fromlist=["x"])
        except Exception:
            continue
        for attr in ("PerthImplicitWatermarker", "ImplicitWatermarker", "Watermarker"):
            cand = getattr(mod, attr, None)
            if isinstance(cand, type):
                real = cand
                break
        if real:
            break
    if real is None:
        try:
            import pkgutil
            import importlib
            for mi in pkgutil.walk_packages(perth.__path__, prefix="perth."):
                try:
                    mod = importlib.import_module(mi.name)
                except Exception:
                    continue
                for attr in ("PerthImplicitWatermarker", "ImplicitWatermarker", "Watermarker"):
                    cand = getattr(mod, attr, None)
                    if isinstance(cand, type):
                        real = cand
                        break
                if real:
                    break
        except Exception:
            pass
    if real is not None:
        try:
            perth.PerthImplicitWatermarker = real
        except Exception:
            pass


def _chatterbox_ref(voice):
    """Voice name/path -> reference wav path, or None for Turbo's built-in voice."""
    cfg = settings.load().get("voice", {})
    v = (voice or "").strip()
    if not v or v == "default":
        v = str(cfg.get("chatterbox_ref", "") or "").strip()
        if not v or v == "default":
            return None
    if v.lower().endswith((".wav", ".mp3", ".flac")) or os.path.sep in v or (len(v) > 2 and v[1] == ":"):
        path = v if os.path.isabs(v) else os.path.join(ROOT, v)
        if os.path.exists(path):
            return path
        raise RuntimeError("chatterbox voice clip not found: %s (put a 5-15 second recording in assets/voices/)" % v)
    for ext in (".wav", ".mp3", ".flac"):
        path = os.path.join(CHATTERBOX_REF_DIR, v + ext)
        if os.path.exists(path):
            return path
    raise RuntimeError("no chatterbox voice called %r: add assets/voices/%s.wav "
                       "(5-15 seconds, one clear voice), or use the built-in 'default' voice" % (v, v))


def _chatterbox_chunks(text):
    """Split long text into sentence-sized chunks (Turbo truncates very long input)."""
    sentences = [s.strip() for s in re.findall(r"[^.!?]+[.!?]+[\"'”)]*|[^.!?]+$", text) if s.strip()]
    chunks = []
    for s in sentences:
        if len(s) <= 350:
            chunks.append(s)
            continue
        cur = ""
        for part in re.split(r"(?<=[,;])\s+", s):
            if cur and len(cur) + 1 + len(part) > 350:
                chunks.append(cur.strip())
                cur = part
            else:
                cur = (cur + " " + part).strip()
        if cur:
            chunks.append(cur.strip())
    return chunks or [text.strip()]


def chatterbox(text, voice, speed, out_dir):
    import numpy as np
    import soundfile as sf
    model = _chatterbox_model()
    ref = _chatterbox_ref(voice)
    if ref:
        info = sf.info(ref)
        secs = info.frames / float(info.samplerate or 1)
        if secs <= 5.0:
            raise RuntimeError("chatterbox voice clip %s is only %.1f seconds: Turbo needs more than "
                               "5 seconds (use 10-15 seconds of one clear voice)" % (ref, secs))
        print("chatterbox turbo copying voice from %s" % ref)
    sr = int(model.sr)
    pieces = []
    gap = np.zeros(int(0.25 * sr), dtype=np.float32)
    fade = int(0.004 * sr)
    for i, chunk in enumerate(_chatterbox_chunks(text)):
        wav = model.generate(chunk, audio_prompt_path=ref)
        try:
            a = wav.squeeze(0).detach().cpu().numpy()
        except Exception:
            a = np.asarray(wav).reshape(-1)
        a = np.asarray(a, dtype=np.float32).reshape(-1)
        if len(a) > fade * 2:
            a[:fade] *= np.linspace(0, 1, fade)
            a[-fade:] *= np.linspace(1, 0, fade)
        if i:
            pieces.append(gap.copy())
        pieces.append(a)
    audio = np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)
    path = os.path.join(out_dir, "vo_raw.wav")
    try:
        spd = float(speed or 1.0)
    except Exception:
        spd = 1.0
    if abs(spd - 1.0) > 0.02:  # Turbo has no speed knob: pitch-preserving tempo change
        import subprocess
        import tempfile
        spd = max(0.5, min(2.0, spd))
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        try:
            sf.write(tmp, audio, sr)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", tmp,
                            "-filter:a", "atempo=%.4f" % spd, path], check=True)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
    else:
        sf.write(path, audio, sr)
    return path


def elevenlabs(text, voice, speed, out_dir):
    key = settings.key("ELEVENLABS_API_KEY")
    if not key:
        raise RuntimeError("no ELEVENLABS_API_KEY in keys.env")
    req = urllib.request.Request(
        "https://api.elevenlabs.io/v1/text-to-speech/%s" % voice,
        data=json.dumps(dict(text=text, model_id="eleven_multilingual_v2",
                             voice_settings=dict(stability=0.45, similarity_boost=0.8,
                                                 speed=max(0.7, min(1.2, speed))))).encode(),
        headers={"xi-api-key": key, "Content-Type": "application/json", "Accept": "audio/mpeg"})
    path = os.path.join(out_dir, "vo_raw.mp3")
    try:
        data = urllib.request.urlopen(req, timeout=300).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError("ElevenLabs said no (HTTP %d): %s" % (e.code, e.read()[:300].decode("utf8", "replace")))
    open(path, "wb").write(data)
    return path


def qwen(text, voice, speed, out_dir, instruct="", redo=False):
    import numpy as np
    import soundfile as sf
    lines = Q.split_script(text)
    if not lines:
        raise Q.QwenError("The narration script is empty.")
    raw = Q.batch([(line, voice, instruct) for line in lines],
                  Path(out_dir).parent / "qwen_cache", redo)
    output = Path(out_dir) / "vo_raw.wav"
    if len(raw) == 1:
        output.write_bytes(raw[0])
    else:
        rate = Q.decode(raw[0])[1]
        with sf.SoundFile(output, mode="w", samplerate=rate, channels=1, subtype="PCM_16") as dest:
            for i, wav in enumerate(raw):
                if i:
                    dest.write(np.zeros(round(rate * .18)))
                dest.write(Q.at_rate(wav, rate))
    return str(output)


PROVIDERS = dict(qwen=qwen, edge=edge, kokoro=kokoro, chatterbox=chatterbox, elevenlabs=elevenlabs)


def make(clip, provider=None, voice=None, speed=None, instruct=None, redo=False):
    cfg = settings.load()["voice"]
    provider = "qwen" if Q.selected(provider) else provider or cfg.get("provider", "edge")
    if provider == "qwen3-tts":
        provider = "qwen"
    speed = float(speed or cfg.get("speed", 1.1))
    text = open(os.path.join(clip, "script.txt"), encoding="utf8").read().strip()
    out_dir = os.path.join(clip, "audio")
    os.makedirs(out_dir, exist_ok=True)
    order = [provider] if provider == "qwen" else [provider] + [p for p in ("edge", "kokoro") if p != provider]
    for i, p in enumerate(order):
        v = (voice or cfg.get(p + "_voice")) if i == 0 else cfg.get(p + "_voice")
        v = (v or DEFAULT_VOICE[p]).split(" ")[0]
        try:
            with tempfile.TemporaryDirectory(dir=out_dir) as tmp:
                extra = dict(instruct=instruct or cfg.get("qwen_instruct", ""), redo=redo) if p == "qwen" else {}
                generated = Path(PROVIDERS[p](text, v, speed, tmp, **extra))
                path = os.path.join(out_dir, generated.name)
                os.replace(generated, path)
                for old in ("vo_raw.mp3", "vo_raw.wav"):
                    if old != generated.name:
                        (Path(out_dir) / old).unlink(missing_ok=True)
            print("voice made with %s (%s) -> %s" % (p, v, path))
            return path
        except Q.QwenError as e:
            sys.exit(f"{e} Resume when ready or choose --provider elevenlabs or --provider kokoro.")
        except Exception as e:  # noqa: BLE001  (try the next free one)
            print("the %s voice did not work: %s" % (p, e))
    sys.exit("No voice could be made. Check your internet, or record yourself and save it as "
             + os.path.join(out_dir, "vo_raw.mp3"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clip", nargs="?")
    ap.add_argument("--provider", choices=[*PROVIDERS, "qwen3-tts"])
    ap.add_argument("--instruct", help="Qwen preset delivery or emotion note")
    ap.add_argument("--redo", action="store_true", help="Regenerate cached Qwen lines")
    ap.add_argument("--voice")
    ap.add_argument("--speed", type=float)
    ap.add_argument("--list", nargs="?", const="all")
    a = ap.parse_args()
    if a.list:
        for p, vs in SOME_VOICES.items():
            if a.list in ("all", p):
                print(p + ":")
                for v in vs:
                    print("   " + v)
        return
    if not a.clip:
        ap.error("give the clip folder, e.g. bounce/clips/my_video")
    make(a.clip, a.provider, a.voice, a.speed, a.instruct, a.redo)


if __name__ == "__main__":
    main()
