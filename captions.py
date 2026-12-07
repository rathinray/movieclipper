"""Caption looks for the 1080x1920 clip, written as ASS subtitles (libass burns them in).

A caption style is a small dict the page sends:

    {"template": "classic" | "highlight" | "box" | "pop" | "minimal" | "bold",
     "position": "bottom" | "middle" | "top",
     "words": 1-4,            words on screen at once
     "size": 70-130,          percent of the template's own size
     "color": "#ffd23f",      accent for highlight and bold
     "subs": true,            false: no captions (the title can still be shown)
     "title": true,           the clip's title in big letters above the movie, for the whole clip
     "title_height": 22,      where the title's middle sits, % of the height from the top
     "title_style": "classic" | "impact" | "box" | "neon" | "cinema" | "comic" | "minimal",
     "title_size": 60-140,    percent of TITLE_SIZE
     "title_color": "#ffffff", the title's letters
     "title_bg": "#000000",   its outline, box or glow (by style)
     "title_caps": false,     ALL CAPS
     "title_x": 50,           where the title sits across, % of the width (its anchor point, see title_align)
     "title_align": "center", "left" | "center" | "right": which side of the text sits at title_x
     "title_dur": 0,          seconds to show it from the clip start; 0 = the whole clip
     "title_anim": "none",    "none" | "fade" | "pop" | "slide": how it comes in
     "title_mode": "auto",    "auto" (the clip's title) | "hook" (its hook line) | "custom" (title_text)
     "title_text": ""}        your own text for "custom"; {n} becomes the clip number

Hindi (Devanagari) text gets a font that has its letters: Arial has none, Nirmala UI ships with Windows.
"""
from __future__ import annotations

import re
from pathlib import Path

TEMPLATES = {
    #            font size, bold, upper, outline, shadow, box, default words
    "classic":   {"size": 88, "bold": True, "upper": True, "outline": 6, "shadow": 0, "box": False, "words": 3},
    "highlight": {"size": 86, "bold": True, "upper": True, "outline": 6, "shadow": 0, "box": False, "words": 3},
    "box":       {"size": 70, "bold": True, "upper": False, "outline": 18, "shadow": 0, "box": True, "words": 4},
    "pop":       {"size": 104, "bold": True, "upper": True, "outline": 8, "shadow": 3, "box": False, "words": 1},
    "minimal":   {"size": 62, "bold": False, "upper": False, "outline": 3, "shadow": 2, "box": False, "words": 4},
    "bold":      {"size": 112, "bold": True, "upper": True, "outline": 9, "shadow": 5, "box": False, "words": 2},
}
# Where the middle of the caption sits, in % of the video height from the top. The page's Top / Middle /
# Bottom buttons are presets; its Height slider can pick any value in HEIGHT_RANGE.
POSITIONS = {"top": 15, "middle": 50, "bottom": 80}
HEIGHT_RANGE = (8, 92)
DEFAULT = {"template": "classic", "position": "bottom", "words": 3, "size": 100, "color": "#ffd23f"}
TITLE_SIZE = 80            # px at 1080x1920
TITLE_HEIGHT = 22          # % from the top: above a widescreen movie in the movie frame
TITLE_RANGE = (3, 97)   # anywhere from the very top to the very bottom
TITLE_SIZE_RANGE = (60, 140)
# The title's looks. font None = the caption font (Arial, or Nirmala UI for Hindi); fonts without Hindi
# letters fall back to Nirmala UI for Devanagari titles.
TITLE_STYLES = {
    #           font,            bold, outline, shadow, spacing, box,   glow,  caps
    "classic": {"font": None, "bold": True, "outline": 7, "shadow": 4, "spacing": 0, "box": False, "glow": False, "caps": False},
    "impact":  {"font": "Impact", "bold": False, "outline": 8, "shadow": 0, "spacing": 1, "box": False, "glow": False, "caps": True},
    "box":     {"font": None, "bold": True, "outline": 20, "shadow": 0, "spacing": 0, "box": True, "glow": False, "caps": False},
    "neon":    {"font": None, "bold": True, "outline": 3, "shadow": 0, "spacing": 1, "box": False, "glow": True, "caps": False},
    "cinema":  {"font": "Georgia", "bold": True, "outline": 0, "shadow": 5, "spacing": 6, "box": False, "glow": False, "caps": True},
    "comic":   {"font": "Comic Sans MS", "bold": True, "outline": 8, "shadow": 5, "spacing": 0, "box": False, "glow": False, "caps": False},
    "minimal": {"font": "Segoe UI", "bold": True, "outline": 0, "shadow": 3, "spacing": 0, "box": False, "glow": False, "caps": False},
}
TITLE_DEFAULT = {"title_style": "classic", "title_size": 100, "title_color": "#ffffff", "title_bg": "#000000", "title_caps": False}
TITLE_ALIGN = {"left": 4, "center": 5, "right": 6}     # ASS \an: middle-left, middle, middle-right
TITLE_ANIMS = ("none", "fade", "pop", "slide")
TITLE_MODES = ("auto", "hook", "custom")
TITLE_MAX_DUR = 60
# emoji and pictographs: libass draws them as empty boxes, so they are left out of the burned-in title
NO_DRAW = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
LATIN_FONT = "Arial"
DEVANAGARI_FONT = "Nirmala UI"
DEVANAGARI = re.compile(r"[ऀ-ॿ]")
HAS_LETTER = re.compile(r"[^\W_]|[ऀ-ॿ]")  # a letter or digit in any script (matras included)


