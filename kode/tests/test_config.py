"""Tests af config.py: standardværdier, YAML-fil og fejlhåndtering."""
import pytest

import config


def test_manglende_fil_giver_standardvaerdier(tmp_path):
    assert config.load(tmp_path / "findes_ikke.yaml") == config.DEFAULTS


def test_yaml_overskriver_kun_de_nøgler_den_indeholder(tmp_path):
    fil = tmp_path / "c.yaml"
    fil.write_text("pump_seconds: 0.8\nhand_cm: 15\n", encoding="utf-8")
    cfg = config.load(fil)
    assert cfg["pump_seconds"] == 0.8 and cfg["hand_cm"] == 15
    assert cfg["lockout_s"] == config.DEFAULTS["lockout_s"]


def test_ukendte_noegler_ignoreres(tmp_path):
    fil = tmp_path / "c.yaml"
    fil.write_text("noget_helt_andet: 1\n", encoding="utf-8")
    assert config.load(fil) == config.DEFAULTS


def test_tom_fil_giver_standardvaerdier(tmp_path):
    fil = tmp_path / "c.yaml"
    fil.write_text("", encoding="utf-8")
    assert config.load(fil) == config.DEFAULTS


def test_fil_der_ikke_er_noegle_vaerdi_giver_fejl(tmp_path):
    fil = tmp_path / "c.yaml"
    fil.write_text("- a\n- b\n", encoding="utf-8")
    with pytest.raises(ValueError):
        config.load(fil)


def test_den_rigtige_config_yaml_har_samme_noegler_som_standard():
    assert set(config.load()) == set(config.DEFAULTS)
