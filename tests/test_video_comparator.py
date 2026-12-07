"""Hash, metadata, metric, and upload endpoint checks for video comparison."""
import hashlib
import subprocess
import unittest

from fastapi.testclient import TestClient

from common import TMP, make_video
import app as server
import video_comparator


VIDEO_A = make_video(TMP / "compare-a.mp4", duration=2, size="160x90")
VIDEO_B = TMP / "compare-b.mp4"
if not VIDEO_B.exists():
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
         "testsrc2=size=320x180:rate=15:duration=2", "-f", "lavfi", "-i",
         "sine=frequency=660:sample_rate=44100:duration=2", "-c:v", "libx264",
         "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
         "-shortest", str(VIDEO_B)],
        check=True,
    )


class VideoComparator(unittest.TestCase):
    def test_hash_metadata_metrics_and_read_only_sources(self):
        before = hashlib.sha256(VIDEO_A.read_bytes()).hexdigest()
        result = video_comparator.compare_video_files(VIDEO_A, VIDEO_B)

        self.assertFalse(result["exact_file_match"])
        self.assertEqual(len(result["sha256"]["video_a"]), 64)
        self.assertEqual(result["metadata"]["video_a"]["resolution"], "160x90")
        self.assertEqual(result["metadata"]["video_b"]["resolution"], "320x180")
        self.assertNotEqual(result["metadata"]["video_a"]["fps"], result["metadata"]["video_b"]["fps"])
        self.assertGreaterEqual(result["ssim_score"], 0)
        self.assertLessEqual(result["ssim_score"], 1)
        self.assertEqual(result["similarity_percent"], round(result["ssim_score"] * 100, 2))
        self.assertIn(result["rating"], {
            "Nearly Identical", "High Similarity", "Moderate Difference", "Low Similarity",
        })
        self.assertEqual(hashlib.sha256(VIDEO_A.read_bytes()).hexdigest(), before)

    def test_identical_files_are_reported_as_exact(self):
        result = video_comparator.compare_video_files(VIDEO_A, VIDEO_A)

        self.assertTrue(result["exact_file_match"])
        self.assertEqual(result["ssim_score"], 1.0)
        self.assertEqual(result["similarity_percent"], 100.0)
        self.assertEqual(result["rating"], "Nearly Identical")
        self.assertTrue(result["psnr_is_infinite"])
        self.assertIsNone(result["psnr_db"])

    def test_upload_endpoint_and_invalid_file(self):
        client = TestClient(server.app)
        with VIDEO_A.open("rb") as source:
            payload = source.read()
        response = client.post(
            "/compare-videos",
            files={
                "video_a": ("a.mp4", payload, "video/mp4"),
                "video_b": ("b.mp4", payload, "video/mp4"),
            },
        )
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["exact_file_match"])

        invalid = client.post(
            "/compare-videos",
            files={
                "video_a": ("a.mp4", b"not a video", "video/mp4"),
                "video_b": ("b.mp4", payload, "video/mp4"),
            },
        )
        self.assertEqual(invalid.status_code, 400, invalid.text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
