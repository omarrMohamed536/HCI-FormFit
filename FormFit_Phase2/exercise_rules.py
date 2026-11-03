"""Joint angles, repetition counting and movement cues from MediaPipe pose landmarks.

Landmarks are a list of 33 [x, y, visibility, wx, wy, wz]: normalised image
coordinates plus MediaPipe ``pose_world_landmarks`` (metres, hip-centred).
Joint angles use the 3D world point when present, because in a front camera
view the 2D knee angle hardly changes during a squat (flexion is in depth).
"""
import math

# MediaPipe pose indices
NOSE = 0
L_SH, R_SH, L_EL, R_EL, L_WR, R_WR = 11, 12, 13, 14, 15, 16
L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK = 23, 24, 25, 26, 27, 28

BODY_REQUIRED = [L_SH, R_SH, L_HIP, R_HIP, L_KNEE, R_KNEE, L_ANK, R_ANK]

# start = position at the beginning/end of a rep; a rep is counted when the
# joint angle passes the "peak" threshold and comes back to the start region.
RULES = {
    "squat":     {"joint": "knee",  "start": "high", "high": 160, "low": 100},
    "box_squat": {"joint": "knee",  "start": "high", "high": 160, "low": 120},
    "hinge":     {"joint": "hip",   "start": "high", "high": 160, "low": 115},
    "press":     {"joint": "elbow", "start": "low",  "high": 155, "low": 95},
    "curl":      {"joint": "elbow", "start": "high", "high": 150, "low": 60},
}


def angle(a, b, c):
    """Angle ABC in degrees; 3D world coordinates when available, else 2D image."""
    if len(a) >= 6 and len(b) >= 6 and len(c) >= 6:
        pa, pb, pc = a[3:6], b[3:6], c[3:6]
    else:
        pa, pb, pc = a[:2], b[:2], c[:2]
    ab = [i - j for i, j in zip(pa, pb)]
    cb = [i - j for i, j in zip(pc, pb)]
    den = math.sqrt(sum(v * v for v in ab)) * math.sqrt(sum(v * v for v in cb))
    if den == 0:
        return 180.0
    cos = max(-1.0, min(1.0, sum(i * j for i, j in zip(ab, cb)) / den))
    return math.degrees(math.acos(cos))


def visible(lm, idx, thr=0.5):
    p = lm[idx]
    return p[2] >= thr and -0.05 <= p[0] <= 1.05 and -0.05 <= p[1] <= 1.05


def body_visible(lm, thr=0.5):
    return lm is not None and all(visible(lm, i, thr) for i in BODY_REQUIRED)


def joint_angle(lm, joint):
    """Average of left and right side (only sides that are visible)."""
    trip = {
        "knee": [(L_HIP, L_KNEE, L_ANK), (R_HIP, R_KNEE, R_ANK)],
        "hip": [(L_SH, L_HIP, L_KNEE), (R_SH, R_HIP, R_KNEE)],
        "elbow": [(L_SH, L_EL, L_WR), (R_SH, R_EL, R_WR)],
    }[joint]
    vals = [angle(lm[a], lm[b], lm[c]) for a, b, c in trip
            if visible(lm, a, 0.3) and visible(lm, b, 0.3) and visible(lm, c, 0.3)]
    return sum(vals) / len(vals) if vals else None


# --------------------------------------------------------------------- cues
def frame_cue(rule, lm):
    """Rule-based cue for a single frame, or None."""
    if rule in ("squat", "box_squat"):
        k = joint_angle(lm, "knee")
        if k is not None and k < 135:
            knee_w = abs(lm[L_KNEE][0] - lm[R_KNEE][0])
            ank_w = abs(lm[L_ANK][0] - lm[R_ANK][0])
            if ank_w > 0.02 and knee_w / ank_w < 0.75:
                return "knees_in"
    elif rule == "press":
        if lm[L_WR][1] < lm[L_SH][1] or lm[R_WR][1] < lm[R_SH][1]:
            if abs(lm[L_WR][1] - lm[R_WR][1]) > 0.08:
                return "uneven_arms"
    elif rule == "curl":
        mid_sh = (lm[L_SH][0] + lm[R_SH][0]) / 2
        mid_hip = (lm[L_HIP][0] + lm[R_HIP][0]) / 2
        width = abs(lm[L_SH][0] - lm[R_SH][0]) or 0.1
        if abs(mid_sh - mid_hip) / width > 0.35:
            return "swing"
    return None


class RepCounter:
    """State machine: armed at start position -> peak reached -> back to start = 1 rep."""

    def __init__(self, rule_name):
        self.rule_name = rule_name
        self.rule = RULES[rule_name]
        self.reset()

    def reset(self):
        self.armed = False          # needs a start (standing) baseline first
        self.peak = False
        self.frames = []            # landmarks recorded during the current rep
        self.cues = {}
        self.extreme = None

    def _in_start(self, a):
        r = self.rule
        return a >= r["high"] if r["start"] == "high" else a <= r["low"]

    def _in_peak(self, a):
        r = self.rule
        return a <= r["low"] if r["start"] == "high" else a >= r["high"]

    def update(self, lm):
        """Feed one frame. Returns a dict when a repetition is completed."""
        a = joint_angle(lm, self.rule["joint"])
        if a is None:
            return None
        if not self.armed:
            if self._in_start(a):
                self.armed = True
            return None
        if self._in_start(a) and not self.peak:
            self.frames = [lm]                # still at the start: restart the window
            self.cues = {}
            self.extreme = a
            return None
        self.frames.append(lm)
        self.extreme = a if self.extreme is None else (
            min(self.extreme, a) if self.rule["start"] == "high" else max(self.extreme, a))
        cue = frame_cue(self.rule_name, lm)
        if cue:
            self.cues[cue] = self.cues.get(cue, 0) + 1
        if self._in_peak(a):
            self.peak = True
        if self.peak and self._in_start(a):
            frames, cues, ext = self.frames, self.cues, self.extreme
            self.peak, self.frames, self.cues, self.extreme = False, [lm], {}, a
            cue = max(cues, key=cues.get) if cues and max(cues.values()) >= 2 else None
            return {"frames": frames, "cue": cue, "extreme_angle": round(ext, 1)}
        return None
