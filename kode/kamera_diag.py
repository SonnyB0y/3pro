"""Måler hud- og bevægelsesprocenter fra kameraet, så grænserne i vision.py kan vælges ud fra data.
Kør to gange: 1) hænder helt stille foran kameraet, 2) hænder der gnider. Billeder gemmes aldrig.
Brug: python3 kamera_diag.py [sekunder]   (standard 12)"""
import sys, time
import cv2
import numpy as np
from kamera import open_camera
import vision

SEK = float(sys.argv[1]) if len(sys.argv) > 1 else 12.0
cap = open_camera()
prev = None
start = time.time()
print("tid_s  hud_pct  bevaegelse_pct  (grænse: hud > %.0f pct, bevægelse > %.0f pct)" % (vision.SKIN_MIN_FRAC * 100, vision.MOVE_MIN * 100))
try:
    while time.time() - start < SEK:
        ok, frame = cap.read()
        if not ok:
            break
        small = cv2.resize(frame, (320, 240))
        ycrcb = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2YCrCb)
        mask = cv2.inRange(ycrcb, vision.SKIN_LO, vision.SKIN_HI)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, vision.KERNEL)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, vision.KERNEL)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        clean = np.zeros_like(mask)
        for c in contours:
            if cv2.contourArea(c) > 800:
                cv2.drawContours(clean, [c], -1, 255, -1)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        skin_px = cv2.countNonZero(clean)
        hud = 100.0 * skin_px / clean.size
        bev = 0.0
        if skin_px and prev is not None:
            d = cv2.absdiff(gray, prev)
            _, d = cv2.threshold(d, 15, 255, cv2.THRESH_BINARY)
            bev = 100.0 * cv2.countNonZero(cv2.bitwise_and(d, clean)) / skin_px
        prev = gray
        print("%5.1f  %5.1f  %10.1f" % (time.time() - start, hud, bev))
finally:
    cap.release()
