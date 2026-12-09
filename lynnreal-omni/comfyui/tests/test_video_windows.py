"""CPU regressions for real FFmpeg frame timing; no model weights required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "repair"))
import video_windows as media


class VideoWindowsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.root = Path(cls.temp.name)
        cls.source = cls.root / "source.mp4"
        subprocess.run(media.FFMPEG + ["-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=24",
            "-frames:v", "72", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "4",
            str(cls.source)], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_crop_keeps_24fps_and_exact_frame_count(self):
        part = media.trim_render(self.source, media.Window(0, 48, 0, 48),
                                 (1872, 1080, 24, 0), self.root / "cropped.mp4")
        v = media.check_clock(part, 48)
        self.assertEqual(float(v["duration"]), 2.0)
        self.assertEqual((v["width"], v["height"]), (1920, 1080))

    def test_offset_window_and_overlap_trim(self):
        clip = media.cut_reference(self.source, media.Window(24, 72, 8, 40),
                                   self.root / "offset.mp4", 72)
        media.check_clock(clip, 48)
        part = media.trim_render(clip, media.Window(24, 72, 8, 40),
                                 (1920, 1080, 0, 0), self.root / "trimmed.mp4")
        media.check_clock(part, 32)

    def test_short_shot_padding_and_removal(self):
        for count in (1, 8):
            with self.subTest(frames=count):
                window = media.Window(3, 3 + count, 0, count)
                clip = media.cut_reference(self.source, window, self.root / "padded.mp4", 72)
                media.check_clock(clip, 48)
                part = media.trim_render(clip, window, (1920, 1080, 0, 0), self.root / "short.mp4")
                media.check_clock(part, count)

    def test_multiwindow_mux_retains_full_duration(self):
        segments = []
        for i, window in enumerate(media.plan(72, [])):
            clip = media.cut_reference(self.source, window, self.root / f"clip-{i}.mp4", 72)
            segments.append(media.trim_render(clip, window, (1920, 1080, 0, 0),
                                              self.root / f"part-{i}.mp4"))
        output = self.root / "joined.mp4"
        media.mux(segments, self.source, None, 72, output, self.root)
        self.assertEqual(float(media.check_clock(output, 72)["duration"]), 3.0)

    def test_window_coverage(self):
        for frames, cuts in ((48, []), (120, []), (360, [54, 129, 204, 265, 297]),
                             (384, []), (20, [8])):
            retained = [i for w in media.plan(frames, cuts)
                        for i in range(w.start + w.keep_start, w.start + w.keep_end)]
            self.assertEqual(retained, list(range(frames)))


if __name__ == "__main__":
    unittest.main()
