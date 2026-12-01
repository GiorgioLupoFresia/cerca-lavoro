"""Profilo di ricerca (C2): ruoli, zone, lingue e priorità del titolare → le ricerche da fare sulle fonti ufficiali.

Logica pura con test. Il profilo vero sta in dati/profilo.json (fuori da git); profilo.esempio.json è il modello.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

PESI_PREDEFINITI = {"formazione": 0.3, "stipendio": 0.25, "dimensione": 0.2, "internazionalita": 0.25}
FILE_PROFILO = Path(__file__).resolve().parents[2] / "dati" / "profilo.json"
LIVELLI = ("neolaureato", "esperto", "qualsiasi")
_attivo: dict = {}


def attivo(file: Path | None = None) -> dict:
    """Il profilo della persona che usa il programma (riletto quando il file cambia); {} se non c'è."""
    f = file or FILE_PROFILO
    try:
        m = f.stat().st_mtime
    except OSError:
        return {}
    if _attivo.get("chiave") != (str(f), m):
        try:
            _attivo.update(chiave=(str(f), m), profilo=json.loads(f.read_text(encoding="utf-8-sig")))
        except ValueError:
            return {}
    return _attivo["profilo"]


def regex_da_parole(parole: list[str] | None) -> re.Pattern | None:
    """Un elenco di parole o frasi scritte dalla persona → una regola di ricerca nel titolo (maiuscole indifferenti).
    «logistic*» = logistic, logistica, logistics…; gli spazi valgono anche per più spazi."""
    parti = []
    for x in parole or []:
        x = (x or "").strip()
        if not x:
            continue
        r = re.escape(x).replace(r"\*", r"\w*").replace(r"\ ", r"\s+")
        parti.append(r"\b" + r + ("" if x.endswith("*") else r"\b"))
    return re.compile("(?i)" + "|".join(parti)) if parti else None


def carica(percorso: str | Path) -> dict:
    p = json.loads(Path(percorso).read_text(encoding="utf-8-sig"))
    problemi = controlla(p)
    if problemi:
        raise ValueError("; ".join(problemi))
    return p


def controlla(p: dict) -> list[str]:
    problemi = []
    if not p.get("ruoli"):
        problemi.append("Manca almeno un ruolo")
    if not p.get("zone"):
        problemi.append("Manca almeno una zona")
    for z in p.get("zone") or []:
        if z.get("paese") not in ("it", "ch", "gb", "us"):
            problemi.append(f"Paese non gestito: {z.get('paese')}")
    for r in p.get("ruoli") or []:
        if not (r.get("en") or r.get("it")):
            problemi.append("Un ruolo non ha né il nome in inglese né quello in italiano")
    if p.get("livello", "neolaureato") not in LIVELLI:
        problemi.append(f"Livello sconosciuto: {p.get('livello')} (si può scegliere tra {', '.join(LIVELLI)})")
    pesi = p.get("priorita") or PESI_PREDEFINITI
    if abs(sum(pesi.values()) - 1) > 0.01:
        problemi.append("Le priorità devono sommare a 1")
    return problemi


def ricerche(p: dict) -> list[dict]:
    """Una ricerca per zona e ruolo, con le parole nella lingua del paese (in Italia anche in inglese: molti annunci lo sono)."""
    out = []
    for z in p["zone"]:
        for r in p["ruoli"]:
            parole = [x for x in ([r.get("en")] + ([r.get("it")] if z["paese"] == "it" else [])) if x]
            for q in parole:
                out.append({"paese": z["paese"], "luogo": z["luogo"], "raggio_km": z.get("raggio_km", 30), "parole": q,
                            "ruolo": r.get("en") or r.get("it"), "remoto": bool(z.get("anche_remoto"))})
    # tirocini nelle grandi società di consulenza scelte (in Italia e in Svizzera: lì lo stage dopo la laurea è un ingresso tipico)
    for z in p["zone"]:
        if z["paese"] not in ("it", "ch"):
            continue
        for azienda in p.get("stage_presso") or []:
            for q in ([f"{azienda} stage", f"{azienda} internship"] if z["paese"] == "it" else [f"{azienda} internship"]):
                out.append({"paese": z["paese"], "luogo": z["luogo"], "raggio_km": z.get("raggio_km", 30), "parole": q,
                            "ruolo": f"stage {azienda}", "remoto": False})
    return out


LIVELLI_ESCLUSI = re.compile(r"(?i)\b(senior|sr\.?|lead|head of|director|manager|principal|staff|vp|chief|10\+|8\+|7\+|5\+ years)\b")
SEMPRE_ALTI = re.compile(r"(?i)\b(senior|sr\.?|director|head of|principal|vp|chief)\b")
LIVELLI_GIUSTI = re.compile(r"(?i)\b(graduate|junior|jr\.?|entry|trainee|intern(ship)?|stage|tirocinio|neolaureat\w*|apprentice|associate|analyst|0-2|1-3 years|early career)\b")


SOLO_DIREZIONE = re.compile(r"(?i)\b(director|direttore|direttrice|head of|vp|vice president|chief|c-level|ceo|cfo|coo)\b")


def livello(titolo: str, testo: str = "", quale: str | None = None) -> str:
    """«adatto», «da_valutare» o «troppo_alto» dal titolo e dalla descrizione dell'annuncio, secondo il livello del profilo
    (`quale`, altrimenti quello del profilo attivo): neolaureato (predefinito), esperto (escluse solo le direzioni) o qualsiasi."""
    quale = quale or attivo().get("livello") or "neolaureato"
    if quale == "qualsiasi":
        return "adatto"
    if quale == "esperto":
        return "troppo_alto" if SOLO_DIREZIONE.search(titolo or "") else "adatto"
    # 25/11: «Graduate operations manager» non è un ruolo da manager esperto: graduate/intern/junior/trainee nel titolo vincono su
    # «manager» o «lead», ma non su senior, director, head of
    ingresso = re.search(r"(?i)\b(graduate|trainee|intern(ship)?|junior|stage|tirocinio)\b", titolo or "")
    if LIVELLI_ESCLUSI.search(titolo or "") and not (ingresso and not SEMPRE_ALTI.search(titolo or "")):
        return "troppo_alto"
    if LIVELLI_GIUSTI.search((titolo or "") + " " + (testo or "")[:1500]):
        return "adatto"
    return "da_valutare"


MESI_IT = {"gennaio": 1, "febbraio": 2, "marzo": 3, "aprile": 4, "maggio": 5, "giugno": 6, "luglio": 7, "agosto": 8,
           "settembre": 9, "ottobre": 10, "novembre": 11, "dicembre": 12}


def esperienze_da_linkedin(testo: str) -> list[dict]:
    """Le esperienze dal PDF «Salva in PDF» di LinkedIn: azienda, ruolo, mese e anno di inizio e fine."""
    righe = [r.strip() for r in testo.splitlines()]
    data = re.compile(r"(?i)^(" + "|".join(MESI_IT) + r")\s+(\d{4})\s*-\s*(?:(" + "|".join(MESI_IT) + r")\s+(\d{4})|(presente|present))")
    out = []
    for i, r in enumerate(righe):
        m = data.match(r)
        if m and i >= 2:
            out.append({"azienda": righe[i - 2], "ruolo": righe[i - 1],
                        "inizio": f"{int(m.group(2))}-{MESI_IT[m.group(1).lower()]:02d}",
                        "fine": None if m.group(5) else f"{int(m.group(4))}-{MESI_IT[m.group(3).lower()]:02d}",
                        "luogo": righe[i + 1] if i + 1 < len(righe) else ""})
    return out
