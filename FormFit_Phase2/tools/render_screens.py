"""Render every GUI screen by driving the REAL session + context engine.

No camera or sockets: synthetic skeletons stand in for MediaPipe, and the
DollarPy classifier labels synthetic repetitions.  Output: screenshots/*.png
    python tools/render_screens.py
"""
import datetime as dt
import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from config import DATA_DIR, SHOT_DIR  # noqa: E402
from context_engine import ContextEngine  # noqa: E402
from session import Session  # noqa: E402
from dollar_classifier import MovementClassifier  # noqa: E402
from exercise_rules import RepCounter  # noqa: E402
from gui_client import Renderer  # noqa: E402
from tools.synthetic import body, landmarks, rep_frames  # noqa: E402

EVENING = dt.datetime(2026, 11, 2, 19, 30)


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def stand(variant="good", p=0.0, kind="squat"):
    return landmarks(body(kind, p, variant), noise=0)


def pose(s, clk, lm=None, gesture=None, visible=True, hand=True):
    s.on_pose({"body_visible": visible, "hand_visible": hand, "gesture": gesture,
               "landmarks": [p[:3] for p in lm] if lm else None, "fps": 24.0}, clk.t)


def hold(s, clk, gesture, seconds, lm):
    steps = int(round(seconds / 0.1)) + 1
    for _ in range(steps):
        clk.t += 0.1
        pose(s, clk, lm, gesture)
        s.tick(clk.t)


def release(s, clk, lm):
    clk.t += 0.1
    pose(s, clk, lm, None)
    s.tick(clk.t)


def new_session(data, user, clk):
    eng = ContextEngine(data, clock=lambda: EVENING)
    s = Session(eng, clock=clk)
    s.on_bluetooth(user)
    return s


def main():
    pygame.init()
    SHOT_DIR.mkdir(exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    shutil.copytree(DATA_DIR, data)
    (data / "history.json").unlink(missing_ok=True)
    r = Renderer(simulated_note=True)
    clf = MovementClassifier()
    shots = []

    def shot(s, name, t=0.0):
        snap = s.snapshot(clk.t)
        r.draw(snap, None, t)
        path = SHOT_DIR / f"{name}.png"
        pygame.image.save(r.surface, str(path))
        shots.append((name, snap["screen"], snap["content"]["fired"]))

    clk = Clock()
    s = new_session(data, "U001", clk)
    up = stand()
    pose(s, clk, up)
    hold(s, clk, "palm", 1.2, up)
    shot(s, "S01_welcome")
    hold(s, clk, "palm", 1.0, up)
    release(s, clk, up)
    shot(s, "S02_setup")
    hold(s, clk, "palm", 2.1, up)
    release(s, clk, up)
    hold(s, clk, "thumbs_up", 1.0, up)
    shot(s, "S03_equipment")
    hold(s, clk, "thumbs_up", 1.1, up)
    release(s, clk, up)
    shot(s, "S04_suggestions_omar")
    s.on_command("swipe_right", clk.t)
    s.on_command("swipe_left", clk.t)
    hold(s, clk, "thumbs_up", 2.1, up)
    release(s, clk, up)
    shot(s, "S05_preview", t=0.8)
    hold(s, clk, "thumbs_up", 2.1, up)
    release(s, clk, up)
    clk.t += 1.2
    pose(s, clk, up)
    s.tick(clk.t)
    shot(s, "S06_position_check")
    clk.t += 2.0
    pose(s, clk, up)
    s.tick(clk.t)

    # four good reps, then knee cue reps -- labels come from the real DollarPy classifier
    rc = RepCounter("squat")
    for i in range(7):
        variant = "good" if i < 4 else "knees_in"
        for lm in rep_frames("squat", variant, seed=50 + i):
            rep = rc.update(lm)
            if rep:
                label, score = clf.classify(rep["frames"], allowed_rule="squat")
                s.on_rep({"label": label, "score": score, "cue": rep["cue"], "matches": True,
                          "min_angle": rep["extreme_angle"]}, clk.t)
        pose(s, clk, up)
        s.tick(clk.t)
        if i == 3:
            pose(s, clk, landmarks(body("squat", 0.55, "good"), noise=0))
            shot(s, "S07_active_good_form")
    pose(s, clk, landmarks(body("squat", 0.7, "knees_in"), noise=0))
    shot(s, "S08_knee_cue")
    clk.t += 0.1
    pose(s, clk, None, visible=False, hand=False)
    clk.t += 1.0
    pose(s, clk, None, visible=False, hand=False)
    s.tick(clk.t)
    shot(s, "S09_tracking_interrupted")
    pose(s, clk, up)
    clk.t += 1.2
    pose(s, clk, up)
    s.tick(clk.t)
    clk.t += 3.1
    s.tick(clk.t)
    # finish the set -> rest
    for i in range(10):
        for lm in rep_frames("squat", "good", seed=80 + i):
            rep = rc.update(lm)
            if rep:
                label, score = clf.classify(rep["frames"], allowed_rule="squat")
                s.on_rep({"label": label, "score": score, "cue": rep["cue"], "matches": True,
                          "min_angle": rep["extreme_angle"]}, clk.t)
        pose(s, clk, up)
        s.tick(clk.t)
        if s.screen == "S11":
            break
    clk.t += 20
    s.tick(clk.t)
    shot(s, "S11_rest")
    # palm pause during next position check, then two-stage finish
    hold(s, clk, "thumbs_up", 2.1, up)
    release(s, clk, up)
    for _ in range(3):
        for lm in rep_frames("squat", "good", seed=200):
            rep = rc.update(lm)
            if rep:
                s.on_rep({"label": "squat_good", "score": 0.81, "cue": None}, clk.t)
    clk.t += 3.2
    pose(s, clk, up)
    s.tick(clk.t)
    clk.t += 0.1
    s.tick(clk.t)
    for _ in range(3):
        for lm in rep_frames("squat", "good", seed=201):
            rep = rc.update(lm)
            if rep:
                s.on_rep({"label": "squat_good", "score": 0.84, "cue": None}, clk.t)
    hold(s, clk, "palm", 2.1, up)
    release(s, clk, up)
    hold(s, clk, "crossed", 2.1, up)
    release(s, clk, up)
    shot(s, "S10_paused_finish_confirm")
    hold(s, clk, "crossed", 2.1, up)
    release(s, clk, up)
    s.on_bluetooth("U002")             # a second registered phone walks in
    shot(s, "S12_summary")

    # same screen, different context: Arabic + knee limitation user, and a guest
    clk2 = Clock()
    s2 = new_session(data, "U002", clk2)
    s2.screen = "S04"
    s2.equipment = ["dumbbell"]
    shot(s2, "S04_suggestions_laila_ar_knee")
    s3 = new_session(data, None, clk2)
    s3.screen = "S04"
    s3.equipment = []
    shot(s3, "S04_suggestions_guest_bodyweight")
    # returning user: history from the first run is now loaded
    s4 = new_session(data, "U001", clk2)
    pose(s4, clk2, up)
    shot(s4, "S01_welcome_returning_omar")

    for name, scr, fired in shots:
        print(f"{name:34s} {scr}  | " + " | ".join(fired))
    shutil.rmtree(tmp)


if __name__ == "__main__":
    main()
