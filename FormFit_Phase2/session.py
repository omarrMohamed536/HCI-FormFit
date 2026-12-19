"""Session state machine for screens S01-S12 (Phase I gesture vocabulary).

Pure logic, no sockets: the hub feeds it vision / Bluetooth events and calls
``tick`` ten times per second.  ``snapshot`` is what the GUI receives.
"""
import time
import datetime as dt

from config import (HOLD_SECONDS, COUNTDOWN_SECONDS, TRACKING_LOST_AFTER,
                    REACQUIRE_STABLE, BT_MISSES_BEFORE_LEAVE)

SCREENS = {
    "S01": "Welcome", "S02": "Camera and gesture setup", "S03": "Equipment scan",
    "S04": "Suggested exercises", "S05": "Preview and confirm", "S06": "Position check",
    "S07": "Active workout", "S08": "Knee alignment cue", "S09": "Tracking interrupted",
    "S10": "Paused session", "S11": "Set complete - rest", "S12": "Session summary",
}

# gestures that are recognised on each screen (everything else is ignored)
ACTIVE_GESTURES = {
    "S01": {"palm"}, "S02": {"palm"}, "S03": {"thumbs_up", "palm"},
    "S04": {"thumbs_up", "palm", "swipe"}, "S05": {"thumbs_up", "palm", "swipe"},
    "S06": {"palm"}, "S07": {"palm"}, "S08": {"palm"}, "S09": {"palm"},
    "S10": {"thumbs_up", "palm", "crossed"}, "S11": {"thumbs_up", "crossed"},
    "S12": {"thumbs_up", "crossed"},
}


# screens where "Back" (open palm moved down, or open palm held 2 s) goes one step back
BACK_SCREENS = ("S04", "S05")


class HoldTracker:
    """A command fires once after being held; the user must release before the next."""

    def __init__(self, seconds=HOLD_SECONDS):
        self.seconds = seconds
        self.gesture = None
        self.start = 0.0
        self.need_release = False

    def update(self, gesture, now):
        if gesture is None:
            self.need_release = False
            self.gesture = None
            return None
        if self.need_release:
            return None
        if gesture != self.gesture:
            self.gesture, self.start = gesture, now
            return None
        if now - self.start >= self.seconds:
            self.need_release = True
            self.gesture = None
            return gesture
        return None

    def progress(self, now):
        if self.gesture is None or self.need_release:
            return None, 0.0
        return self.gesture, min(1.0, (now - self.start) / self.seconds)


