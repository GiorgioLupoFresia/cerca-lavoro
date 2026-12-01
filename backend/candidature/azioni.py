"""Azioni sulle candidature, uguali per il bot Telegram e per la pagina web: conferma (email: spedisce; altrimenti la mandi tu),
segnata come inviata, scartata, lettera da rifare. Restituiscono un messaggio per la persona e non lanciano errori."""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import c4, invio

DATI = Path(__file__).resolve().parents[2] / "dati"


def registro() -> invio.Registro:
    return invio.Registro(DATI / "uscita" / "registro.json")


def leggi(cartella: str) -> dict | None:
    f = c4.CARTELLA / cartella / "scheda.json"
    return json.loads(f.read_text(encoding="utf8")) if f.exists() and "/" not in cartella and "\\" not in cartella and ".." not in cartella else None


def salva(cartella: str, s: dict) -> None:
    (c4.CARTELLA / cartella / "scheda.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf8")


def etichetta(s: dict) -> str:
    a = s["annuncio"]
    return f"{a.get('azienda') or ''} – {a.get('titolo')}"


def esegui(tipo: str, cartella: str, richiesta: str = "") -> dict:
    """tipo: conferma | inviata | scarta | scaduta | modifica. → {"ok", "messaggio", "stato", "dove"?}"""
    s = leggi(cartella)
    if s is None:
        return {"ok": False, "messaggio": "Candidatura non trovata."}
    if s.get("stato") in ("inviata", "scartata", "scaduta") and tipo != "inviata":
        return {"ok": False, "messaggio": f"Già {s['stato']}.", "stato": s["stato"]}
    reg = registro()
    come = s["come_candidarsi"]
    if tipo == "conferma":
        if come["modo"] == "email" and not c4.ha_lettera(s):
            return {"ok": False, "messaggio": "Per l'email serve la lettera: premi «Scrivi la lettera», leggila e poi conferma."}
        if come["modo"] == "email":
            return _spedisci(cartella, s, reg)
        s["stato"] = "da_inviare_tu"
        salva(cartella, s)
        reg.aggiungi(cartella, "confermata", modo=come["modo"])
        return {"ok": True, "stato": s["stato"], "dove": come.get("dove"),
                "messaggio": f"👍 {etichetta(s)}\nApri il link, compila il modulo e carica i due PDF; poi segnala che l'hai inviata, "
                             f"così ti ricordo il sollecito tra {invio.GIORNI_SOLLECITO} giorni."}
    if tipo == "inviata":
        s["stato"] = "inviata"
        salva(cartella, s)
        reg.aggiungi(cartella, "inviata", modo=come["modo"])
        return {"ok": True, "stato": "inviata", "messaggio": f"📬 Segnata come inviata: {etichetta(s)}. Sollecito tra {invio.GIORNI_SOLLECITO} giorni se non rispondono."}
    if tipo == "scarta":
        s["stato"] = "scartata"
        salva(cartella, s)
        reg.aggiungi(cartella, "scartata")
        return {"ok": True, "stato": "scartata", "messaggio": f"🗑 Scartata: {etichetta(s)}"}
    if tipo == "scaduta":  # 01/12: l'annuncio è chiuso (es. LinkedIn, che non si controlla da solo)
        from . import scadenze
        s["stato"] = "scaduta"
        salva(cartella, s)
        reg.aggiungi(cartella, "scaduta", come="a mano")
        scadenze.segna_scaduto(s["annuncio"])
        return {"ok": True, "stato": "scaduta", "messaggio": f"⌛ Annuncio chiuso: {etichetta(s)}. La trovi in «Scadute»."}
    if tipo == "modifica":
        if not richiesta.strip():
            return {"ok": False, "messaggio": "Scrivi cosa cambiare nella lettera."}
        try:
            nuova = c4.rifai_lettera(cartella, richiesta.strip())
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "messaggio": f"Lettera non rifatta ({type(e).__name__})."}
        nuova.pop("notificata", None)
        salva(cartella, nuova)
        return {"ok": True, "stato": "da_rivedere", "messaggio": "✍️ Lettera rifatta: controllala prima di confermare."}
    return {"ok": False, "messaggio": "Azione sconosciuta."}


def _spedisci(cartella: str, s: dict, reg: invio.Registro) -> dict:
    indirizzo, password = os.environ.get("EMAIL_INDIRIZZO", "").strip(), os.environ.get("EMAIL_PASSWORD_APP", "").strip()
    if not indirizzo or not password:
        return {"ok": False, "messaggio": "❌ Non posso spedire: mancano EMAIL_INDIRIZZO ed EMAIL_PASSWORD_APP nel file .env."}
    cv = json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8"))
    dati = s | {"_testo_lettera": (c4.CARTELLA / cartella / "lettera.txt").read_text(encoding="utf8")}
    try:
        invio.spedisci(invio.componi(dati, cv, indirizzo, c4.CARTELLA / cartella), indirizzo, password)
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "messaggio": f"❌ Invio non riuscito ({type(e).__name__}: {str(e)[:150]}). La candidatura resta da rivedere."}
    s["stato"] = "inviata"
    salva(cartella, s)
    reg.aggiungi(cartella, "inviata", modo="email", a=s["come_candidarsi"]["dove"])
    return {"ok": True, "stato": "inviata", "messaggio": f"📬 Inviata a {s['come_candidarsi']['dove']} con CV e lettera. Sollecito tra {invio.GIORNI_SOLLECITO} giorni."}
