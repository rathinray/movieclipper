"""MovieClipper's movie features: scene kinds, credits, scene-change cuts, the movie frame and the title on top."""
import subprocess
import unittest

import numpy as np

from common import TMP, clipper, frame, is_playable, make_video, make_words
import captions
import framing


def two_shot_video(path, cut_at=10.0, duration=20.0):
    """A widescreen 2.39:1 video: test pattern, then a hard cut to plain red at `cut_at` seconds."""
    if path.exists():
        return path
    size = "1280x536"
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", f"testsrc2=size={size}:rate=25:duration={cut_at}",
                    "-f", "lavfi", "-i", f"color=c=red:size={size}:rate=25:duration={duration - cut_at}",
                    "-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=44100:duration={duration}",
                    "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0[v]", "-map", "[v]", "-map", "2:a",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", str(path)], check=True)
    return path


CUT_VIDEO = two_shot_video(TMP / "two_shots.mp4")


class SceneKinds(unittest.TestCase):
    def test_prompt_asks_for_the_kind(self):
        p = clipper.build_prompt("Dhoom", "[0] hello", 3, 30, 60, "action")
        self.assertIn("action scenes", p)
        self.assertIn("Skip opening and end credits", p)
        self.assertIn('"kind"', p)

    def test_action_scores_motion_dialogue_scores_words(self):
        n = 600
        loud = np.full(n, -30.0)
        motion = np.zeros(n)
        motion[200:260] = 40.0                      # a busy, fast stretch (a fight) with no words
        cuts = np.zeros(n)
        cuts[200:260:3] = 1
        extra = {t: "dhamaka!" for t in range(450, 500, 3)}  # mass words, no motion
        words = make_words(n, extra=extra)
        kw = [["dhamaka"]]
        best = lambda kind: max(clipper.local_candidates(words, loud, n, 40, 60, keywords=kw, motion=(motion, cuts),
                                                         turnwords=([], []), kind=kind), key=lambda c: c["score"])
        self.assertTrue(180 <= best("action")["start"] <= 240, best("action"))
        self.assertTrue(400 <= best("dialogue")["start"] <= 500, best("dialogue"))

    def test_credits_are_skipped_in_full_movies(self):
        two_hours = 7200
        self.assertFalse(clipper.in_movie({"start": 30, "end": 70}, two_hours))       # opening
        self.assertFalse(clipper.in_movie({"start": 6900, "end": 6950}, two_hours))   # end credits
        self.assertTrue(clipper.in_movie({"start": 3000, "end": 3050}, two_hours))
        self.assertTrue(clipper.in_movie({"start": 10, "end": 40}, 600))              # short video: anything goes


class SceneCuts(unittest.TestCase):
    def test_finds_the_hard_cut(self):
        found = clipper.scene_changes(CUT_VIDEO, 7.0, 13.0)
        self.assertTrue(any(abs(t - 10.0) < 0.1 for t in found), found)

    def test_start_moves_onto_the_cut(self):
        s, e = clipper.snap_to_scenes(CUT_VIDEO, 9.3, 18.0, words=[])
        self.assertAlmostEqual(s, 10.0, delta=0.1)  # 0.7 s inwards, within SNAP_IN
        self.assertEqual(e, 18.0)  # no cut near the end: unchanged
        s, e = clipper.snap_to_scenes(CUT_VIDEO, 11.5, 18.0, words=[])
        self.assertAlmostEqual(s, 10.0, delta=0.1)  # 1.5 s outwards, within SNAP_OUT
        self.assertEqual(clipper.snap_to_scenes(CUT_VIDEO, 8.5, 18.0, words=[])[0], 8.5)  # 1.5 s in: too far

    def test_end_moves_onto_the_cut(self):
        s, e = clipper.snap_to_scenes(CUT_VIDEO, 2.0, 10.8, words=[])
        self.assertEqual(s, 2.0)
        self.assertAlmostEqual(e, 10.0 - 0.04, delta=0.1)

    def test_never_cuts_a_word(self):
        words = [{"w": "ruko", "s": 9.6, "e": 10.4}]  # spoken across the cut
        self.assertEqual(clipper.snap_to_scenes(CUT_VIDEO, 9.3, 18.0, words), (9.3, 18.0))
        words = [{"w": "suno", "s": 9.4, "e": 9.8}]  # inside the clip before the cut: moving would drop it
        self.assertEqual(clipper.snap_to_scenes(CUT_VIDEO, 9.3, 18.0, words), (9.3, 18.0))


class MovieFrameAndTitle(unittest.TestCase):
    def test_movie_is_the_default_layout(self):
        self.assertEqual(framing.clean(None), {"mode": "movie", "zoom": 1.2, "pos": 0.5, "bg": "blur"})
        self.assertEqual(framing.clean({"mode": "movie", "zoom": 9})["zoom"], 1.6)

    def test_title_event_and_emoji_dropped(self):
        path = TMP / "title.ass"
        captions.make_ass([{"w": "hello", "s": 1, "e": 1.5}], 0, 20, path, {}, title="Entry ho toh aisi 🔥")
        text = path.read_text(encoding="utf-8")
        self.assertIn("Style: Title,", text)
        title_line = next(l for l in text.splitlines() if ",Title," in l)
        self.assertIn("Entry ho toh aisi", title_line)
        self.assertNotIn("🔥", title_line)
        self.assertIn("0:00:20.00", title_line)  # shown for the whole clip
        captions.make_ass([], 0, 20, path, {"title": False}, title="Entry")
        self.assertNotIn(",Title,", path.read_text(encoding="utf-8").split("[Events]")[1])

    def test_render_movie_frame_with_title(self):
        out = TMP / "movie_out"
        out.mkdir(exist_ok=True)
        words = [{"w": w, "s": 2 + i * 0.5, "e": 2.4 + i * 0.5} for i, w in enumerate("this is a test".split())]
        clip = clipper.render_clip(CUT_VIDEO, words, 0.0, 6.0, out, "movie_clip", quality="standard",
                                   layout={"mode": "movie", "zoom": 1.0, "pos": 0.5}, style={}, title="Big Title")
        self.assertTrue(is_playable(clip))
        img = frame(clip, 3.0)
        h = img.shape[0]
        # the movie band is in the middle; above it the blurred background is much darker than the test pattern
        middle = img[int(h * 0.45):int(h * 0.55)].mean()
        self.assertGreater(middle, 40)
        self.assertIn(",Title,", (out / "movie_clip.ass").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
