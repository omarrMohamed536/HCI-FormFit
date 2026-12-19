"""FormFit GUI client: the Figma screens S01-S12 implemented in pygame.

The GUI holds no workout logic.  It connects to the hub over a socket, draws
whatever ``state`` message arrives (screen, counts, content chosen by the
context engine) plus the camera preview frames forwarded from the vision
service.  Keyboard keys are only a developer fallback for testing without a
camera:  Enter = thumbs-up, Esc/Backspace = open palm, Left/Right = swipe,
X = crossed arms, C = context panel, F11 = full screen, S = screenshot.
"""
import argparse
import base64
import io
import math
import queue
import sys
import threading
import time

import pygame

from config import DESIGN_W, DESIGN_H, WINDOW_W, WINDOW_H, HUB_HOST, HUB_PORT, SHOT_DIR

# ----------------------------------------------------------------- palette
BG = (11, 18, 32)
PANEL = (17, 26, 46)
PANEL2 = (22, 33, 58)
LINE = (34, 48, 77)
TEXT = (240, 243, 247)
MUTED = (147, 161, 184)
TEAL = (45, 212, 191)
TEAL_D = (15, 95, 90)
AMBER = (240, 192, 80)
AMBER_D = (90, 70, 25)
RED = (248, 113, 113)

# Accent themes (colour only; layout and text are identical). The user picks one in
# data/users.json ("theme") or cycles them with the T key. Neutral is the default.
THEMES = {
    "neutral": ((45, 212, 191), (15, 95, 90)),     # teal
    "male":    ((96, 165, 250), (30, 58, 110)),    # steel blue
    "female":  ((244, 114, 182), (110, 30, 70)),   # rose
}
THEME_ORDER = ["neutral", "male", "female"]


def apply_theme(name):
    """Swap the accent colours used by every draw function (they read TEAL / TEAL_D at call time)."""
    global TEAL, TEAL_D
    TEAL, TEAL_D = THEMES.get(name, THEMES["neutral"])

STEPS = [("Setup", ("S01", "S02")), ("Equipment", ("S03",)), ("Exercise", ("S04", "S05")),
         ("Train", ("S06", "S07", "S08", "S09", "S10", "S11")), ("Review", ("S12",))]

BONES = [(11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24),
         (23, 25), (25, 27), (24, 26), (26, 28)]

HINTS = {
    "S01": [("palm", "Hold 2 s", "Start")],
    "S02": [("palm", "Hold 2 s", "Continue")],
    "S03": [("thumbs_up", "Hold 2 s", "Use dumbbells"), ("palm", "Hold 2 s", "Bodyweight")],
    "S04": [("swipe", "Swipe", "Browse"), ("thumbs_up", "Hold 2 s", "Open"), ("palm", "Swipe down", "Back")],
    "S05": [("swipe", "Swipe", "Sets"), ("thumbs_up", "Hold 2 s", "Confirm"), ("palm", "Swipe down", "Back")],
    "S06": [("palm", "Hold 2 s", "Pause")],
    "S07": [("palm", "Hold 2 s", "Pause")],
    "S08": [("palm", "Hold 2 s", "Pause")],
    "S09": [("palm", "Hold 2 s", "Pause")],
    "S10": [("thumbs_up", "Hold 2 s", "Resume"), ("crossed", "Hold 2 s", "Finish"), ("palm", "Hold 2 s", "Cancel")],
    "S11": [("thumbs_up", "Hold 2 s", "Next set"), ("crossed", "Hold 2 s", "Finish early")],
    "S12": [("thumbs_up", "Hold 2 s", "Train again"), ("crossed", "Hold 2 s", "Close")],
}

PICK_HINTS = [("swipe", "Swipe", "Choose person"), ("thumbs_up", "Hold 2 s", "That's me")]

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except ImportError:          # Arabic shaping is optional
    arabic_reshaper = None


def shape(text):
    if text and arabic_reshaper and any("؀" <= ch <= "ۿ" for ch in text):
        return get_display(arabic_reshaper.reshape(text))
    return text


def _arabic_font_path():
    """A font file that really contains Arabic glyphs (Segoe UI / Tahoma / Arial on Windows)."""
    for name, stem in (("segoeui", "segoe"), ("tahoma", "tahoma"), ("arial", "arial"),
                       ("dejavusans", "dejavu"), ("notosansarabic", "noto")):
        path = pygame.font.match_font(name)
        if path and stem in path.lower().replace(" ", ""):
            return path
    return None


class Fonts:
    def __init__(self):
        self.names = "segoeui,arial,dejavusans,liberationsans"
        self.cache = {}
        self.spec = {}
        self.ar_path = _arabic_font_path()

    def __call__(self, size, bold=False):
        key = (size, bold)
        if key not in self.cache:
            font = pygame.font.SysFont(self.names, size, bold=bold)
            self.cache[key] = font
            self.spec[id(font)] = key
        return self.cache[key]

    def for_text(self, font, msg):
        """Swap to an Arabic-capable font of the same size when the text is Arabic."""
        if not (self.ar_path and msg and any("؀" <= ch <= "ۿ" for ch in str(msg))):
            return font
        size, bold = self.spec.get(id(font), (font.get_height(), False))
        key = ("ar", size, bold)
        if key not in self.cache:
            f = pygame.font.Font(self.ar_path, size)
            f.set_bold(bold)
            self.cache[key] = f
        return self.cache[key]


