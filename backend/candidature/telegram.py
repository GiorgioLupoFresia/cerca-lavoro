"""Step C5: revisione delle candidature su Telegram (bot personale, token TELEGRAM_TOKEN_CANDIDATURE nel .env).

Il bot accetta pulsanti e comandi SOLO dalla chat del titolare (ricavata dal primo messaggio e salvata in dati/telegram.json).
Ogni candidatura arriva come messaggio con il riepilogo, il CV e la lettera in PDF, e i pulsanti Conferma / Modifica / Scarta.
Le parti pure (testi, pulsanti) sono testate; le chiamate all'API di Telegram sono sottili.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

import httpx

API = "https://api.telegram.org/bot{token}/{metodo}"
TIPI_PULSANTE = {"k": "conferma", "m": "modifica", "x": "scarta", "i": "inviata", "d": "descrizione", "l": "lettera"}


def token() -> str | None:
    return (os.environ.get("TELEGRAM_TOKEN_CANDIDATURE") or "").strip() or None


def _it(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def riepilogo(scheda: dict) -> str:
    """Il messaggio di una candidatura (testo semplice: niente formattazione che Telegram potrebbe rifiutare)."""
    a, az, pc, come = scheda["annuncio"], scheda.get("azienda") or {}, scheda.get("parole_chiave") or {}, scheda["come_candidarsi"]
    righe = [f"📄 {a.get('titolo')}", f"🏢 {a.get('azienda') or 'azienda non indicata'} — {a.get('luogo') or ''}"]
    if az.get("punteggio") is not None:
        righe.append(f"⭐ Posto dove crescere: {az['punteggio']}/100 (dati veri al {az.get('completezza')}%)")
    if a.get("stipendio_annuo_eur"):
        righe.append(f"💶 Stipendio indicato: circa {_it(a['stipendio_annuo_eur'])} € l'anno")
    righe.append(f"🧾 CV ({scheda.get('variante_cv')}): {scheda.get('ats_cv')}/100 per gli ATS, {scheda.get('pagine_cv')} pagina/e")
    if pc.get("presenti"):
        righe.append("🔑 Parole chiave dell'annuncio nel tuo CV: " + ", ".join(pc["presenti"]))
    if a.get("descrizione") == "riassunto":
        righe.append("📋 Di questo annuncio ho solo il riassunto: premi «Incolla la descrizione» e mandami il testo completo "
                     "dell'annuncio, così metto nel CV le sue parole chiave.")
    if pc.get("mancanti"):
        righe.append("❓ L'annuncio chiede anche: " + ", ".join(pc["mancanti"]) + " (non nel tuo CV: se ne conosci una davvero scrivi /conosco "
                     + pc["mancanti"][0] + " e rifaccio il CV)")
    for v in a.get("avvertenze") or []:
        righe.append(f"⚠️ {v}")
    lettera = scheda.get("lettera") or {}
    if not lettera.get("autore"):
        righe.append("✉️ Lettera non ancora scritta: se l'annuncio ti interessa premi «Scrivi la lettera» (modello grande, qualche minuto).")
    else:
        righe.append(f"✉️ Lettera in {'italiano' if scheda.get('lingua_lettera') == 'it' else 'inglese'}"
                     + (" (scritta dal modello locale e controllata: leggila prima di inviare)" if lettera.get("autore") != "modello di riserva"
                        else " (versione semplice: " + str(lettera.get("motivo")) + ")"))
    righe.append(f"➡️ Come: {come['spiegazione']}")
    if come.get("dove"):
        righe.append(come["dove"])
    if scheda.get("modifica"):
        righe.append(f"✏️ Lettera rifatta con la tua richiesta: «{scheda['modifica']}»")
    return "\n".join(righe)[:4000]


def tastiera(cartella: str, modo: str, ha_lettera: bool = True) -> dict:
    """Pulsanti della candidatura. Con l'email «Conferma» la spedisce (solo con la lettera); per moduli e LinkedIn segna che la mandi tu.
    Senza lettera: «Scrivi la lettera» (si scrive solo se la persona la chiede)."""
    conferma = "✅ Conferma e invia" if modo == "email" else "✅ Va bene (la mando io)"
    lettera = {"text": "✏️ Modifica la lettera", "callback_data": f"m:{cartella}"[:64]} if ha_lettera else \
        {"text": "✍️ Scrivi la lettera", "callback_data": f"l:{cartella}"[:64]}
    righe = [[{"text": "✍️ Scrivi la lettera", "callback_data": f"l:{cartella}"[:64]}]] if not ha_lettera and modo == "email" else \
        [[{"text": conferma, "callback_data": f"k:{cartella}"[:64]}]]
    if not (not ha_lettera and modo == "email"):
        righe.append([lettera])
    righe += [[{"text": "📋 Incolla la descrizione", "callback_data": f"d:{cartella}"[:64]}],
              [{"text": "🗑 Scarta", "callback_data": f"x:{cartella}"[:64]}]]
    return {"inline_keyboard": righe}


def tastiera_inviata(cartella: str) -> dict:
    return {"inline_keyboard": [[{"text": "📬 L'ho inviata", "callback_data": f"i:{cartella}"[:64]}]]}


def leggi_pulsante(dati: str) -> tuple[str, str] | None:
    """«k:Bosch_123» → ("conferma", "Bosch_123"); None se il pulsante non è dei nostri o il nome della cartella è strano."""
    m = re.fullmatch(r"([kmxidl]):([A-Za-z0-9_-]{1,62})", dati or "")
    return (TIPI_PULSANTE[m.group(1)], m.group(2)) if m else None


# ---------- Chiamate all'API ----------

class Bot:
    def __init__(self, tok: str, file_chat: Path, http: httpx.Client | None = None):
        from .rete import CONTESTO_SSL
        self.tok, self.file_chat = tok, file_chat
        self.http = http or httpx.Client(timeout=70, verify=CONTESTO_SSL)

    def _url(self, metodo: str) -> str:
        return API.format(token=self.tok, metodo=metodo)

    def chat(self) -> int | None:
        if self.file_chat.exists():
            return json.loads(self.file_chat.read_text(encoding="utf8")).get("chat")
        return None

    def ricorda_chat(self, chat: int) -> None:
        self.file_chat.parent.mkdir(parents=True, exist_ok=True)
        self.file_chat.write_text(json.dumps({"chat": chat}), encoding="utf8")

    def aggiornamenti(self, offset: int, attesa: int = 50) -> list[dict]:
        r = self.http.get(self._url("getUpdates"), params={"timeout": attesa, "offset": offset})
        return (r.json().get("result") or []) if r.status_code == 200 else []

    def scrivi(self, chat: int, testo: str, pulsanti: dict | None = None) -> dict:
        dati = {"chat_id": chat, "text": testo[:4096], "disable_web_page_preview": True}
        if pulsanti:
            dati["reply_markup"] = json.dumps(pulsanti)
        return self.http.post(self._url("sendMessage"), data=dati).json()

    def documento(self, chat: int, file: Path, didascalia: str = "") -> dict:
        with open(file, "rb") as f:
            return self.http.post(self._url("sendDocument"), data={"chat_id": chat, "caption": didascalia[:1024]},
                                  files={"document": (file.name, f, "application/pdf")}).json()

    def rispondi_pulsante(self, id_pulsante: str, testo: str = "") -> None:
        self.http.post(self._url("answerCallbackQuery"), data={"callback_query_id": id_pulsante, "text": testo[:200]})

    def togli_pulsanti(self, chat: int, id_messaggio: int) -> None:
        self.http.post(self._url("editMessageReplyMarkup"), data={"chat_id": chat, "message_id": id_messaggio, "reply_markup": json.dumps({"inline_keyboard": []})})
