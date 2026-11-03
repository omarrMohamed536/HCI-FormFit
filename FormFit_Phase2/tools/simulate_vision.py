"""Camera-free stand-in for vision_service.py (demo + integration testing).

Connects to the hub twice over sockets: as "vision" (sends pose / rep messages
exactly like the real service) and as an observer "gui" (reads the state so it
can act like a user: hold a palm on S01, do squats on S07, ...).  Repetitions
are synthetic skeletons pushed through the REAL RepCounter and DollarPy
classifier.  Start it instead of vision_service.py:

    python tools/simulate_vision.py            # plays one full session
"""
import argparse
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import HUB_HOST, HUB_PORT  # noqa: E402
from protocol import connect  # noqa: E402
from exercise_rules import RepCounter  # noqa: E402
from dollar_classifier import MovementClassifier  # noqa: E402
from tools.synthetic import body, landmarks, rep_frames  # noqa: E402

RULE_OF = {"goblet_squat": "squat", "bodyweight_squat": "squat", "box_squat": "box_squat",
           "db_shoulder_press": "press", "db_romanian_deadlift": "hinge", "db_bicep_curl": "curl"}
KIND = {"squat": "squat", "box_squat": "squat", "press": "press", "hinge": "hinge", "curl": "curl"}

# what the simulated user does on each screen
POLICY = {"S01": "palm", "S02": "palm", "S03": "thumbs_up", "S04": "thumbs_up",
          "S05": "thumbs_up", "S11": "thumbs_up", "S12": "crossed"}


class Simulator:
    def __init__(self, host, port, speed=1.0, knee_reps=(3, 4), lose_at=6, verbose=True):
        self.vis = connect("vision", host, port, verbose=verbose)
        self.obs = connect("gui", host, port, verbose=verbose)
        self.state = None
        self.mode, self.exercise = "nav", None
        self.counter = None
        self.clf = MovementClassifier()
        self.speed = speed
        self.knee_reps = set(knee_reps)
        self.lose_at = lose_at
        self.rep_index = 0
        self.lost_done = False
        self.screens = []
        self.verbose = verbose
        threading.Thread(target=self._read_state, daemon=True).start()
        threading.Thread(target=self._read_mode, daemon=True).start()

    def _read_state(self):
        for m in self.obs.messages():
            if m.get("type") == "state":
                self.state = m
                if not self.screens or self.screens[-1] != m["screen"]:
                    self.screens.append(m["screen"])

    def _read_mode(self):
        for m in self.vis.messages():
            if m.get("type") == "set_mode":
                self.mode, self.exercise = m["mode"], m.get("exercise")
                rule = RULE_OF.get(self.exercise)
                if rule and (m.get("reset") or not self.counter):
                    self.counter = RepCounter(rule)

    def pose(self, lm, gesture=None, visible=True, crossed=False):
        self.vis.send({"type": "pose", "body_visible": visible, "hand_visible": gesture is not None,
                       "gesture": None if crossed else gesture, "crossed": crossed, "swipe": None,
                       "fps": 30.0, "landmarks": [p[:3] for p in lm] if lm else None})

    def sleep(self, s):
        time.sleep(s / self.speed)

    def do_rep(self, rule):
        variant = "knees_in" if self.rep_index in self.knee_reps and rule in ("squat", "box_squat") else "good"
        self.rep_index += 1
        for lm in rep_frames(KIND[rule], variant, seed=300 + self.rep_index, frames=24):
            self.pose(lm)
            if self.mode == "workout" and self.counter:
                rep = self.counter.update(lm)
                if rep:
                    label, score = self.clf.classify(rep["frames"], allowed_rule=rule)
                    self.vis.send({"type": "rep", "label": label, "score": score, "matches": True,
                                   "cue": rep["cue"], "min_angle": rep["extreme_angle"]})
            self.sleep(1 / 30)

    def run(self, timeout=180):
        end = time.time() + timeout / self.speed
        stand = landmarks(body("squat", 0.0), noise=0)
        while time.time() < end:
            st = self.state
            if not st:
                self.sleep(0.1)
                continue
            scr = st["screen"]
            if st.get("closed") or (scr == "S01" and "S12" in self.screens):
                return True
            if scr in ("S07", "S08") and self.counter:
                if self.rep_index == self.lose_at and not self.lost_done:
                    self.lost_done = True              # walk out of view for 1.5 s
                    for _ in range(15):
                        self.pose(None, visible=False)
                        self.sleep(0.1)
                    continue
                self.do_rep(self.counter.rule_name)
                continue
            g = "thumbs_up" if st.get("picking") else POLICY.get(scr)
            if scr in ("S06", "S09"):
                g = None
            self.pose(stand, gesture=g if g != "crossed" else None, crossed=g == "crossed")
            self.sleep(0.1)
            # release the gesture briefly after each confirmed command (hold fires once)
            if self.state and (self.state["screen"] != scr
                               or self.state.get("picking") != st.get("picking")):
                for _ in range(2):
                    self.pose(stand)
                    self.sleep(0.1)
        return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=HUB_HOST)
    ap.add_argument("--port", type=int, default=HUB_PORT)
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    sim = Simulator(a.host, a.port, a.speed)
    ok = sim.run()
    print("screens visited:", " ".join(sim.screens), "| finished" if ok else "| timeout")


if __name__ == "__main__":
    main()
