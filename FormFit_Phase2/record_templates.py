"""Record DollarPy templates from the webcam or from video files (Lab 5 workflow).

Lab 5 steps: 1) choose points, 2) convert MediaPipe output to Point format,
3) record a dataset, 4) train with 2-3 samples per class, 5) test on 1 sample.

Examples
  python record_templates.py --label squat_good --webcam --reps 3
  python record_templates.py --label squat_knees_in --video "Dataset/squat/knees in.mp4"
  python record_templates.py --test --video "Dataset/squat/test.mp4" --rule squat
  python record_templates.py --evaluate Dataset/test     (folder of <label>__*.mp4)

With --webcam each repetition is cut automatically by the rep counter, so
three squats give three templates.  Labels: squat_good, squat_knees_in,
shoulder_press, romanian_deadlift, bicep_curl.
"""
import argparse
import time
from pathlib import Path

import cv2
import mediapipe as mp

from dollar_classifier import MovementClassifier, save_template, LABEL_TO_RULE
from exercise_rules import RepCounter
from vision_service import to_list

mp_holistic = mp.solutions.holistic
mp_drawing = mp.solutions.drawing_utils


def get_frames(source, show=True, max_seconds=None):
    """Like Lab 5 getPoints(): run Holistic over a video and keep pose frames."""
    cap = cv2.VideoCapture(source)
    frames, t0 = [], time.time()
    with mp_holistic.Holistic(min_detection_confidence=0.5, min_tracking_confidence=0.5) as holistic:
        while cap.isOpened():
            ok, frame = cap.read()
            if not ok:
                break
            frame = cv2.flip(frame, 1)
            res = holistic.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            lm = to_list(res)
            if lm:
                frames.append(lm)
            if show:
                mp_drawing.draw_landmarks(frame, res.pose_landmarks, mp_holistic.POSE_CONNECTIONS)
                cv2.imshow("recording (q to stop)", frame)
                if cv2.waitKey(1) == ord("q"):
                    break
            if max_seconds and time.time() - t0 > max_seconds:
                break
    cap.release()
    cv2.destroyAllWindows()
    return frames


def split_reps(frames, rule):
    rc, reps = RepCounter(rule), []
    for lm in frames:
        r = rc.update(lm)
        if r:
            reps.append(r["frames"])
    return reps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--label", choices=sorted(LABEL_TO_RULE))
    ap.add_argument("--video")
    ap.add_argument("--webcam", action="store_true")
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=25)
    ap.add_argument("--whole", action="store_true", help="save the whole clip as one template")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--rule", default=None)
    ap.add_argument("--evaluate", help="folder with videos named <label>__anything.mp4")
    a = ap.parse_args()

    if a.evaluate:
        clf = MovementClassifier()
        ok = tot = 0
        for v in sorted(Path(a.evaluate).glob("*.mp4")):
            truth = v.stem.split("__")[0]
            got, score = clf.classify(get_frames(str(v), show=False))
            tot += 1
            ok += got == truth
            print(f"{v.name:40s} truth={truth:18s} got={got} ({score})")
        print(f"accuracy {ok}/{tot}" if tot else "no videos found")
        return

    source = 0 if a.webcam else a.video
    frames = get_frames(source, show=True, max_seconds=a.seconds if a.webcam else None)
    print(f"{len(frames)} frames with a skeleton")
    if a.test:
        clf = MovementClassifier()
        t = time.time()
        print("result:", clf.classify(frames, allowed_rule=a.rule),
              f"time taken to classify: {time.time() - t:.3f}s")
        return
    if not a.label:
        ap.error("--label is required when recording")
    if a.whole:
        print("saved", save_template(a.label, frames))
        return
    reps = split_reps(frames, LABEL_TO_RULE[a.label])[: a.reps]
    if not reps:
        print("No complete repetition detected; try --whole or move through the full range.")
    for r in reps:
        print("saved", save_template(a.label, r))


if __name__ == "__main__":
    main()
