import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from common import TMP, make_video
import app as server


SOURCE_SEGMENT = make_video(TMP / "clip-analysis-source.mp4", duration=8, size="160x90")


class ClipAnalysisApiTests(unittest.TestCase):
    def test_standalone_benchmark_is_removed(self):
        client = TestClient(server.app)
        page = client.get("/")
        self.assertEqual(page.status_code, 200)
        self.assertNotIn('href="/benchmark"', page.text)
        self.assertEqual(client.get("/benchmark").status_code, 404)
        self.assertEqual(client.post("/benchmark-presets", json={}).status_code, 404)
        self.assertEqual(client.post("/benchmark-match").status_code, 404)

    def test_clip_cards_expose_analyze_action(self):
        response = TestClient(server.app).get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Regenerate & analyze", response.text)
        self.assertIn("/analyze", response.text)
        self.assertIn("analysis-progress", response.text)
        self.assertIn("aria-valuetext", response.text)
        self.assertIn("Regenerated spectrograms", response.text)

    def test_analyze_clip_uses_its_source_interval_and_returns_modal_scores(self):
        job_id = "a1b2c3d4e5f6"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_folder = root / job_id
            job_folder.mkdir()
            clip_name = "clip_01.mp4"
            (job_folder / clip_name).write_bytes(b"generated clip fixture")
            (job_folder / "result.json").write_text(json.dumps({
                "url": "https://www.youtube.com/watch?v=fixture",
                "source_title": "Authorized source",
                "quality": "standard",
                "effects": {"speed": 1.05},
                "clips": [{"file": clip_name, "start": 12.0, "end": 18.0}],
            }), encoding="utf-8")
            visual = {
                "match_found": False,
                "match_percent": 0.0,
                "matching_frames": [{"matched": False}],
                "processing": {"sampled_clip_frames": 12},
                "thresholds": {"minimum_match_percent": 30},
            }
            spectrogram = {"frequency_range_hz": [80, 8000], "values": [[0, 255]] * 32}
            audio = {"similarity_percent": 91.25, "fingerprint_similarity_percent": 93.0,
                     "spectrogram_similarity_percent": 89.5, "note": "test",
                     "spectrograms": {"source": spectrogram, "clip": spectrogram}}
            with patch.object(server, "JOBS_DIR", root), \
                    patch.object(server.clipper, "video_info", return_value={"title": "Source", "duration": 30}), \
                    patch.object(server.clipper, "download_section", return_value=SOURCE_SEGMENT) as download, \
                    patch.object(server.video_matcher, "match_original_and_clip", return_value=visual), \
                    patch.object(server.audio_matcher, "compare_audio_files", return_value=audio):
                response = TestClient(server.app).post(
                    f"/api/jobs/{job_id}/clips/{clip_name}/analyze"
                )

        self.assertEqual(response.status_code, 200, response.text)
        report = response.json()
        self.assertTrue(report["match_found"])
        self.assertEqual(report["match_score_percent"], 91.25)
        self.assertEqual(report["audio_fingerprint"]["similarity_percent"], 91.25)
        self.assertEqual(report["audio_fingerprint"]["fingerprint_similarity_percent"], 93.0)
        self.assertEqual(report["audio_fingerprint"]["spectrogram_similarity_percent"], 89.5)
        self.assertEqual(report["audio_fingerprint"]["match_threshold_percent"], 70)
        self.assertEqual(len(report["audio_fingerprint"]["spectrograms"]["source"]["values"]), 32)
        self.assertEqual(report["visual_match"]["frame_coverage_percent"], 0.0)
        self.assertEqual(report["source_segment"]["start_seconds"], 12.0)
        self.assertEqual(report["source_segment"]["title"], "Source")
        self.assertEqual(download.call_args.args[1:3], (12.0, 18.0))

    def test_missing_clip_is_not_analyzed(self):
        job_id = "a1b2c3d4e5f6"
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            job_folder = root / job_id
            job_folder.mkdir()
            with patch.object(server, "JOBS_DIR", root):
                response = TestClient(server.app).post(
                    f"/api/jobs/{job_id}/clips/clip_99.mp4/analyze"
                )
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
