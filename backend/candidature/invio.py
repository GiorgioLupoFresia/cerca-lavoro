"""Step C6: invio delle candidature via email dal proprio Gmail (password per le app nel .env) e registro.

Si spedisce SOLO dopo il «Conferma» su Telegram e SOLO quando l'annuncio indica un indirizzo email.
Per moduli e LinkedIn il programma prepara i file e il titolare fa il clic finale (regole dei siti).
Il registro (dati/uscita/registro.json) tiene ogni passo: preparata, inviata, scartata, risposta, sollecito.
"""
from __future__ import annotations

import json
import smtplib
import ssl
from datetime import date, datetime
from email.message import EmailMessage
from pathlib import Path

GIORNI_SOLLECITO = 10


def oggetto(scheda: dict, nome: str) -> str:
    a = scheda["annuncio"]
    if scheda.get("lingua_lettera") == "it":
        return f"Candidatura per {a.get('titolo')} – {nome}"
    return f"Application: {a.get('titolo')} – {nome}"


def corpo(scheda: dict, cv: dict) -> str:
    """Email breve: la lettera vera è nell'allegato (e nel testo, per chi non apre gli allegati)."""
    a = scheda["annuncio"]
    c = cv["contatti"]
    lettera = scheda.get("_testo_lettera", "")
    if scheda.get("lingua_lettera") == "it":
        apertura = f"Buongiorno,\n\nin allegato il mio CV e la lettera di presentazione per la posizione di {a.get('titolo')}" + (f" ({a.get('luogo')})" if a.get("luogo") else "") + "."
        chiusura = f"Resto a disposizione per un colloquio.\n\nCordiali saluti,\n{cv['nome']}\n{c['telefono']} · {c['linkedin']}"
    else:
        apertura = f"Dear Hiring Team,\n\nplease find attached my CV and cover letter for the {a.get('titolo')} position" + (f" ({a.get('luogo')})" if a.get("luogo") else "") + "."
        chiusura = f"I would welcome the opportunity to discuss my application.\n\nKind regards,\n{cv['nome']}\n{c['telefono']} · {c['linkedin']}"
    return apertura + ("\n\n---\n\n" + lettera if lettera else "") + "\n\n" + chiusura


def componi(scheda: dict, cv: dict, mittente: str, cartella: Path) -> EmailMessage:
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = f"{cv['nome']} <{mittente}>", scheda["come_candidarsi"]["dove"], oggetto(scheda, cv["nome"])
    m.set_content(corpo(scheda, cv))
    for f in sorted(cartella.glob("*.pdf")):  # CV e lettera in PDF
        m.add_attachment(f.read_bytes(), maintype="application", subtype="pdf", filename=f.name)
    return m


def spedisci(msg: EmailMessage, indirizzo: str, password_app: str, server: str = "smtp.gmail.com") -> None:
    # Porta 587 con STARTTLS (cifrata, certificato verificato): sulla 465 l'antivirus Norton si mette in mezzo con un certificato non fidato
    with smtplib.SMTP(server, 587, timeout=60) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(indirizzo, password_app.replace(" ", ""))
        s.send_message(msg)


# ---------- Registro ----------

class Registro:
    def __init__(self, file: Path):
        self.file = file

    def tutto(self) -> list[dict]:
        return json.loads(self.file.read_text(encoding="utf8")) if self.file.exists() else []

    def aggiungi(self, cartella: str, evento: str, **dati) -> dict:
        voci = self.tutto()
        v = {"cartella": cartella, "evento": evento, "quando": datetime.now().isoformat(timespec="seconds"), **dati}
        voci.append(v)
        self.file.parent.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(voci, ensure_ascii=False, indent=1), encoding="utf8")
        return v

    def stato(self) -> dict[str, dict]:
        """L'ultimo evento di ogni candidatura."""
        ultimo: dict[str, dict] = {}
        for v in self.tutto():
            ultimo[v["cartella"]] = v
        return ultimo


def da_sollecitare(stato: dict[str, dict], oggi: date | None = None, giorni: int = GIORNI_SOLLECITO) -> list[dict]:
    """Le candidature inviate da almeno N giorni senza risposta né sollecito: è il momento di un breve sollecito."""
    oggi = oggi or date.today()
    out = []
    for v in stato.values():
        if v["evento"] == "inviata" and (oggi - date.fromisoformat(v["quando"][:10])).days >= giorni:
            out.append(v)
    return sorted(out, key=lambda v: v["quando"])


def conteggi(stato: dict[str, dict]) -> dict[str, int]:
    c: dict[str, int] = {}
    for v in stato.values():
        c[v["evento"]] = c.get(v["evento"], 0) + 1
    return c

