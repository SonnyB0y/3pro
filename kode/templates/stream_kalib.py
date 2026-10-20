import cv2
import mediapipe as mp
from picamera2 import Picamera2
from flask import Flask, Response

app = Flask(__name__)

# Klargør MediaPipe Hand Tracking
mp_hands = mp.solutions.hands
mp_drawing = mp.solutions.drawing_utils
hands = mp_hands.Hands(static_image_mode=False, max_num_hands=2, min_detection_confidence=0.6)

# Start CSI-kameraet via Picamera2
picam2 = Picamera2()
config = picam2.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"})
picam2.configure(config)
picam2.start()

def generer_frames():
    """Henter billeder, tegner MediaPipe-skelet og konverterer til web-stream."""
    while True:
        rgb_frame = picam2.capture_array()
        results = hands.process(rgb_frame)
        
        # Konverter til BGR så farverne vises korrekt i billedet
        bgr_frame = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2BGR)

        if results.multi_hand_landmarks:
            h, w, _ = bgr_frame.shape
            for hand_landmarks in results.multi_hand_landmarks:
                mp_drawing.draw_landmarks(bgr_frame, hand_landmarks, mp_hands.HAND_CONNECTIONS)
                
                # Aflæs spidsen af pegefingeren (Landmark 8) og skriv det på skærmen
                pegefinger_y = int(hand_landmarks.landmark[8].y * h)
                cv2.putText(bgr_frame, f"Kalibrering Y: {pegefinger_y}", (30, 50), 
                            cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2)

        # Komprimer billedet til JPEG for at kunne sende det over netværket
        ret, buffer = cv2.imencode('.jpg', bgr_frame)
        frame = buffer.tobytes()

        # Yield i det rigtige HTTP-format til streaming (MJPEG)
        yield (b'--frame\r\n'
               b'Content-Type: image/jpeg\r\n\r\n' + frame + b'\r\n')

@app.route('/')
def index():
    # Returnerer streamen når man besøger adressen
    return Response(generer_frames(), mimetype='multipart/x-mixed-replace; boundary=frame')

if __name__ == '__main__':
    # Lytter på alle netværksgrænseflader (0.0.0.0) på port 5000
    print("Starter webserver... Gå til http://<din-pi-ip>:5000 i din browser på PC'en.")
    app.run(host='0.0.0.0', port=5000, threaded=True)