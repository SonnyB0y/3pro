import cv2
import numpy as np
from picamera2 import Picamera2

# Initialiser CSI-kameraet
picam2 = Picamera2()
config = picam2.create_preview_configuration(
    main={"size": (640, 480), "format": "RGB888"}
)
picam2.configure(config)
picam2.start()

print("CSI-kamera koerer Headless! Foer haanden ind i zonen (Tryk Ctrl+C for at stoppe)...")

try:
    while True:
        rgb_frame = picam2.capture_array()
        frame = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)
        frame = cv2.flip(frame, 1)
        h, w, _ = frame.shape

        # Definer 'spritzonen' nederst i billedet
        zone_top = int(h * 0.5)
        zone_bottom = int(h * 0.95)
        zone_left = int(w * 0.25)
        zone_right = int(w * 0.75)

        # HSV hudfarvedetektion
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        lower_skin = np.array([0, 30, 60], dtype=np.uint8)
        upper_skin = np.array([20, 180, 255], dtype=np.uint8)

        mask = cv2.inRange(hsv, lower_skin, upper_skin)
        mask = cv2.GaussianBlur(mask, (5, 5), 0)

        zone_mask = mask[zone_top:zone_bottom, zone_left:zone_right]
        white_pixels = cv2.countNonZero(zone_mask)

        # Udskriv status i terminalen uden at åbne et vindue
        if white_pixels > 4000:
            print("HAAND DETEKTERET -> DISPENSE! (Klar til at aktivere motor)  ", end="\r")
        else:
            print("Venter paa haand...                                         ", end="\r")

except KeyboardInterrupt:
    print("\nProgram stoppet af bruger.")
finally:
    picam2.stop()