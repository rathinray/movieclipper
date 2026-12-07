"""Clip effects chosen before rendering: mirror (flip), playback speed, voice pitch and a colour filter.

They are applied by FFmpeg while the clip is rendered (clipper.render_clip):
- the colour filter and the flip act on the framed picture, before the title, captions and watermark,
  so the text is never mirrored or tinted;
- speed changes picture and sound together (captions stay in sync because they are burned in first);
- pitch moves the voice up or down without changing the speed.
"""

from __future__ import annotations

SPEED_MIN, SPEED_MAX = 0.75, 1.5
PITCH_MAX = 4.0  # semitones up or down
RATE = 48000     # audio is resampled to this before the pitch shift

# name: (label, FFmpeg filter). The page has matching CSS filters for its preview.
FILTERS = {
    "none": ("None", ""),
    "vivid": ("Vivid", "eq=saturation=1.35:contrast=1.08"),
    "warm": ("Warm", "colorbalance=rs=.08:gs=.02:bs=-.08:rm=.06:bm=-.06,eq=saturation=1.1"),
    "cool": ("Cool", "colorbalance=rs=-.06:bs=.08:rm=-.04:bm=.06"),
    "cinematic": ("Cinematic", "colorbalance=rs=-.05:bs=.08:rh=.08:bh=-.06,eq=contrast=1.1:saturation=1.1"),
    "dramatic": ("Dramatic", "eq=contrast=1.25:saturation=0.9,vignette=PI/5"),
    "bright": ("Bright", "eq=brightness=0.05:contrast=1.05:saturation=1.1"),
    "vintage": ("Vintage", "curves=preset=vintage"),
    "bw": ("Black & white", "hue=s=0,eq=contrast=1.1"),
}

DEFAULT = {"flip": False, "speed": 1.0, "pitch": 0.0, "filter": "none"}


def _num(v, lo: float, hi: float, default: float) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if f != f:  # NaN
        return default
    return round(min(hi, max(lo, f)), 2)


def clean(fx) -> dict:
    """A safe effects dict from whatever the page sent (missing or bad values fall back to no effect)."""
    fx = fx if isinstance(fx, dict) else {}
    name = str(fx.get("filter") or "none")
    return {"flip": bool(fx.get("flip", False)),
            "speed": _num(fx.get("speed", 1.0), SPEED_MIN, SPEED_MAX, 1.0),
            "pitch": _num(fx.get("pitch", 0.0), -PITCH_MAX, PITCH_MAX, 0.0),
            "filter": name if name in FILTERS else "none"}


def active(fx: dict | None) -> bool:
    return bool(fx) and clean(fx) != DEFAULT


def picture(graph: str, ass_name: str, fx: dict | None) -> str:
    """Add the colour filter and flip just before the captions are burned in."""
    fx = clean(fx)
    steps = [s for s in (FILTERS[fx["filter"]][1], "hflip" if fx["flip"] else "") if s]
    if not steps:
        return graph
    tail = f",ass={ass_name}[v]"
    assert graph.endswith(tail)
    return graph[:-len(tail)] + "," + ",".join(steps) + tail


def speed_video(graph: str, fx: dict | None) -> str:
    """Speed the finished picture (with its captions and watermark) up or down."""
    s = clean(fx)["speed"]
    if s == 1.0:
        return graph
    assert graph.endswith("[v]")
    return graph[:-3] + f",setpts=PTS/{s:g}[v]"


def audio_filter(fx: dict | None) -> str:
    """The -af chain for speed and pitch, or "" for none."""
    fx = clean(fx)
    speed, pitch = fx["speed"], fx["pitch"]
    if pitch == 0.0:
        return f"atempo={speed:g}" if speed != 1.0 else ""
    r = 2 ** (pitch / 12)  # playing faster by r raises the pitch by `pitch` semitones ...
    # ... and atempo then brings the tempo back to the chosen speed
    return f"aresample={RATE},asetrate={round(RATE * r)},aresample={RATE},atempo={speed / r:.6f}"


def duration(seconds: float, fx: dict | None) -> float:
    """Length of the rendered clip for `seconds` of source."""
    return seconds / clean(fx)["speed"]


def describe(fx: dict | None) -> str:
    fx = clean(fx)
    parts = []
    if fx["flip"]:
        parts.append("flipped")
    if fx["speed"] != 1.0:
        parts.append(f"{fx['speed']:g}x speed")
    if fx["pitch"]:
        parts.append(f"pitch {fx['pitch']:+g}")
    if fx["filter"] != "none":
        parts.append(FILTERS[fx["filter"]][0].lower() + " filter")
    return ", ".join(parts)
