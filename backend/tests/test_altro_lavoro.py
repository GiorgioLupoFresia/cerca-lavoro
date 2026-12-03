"""Il programma per un'altra persona (01/12): filtri dal profilo, livelli, elenco delle aziende, testo per Claude."""
import json

from candidature import annunci as an
from candidature import c3
from candidature import per_claude as pc
from candidature import profilo as pr


def _usa_profilo(tmp_path, monkeypatch, p: dict) -> None:
    f = tmp_path / "profilo.json"
    f.write_text(json.dumps(p), encoding="utf8")
    monkeypatch.setattr(pr, "FILE_PROFILO", f)


def test_parole_del_profilo(tmp_path, monkeypatch):
    _usa_profilo(tmp_path, monkeypatch, {"parole_ruolo": ["educatrice", "insegnante di sostegno", "pedagogist*"],
                                         "parole_escluse": ["volontari*"]})
    assert an.pertinente({"titolo": "Educatrice asilo nido - Milano"})
    assert an.pertinente({"titolo": "Pedagogista clinica"})
    assert an.pertinente({"titolo": "Insegnante  di sostegno scuola primaria"})
    assert not an.pertinente({"titolo": "Educatrice volontaria"})
    assert not an.pertinente({"titolo": "Continuous improvement engineer"})  # le regole del titolare non valgono più


def test_senza_parole_restano_le_regole_del_titolare(tmp_path, monkeypatch):
    _usa_profilo(tmp_path, monkeypatch, {"ruoli": [{"en": "x"}]})
    assert an.pertinente({"titolo": "Continuous Improvement Engineer"})
    assert not an.pertinente({"titolo": "Educatrice asilo nido"})


def test_siti_esclusi():
    a = {"titolo": "Continuous Improvement Engineer"}
    assert an.pertinente(a)
    assert not an.pertinente(a | {"sito_origine": "joboru.com"})


def test_livelli():
    assert pr.livello("Senior Accountant", quale="neolaureato") == "troppo_alto"
    assert pr.livello("Senior Accountant", quale="esperto") == "adatto"
    assert pr.livello("Head of Finance", quale="esperto") == "troppo_alto"
    assert pr.livello("Head of Finance", quale="qualsiasi") == "adatto"
    assert pr.controlla({"ruoli": [{"it": "educatrice"}], "zone": [{"paese": "it"}], "livello": "boh"})[0].startswith("Livello sconosciuto")


def test_ruoli_solo_in_italiano():
    r = pr.ricerche({"ruoli": [{"it": "educatrice"}], "zone": [{"paese": "it", "luogo": "Milano"}, {"paese": "ch", "luogo": "Lugano"}]})
    assert [x["parole"] for x in r] == ["educatrice"]  # in Svizzera senza nome inglese non si cerca


def test_elenco_aziende(tmp_path, monkeypatch):
    monkeypatch.setattr(c3, "DATI", tmp_path)
    assert c3.elenco_aziende({"usa_elenco_aziende": False}) == []
    assert len(c3.elenco_aziende({})) > 10  # quello del programma
    (tmp_path / "aziende_base.json").write_text(json.dumps({"aziende": [{"nome": "Asilo Sole"}]}), encoding="utf8")
    assert c3.elenco_aziende({}) == [{"nome": "Asilo Sole"}]


def test_testo_per_claude():
    a = {"titolo": "Educatrice", "azienda": "Asilo Sole", "luogo": "Milano", "url": "https://x/1", "testo": "Cerchiamo educatrice per il nido."}
    t = pc.testo(a, {"obiettivo": "lavorare vicino a casa"})
    assert "Asilo Sole" in t and "https://x/1" in t and "non inventare" in t
    assert "[QUI INCOLLA LA DESCRIZIONE COMPLETA" in t  # descrizione corta = estratto
    assert "lavorare vicino a casa" in t
    lungo = pc.testo(a | {"testo": "parola " * 300})
    assert "QUI INCOLLA" not in lungo


def test_collegamenti_env(tmp_path, monkeypatch):
    from candidature import collegamenti as co
    env = tmp_path / ".env"
    env.write_text("﻿# commento\nJOOBLE_API_KEY_IT=\nEMAIL_INDIRIZZO=vecchio@x.it\n", encoding="utf8")
    monkeypatch.delenv("JOOBLE_API_KEY_IT", raising=False)
    co.imposta_env("JOOBLE_API_KEY_IT", "abc123", env)
    co.imposta_env("TELEGRAM_TOKEN_CANDIDATURE", "", env)
    righe = env.read_text(encoding="utf8").splitlines()
    assert "# commento" in righe and "JOOBLE_API_KEY_IT=abc123" in righe and "EMAIL_INDIRIZZO=vecchio@x.it" in righe
    assert co.stato()["jooble_it"]
    monkeypatch.delenv("JOOBLE_API_KEY_IT")


def test_collegamenti_controlli():
    from candidature import collegamenti as co
    assert co.controlla("email_password", co.pulisci("email_password", "abcd efgh ijkl mnop")) is None
    assert "16 lettere" in co.controlla("email_password", "Password123!")
    assert co.controlla("email_indirizzo", "nome@gmail.com") is None and co.controlla("email_indirizzo", "nome") is not None
    assert co.controlla("telegram", "123456:ABCdefGHIjklMNOpqrSTUvwxYZ0123456789") is None
    assert co.controlla("jooble_it", "chiave\nALTRO=1") is not None
    assert co.controlla("sconosciuto", "x") is not None
