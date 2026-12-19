"""Self-test for FormFit Phase II.   python tests/test_all.py   (or pytest)

1  DollarPy classifier on held-out synthetic repetitions
2  Rep counter + rule cues on every exercise rule
3  Hand gestures (palm, thumbs-up), crossed arms and swipe
4  Context engine: identity, limitation, guest, history carry-over
5  Session state machine: two-stage finish, tracking loss, no silent user switch
6  Sockets: hub + simulated vision + simulated Bluetooth + observer, full session
"""
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from config import DATA_DIR  # noqa: E402
import context_engine  # noqa: E402
from context_engine import ContextEngine  # noqa: E402
from session import Session  # noqa: E402
from dollar_classifier import MovementClassifier  # noqa: E402
from exercise_rules import RepCounter  # noqa: E402
from gestures import classify_hand, crossed_arms, SwipeDetector, SwipeDownDetector  # noqa: E402
from tools.synthetic import TEMPLATE_SET, rep_frames, body, landmarks  # noqa: E402


def tmp_data():
    d = Path(tempfile.mkdtemp()) / "data"
    shutil.copytree(DATA_DIR, d)
    (d / "history.json").unlink(missing_ok=True)
    # fixed test users, so the tests do not depend on the real phones in data/users.json
    users = {"users": {
        "U001": {"name": "Omar", "bt_addresses": ["AA:BB:CC:DD:EE:01"], "lang": "en",
                 "level": "beginner", "goal": "general", "equipment": ["dumbbell"],
                 "limitations": [], "voice": True},
        "U002": {"name": "Laila", "bt_addresses": ["AA:BB:CC:DD:EE:02"], "lang": "ar",
                 "level": "intermediate", "goal": "strength", "equipment": ["dumbbell"],
                 "limitations": ["knee"], "voice": True}}}
    (d / "users.json").write_text(json.dumps(users), encoding="utf-8")
    return d


def test_dollarpy():
    clf = MovementClassifier()
    assert clf.labels, "no templates - run python tools/synthetic.py"
    ok = tot = 0
    for label, (kind, var) in TEMPLATE_SET.items():
        for s in range(4):
            got, _ = clf.classify(rep_frames(kind, var, seed=5000 + s))
            tot += 1
            ok += got == label
    exercise_ok = 0
    for label, (kind, var) in TEMPLATE_SET.items():
        for s in range(4):
            got, _ = clf.classify(rep_frames(kind, var, seed=6000 + s))
            exercise_ok += got.split("_")[0] == label.split("_")[0]
    print(f"  DollarPy exact label {ok}/{tot}, correct exercise {exercise_ok}/{tot} (synthetic)")
    assert exercise_ok == tot
    assert ok >= tot - 3


def test_rep_counter():
    cases = [("squat", "squat", "good", None), ("squat", "squat", "knees_in", "knees_in"),
             ("box_squat", "squat", "good", None), ("press", "press", "good", None),
             ("press", "press", "uneven", "uneven_arms"), ("curl", "curl", "good", None),
             ("hinge", "hinge", "good", None)]
    for rule, kind, var, cue in cases:
        rc, reps = RepCounter(rule), []
        depth = 0.65 if rule == "box_squat" else None
        for s in range(4):
            for lm in rep_frames(kind, var, seed=s, depth=depth):
                r = rc.update(lm)
                if r:
                    reps.append(r)
        assert len(reps) == 4, (rule, var, len(reps))
        assert all(r["cue"] == cue for r in reps), (rule, var, [r["cue"] for r in reps])
    # half squat must not count for a full squat rule
    rc = RepCounter("squat")
    assert not [1 for lm in rep_frames("squat", depth=0.4, seed=1) if rc.update(lm)]


