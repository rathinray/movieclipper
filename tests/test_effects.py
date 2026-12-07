"""Effects set before making clips: flip, speed, pitch and colour filters."""
import unittest

import numpy as np
from fastapi.testclient import TestClient

from common import TMP, clipper, frame, is_playable, make_video, make_words, probe
import app as server
import effects

VIDEO = make_video(TMP / "fx90.mp4", duration=90)
OUT = TMP / "effects"
OUT.mkdir(exist_ok=True)


def length(path) -> float:
    return float(probe(path)["format"]["duration"])


def has_audio(path) -> bool:
    return any(s["codec_type"] == "audio" for s in probe(path)["streams"])


class Clean(unittest.TestCase):
    def test_bad_input_means_no_effect(self):
        self.assertEqual(effects.clean(None), effects.DEFAULT)
        self.assertEqual(effects.clean({"speed": "fast", "pitch": None, "filter": "nope"}), effects.DEFAULT)
        self.assertFalse(effects.active({"speed": 1, "pitch": 0}))

    def test_values_are_clamped(self):
        fx = effects.clean({"flip": 1, "speed": 9, "pitch": -20, "filter": "warm"})
        self.assertEqual(fx, {"flip": True, "speed": effects.SPEED_MAX, "pitch": -effects.PITCH_MAX, "filter": "warm"})
        self.assertEqual(effects.clean({"speed": 0.1})["speed"], effects.SPEED_MIN)

    def test_audio_chain(self):
        self.assertEqual(effects.audio_filter({}), "")
        self.assertEqual(effects.audio_filter({"speed": 1.2}), "atempo=1.2")
        self.assertIn("asetrate=", effects.audio_filter({"pitch": 2}))

    def test_graph_keeps_captions_last(self):
        g = "[0:v]scale=1080:1920,ass=c.ass[v]"
        out = effects.picture(g, "c.ass", {"flip": True, "filter": "bw"})
        self.assertTrue(out.endswith(",hue=s=0,eq=contrast=1.1,hflip,ass=c.ass[v]"))
        self.assertTrue(effects.speed_video(out, {"speed": 1.25}).endswith("ass=c.ass,setpts=PTS/1.25[v]"))


class Render(unittest.TestCase):
    def test_every_filter_renders(self):
        for name in effects.FILTERS:
            with self.subTest(filter=name):
                p = clipper.render_clip(VIDEO, [], 10, 12, OUT, f"f_{name}", quality="standard",
                                        fx={"filter": name})
                self.assertTrue(is_playable(p))

    def test_speed_changes_length_and_keeps_sound(self):
        words = make_words(90)
        fast = clipper.render_clip(VIDEO, words, 10, 22, OUT, "fast", quality="standard",
                                   fx={"speed": 1.5, "pitch": 2})
        slow = clipper.render_clip(VIDEO, words, 10, 19, OUT, "slow", quality="standard",
                                   fx={"speed": 0.75, "pitch": -2})
        self.assertAlmostEqual(length(fast), 8.0, delta=0.3)
        self.assertAlmostEqual(length(slow), 12.0, delta=0.3)
        for p in (fast, slow):
            self.assertTrue(is_playable(p))
            self.assertTrue(has_audio(p))

    def test_pitch_only_keeps_length(self):
        p = clipper.render_clip(VIDEO, [], 10, 16, OUT, "pitch", quality="standard", fx={"pitch": 3})
        self.assertAlmostEqual(length(p), 6.0, delta=0.3)
        self.assertTrue(has_audio(p))

    def test_flip_mirrors_the_picture(self):
        lay = {"mode": "center", "x": 0.0}  # the left edge of the test pattern
        a = frame(clipper.render_clip(VIDEO, [], 10, 12, OUT, "plain", quality="standard", layout=lay), 1.0)
        b = frame(clipper.render_clip(VIDEO, [], 10, 12, OUT, "flip", quality="standard", layout=lay,
                                      fx={"flip": True}), 1.0)
        mid = slice(700, 1200)  # away from the title and captions
        diff_plain = np.abs(a[mid].astype(int) - b[mid].astype(int)).mean()
        diff_mirror = np.abs(a[mid].astype(int) - b[mid, ::-1].astype(int)).mean()
        self.assertLess(diff_mirror, diff_plain)

    def test_effects_with_watermark(self):
        mark = {"kind": "text", "image": "x.png", "x": 100, "y": 0, "size": 16, "opacity": 80}
        png = OUT / "mark.png"
        import subprocess
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=white:s=200x60",
                        "-frames:v", "1", str(png)], check=True)
        p = clipper.render_clip(VIDEO, [], 10, 14, OUT, "fxmark", quality="standard",
                                watermark={**mark, "path": str(png)},
                                fx={"flip": True, "speed": 1.25, "filter": "vivid"})
        self.assertTrue(is_playable(p))
        self.assertAlmostEqual(length(p), 3.2, delta=0.3)


class Api(unittest.TestCase):
    def test_job_takes_effects(self):
        seen = {}
        real = server._run_job
        server._run_job = lambda *a: seen.update(extra=a[-1])
        try:
            r = TestClient(server.app).post("/api/jobs", json={
                "url": "https://example.com/v", "effects": {"flip": True, "speed": 3, "filter": "bogus"}})
        finally:
            server._run_job = real
        self.assertEqual(r.status_code, 200)
        import time
        for _ in range(50):
            if seen:
                break
            time.sleep(0.02)
        self.assertEqual(seen["extra"]["fx"], {"flip": True, "speed": 1.5, "pitch": 0.0, "filter": "none"})


if __name__ == "__main__":
    unittest.main()


