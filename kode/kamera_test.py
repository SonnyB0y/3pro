"""Kalibrering af gnidningsregistrering. Kør: python3 kamera_test.py [sekunder]
Bruger samme logik og grænser som main.py. Udskriver hud-andel og bevægelse hver halve sekund
og gemmer kalibrering.jpg (original til venstre, hudmaske til højre)."""
import sys
import time

import cv2
import numpy as np

SKIN_LO = (0, 133, 77)
SKIN_HI = (255, 173, 127)
SKIN_MIN_FRAC = 0.04
MOVE_MIN = 0.06
KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))

secs = float(sys.argv[1]) if len(sys.argv) > 1 else 20
from kamera import open_camera
cap = open_camera()
prev, t0, last_print, best = None, time.time(), 0, None
print("Hold hænderne frem og gnid dem. Tryk Ctrl+C for at stoppe.\n")
print(" hud%  bevæg%  rubbing")
while time.time() - t0 < secs:
    ok, frame = cap.read()
    if not ok:
        print("Kunne ikke læse fra kameraet")
        break
    small = cv2.resize(frame, (320, 240))
    ycrcb = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2YCrCb)
    mask = cv2.inRange(ycrcb, SKIN_LO, SKIN_HI)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, KERNEL)
    cs, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    clean = np.zeros_like(mask)
    for c in cs:
        if cv2.contourArea(c) > 800:
            cv2.drawContours(clean, [c], -1, 255, -1)
    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    skin_px = cv2.countNonZero(clean)
    skin = skin_px / clean.size
    move = 0.0
    if skin_px and prev is not None:
        d = cv2.threshold(cv2.absdiff(gray, prev), 15, 255, cv2.THRESH_BINARY)[1]
        move = cv2.countNonZero(cv2.bitwise_and(d, clean)) / skin_px
    prev = gray
    rub = skin > SKIN_MIN_FRAC and move > MOVE_MIN
    if best is None or skin > best[0]:
        best = (skin, np.hstack([small, cv2.cvtColor(clean, cv2.COLOR_GRAY2BGR)]))
    if time.time() - last_print > 0.5:
        last_print = time.time()
        print(f"{skin*100:5.1f}  {move*100:6.1f}  {'JA' if rub else '-'}")
cap.release()
if best:
    cv2.imwrite("kalibrering.jpg", best[1])
    print("\nGemt kalibrering.jpg (billedet med mest hud)")
