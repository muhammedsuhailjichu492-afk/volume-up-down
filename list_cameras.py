

from pygrabber.dshow_graph import FilterGraph


def list_devices():
    graph = FilterGraph()
    devices = graph.get_input_devices()

    if not devices:
        print("No camera devices found. Is Iriun Webcam app running on your phone AND on this PC?")
        return

    print("Available camera devices (DirectShow):\n")
    for index, name in enumerate(devices):
        marker = "  <-- likely Iriun Webcam" if "iriun" in name.lower() else ""
        print(f"  Index {index}: {name}{marker}")

    print("\nUse the index shown above (not necessarily 0) as CAMERA_INDEX in gesture_control.py")


if __name__ == "__main__":
    list_devices()
