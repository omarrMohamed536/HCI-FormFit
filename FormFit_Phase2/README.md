# FormFit – Phase II implementation

Touchless workout coach for HCI CS484 (Fall 2026). Four programs talk over TCP sockets:

| Part | File | Lab |
|---|---|---|
| Socket hub (threads + lock, session state machine) | `hub_server.py`, `session.py`, `protocol.py` | Lab 3/4 sockets & threads |
| Skeleton tracking + DollarPy classification | `vision_service.py`, `exercise_rules.py`, `gestures.py`, `dollar_classifier.py` | Lab 5 MediaPipe & DollarPy |
| Bluetooth user identification | `bluetooth_service.py`, `data/users.json` | Bluetooth lab |
| Figma screens S01–S12 | `gui_client.py` | Lab 2 Figma / usability rules |
| Context-based content | `context_engine.py`, `data/content.json` | Lecture 2 context awareness |

## Setup (Windows, Python 3.10–3.12)

```
pip install -r requirements.txt
python tools/synthetic.py          # bootstrap DollarPy templates (synthetic)
python tests/test_all.py           # self-test, includes a full socket session
```

## Run

```
python run_all.py --sim            # no camera or phone needed (simulated user)
python run_all.py                  # webcam + real Bluetooth scan
```
Or start each part in its own terminal: `hub_server.py`, `bluetooth_service.py`,
`vision_service.py --show`, `gui_client.py`.

## Register your phone (Bluetooth)

1. Turn Bluetooth on (and make the phone discoverable for classic scanning).
2. `python bluetooth_service.py --list` and copy your address.
3. Put it in `data/users.json` under your user's `bt_addresses`.

Android/iOS may randomise BLE addresses; classic discovery with PyBluez or a
fixed-address device (watch, earbuds) is more stable.

## Record real DollarPy templates (replace the synthetic ones)

```
python record_templates.py --label squat_good --webcam --reps 3
python record_templates.py --label squat_knees_in --webcam --reps 3
python record_templates.py --label shoulder_press --webcam --reps 3
python record_templates.py --label romanian_deadlift --webcam --reps 3
python record_templates.py --label bicep_curl --webcam --reps 3
python record_templates.py --test --webcam --rule squat
```
Then delete `templates/synthetic_*.json`.

## Gestures (hold 2 s, release before the next command)

Open palm = start / back / pause · Thumbs-up = confirm · Swipe = browse ·
Crossed arms = finish (asks twice). Keyboard fallback in the GUI for testing:
Enter, Esc, ←/→, X; C toggles the context strip.

## Screenshots

`python tools/render_screens.py` drives the real session + context engine with
synthetic skeletons and writes every screen to `screenshots/`.