FONTS = None   # set by Renderer, used by text()/para() for Arabic fallback


# ----------------------------------------------------------------- drawing helpers
def rrect(s, color, rect, r=18, width=0):
    pygame.draw.rect(s, color, rect, width, border_radius=r)


def text(s, font, msg, pos, color=TEXT, anchor="topleft"):
    if FONTS:
        font = FONTS.for_text(font, msg)
    img = font.render(shape(str(msg)), True, color)
    rect = img.get_rect(**{anchor: pos})
    s.blit(img, rect)
    return rect


def wrap(font, msg, width):
    words, lines, cur = shape(str(msg)).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if font.size(t)[0] <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def para(s, font, msg, pos, width, color=MUTED, gap=6):
    if FONTS:
        font = FONTS.for_text(font, msg)
    x, y = pos
    for line in wrap(font, msg, width):
        img = font.render(line, True, color)
        s.blit(img, (x, y))
        y += img.get_height() + gap
    return y


def check(s, center, ok, size=12):
    x, y = center
    if ok:
        pygame.draw.circle(s, TEAL_D, center, size + 4)
        pygame.draw.lines(s, TEAL, False, [(x - size * .5, y), (x - size * .1, y + size * .45),
                                           (x + size * .6, y - size * .45)], 3)
    else:
        pygame.draw.circle(s, AMBER_D, center, size + 4)
        pygame.draw.line(s, AMBER, (x - size * .4, y - size * .4), (x + size * .4, y + size * .4), 3)
        pygame.draw.line(s, AMBER, (x - size * .4, y + size * .4), (x + size * .4, y - size * .4), 3)


def icon(s, kind, center, size=22, color=TEXT):
    x, y = center
    u = size / 22
    if kind == "palm":
        rrect(s, color, (x - 9 * u, y - 2 * u, 18 * u, 16 * u), int(5 * u))
        for i, h in enumerate((12, 15, 14, 11)):
            rrect(s, color, (x - 9 * u + i * 4.8 * u, y - (2 + h) * u, 3.6 * u, (h + 3) * u), int(2 * u))
        rrect(s, color, (x - 15 * u, y + 1 * u, 8 * u, 3.6 * u), int(2 * u))
    elif kind == "thumbs_up":
        rrect(s, color, (x - 9 * u, y - 2 * u, 16 * u, 15 * u), int(4 * u))
        rrect(s, color, (x - 6 * u, y - 15 * u, 5 * u, 15 * u), int(2.5 * u))
    elif kind == "swipe":
        for d in (-1, 1):
            pygame.draw.line(s, color, (x, y), (x + d * 14 * u, y), max(2, int(3 * u)))
            pygame.draw.polygon(s, color, [(x + d * 18 * u, y), (x + d * 11 * u, y - 6 * u),
                                           (x + d * 11 * u, y + 6 * u)])
    elif kind == "crossed":
        w = max(3, int(5 * u))
        pygame.draw.line(s, color, (x - 13 * u, y - 13 * u), (x + 13 * u, y + 13 * u), w)
        pygame.draw.line(s, color, (x - 13 * u, y + 13 * u), (x + 13 * u, y - 13 * u), w)


def ring(s, center, radius, progress, color=TEAL, width=5):
    if progress <= 0:
        return
    rect = pygame.Rect(0, 0, radius * 2, radius * 2)
    rect.center = center
    start = math.pi / 2
    pygame.draw.arc(s, color, rect, start, start + 2 * math.pi * progress, width)


def skeleton(s, rect, lm, color=TEAL, alert=None, width=6):
    if not lm:
        return
    rx, ry, rw, rh = rect

    def P(i):
        return (rx + lm[i][0] * rw, ry + lm[i][1] * rh)
    for a, b in BONES:
        if lm[a][2] > 0.3 and lm[b][2] > 0.3:
            c = AMBER if alert and (a in alert or b in alert) else color
            pygame.draw.line(s, c, P(a), P(b), width)
    for i in {i for bone in BONES for i in bone}:
        if lm[i][2] > 0.3:
            c = AMBER if alert and i in alert else TEXT
            pygame.draw.circle(s, c, P(i), width + 1)
    if lm[0][2] > 0.3:
        hx, hy = P(0)
        pygame.draw.circle(s, color, (hx, hy), max(10, rw * 0.035), 3)


