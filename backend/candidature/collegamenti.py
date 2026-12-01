"""Collegamenti guidati (01/12): Jooble, la casella Gmail con gli avvisi di LinkedIn/Indeed e il bot Telegram, impostati dalla
pagina invece che scrivendo a mano nel file .env. Pensato per chi usa il programma senza il CV del programma (modalità «Claude»).

Le chiavi si scrivono solo nel file .env del PC e non tornano mai alla pagina (che vede solo «impostata sì/no»).
Ogni collegamento ha la sua prova: una ricerca su Jooble, la lettura della casella (solo lettura), getMe di Telegram.
"""
from __future__ import annotations

import os
import re
from pathlib import Path

RADICE = Path(__file__).resolve().parents[2]
ENV = RADICE / ".env"

CHIAVI = {
    "jooble_it": "JOOBLE_API_KEY_IT", "jooble_ch": "JOOBLE_API_KEY_CH", "jooble_gb": "JOOBLE_API_KEY_GB", "jooble_us": "JOOBLE_API_KEY",
    "email_indirizzo": "EMAIL_INDIRIZZO", "email_password": "EMAIL_PASSWORD_APP", "telegram": "TELEGRAM_TOKEN_CANDIDATURE",
}
FORMATO = {
    "email_indirizzo": re.compile(r"^[^@\s]+@[^@\s]+\.[a-z]{2,}$", re.I),
    "email_password": re.compile(r"^[a-z]{16}$", re.I),           # password per le app di Google: 16 lettere (gli spazi si tolgono)
    "telegram": re.compile(r"^\d{5,}:[A-Za-z0-9_-]{30,}$"),
}


def pulisci(nome: str, valore: str) -> str:
    v = (valore or "").strip()
    if nome == "email_password":
        v = v.replace(" ", "")
    return v


def controlla(nome: str, valore: str) -> str | None:
    """Il problema del valore scritto (None se va bene)."""
    if nome not in CHIAVI:
        return "Collegamento sconosciuto."
    if not valore:
        return None  # vuoto = togliere il collegamento
    if "\n" in valore or "=" in valore and nome != "email_password":
        return "Il valore contiene caratteri non validi: incolla solo la chiave."
    f = FORMATO.get(nome)
    if f and not f.search(valore):
        return {"email_indirizzo": "Non sembra un indirizzo email.",
                "email_password": "La password per le app di Google è di 16 lettere (quella normale di Gmail non funziona).",
                "telegram": "Non sembra un token di Telegram (numeri, due punti, poi lettere e numeri)."}[nome]
    return None


def imposta_env(variabile: str, valore: str, file: Path = ENV) -> None:
    """Scrive (o toglie, se vuoto) una riga del .env lasciando com'è tutto il resto; aggiorna anche questo processo."""
    righe = file.read_text(encoding="utf-8-sig").splitlines() if file.exists() else []
    nuova, trovata = f"{variabile}={valore}", False
    for i, r in enumerate(righe):
        if r.split("=", 1)[0].strip() == variabile and not r.lstrip().startswith("#"):
            righe[i], trovata = nuova, True
    if not trovata:
        righe.append(nuova)
    file.write_text("\n".join(righe) + "\n", encoding="utf8")
    if valore:
        os.environ[variabile] = valore
    else:
        os.environ.pop(variabile, None)


def stato() -> dict:
    """Cosa è collegato (mai i valori)."""
    return {nome: bool((os.environ.get(v) or "").strip()) for nome, v in CHIAVI.items()}


def prova_jooble(http, paese: str, parole: str, luogo: str) -> dict:
    from . import jooble
    k = jooble.chiave(paese)
    if not k:
        return {"ok": False, "messaggio": "Manca la chiave di Jooble per questo paese."}
    r = http.post(f"{jooble.HOST[paese]}/api/{k}", json={"keywords": parole, "location": luogo, "page": "1"})
    if r.status_code in (401, 403, 404):
        return {"ok": False, "messaggio": "Jooble rifiuta la chiave: controlla di averla copiata tutta (e che sia del paese giusto)."}
    if r.status_code == 429:
        return {"ok": True, "messaggio": "La chiave funziona, ma oggi ha finito le ricerche: domani riparte."}
    if r.status_code != 200:
        return {"ok": False, "messaggio": f"Jooble non risponde come previsto (codice {r.status_code}): riprova più tardi."}
    n = (r.json() or {}).get("totalCount") or len((r.json() or {}).get("jobs") or [])
    return {"ok": True, "messaggio": f"✓ Jooble collegato: «{parole}» a {luogo or 'tutto il paese'} trova {n} annunci."}


def prova_email() -> dict:
    from collections import Counter

    from . import avvisi_email as ae
    indirizzo, password = os.environ.get("EMAIL_INDIRIZZO", "").strip(), os.environ.get("EMAIL_PASSWORD_APP", "").replace(" ", "")
    if not indirizzo or not password:
        return {"ok": False, "messaggio": "Scrivi prima indirizzo e password per le app."}
    try:
        trovati = ae.leggi_casella(indirizzo, password, giorni=30)
    except Exception as e:  # noqa: BLE001
        testo = str(e)
        if "AUTHENTICATIONFAILED" in testo.upper() or "credentials" in testo.lower():
            return {"ok": False, "messaggio": "Gmail rifiuta l'accesso: serve la password per le app (16 lettere), non quella normale, "
                                              "e in Gmail deve essere attivo l'accesso IMAP (Impostazioni → Inoltro e POP/IMAP)."}
        return {"ok": False, "messaggio": f"Casella non letta ({type(e).__name__}): riprova tra poco."}
    if not trovati:
        return {"ok": True, "messaggio": "✓ Casella collegata. Non ci sono ancora email di avviso degli ultimi 30 giorni: crea gli avvisi "
                                         "su LinkedIn (e Indeed) con invio per email ogni giorno; il programma li leggerà da domani."}
    nomi = {"linkedin": "LinkedIn", "indeed": "Indeed", "glassdoor": "Glassdoor", "infojobs": "InfoJobs"}
    c = Counter(a.get("fonte") for a in trovati)
    return {"ok": True, "messaggio": "✓ Casella collegata: " + ", ".join(f"{nomi.get(k, k)} {v} annunci" for k, v in c.most_common())
            + " negli avvisi degli ultimi 30 giorni."}


def prova_telegram(http) -> dict:
    tok = (os.environ.get("TELEGRAM_TOKEN_CANDIDATURE") or "").strip()
    if not tok:
        return {"ok": False, "messaggio": "Scrivi prima il token del bot."}
    r = http.get(f"https://api.telegram.org/bot{tok}/getMe")
    if r.status_code != 200:
        return {"ok": False, "messaggio": "Telegram rifiuta il token: ricopialo da @BotFather."}
    nome = (r.json().get("result") or {}).get("username")
    return {"ok": True, "messaggio": f"✓ Bot @{nome} collegato. Ora apri Telegram e scrivigli un messaggio qualsiasi: da quel momento "
                                     "risponderà solo a te e ogni mattina ti manderà gli annunci nuovi."}
