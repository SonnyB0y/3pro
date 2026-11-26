"""Hudfarve- og bevægelsesdetektion med OpenCV (ingen hardware, så den kan testes på en almindelig computer).
Billeder analyseres kun i hukommelsen og gemmes aldrig (GDPR)."""
import cv2
import numpy as np

# Hånddetektion i kamerabilledet
SKIN_MIN_FRAC = 0.04      # min. andel af billedet der skal være hud (hænder i billedet)
MOVE_MIN = 0.25          # kalibreret 26/11 med kamera_diag.py: stille hånd <= 1 %, hånd der justeres op til 17 %, gnidning typisk 50-90 %; min. andel af hudpixels, der ændrer sig mellem frames
SKIN_LO = (0, 133, 77)    # YCrCb nedre grænse for hud
SKIN_HI = (255, 173, 127) # YCrCb øvre grænse for hud

KERNEL = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))


def is_rubbing(frame, prev_gray):
    """Ren OpenCV: hudfarve-segmentering + bevægelse inde i hudområdet.
    Gnidning = hænder (stort hudområde) i billedet, og hudområdet bevæger sig."""
    small = cv2.resize(frame, (320, 240))
    ycrcb = cv2.cvtColor(cv2.GaussianBlur(small, (5, 5), 0), cv2.COLOR_BGR2YCrCb)
    mask = cv2.inRange(ycrcb, SKIN_LO, SKIN_HI)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, KERNEL)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, KERNEL)

    # behold kun store sammenhængende områder (fjerner støj)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    clean = np.zeros_like(mask)
    for c in contours:
        if cv2.contourArea(c) > 800:
            cv2.drawContours(clean, [c], -1, 255, -1)

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    skin_px = cv2.countNonZero(clean)
    present = skin_px / clean.size > SKIN_MIN_FRAC
    moving = False
    if present and prev_gray is not None:
        diff = cv2.absdiff(gray, prev_gray)
        _, diff = cv2.threshold(diff, 15, 255, cv2.THRESH_BINARY)
        moving = cv2.countNonZero(cv2.bitwise_and(diff, clean)) / skin_px > MOVE_MIN
    return bool(present and moving), gray