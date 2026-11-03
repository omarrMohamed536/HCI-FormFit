"""Socket helpers shared by all FormFit parts.

Follows the Lab 3 chat example: a TCP socket wrapped with ``makefile`` and one
message per line.  Each line is a JSON object, so Python and C# clients can
read it easily (Lab 4 used pickle, which only Python understands).
"""
import json
import socket
import threading
import time

from config import HUB_HOST, HUB_PORT


class Connection:
    """One TCP connection that sends/receives JSON lines (thread safe send)."""

    def __init__(self, sock, addr=None):
        self.sock = sock
        self.addr = addr
        self.role = None
        self._send_lock = threading.Lock()   # Lab 4: lock shared data between threads
        self._reader = sock.makefile("r", encoding="utf-8")
        self.alive = True

    def send(self, msg):
        data = (json.dumps(msg, separators=(",", ":")) + "\n").encode("utf-8")
        try:
            with self._send_lock:
                self.sock.sendall(data)
            return True
        except OSError:
            self.alive = False
            return False

    def messages(self):
        """Yield decoded messages until the peer closes the connection."""
        while self.alive:
            try:
                line = self._reader.readline()
            except (OSError, ValueError):
                break
            if not line:
                break
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue
        self.alive = False

    def close(self):
        self.alive = False
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


def connect(role, host=HUB_HOST, port=HUB_PORT, retries=40, delay=0.5, verbose=True):
    """Connect to the hub and introduce this part of the system by its role."""
    last = None
    for _ in range(retries):
        try:
            soc = socket.socket()
            soc.connect((host, port))
            conn = Connection(soc, (host, port))
            conn.role = role
            conn.send({"type": "hello", "role": role})
            if verbose:
                print(f"[{role}] connected to hub {host}:{port}")
            return conn
        except OSError as exc:
            last = exc
            time.sleep(delay)
    raise ConnectionError(f"[{role}] could not reach hub at {host}:{port}: {last}")
