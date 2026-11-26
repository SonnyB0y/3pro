"""Indlæser indstillinger fra YAML-filen config.yaml ved siden af denne fil.

Rækkefølge: standardværdierne herunder, overskrevet af config.yaml. Miljøvariabler
(fx PUMP_SECONDS og LAV_GRAENSE) overskriver igen i den kode, der bruger dem.
Hemmeligheder (kodeord, API-nøgle) ligger IKKE her, men i .env.
"""
import os

import yaml

DEFAULTS = {
    "lav_graense": 20,
    "hand_cm": 20.0,
    "hand_min_cm": 2.0,
    "hand_hits": 3,
    "lockout_s": 8.0,
    "pump_seconds": 0.5,
    "pump_max_s": 3.0,
    "rub_required_s": 5.0,
    "session_timeout_s": 15.0,
    "kamera_opvarmning_s": 1.5,
}


def load(path=None):
    """Returnerer en dict med indstillinger. Manglende fil eller manglende nøgler giver standardværdier."""
    if path is None:
        path = os.getenv("CONFIG_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.yaml"))
    cfg = dict(DEFAULTS)
    try:
        with open(path, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except FileNotFoundError:
        return cfg
    if not isinstance(data, dict):
        raise ValueError(f"{path} skal indeholde nøgle: værdi-par")
    cfg.update({k: v for k, v in data.items() if k in DEFAULTS})   # ukendte nøgler ignoreres
    return cfg


CFG = load()
