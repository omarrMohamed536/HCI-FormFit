"""Hand / body command gestures from MediaPipe Holistic landmarks.

Static gestures (open palm, thumbs-up) use the 21 hand landmarks, crossed arms
uses the pose landmarks, and swipe uses the wrist trajectory over time.
Hand landmarks are lists of 21 [x, y] in normalised image coordinates.
"""
import math
from collections import deque

from exercise_rules import L_SH, R_SH, L_WR, R_WR, L_HIP, R_HIP, L_EL, R_EL

WRIST, TH_MCP, TH_IP, TH_TIP = 0, 2, 3, 4
FINGERS = [(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]   # (mcp, pip, tip)


def _d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def finger_extended(h, mcp, pip, tip):
    return _d(h[WRIST], h[tip]) > _d(h[WRIST], h[pip]) * 1.15 and _d(h[mcp], h[tip]) > _d(h[mcp], h[pip]) * 1.4


def finger_folded(h, mcp, pip, tip):
    return _d(h[WRIST], h[tip]) < _d(h[WRIST], h[pip]) * 1.05


def classify_hand(h):
    """Return 'palm', 'thumbs_up', 'fist' or None for one hand.

    fist = all four fingers folded with the thumb tucked in (Enter, held 2 s).
    """
    if not h:
        return None
    ext = [finger_extended(h, *f) for f in FINGERS]
    fold = [finger_folded(h, *f) for f in FINGERS]
    hand_size = _d(h[WRIST], h[9]) or 1e-6
    if all(ext):
        return "palm"
    thumb_out = _d(h[TH_TIP], h[5]) > 0.6 * hand_size
    thumb_top = h[TH_TIP][1] < min(p[1] for i, p in enumerate(h) if i not in (TH_TIP, TH_IP)) - 0.1 * hand_size
    if sum(fold) >= 3 and thumb_out and thumb_top:
        return "thumbs_up"
    if all(fold) and not thumb_out:
        return "fist"
    return None


def hand_raised(pose, wrist_xy):
    """Commands only count when the hand is lifted above the elbows (not holding a weight low)."""
    if not pose:
        return True
    elbow_y = min(pose[L_EL][1], pose[R_EL][1])
    return wrist_xy[1] < elbow_y


def crossed_arms(pose):
    if not pose:
        return False
    if min(pose[i][2] for i in (L_SH, R_SH, L_WR, R_WR)) < 0.5:
        return False
    sh_sign = pose[L_SH][0] - pose[R_SH][0]
    wr_sign = pose[L_WR][0] - pose[R_WR][0]
    if sh_sign * wr_sign >= 0:
        return False                                   # wrists not crossed
    top = min(pose[L_SH][1], pose[R_SH][1]) - 0.05
    bottom = max(pose[L_HIP][1], pose[R_HIP][1])
    return all(top < pose[w][1] < bottom for w in (L_WR, R_WR))


class SwipeDetector:
    """Horizontal open-hand movement of at least ``dist`` within ``window`` seconds."""

    def __init__(self, dist=0.22, window=0.6, cooldown=0.9):
        self.dist, self.window, self.cooldown = dist, window, cooldown
        self.hist = deque()
        self.block_until = 0.0

    def update(self, wrist_xy, is_open, now):
        if wrist_xy is None or not is_open:
            self.hist.clear()
            return None
        self.hist.append((now, wrist_xy[0], wrist_xy[1]))
        while self.hist and now - self.hist[0][0] > self.window:
            self.hist.popleft()
        if now < self.block_until or len(self.hist) < 3:
            return None
        dx = self.hist[-1][1] - self.hist[0][1]
        dy = abs(self.hist[-1][2] - self.hist[0][2])
        if abs(dx) >= self.dist and dy < 0.6 * abs(dx):
            self.hist.clear()
            self.block_until = now + self.cooldown
            return "right" if dx > 0 else "left"
        return None


class SwipeDownDetector(SwipeDetector):
    """Open palm moved quickly DOWN (Back). Vertical, so it never clashes with left/right swipes.

    Image y grows downwards, so a downward move means y increases.
    """

    def update(self, wrist_xy, is_open, now):
        if wrist_xy is None or not is_open:
            self.hist.clear()
            return None
        self.hist.append((now, wrist_xy[0], wrist_xy[1]))
        while self.hist and now - self.hist[0][0] > self.window:
            self.hist.popleft()
        if now < self.block_until or len(self.hist) < 3:
            return None
        dy = self.hist[-1][2] - self.hist[0][2]
        dx = abs(self.hist[-1][1] - self.hist[0][1])
        if dy >= self.dist and dx < 0.6 * dy:
            self.hist.clear()
            self.block_until = now + self.cooldown
            return "down"
        return None
