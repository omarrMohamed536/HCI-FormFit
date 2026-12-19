# Bluetooth: what works on Apple and Android

## What the code does

`bluetooth_service.py` scans for nearby devices every few seconds. If a device's address
matches a `bt_addresses` entry in `data/users.json`, that user is logged in on the
Welcome screen. Two or more registered phones in range trigger the on-screen picker
"Who is training?".

## The problem

Modern phones do not show a fixed address:

- **iPhone** uses a random private BLE address that changes about every 15 minutes.
  Classic Bluetooth discovery (PyBluez) does not see an iPhone at all.
- **Android** (recent versions) also randomises the BLE address by default.

So a MAC address registered once will stop matching after a while, and the user
silently stays a guest. This affects Apple and Android equally.

## Check it yourself

```
venv\Scripts\python.exe bluetooth_service.py --check
```

Each device is printed with its address type:

- `changing (random private, likely a phone)`: the address changes, so do not register it.
- `fixed or static (stable)`: earbuds, trackers, beacons. Safe to register.

If a registered user shows `changing`, the report prints a WARNING.

On the current `data/users.json`, the address `60:c7:be:dc:fd:02` (Ibrahim) has the
changing pattern, so that login will fail after a while.

## Simple methods that work on both Apple and Android

Use one of these, in this order of reliability:

1. **On-screen pick (already built, works everywhere).** Swipe to choose your name and
   hold thumbs-up. Needs no phone pairing at all. This is the default for the demo.
2. **Register a fixed Bluetooth device** you already own, such as earbuds or a fitness
   tracker that keeps its address. Put its address in `bt_addresses`. Run `--check`
   first to confirm it is `fixed`.
3. **Cheap BLE tag** (a few dollars) with a fixed address, one per user. Works with
   any phone and any laptop.

Not recommended: registering a phone's address directly. It works for a day or two,
then breaks.

## Earbuds for spoken cues

Spoken cues use the laptop's default audio output. If Bluetooth earbuds are the default
output in Windows Sound settings, the cues play in the earbuds. Check that the
earbuds are selected as the output before starting a session.

## Commands

```
venv\Scripts\python.exe bluetooth_service.py --check          # diagnose the adapter and devices
venv\Scripts\python.exe bluetooth_service.py --list           # list devices and registration
venv\Scripts\python.exe bluetooth_service.py --check --backend bleak --seconds 10
```
