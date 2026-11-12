"""Kamera til Pi'en: Pi Camera (CSI) via picamera2, ellers USB-webcam via OpenCV.
Samme grænseflade begge steder: cam = open_camera(); ok, frame = cam.read(); cam.release()
frame er et BGR-billede (som OpenCV forventer)."""
import cv2

WIDTH, HEIGHT = 640, 480


class _PiCam:
    def __init__(self):
        from picamera2 import Picamera2
        self.cam = Picamera2()
        cfg = self.cam.create_video_configuration(
            main={"size": (WIDTH, HEIGHT), "format": "RGB888"})  # RGB888 = BGR-rækkefølge i hukommelsen
        self.cam.configure(cfg)
        self.cam.start()
        try:  # Camera Module 3 har autofokus: kontinuerlig
            self.cam.set_controls({"AfMode": 2})
        except Exception:
            pass

    def read(self):
        try:
            return True, self.cam.capture_array()
        except Exception:
            return False, None

    def release(self):
        try:
            self.cam.stop()
            self.cam.close()
        except Exception:
            pass


class _UsbCam:
    def __init__(self):
        self.cap = cv2.VideoCapture(0)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
        if not self.cap.isOpened():
            raise RuntimeError("Intet kamera fundet")

    def read(self):
        return self.cap.read()

    def release(self):
        self.cap.release()


def open_camera():
    try:
        return _PiCam()
    except Exception as e:
        print("Pi Camera ikke brugt (", e, ") - prøver USB-webcam")
        return _UsbCam()