def _hand(kind):
    w = (0.5, 0.6)
    h = [w] + [(0.5, 0.6)] * 20
    xs = [0.44, 0.48, 0.52, 0.56]
    for i, (mcp, pip, tip) in enumerate([(5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)]):
        h[mcp] = (xs[i], 0.50)
        h[mcp + 2 if False else pip] = (xs[i], 0.45) if kind == "palm" else (xs[i] + 0.02, 0.47)
        h[pip + 1] = (xs[i], 0.42) if kind == "palm" else (xs[i] + 0.03, 0.50)
        h[tip] = (xs[i], 0.38) if kind == "palm" else (xs[i] + 0.02, 0.53)
    if kind == "palm":
        h[2], h[3], h[4] = (0.40, 0.55), (0.37, 0.52), (0.34, 0.50)
    else:
        h[2], h[3], h[4] = (0.42, 0.48), (0.42, 0.40), (0.42, 0.32)
    return [list(p) for p in h]


def test_gestures():
    assert classify_hand(_hand("palm")) == "palm"
    assert classify_hand(_hand("thumbs")) == "thumbs_up"
    lm = landmarks(body("squat", 0.0))
    assert not crossed_arms(lm)
    lm[15][0], lm[16][0] = 0.46, 0.54          # wrists swap sides at chest height
    lm[15][1] = lm[16][1] = 0.45
    assert crossed_arms(lm)
    sw = SwipeDetector()
    got = [sw.update((0.3 + 0.05 * i, 0.4), True, 10 + 0.05 * i) for i in range(8)]
    assert "right" in got


def test_context():
    data = tmp_data()
    e = ContextEngine(data, clock=lambda: dt.datetime(2026, 11, 2, 8, 0))
    omar = e.build({"user_id": "U001", "equipment": ["dumbbell"]})
    laila = e.build({"user_id": "U002", "equipment": ["dumbbell"]})
    guest = e.build({"user_id": None, "equipment": []})
    assert omar["greeting"] == "Welcome back, Omar" and omar["lang"] == "en"
    assert laila["lang"] == "ar" and "goblet_squat" not in [c["id"] for c in laila["cards"]]
    assert {c["id"] for c in guest["cards"]} <= {"bodyweight_squat", "box_squat"}
    assert omar["target_reps"] == 8 and laila["target_reps"] == 10
    assert "Morning" in omar["period_note"]
    assert e.user_for_address("aa:bb:cc:dd:ee:02") == "U002"
    e.save_session("U001", {"date": "2026-11-02T07:00:00", "exercise": "goblet_squat",
                            "sets": [8, 8], "reps": 16, "main_cue": "knees_in"})
    again = e.build({"user_id": "U001", "equipment": ["dumbbell"]})
    assert again["carry_over"].startswith("Last time")
    assert again["cards"][0]["id"] != "goblet_squat"          # recently trained moved down
    assert not e.save_session(None, {})                        # guests are not stored
    shutil.rmtree(data.parent)


def test_session_rules():
    data = tmp_data()
    t = [0.0]
    s = Session(ContextEngine(data), clock=lambda: t[0])
    s.on_bluetooth("U001")
    assert s.user_id == "U001"
    s.screen, s.exercise, s.sets = "S07", "goblet_squat", 2
    s.on_bluetooth("U002")
    assert s.user_id == "U001" and s.other_user == "U002"     # no silent switch
    s.on_rep({"label": "squat_knees_in", "cue": "knees_in"})
    assert s.screen == "S08" and s.reps == 1
    s.on_pose({"body_visible": False}, 1.0)
    s.tick(2.0)
    assert s.screen == "S09"
    s.on_rep({"label": "squat_good"})
    assert s.reps == 1                                          # frozen while not tracked
    s.on_command("palm", 2.1)
    assert s.screen == "S10"
    s.on_command("crossed", 2.2)
    assert s.screen == "S10" and s.finish_confirm               # stage 1 only
    s.on_command("palm", 2.3)
    assert not s.finish_confirm                                 # cancelled
    s.on_command("crossed", 2.4)
    s.on_command("crossed", 2.5)
    assert s.screen == "S12"
    shutil.rmtree(data.parent)


