"""Interruttori dei paesi (23/11)."""
import pytest

from candidature import impostazioni as im


def test_paesi(tmp_path):
    f = tmp_path / "impostazioni.json"
    assert im.paesi_attivi(f) == {"it", "ch", "gb", "us"}  # all'inizio tutti accesi
    im.imposta_paese("us", False, f)
    im.imposta_paese("gb", False, f)
    assert im.paesi_attivi(f) == {"it", "ch"}
    assert im.nel_paese_attivo("it", {"it"}) and not im.nel_paese_attivo("us", {"it"}) and im.nel_paese_attivo("", {"it"})
    with pytest.raises(ValueError):
        im.imposta_paese("fr", True, f)
    im.imposta_paese("ch", False, f)
    with pytest.raises(ValueError):
        im.imposta_paese("it", False, f)  # almeno uno acceso
