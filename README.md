# Gesture Brightness & Volume Control

Control system volume and screen brightness with hand pinch gestures, using your
phone as the camera (via Iriun Webcam over USB) since the laptop's built-in
webcam is dead.

## Setup

1. **Connect your phone camera:**
   - Install the Iriun Webcam app on your phone.
   - Install the Iriun Webcam PC client on Windows.
   - Plug the phone in via USB cable and set the PC client to **USB mode**
     (more stable and lower latency than WiFi mode).

2. **Find the correct camera index** (important — your dead built-in cam can
   still occupy index 0 as a phantom device):
   ```powershell
   python -m pip install pygrabber
   python list_cameras.py
   ```
   Note the index next to "Iriun Webcam" in the printed list.

3. **Install dependencies:**
   ```powershell
   python -m pip install -r requirements.txt
   ```

4. **Set the camera index** in `gesture_control.py`:
   ```python
   CAMERA_INDEX = 1   # replace with whatever list_cameras.py showed you
   ```

5. **Run it:**
   ```powershell
   python gesture_control.py
   ```

## Controls

| Hand  | Controls   | Gesture                                   |
|-------|------------|--------------------------------------------|
| Right | Volume     | Rotate hand clockwise = up, counter-clockwise = down |
| Left  | Brightness | Rotate hand clockwise = up, counter-clockwise = down |

Think of it like turning an invisible knob: hold your hand open facing the
camera and twist your wrist/forearm. A small dial is drawn at your wrist
showing the tracked angle, with a "CW +" / "CCW -" label while you're actively
turning it.

Press `q` in the video window to quit.

## Tuning

- `ROTATION_SENSITIVITY` in `gesture_control.py` controls how many percentage
  points change per degree rotated. Raise it for a faster response, lower it
  for finer control.
- `MAX_DELTA_PER_FRAME` caps how much a single frame's rotation can move the
  value — this guards against big jumps if MediaPipe briefly loses/reacquires
  the hand.
- `SMOOTHING` controls how jittery vs. laggy the response is (higher = smoother).

## Troubleshooting

- **"Could not open camera index N"** — run `list_cameras.py` again; the index
  can shift if you reconnect the phone or restart the Iriun client.
- **Blank/zero frames** — this matches the issue you hit before with Iriun +
  OpenCV. Fixes that worked previously:
  - Use `cv2.CAP_DSHOW` explicitly (already done in this script).
  - Make sure the Iriun PC client window shows an active preview *before*
    starting this script.
  - Lower `FRAME_WIDTH`/`FRAME_HEIGHT` if the resolution is unsupported.
- **Volume doesn't change** — pycaw needs to run with normal (non-elevated)
  permissions typically; if it errors on `Activate`, try running the terminal
  as Administrator once.
- **Brightness doesn't change** — `screen_brightness_control` requires the
  display to support DDC/CI or WMI brightness control; on laptops this is
  usually fine, but external monitors sometimes need it enabled in monitor
  settings.