def test_bluetooth_picker():
    data = tmp_data()
    t = [0.0]
    s = Session(ContextEngine(data), clock=lambda: t[0])
    s.on_bluetooth("U001", ["U001"])
    assert s.user_id == "U001" and not s.picking              # one phone -> logged in
    s.on_bluetooth("U001", ["U001", "U002"])
    assert s.picking and s.user_id is None                     # two phones -> ask
    assert not s.on_command("palm", 1.0)                       # cannot start before choosing
    s.on_command("swipe_right", 1.1)
    s.on_command("thumbs_up", 1.2)
    assert s.user_id == "U002" and not s.picking and s.other_user == "U001"
    s.on_bluetooth("U001", ["U001", "U002"])
    assert s.user_id == "U002"                                 # choice is kept
    snap = s.snapshot(2.0)
    assert snap["content"]["user"]["name"] == "Laila"
    shutil.rmtree(data.parent)


def test_sockets_end_to_end():
    from hub_server import Hub
    from tools.simulate_vision import Simulator
    data = tmp_data()
    saved = (dict(context_engine.REPS_BY_LEVEL), dict(context_engine.REST_BY_GOAL))
    context_engine.REPS_BY_LEVEL.update({"beginner": 4})
    context_engine.REST_BY_GOAL.update({"general": 1})
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    hub = Hub("127.0.0.1", port, engine=ContextEngine(data), verbose=False)
    hub.start()
    bt = subprocess.Popen([sys.executable, str(ROOT / "bluetooth_service.py"), "--simulate",
                           "AA:BB:CC:DD:EE:01", "--port", str(port), "--seconds", "1",
                           "--data", str(data)],
                          cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        while hub.session.user_id is None and time.time() - t0 < 10:
            time.sleep(0.1)
        assert hub.session.user_id == "U001", "Bluetooth user not received"
        sim = Simulator("127.0.0.1", port, speed=1.0, knee_reps=(1,), lose_at=2, verbose=False)
        finished = sim.run(timeout=120)
        print("  screens:", " ".join(sim.screens))
        assert finished
        for scr in ("S01", "S02", "S03", "S04", "S05", "S06", "S07", "S08", "S09", "S11", "S12"):
            assert scr in sim.screens, scr
        hist = json.loads((data / "history.json").read_text(encoding="utf-8"))
        assert hist["U001"][-1]["main_cue"] == "knees_in"
        print("  history saved:", hist["U001"][-1])
    finally:
        bt.terminate()
        hub.stop()
        context_engine.REPS_BY_LEVEL.update(saved[0])
        context_engine.REST_BY_GOAL.update(saved[1])
        shutil.rmtree(data.parent, ignore_errors=True)


def test_bluetooth_check():
    """`--check` flags phones that use changing (random private) addresses."""
    from bluetooth_service import address_kind, check_report
    assert address_kind("5A:11:22:33:44:55").startswith("changing")      # top bits 01
    assert address_kind("C0:11:22:33:44:55").startswith("fixed")         # static random
    assert address_kind("A8:1A:F1:2C:33:CB").startswith("fixed")         # top bits 10
    data = tmp_data()
    eng = ContextEngine(data)
    lines = check_report([{"addr": "AA:BB:CC:DD:EE:01", "name": "phone", "rssi": -40}], eng)
    assert "registered=U001" in lines[0] and not any("WARNING" in x for x in lines)
    lines = check_report([{"addr": "5A:11:22:33:44:55", "name": "x", "rssi": None}],
                         ContextEngine(data))
    assert not any("WARNING" in x for x in lines)                        # not registered: no warning
    eng.users["U001"]["bt_addresses"] = ["5A:11:22:33:44:55"]
    lines = check_report([{"addr": "5A:11:22:33:44:55", "name": "x", "rssi": None}], eng)
    assert any("WARNING" in x and "U001" in x for x in lines)
    assert check_report([], eng)[0].startswith("No Bluetooth devices")
    shutil.rmtree(data.parent)


def test_themes():
    """Male / female / neutral accents: profile field flows to the GUI and swaps colours."""
    import gui_client
    data = tmp_data()
    e = ContextEngine(data)
    assert e.build({"user_id": None, "equipment": []})["user"]["theme"] == "neutral"
    e.users["U001"]["theme"] = "female"
    assert e.build({"user_id": "U001", "equipment": ["dumbbell"]})["user"]["theme"] == "female"
    saved = (gui_client.TEAL, gui_client.TEAL_D)
    gui_client.apply_theme("female")
    assert (gui_client.TEAL, gui_client.TEAL_D) == gui_client.THEMES["female"]
    gui_client.apply_theme("male")
    assert gui_client.TEAL == gui_client.THEMES["male"][0]
    gui_client.apply_theme("unknown-name")                         # falls back to neutral
    assert gui_client.TEAL == gui_client.THEMES["neutral"][0]
    gui_client.TEAL, gui_client.TEAL_D = saved
    shutil.rmtree(data.parent)


def test_new_gestures():
    """Enter = closed fist held 2 s; Back = open palm swiped down (S04/S05 only)."""
    # fist: fingers folded, thumb tucked against the index finger
    fist = _hand("fist")
    fist[2], fist[3], fist[4] = [0.46, 0.55], [0.47, 0.53], [0.48, 0.52]
    assert classify_hand(fist) == "fist"
    assert classify_hand(_hand("thumbs")) == "thumbs_up"          # thumbs-up still works
    assert classify_hand(_hand("palm")) == "palm"                  # palm still works

    # swipe down: wrist moves down the image quickly, no sideways movement
    sd = SwipeDownDetector()
    got = [sd.update((0.5, 0.3 + 0.05 * i), True, 10 + 0.05 * i) for i in range(8)]
    assert "down" in got
    assert "right" not in got and "left" not in got
    assert "down" not in [SwipeDownDetector().update((0.3 + 0.05 * i, 0.4), True, 10 + 0.05 * i)
                          for i in range(8)]                        # horizontal swipe is not Back
    assert "down" not in [SwipeDownDetector().update((0.5, 0.7 - 0.05 * i), True, 10 + 0.05 * i)
                          for i in range(8)]                        # upward move is not Back

    data = tmp_data()
    t = [0.0]
    s = Session(ContextEngine(data), clock=lambda: t[0])
    s.on_bluetooth("U001")
    s.screen, s.exercise, s.sets = "S04", "goblet_squat", 2
    assert s.on_command("swipe_down", 1.0)                          # Back from S04 -> S03
    assert s.screen == "S03"
    s.screen = "S01"
    assert not s.on_command("swipe_down", 2.0)                      # no Back on the welcome screen
    assert s.screen == "S01"

    # fist held 2 s on S05 = Enter -> S06 (position check)
    s.screen, s.exercise, s.sets = "S05", "goblet_squat", 2
    s.on_pose({"body_visible": True, "gesture": "fist"}, now=3.0)
    s.tick(3.0)
    assert s.screen == "S05"                                        # not yet: needs 2 s
    s.on_pose({"body_visible": True, "gesture": "fist"}, now=3.5)
    s.tick(5.1)
    assert s.screen == "S06"
    shutil.rmtree(data.parent)


if __name__ == "__main__":
    tests = [v for k, v in dict(globals()).items() if k.startswith("test_")]
    failed = 0
    for fn in tests:
        try:
            t = time.time()
            fn()
            print(f"PASS {fn.__name__} ({time.time() - t:.1f}s)")
        except Exception as exc:                       # noqa: BLE001
            failed += 1
            print(f"FAIL {fn.__name__}: {exc!r}")
    print("all tests passed" if not failed else f"{failed} test(s) failed")
    sys.exit(1 if failed else 0)
