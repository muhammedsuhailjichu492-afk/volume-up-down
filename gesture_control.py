

import math
import time

import cv2
import mediapipe as mp
import numpy as np
import screen_brightness_control as sbc
from ctypes import cast, POINTER
from comtypes import CLSCTX_ALL
from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

# ---------------------------------------------------------------------------
# CONFIG - change CAMERA_INDEX after running list_cameras.py
# ---------------------------------------------------------------------------
CAMERA_INDEX = 0         # <-- set this from list_cameras.py output (Iriun is rarely 0)
FRAME_WIDTH = 960
FRAME_HEIGHT = 540
ROTATION_SENSITIVITY = 1.3   # multiplier on degrees-turned -> % change. Raise for faster response.
MAX_DELTA_PER_FRAME = 25     # caps a single frame's jump (guards against re-detection glitches)
SMOOTHING = 3                # higher = smoother but laggier

# ---------------------------------------------------------------------------
# Audio (volume) setup via pycaw
# ---------------------------------------------------------------------------
try:
    # Newer pycaw (PyPI releases from ~2024 onward): GetSpeakers() returns an
    # AudioDevice wrapper with an .EndpointVolume property already activated.
    volume_ctrl = AudioUtilities.GetSpeakers().EndpointVolume
except AttributeError:
    # Older pycaw (e.g. pycaw==20220416 and earlier): GetSpeakers() returns
    # the raw COM device, which you Activate() yourself.
    devices = AudioUtilities.GetSpeakers()
    interface = devices.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    volume_ctrl = cast(interface, POINTER(IAudioEndpointVolume))

vol_range = volume_ctrl.GetVolumeRange()   # (min_db, max_db, step)
MIN_VOL, MAX_VOL = vol_range[0], vol_range[1]

# ---------------------------------------------------------------------------
# MediaPipe Hands setup
# ---------------------------------------------------------------------------
mp_hands = mp.solutions.hands
mp_draw = mp.solutions.drawing_utils
hands = mp_hands.Hands(
    static_image_mode=False,
    max_num_hands=2,
    min_detection_confidence=0.7,
    min_tracking_confidence=0.7,
)


def open_camera(index: int) -> cv2.VideoCapture:
    """Open camera with DirectShow backend, which is far more reliable on
    Windows for USB/virtual cams like Iriun than the default backend."""
    cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_HEIGHT)

    if not cap.isOpened():
        raise RuntimeError(
            f"Could not open camera index {index}. "
            f"Run list_cameras.py to find the correct index for Iriun Webcam, "
            f"and make sure the Iriun PC client shows 'Connected via USB'."
        )
    return cap


def hand_angle(lm, w, h) -> float:
    """Angle (degrees) of the vector from wrist (landmark 0) to middle-finger
    MCP knuckle (landmark 9). This is stable under rotation because it tracks
    the palm's orientation rather than a pinch distance."""
    wrist = (lm[0].x * w, lm[0].y * h)
    middle_mcp = (lm[9].x * w, lm[9].y * h)
    dx = middle_mcp[0] - wrist[0]
    dy = middle_mcp[1] - wrist[1]
    return math.degrees(math.atan2(-dy, dx))  # -dy so "up" is positive, standard math orientation


def angle_delta(prev_angle: float, curr_angle: float) -> float:
    """Shortest signed difference between two angles, handling the -180/180 wrap."""
    diff = curr_angle - prev_angle
    while diff > 180:
        diff -= 360
    while diff < -180:
        diff += 360
    return diff


def draw_knob(frame, center, angle_deg, radius, color):
    """Draws a small dial at the wrist showing current hand orientation,
    plus CW/CCW arrow hints."""
    cx, cy = center
    end = (
        int(cx + radius * math.cos(math.radians(-angle_deg))),
        int(cy + radius * math.sin(math.radians(-angle_deg))),
    )
    cv2.circle(frame, (cx, cy), radius, color, 2)
    cv2.line(frame, (cx, cy), end, color, 3)
    cv2.circle(frame, (cx, cy), 4, color, cv2.FILLED)


