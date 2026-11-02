import cv2
import time
import numpy as np
from picamera2 import Picamera2
from flask import Flask, Response
from gpiozero import AngularServo

app = Flask(__name__)

# 1. Opsætning af servomotor (MG90S på GPIO 18)
servo = AngularServo(18, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)
servo.angle = 0  

# 2. Start kameraet
picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"})
picam2.configure(config)
picam2.start()

første_frame = None
sidste_pumpe_tid = 0

def aktiver_pumpe():
    print("Aktiv bevægelse fundet! Pumper sprit...")
    servo.angle = 90  # Tryk ned
    time.sleep(0.5)
    servo.angle = 0   # Tilbage
    time.sleep(0.5)

def hent_billeder():
    global første_frame, sidste_pumpe_tid
    
    try:
        while True:
            rgb_frame = picam2.capture_array()
            bgr_frame = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)
            
            # --- TRIN 1: Bevægelsesanalyse (Primær udløser) ---
            gray = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2GRAY)
            gray = cv2.GaussianBlur(gray, (21, 21), 0)
            
            if første_frame is None:
                første_frame = gray
                continue
                
            # Beregn forskel fra forrige frame
            delta_frame = cv2.absdiff(første_frame, gray)
            første_frame = gray  # Opdater baggrunden løbende
            
            _, thresh = cv2.threshold(delta_frame, 25, 255, cv2.THRESH_BINARY)
            
            # --- TRIN 2: Løst hudfarve-filter (Sikkerhedsnet) ---
            hsv = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2HSV)
            lower_skin = np.array([0, 15, 40], dtype=np.uint8)
            upper_skin = np.array([30, 255, 255], dtype=np.uint8)
            skin_mask = cv2.inRange(hsv, lower_skin, upper_skin)
            
            # Kombinér: Kræv bevægelse i et område med nogenlunde hudfarve
            bevægelse_i_hud = cv2.bitwise_and(thresh, thresh, mask=skin_mask)
            aktiv_score = np.sum(bevægelse_i_hud) / 255
            
            status_tekst = f"Bevægelses-score: {int(aktiv_score)}"
            status_farve = (0, 0, 255)  # Rød
            
            nu = time.time()
            # Justér tærskelværdien (f.eks. 3000) hvis den skal være mere eller mindre følsom
            if aktiv_score > 3000 and (nu - sidste_pumpe_tid > 4.0):
                status_tekst = "SPRIT PUMPES!"
                status_farve = (0, 255, 0)  # Grøn
                aktiver_pumpe()
                sidste_pumpe_tid = time.time()
            elif aktiv_score > 1500:
                status_tekst = "Registrerer bevægelse..."
                status_farve = (0, 255, 255) # Gul

            cv2.putText(bgr_frame, status_tekst, (30, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.7, status_farve, 2)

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
        print("Bevægelses-pumpe test kører! Åbn http://<din-pi-ip>:5000")
        app.run(host='0.0.0.0', port=5000, threaded=True)
    finally:
        picam2.stop()
        servo.detach()
        print("System stoppet.")