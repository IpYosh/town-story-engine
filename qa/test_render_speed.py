"""Regression tests for the shortcuts used during story renders. No Blender required."""
import json
import sys
import tempfile
import unittest
from functools import partial
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "bounce" / "tools"))
import grade
import post
import render_cache


class RenderTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)

    def test_reuse_depends_on_inputs_and_every_frame(self):
        bake = self.root / "bake.json"
        bake.write_text('{"fps": 24}')
        manifest = self.root / "render-cache.json"
        first = self.root / "0001.png"
        last = self.root / "0002.png"
        first.write_bytes(b"first")
        last.write_bytes(b"last")

        def key(shared="assets", samples=8):
            return render_cache.shot_key(shared, bake, sys.executable, ["--samples", str(samples)])

        def hit(k):
            return render_cache.matches(manifest, self.root, k, 2)

        original = key()
        self.assertFalse(hit(original))
        render_cache.record(manifest, self.root, original, 2)
        self.assertTrue(hit(original))
        self.assertFalse(hit(key("new wardrobe")))
        self.assertFalse(hit(key(samples=24)))
        bake.write_text('{"fps": 30}')
        self.assertFalse(hit(key()))
        last.write_bytes(b"lost")
        self.assertFalse(hit(original))
        last.unlink()
        self.assertFalse(hit(original))
        last.write_bytes(b"last")
        manifest.write_text(json.dumps([]))
        self.assertFalse(hit(original))
        manifest.write_text("{")
        self.assertFalse(hit(original))

    def test_one_pass_matches_separate_caption_pass(self):
        src = self.root / "input.png"
        cv2.imwrite(str(src), np.random.default_rng(1).integers(0, 256, (640, 360, 3), dtype=np.uint8))
        separate, fused = self.root / "separate", self.root / "fused"
        separate.mkdir()
        fused.mkdir()
        caps = [[0, .14, "HELLO!", "word"], [.14, .22, "again", "word"]]
        names = ["%04d.png" % n for n in range(1, 8)]
        grade.grade_files([(str(src), str(separate / n)) for n in names], jobs=2)
        post.captions(str(separate), dict(captions=caps, fps=24))
        grade.grade_files([(str(src), str(fused / n)) for n in names], jobs=2,
                          overlay=partial(post.word_overlay, caps=caps, fps=24))
        for n in names:
            np.testing.assert_array_equal(cv2.imread(str(separate / n)), cv2.imread(str(fused / n)))


if __name__ == "__main__":
    unittest.main()
