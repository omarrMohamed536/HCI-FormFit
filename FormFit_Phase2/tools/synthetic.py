"""Synthetic skeletons in MediaPipe landmark format.

Used to (1) create bootstrap DollarPy templates so the system runs before the
team records real ones, (2) unit-test the rules and classifier, and (3) drive
the simulator / GUI screenshots without a camera.  These are NOT real data:
replace the templates with recordings (record_templates.py) before evaluating.
"""
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

S, CX, CY = 0.38, 0.5, 0.52        # metres -> normalised image projection


def _lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def _standing():
    return {
        0: (0.0, -0.62, 0.0),
        11: (0.19, -0.48, 0.0), 12: (-0.19, -0.48, 0.0),
        13: (0.21, -0.20, 0.0), 14: (-0.21, -0.20, 0.0),
        15: (0.22, 0.06, 0.0), 16: (-0.22, 0.06, 0.0),
        23: (0.11, 0.0, 0.0), 24: (-0.11, 0.0, 0.0),
        25: (0.11, 0.45, 0.0), 26: (-0.11, 0.45, 0.0),
        27: (0.12, 0.88, 0.0), 28: (-0.12, 0.88, 0.0),
    }


def body(kind, p, variant="good"):
    """3D joints (metres) for exercise ``kind`` at phase p in [0, 1] (1 = peak)."""
    j = _standing()
    if kind == "squat":
        d = p
        dx_knee = 0.04 * d if variant == "good" else -0.08 * d
        for side, sx in ((23, 1), (24, -1)):
            x, y, z = j[side]
            j[side] = (x, y + 0.33 * d, z + 0.35 * d)
        for side, sx in ((25, 1), (26, -1)):
            x, y, z = j[side]
            j[side] = (x + sx * dx_knee, y + 0.03 * d, z - 0.15 * d)
        for i in (0, 11, 12):
            x, y, z = j[i]
            j[i] = (x, y + 0.30 * d, z + 0.10 * d)
        for side, sx in ((13, 1), (14, -1)):
            j[side] = (sx * 0.15, -0.15 + 0.30 * d, -0.15 + 0.1 * d)
        for side, sx in ((15, 1), (16, -1)):
            j[side] = (sx * 0.05, -0.30 + 0.30 * d, -0.25 + 0.1 * d)
    elif kind == "press":
        for side, sx in ((13, 1), (14, -1)):
            j[side] = _lerp((sx * 0.32, -0.40, 0.0), (sx * 0.21, -0.77, 0.0), p)
        for side, sx in ((15, 1), (16, -1)):
            j[side] = _lerp((sx * 0.30, -0.62, 0.0), (sx * 0.22, -1.05, 0.0), p)
        if variant == "uneven":
            x, y, z = j[16]
            j[16] = (x, y + 0.25 * p, z)
    elif kind == "curl":
        for side, sx in ((15, 1), (16, -1)):
            j[side] = _lerp((sx * 0.22, 0.06, 0.0), (sx * 0.22, -0.42, -0.12), p)
    elif kind == "hinge":                     # side view, X = facing direction
        th = math.radians(80 * p)
        hip = (-0.15 * p, 0.0)
        sh = (hip[0] + 0.48 * math.sin(th), hip[1] - 0.48 * math.cos(th))
        knee = (0.05 * p, 0.45)
        for a, b in ((11, 0.02), (12, -0.02)):
            j[a] = (sh[0] + b, sh[1], 0.19 * (1 if a == 11 else -1))
        for a, b in ((23, 0.02), (24, -0.02)):
            j[a] = (hip[0] + b, hip[1], 0.11 * (1 if a == 23 else -1))
        for a, b in ((25, 0.02), (26, -0.02)):
            j[a] = (knee[0] + b, knee[1], 0.11 * (1 if a == 25 else -1))
        for a, b in ((27, 0.02), (28, -0.02)):
            j[a] = (b, 0.88, 0.12 * (1 if a == 27 else -1))
        for a, s in ((13, 11), (14, 12)):
            j[a] = (j[s][0], j[s][1] + 0.28, j[s][2])
        for a, s in ((15, 11), (16, 12)):
            j[a] = (j[s][0], j[s][1] + 0.55, j[s][2])
        j[0] = (sh[0] + 0.12 * math.sin(th), sh[1] - 0.15, 0.0)
    return j


def landmarks(joints, scale=1.0, ox=0.0, noise=0.0, rng=random):
    lm = [[0.5, 0.5, 0.0, 0.0, 0.0, 0.0] for _ in range(33)]
    for i, (x, y, z) in joints.items():
        nx = CX + ox + x * S * scale + rng.gauss(0, noise)
        ny = CY + y * S * scale + rng.gauss(0, noise)
        lm[i] = [round(nx, 4), round(ny, 4), 0.99, x, y, z]
    # fill unused face/hand points near their parents so drawings look sane
    for i in range(1, 11):
        lm[i] = list(lm[0])
    for i, parent in ((17, 15), (19, 15), (21, 15), (18, 16), (20, 16), (22, 16),
                      (29, 27), (31, 27), (30, 28), (32, 28)):
        lm[i] = list(lm[parent])
    return lm


def rep_frames(kind, variant="good", seed=0, frames=None, depth=None):
    """One repetition: start -> peak -> start, as a list of landmark frames."""
    rng = random.Random(seed)
    n = frames or rng.randint(24, 40)
    depth = depth or rng.uniform(0.9, 1.05)
    scale = rng.uniform(0.92, 1.08)
    ox = rng.uniform(-0.05, 0.05)
    out = []
    for k in range(n + 1):
        p = depth * (0.5 - 0.5 * math.cos(2 * math.pi * k / n))
        out.append(landmarks(body(kind, p, variant), scale, ox, 0.004, rng))
    return out


TEMPLATE_SET = {
    "squat_good": ("squat", "good"),
    "squat_knees_in": ("squat", "knees_in"),
    "shoulder_press": ("press", "good"),
    "romanian_deadlift": ("hinge", "good"),
    "bicep_curl": ("curl", "good"),
}


def make_templates(folder, per_class=3, seed=100):
    from dollar_classifier import save_template
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("synthetic_*.json"):
        f.unlink()
    for ci, (label, (kind, var)) in enumerate(TEMPLATE_SET.items()):
        for k in range(per_class):
            save_template(label, rep_frames(kind, var, seed=seed + ci * 10 + k), folder,
                          name=f"synthetic_{label}__{k + 1:02d}.json")


if __name__ == "__main__":
    from config import TEMPLATE_DIR
    make_templates(TEMPLATE_DIR)
    print("synthetic bootstrap templates written to", TEMPLATE_DIR)
