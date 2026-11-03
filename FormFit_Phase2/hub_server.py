"""FormFit hub: the socket server that connects every part of the project.

    vision_service.py  --pose / rep / frame-->  HUB  --state / frame-->  gui_client.py
    bluetooth_service.py --bt_scan----------->       <--key (fallback)--
                         <--set_mode (workout/nav)--

Lab 4 ideas used here: a listening socket, one thread per client, a Lock that
protects the shared session, and a background ticker thread.
"""
import argparse
import socket
import threading
import time

from config import HUB_HOST, HUB_PORT
from protocol import Connection
from context_engine import ContextEngine
from session import Session


class Hub:
    def __init__(self, host=HUB_HOST, port=HUB_PORT, engine=None, verbose=True):
        self.host, self.port = host, port
        self.engine = engine or ContextEngine()
        self.session = Session(self.engine)
        self.lock = threading.Lock()
        self.clients = []
        self.running = False
        self.verbose = verbose
        self.last_frame = None
        self.server = None

    def log(self, *a):
        if self.verbose:
            print("[hub]", *a, flush=True)

    # ------------------------------------------------------------- networking
    def start(self):
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind((self.host, self.port))
        self.server.listen(5)
        self.running = True
        threading.Thread(target=self._accept_loop, daemon=True).start()
        threading.Thread(target=self._ticker, daemon=True).start()
        self.log(f"listening on {self.host}:{self.port}")

    def stop(self):
        self.running = False
        for c in list(self.clients):
            c.close()
        try:
            self.server.close()
        except OSError:
            pass

    def _accept_loop(self):
        while self.running:
            try:
                sock, addr = self.server.accept()
            except OSError:
                break
            conn = Connection(sock, addr)
            threading.Thread(target=self._client_loop, args=(conn,), daemon=True).start()

    def _client_loop(self, conn):
        with self.lock:
            self.clients.append(conn)
        try:
            for msg in conn.messages():
                self.handle(conn, msg)
        finally:
            with self.lock:
                if conn in self.clients:
                    self.clients.remove(conn)
                if conn.role == "vision":
                    self.session.vision_online = False
                if conn.role == "bluetooth":
                    self.session.bt_online = False
            self.log(f"{conn.role or conn.addr} disconnected")

    def send_role(self, role, msg):
        for c in list(self.clients):
            if c.role == role:
                c.send(msg)

    # --------------------------------------------------------------- messages
    def handle(self, conn, msg):
        t = msg.get("type")
        if t == "hello":
            conn.role = msg.get("role")
            self.log(f"{conn.role} connected from {conn.addr}")
            if conn.role == "vision":
                with self.lock:
                    s = self.session
                    conn.send({"type": "set_mode",
                               "mode": "workout" if s.screen in ("S07", "S08") else "nav",
                               "exercise": s.exercise, "reset": True})
            return
        if t == "frame":                       # forward camera preview to the GUI
            self.send_role("gui", msg)
            return
        with self.lock:
            s = self.session
            if t == "pose":
                s.on_pose(msg)
            elif t == "rep":
                s.on_rep(msg)
                self.log(f"rep {s.reps}: {msg.get('label')} score={msg.get('score')} cue={msg.get('cue')}")
            elif t == "bt_scan":
                before = s.user_id
                s.on_bluetooth(msg.get("user_id"), msg.get("candidates"))
                if s.user_id != before:
                    self.log(f"user context -> {s.user_id}")
            elif t == "key":                   # keyboard fallback from the GUI (testing)
                s.on_command(msg.get("action"))
            elif t == "gesture_test":          # simulator: hold a gesture
                s.gesture = msg.get("gesture")

    def _ticker(self):
        last_screen = None
        while self.running:
            with self.lock:
                s = self.session
                s.tick()
                snap = s.snapshot()
                out, s.outbox = s.outbox, []
            for m in out:
                self.send_role("vision", m)
            self.send_role("gui", snap)
            if snap["screen"] != last_screen:
                self.log(f"screen -> {snap['screen']} {snap['screen_name']}")
                last_screen = snap["screen"]
            time.sleep(0.1)


def main():
    ap = argparse.ArgumentParser(description="FormFit socket hub")
    ap.add_argument("--host", default=HUB_HOST)
    ap.add_argument("--port", type=int, default=HUB_PORT)
    a = ap.parse_args()
    hub = Hub(a.host, a.port)
    hub.start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        hub.stop()


if __name__ == "__main__":
    main()
