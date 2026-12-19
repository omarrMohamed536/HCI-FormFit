# FormFit – Phase II implementation

Touchless workout coach for HCI CS484 (Fall 2026). Four programs talk over TCP sockets:

| Part | File | Lab |
|---|---|---|
| Socket hub (threads + lock, session state machine) | `hub_server.py`, `session.py`, `protocol.py` | Lab 3/4 sockets & threads |
| Skeleton tracking + DollarPy classification | `vision_service.py`, `exercise_rules.py`, `gestures.py`, `dollar_classifier.py` | Lab 5 MediaPipe & DollarPy |
| Bluetooth user identification | `bluetooth_service.py`, `data/users.json` | Bluetooth lab |
| Figma screens S01–S12 | `gui_client.py` | Lab 2 Figma / usability rules |
| Context-based content | `context_engine.py`, `data/content.json` | Lecture 2 context awareness |

## Quick start on Windows (double-click)

| File | What it does |
|---|---|
| `install.bat` | creates `venv` and installs everything (first time only) |
| `run_demo.bat` | demo with a simulated user, no camera or phone needed |
| `run_real.bat` | webcam + Bluetooth, with the MediaPipe debug window |
| `run_tests.bat` | self-test |
| `bluetooth_list.bat` | list nearby Bluetooth devices to register phones |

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

## Bluetooth identification (Apple and Android)

Run `python bluetooth_service.py --check` first. It shows each device's address type.
iPhone and most Android phones use changing addresses, so registering a phone's
address is unreliable. Use the on-screen "Who is training?" picker (works everywhere),
or register a fixed device such as earbuds or a BLE tag. Details: `docs/BLUETOOTH.md`.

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

Open palm = start / pause · Thumbs-up **or closed fist** = Enter/confirm ·
**Open palm swiped down = Back** (S04, S05) · Swipe left/right = browse ·
Crossed arms = finish (asks twice). Keyboard fallback in the GUI for testing:
Enter, Esc, ←/→, X; C toggles the context strip; T cycles the colour theme
(neutral / male / female).

Themes are set per user with `"theme"` in `data/users.json` (`neutral` is the default).
Full scenario as points: `docs/SCENARIO_POINTS.md`. Task split: `docs/TEAM_TASKS.md`.

## Screenshots

`python tools/render_screens.py` drives the real session + context engine with
synthetic skeletons and writes every screen to `screenshots/`.
