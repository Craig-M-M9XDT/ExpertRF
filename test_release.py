"""Public smoke tests for the shipped intro and its Tk fallback."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import tkinter as tk
from unittest import TestCase
from PIL import Image

from startup import Intro, SECONDS, frame_at


class ReleaseTests(TestCase):
    def test_eight_second_playback_uses_full_animation(self):
        self.assertEqual(SECONDS, 8.0)
        self.assertEqual(frame_at(0, 450), 0)
        self.assertEqual(frame_at(4, 450), 225)
        self.assertEqual(frame_at(7.999, 450), 449)
        self.assertEqual(frame_at(8, 450), 449)

    def test_eight_second_deadline_closes_intro(self):
        from unittest.mock import Mock, patch
        intro = Intro(Mock(), Mock())
        intro.started = 100.0
        intro.close = Mock()
        with patch("startup.time.monotonic", return_value=108.0):
            intro._tick()
        intro.close.assert_called_once_with("complete")

    def test_intro_timing_and_archive(self):
        base = Path(__file__).resolve().parent / "assets"
        movie = b"".join((base / f"m9xdt.webp.{i:02}").read_bytes() for i in range(4))
        self.assertEqual(sha256(movie).hexdigest(), "73785a924677112dd754fd6f6b4647644d0ebab8f71e2c9a18cde5549d08e278")
        with Image.open(BytesIO(movie)) as frames:
            self.assertEqual(frames.size, (1024, 428))
            self.assertEqual(frames.n_frames, 450)
            frames.seek(449)
            frames.load()
            self.assertAlmostEqual(frames.info["timestamp"] + frames.info["duration"], 15000,
                                   delta=50)

    def test_unavailable_artwork_runs_completion_once(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("Graphical display required")
        self.addCleanup(root.destroy)
        root.withdraw()
        results = []
        intro = Intro(root, lambda view: results.append(view.result), asset="absent-intro-file.webp")
        intro.start()
        intro.skip()
        self.assertEqual(results, ["unavailable"])

