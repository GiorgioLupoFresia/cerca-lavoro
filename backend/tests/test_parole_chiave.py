"""Parole chiave nei CV (24/11: «i miei CV non hanno mai parole chiave»): descrizione completa, vocabolario, competenze del CV."""
import json

from candidature import adatta as ad
from candidature import descrizioni as de
from candidature import telegram as tg

CV = {"nome": "Prova", "titolo": "Management Engineer | Continuous Improvement & Operations", "profilo": "Lean projects.",
      "esperienze": [{"ruolo": "Industrial Engineering Intern", "punti": ["Reduced setup time with SMED", "Mapped flows with VSM"]}],
      "formazione": [], "progetti": [], "lingue": [{"lingua": "English", "livello": "C1"}], "attivita": [],
      "competenze": [{"gruppo": "Lean", "voci": ["Value Stream Mapping (VSM/VSD)", "SMED", "Process standardization", "Safety stock sizing"]},
                     {"gruppo": "Data", "voci": ["Python", "R", "MATLAB", "Power BI (DAX, dashboards)", "Microsoft Excel", "Plant layout design"]}]}

DESCRIZIONE = ("We are looking for an Operational Excellence Engineer. You will drive Lean Manufacturing projects, run SMED workshops, "
               "build Value Stream Maps, define standardized work and analyse data with Python and Power BI. Knowledge of SAP is a plus. "
               "Experience with plant layout design is appreciated.")


def test_forme_voce():
    assert ad.forme_voce("Value Stream Mapping (VSM/VSD)") == ["value stream mapping", "vsm", "vsd"]
    assert ad.forme_voce("Power BI (DAX, dashboards)") == ["power bi", "dax"]
    assert ad.forme_voce("R") == []  # una lettera sola: troppi falsi ritrovamenti


def test_competenze_del_cv_nel_vocabolario():
    voc = ad.vocabolario(CV)
    assert "Plant layout design" in voc  # non c'è nel vocabolario comune: viene dal CV
    assert "SMED" in voc and "Value Stream Mapping" not in voc  # già coperte dal vocabolario comune


def test_parole_chiave_con_la_descrizione_completa():
    a = {"titolo": "Operational Excellence Engineer", "testo": DESCRIZIONE}
    c = ad.copertura(CV, a)
    for k in ("lean", "SMED", "value stream mapping", "standard work", "Python", "Power BI", "Plant layout design"):
        assert k in c["presenti"], k
    assert "SAP" in c["mancanti"]  # chiesta ma non nel CV: mai aggiunta, solo proposta
    riga = ad.riga_chiave(CV, a)
    assert riga and "SMED" in riga["voci"] and "Plant layout design" in riga["voci"] and "SAP" not in riga["voci"]
    assert "Lean Manufacturing" in riga["voci"]  # con le parole dell'annuncio
    su_misura = ad.adatta_cv(CV, a)
    assert ad.stesso_contenuto(CV, su_misura)


def test_solo_titolo_quasi_niente():
    """Il problema di prima: con il solo titolo le parole chiave sono pochissime."""
    assert len(ad.copertura(CV, {"titolo": "Operations Excellence Intern", "testo_breve": ""})["presenti"]) <= 1


def test_pulisci_e_descrizione_incollata(tmp_path, monkeypatch):
    assert de.pulisci("<p>Uno&nbsp;due</p><ul><li>tre</li></ul>") == "Uno due\n\n• tre"
    monkeypatch.setattr(de, "FILE", tmp_path / "d.json")
    a = {"id": "42", "fonte": "jooble", "titolo": "X", "testo_breve": "breve"}
    assert de.completa(a)["descrizione"] == "riassunto"
    try:
        de.salva_incollata("42", "troppo corto")
        assert False
    except ValueError:
        pass
    de.salva_incollata("42", DESCRIZIONE)
    b = de.completa(a)
    assert b["descrizione"] == "incollata" and "SMED" in b["testo"] and a.get("testo") is None
    assert json.loads((tmp_path / "d.json").read_text(encoding="utf8"))["42"]["origine"] == "incollata"
    assert de.completa({"id": "7", "testo": "x" * 900})["descrizione"] == "completa"


def test_telegram_pulsante_descrizione():
    assert tg.leggi_pulsante("d:Bosch_123") == ("descrizione", "Bosch_123")
    assert any(b["callback_data"] == "d:Bosch_123" for r in tg.tastiera("Bosch_123", "modulo")["inline_keyboard"] for b in r)


def test_lettera_solo_su_richiesta():
    """24/11: la lettera si scrive solo se la persona la chiede (modello grande); senza lettera niente invio per email."""
    def pulsanti(t):
        return [b["callback_data"][:1] for r in t["inline_keyboard"] for b in r]
    assert pulsanti(tg.tastiera("C_1", "email", ha_lettera=False)) == ["l", "d", "x"]  # niente «Conferma e invia» senza lettera
    assert pulsanti(tg.tastiera("C_1", "modulo", ha_lettera=False)) == ["k", "l", "d", "x"]
    assert pulsanti(tg.tastiera("C_1", "email", ha_lettera=True)) == ["k", "m", "d", "x"]
    assert tg.leggi_pulsante("l:C_1") == ("lettera", "C_1")
    scheda = {"annuncio": {"titolo": "T"}, "come_candidarsi": {"spiegazione": "s"}, "lettera": {"autore": None, "da_scrivere": True}}
    assert "non ancora scritta" in tg.riepilogo(scheda)
    from candidature import c4, modello
    assert not c4.ha_lettera(scheda) and c4.ha_lettera({"lettera": {"autore": "qwen3.6:35b"}})
    assert modello.modello_lettere() == "qwen3.6:35b"


def test_resoconto_avvisi_email():
    from candidature import c3
    assert "non collegata" in c3.testo_lettura_email({"configurata": False})
    assert "nessun annuncio" in c3.testo_lettura_email({"configurata": True, "letti": {}})
    t = c3.testo_lettura_email({"configurata": True, "letti": {"linkedin": 12, "indeed": 3}, "tenuti": {"linkedin": 5}})
    assert "LinkedIn 12 (adatti 5)" in t and "Indeed 3 (adatti 0)" in t


def test_verbi_d_azione_italiani():
    from candidature import controlli
    assert all(controlli.verbo_azione(w) for w in ("Condotta", "Guidata", "Sviluppato", "Ridotto", "Analizzati", "Led", "Reduced"))
    assert not any(controlli.verbo_azione(w) for w in ("Capitano", "Focus", "Responsible"))


def test_lingua_annuncio_bilingue_e_descrizione():
    """24/11, KPMG: titolo con parole italiane e annuncio bilingue (tutto in italiano e poi in inglese) → CV in inglese."""
    it = "Il tuo ruolo: cerchiamo una persona con esperienza nella supply chain e conoscenza di Excel, per il nostro team. " * 6
    en = "Your role: we are looking for a person with experience in supply chain and skills in Excel, for our team. " * 6
    titolo = "Junior Consultant (Intern) | Digitalizzazione processi di supply chain"
    assert ad.lingua_annuncio({"titolo": titolo, "testo_breve": it[:200]}) == "it"  # solo riassunto: conta il titolo
    assert ad.lingua_annuncio({"titolo": titolo, "testo": it + en}) == "en"  # bilingue
    assert ad.lingua_annuncio({"titolo": titolo, "testo": it * 2}) == "it"
    assert ad.lingua_annuncio({"titolo": "Process Engineer", "testo": en * 2}) == "en"
