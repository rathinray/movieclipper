import subprocess
import unittest
import wave

import numpy as np

import audio_matcher
from common import TMP


RATE = audio_matcher.SAMPLE_RATE


def write_tone_sequence(path, frequencies, gain=1.0):
    duration = 6.0
    times = np.arange(round(duration * RATE), dtype=np.float64) / RATE
    segment = (times / 0.5).astype(int) % len(frequencies)
    frequency = np.asarray(frequencies)[segment]
    signal = gain * 0.35 * (
        np.sin(2 * np.pi * frequency * times)
        + 0.2 * np.sin(2 * np.pi * frequency * 2.7 * times)
    )
    samples = np.clip(signal * 32767, -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(RATE)
        target.writeframes(samples.tobytes())
    return path


class AudioMatcherTests(unittest.TestCase):
    def test_gain_adjusted_audio_matches(self):
        source = write_tone_sequence(TMP / "audio-match-source.wav", [220, 330, 440, 550, 660, 770, 880, 990])
        clip = write_tone_sequence(TMP / "audio-match-clip.wav", [220, 330, 440, 550, 660, 770, 880, 990], 0.55)

        report = audio_matcher.compare_audio_files(source, clip)

        self.assertGreaterEqual(report["similarity_percent"], 90)
        self.assertGreaterEqual(report["fingerprint_similarity_percent"], 85)
        self.assertGreaterEqual(report["spectrogram_similarity_percent"], 90)
        self.assertAlmostEqual(
            report["similarity_percent"],
            (report["fingerprint_similarity_percent"] + report["spectrogram_similarity_percent"]) / 2,
            places=2,
        )
        self.assertGreater(report["fingerprint_frames_compared"], 0)
        for side in ("source", "clip"):
            spectrogram = report["spectrograms"][side]
            self.assertEqual(len(spectrogram["values"]), audio_matcher.BANDS)
            self.assertLessEqual(len(spectrogram["values"][0]), 360)

    def test_lossy_aac_reencode_still_matches(self):
        source = write_tone_sequence(TMP / "audio-aac-source.wav", [220, 330, 440, 550, 660, 770, 880, 990])
        clip = TMP / "audio-aac-clip.m4a"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(source), "-c:a", "aac", "-b:a", "192k", str(clip)],
            check=True,
        )

        report = audio_matcher.compare_audio_files(source, clip)

        self.assertGreaterEqual(report["similarity_percent"], 85)

    def test_source_effect_filter_aligns_speed_adjusted_clip(self):
        source = write_tone_sequence(TMP / "audio-speed-source.wav", [220, 330, 440, 550, 660, 770, 880, 990])
        clip = TMP / "audio-speed-clip.m4a"
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(source), "-af", "atempo=1.05",
             "-c:a", "aac", "-b:a", "192k", str(clip)],
            check=True,
        )

        report = audio_matcher.compare_audio_files(source, clip, audio_filter="atempo=1.05")

        self.assertGreaterEqual(report["similarity_percent"], 85)

    def test_different_audio_has_lower_similarity(self):
        source = write_tone_sequence(TMP / "audio-different-source.wav", [220, 330, 440, 550, 660, 770, 880, 990])
        clip = write_tone_sequence(TMP / "audio-different-clip.wav", [990, 880, 770, 660, 550, 440, 330, 220])

        report = audio_matcher.compare_audio_files(source, clip)

        self.assertLess(report["similarity_percent"], 75)
        self.assertLess(report["spectrogram_similarity_percent"], 70)


if __name__ == "__main__":
    unittest.main(verbosity=2)