def draw_bar(frame, x, pct, label, color):
    """Draws a vertical level bar with percentage label."""
    top, bottom = 100, 400
    bar_y = int(np.interp(pct, [0, 100], [bottom, top]))

    cv2.rectangle(frame, (x, top), (x + 35, bottom), color, 2)
    cv2.rectangle(frame, (x, bar_y), (x + 35, bottom), color, cv2.FILLED)
    cv2.putText(frame, f"{int(pct)}%", (x - 10, bottom + 30),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
    cv2.putText(frame, label, (x - 20, top - 15),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)


def main():
    cap = open_camera(CAMERA_INDEX)

    # Current accumulated percentage values (persist across frames)
    vol_pct = 50.0
    bright_pct = sbc.get_brightness()[0] if sbc.get_brightness() else 50.0

    # Smoothed (displayed/applied) values, eased toward the accumulated targets
    smoothed_vol = vol_pct
    smoothed_bright = bright_pct

    # Last-seen angle per hand, used to compute frame-to-frame rotation delta.
    # Cleared whenever a hand disappears so re-appearing doesn't cause a jump.
    prev_angles = {"Left": None, "Right": None}

    prev_time = 0

    print("Gesture control running. Rotate RIGHT hand for volume, LEFT hand for brightness.")
    print("Press 'q' in the window to quit.")

    while True:
        success, frame = cap.read()
        if not success or frame is None:
            print("Warning: empty frame received from camera, skipping...")
            continue

        frame = cv2.flip(frame, 1)  # mirror for natural interaction
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        result = hands.process(rgb)

        seen_this_frame = {"Left": False, "Right": False}

        if result.multi_hand_landmarks and result.multi_handedness:
            for hand_landmarks, handedness in zip(
                result.multi_hand_landmarks, result.multi_handedness
            ):
                label = handedness.classification[0].label  # "Left" or "Right"
                # Note: MediaPipe labels are from the camera's (mirrored) perspective,
                # which after cv2.flip matches the user's actual left/right hand.
                seen_this_frame[label] = True

                h, w, _ = frame.shape
                lm = hand_landmarks.landmark

                curr_angle = hand_angle(lm, w, h)
                wrist_px = (int(lm[0].x * w), int(lm[0].y * h))

                mp_draw.draw_landmarks(frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)

                prev_angle = prev_angles[label]
                if prev_angle is not None:
                    delta = angle_delta(prev_angle, curr_angle)
                    delta = float(np.clip(delta, -MAX_DELTA_PER_FRAME, MAX_DELTA_PER_FRAME))
                    change = delta * ROTATION_SENSITIVITY

                    if label == "Right":
                        vol_pct = float(np.clip(vol_pct + change, 0, 100))
                    elif label == "Left":
                        bright_pct = float(np.clip(bright_pct + change, 0, 100))

                    knob_color = (0, 255, 0) if label == "Right" else (0, 215, 255)
                    draw_knob(frame, wrist_px, curr_angle, 55, knob_color)
                    arrow = "CW +" if change > 0.05 else ("CCW -" if change < -0.05 else "")
                    if arrow:
                        cv2.putText(frame, arrow, (wrist_px[0] - 20, wrist_px[1] + 75),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.6, knob_color, 2)

                prev_angles[label] = curr_angle

        # Reset stored angle for any hand not seen this frame, so it doesn't
        # jump when it reappears at a different orientation.
        for hand_label in ("Left", "Right"):
            if not seen_this_frame[hand_label]:
                prev_angles[hand_label] = None

        # Ease displayed/applied values toward the accumulated targets
        smoothed_vol += (vol_pct - smoothed_vol) / SMOOTHING
        smoothed_bright += (bright_pct - smoothed_bright) / SMOOTHING

        vol_db = np.interp(smoothed_vol, [0, 100], [MIN_VOL, MAX_VOL])
        volume_ctrl.SetMasterVolumeLevel(vol_db, None)
        sbc.set_brightness(int(smoothed_bright))

        draw_bar(frame, 50, smoothed_bright, "BRIGHT", (0, 215, 255))
        draw_bar(frame, frame.shape[1] - 90, smoothed_vol, "VOLUME", (0, 255, 0))

        curr_time = time.time()
        fps = 1 / (curr_time - prev_time) if prev_time else 0
        prev_time = curr_time
        cv2.putText(frame, f"FPS: {int(fps)}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 255, 255), 2)

        cv2.imshow("Gesture Brightness & Volume Control", frame)

        if cv2.waitKey(1) & 0xFF == ord('q'):
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
