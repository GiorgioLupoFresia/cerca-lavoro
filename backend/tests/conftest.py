"""I test non leggono i file veri della persona: né il profilo (dati/profilo.json: partono senza, cioè con le regole predefinite;
chi prova un profilo lo imposta da sé, vedi test_altro_lavoro.py) né i paesi accesi (dati/impostazioni.json: tutti accesi)."""
import pytest

from candidature import impostazioni
from candidature import profilo as pr


@pytest.fixture(autouse=True)
def _senza_file_veri(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, "FILE_PROFILO", tmp_path / "nessun-profilo.json")
    finto = tmp_path / "nessuna-impostazione.json"
    for f in (impostazioni.leggi, impostazioni.paesi_attivi):
        monkeypatch.setattr(f, "__defaults__", (finto,))
    monkeypatch.setattr(impostazioni.imposta_paese, "__defaults__", (finto,))