# ----------------------------------------------------------------- renderer
class Renderer:
    """Draws one state onto a 1440 x 900 surface (independent of sockets)."""

    def __init__(self, simulated_note=False):
        global FONTS
        self.f = Fonts()
        FONTS = self.f
        self.surface = pygame.Surface((DESIGN_W, DESIGN_H))
        self.show_context = True
        self.simulated_note = simulated_note

    # ---------------------------------------------------------- frame parts
    def top_bar(self, st):
        s, f = self.surface, self.f
        c = st["content"]
        rrect(s, TEAL, (40, 26, 36, 36), 10)
        text(s, f(24, True), "F", (58, 44), BG, "center")
        text(s, f(24, True), "FormFit", (88, 28))
        x = 300
        cur = next(i for i, (_, scr) in enumerate(STEPS) if st["screen"] in scr)
        for i, (name, _) in enumerate(STEPS):
            col = TEAL if i == cur else (TEXT if i < cur else MUTED)
            pygame.draw.circle(s, TEAL if i <= cur else LINE, (x, 44), 6)
            r = text(s, f(18, i == cur), name, (x + 14, 44), col, "midleft")
            if i < len(STEPS) - 1:
                pygame.draw.line(s, LINE, (r.right + 12, 44), (r.right + 40, 44), 2)
            x = r.right + 52
        # status badges
        bx = 1060
        for label, ok in (("CAM", st["vision_online"]), ("BODY", st["body_visible"]),
                          ("HAND", st["hand_visible"])):
            col = TEAL if ok else MUTED
            rrect(s, PANEL2, (bx, 30, 62, 28), 14)
            pygame.draw.circle(s, col, (bx + 13, 44), 4)
            text(s, self.f(13, True), label, (bx + 22, 44), col, "midleft")
            bx += 70
        # user chip (Bluetooth identity)
        u = c["user"]
        rrect(s, PANEL2, (1268, 22, 152, 44), 22)
        pygame.draw.circle(s, TEAL if u["id"] else LINE, (1292, 44), 16)
        text(s, f(15, True), u["name"][:1], (1292, 44), BG if u["id"] else TEXT, "center")
        text(s, f(15, True), u["name"], (1316, 34), TEXT, "midleft")
        text(s, f(12), "Bluetooth" if u["id"] else "Guest", (1316, 54), TEAL if u["id"] else MUTED, "midleft")

    def bottom_bar(self, st):
        s, f = self.surface, self.f
        pygame.draw.line(s, LINE, (40, 812), (DESIGN_W - 40, 812), 1)
        x = 40
        hold = st.get("hold") or {}
        hints = PICK_HINTS if st.get("picking") else HINTS.get(st["screen"], [])
        for kind, how, what in hints:
            w = 64 + max(f(16, True).size(what)[0], f(13).size(how)[0])
            active = hold.get("gesture") == kind
            rrect(s, TEAL_D if active else PANEL, (x, 826, w + 20, 52), 26)
            icon(s, kind, (x + 30, 852), 18, TEAL if active else TEXT)
            if active:
                ring(s, (x + 30, 852), 22, hold.get("progress", 0))
            text(s, f(16, True), what, (x + 60, 838))
            text(s, f(13), how, (x + 60, 860), MUTED)
            x += w + 34
        if self.simulated_note:
            text(s, f(13), "Simulated skeleton - no camera connected", (DESIGN_W - 40, 852), MUTED, "midright")
        elif st.get("fps"):
            text(s, f(13), f"vision {st['fps']:.0f} fps", (DESIGN_W - 40, 852), MUTED, "midright")

    def context_strip(self, st):
        if not self.show_context:
            return
        s, f = self.surface, self.f
        fired = st["content"].get("fired", [])
        msg = "Context:  " + "   |   ".join(fired)
        rrect(s, (14, 22, 40), (40, 776, DESIGN_W - 80, 28), 8)
        line = wrap(f(13), msg, DESIGN_W - 110)[:1]
        text(s, f(13), line[0] if line else "", (54, 790), MUTED, "midleft")

    def camera(self, rect, st, frame, alert=None, dim=False, label=True):
        s = self.surface
        x, y, w, h = rect
        rrect(s, PANEL, rect, 22)
        clip = s.get_clip()
        s.set_clip(pygame.Rect(rect))
        if frame is not None:
            fw, fh = frame.get_size()
            k = max(w / fw, h / fh)
            img = pygame.transform.smoothscale(frame, (int(fw * k), int(fh * k)))
            s.blit(img, img.get_rect(center=(x + w / 2, y + h / 2)))
            vx, vy = (x + w / 2 - fw * k / 2, y + h / 2 - fh * k / 2)
            view = (vx, vy, fw * k, fh * k)
        else:
            for i in range(0, h, 4):                       # simple floor gradient
                shade = 18 + int(10 * i / h)
                pygame.draw.line(s, (shade, shade + 8, shade + 22), (x, y + i), (x + w, y + i))
            pygame.draw.line(s, LINE, (x, y + h * 0.86), (x + w, y + h * 0.86), 2)
            side = min(w, h * 1.25)
            view = (x + (w - side) / 2, y, side, h)
            if not st.get("landmarks"):
                text(s, self.f(18), "Waiting for camera..." if not self.simulated_note else "",
                     (x + w / 2, y + h / 2), MUTED, "center")
        skeleton(s, view, st.get("landmarks"), TEAL if not dim else MUTED, alert)
        if dim:
            veil = pygame.Surface((w, h), pygame.SRCALPHA)
            veil.fill((11, 18, 32, 150))
            s.blit(veil, (x, y))
        s.set_clip(clip)
        if label:
            rrect(s, (11, 18, 32), (x + 16, y + 16, 150, 30), 15)
            ok = st.get("body_visible")
            pygame.draw.circle(s, TEAL if ok else AMBER, (x + 32, y + 31), 5)
            text(s, self.f(14, True), "Body in view" if ok else "Body not in view", (x + 44, y + 31),
                 TEXT, "midleft")

    # ---------------------------------------------------------- screens
    def draw(self, st, frame=None, t=None):
        t = time.time() if t is None else t
        s = self.surface
        s.fill(BG)
        self.top_bar(st)
        getattr(self, "s_" + st["screen"].lower())(st, frame, t)
        self.context_strip(st)
        self.bottom_bar(st)
        return s

    def heading(self, small, big, y=110, x=60):
        text(self.surface, self.f(15, True), small.upper(), (x, y), TEAL)
        return text(self.surface, self.f(40, True), big, (x, y + 24))

    def chips(self, items, pos, color=PANEL2, fg=TEXT, size=14):
        x, y = pos
        for it in items:
            w = FONTS.for_text(self.f(size, True), it).size(shape(it))[0] + 26
            rrect(self.surface, color, (x, y, w, 30), 15)
            text(self.surface, self.f(size, True), it, (x + 13, y + 15), fg, "midleft")
            x += w + 10
        return x

    def s_s01(self, st, frame, t):
        if st.get("picking"):
            return self.s_s01_pick(st, frame, t)
        c, s, f = st["content"], self.surface, self.f
        text(s, f(15, True), "TOUCHLESS WORKOUT COACH", (80, 170), TEAL)
        text(s, f(54, True), c["title"], (80, 200))
        text(s, f(30), c["greeting"], (80, 288), TEAL if c["user"]["id"] else TEXT)
        y = para(s, f(19), c["period_note"], (80, 344), 560)
        if c.get("carry_over"):
            y = para(s, f(19), c["carry_over"], (80, y + 6), 560, AMBER)
        u = c["user"]
        items = [f"Level: {u['level']}", f"Goal: {u['goal']}", f"Language: {c['lang'].upper()}"]
        self.chips(items if u["id"] else ["No registered phone nearby", "Default beginner plan"], (80, y + 18))
        rrect(s, PANEL, (80, 560, 560, 120), 22)
        icon(s, "palm", (140, 620), 30, TEAL)
        hp = st["hold"]["progress"] if st["hold"]["gesture"] == "palm" else 0
        ring(s, (140, 620), 40, hp)
        text(s, f(22, True), "Raise an open palm", (200, 590))
        text(s, f(17), "Hold it for 2 seconds to begin", (200, 624), MUTED)
        rrect(s, LINE, (200, 654, 400, 8), 4)
        if hp:
            rrect(s, TEAL, (200, 654, 400 * hp, 8), 4)
        self.camera((720, 130, 660, 590), st, frame)

    def s_s01_pick(self, st, frame, t):
        """Two or more registered phones in range: ask who is training."""
        s, f = self.surface, self.f
        text(s, f(15, True), "BLUETOOTH FOUND MORE THAN ONE REGISTERED PHONE", (80, 150), TEAL)
        text(s, f(50, True), "Who's training?", (80, 178))
        para(s, f(19), "Swipe to choose your name, then hold a thumbs-up for 2 seconds. "
             "The workout will load that person's language, level and history.", (80, 252), 580)
        cands = st.get("candidates") or []
        hold = st.get("hold") or {}
        for i, cnd in enumerate(cands[:3]):
            focus = i == st.get("pick", 0)
            y = 350 + i * 118
            rrect(s, PANEL2 if focus else PANEL, (80, y, 560, 100), 22)
            if focus:
                rrect(s, TEAL, (80, y, 560, 100), 22, 3)
            pygame.draw.circle(s, TEAL if focus else LINE, (136, y + 50), 30)
            text(s, f(26, True), cnd["name"][:1].upper(), (136, y + 50), BG if focus else TEXT, "center")
            text(s, f(24, True), cnd["name"], (186, y + 22))
            text(s, f(16), f"{cnd['level']}  |  {cnd['goal']}  |  {cnd['lang'].upper()}", (186, y + 58), MUTED)
            if focus:
                icon(s, "thumbs_up", (590, y + 50), 20, TEAL)
                if hold.get("gesture") == "thumbs_up":
                    ring(s, (590, y + 50), 28, hold.get("progress", 0))
        if len(cands) > 3:
            text(s, f(15), f"+{len(cands) - 3} more - keep swiping", (80, 708), MUTED)
        self.camera((720, 130, 660, 590), st, frame)

    def s_s02(self, st, frame, t):
        s, f = self.surface, self.f
        self.camera((60, 110, 820, 640), st, frame)
        gx, gy = 60 + 820 / 2, 110 + 30
        for i in range(0, 560, 22):                      # dashed body guide
            pygame.draw.line(s, TEAL_D, (gx - 150, gy + i), (gx - 150, gy + i + 10), 2)
            pygame.draw.line(s, TEAL_D, (gx + 150, gy + i), (gx + 150, gy + i + 10), 2)
        self.heading("Step 1 of 5", "Camera and gesture setup", 120, 920)
        items = [("Whole body visible", st["body_visible"]), ("Hand visible", st["hand_visible"]),
                 ("Vision service running", st["vision_online"])]
        y = 210
        for label, ok in items:
            check(s, (940, y + 14), ok)
            text(s, f(20), label, (970, y + 14), TEXT, "midleft")
            y += 50
        rrect(s, PANEL, (920, 380, 460, 300), 22)
        text(s, f(18, True), "Gesture vocabulary", (946, 400))
        y = 446
        for kind, label in (("palm", "Open palm 2 s - start / pause"),
                            ("thumbs_up", "Thumbs-up or fist 2 s - Enter"),
                            ("swipe", "Swipe left or right - browse"),
                            ("crossed", "Crossed arms 2 s - finish")):
            icon(s, kind, (966, y + 12), 18, TEAL)
            text(s, f(17), label, (1000, y + 12), TEXT, "midleft")
            y += 54
        text(s, f(15), "Stand 2-3 m from the laptop.", (920, 700), MUTED)

    def s_s03(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.camera((60, 110, 700, 640), st, frame)
        self.heading("Step 2 of 5", "Equipment", 120, 800)
        eq = c["profile_equipment"]
        rrect(s, PANEL, (800, 200, 580, 200), 22)
        text(s, f(16, True), "FROM YOUR PROFILE (BLUETOOTH)" if c["user"]["id"] else "GUEST PROFILE", (826, 220), TEAL)
        if "dumbbell" in eq:
            for i, did in enumerate(("DB-01", "DB-02")):
                rrect(s, PANEL2, (826 + i * 180, 260, 160, 110), 16)
                rrect(s, TEAL, (850 + i * 180, 302, 112, 12), 6)
                rrect(s, TEXT, (846 + i * 180, 292, 18, 32), 4)
                rrect(s, TEXT, (948 + i * 180, 292, 18, 32), 4)
                text(s, f(15, True), did, (906 + i * 180, 346), TEXT, "center")
            text(s, f(17), "2 dumbbells", (1200, 300))
        else:
            para(s, f(19), "No equipment registered. Bodyweight exercises will be suggested.",
                 (826, 270), 520, TEXT)
        for i, (kind, title, sub) in enumerate((
                ("thumbs_up", "Use my equipment", "Thumbs-up 2 s"),
                ("palm", "Bodyweight only", "Open palm 2 s"))):
            y = 430 + i * 120
            active = st["hold"]["gesture"] == kind
            rrect(s, PANEL, (800, y, 580, 100), 22)
            if active:
                rrect(s, TEAL, (800, y, 580, 100), 22, 3)
            icon(s, kind, (850, y + 50), 26, TEAL)
            ring(s, (850, y + 50), 34, st["hold"]["progress"] if active else 0)
            text(s, f(22, True), title, (900, y + 22))
            text(s, f(16), sub, (900, y + 56), MUTED)
        text(s, f(14), "Automatic equipment detection (YOLO) is planned for the object detection lab.",
             (800, 690), MUTED)

    def mini_pose(self, rect, rule, p):
        from tools.synthetic import body, landmarks
        kind = {"box_squat": "squat"}.get(rule, rule)
        peak = 0.65 if rule == "box_squat" else 1.0
        lm = landmarks(body(kind, p * peak), noise=0)
        ends = (landmarks(body(kind, 0.0), noise=0), landmarks(body(kind, peak), noise=0))
        x, y, w, h = rect
        pts = [e[i] for e in ends for i in (0, 11, 12, 15, 16, 23, 24, 27, 28)]
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts) - 0.04, max(p[1] for p in pts) + 0.01
        k = min(w / max(x1 - x0, 0.25), h / (y1 - y0))      # fit the figure to the box
        vw, vh = k, k
        vx = x + w / 2 - (x0 + x1) / 2 * k
        vy = y + h / 2 - (y0 + y1) / 2 * k
        skeleton(self.surface, (vx, vy, vw, vh), lm, TEAL, None, 5)

    def s_s04(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.heading("Step 3 of 5", "Suggested for you", 110)
        para(s, f(18), c["period_note"], (60, 186), 900)
        cards = c["cards"]
        rules = self._rules()
        x0 = 60
        for i, card in enumerate(cards):
            focus = i == st["focus"]
            r = pygame.Rect(x0 + i * 450, 240 + (0 if focus else 20), 420, 500 - (0 if focus else 40))
            rrect(s, PANEL2 if focus else PANEL, r, 26)
            if focus:
                rrect(s, TEAL, r, 26, 3)
            self.mini_pose((r.x + 60, r.y + 20, 300, 230), rules.get(card["id"], "squat"), 0.75)
            text(s, f(28, True), card["name"], (r.x + 28, r.y + 262))
            text(s, f(17), card["muscles"], (r.x + 28, r.y + 304), MUTED)
            yy = r.y + 344
            for w in card["why"]:
                rrect(s, TEAL_D if "Trained" not in w and "تمرينه" not in w else AMBER_D,
                      (r.x + 28, yy, FONTS.for_text(f(14, True), w).size(shape(w))[0] + 24, 28), 14)
                text(s, f(14, True), w, (r.x + 40, yy + 14), TEXT, "midleft")
                yy += 36
            if focus:
                text(s, f(15, True), "FOCUSED", (r.right - 28, r.y + 28), TEAL, "topright")
        if not cards:
            text(s, f(22), "No exercise matches this equipment.", (60, 300))

    def _rules(self):
        if not hasattr(self, "_rule_map"):
            import json
            from config import DATA_DIR
            ex = json.loads((DATA_DIR / "content.json").read_text(encoding="utf-8"))["exercises"]
            self._rule_map = {k: v["rule"] for k, v in ex.items()}
        return self._rule_map

    def s_s05(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        ex = c.get("exercise") or {}
        rrect(s, PANEL, (60, 110, 640, 640), 26)
        text(s, f(15, True), "MOVEMENT DEMO", (90, 134), TEAL)
        p = 0.5 - 0.5 * math.cos(t * 2 * math.pi / 3.0)
        self.mini_pose((110, 170, 540, 540), ex.get("rule", "squat"), p)
        x = 760
        self.heading("Step 3 of 5 - preview", ex.get("name", ""), 110, x)
        text(s, f(18), ex.get("muscles", ""), (x, 186), MUTED)
        text(s, f(18, True), ex.get("view", ""), (x, 222), TEAL)
        y = 270
        for i, tip in enumerate(ex.get("tips", []), 1):
            pygame.draw.circle(s, TEAL_D, (x + 16, y + 14), 16)
            text(s, f(16, True), str(i), (x + 16, y + 14), TEXT, "center")
            y = para(s, f(19), tip, (x + 46, y + 2), 560, TEXT) + 10
        if c.get("carry_over"):
            rrect(s, AMBER_D, (x, y + 4, 620, 56), 14)
            para(s, f(17), c["carry_over"], (x + 18, y + 12), 590, AMBER)
            y += 70
        text(s, f(18, True), "Sets", (x, 560))
        for i in (1, 2, 3):
            sel = st.get("sets") == i
            rrect(s, TEAL if sel else PANEL2, (x + (i - 1) * 96, 592, 84, 60), 16)
            text(s, f(26, True), str(i), (x + (i - 1) * 96 + 42, 622), BG if sel else TEXT, "center")
        text(s, f(22, True), f"x {c['target_reps']} reps", (x + 300, 606))
        text(s, f(16), f"Rest {c['rest_seconds']} s between sets", (x, 676), MUTED)

    def s_s06(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.camera((60, 110, 860, 640), st, frame)
        self.heading("Step 4 of 5", "Position check", 120, 960)
        ex = c.get("exercise") or {}
        items = [("Whole body in view", st["body_visible"]), (ex.get("view", "Face the camera"), st["body_visible"]),
                 ("Weight picked up safely", True)]
        y = 210
        for label, ok in items:
            check(s, (980, y + 14), ok)
            text(s, f(19), label, (1010, y + 14), TEXT, "midleft")
            y += 50
        rrect(s, PANEL, (960, 400, 420, 300), 26)
        if st.get("countdown") is not None:
            text(s, f(20), "Starting in", (1170, 440), MUTED, "center")
            text(s, f(140, True), str(st["countdown"]), (1170, 560), TEAL, "center")
        else:
            text(s, f(22, True), "Step into the frame", (1170, 520), AMBER, "center")
            text(s, f(17), "The countdown starts when your", (1170, 560), MUTED, "center")
            text(s, f(17), "whole body is visible", (1170, 584), MUTED, "center")

    def workout_side(self, st, x=960):
        c, s, f = st["content"], self.surface, self.f
        ex = c.get("exercise") or {}
        text(s, f(15, True), f"SET {st['set_no']} OF {st.get('sets') or 1}", (x, 120), TEAL)
        text(s, f(34, True), ex.get("name", ""), (x, 144))
        text(s, f(150, True), str(st["reps"]), (x, 196))
        text(s, f(34), f"/ {c['target_reps']}", (x + 20 + f(150, True).size(str(st['reps']))[0], 306))
        rrect(s, LINE, (x, 380, 420, 10), 5)
        rrect(s, TEAL, (x, 380, 420 * min(1, st["reps"] / max(1, c["target_reps"])), 10), 5)
        text(s, f(15), "completed repetitions", (x, 400), MUTED)

    def last_rep_card(self, st, x=960, y=600):
        s, f = self.surface, self.f
        lr = st.get("last_rep")
        rrect(s, PANEL, (x, y, 420, 130), 22)
        text(s, f(14, True), "LAST REP - DOLLARPY", (x + 24, y + 20), TEAL)
        if lr and lr.get("label"):
            text(s, f(22, True), lr["label"].replace("_", " "), (x + 24, y + 48))
            text(s, f(16), f"score {lr['score']:.2f}   angle {lr.get('min_angle') or '-'} deg", (x + 24, y + 86), MUTED)
        else:
            text(s, f(17), "Waiting for the first repetition", (x + 24, y + 54), MUTED)

    def s_s07(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.camera((60, 110, 860, 640), st, frame)
        self.workout_side(st)
        rrect(s, TEAL_D, (960, 450, 420, 120), 22)
        check(s, (1004, 510), True, 14)
        text(s, f(28, True), c["good_form"], (1040, 510), TEXT, "midleft")
        self.last_rep_card(st)

    def s_s08(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        knees = {25, 26} if st.get("cue") == "knees_in" else ({13, 14, 15, 16} if st.get("cue") in ("uneven_arms", "swing") else set())
        self.camera((60, 110, 860, 640), st, frame, alert=knees)
        rrect(s, AMBER, (90, 660, 800, 64), 18)
        text(s, f(26, True), c.get("cue_text", ""), (490, 692), BG, "center")
        self.workout_side(st)
        rrect(s, AMBER_D, (960, 450, 420, 120), 22)
        check(s, (1004, 510), False, 14)
        para(s, f(22, True), c.get("cue_text", ""), (1036, 476), 330, AMBER)
        self.last_rep_card(st)

    def s_s09(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.camera((60, 110, 860, 640), st, frame, dim=True)
        rrect(s, AMBER_D, (200, 330, 580, 200), 26)
        rrect(s, AMBER, (200, 330, 580, 200), 26, 3)
        text(s, f(30, True), "Tracking paused", (490, 380), AMBER, "center")
        text(s, f(22), c["recovery"], (490, 428), TEXT, "center")
        if st.get("countdown") is not None:
            text(s, f(20, True), f"Resuming in {st['countdown']}", (490, 480), TEAL, "center")
        else:
            text(s, f(17), "Counting is frozen - no reps are lost", (490, 480), MUTED, "center")
        self.workout_side(st)

    def s_s10(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        rrect(s, PANEL, (320, 150, 800, 560), 30)
        text(s, f(15, True), "PAUSED", (720, 200), TEAL, "center")
        text(s, f(48, True), c["paused"], (720, 250), TEXT, "center")
        done = sum(st.get("set_log") or []) + st["reps"]
        text(s, f(20), f"Set {st['set_no']} of {st.get('sets') or 1}   |   {done} reps saved", (720, 318), MUTED, "center")
        if st.get("finish_confirm"):
            rrect(s, AMBER_D, (400, 380, 640, 150), 22)
            rrect(s, AMBER, (400, 380, 640, 150), 22, 3)
            text(s, f(24, True), "Finish this workout?", (720, 420), AMBER, "center")
            text(s, f(18), "Release, then cross your arms again for 2 s to confirm.", (720, 462), TEXT, "center")
            text(s, f(18), "Open palm 2 s cancels.", (720, 492), MUTED, "center")
        else:
            for i, (kind, title) in enumerate((("thumbs_up", "Resume - position check"),
                                               ("crossed", "Finish early (asks to confirm)"))):
                y = 390 + i * 100
                rrect(s, PANEL2, (420, y, 600, 80), 20)
                icon(s, kind, (470, y + 40), 22, TEAL)
                text(s, f(21, True), title, (510, y + 40), TEXT, "midleft")
        text(s, f(16), "Put the weight down before using hand gestures.", (720, 660), MUTED, "center")

    def s_s11(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        left = st.get("rest_left") or 0
        total = c["rest_seconds"]
        pygame.draw.circle(s, PANEL, (420, 420), 220)
        pygame.draw.circle(s, LINE, (420, 420), 200, 10)
        ring(s, (420, 420), 205, left / total if total else 0, TEAL, 12)
        text(s, f(110, True), str(left), (420, 400), TEXT, "center")
        text(s, f(20), "seconds rest", (420, 480), MUTED, "center")
        x = 760
        text(s, f(15, True), "SET COMPLETE", (x, 150), TEAL)
        text(s, f(44, True), c["rest_title"], (x, 176))
        log = st.get("set_log") or []
        text(s, f(22), f"Set {len(log)}: {log[-1] if log else 0} reps", (x, 250))
        text(s, f(22, True), f"Next: set {st['set_no']} of {st.get('sets')}", (x, 290), TEAL)
        rrect(s, PANEL, (x, 350, 600, 200), 22)
        text(s, f(16, True), "WHY THIS REST TIME", (x + 24, 372), TEAL)
        u = c["user"]
        para(s, f(19), f"{total} s chosen for a {u['level']} user with a {u['goal']} goal. "
             + c["period_note"], (x + 24, 404), 550, TEXT)
        if st.get("main_cue"):
            para(s, f(18), "Focus next set: " + (c.get("main_cue_text") or st["main_cue"].replace("_", " ")),
                 (x, 580), 600, AMBER)

    def s_s12(self, st, frame, t):
        c, s, f = st["content"], self.surface, self.f
        self.heading("Step 5 of 5", c["done_title"], 110)
        ex = c.get("exercise") or {}
        log = st.get("set_log") or []
        dur = st.get("duration") or 0
        tiles = [("Total reps", str(sum(log))), ("Sets", str(len(log))),
                 ("Duration", f"{dur // 60}:{dur % 60:02d}"),
                 ("Main cue", (st.get("main_cue") or "none").replace("_", " "))]
        for i, (k, v) in enumerate(tiles):
            x = 60 + i * 335
            rrect(s, PANEL, (x, 200, 315, 150), 22)
            text(s, f(16), k, (x + 24, 222), MUTED)
            text(s, f(44 if i < 3 else 30, True), v, (x + 24, 258), TEAL if i < 3 else AMBER)
        text(s, f(20, True), ex.get("name", ""), (60, 390))
        for i, n in enumerate(log):
            y = 430 + i * 56
            text(s, f(17), f"Set {i + 1}", (60, y + 12), MUTED)
            rrect(s, LINE, (150, y + 4, 700, 18), 9)
            rrect(s, TEAL, (150, y + 4, 700 * min(1, n / max(1, c["target_reps"])), 18), 9)
            text(s, f(17, True), f"{n} reps", (870, y + 12), TEXT, "midleft")
        u = c["user"]
        msg = (f"Saved to {u['name']}'s history - next session adapts to it." if u["id"]
               else "Guest session - not saved. Register a phone to keep history.")
        rrect(s, PANEL, (960, 390, 420, 140), 22)
        para(s, f(18), msg, (984, 414), 380, TEXT)
        if c.get("other_user_note"):
            para(s, f(16), c["other_user_note"], (984, 480), 380, AMBER)


# ----------------------------------------------------------------- live client
class Speaker:
    """Optional spoken cues (pyttsx3) on a background thread."""

    def __init__(self):
        self.q = queue.Queue()
        try:
            import pyttsx3  # noqa: F401
            threading.Thread(target=self._run, daemon=True).start()
            self.ok = True
        except ImportError:
            self.ok = False

    def _run(self):
        import pyttsx3
        eng = pyttsx3.init()
        while True:
            eng.say(self.q.get())
            eng.runAndWait()

    def say(self, msg):
        if self.ok and msg and self.q.empty():
            self.q.put(msg)


class GuiClient:
    def __init__(self, host, port, fullscreen=False):
        pygame.init()
        flags = pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE
        self.window = pygame.display.set_mode((WINDOW_W, WINDOW_H), flags)
        pygame.display.set_caption("FormFit - touchless workout coach")
        self.host, self.port = host, port
        self.theme_key = None          # None = use the identified user's theme
        self.conn = None
        self.status = "Starting..."
        self.state = None
        self.jpg = None
        self.frame = None
        self.lock = threading.Lock()
        self.last_spoken = None
        self._splash("Loading fonts...")
        self.renderer = Renderer()
        self.speaker = Speaker()
        print("[gui] window ready", flush=True)
        # connect in the background so the window never freezes ("Not Responding")
        threading.Thread(target=self.listen, daemon=True).start()

    def _splash(self, msg):
        pygame.event.pump()
        self.window.fill(BG)
        font = pygame.font.Font(None, 40)
        self.window.blit(font.render(msg, True, MUTED), (40, 40))
        pygame.display.flip()

    def listen(self):
        from protocol import connect
        while True:
            self.status = f"Connecting to the hub on {self.host}:{self.port} ..."
            try:
                self.conn = connect("gui", self.host, self.port, retries=1, verbose=True)
            except ConnectionError:
                time.sleep(1.0)
                continue
            self.status = "Connected - waiting for the first state from the hub..."
            for msg in self.conn.messages():
                with self.lock:
                    if msg.get("type") == "state":
                        self.state = msg
                    elif msg.get("type") == "frame":
                        self.jpg = msg["jpg"]
            self.status = "Lost the hub connection - reconnecting..."
            with self.lock:
                self.state = None
            time.sleep(1.0)

    def key(self, action):
        if self.conn:
            self.conn.send({"type": "key", "action": action})

    def run(self, capture=None):
        """capture=N: run N seconds, save screenshots/live_<screen>.png and exit."""
        clock = pygame.time.Clock()
        stop_at = time.time() + capture if capture else None
        keys = {pygame.K_RETURN: "thumbs_up", pygame.K_ESCAPE: "palm", pygame.K_BACKSPACE: "palm",
                pygame.K_LEFT: "swipe_left", pygame.K_RIGHT: "swipe_right", pygame.K_x: "crossed"}
        while True:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    pygame.quit()
                    return
                if ev.type == pygame.KEYDOWN:
                    if ev.key in keys:
                        self.key(keys[ev.key])
                    elif ev.key == pygame.K_c:
                        self.renderer.show_context = not self.renderer.show_context
                    elif ev.key == pygame.K_t:           # cycle accent theme (demo / testing)
                        self.theme_key = THEME_ORDER[(THEME_ORDER.index(self.theme_key or "neutral") + 1) % 3]
                        print(f"[gui] theme = {self.theme_key}", flush=True)
                    elif ev.key == pygame.K_F11:
                        pygame.display.toggle_fullscreen()
                    elif ev.key == pygame.K_s and self.state:
                        SHOT_DIR.mkdir(exist_ok=True)
                        pygame.image.save(self.renderer.surface,
                                          str(SHOT_DIR / f"live_{self.state['screen']}_{int(time.time())}.png"))
            with self.lock:
                st, jpg, self.jpg = self.state, self.jpg, None
            if jpg:
                try:
                    self.frame = pygame.image.load(io.BytesIO(base64.b64decode(jpg)), "f.jpg").convert()
                except pygame.error:
                    pass
            if st:
                if st.get("closed"):
                    pygame.quit()
                    return
                apply_theme(self.theme_key or st["content"]["user"].get("theme") or "neutral")
                self.renderer.draw(st, self.frame)
                cue = st["content"].get("cue_text") if st["screen"] == "S08" else None
                if cue and cue != self.last_spoken and st["content"]["user"].get("voice"):
                    self.speaker.say(cue)
                self.last_spoken = cue
                out = pygame.transform.smoothscale(self.renderer.surface, self.window.get_size())
                self.window.blit(out, (0, 0))
            else:
                self.window.fill(BG)
                text(self.window, self.renderer.f(24), self.status, (40, 40), MUTED)
                text(self.window, self.renderer.f(18), "Start everything with:  python run_all.py   (or run_demo.bat)",
                     (40, 84), MUTED)
            pygame.display.flip()
            clock.tick(30)
            if stop_at and time.time() >= stop_at:
                if st:
                    SHOT_DIR.mkdir(exist_ok=True)
                    pygame.image.save(self.renderer.surface, str(SHOT_DIR / f"live_{st['screen']}.png"))
                pygame.quit()
                return


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=HUB_HOST)
    ap.add_argument("--port", type=int, default=HUB_PORT)
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--capture", type=float, help="run N seconds, save a screenshot, exit")
    a = ap.parse_args()
    GuiClient(a.host, a.port, a.fullscreen).run(a.capture)


if __name__ == "__main__":
    sys.exit(main())
