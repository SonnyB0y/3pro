"""Måleprogram: holder pumpen tændt, mens du måler med multimeter.

Brug:   python3 pumpe_test.py          (kører op til 120 sekunder)
        python3 pumpe_test.py 30       (kører op til 30 sekunder)
Stop med Ctrl+C. Pumpen slukkes altid, også hvis noget går galt.
Kør IKKE samtidig med main.py: den bruger samme pin (GPIO17).
Pumpen må ikke køre tør: sæt slangen i vand eller sprit først.
"""
import sys
import time

from gpiozero import OutputDevice

PUMP_PIN = 17   # samme pin som i main.py: GPIO17 (pin 11) -> R1 220 ohm -> base på TIP41C
MAX_SEKUNDER = float(sys.argv[1]) if len(sys.argv) > 1 else 120.0   # sikkerhed mod tørkørsel

pump = OutputDevice(PUMP_PIN, active_high=True, initial_value=False)   # starter slukket
print(f"Pumpen er TÆNDT i op til {MAX_SEKUNDER:.0f} s. Stop med Ctrl+C.")
start = time.time()
try:
    pump.on()
    while time.time() - start < MAX_SEKUNDER:
        time.sleep(0.5)
    print("Tiden er gået.")
except KeyboardInterrupt:
    print("\nStoppet med Ctrl+C.")
finally:
    pump.off()
    print("Pumpen er SLUKKET.")
