"""Servizio delle candidature (C5 + C6): resta acceso, ascolta il bot e ogni mattina cerca e prepara.

    python -m candidature.servizio          (dalla cartella backend; lo avvia anche avvia-servizio.ps1)

- Ogni giorno dalle 8:30 (o appena il PC è acceso): ricerca (C3), prepara le 3 candidature migliori non ancora viste (C4),
  le manda su Telegram con CV, lettera e pulsanti; ricorda i solleciti delle candidature inviate da 10 giorni.
- Pulsanti: «Conferma» (email: la spedisce; moduli e LinkedIn: ti ricorda il link e aspetta «L'ho inviata»),
  «Modifica» (scrivi cosa cambiare: la lettera si rifà, sempre con i controlli contro le invenzioni), «Scarta».
- Comandi: /nuove [N] (prepara subito N candidature), /cerca (rifà la ricerca), /stato, /solleciti, /aiuto.
Nulla parte senza il tuo «Conferma». Pulsanti e comandi valgono solo dalla tua chat.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import threading
import time
from datetime import date, datetime
from pathlib import Path

from . import azioni, c3, c4, invio
from . import telegram as tg

DATI = Path(__file__).resolve().parents[2] / "dati"
log = logging.getLogger("candidature")
ORA_GIRO = (8, 30)
GIRO_SCADENZE_S = 20 * 60   # 01/12: ogni 20 minuti pochi controlli degli annunci chiusi (Jooble blocca chi va di fretta)
NUOVE_AL_GIORNO = 3

AIUTO = ("Comandi:\n/nuove 3 – prepara subito 3 candidature nuove\n/cerca – rifà la ricerca degli annunci e prepara le migliori\n"
         "/stato – quante candidature in ogni stato\n/solleciti – candidature inviate da 10 giorni senza risposta\n"
         "/conosco SAP – segna una competenza che hai davvero (entra nei CV quando un annuncio la chiede)\n"
         "/imparo SAP – segna una competenza che stai imparando (nei CV come «In apprendimento»)\n"
         "Ogni candidatura arriva con CV, lettera e i pulsanti Conferma / Modifica / Scarta. Nulla parte senza il tuo Conferma.")


class Servizio:
    def __init__(self, bot: tg.Bot):
        self.bot = bot
        self.registro = azioni.registro()
        self.file_stato = DATI / "cache" / "servizio.json"
        self.attesa_modifica: str | None = None
        self.attesa_descrizione: str | None = None  # 24/11: il prossimo messaggio è la descrizione completa di questa candidatura
        self.in_ricerca = threading.Event()  # durante la ricerca il giro delle scadenze aspetta (scrivono lo stesso elenco)

    # ---------- annunci chiusi, piano piano ----------
    def _giro_scadenze(self) -> None:
        from . import scadenze
        from .rete import Cortese, client
        http, cortese = client(20), Cortese(15.0)
        while True:
            time.sleep(GIRO_SCADENZE_S)
            if self.in_ricerca.is_set():
                continue
            try:
                chiuse, tolti = scadenze.giro_lento(http, c4.CARTELLA, DATI / "uscita" / "annunci.json", self.registro, pausa=cortese.aspetta)
                if tolti:
                    log.info("Annunci chiusi tolti dall'elenco: %d", tolti)
                chat = self.bot.chat()
                if chiuse and chat is not None:
                    self.bot.scrivi(chat, "⌛ L'annuncio ha chiuso, candidatura spostata in «Scadute»:\n" + "\n".join("• " + c for c in chiuse))
            except Exception as e:  # noqa: BLE001
                log.warning("Controllo degli annunci chiusi non riuscito: %s: %s", type(e).__name__, str(e)[:200])

    # ---------- stato su file ----------
    def _stato(self) -> dict:
        return json.loads(self.file_stato.read_text(encoding="utf8")) if self.file_stato.exists() else {}

    def _salva_stato(self, s: dict) -> None:
        self.file_stato.parent.mkdir(parents=True, exist_ok=True)
        self.file_stato.write_text(json.dumps(s, ensure_ascii=False), encoding="utf8")

    @staticmethod
    def _scheda(cartella: str) -> dict:
        return json.loads((c4.CARTELLA / cartella / "scheda.json").read_text(encoding="utf8"))

    @staticmethod
    def _salva_scheda(cartella: str, s: dict) -> None:
        (c4.CARTELLA / cartella / "scheda.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf8")

    # ---------- invio delle candidature da rivedere ----------
    def manda_da_rivedere(self, chat: int, massimo: int = 5) -> int:
        """Le candidature da rivedere non ancora mandate, al massimo `massimo` per volta, prima le zone preferite (Italia)."""
        n = 0
        schede = [(d, json.loads(d.read_text(encoding="utf8"))) for d in c4.CARTELLA.glob("*/scheda.json")]
        from . import impostazioni
        attivi = impostazioni.paesi_attivi()
        schede = [(d, s) for d, s in schede if s.get("stato") == "da_rivedere" and not s.get("notificata")
                  and impostazioni.nel_paese_attivo(c4.adatta.paese_annuncio(s["annuncio"]), attivi)]
        schede.sort(key=lambda x: (c4.PRIORITA_PAESE.get(c4.adatta.paese_annuncio(x[1]["annuncio"]), 9), -((x[1].get("azienda") or {}).get("punteggio") or 50)))
        for d, s in schede[:massimo]:
            cartella = d.parent.name
            self.bot.scrivi(chat, tg.riepilogo(s))
            for f in sorted(d.parent.glob("*.pdf")):
                self.bot.documento(chat, f, "CV" if f.name.startswith("CV") else "Lettera di presentazione")
            self.bot.scrivi(chat, "Cosa faccio con questa candidatura?", tg.tastiera(cartella, s["come_candidarsi"]["modo"], c4.ha_lettera(s)))
            s["notificata"] = datetime.now().isoformat(timespec="seconds")
            self._salva_scheda(cartella, s)
            if not any(v["cartella"] == cartella for v in self.registro.tutto()):
                self.registro.aggiungi(cartella, "preparata", azienda=s["annuncio"].get("azienda"), titolo=s["annuncio"].get("titolo"))
            n += 1
        return n

    def manda_annunci_nuovi(self, chat: int, massimo: int = 8) -> int:
        """Senza il CV del programma: i migliori annunci non ancora mandati, con il link (CV e lettera nel proprio Claude)."""
        from . import scadenze
        st = self._stato()
        gia = set(st.get("annunci_mandati") or [])
        try:
            annunci = json.loads((DATI / "uscita" / "annunci.json").read_text(encoding="utf8"))
            aziende = json.loads((DATI / "uscita" / "aziende.json").read_text(encoding="utf8"))
        except (OSError, ValueError):
            annunci, aziende = [], []
        scelti = [a for a in c4.scegli(annunci, aziende, 200, set()) if scadenze.chiave(a) not in gia][:massimo]
        if not scelti:
            self.bot.scrivi(chat, "Nessun annuncio nuovo adatto per ora. Riprovo domani mattina (o scrivi /cerca).")
            return 0
        righe = [f"🆕 {len(scelti)} annunci nuovi. Per CV e lettera: sulla pagina «📋 Copia per Claude»."]
        for a in scelti:
            righe.append(f"\n• {a.get('titolo')} — {a.get('azienda') or 'azienda non indicata'} ({a.get('luogo') or ''})\n{a.get('url')}")
        self.bot.scrivi(chat, "\n".join(righe))
        st["annunci_mandati"] = sorted(gia | {scadenze.chiave(a) for a in scelti})[-2000:]
        self._salva_stato(st)
        return len(scelti)

    def prepara_e_manda(self, chat: int, quanti: int, cerca: bool = False) -> None:
        if cerca:
            self.bot.scrivi(chat, "🔎 Cerco gli annunci nuovi (qualche minuto)…")
            self.in_ricerca.set()
            try:
                c3.esegui()
            finally:
                self.in_ricerca.clear()
            self.bot.scrivi(chat, c3.testo_lettura_email(c3.LETTURA_EMAIL))  # 24/11: si vede ogni mattina se gli avvisi di LinkedIn arrivano
            if testo := c3.testo_scaduti(c3.SCADUTI):  # 01/12: gli annunci chiusi
                self.bot.scrivi(chat, testo)
        if not (DATI / "cv" / "cv.json").exists():  # 01/12: chi fa CV e lettere col proprio Claude riceve gli annunci nuovi
            self.manda_annunci_nuovi(chat, max(quanti, 8))
            return
        in_coda =sum(1 for d in c4.CARTELLA.glob("*/scheda.json")
                      if (s := json.loads(d.read_text(encoding="utf8"))).get("stato") == "da_rivedere" and not s.get("notificata"))
        fatte = []
        if in_coda < 5:  # se ce ne sono già pronte da mandare, prima quelle
            self.bot.scrivi(chat, f"✍️ Preparo {quanti} candidature con il CV su misura (la lettera la scrivo se me la chiedi)…")
            fatte = c4.esegui(quanti)
        mandate = self.manda_da_rivedere(chat)
        if mandate and in_coda > mandate:
            self.bot.scrivi(chat, f"Ce ne sono altre {in_coda - mandate} pronte: scrivi /nuove per riceverle.")
        if not fatte and not mandate:
            self.bot.scrivi(chat, "Nessun annuncio nuovo adatto per ora. Riprovo domani mattina (o scrivi /cerca).")

    # ---------- pulsanti ----------
    def pulsante(self, chat: int, cb: dict) -> None:
        letto = tg.leggi_pulsante(cb.get("data") or "")
        s = azioni.leggi(letto[1]) if letto else None
        if not letto or s is None:
            self.bot.rispondi_pulsante(cb["id"], "Pulsante non valido o candidatura non trovata")
            return
        tipo, cartella = letto
        if tipo == "lettera":
            if s.get("stato") in ("inviata", "scartata", "scaduta"):
                self.bot.rispondi_pulsante(cb["id"], f"Già {s['stato']}")
                return
            self.bot.rispondi_pulsante(cb["id"], "Scrivo la lettera…")
            self.bot.scrivi(chat, f"✍️ {azioni.etichetta(s)}\nScrivo la lettera con il modello grande e la controllo (qualche minuto)…")
            try:
                esito = c4.scrivi_lettera(cartella)
                self.bot.scrivi(chat, esito["messaggio"])
            except Exception as e:  # noqa: BLE001
                self.bot.scrivi(chat, f"Lettera non scritta ({type(e).__name__}): riprova tra poco.")
                return
            self._rimanda(chat, cartella)
            return
        if tipo == "descrizione":
            if s.get("stato") in ("inviata", "scartata", "scaduta"):
                self.bot.rispondi_pulsante(cb["id"], f"Già {s['stato']}")
                return
            self.attesa_descrizione, self.attesa_modifica = cartella, None
            self.bot.rispondi_pulsante(cb["id"])
            self.bot.scrivi(chat, f"📋 {azioni.etichetta(s)}\nApri l'annuncio, copia tutta la descrizione e mandamela qui in un messaggio: "
                                  "rifaccio il CV con le sue parole chiave (solo quelle che risultano dal tuo CV).")
            return
        if tipo == "modifica":
            if s.get("stato") in ("inviata", "scartata", "scaduta"):
                self.bot.rispondi_pulsante(cb["id"], f"Già {s['stato']}")
                return
            self.attesa_modifica = cartella
            self.bot.rispondi_pulsante(cb["id"])
            self.bot.scrivi(chat, f"✏️ {azioni.etichetta(s)}\nScrivimi cosa cambiare nella lettera (es. «più breve», «cita il progetto della flotta», "
                                  "«tono più formale»). Non aggiungo cose che non sono nel tuo CV.")
        else:
            if tipo == "conferma" and s["come_candidarsi"]["modo"] == "email":
                self.bot.rispondi_pulsante(cb["id"], "Invio in corso…")
            esito = azioni.esegui(tipo, cartella)
            if not (tipo == "conferma" and s["come_candidarsi"]["modo"] == "email"):
                self.bot.rispondi_pulsante(cb["id"], esito["messaggio"].split("\n")[0][:190])
            testo = esito["messaggio"] + (f"\n{esito['dove']}" if esito.get("dove") else "")
            self.bot.scrivi(chat, testo, tg.tastiera_inviata(cartella) if esito.get("stato") == "da_inviare_tu" else None)
        if cb.get("message"):
            try:
                self.bot.togli_pulsanti(chat, cb["message"]["message_id"])
            except Exception:  # noqa: BLE001 — i pulsanti vecchi restano, non è grave
                pass

    # ---------- messaggi e comandi ----------
    def messaggio(self, chat: int, testo: str) -> None:
        testo = testo.strip()
        if self.attesa_descrizione and not testo.startswith("/"):
            cartella, self.attesa_descrizione = self.attesa_descrizione, None
            esito = c4.usa_descrizione(cartella, testo)
            self.bot.scrivi(chat, esito["messaggio"])
            if esito.get("ok"):
                self._rimanda(chat, cartella)
            return
        if self.attesa_modifica and not testo.startswith("/"):
            cartella, self.attesa_modifica = self.attesa_modifica, None
            self.bot.scrivi(chat, "✍️ Rifaccio la lettera…")
            esito = azioni.esegui("modifica", cartella, testo)
            if not esito["ok"]:
                self.bot.scrivi(chat, esito["messaggio"])
                return
            self._rimanda(chat, cartella)
            return
        parti = testo.split()
        comando = parti[0].lower().split("@")[0] if parti else ""
        if comando in ("/start", "/aiuto", "/help"):
            self.bot.scrivi(chat, "Ciao! Sono il bot delle tue candidature.\n" + AIUTO)
        elif comando == "/nuove":
            n = int(parti[1]) if len(parti) > 1 and parti[1].isdigit() else NUOVE_AL_GIORNO
            self.prepara_e_manda(chat, min(n, 10))
        elif comando == "/cerca":
            self.prepara_e_manda(chat, NUOVE_AL_GIORNO, cerca=True)
        elif comando == "/stato":
            c = invio.conteggi(self.registro.stato())
            nomi = {"preparata": "da rivedere", "confermata": "da inviare da te", "inviata": "inviate", "scartata": "scartate", "scaduta": "scadute"}
            self.bot.scrivi(chat, "📊 " + (", ".join(f"{nomi.get(k, k)}: {v}" for k, v in c.items()) or "ancora nessuna candidatura"))
        elif comando == "/solleciti":
            self._solleciti(chat, anche_se_vuoto=True)
        elif comando == "/imparo":
            if len(parti) < 2:
                elenco = c4.competenze_in_apprendimento()
                self.bot.scrivi(chat, ("Competenze che stai imparando: " + ", ".join(elenco)) if elenco else
                                "Scrivi /imparo seguito dalla competenza (es. /imparo SAP): nei CV comparirà come «In apprendimento».")
            else:
                esito = c4.segna_in_apprendimento(" ".join(parti[1:]))
                self.bot.scrivi(chat, esito["messaggio"])
                if esito.get("da_rifare"):
                    self.bot.scrivi(chat, f"✍️ Rifaccio il CV di {len(esito['da_rifare'])} candidature che la chiedevano…")
                    c4.rifai_candidature(esito["da_rifare"])
                    self.manda_da_rivedere(chat)
        elif comando == "/conosco":
            if len(parti) < 2:
                elenco = c4.competenze_confermate()
                self.bot.scrivi(chat, ("Competenze che hai confermato: " + ", ".join(elenco)) if elenco else
                                "Scrivi /conosco seguito dalla competenza (es. /conosco SAP): entrerà nei CV quando un annuncio la chiede.")
            else:
                esito = c4.conferma_competenza(" ".join(parti[1:]))
                self.bot.scrivi(chat, esito["messaggio"])
                if esito.get("da_rifare"):
                    self.bot.scrivi(chat, f"✍️ Rifaccio il CV di {len(esito['da_rifare'])} candidature che la chiedevano…")
                    c4.rifai_candidature(esito["da_rifare"])
                    self.manda_da_rivedere(chat)
        else:
            self.bot.scrivi(chat, "Non ho capito. " + AIUTO)

    def _rimanda(self, chat: int, cartella: str) -> None:
        s = self._scheda(cartella)
        s.pop("notificata", None)
        self._salva_scheda(cartella, s)
        self.manda_da_rivedere(chat)

    def _solleciti(self, chat: int, anche_se_vuoto: bool = False) -> None:
        voci = invio.da_sollecitare(self.registro.stato())
        if not voci:
            if anche_se_vuoto:
                self.bot.scrivi(chat, "Nessun sollecito da fare per ora.")
            return
        righe = []
        for v in voci:
            s = self._scheda(v["cartella"])
            righe.append(f"• {s['annuncio'].get('azienda')} – {s['annuncio'].get('titolo')} (inviata il {v['quando'][:10]})")
        self.bot.scrivi(chat, f"⏰ Inviate da almeno {invio.GIORNI_SOLLECITO} giorni senza risposta: valuta un breve sollecito.\n" + "\n".join(righe))

    # ---------- giro del mattino ----------
    def giro_se_serve(self, chat: int) -> None:
        st = self._stato()
        oggi = date.today().isoformat()
        adesso = datetime.now()
        if st.get("ultimo_giro") == oggi or (adesso.hour, adesso.minute) < ORA_GIRO:
            return
        st["ultimo_giro"] = oggi
        self._salva_stato(st)
        try:
            self.prepara_e_manda(chat, NUOVE_AL_GIORNO, cerca=True)
            self._solleciti(chat)
        except Exception as e:  # noqa: BLE001
            log.exception("Giro del mattino non riuscito")
            self.bot.scrivi(chat, f"⚠️ Il giro del mattino non è riuscito ({type(e).__name__}). Riprovo domani, o scrivi /cerca.")

    # ---------- ciclo ----------
    def esegui(self) -> None:
        offset = self._stato().get("offset", 0)
        log.info("Servizio delle candidature avviato")
        threading.Thread(target=self._giro_scadenze, daemon=True, name="scadenze").start()
        while True:
            try:
                chat = self.bot.chat()
                for u in self.bot.aggiornamenti(offset):
                    offset = u["update_id"] + 1
                    st = self._stato()
                    st["offset"] = offset
                    self._salva_stato(st)
                    cb, msg = u.get("callback_query"), u.get("message")
                    da = (cb or {}).get("from", {}).get("id") or ((msg or {}).get("chat") or {}).get("id")
                    if chat is None and msg and (msg.get("chat") or {}).get("type") == "private":
                        chat = msg["chat"]["id"]  # il primo che scrive al bot nuovo è il titolare
                        self.bot.ricorda_chat(chat)
                        log.info("Chat del titolare salvata")
                    if da != chat:
                        continue  # chiunque altro viene ignorato
                    if cb:
                        self.pulsante(chat, cb)
                    elif msg and msg.get("text"):
                        self.messaggio(chat, msg["text"])
                if chat is not None:
                    self.giro_se_serve(chat)
            except KeyboardInterrupt:
                return
            except Exception as e:  # noqa: BLE001
                log.warning("Errore nel ciclo del bot: %s: %s (riprovo tra 30 s)", type(e).__name__, str(e)[:200])
                time.sleep(30)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf8")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # httpx scriverebbe ogni indirizzo chiamato, che per Telegram contiene il token del bot: nel registro solo gli avvisi
    for nome in ("httpx", "httpcore"):
        logging.getLogger(nome).setLevel(logging.WARNING)
    c3.carica_env()
    tok = tg.token()
    if not tok:
        print("Manca TELEGRAM_TOKEN_CANDIDATURE nel file .env: crea il bot con @BotFather e incolla il token lì.")
        sys.exit(1)
    if tok == (os.environ.get("TELEGRAM_BOT_TOKEN") or "").strip():
        print("TELEGRAM_TOKEN_CANDIDATURE è il token del bot degli investimenti: due programmi sullo stesso bot si rubano i messaggi. "
              "Crea un bot nuovo con @BotFather e usa il suo token.")
        sys.exit(1)
    Servizio(tg.Bot(tok, DATI / "telegram.json")).esegui()


if __name__ == "__main__":
    main()
