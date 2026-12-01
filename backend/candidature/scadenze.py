"""Annunci scaduti (01/12): controlla se un annuncio è ancora aperto e toglie quelli chiusi dagli annunci e dalle candidature preparate.

Come si capisce:
- Jooble: il link di un annuncio scaduto rimanda alla pagina di ricerca (/SearchResult) invece che all'annuncio;
- SmartRecruiters, Greenhouse, Lever: l'annuncio non c'è più nelle loro interfacce pubbliche (404);
- LinkedIn e Indeed (dagli avvisi via email): nessun controllo automatico (regola: niente automazioni su LinkedIn), solo a mano
  con il pulsante «Scaduto», e oltre i 30 giorni dall'email l'annuncio esce comunque dalla lettura della casella.
Se il sito non risponde o blocca la richiesta l'esito è «sconosciuto» e l'annuncio resta: meglio uno scaduto in più che uno buono perso.
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

DATI = Path(__file__).resolve().parents[2] / "dati"
FILE = DATI / "cache" / "scadenze.json"
RICONTROLLA_S = 20 * 3600          # un annuncio aperto (o non chiaro) si ricontrolla dopo 20 ore
PAUSA_BLOCCO_S = 3 * 3600          # se Jooble blocca le richieste, lo si lascia stare per 3 ore
FRENO = "_freno_jooble"            # nella memoria: fino a quando non interrogare Jooble
STATI_APERTI = ("da_rivedere", "da_inviare_tu")
SENZA_CONTROLLO = ("linkedin", "indeed")


def chiave(a: dict) -> str:
    return f"{a.get('fonte')}|{a.get('id')}"


def leggi() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def salva(m: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf8")


def e_scaduto(a: dict, memoria: dict | None = None) -> bool:
    return ((memoria if memoria is not None else leggi()).get(chiave(a)) or {}).get("esito") == "scaduto"


def segna_scaduto(a: dict, come: str = "a mano") -> None:
    m = leggi()
    m[chiave(a)] = {"esito": "scaduto", "quando": time.time(), "come": come}
    salva(m)


def esito_jooble(stato: int, url_finale: str) -> str:
    """Da Jooble è affidabile solo «chiuso» (rimanda alla ricerca). La sua pagina di passaggio non dice se l'annuncio
    sull'altro sito è aperto (01/12: PwC risultava aperto ed era chiuso): «non_chiaro», si ricontrolla."""
    if "/searchresult" in url_finale.lower():
        return "scaduto"
    return "non_chiaro" if stato == 200 else "sconosciuto"


def esito_api(stato: int) -> str:
    return "scaduto" if stato in (404, 410) else "aperto" if stato == 200 else "sconosciuto"


def indirizzo_controllo(a: dict, piattaforme: dict) -> str | None:
    """L'indirizzo da leggere per sapere se l'annuncio è aperto (None = non si controlla)."""
    fonte, ident = a.get("fonte"), str(a.get("id") or "")
    if fonte == "jooble":
        return a.get("url") or None
    if fonte == "smartrecruiters":
        m = re.search(r"smartrecruiters\.com/([^/]+)/", a.get("url") or "")
        return f"https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings/{ident}" if m and ident else None
    p = piattaforme.get(a.get("azienda") or "") or {}
    if p.get("fonte") != fonte or not ident:
        return None
    if fonte == "greenhouse":
        return f"https://boards-api.greenhouse.io/v1/boards/{p['slug']}/jobs/{ident}"
    if fonte == "lever":
        return f"https://api.lever.co/v0/postings/{p['slug']}/{ident}"
    return None  # Ashby non ha l'indirizzo del singolo annuncio


def controlla(http, a: dict, piattaforme: dict, memoria: dict, adesso: float | None = None, pausa=None, freno: dict | None = None) -> str:
    """aperto | scaduto | sconosciuto, con la memoria (uno scaduto resta scaduto; un aperto si ricontrolla dopo 20 ore).
    `freno`: quando Jooble blocca le richieste (protezione anti-robot, 403/429) non lo si interroga più fino al giro dopo."""
    adesso = adesso or time.time()
    k = chiave(a)
    v = memoria.get(k) or {}
    if v.get("esito") == "scaduto":
        return "scaduto"
    if v.get("esito") in ("aperto", "non_chiaro") and adesso - v.get("quando", 0) < RICONTROLLA_S:
        return "aperto" if v["esito"] == "aperto" else "sconosciuto"
    if a.get("fonte") in SENZA_CONTROLLO:
        return "sconosciuto"
    url = indirizzo_controllo(a, piattaforme)
    if not url or (a.get("fonte") == "jooble" and ((freno or {}).get("jooble") or memoria.get(FRENO, 0) > adesso)):
        return "sconosciuto"
    if pausa:
        pausa()
    try:
        r = http.get(url, follow_redirects=True)
        esito = esito_jooble(r.status_code, str(r.url)) if a.get("fonte") == "jooble" else esito_api(r.status_code)
        if a.get("fonte") == "jooble" and r.status_code in (403, 429):
            memoria[FRENO] = adesso + PAUSA_BLOCCO_S
            if freno is not None:
                freno["jooble"] = True
    except Exception:  # noqa: BLE001
        esito = "sconosciuto"
    if esito != "sconosciuto":
        memoria[k] = {"esito": esito, "quando": adesso, "come": "controllo automatico"}
    return "sconosciuto" if esito == "non_chiaro" else esito


