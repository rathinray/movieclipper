"""Tests for local visual matching used by per-clip analysis."""
import hashlib
import subprocess
import unittest

from common import TMP, make_video
import video_matcher


ORIGINAL = make_video(TMP / "match-original.mp4", duration=8, size="160x90")
CLIP = TMP / "match-clip.mp4"
if not CLIP.exists():
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", "2", "-i", str(ORIGINAL), "-t", "3",
         "-map", "0:v:0", "-map", "0:a:0", "-c:v", "libx264", "-preset", "ultrafast",
         "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", str(CLIP)],
        check=True,
    )


class VideoMatcherTests(unittest.TestCase):
    def test_finds_clip_frames_and_reports_metrics(self):
        original_hash = hashlib.sha256(ORIGINAL.read_bytes()).hexdigest()
        clip_hash = hashlib.sha256(CLIP.read_bytes()).hexdigest()
        report = video_matcher.match_original_and_clip(ORIGINAL, CLIP)
        self.assertTrue(report["match_found"], report)
        self.assertGreaterEqual(report["match_percent"], 30)
        self.assertGreaterEqual(report["confidence_percent"], 0)
        self.assertIsNone(report["evaluation"]["false_positive"])
        self.assertFalse(report["evaluation"]["false_negative"])
        self.assertIsNotNone(report["visual_metrics"])
        self.assertGreater(report["processing"]["elapsed_seconds"], 0)
        self.assertTrue(report["matching_frames"])
        for pair in report["matching_frames"]:
            self.assertTrue(pair["matched"])
            self.assertTrue(pair["original_preview"].startswith("data:image/jpeg;base64,"))
            self.assertTrue(pair["clip_preview"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(hashlib.sha256(ORIGINAL.read_bytes()).hexdigest(), original_hash)
        self.assertEqual(hashlib.sha256(CLIP.read_bytes()).hexdigest(), clip_hash)

    def test_rejects_invalid_hamming_threshold(self):
        with self.assertRaises(video_matcher.InvalidMatchInput):
            video_matcher.match_original_and_clip(ORIGINAL, CLIP, max_hamming_distance=33)


if __name__ == "__main__":
    unittest.main(verbosity=2)
