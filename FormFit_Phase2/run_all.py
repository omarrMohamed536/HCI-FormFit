"""Start every part of FormFit as separate processes connected by sockets.

    python run_all.py                      # webcam + real Bluetooth scan
    python run_all.py --sim                # no camera: simulated user + simulated phone
    python run_all.py --bt-sim AA:BB:CC:DD:EE:02   # real camera, pretend Laila's phone is near
Ctrl+C or closing the window stops everything.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
PY = sys.executable


def registered_addresses():
    """--sim pretends every phone in data/users.json is near the laptop."""
    import json
    users = json.loads((ROOT / "data" / "users.json").read_text(encoding="utf-8"))["users"]
    return [u["bt_addresses"][0] for u in users.values() if u.get("bt_addresses")] or ["AA:BB:CC:DD:EE:01"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sim", action="store_true", help="simulated vision + Bluetooth (no hardware)")
    ap.add_argument("--bt-sim", nargs="*", help="simulate these Bluetooth addresses")
    ap.add_argument("--video", help="use a video file instead of the webcam")
    ap.add_argument("--show", action="store_true", help="also show the OpenCV debug window")
    a = ap.parse_args()

    procs = [subprocess.Popen([PY, "hub_server.py"], cwd=ROOT)]
    time.sleep(1.0)
    if a.sim or a.bt_sim is not None:
        addrs = a.bt_sim or registered_addresses()
        procs.append(subprocess.Popen([PY, "bluetooth_service.py", "--simulate", *addrs], cwd=ROOT))
    else:
        procs.append(subprocess.Popen([PY, "bluetooth_service.py"], cwd=ROOT))
    if a.sim:
        procs.append(subprocess.Popen([PY, "tools/simulate_vision.py"], cwd=ROOT))
    else:
        cmd = [PY, "vision_service.py"] + (["--video", a.video] if a.video else []) + (["--show"] if a.show else [])
        procs.append(subprocess.Popen(cmd, cwd=ROOT))
    gui = subprocess.Popen([PY, "gui_client.py"], cwd=ROOT)
    try:
        gui.wait()
    except KeyboardInterrupt:
        pass
    finally:
        for p in procs + [gui]:
            p.terminate()


if __name__ == "__main__":
    main()
