"""Shared settings for every FormFit process (hub, vision, Bluetooth, GUI)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
TEMPLATE_DIR = ROOT / "templates"
SHOT_DIR = ROOT / "screenshots"

# Socket hub (Lab 3/4: one TCP server, several clients, one thread per client)
HUB_HOST = "127.0.0.1"
HUB_PORT = 65434          # same port number used in the Lab 3/4 notebooks

# Interaction timing (taken from the Phase I gesture vocabulary)
HOLD_SECONDS = 2.0        # palm / thumbs-up / crossed arms must be held 2 s
COUNTDOWN_SECONDS = 3     # position check and recovery countdown
TRACKING_LOST_AFTER = 0.8 # seconds without a valid body view before S09
REACQUIRE_STABLE = 1.0    # seconds of stable view before recovery countdown

# Vision
CAMERA_INDEX = 0          # Windows laptop camera = 0 (Lab 5 note)
POSE_SEND_HZ = 15
FRAME_SEND_HZ = 8
FRAME_WIDTH = 480         # preview frames streamed to the GUI

# Bluetooth
BT_SCAN_SECONDS = 6
BT_MISSES_BEFORE_LEAVE = 2

# GUI (Figma frames are 1440 x 900)
DESIGN_W, DESIGN_H = 1440, 900
WINDOW_W, WINDOW_H = 1280, 800