def da_controllare(a: dict, memoria: dict, piattaforme: dict, adesso: float) -> bool:
    """Serve una richiesta per questo annuncio (non è già noto né controllato da poco)?"""
    v = memoria.get(chiave(a)) or {}
    if v.get("esito") == "scaduto" or a.get("fonte") in SENZA_CONTROLLO or not indirizzo_controllo(a, piattaforme):
        return False
    return not (v.get("esito") in ("aperto", "non_chiaro") and adesso - v.get("quando", 0) < RICONTROLLA_S)


def _piattaforme() -> dict:
    try:
        return json.loads((DATI / "cache" / "piattaforme.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


def togli_scaduti(http, annunci: list[dict], pausa=None, freno: dict | None = None) -> tuple[list[dict], int]:
    """Gli annunci ancora aperti (o di cui non si sa) e quanti ne sono stati tolti. Gli annunci delle piattaforme
    sono appena stati letti, quindi aperti: si controllano solo quelli di Jooble (ricordati fino a 14 giorni)."""
    memoria, piatt = leggi(), _piattaforme()
    out, tolti = [], 0
    for a in annunci:
        if e_scaduto(a, memoria) or (a.get("fonte") == "jooble" and controlla(http, a, piatt, memoria, pausa=pausa, freno=freno) == "scaduto"):
            tolti += 1
        else:
            out.append(a)
    salva(memoria)
    return out, tolti


def chiudi_candidature_scadute(http, cartella: Path, registro=None, pausa=None, freno: dict | None = None) -> list[str]:
    """Le candidature ancora da mandare il cui annuncio è chiuso passano a «scaduta». → le loro etichette."""
    memoria, piatt = leggi(), _piattaforme()
    chiuse = []
    for f in sorted(cartella.glob("*/scheda.json")):
        s = json.loads(f.read_text(encoding="utf8"))
        if s.get("stato") not in STATI_APERTI:
            continue
        if controlla(http, s["annuncio"], piatt, memoria, pausa=pausa, freno=freno) == "scaduto":
            s["stato"] = "scaduta"
            f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf8")
            if registro is not None:
                registro.aggiungi(f.parent.name, "scaduta")
            a = s["annuncio"]
            chiuse.append(f"{a.get('azienda') or 'azienda non indicata'} – {a.get('titolo')}")
    salva(memoria)
    return chiuse


def _chiudi(f: Path, s: dict, registro) -> str:
    s["stato"] = "scaduta"
    f.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf8")
    if registro is not None:
        registro.aggiungi(f.parent.name, "scaduta")
    a = s["annuncio"]
    return f"{a.get('azienda') or 'azienda non indicata'} – {a.get('titolo')}"


def giro_lento(http, cartella: Path, file_annunci: Path, registro=None, quanti: int = 4, pausa=None,
               adesso: float | None = None) -> tuple[list[str], int]:
    """Pochi controlli alla volta durante il giorno (il servizio lo chiama ogni 20 minuti): prima le candidature preparate,
    poi gli annunci dell'elenco. → (candidature passate a «scaduta», annunci tolti dall'elenco)."""
    adesso = adesso or time.time()
    memoria, piatt = leggi(), _piattaforme()
    schede = []
    for f in sorted(cartella.glob("*/scheda.json")):
        s = json.loads(f.read_text(encoding="utf8"))
        if s.get("stato") in STATI_APERTI:
            schede.append((f, s))
    try:
        annunci = json.loads(file_annunci.read_text(encoding="utf8"))
    except (OSError, ValueError):
        annunci = []
    coda = [a for _, s in schede for a in [s["annuncio"]] if da_controllare(a, memoria, piatt, adesso)]
    coda += [a for a in annunci if da_controllare(a, memoria, piatt, adesso) and chiave(a) not in {chiave(x) for x in coda}]
    fatti = 0
    for a in coda:
        if fatti >= quanti or (a.get("fonte") == "jooble" and memoria.get(FRENO, 0) > adesso):
            continue
        controlla(http, a, piatt, memoria, adesso=adesso, pausa=pausa if fatti else None)
        fatti += 1
    salva(memoria)
    chiuse = [_chiudi(f, s, registro) for f, s in schede if e_scaduto(s["annuncio"], memoria)]
    rimasti = [a for a in annunci if not e_scaduto(a, memoria)]
    if len(rimasti) < len(annunci):
        file_annunci.write_text(json.dumps(rimasti, ensure_ascii=False, indent=1), encoding="utf8")
    return chiuse, len(annunci) - len(rimasti)
