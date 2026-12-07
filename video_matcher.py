"""Local visual matching for an authorized original video and a supplied clip."""

from __future__ import annotations

import base64
import math
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

import video_comparator


HASH_SIZE = 8
FRAME_SIZE = 32
MAX_SOURCE_SAMPLES = 12000
MAX_CLIP_SAMPLES = 600
MAX_PREVIEW_FRAMES = 8
HAMMING_LIMIT = 32
POPCOUNT = np.array([value.bit_count() for value in range(256)], dtype=np.uint8)


class InvalidMatchInput(ValueError):
    """An input or matching parameter is invalid."""


class VideoMatchError(RuntimeError):
    """Frame extraction or matching could not be completed."""


def _sample_rate(duration: float, max_samples: int) -> float:
    return min(2.0, max_samples / max(duration, 0.5))


def _perceptual_hashes(path: Path, duration: float, max_samples: int) -> tuple[np.ndarray, float]:
    rate = _sample_rate(duration, max_samples)
    if not shutil.which("ffmpeg"):
        raise VideoMatchError("ffmpeg is not installed or is not on PATH")
    command = [
        "ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(path),
        "-map", "0:v:0", "-vf", f"fps={rate:.8f},scale={FRAME_SIZE}:{FRAME_SIZE}:flags=area,format=gray",
        "-an", "-sn", "-f", "rawvideo", "-pix_fmt", "gray", "pipe:1",
    ]
    try:
        result = subprocess.run(command, capture_output=True, timeout=600)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoMatchError("FFmpeg could not sample video frames") from exc
    if result.returncode != 0:
        raise InvalidMatchInput("FFmpeg could not decode one of the uploaded videos")

    frame_bytes = FRAME_SIZE * FRAME_SIZE
    if not result.stdout or len(result.stdout) % frame_bytes:
        raise InvalidMatchInput("Could not extract usable video frames")
    frames = np.frombuffer(result.stdout, dtype=np.uint8).reshape(-1, FRAME_SIZE, FRAME_SIZE)
    hashes = []
    for frame in frames:
        dct = cv2.dct(frame.astype(np.float32))
        low_frequency = dct[:HASH_SIZE, :HASH_SIZE]
        median = np.median(low_frequency[1:, 1:])
        bits = low_frequency > median
        value = 0
        for bit in bits.flat:
            value = (value << 1) | int(bit)
        hashes.append(value)
    return np.asarray(hashes, dtype=np.uint64), 1 / rate


def _preview_data_url(path: Path, timestamp: float) -> str:
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise VideoMatchError("Could not read a matching video frame")
    try:
        capture.set(cv2.CAP_PROP_POS_MSEC, max(0.0, timestamp) * 1000)
        ok, frame = capture.read()
    finally:
        capture.release()
    if not ok:
        raise VideoMatchError("Could not read a matching video frame")

    height, width = frame.shape[:2]
    scale = min(1.0, 480 / width)
    if scale < 1:
        frame = cv2.resize(frame, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 72])
    if not ok:
        raise VideoMatchError("Could not encode a matching frame preview")
    image = base64.b64encode(encoded.tobytes()).decode("ascii")
    return "data:image/jpeg;base64," + image


def _frame_candidates(original_hashes: np.ndarray, clip_hashes: np.ndarray,
                      original_interval: float, clip_interval: float,
                      max_hamming_distance: int) -> tuple[list[int], np.ndarray, np.ndarray, np.ndarray]:
    best_original = np.empty(len(clip_hashes), dtype=np.int64)
    best_distance = np.empty(len(clip_hashes), dtype=np.uint8)
    for start in range(0, len(clip_hashes), 32):
        stop = min(start + 32, len(clip_hashes))
        xor = np.bitwise_xor(clip_hashes[start:stop, None], original_hashes[None, :])
        xor_bytes = xor.view(np.uint8).reshape(stop - start, len(original_hashes), 8)
        distances = POPCOUNT[xor_bytes].sum(axis=2)
        best_original[start:stop] = distances.argmin(axis=1)
        best_distance[start:stop] = distances[np.arange(stop - start), best_original[start:stop]]
    clip_times = np.arange(len(clip_hashes), dtype=np.float64) * clip_interval
    original_times = best_original.astype(np.float64) * original_interval
    offsets = original_times - clip_times

    bucket_width = max(original_interval + clip_interval, 0.75)
    valid = np.flatnonzero(
        (best_distance <= max_hamming_distance) & (offsets >= -bucket_width)
    )
    if not len(valid):
        return [], best_distance, best_original, offsets

    buckets = np.rint(offsets[valid] / bucket_width).astype(np.int64)
    bucket_values, counts = np.unique(buckets, return_counts=True)
    dominant_bucket = bucket_values[counts.argmax()]
    cluster = valid[buckets == dominant_bucket]
    center = float(np.median(offsets[cluster]))
    tolerance = max(0.75, bucket_width * 0.75)
    matches = [int(index) for index in cluster if abs(offsets[index] - center) <= tolerance]
    return matches, best_distance, best_original, offsets