def clean_style(style) -> dict:
    style = style if isinstance(style, dict) else {}
    t = style.get("template") if style.get("template") in TEMPLATES else DEFAULT["template"]
    out = {"template": t,
           "position": style.get("position") if style.get("position") in POSITIONS else DEFAULT["position"]}
    try:
        out["words"] = min(4, max(1, int(style.get("words") or TEMPLATES[t]["words"])))
    except (TypeError, ValueError):
        out["words"] = TEMPLATES[t]["words"]
    try:
        out["size"] = min(130, max(70, int(style.get("size") or 100)))
    except (TypeError, ValueError):
        out["size"] = 100
    try:
        out["height"] = min(HEIGHT_RANGE[1], max(HEIGHT_RANGE[0], round(float(style.get("height")))))
    except (TypeError, ValueError):
        out["height"] = POSITIONS[out["position"]]
    color = str(style.get("color") or DEFAULT["color"])
    out["color"] = color.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else DEFAULT["color"]
    out["subs"] = bool(style.get("subs", True))
    out["title"] = bool(style.get("title", True))
    try:
        out["title_height"] = min(TITLE_RANGE[1], max(TITLE_RANGE[0], round(float(style.get("title_height")))))
    except (TypeError, ValueError):
        out["title_height"] = TITLE_HEIGHT
    ts = style.get("title_style")
    out["title_style"] = ts if ts in TITLE_STYLES else TITLE_DEFAULT["title_style"]
    try:
        out["title_size"] = min(TITLE_SIZE_RANGE[1], max(TITLE_SIZE_RANGE[0], round(float(style.get("title_size")))))
    except (TypeError, ValueError):
        out["title_size"] = TITLE_DEFAULT["title_size"]
    for k in ("title_color", "title_bg"):
        c = str(style.get(k) or TITLE_DEFAULT[k])
        out[k] = c.lower() if re.fullmatch(r"#[0-9a-fA-F]{6}", c) else TITLE_DEFAULT[k]
    out["title_caps"] = bool(style.get("title_caps", TITLE_STYLES[out["title_style"]]["caps"]))
    out["title_align"] = style.get("title_align") if style.get("title_align") in TITLE_ALIGN else "center"
    try:
        out["title_x"] = min(100, max(0, round(float(style.get("title_x")))))
    except (TypeError, ValueError):
        out["title_x"] = 50
    try:
        out["title_dur"] = min(TITLE_MAX_DUR, max(0, round(float(style.get("title_dur") or 0), 1)))
    except (TypeError, ValueError):
        out["title_dur"] = 0
    out["title_anim"] = style.get("title_anim") if style.get("title_anim") in TITLE_ANIMS else "none"
    out["title_mode"] = style.get("title_mode") if style.get("title_mode") in TITLE_MODES else "auto"
    out["title_text"] = str(style.get("title_text") or "").strip()[:90]
    if out["title_mode"] == "custom" and not out["title_text"]:
        out["title_mode"] = "auto"
    return out


