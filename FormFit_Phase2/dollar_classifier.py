"""DollarPy ($P point-cloud) movement classification, as in Lab 5.

Each tracked joint becomes its own stroke (stroke id 1..12), exactly like the
lab notebook that appended Point(x, y, id) per shoulder/elbow/wrist/... and
then joined the lists.  One completed repetition = one gesture to classify.
"""
import json
from pathlib import Path

from dollarpy import Recognizer, Template, Point

from config import TEMPLATE_DIR

# MediaPipe pose index -> stroke id (same joints as the Lab 5 getPoints())
JOINTS = {11: 1, 12: 2, 13: 3, 14: 4, 15: 5, 16: 6, 23: 7, 24: 8, 25: 9, 26: 10, 27: 11, 28: 12}

# which template label belongs to which exercise rule
LABEL_TO_RULE = {
    "squat_good": "squat", "squat_knees_in": "squat",
    "shoulder_press": "press", "romanian_deadlift": "hinge", "bicep_curl": "curl",
}
LABEL_CUE = {"squat_knees_in": "knees_in"}


def frames_to_points(frames):
    """List of landmark frames -> DollarPy points grouped per joint (Lab 5 order)."""
    per_joint = {sid: [] for sid in JOINTS.values()}
    for lm in frames:
        for idx, sid in JOINTS.items():
            x, y = lm[idx][0], lm[idx][1]
            per_joint[sid].append(Point(x, y, sid))
    points = []
    for sid in sorted(per_joint):
        points.extend(per_joint[sid])
    return points


def save_template(label, frames, folder=TEMPLATE_DIR, name=None):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    pts = [[round(p.x, 4), round(p.y, 4), p.stroke_id] for p in frames_to_points(frames)]
    n = len(list(folder.glob(f"{label}__*.json"))) + 1
    path = folder / (name or f"{label}__{n:02d}.json")
    path.write_text(json.dumps({"label": label, "points": pts}), encoding="utf-8")
    return path


class MovementClassifier:
    def __init__(self, folder=TEMPLATE_DIR, n=48):
        self.n = n
        self.templates = []
        for f in sorted(Path(folder).glob("*.json")):
            d = json.loads(f.read_text(encoding="utf-8"))
            pts = [Point(x, y, s) for x, y, s in d["points"]]
            self.templates.append(Template(d["label"], pts))
        self.recognizer = Recognizer(self.templates) if self.templates else None

    @property
    def labels(self):
        return sorted({t.name for t in self.templates})

    def classify(self, frames, allowed_rule=None):
        """Return (label, score). Restrict to templates of one exercise rule if given."""
        if not self.recognizer or len(frames) < 4:
            return None, 0.0
        rec = self.recognizer
        if allowed_rule:
            # Two-stage check: first is it the selected movement at all, then which variant
            label, score = self.recognizer.recognize(frames_to_points(frames), self.n)
            if LABEL_TO_RULE.get(label) not in (allowed_rule, "squat" if allowed_rule == "box_squat" else None):
                return label, round(score, 3)
            sub = [t for t in self.templates
                   if LABEL_TO_RULE.get(t.name) in (allowed_rule, "squat" if allowed_rule == "box_squat" else None)]
            rec = Recognizer(sub)
        label, score = rec.recognize(frames_to_points(frames), self.n)
        return label, round(score, 3)
