"""Tests af hånddetektionen (vision.py). Kører uden kamera, servo og Raspberry Pi."""
import numpy as np

from vision import is_rubbing


def hudbillede(x):
    """Sort billede (240x320) med en firkant i hudfarve (BGR) med venstre kant ved x."""
    img = np.zeros((240, 320, 3), np.uint8)
    img[60:160, x:x + 100] = (140, 172, 224)
    return img


def test_hud_der_bevaeger_sig_er_gnidning():
    _, forrige = is_rubbing(hudbillede(50), None)
    gnider, _ = is_rubbing(hudbillede(80), forrige)
    assert gnider is True


def test_stille_hud_er_ikke_gnidning():
    _, forrige = is_rubbing(hudbillede(50), None)
    gnider, _ = is_rubbing(hudbillede(50), forrige)
    assert gnider is False


def test_ingen_hud_er_ikke_gnidning():
    _, forrige = is_rubbing(hudbillede(50), None)
    gnider, _ = is_rubbing(np.zeros((240, 320, 3), np.uint8), forrige)
    assert gnider is False


def test_foerste_billede_uden_forrige_er_ikke_gnidning():
    gnider, gra = is_rubbing(hudbillede(50), None)
    assert gnider is False
    assert gra.shape == (240, 320)   # gråtone-billedet gives videre til næste kald