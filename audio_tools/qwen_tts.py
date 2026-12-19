"""Serial client for the project's Qwen3-TTS Colab server."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import time
import urllib.error
import urllib.request

import settings

VOICES = ("adam", "narrator", "ryan", "aiden", "dylan", "eric", "uncle_fu",
          "serena", "vivian", "ono_anna", "sohee")
CLONES = {"adam", "narrator"}
CAST = dict(NARRATOR="adam", MAIN="adam", LEO="adam", KAI="adam", DAD="eric",
            MOM="serena", MIA="vivian", BELLA="vivian", NOAH="ryan", TOMMY="aiden",
            COACH="dylan", PRINCIPAL="uncle_fu", TEACHER="serena", NANA="serena",
            MSROSE="serena", LUNCHLADY="serena", DOCTOR="eric")


class QwenError(RuntimeError):
    pass


def url():
    key = "QWEN_TTS_URL"
    value = os.environ.get(key)
    path = Path(settings.ROOT) / ".env"
    if value is None and path.is_file():
        from dotenv import dotenv_values
        value = dotenv_values(path, encoding="utf-8-sig", interpolate=False).get(key)
    if value is None:
        value = settings.key(key)
    return (value or "").strip().strip("'").rstrip("/")


def selected(provider=None):
    return provider in ("qwen", "qwen3-tts") or (not provider and bool(url()))


def split_script(text):
    return [part.strip() for part in re.split(r"\n+|(?<=[.!?])\s+", text.strip()) if part.strip()]


def _request(base, route, data=None):
    body = json.dumps(data).encode() if data is not None else None
    req = urllib.request.Request(base + route, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180 if body else 12) as response:
        return response.read()


def health(base, need_adam):
    if not base or not base.startswith(("https://", "http://")):
        raise QwenError("Set QWEN_TTS_URL in .env or keys.env.")
    try:
        info = json.loads(_request(base, "/health"))
    except Exception as exc:
        raise QwenError(f"Colab health check failed ({type(exc).__name__}). Check the runtime and URL.") from None
    if not isinstance(info, dict) or info.get("status") != "ok":
        raise QwenError("Colab is not ready.")
    if need_adam:
        ready = info.get("adam_reference_ready")
        emotion_ready = info.get("adam_emotions_ready")
        if ready is False or (ready is None and not emotion_ready and info.get("loaded_model") is None):
            raise QwenError("Load the Adam reference in Colab before speaking these lines.")


def decode(raw):
    import numpy as np
    import soundfile as sf
    if raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise ValueError("expected WAV")
    samples, rate = sf.read(io.BytesIO(raw), dtype="float32", always_2d=True)
    mono = samples.mean(axis=1)
    if len(mono) < rate * .05 or not np.isfinite(mono).all() or np.max(abs(mono)) < .0001:
        raise ValueError("empty or invalid audio")
    return mono, rate


def _generate(base, payload):
    for attempt in range(3):
        try:
            raw = _request(base, "/v1/audio/speech", payload)
            decode(raw)
            return raw
        except Exception as exc:
            message = f"HTTP {exc.code}" if isinstance(exc, urllib.error.HTTPError) else type(exc).__name__
            if attempt == 2:
                raise QwenError(f"Qwen speech failed after 3 attempts ({message}).") from None
            print(f"Qwen {message}, retry {attempt + 1}/2", flush=True)
            time.sleep(3 * (attempt + 1))


def batch(jobs, cache=None, redo=False):
    """Jobs are (text, voice, instruction). Return WAV bytes in original order."""
    from filelock import FileLock, Timeout
    base = url()
    payloads = []
    for job in jobs:
        text, voice, note = job[:3]
        emotion = job[3] if len(job) > 3 else None
        row = dict(input=text.strip(), voice=voice.lower().strip(), instruct=note or "")
        if emotion:
            row["emotion"] = emotion
        payloads.append(row)
    for row in payloads:
        if not row["input"] or row["voice"] not in VOICES:
            raise QwenError("Check the Qwen voice name and line text.")
    results = [None] * len(payloads)
    if cache:
        cache = Path(cache)
        cache.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(Path(settings.ROOT) / ".qwen-tts.lock"), timeout=0):
            ready = False
            for i in sorted(range(len(payloads)), key=lambda i: payloads[i]["voice"] not in CLONES):
                row = payloads[i]
                if cache:
                    digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()[:20]
                    dest = cache / f"{i:03d}-{digest}.wav"
                    if not redo and dest.is_file():
                        raw = dest.read_bytes()
                        try:
                            decode(raw)
                        except (ValueError, RuntimeError):
                            pass
                        else:
                            results[i] = raw
                            continue
                if not ready:
                    health(base, row["voice"] in CLONES)
                    ready = True
                print(f"Qwen line {i + 1}/{len(jobs)} ({row['voice']})", flush=True)
                results[i] = _generate(base, row)
                if cache:
                    tmp = dest.with_suffix(".part")
                    tmp.write_bytes(results[i])
                    tmp.replace(dest)
    except Timeout:
        raise QwenError("Another Qwen batch is running. Please let it finish first.") from None
    return results


def at_rate(raw, rate):
    from scipy.signal import resample_poly
    samples, sr = decode(raw)
    return samples if sr == rate else resample_poly(samples, rate, sr)
