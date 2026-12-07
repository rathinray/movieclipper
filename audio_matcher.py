"""Local spectral audio fingerprints for comparing a source segment with a rendered clip."""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np


SAMPLE_RATE = 16000
FFT_SIZE = 1024
HOP_SIZE = 256
BANDS = 32
AUDIO_MATCH_THRESHOLD_PERCENT = 70


class AudioFingerprintError(RuntimeError):
    """Audio could not be decoded or fingerprinted."""


class AudioUnavailable(ValueError):
    """One of the videos has no usable audio track."""


def _decode(path: Path, audio_filter: str = "") -> np.ndarray:
    probe = [
        "ffprobe", "-v", "error", "-select_streams", "a:0",
        "-show_entries", "stream=index", "-of", "csv=p=0", str(path),
    ]
    try:
        checked = subprocess.run(probe, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioFingerprintError("ffprobe could not inspect an audio track") from exc
    if checked.returncode != 0:
        raise AudioFingerprintError("ffprobe could not inspect an audio track")
    if not checked.stdout.strip():
        raise AudioUnavailable(f"No audio track was found in {path.name}")

    command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path), "-map", "0:a:0", "-vn"]
    if audio_filter:
        command += ["-af", audio_filter]
    command += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "pipe:1"]
    try:
        result = subprocess.run(command, capture_output=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise AudioFingerprintError("FFmpeg could not decode an audio track") from exc
    if result.returncode != 0:
        raise AudioFingerprintError("FFmpeg could not decode an audio track")
    if len(result.stdout) < SAMPLE_RATE * 4:
        raise AudioUnavailable(f"The audio track in {path.name} is too short to fingerprint")
    samples = np.frombuffer(result.stdout, dtype="<f4")
    if not np.isfinite(samples).all() or float(np.sqrt(np.mean(samples * samples))) < 1e-4:
        raise AudioUnavailable(f"The audio track in {path.name} is silent or unusable")
    return samples


def _fingerprint(samples: np.ndarray) -> tuple[np.ndarray, np.ndarray, dict]:
    if len(samples) < FFT_SIZE:
        raise AudioUnavailable("The audio is too short to fingerprint")
    frames = np.lib.stride_tricks.sliding_window_view(samples, FFT_SIZE)[::HOP_SIZE]
    window = np.hanning(FFT_SIZE).astype(np.float32)
    spectrum = np.abs(np.fft.rfft(frames * window, axis=1)) ** 2
    frequencies = np.fft.rfftfreq(FFT_SIZE, 1 / SAMPLE_RATE)
    edges = np.geomspace(80, SAMPLE_RATE / 2, BANDS + 1)
    energies = np.empty((len(frames), BANDS), dtype=np.float32)
    for band in range(BANDS):
        selected = (frequencies >= edges[band]) & (frequencies < edges[band + 1])
        energies[:, band] = np.log(np.maximum(spectrum[:, selected].sum(axis=1), 1e-12))
    energies -= np.median(energies, axis=1, keepdims=True)
    return energies > 0, energies, _spectrogram_preview(energies)


def _spectrogram_preview(energies: np.ndarray) -> dict:
    columns = min(360, len(energies))
    if len(energies) > columns:
        edges = np.linspace(0, len(energies), columns + 1, dtype=int)
        reduced = np.stack([
            energies[edges[index]:edges[index + 1]].mean(axis=0)
            for index in range(columns)
        ])
    else:
        reduced = energies
    scale = float(np.percentile(np.abs(reduced), 95))
    normalized = np.zeros_like(reduced, dtype=np.uint8)
    if scale > 1e-6:
        normalized = np.rint(np.clip((reduced / scale + 1) * 127.5, 0, 255)).astype(np.uint8)
    return {
        "frequency_range_hz": [80, SAMPLE_RATE // 2],
        "frequency_scale": "logarithmic",
        "values": normalized.T.tolist(),
    }


def _spectrogram_similarity(reference: np.ndarray, clip: np.ndarray) -> float:
    reference_values = reference.ravel().copy()
    clip_values = clip.ravel().copy()
    reference_values -= reference_values.mean()
    clip_values -= clip_values.mean()
    denominator = float(np.linalg.norm(reference_values) * np.linalg.norm(clip_values))
    if denominator <= 1e-12:
        return 0.0
    correlation = float(np.dot(reference_values, clip_values) / denominator)
    return float(np.clip(correlation, 0.0, 1.0) * 100)


def compare_audio_files(reference_path: Path, clip_path: Path, audio_filter: str = "") -> dict:
    """Compare both regenerated spectrogram features and their binary fingerprints."""
    reference, reference_spectrogram_values, reference_preview = _fingerprint(
        _decode(Path(reference_path), audio_filter)
    )
    clip, clip_spectrogram_values, clip_preview = _fingerprint(_decode(Path(clip_path)))
    if not len(reference) or not len(clip):
        raise AudioUnavailable("The audio tracks are too short to fingerprint")

    max_shift = min(64, max(1, round(0.75 * SAMPLE_RATE / HOP_SIZE)))
    minimum_frames = min(30, max(1, min(len(reference), len(clip)) // 2))
    best_score, best_fingerprint_score, best_spectrogram_score = -1.0, 0.0, 0.0
    best_shift, best_frames = 0, 0
    for shift in range(-max_shift, max_shift + 1):
        reference_start = max(0, shift)
        clip_start = max(0, -shift)
        count = min(len(reference) - reference_start, len(clip) - clip_start)
        if count < minimum_frames:
            continue
        fingerprint_score = float(np.mean(
            reference[reference_start:reference_start + count]
            == clip[clip_start:clip_start + count]
        ))
        spectrogram_score = _spectrogram_similarity(
            reference_spectrogram_values[reference_start:reference_start + count],
            clip_spectrogram_values[clip_start:clip_start + count],
        )
        score = (fingerprint_score * 100 + spectrogram_score) / 2
        if score > best_score:
            best_score = score
            best_fingerprint_score = fingerprint_score * 100
            best_spectrogram_score = spectrogram_score
            best_shift, best_frames = shift, count
    if best_score < 0:
        raise AudioUnavailable("There is not enough overlapping audio to compare")

    return {
        "similarity_percent": round(best_score, 2),
        "fingerprint_similarity_percent": round(best_fingerprint_score, 2),
        "spectrogram_similarity_percent": round(best_spectrogram_score, 2),
        "offset_seconds": round(best_shift * HOP_SIZE / SAMPLE_RATE, 3),
        "fingerprint_frames_compared": best_frames,
        "method": "Equal-weight spectral correlation and binary 32-band fingerprint similarity",
        "note": "Similarity is not a calibrated probability; both comparisons use regenerated, time-aligned features.",
        "spectrograms": {"source": reference_preview, "clip": clip_preview},
    }
