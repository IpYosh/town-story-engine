"""Reuse a completed Blender shot only while its inputs and PNGs still match."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def shared_inputs():
    """Once per episode. Include visual assets, but keep voice and music independent."""
    roots = ["blender", "bounce/render", "bounce/core", "assets/avatars", "assets/avatars_classic",
             "assets/generated", "assets/models", "assets/textures", "assets/fonts"]
    paths = [ROOT / "bounce/tools/post.py", Path(__file__)]
    for folder in roots:
        paths.extend(sorted(p for p in (ROOT / folder).rglob("*")
                            if "__pycache__" not in p.parts and p.is_file()))
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    paths.extend(p for p in (fonts / name for name in
                 ("ARLRDBD.TTF", "arialbd.ttf", "SegUIVar.ttf", "seguisb.ttf")) if p.is_file())
    files = [(str(p), digest(p)) for p in paths]
    return hashlib.sha256(json.dumps([files, os.getenv("PAINTED")]).encode()).hexdigest()


def shot_key(shared, bake, blender, options):
    exe = Path(blender).resolve()
    stat = exe.stat()
    inputs = [shared, digest(Path(bake)), str(exe), stat.st_size, stat.st_mtime_ns, options]
    return hashlib.sha256(json.dumps(inputs).encode()).hexdigest()


def frame_hashes(folder, count):
    files = sorted(folder.glob("*.png"))
    if len(files) != count or not files:
        raise ValueError("Incomplete frame sequence in %s" % folder)
    hashes = []
    for i, path in enumerate(files, 1):
        if path.name != "%04d.png" % i or not path.stat().st_size:
            raise ValueError("Unexpected or empty frame: %s" % path)
        hashes.append(digest(path))
    return hashes


def matches(manifest, folder, key, count):
    try:
        saved = json.loads(manifest.read_text(encoding="utf8"))
        return (isinstance(saved, dict) and saved.get("key") == key
                and saved.get("frames") == frame_hashes(folder, count))
    except (OSError, ValueError):
        return False


def record(manifest, folder, key, count):
    data = {"key": key, "frames": frame_hashes(folder, count)}
    temp = manifest.with_suffix(".tmp")
    temp.write_text(json.dumps(data), encoding="utf8")
    temp.replace(manifest)
