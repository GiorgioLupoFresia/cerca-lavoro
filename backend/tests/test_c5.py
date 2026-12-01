"""Step C5-C6: messaggi e pulsanti di Telegram, email, registro e servizio con un bot finto (niente rete, niente dati veri)."""
import json
from datetime import date

from candidature import invio
from candidature import servizio as sv
from candidature import telegram as tg

SCHEDA = {"stato": "da_rivedere", "annuncio": {"id": "1", "azienda": "Beta", "titolo": "Lean Engineer", "luogo": "Milano", "avvertenze": ["annuncio in tedesco"],
                                                "stipendio_annuo_eur": 38000},
          "azienda": {"punteggio": 80, "completezza": 75}, "parole_chiave": {"percentuale": 60, "mancanti": ["SAP"]},
          "come_candidarsi": {"modo": "modulo", "dove": "https://beta.example/job/1", "spiegazione": "Modulo sul sito"},
          "variante_cv": "italia", "lingua_lettera": "it", "ats_cv": 95, "pagine_cv": 2, "lettera": {"autore": "qwen3.5:9b"}}
CV = {"nome": "Mario Prova", "contatti": {"telefono": "+39 000", "linkedin": "linkedin.com/in/x", "citta": "Milano", "email": "x@y.z"}}


def test_pulsanti_e_riepilogo():
    assert tg.leggi_pulsante("k:Beta_1") == ("conferma", "Beta_1")
    assert tg.leggi_pulsante("x:../../etc") is None and tg.leggi_pulsante("z:Beta") is None
    t = tg.tastiera("Beta_1", "email")
    assert "invia" in t["inline_keyboard"][0][0]["text"] and all(len(b["callback_data"].encode()) <= 64 for r in t["inline_keyboard"] for b in r)
    assert "la mando io" in tg.tastiera("Beta_1", "modulo")["inline_keyboard"][0][0]["text"]
    r = tg.riepilogo(SCHEDA)
    assert "Lean Engineer" in r and "80/100" in r and "38.000" in r and "SAP" in r and "tedesco" in r and "https://beta.example/job/1" in r


def test_email(tmp_path):
    (tmp_path / "CV_Mario.pdf").write_bytes(b"%PDF-1.4 cv")
    (tmp_path / "Lettera_Mario.pdf").write_bytes(b"%PDF-1.4 lettera")
    s = SCHEDA | {"come_candidarsi": {"modo": "email", "dove": "jobs@beta.it", "spiegazione": ""}, "_testo_lettera": "Gentile..."}
    m = invio.componi(s, CV, "mario@example.com", tmp_path)
    assert m["To"] == "jobs@beta.it" and m["Subject"] == "Candidatura per Lean Engineer – Mario Prova"
    assert len(list(m.iter_attachments())) == 2 and "Gentile..." in m.get_body().get_content()


def test_registro_e_solleciti(tmp_path):
    r = invio.Registro(tmp_path / "registro.json")
    r.aggiungi("A", "preparata")
    r.aggiungi("A", "inviata")
    r.aggiungi("B", "scartata")
    st = r.stato()
    assert st["A"]["evento"] == "inviata" and invio.conteggi(st) == {"inviata": 1, "scartata": 1}
    oggi = date.fromisoformat(st["A"]["quando"][:10])
    assert invio.da_sollecitare(st, oggi) == []
    assert [v["cartella"] for v in invio.da_sollecitare(st, date.fromordinal(oggi.toordinal() + 10))] == ["A"]


class BotFinto:
    def __init__(self, aggiornamenti, chat=None):
        self.uscita, self._agg, self._chat, self.giri = [], aggiornamenti, chat, 0

    def chat(self):
        return self._chat

    def ricorda_chat(self, c):
        self._chat = c

    def aggiornamenti(self, offset):
        self.giri += 1
        if self.giri > 1:
            raise KeyboardInterrupt
        return self._agg

    def scrivi(self, chat, testo, pulsanti=None):
        self.uscita.append(("scrivi", chat, testo, pulsanti))

    def documento(self, chat, f, didascalia=""):
        self.uscita.append(("documento", chat, f.name))

    def rispondi_pulsante(self, i, testo=""):
        self.uscita.append(("risposta", testo))

    def togli_pulsanti(self, chat, mid):
        pass


def _prepara(tmp_path, monkeypatch):
    cartelle = tmp_path / "candidature"
    (cartelle / "Beta_1").mkdir(parents=True)
    (cartelle / "Beta_1" / "scheda.json").write_text(json.dumps(SCHEDA), encoding="utf8")
    (cartelle / "Beta_1" / "CV_Mario.pdf").write_bytes(b"%PDF")
    monkeypatch.setattr(sv.c4, "CARTELLA", cartelle)
    monkeypatch.setattr(sv, "DATI", tmp_path)
    monkeypatch.setattr(sv.azioni, "DATI", tmp_path)
    monkeypatch.setattr(sv.Servizio, "giro_se_serve", lambda self, chat: None)
    return cartelle


def test_servizio_pulsanti(tmp_path, monkeypatch):
    cartelle = _prepara(tmp_path, monkeypatch)
    bot = BotFinto([], chat=7)
    s = sv.Servizio(bot)
    assert s.manda_da_rivedere(7) == 1 and s.manda_da_rivedere(7) == 0  # una volta sola
    assert ("documento", 7, "CV_Mario.pdf") in bot.uscita
    s.pulsante(7, {"id": "q", "data": "k:Beta_1"})
    assert json.loads((cartelle / "Beta_1" / "scheda.json").read_text(encoding="utf8"))["stato"] == "da_inviare_tu"
    s.pulsante(7, {"id": "q", "data": "i:Beta_1"})
    assert s.registro.stato()["Beta_1"]["evento"] == "inviata"
    s.pulsante(7, {"id": "q", "data": "x:Beta_1"})  # già inviata: non si scarta più
    assert json.loads((cartelle / "Beta_1" / "scheda.json").read_text(encoding="utf8"))["stato"] == "inviata"


def test_servizio_solo_dal_titolare(tmp_path, monkeypatch):
    cartelle = _prepara(tmp_path, monkeypatch)
    estraneo = {"update_id": 1, "callback_query": {"id": "q", "data": "x:Beta_1", "from": {"id": 99}}}
    bot = BotFinto([estraneo], chat=7)
    sv.Servizio(bot).esegui()
    assert json.loads((cartelle / "Beta_1" / "scheda.json").read_text(encoding="utf8"))["stato"] == "da_rivedere"
    primo = {"update_id": 2, "message": {"chat": {"id": 5, "type": "private"}, "text": "/start"}}
    bot2 = BotFinto([primo], chat=None)
    sv.Servizio(bot2).esegui()
    assert bot2.chat() == 5 and any("Ciao" in str(x[2]) for x in bot2.uscita if x[0] == "scrivi")