def match_original_and_clip(original_path: Path, clip_path: Path,
                            max_hamming_distance: int = 12,
                            original_source: dict | None = None) -> dict:
    """Locate a clip within an authorized original using pHash sequence alignment."""
    started = time.perf_counter()
    if isinstance(max_hamming_distance, bool) or not isinstance(max_hamming_distance, int):
        raise InvalidMatchInput("max_hamming_distance must be an integer")
    if not 0 <= max_hamming_distance <= HAMMING_LIMIT:
        raise InvalidMatchInput(f"max_hamming_distance must be between 0 and {HAMMING_LIMIT}")

    original_path, clip_path = Path(original_path), Path(clip_path)
    original_metadata = video_comparator.inspect_video(original_path)
    clip_metadata = video_comparator.inspect_video(clip_path)
    original_duration = original_metadata["duration_seconds"]
    clip_duration = clip_metadata["duration_seconds"]
    if not original_duration or not clip_duration:
        raise InvalidMatchInput("Could not determine both video durations")

    original_hashes, original_interval = _perceptual_hashes(
        original_path, original_duration, MAX_SOURCE_SAMPLES
    )
    clip_hashes, clip_interval = _perceptual_hashes(
        clip_path, clip_duration, MAX_CLIP_SAMPLES
    )
    if not len(original_hashes) or not len(clip_hashes):
        raise InvalidMatchInput("Both uploads must contain decodable video frames")

    matched_indices, distances, best_original, offsets = _frame_candidates(
        original_hashes, clip_hashes, original_interval, clip_interval, max_hamming_distance
    )
    minimum_matches = min(3, len(clip_hashes))
    match_ratio = len(matched_indices) / len(clip_hashes)
    match_percent = round(100 * match_ratio, 2)
    detected = len(matched_indices) >= minimum_matches and match_ratio >= 0.3
    mean_distance = (
        float(np.mean(distances[matched_indices])) if matched_indices else None
    )
    confidence = (
        round(match_percent * max(0.0, 1 - mean_distance / 64), 2)
        if mean_distance is not None else 0.0
    )
    estimated_offset = (
        max(0.0, float(np.median(offsets[matched_indices]))) if matched_indices else None
    )

    indices = matched_indices
    if not indices:
        indices = [int(index) for index in np.argsort(distances)[:min(4, len(clip_hashes))]]
    if len(indices) > MAX_PREVIEW_FRAMES:
        positions = np.linspace(0, len(indices) - 1, MAX_PREVIEW_FRAMES, dtype=int)
        indices = [indices[position] for position in positions]

    frame_pairs = []
    for index in indices:
        clip_time = float(index * clip_interval)
        original_time = float(best_original[index] * original_interval)
        frame_pairs.append({
            "matched": index in matched_indices,
            "clip_time_seconds": round(clip_time, 3),
            "original_time_seconds": round(original_time, 3),
            "phash_distance": int(distances[index]),
            "frame_similarity_percent": round((1 - int(distances[index]) / 64) * 100, 2),
            "original_preview": _preview_data_url(original_path, original_time),
            "clip_preview": _preview_data_url(clip_path, clip_time),
        })

    visual_metrics = None
    if detected and estimated_offset is not None:
        compared = video_comparator.compare_video_files(
            original_path, clip_path, start_time_a=estimated_offset
        )
        visual_metrics = {
            "ssim_score": compared["ssim_score"],
            "similarity_percent": compared["similarity_percent"],
            "psnr_db": compared["psnr_db"],
            "psnr_is_infinite": compared["psnr_is_infinite"],
            "rating": compared["rating"],
        }

    elapsed = time.perf_counter() - started
    return {
        "match_found": detected,
        "match_percent": match_percent,
        "confidence_percent": confidence,
        "confidence_note": "Heuristic confidence from matched-frame coverage and pHash distance; not calibrated.",
        "estimated_offset_seconds": round(estimated_offset, 3) if estimated_offset is not None else None,
        "thresholds": {
            "max_phash_hamming_distance": max_hamming_distance,
            "minimum_matched_frames": minimum_matches,
            "minimum_match_percent": 30,
        },
        "evaluation": {
            "input_pair_label": "positive",
            "true_positive": detected,
            "false_negative": not detected,
            "false_positive": None,
            "false_positive_note": "Not measurable from a positive pair alone; provide labeled non-matching pairs for this metric.",
        },
        "metadata": {"original": original_metadata, "clip": clip_metadata},
        "original_source": original_source or {"type": "uploaded_file", "title": None},
        "visual_metrics": visual_metrics,
        "matching_frames": frame_pairs,
        "processing": {
            "elapsed_seconds": round(elapsed, 3),
            "sampled_original_frames": int(len(original_hashes)),
            "sampled_clip_frames": int(len(clip_hashes)),
            "sample_fps_original": round(1 / original_interval, 3),
            "sample_fps_clip": round(1 / clip_interval, 3),
            "sample_frames_per_second": round((len(original_hashes) + len(clip_hashes)) / elapsed, 2)
            if elapsed else None,
        },
        "method": "Visual-only: sampled 64-bit DCT perceptual hashes with temporal-offset clustering; "
                  "aligned SSIM/PSNR when a match is found. Audio fingerprinting is not computed.",
    }