def pick_title(style, auto: str, hook: str, number: int) -> str:
    """The words the title shows for clip `number`, by the style's title_mode."""
    st = clean_style(style)
    if st["title_mode"] == "custom":
        return st["title_text"].replace("{n}", str(number))
    if st["title_mode"] == "hook" and (hook or "").strip():
        return hook
    return auto


def title_style_line(st: dict, devanagari: bool) -> str:
    """The ASS style for the title, from clean_style's title fields."""
    ts = TITLE_STYLES[st["title_style"]]
    font = DEVANAGARI_FONT if devanagari else (ts["font"] or LATIN_FONT)
    size = round(TITLE_SIZE * st["title_size"] / 100)
    text, edge = ass_color(st["title_color"]), ass_color(st["title_bg"])
    if ts["box"]:
        border, outline_c, back = 3, edge, edge               # a solid box in the chosen colour
    elif ts["glow"]:
        border, outline_c, back = 1, edge, "&HFF000000"       # the glow is drawn by a blurred layer below
    else:
        border, outline_c, back = 1, edge, "&H90000000"
    return (f"Style: Title,{font},{size},{text},{text},{outline_c},{back},{-1 if ts['bold'] else 0},0,0,0,"
            f"100,100,{ts['spacing']},0,{border},{ts['outline']},{ts['shadow']},5,80,80,0,1")


def title_text(text: str) -> str:
    """The title as libass can draw it: no emoji, no override braces, one line of words."""
    return " ".join(NO_DRAW.sub("", clean_text(text or "", upper=False)).split())[:90]


def ass_color(hex_rgb: str, alpha: int = 0) -> str:
    """#rrggbb -> &HAABBGGRR (ASS stores blue first)."""
    r, g, b = hex_rgb[1:3], hex_rgb[3:5], hex_rgb[5:7]
    return f"&H{alpha:02X}{b}{g}{r}".upper()


def tag_color(hex_rgb: str) -> str:
    """#rrggbb -> &HBBGGRR& for an inline colour override."""
    return f"&H{hex_rgb[5:7]}{hex_rgb[3:5]}{hex_rgb[1:3]}&".upper()


def ass_time(t: float) -> str:
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def clean_text(text: str, upper: bool = True) -> str:
    text = re.sub(r"[{}\\\r\n]", "", text).strip()
    return text.upper() if upper else text


def header(style: dict, devanagari: bool, title_deva: bool | None = None) -> str:
    st = clean_style(style)
    t = TEMPLATES[st["template"]]
    size = round(t["size"] * st["size"] / 100)
    font = DEVANAGARI_FONT if devanagari else LATIN_FONT
    primary = ass_color(st["color"]) if st["template"] == "bold" else "&H00FFFFFF"
    if t["box"]:
        border, outline_c, back = 3, "&H38101010", "&H38101010"   # an opaque dark box behind the words
    else:
        border, outline_c, back = 1, "&H00000000", "&H80000000"
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{size},{primary},&H00FFFFFF,{outline_c},{back},{-1 if t['bold'] else 0},0,0,0,100,100,0,0,{border},{t['outline']},{t['shadow']},5,70,70,0,1
{title_style_line(st, devanagari if title_deva is None else title_deva)}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


# ---------------------------------------------------------------- watermark
# A watermark is a PNG laid over every clip by FFmpeg, under the captions:
#
#     {"kind": "logo" | "text",
#      "image": "<16 hex>.png",  uploaded through /api/logo. For text the page draws the words into
#                                this PNG at their final size, so the preview matches the clip exactly.
#      "x": 0-100, "y": 0-100,   0 = against the left / top edge, 100 = against the right / bottom edge
#      "size": 5-40,             logo width in % of the video width (text images are used as drawn)
#      "opacity": 10-100}        percent
MARK_DEFAULT = {"x": 100, "y": 0, "size": 16, "opacity": 80}
MARK_MARGIN = 0.04  # the mark keeps this fraction of the frame clear of the edges
IMAGE_ID = re.compile(r"[0-9a-f]{16}\.png")


def clean_watermark(mark) -> dict | None:
    """The watermark to draw, or None for no watermark."""
    if not isinstance(mark, dict) or mark.get("kind") not in ("text", "logo"):
        return None
    image = str(mark.get("image") or "")
    if not IMAGE_ID.fullmatch(image):
        return None
    out = {"kind": mark["kind"], "image": image}
    for k, lo, hi in (("x", 0, 100), ("y", 0, 100), ("size", 5, 40), ("opacity", 10, 100)):
        try:
            out[k] = min(hi, max(lo, round(float(mark.get(k)))))
        except (TypeError, ValueError):
            out[k] = MARK_DEFAULT[k]
    return out


