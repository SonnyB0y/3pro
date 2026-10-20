import cv2
import time
import numpy as np
from picamera2 import Picamera2
from flask import Flask, Response

app = Flask(__name__)

# 1. Start kameraet
picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"})
picam2.configure(config)
picam2.start()

# Til bevægelsesanalyse
første_frame = None
sidste_tid = time.time()
gnide_tæller = 0  # Tæller sekunder med aktiv hand-gnidning

def hent_billeder():
    global første_frame, gnide_tæller
    
    try:
        while True:
            # Hent billede fra kameraet (RGB)
            rgb_frame = picam2.capture_array()
            
            # Konverter fra RGB til BGR til OpenCV
            bgr_frame = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)
            
            # --- TRIN 1: Hudfarve-detektion (HSV) ---
            hsv = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2HSV)
            
            # Definér HSV-interval for hudfarver (skal evt. finjusteres efter belysning)
            lower_skin = np.array([0, 20, 70], dtype=np.uint8)
            upper_skin = np.array([20, 255, 255], dtype=np.uint8)
            
            skin_mask = cv2.inRange(hsv, lower_skin, upper_skin)
            
            # Fjern støj med morfologiske operationer
            kernel = np.ones((3,3), np.uint8)
            skin_mask = cv2.dilate(skin_mask, kernel, iterations=2)
            skin_mask = cv2.GaussianBlur(skin_mask, (5,5), 0)
            
            # Find konturer for hænder/hud i billedet
            contours, _ = cv2.findContours(skin_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            
            hænder_fundet = False
            for c in contours:
                if cv2.contourArea(c) > 3000:  # Ignorer små hud-ting (f.eks. næse/ansigt hvis for tæt på)
                    x, y, w, h = cv2.boundingRect(c)
                    # Tegn boks omkring hænderne
                    cv2.rectangle(bgr_frame, (x, y), (x+w, y+h), (0, 255, 0), 2)
                    cv2.putText(bgr_frame, "Hand fundet", (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
                    hænder_fundet = True

            # --- TRIN 2: Bevægelsesanalyse (Gnidning) ---
            # Vi bruger gråtoner og absolut forskel til at måle bevægelse
            gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (21, 21), 0)
            
            if første_frame is None:
                første_frame = gray
                continue
                
            # Beregn forskel fra forrige frame
            delta_frame = cv2.absdiff(første_frame, gray)
            første_frame = gray  # Opdater til næste iteration
            
            thresh = cv2.threshold(delta_frame, 25, 255, cv2.THRESH_BINARY)[1]
            
            # Tjek om der er bevægelse INDE i hud-området (hånd-gnidning)
            bevægelse_i_hud = cv2.bitwise_and(thresh, thresh, mask=skin_mask)
            bevægelses_score = np.sum(bevægelse_i_hud) / 255 # Antal ændrede pixels
            
            status_tekst = "Venter paa handvask..."
            status_farve = (0, 0, 255)  # Rød
            
            # Hvis der er hænder OG høj bevægelse (gnidning)
            if hænder_fundet and bevægelses_score > 1500:
                gnide_tæller += 1
                status_tekst = f"Gnider hænder! ({gnide_tæller})"
                status_farve = (0, 255, 255) # Gul
                
                if gnide_tæller > 50: # Godkendt efter ca. 2-3 sekunders gnidning
                    status_tekst = "HYGIEJNE GODKENDT!"
                    status_farve = (0, 255, 0) # Grøn
            else:
                # Sæt gradvist tælleren ned, hvis man stopper med at gnide
                if gnide_tæller > 0:
                    gnide_tæller -= 1

            # Vis status på skærmen
            cv2.putText(bgr_frame, status_tekst, (30, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, status_farve, 2)

            # Kod billedet til JPEG til streaming
            ret, buffer = cv2.imencode('.jpg', bgr_frame, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
            if not ret:
                continue

            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + buffer.tobytes() + b'\r\n')
            
            time.sleep(0.02)
            
    except GeneratorExit:
        print("Klient afbrød forbindelsen.")

@app.route('/')
def index():
    return Response(hent_billeder(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == '__main__':
    try:
        print("Hygiejne-scanner kører! Åbn http://<din-pi-ip>:5000 i din browser.")
        app.run(host='0.0.0.0', port=5000, threaded=True)
    finally:
        picam2.stop()
        print("Kamera stoppet.")