class Session:
    def __init__(self, engine, clock=time.monotonic):
        self.engine = engine
        self.clock = clock
        self.hold = HoldTracker()
        self.reset_all()
        # Bluetooth context
        self.user_id = None
        self.user_confirmed = False
        self.candidates = []
        self.pick = 0
        self.other_user = None
        self.bt_misses = 0
        self.vision_online = False
        self.bt_online = False
        self.outbox = []            # messages for the vision service (set_mode)

    # ------------------------------------------------------------------ state
    def reset_all(self):
        self.screen = "S01"
        self.equipment = None
        self.focus = 0
        self.exercise = None
        self.sets = None
        self.set_no = 1
        self.reps = 0
        self.set_log = []
        self.cue = None
        self.cue_counts = {}
        self.last_rep = None
        self.countdown_end = None
        self.rest_end = None
        self.finish_confirm = False
        self.started_at = None
        self.saved = False
        self.body_visible = False
        self.hand_visible = False
        self.gesture = None
        self.visible_since = None
        self.lost_since = None
        self.landmarks = None
        self.fps = 0.0
        self.closed = False

    def go(self, screen):
        if screen != self.screen:
            self.screen = screen
            self.hold = HoldTracker()
            want = "workout" if screen in ("S07", "S08") else "nav"
            self.outbox.append({"type": "set_mode", "mode": want,
                                "exercise": self.exercise, "reset": True})

    def content(self):
        main = max(self.cue_counts, key=self.cue_counts.get) if self.cue_counts else None
        return self.engine.build({"user_id": self.user_id, "equipment": self.equipment,
                                  "exercise": self.exercise, "cue": self.cue, "main_cue": main,
                                  "other_user": self.other_user})

    # --------------------------------------------------------- Bluetooth input
    def on_bluetooth(self, user_id, candidates=None):
        """Bluetooth context.

        * one registered phone in range on a login screen -> that user
        * two or more on the Welcome screen and nobody confirmed yet -> picker
          ("Who's training?": swipe to choose, thumbs-up to confirm)
        * during a session another phone never takes over (other_user note)
        * a user only leaves after several missed scans, on S01/S12 only
        """
        self.bt_online = True
        cands = list(candidates) if candidates is not None else ([user_id] if user_id else [])
        login_screen = self.screen in ("S01", "S02", "S03", "S12")
        if self.user_id and self.user_id in cands:
            self.bt_misses = 0
        elif self.user_id:
            self.bt_misses += 1
            if self.bt_misses >= BT_MISSES_BEFORE_LEAVE and self.screen in ("S01", "S12"):
                self.user_id, self.user_confirmed = None, False
        if self.screen == "S01" and not self.user_confirmed and len(cands) >= 2:
            if self.user_id is not None or set(cands) != set(self.candidates):
                self.pick = 0
            self.user_id = None                 # ask instead of guessing by signal strength
            self.candidates = cands
        else:
            self.candidates = cands if self.user_id is None else []
            if self.user_id is None and login_screen and len(cands) == 1:
                self.user_id = cands[0]
        others = [c for c in cands if c != self.user_id]
        self.other_user = others[0] if self.user_id and others else None

    @property
    def picking(self):
        return self.screen == "S01" and self.user_id is None and len(self.candidates) >= 2

    def allowed(self):
        if self.picking:
            return {"swipe", "thumbs_up"}
        return ACTIVE_GESTURES.get(self.screen, set())

    # ------------------------------------------------------------ vision input
    def on_pose(self, msg, now=None):
        now = self.clock() if now is None else now
        self.vision_online = True
        self.body_visible = bool(msg.get("body_visible"))
        self.hand_visible = bool(msg.get("hand_visible"))
        self.landmarks = msg.get("landmarks")
        self.fps = msg.get("fps", 0.0)
        g = msg.get("gesture")
        if g == "fist":                         # closed fist = Enter (same as thumbs-up)
            g = "thumbs_up"
        if msg.get("crossed"):
            g = "crossed"
        self.gesture = g
        if self.body_visible:
            self.lost_since = None
            self.visible_since = self.visible_since or now
        else:
            self.visible_since = None
            self.lost_since = self.lost_since or now
        if msg.get("swipe"):
            self.on_command("swipe_" + msg["swipe"], now)

    def on_rep(self, msg, now=None):
        if self.screen not in ("S07", "S08"):
            return                      # reps outside an active set are ignored
        self.reps += 1
        cue = msg.get("cue")
        if msg.get("label") and self.exercise and not msg.get("matches", True):
            cue = cue or "wrong_move"
        self.last_rep = {"label": msg.get("label"), "score": msg.get("score"),
                         "cue": cue, "min_angle": msg.get("min_angle")}
        self.cue = cue
        if cue:
            self.cue_counts[cue] = self.cue_counts.get(cue, 0) + 1
        self.go("S08" if cue else "S07")

    # --------------------------------------------------------------- commands
    def on_command(self, cmd, now=None):
        """cmd: palm | thumbs_up | crossed | swipe_left | swipe_right"""
        now = self.clock() if now is None else now
        if cmd == "swipe_down":                 # open palm moved down = Back
            if self.screen not in BACK_SCREENS:
                return False
            cmd = "palm"
        allowed = self.allowed()
        base = "swipe" if cmd.startswith("swipe") else cmd
        if base not in allowed:
            return False
        s = self.screen
        ctx = self.content()
        if s == "S01" and self.picking:
            n = len(self.candidates)
            if cmd == "swipe_right":
                self.pick = (self.pick + 1) % n
            elif cmd == "swipe_left":
                self.pick = (self.pick - 1) % n
            elif cmd == "thumbs_up":
                self.user_id = self.candidates[self.pick]
                self.user_confirmed = True
                others = [c for c in self.candidates if c != self.user_id]
                self.other_user = others[0] if others else None
                self.candidates = []
                self.hold = HoldTracker()
                self.hold.need_release = True
        elif s == "S01" and cmd == "palm":
            self.started_at = None
            self.go("S02")
        elif s == "S02" and cmd == "palm":
            if self.body_visible or not self.vision_online:
                self.go("S03")
        elif s == "S03":
            self.equipment = list(ctx["profile_equipment"]) if cmd == "thumbs_up" else []
            self.focus = 0
            self.go("S04")
        elif s == "S04":
            n = max(1, len(self.content()["cards"]))
            if cmd == "swipe_right":
                self.focus = (self.focus + 1) % n
            elif cmd == "swipe_left":
                self.focus = (self.focus - 1) % n
            elif cmd == "thumbs_up":
                cards = self.content()["cards"]
                if cards:
                    self.exercise = cards[self.focus]["id"]
                    self.sets = ctx["default_sets"]
                    self.go("S05")
            elif cmd == "palm":
                self.go("S03")
        elif s == "S05":
            if cmd == "swipe_right":
                self.sets = min(3, self.sets + 1)
            elif cmd == "swipe_left":
                self.sets = max(1, self.sets - 1)
            elif cmd == "thumbs_up":
                self.set_no, self.set_log = 1, []
                self.started_at = self.started_at or now
                self.go("S06")
            elif cmd == "palm":
                self.exercise = None
                self.go("S04")
        elif s in ("S06", "S07", "S08", "S09") and cmd == "palm":
            self.go("S10")
        elif s == "S10":
            if cmd == "thumbs_up" and not self.finish_confirm:
                self.go("S06")
            elif cmd == "crossed":
                if self.finish_confirm:
                    self.finish()
                else:
                    self.finish_confirm = True      # stage 1: request finish
                    self.hold = HoldTracker()
                    self.hold.need_release = True   # must release before confirming
            elif cmd == "palm" and self.finish_confirm:
                self.finish_confirm = False
        elif s == "S11":
            if cmd == "thumbs_up":
                self.go("S06")
            elif cmd == "crossed":
                self.finish_confirm = True
                self.go("S10")
                self.hold.need_release = True
        elif s == "S12":
            if cmd == "thumbs_up":
                self.reset_all()
                self.go("S03")
            elif cmd == "crossed":
                self.reset_all()
                self.user_confirmed = False     # next person may pick again
                self.closed = True
        return True

    def finish(self):
        self.finish_confirm = False
        if self.reps:
            self.set_log.append(self.reps)
            self.reps = 0
        self.go("S12")

    # ------------------------------------------------------------------- tick
    def tick(self, now=None):
        now = self.clock() if now is None else now
        allowed = self.allowed()
        g = self.gesture if self.gesture in allowed else None
        fired = self.hold.update(g, now)
        if fired:
            self.on_command(fired, now)

        s = self.screen
        if s == "S06":
            ready = self.body_visible
            if ready and self.countdown_end is None:
                self.countdown_end = now + COUNTDOWN_SECONDS
            elif not ready:
                self.countdown_end = None
            if self.countdown_end and now >= self.countdown_end:
                self.countdown_end = None
                self.cue = None
                self.go("S07")
        elif s in ("S07", "S08"):
            if self.lost_since and now - self.lost_since >= TRACKING_LOST_AFTER:
                self.go("S09")
            elif self.reps >= self.content()["target_reps"]:
                self.set_log.append(self.reps)
                self.reps = 0
                self.cue = None
                if self.set_no >= (self.sets or 1):
                    self.go("S12")
                else:
                    self.set_no += 1
                    self.rest_end = now + self.content()["rest_seconds"]
                    self.go("S11")
        elif s == "S09":
            if self.visible_since and now - self.visible_since >= REACQUIRE_STABLE:
                if self.countdown_end is None:
                    self.countdown_end = now + COUNTDOWN_SECONDS
                if now >= self.countdown_end:
                    self.countdown_end = None
                    self.go("S07")
            else:
                self.countdown_end = None
        if self.screen == "S12" and not self.saved:
            self.saved = True
            self.save_history()

    def save_history(self):
        if not self.exercise:
            return
        main = max(self.cue_counts, key=self.cue_counts.get) if self.cue_counts else None
        self.engine.save_session(self.user_id, {
            "date": dt.datetime.now().isoformat(timespec="seconds"),
            "exercise": self.exercise, "sets": self.set_log,
            "reps": sum(self.set_log), "main_cue": main})

    # --------------------------------------------------------------- snapshot
    def snapshot(self, now=None):
        now = self.clock() if now is None else now
        hold_g, hold_p = self.hold.progress(now)
        countdown = None
        if self.countdown_end:
            countdown = max(0, int(self.countdown_end - now + 0.999))
        rest_left = None
        if self.screen == "S11" and self.rest_end:
            rest_left = max(0, int(self.rest_end - now + 0.999))
        main = max(self.cue_counts, key=self.cue_counts.get) if self.cue_counts else None
        duration = None
        if self.started_at:
            duration = int(now - self.started_at)
        return {
            "type": "state", "screen": self.screen, "screen_name": SCREENS[self.screen],
            "user_id": self.user_id, "equipment": self.equipment, "focus": self.focus,
            "picking": self.picking, "pick": self.pick,
            "candidates": [{"id": c, **{k: self.engine.profile(c)[k] for k in ("name", "level", "lang", "goal")}}
                           for c in self.candidates] if self.picking else [],
            "exercise": self.exercise, "sets": self.sets, "set_no": self.set_no,
            "reps": self.reps, "set_log": self.set_log, "cue": self.cue,
            "last_rep": self.last_rep, "countdown": countdown, "rest_left": rest_left,
            "finish_confirm": self.finish_confirm, "hold": {"gesture": hold_g, "progress": hold_p},
            "gesture": self.gesture, "body_visible": self.body_visible,
            "hand_visible": self.hand_visible, "vision_online": self.vision_online,
            "bt_online": self.bt_online, "landmarks": self.landmarks, "fps": self.fps,
            "main_cue": main, "cue_counts": self.cue_counts, "duration": duration,
            "closed": self.closed, "content": self.content(),
        }