def make_ass(words: list[dict], start: float, end: float, path: Path, style: dict | None = None,
             title: str = "") -> int:
    """Write the clip's captions; times relative to the clip start. Returns the number of events.
    `title`: shown in big letters at the top for the whole clip when the style's "title" is on."""
    st = clean_style(style)
    t = TEMPLATES[st["template"]]
    # punctuation-only tokens ("-", "--") are not words: never shown alone or highlighted
    inside = [w for w in words if start <= w["s"] < end and HAS_LETTER.search(w["w"])] if st["subs"] else []
    head = title_text(title) if st["title"] else ""
    deva = any(DEVANAGARI.search(w["w"]) for w in inside) or bool(DEVANAGARI.search(head))
    upper = t["upper"] and not deva
    n = st["words"]
    groups = [inside[i:i + n] for i in range(0, len(inside), n)]
    accent = tag_color(st["color"])
    place = r"{\an5\pos(540,%d)}" % round(1920 * st["height"] / 100)  # centre of the caption at this height
    lines = []
    if head:
        x, y = round(1080 * st["title_x"] / 100), round(1920 * st["title_height"] / 100)
        an = TITLE_ALIGN[st["title_align"]]
        anim = st["title_anim"]
        if anim == "slide":  # rises 90 px into place
            top = r"{\an%d\move(%d,%d,%d,%d,0,350)\fad(200,200)}" % (an, x, y + 90, x, y)
        else:
            top = r"{\an%d\pos(%d,%d)}" % (an, x, y)
            if anim == "fade":
                top += r"{\fad(350,350)}"
            elif anim == "pop":
                top += r"{\fad(120,250)\fscx55\fscy55\t(0,180,\fscx112\fscy112)\t(180,300,\fscx100\fscy100)}"
        t_end = min(end - start, st["title_dur"]) if st["title_dur"] else end - start
        if st["title_caps"] and not DEVANAGARI.search(head):
            head = head.upper()
        if TITLE_STYLES[st["title_style"]]["glow"]:  # a soft blurred copy underneath makes the neon glow
            glow = tag_color(st["title_bg"])
            lines.append(f"Dialogue: 1,{ass_time(0)},{ass_time(t_end)},Title,,0,0,0,,"
                         + top + r"{\bord14\blur14\3c" + glow + r"\c" + glow + "}" + head)
        lines.append(f"Dialogue: 2,{ass_time(0)},{ass_time(t_end)},Title,,0,0,0,,{top}{head}")
    for i, g in enumerate(groups):
        texts = [clean_text(w["w"], upper) for w in g]
        if not any(texts):
            continue
        g_s = g[0]["s"] - start
        g_e = max(g[-1]["e"], g[0]["s"] + 0.4) - start
        if i + 1 < len(groups):
            g_e = min(g_e, groups[i + 1][0]["s"] - start)
        g_e = min(g_e, end - start)
        if g_e <= g_s:
            continue
        if st["template"] == "highlight" and len(g) > 1:
            # one event per word: the spoken word in the accent colour, the rest white
            for k, w in enumerate(g):
                ws = max(g_s, w["s"] - start)
                we = g_e if k + 1 == len(g) else min(g_e, g[k + 1]["s"] - start)
                if we <= ws:
                    continue
                parts = [("{\\c" + accent + "}" + x + "{\\c&HFFFFFF&}") if j == k else x for j, x in enumerate(texts)]
                lines.append(f"Dialogue: 0,{ass_time(ws)},{ass_time(we)},Cap,,0,0,0,,{place}{' '.join(p for p in parts if p)}")
            continue
        text = " ".join(x for x in texts if x)
        if st["template"] == "pop":
            text = "{\\fscx70\\fscy70\\t(0,110,\\fscx106\\fscy106)\\t(110,180,\\fscx100\\fscy100)}" + text
        elif st["template"] == "highlight":
            text = "{\\c" + accent + "}" + text
        lines.append(f"Dialogue: 0,{ass_time(g_s)},{ass_time(g_e)},Cap,,0,0,0,,{place}{text}")
    path.write_text(header(st, deva) + "\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)
