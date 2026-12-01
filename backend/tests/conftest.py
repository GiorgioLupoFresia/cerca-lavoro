"""I test non leggono il profilo vero della persona (dati/profilo.json): partono sempre senza profilo, cioè con le regole
predefinite; chi prova un profilo lo imposta da sé (vedi test_altro_lavoro.py)."""
import pytest

from candidature import profilo as pr


@pytest.fixture(autouse=True)
def _senza_profilo_vero(tmp_path, monkeypatch):
    monkeypatch.setattr(pr, "FILE_PROFILO", tmp_path / "nessun-profilo.json")
