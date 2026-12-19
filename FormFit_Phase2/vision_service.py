"""Vision service: MediaPipe Holistic skeleton tracking + DollarPy classification.

Runs the Lab 5 pipeline (cv2.VideoCapture -> flip -> RGB -> holistic.process)
and talks to the hub over a socket:
  sends   pose  (15 Hz)  landmarks, body/hand visibility, gesture, swipe, crossed arms
          rep             one completed repetition + DollarPy label/score + rule cue
          frame (8 Hz)    small JPEG preview for the GUI
  receives set_mode       'nav' (gestures on) or 'workout' (reps on, gestures limited)

Usage:  python vision_service.py                 # laptop webcam
        python vision_service.py --video clip.mp4
        python vision_service.py --show          # also open the Lab 5 OpenCV window
"""
import argparse
import base64
import threading
import time

import cv2
import mediapipe as mp

from config import CAMERA_INDEX, POSE_SEND_HZ, FRAME_SEND_HZ, FRAME_WIDTH, HUB_HOST, HUB_PORT
from protocol import connect
from exercise_rules import RepCounter, body_visible
from gestures import classify_hand, crossed_arms, hand_raised, SwipeDetector, SwipeDownDetector
from dollar_classifier import MovementClassifier, LABEL_TO_RULE, LABEL_CUE

mp_holistic = mp.solutions.holistic
mp_drawing = mp.solutions.drawing_utils
mp_drawing_styles = mp.solutions.drawing_styles

RULE_OF = {"goblet_squat": "squat", "bodyweight_squat": "squat", "box_squat": "box_squat",
           "db_shoulder_press": "press", "db_romanian_deadlift": "hinge", "db_bicep_curl": "curl"}


def to_list(results):
    """MediaPipe result -> 33 x [x, y, visibility, wx, wy, wz]."""
    if not results.pose_landmarks:
        return None
    world = getattr(results, "pose_world_landmarks", None)
    out = []
    for i, p in enumerate(results.pose_landmarks.landmark):
        row = [p.x, p.y, p.visibility]
        if world is not None:
            w = world.landmark[i]
            row += [w.x, w.y, w.z]
        out.append(row)
    return out


def hand_list(h):
    return [[p.x, p.y] for p in h.landmark] if h else None


class VisionService:
    def __init__(self, source, show=False, host=HUB_HOST, port=HUB_PORT):
        self.source = source
        self.show = show
        self.conn = connect("vision", host, port)
        self.mode = "nav"
        self.exercise = None
        self.counter = None
        self.mode_lock = threading.Lock()
        self.classifier = MovementClassifier()
        print("[vision] DollarPy templates:", self.classifier.labels or "none (run record_templates.py)")
        self.swipe = SwipeDetector()
        self.swipe_down = SwipeDownDetector()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for msg in self.conn.messages():
            if msg.get("type") == "set_mode":
                with self.mode_lock:
                    self.mode = msg.get("mode", "nav")
                    self.exercise = msg.get("exercise")
                    rule = RULE_OF.get(self.exercise)
                    if msg.get("reset") or self.counter is None or (rule and self.counter.rule_name != rule):
                        self.counter = RepCounter(rule) if rule else None
                print(f"[vision] mode={self.mode} exercise={self.exercise}")

    def handle_rep(self, rep):
        rule = self.counter.rule_name
        label, score = self.classifier.classify(rep["frames"], allowed_rule=rule)
        matches = label is None or LABEL_TO_RULE.get(label) in (rule, "squat" if rule == "box_squat" else None)
        cue = rep["cue"] or (LABEL_CUE.get(label) if matches and score >= 0.6 else None)
        self.conn.send({"type": "rep", "label": label, "score": score, "matches": matches,
                        "cue": cue, "min_angle": rep["extreme_angle"], "frames": len(rep["frames"])})

    def run(self):
        cap = cv2.VideoCapture(self.source)
        last_pose = last_frame = 0.0
        frames, t_fps, fps = 0, time.time(), 0.0
        with mp_holistic.Holistic(min_detection_confidence=0.5, min_tracking_confidence=0.5,
                                  model_complexity=1) as holistic:
            while cap.isOpened() and self.conn.alive:
                ok, frame = cap.read()
                if not ok:
                    if isinstance(self.source, str):          # loop a video file
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        continue
                    break
                frame = cv2.flip(frame, 1)                    # mirror, as in Lab 5
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                rgb.flags.writeable = False
                results = holistic.process(rgb)
                now = time.time()
                frames += 1
                if now - t_fps >= 1.0:
                    fps, frames, t_fps = frames / (now - t_fps), 0, now

                lm = to_list(results)
                hands = [h for h in (hand_list(results.right_hand_landmarks),
                                     hand_list(results.left_hand_landmarks)) if h]
                gesture, wrist = None, None
                for h in hands:
                    g = classify_hand(h)
                    if g and hand_raised(lm, h[0]):
                        gesture, wrist = g, h[0]
                        break
                with self.mode_lock:
                    mode, counter = self.mode, self.counter
                swipe = None
                if mode == "nav":
                    swipe = self.swipe.update(wrist, gesture == "palm", now)
                    if not swipe:                         # left/right first, then down (= Back)
                        swipe = self.swipe_down.update(wrist, gesture == "palm", now)
                crossed = crossed_arms(lm) if mode == "nav" else False
                if mode == "workout" and counter and lm and body_visible(lm):
                    rep = counter.update(lm)
                    if rep:
                        self.handle_rep(rep)

                if swipe or now - last_pose >= 1.0 / POSE_SEND_HZ:
                    last_pose = now
                    self.conn.send({
                        "type": "pose", "body_visible": body_visible(lm), "hand_visible": bool(hands),
                        "gesture": None if swipe else gesture, "swipe": swipe, "crossed": crossed,
                        "fps": round(fps, 1),
                        "landmarks": [[round(v, 3) for v in p[:3]] for p in lm] if lm else None})
                if now - last_frame >= 1.0 / FRAME_SEND_HZ:
                    last_frame = now
                    h, w = frame.shape[:2]
                    small = cv2.resize(frame, (FRAME_WIDTH, int(h * FRAME_WIDTH / w)))
                    ok, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 60])
                    if ok:
                        self.conn.send({"type": "frame", "jpg": base64.b64encode(jpg).decode("ascii")})

                if self.show:
                    annotated = frame.copy()
                    mp_drawing.draw_landmarks(annotated, results.right_hand_landmarks,
                                              mp_holistic.HAND_CONNECTIONS)
                    mp_drawing.draw_landmarks(annotated, results.left_hand_landmarks,
                                              mp_holistic.HAND_CONNECTIONS)
                    mp_drawing.draw_landmarks(
                        annotated, results.pose_landmarks, mp_holistic.POSE_CONNECTIONS,
                        landmark_drawing_spec=mp_drawing_styles.get_default_pose_landmarks_style())
                    cv2.putText(annotated, f"{mode} {gesture or ''} {fps:.0f} fps", (10, 30),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 200), 2)
                    cv2.imshow("FormFit vision (q to quit)", annotated)
                    if cv2.waitKey(1) == ord("q"):
                        break
        cap.release()
        cv2.destroyAllWindows()
        self.conn.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=CAMERA_INDEX)
    ap.add_argument("--video", help="video file instead of the webcam")
    ap.add_argument("--show", action="store_true", help="show the OpenCV debug window")
    ap.add_argument("--host", default=HUB_HOST)
    ap.add_argument("--port", type=int, default=HUB_PORT)
    a = ap.parse_args()
    VisionService(a.video or a.camera, a.show, a.host, a.port).run()


if __name__ == "__main__":
    main()
