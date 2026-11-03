"""Bluetooth service: discover nearby devices and identify the user (Lab 3 topic).

Each tester registers their phone's Bluetooth address in data/users.json.
The service scans repeatedly; when a registered device is in range the hub
receives its user ID, and the context engine loads that user's profile
(name, language, level, goal, equipment, limitations, history).

Backends (first one that is installed is used):
  pybluez  classic discovery: bluetooth.discover_devices(lookup_names=True)
  bleak    Bluetooth Low Energy scan with RSSI (pip install bleak, works on Windows)
  simulate --simulate AA:BB:CC:DD:EE:01 [more addresses]   (demo without hardware)

  python bluetooth_service.py --list            # print nearby devices to register them
  python bluetooth_service.py                   # run and report to the hub
"""
import argparse
import asyncio
import time

from config import BT_SCAN_SECONDS, HUB_HOST, HUB_PORT
from context_engine import ContextEngine


def scan_pybluez(seconds):
    import bluetooth                      # PyBluez
    found = bluetooth.discover_devices(duration=seconds, lookup_names=True, flush_cache=True)
    return [{"addr": addr.upper(), "name": name, "rssi": None} for addr, name in found]


def scan_bleak(seconds):
    from bleak import BleakScanner

    async def run():
        res = await BleakScanner.discover(timeout=seconds, return_adv=True)
        return [{"addr": d.address.upper(), "name": d.name or adv.local_name,
                 "rssi": adv.rssi} for d, adv in res.values()]
    return asyncio.run(run())


def pick_backend(name):
    if name in ("pybluez", "auto"):
        try:
            import bluetooth  # noqa: F401
            return "pybluez", scan_pybluez
        except ImportError:
            if name == "pybluez":
                raise
    if name in ("bleak", "auto"):
        try:
            import bleak  # noqa: F401
            return "bleak", scan_bleak
        except ImportError:
            if name == "bleak":
                raise
    raise SystemExit("No Bluetooth library found. pip install pybluez  (or)  pip install bleak,"
                     " or run with --simulate <address>.")


def choose_user(devices, engine):
    """All registered users in range, strongest signal (closest) first.

    Returns (best_user_id, best_device, candidate_user_ids).  When more than one
    registered phone is in range the GUI lets the person pick who is training.
    """
    known = []
    for d in devices:
        uid = engine.user_for_address(d["addr"])
        if uid:
            known.append((d["rssi"] if d["rssi"] is not None else -50, uid, d))
    if not known:
        return None, None, []
    known.sort(key=lambda k: -k[0])
    cands = []
    for _, uid, _ in known:
        if uid not in cands:
            cands.append(uid)
    return known[0][1], known[0][2], cands


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", default="auto", choices=["auto", "pybluez", "bleak"])
    ap.add_argument("--list", action="store_true", help="only list nearby devices")
    ap.add_argument("--simulate", nargs="*", metavar="ADDR",
                    help="pretend these addresses are in range (cycles through them)")
    ap.add_argument("--seconds", type=int, default=BT_SCAN_SECONDS)
    ap.add_argument("--host", default=HUB_HOST)
    ap.add_argument("--port", type=int, default=HUB_PORT)
    ap.add_argument("--data", help="data folder with users.json (default: ./data)")
    a = ap.parse_args()
    engine = ContextEngine(a.data) if a.data else ContextEngine()

    if a.simulate is not None:
        backend = "simulate"
        addrs = [x.upper() for x in a.simulate] or ["AA:BB:CC:DD:EE:01"]

        def scan(seconds):
            time.sleep(min(seconds, 2))         # every simulated phone is in range at once
            return [{"addr": ad, "name": "simulated phone", "rssi": -45 - 10 * i}
                    for i, ad in enumerate(addrs) if ad != "NONE"]
    else:
        backend, scan = pick_backend(a.backend)

    if a.list:
        print(f"Scanning {a.seconds}s with {backend} ...")
        for d in scan(a.seconds):
            uid = engine.user_for_address(d["addr"])
            print(f"{d['addr']}  rssi={d['rssi']}  name={d['name']}  user={uid or '-'}")
        return

    from protocol import connect
    conn = connect("bluetooth", a.host, a.port)
    print(f"[bluetooth] backend={backend}; {len(engine.users)} registered users")
    while conn.alive:
        try:
            devices = scan(a.seconds)
        except Exception as exc:                    # adapter off, permission denied, ...
            print("[bluetooth] scan failed:", exc)
            devices = []
            time.sleep(2)
        uid, dev, cands = choose_user(devices, engine)
        conn.send({"type": "bt_scan", "user_id": uid, "device": dev, "candidates": cands,
                   "count": len(devices), "backend": backend})
        print(f"[bluetooth] {len(devices)} devices, registered in range={cands or 'none'}")


if __name__ == "__main__":
    main()
