from gpiozero import DistanceSensor
import time
s = DistanceSensor(echo=24, trigger=23, max_distance=1.0, queue_len=3)
while True:
    print(f"{s.distance*100:.1f} cm")
    time.sleep(0.2)