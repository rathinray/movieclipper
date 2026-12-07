"""Read-only video metadata, hash, and visual similarity comparison."""

from __future__ import annotations

import hashlib
import json
import math
import re
import shutil
import subprocess
from fractions import Fraction
from pathlib import Path


class InvalidVideoError(ValueError):
    """An input is not a readable video or FFmpeg cannot decode it."""


class VideoToolError(RuntimeError):
    """FFmpeg/FFprobe is unavailable or could not complete the comparison."""


def _run(command: list[str], tool: str, timeout: int) -> subprocess.CompletedProcess:
    if not shutil.which(tool):
        raise VideoToolError(f"{tool} is not installed or is not on PATH")
    try:
        return subprocess.run(command, capture_output=True, text=True, errors="replace", timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise VideoToolError(f"{tool} could not complete the comparison") from exc


def _rate(value: str | None) -> float | None:
    try:
        rate = float(Fraction(value or "0/0"))
    except (ValueError, ZeroDivisionError, TypeError):
        return None
    return rate if math.isfinite(rate) and rate > 0 else None


def _bitrate(value) -> int | None:
    try:
        result = int(value)
    except (TypeError, ValueError):
        return None
    return result if result > 0 else None


def _metadata(path: Path) -> dict:
    result = _run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,bit_rate:"
         "format=duration,bit_rate", "-of", "json", str(path)],
        "ffprobe", timeout=60,
    )
    if result.returncode != 0:
        raise InvalidVideoError("One of the uploaded files is not a readable video")
    try:
        probed = json.loads(result.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        raise InvalidVideoError("FFprobe returned invalid video metadata") from exc

    streams = probed.get("streams") or []
    video = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
    audio = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
    if not video or not video.get("width") or not video.get("height"):
        raise InvalidVideoError("Each file must contain a readable video stream")

    fps = _rate(video.get("avg_frame_rate")) or _rate(video.get("r_frame_rate"))
    if fps is None:
        raise InvalidVideoError("Could not determine the video frame rate")
    format_info = probed.get("format") or {}
    try:
        duration = float(format_info["duration"])
        if not math.isfinite(duration) or duration < 0:
            duration = None
    except (KeyError, TypeError, ValueError):
        duration = None

    bitrate = _bitrate(format_info.get("bit_rate"))
    if bitrate is None:
        stream_rates = [_bitrate(stream.get("bit_rate")) for stream in streams]
        known_rates = [rate for rate in stream_rates if rate is not None]
        bitrate = sum(known_rates) if known_rates else None

    return {
        "duration_seconds": duration,
        "resolution": f"{video['width']}x{video['height']}",
        "fps": round(fps, 6),
        "video_codec": video.get("codec_name"),
        "audio_codec": audio.get("codec_name") if audio else None,
        "bitrate_bps": bitrate,
        "_width": int(video["width"]),
        "_height": int(video["height"]),
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _rating(percent: float) -> str:
    if percent >= 95:
        return "Nearly Identical"
    if percent >= 80:
        return "High Similarity"
    if percent >= 50:
        return "Moderate Difference"
    return "Low Similarity"


def _metrics(path_a: Path, path_b: Path, metadata_a: dict,
             start_time_a: float = 0.0) -> tuple[float, float | None]:
    width, height = metadata_a["_width"], metadata_a["_height"]
    fps = metadata_a["fps"]
    graph = (
        "[0:v:0]setpts=PTS-STARTPTS,setsar=1,format=yuv420p,split=2[a_ssim][a_psnr];"
        f"[1:v:0]setpts=PTS-STARTPTS,scale={width}:{height}:flags=bicubic,"
        f"fps={fps:.8f},setsar=1,format=yuv420p,split=2[b_ssim][b_psnr];"
        "[a_ssim][b_ssim]ssim=shortest=1[ssim_out];"
        "[a_psnr][b_psnr]psnr=shortest=1[psnr_out]"
    )
    command = ["ffmpeg", "-hide_banner", "-nostats", "-v", "info"]
    if start_time_a > 0:
        command.extend(["-ss", f"{start_time_a:.6f}"])
    command.extend([
         "-i", str(path_a), "-i", str(path_b),
         "-filter_complex", graph, "-map", "[ssim_out]", "-map", "[psnr_out]",
         "-f", "null", "-"])
    result = _run(
        command,
        "ffmpeg", timeout=600,
    )
    if result.returncode != 0:
        detail = (result.stderr or "").strip().splitlines()
        message = detail[-1][:240] if detail else "unknown FFmpeg error"
        raise InvalidVideoError(f"FFmpeg could not compare these videos: {message}")

    ssim_values = re.findall(r"\bAll:\s*([0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?)", result.stderr)
    psnr_values = re.findall(
        r"\baverage:\s*(inf|[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?)",
        result.stderr, re.IGNORECASE,
    )
    if not ssim_values or not psnr_values:
        raise VideoToolError("FFmpeg did not return SSIM and PSNR summaries")

    ssim_score = float(ssim_values[-1])
    if not math.isfinite(ssim_score):
        raise VideoToolError("FFmpeg returned an invalid SSIM score")
    ssim_score = min(1.0, max(0.0, ssim_score))
    psnr_text = psnr_values[-1]
    psnr_db = None if psnr_text.lower() == "inf" else float(psnr_text)
    if psnr_db is not None and not math.isfinite(psnr_db):
        raise VideoToolError("FFmpeg returned an invalid PSNR score")
    return ssim_score, psnr_db


def inspect_video(path: Path) -> dict:
    """Return public ffprobe metadata for one video."""
    metadata = _metadata(Path(path))
    return {key: value for key, value in metadata.items() if not key.startswith("_")}


def compare_video_files(path_a: Path, path_b: Path, start_time_a: float = 0.0) -> dict:
    """Return file hashes, ffprobe summaries, and FFmpeg SSIM/PSNR metrics."""
    path_a, path_b = Path(path_a), Path(path_b)
    try:
        start_time_a = float(start_time_a)
    except (TypeError, ValueError) as exc:
        raise InvalidVideoError("Comparison start time must be a number") from exc
    if not math.isfinite(start_time_a) or start_time_a < 0:
        raise InvalidVideoError("Comparison start time must be a non-negative number")
    metadata_a = _metadata(path_a)
    metadata_b = _metadata(path_b)
    hash_a = _sha256(path_a)
    hash_b = _sha256(path_b)
    ssim_score, psnr_db = _metrics(path_a, path_b, metadata_a, start_time_a)
    similarity_percent = round(ssim_score * 100, 2)

    return {
        "exact_file_match": hash_a == hash_b,
        "sha256": {"video_a": hash_a, "video_b": hash_b},
        "metadata": {
            "video_a": {key: value for key, value in metadata_a.items() if not key.startswith("_")},
            "video_b": {key: value for key, value in metadata_b.items() if not key.startswith("_")},
        },
        "ssim_score": ssim_score,
        "similarity_percent": similarity_percent,
        "rating": _rating(similarity_percent),
        "psnr_db": psnr_db,
        "psnr_is_infinite": psnr_db is None,
    }