class Backgrounds(unittest.TestCase):
    def test_bad_background_means_blur(self):
        import framing
        self.assertEqual(framing.clean({"mode": "fit", "bg": "pink"})["bg"], "blur")
        self.assertNotIn("bg", framing.clean({"mode": "center"}))

    def test_black_and_white_fill_the_space(self):
        for mode in ("movie", "fit", "custom"):
            for bg, value in (("black", 0), ("white", 255)):
                with self.subTest(mode=mode, bg=bg):
                    p = clipper.render_clip(VIDEO, [], 10, 12, OUT, f"bg_{mode}_{bg}", quality="standard",
                                            layout={"mode": mode, "bg": bg, "pos": 0.5})
                    self.assertTrue(is_playable(p))
                    corner = frame(p, 1.0)[1890:1915, 10:60].astype(int)  # bottom-left, outside the picture
                    self.assertLess(abs(corner.mean() - value), 25)


class TitleStyles(unittest.TestCase):
    def test_clean_defaults_and_limits(self):
        import captions
        st = captions.clean_style({})
        self.assertEqual((st["title_style"], st["title_size"], st["title_color"], st["title_bg"], st["title_caps"]),
                         ("classic", 100, "#ffffff", "#000000", False))
        st = captions.clean_style({"title_style": "nope", "title_size": 999, "title_color": "red", "title_bg": "#FF3D7F"})
        self.assertEqual((st["title_style"], st["title_size"], st["title_color"], st["title_bg"]), ("classic", 140, "#ffffff", "#ff3d7f"))
        self.assertTrue(captions.clean_style({"title_style": "impact"})["title_caps"])  # the style's own default

    def test_ass_lines(self):
        import captions
        path = OUT / "ttl.ass"
        captions.make_ass([], 0, 10, path, {"title_style": "impact", "title_size": 120}, title="Entry ho toh aisi")
        text = path.read_text(encoding="utf-8")
        self.assertIn("Style: Title,Impact,96,", text)
        self.assertIn("}ENTRY HO TOH AISI", text)
        captions.make_ass([], 0, 10, path, {"title_style": "neon", "title_bg": "#ff3d7f"}, title="Entry")
        lines = [l for l in path.read_text(encoding="utf-8").splitlines() if ",Title," in l and l.startswith("Dialogue")]
        self.assertEqual(len(lines), 2)  # the glow layer and the text
        self.assertIn(r"\blur14", lines[0])
        captions.make_ass([], 0, 10, path, {"title_caps": True}, title="एंट्री हो तो ऐसी")
        self.assertIn("Nirmala UI", path.read_text(encoding="utf-8").split("Style: Title,")[1].split(",")[0])

    def test_every_title_style_renders(self):
        import captions
        for name in captions.TITLE_STYLES:
            with self.subTest(style=name):
                p = clipper.render_clip(VIDEO, [], 10, 12, OUT, f"ttl_{name}", quality="standard",
                                        style={"title_style": name, "title_bg": "#ff3d7f"}, title="Entry ho toh aisi")
                self.assertTrue(is_playable(p))


class SubtitlesOff(unittest.TestCase):
    def test_no_transcribing_no_captions_title_kept(self):
        from common import stub_download
        real_dl, real_whisper = clipper.download, clipper.whisper_words
        clipper.download = stub_download(VIDEO, None)

        def no_whisper(*a, **k):
            raise AssertionError("Whisper must not run with subtitles off")
        clipper.whisper_words = no_whisper
        try:
            out = OUT / "subs_off"
            res = clipper.process("https://example.com/v", out, count=1, min_len=6, max_len=8, env={"LLM_PROVIDER": "none"},
                                  quality="standard", style={"subs": False, "title": True}, motion=False, snap=False)
        finally:
            clipper.download, clipper.whisper_words = real_dl, real_whisper
        self.assertEqual(res["subtitles"]["source"], "off")
        ass = (out / res["clips"][0]["file"]).with_suffix(".ass")
        events = [l for l in ass.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue")]
        self.assertTrue(events)
        self.assertTrue(all(",Title," in l for l in events))  # the title only, no captions
        self.assertTrue(is_playable(out / res["clips"][0]["file"]))


class TitlePlacement(unittest.TestCase):
    def test_what_where_when(self):
        import captions
        self.assertEqual(captions.pick_title({"title_mode": "custom", "title_text": "Part {n}"}, "Auto", "Hook", 3), "Part 3")
        self.assertEqual(captions.pick_title({"title_mode": "hook"}, "Auto", "Hook", 1), "Hook")
        self.assertEqual(captions.pick_title({"title_mode": "hook"}, "Auto", "", 1), "Auto")  # no hook: the title
        self.assertEqual(captions.pick_title({"title_mode": "custom", "title_text": "  "}, "Auto", "Hook", 1), "Auto")
        path = OUT / "place.ass"
        captions.make_ass([], 0, 20, path, {"title_align": "right", "title_x": 94, "title_height": 85, "title_dur": 3.5,
                                            "title_anim": "fade"}, title="Climax")
        line = next(l for l in path.read_text(encoding="utf-8").splitlines() if l.startswith("Dialogue") and ",Title," in l)
        self.assertIn(r"{\an6\pos(1015,1632)}{\fad(350,350)}Climax", line)
        self.assertIn(",0:00:03.50,", line)  # only the first 3.5 seconds

    def test_animated_title_renders(self):
        for anim in ("pop", "slide"):
            with self.subTest(anim=anim):
                p = clipper.render_clip(VIDEO, [], 10, 13, OUT, f"anim_{anim}", quality="standard",
                                        style={"title_anim": anim, "title_x": 10, "title_align": "left", "title_dur": 2},
                                        title="Entry ho toh aisi")
                self.assertTrue(is_playable(p))
