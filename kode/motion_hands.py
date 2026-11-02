import time
from gpiozero import DistanceSensor, AngularServo

# 1. Opsætning af HC-SR04 ultralydssensor
# Juster pin-numre efter hvordan du har forbundet den (her bruges BCM numre)
# ADVARSEL: Husk spændingsdeler (modstande) på Echo-benet!
trigger_pin = 23
echo_pin = 24
sensor = DistanceSensor(echo=echo_pin, trigger=trigger_pin, max_distance=1.0)

# 2. Opsætning af MG90S servomotor på GPIO 18
servo = AngularServo(18, min_angle=0, max_angle=180, min_pulse_width=0.0005, max_pulse_width=0.0024)
servo.angle = 0  # Startposition (hvile)

sidste_pumpe_tid = 0
UDLØSNINGS_AFSTAND = 0.12  # 12 cm (juster efter behov)

def aktiver_pumpe():
    print("Hånd registreret af sensor! Pumper sprit...")
    servo.angle = 90  # Tryk ned på pumpen
    time.sleep(0.5)
    servo.angle = 0   # Tilbage til hvile
    time.sleep(0.5)

print("HC-SR04 hygiejne-sensor klar! Hold hånden tæt på for at pumpe.")

try:
    while True:
        # Hent afstanden i meter (f.eks. 0.15 = 15 cm)
        afstand = sensor.distance
        
        # Udskriv afstanden løbende (fint til terminal-debugging)
        print(f"Afstand: {afstand * 100:.1f} cm")
        
        nu = time.time()
        
        # Hvis hånden er tættere på end 12 cm, og der er gået mindst 4 sekunder siden sidst:
        if afstand < UDLØSNINGS_AFSTAND and (nu - sidste_pumpe_tid > 4.0):
            aktiver_pumpe()
            sidste_pumpe_tid = time.time()
            
        time.sleep(0.1) # Lidt pause så CPU'en ikke kører 100%

except KeyboardInterrupt:
    print("\nStopper programmet...")
    servo.detach()