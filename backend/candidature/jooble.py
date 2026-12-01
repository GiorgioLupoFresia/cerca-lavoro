"""Annunci da Jooble (API ufficiale gratuita, C3). Ogni chiave vale per un paese: JOOBLE_API_KEY (Stati Uniti, jooble.org),
JOOBLE_API_KEY_IT, JOOBLE_API_KEY_CH, JOOBLE_API_KEY_GB nel file .env (mai su GitHub).

Ogni chiave ha un limite di richieste al giorno: le risposte si ricordano (dati/cache/jooble.json) e per 20 ore non si richiedono;
gli annunci visti negli ultimi 14 giorni restano anche se un giorno il limite scatta.
"""
from __future__ import annotations

import hashlib
import os
import re
import time

import httpx

HOST = {"us": "https://jooble.org", "it": "https://it.jooble.org", "ch": "https://ch.jooble.org", "gb": "https://uk.jooble.org"}
VARIABILE = {"us": "JOOBLE_API_KEY", "it": "JOOBLE_API_KEY_IT", "ch": "JOOBLE_API_KEY_CH", "gb": "JOOBLE_API_KEY_GB"}
VALIDITA_S = 20 * 3600       # una ricerca fatta da meno di 20 ore non si ripete
CONSERVA_S = 14 * 86400      # i risultati più vecchi di 14 giorni si dimenticano


class LimiteJooble(Exception):
    """La chiave di quel paese ha finito le richieste del giorno."""


def chiave(paese: str) -> str | None:
    return (os.environ.get(VARIABILE[paese]) or "").strip() or None


NON_AZIENDE = {"greenhouse", "ashby", "lever", "workday", "smartrecruiters", "icims", "indeed", "linkedin", "confidential", "commerce", ""}


def normalizza(paese: str, j: dict) -> dict:
    luogo = j.get("location") or ""
    testo = re.sub(r"<[^>]+>", " ", j.get("snippet") or "")
    azienda = (j.get("company") or "").strip()
    if azienda.lower() in NON_AZIENDE or azienda.lower().startswith("confidential"):
        azienda = ""  # il nome del sistema di selezione o «riservato» non è l'azienda
    return {"fonte": "jooble", "azienda": azienda, "id": str(j.get("id") or hashlib.sha1((j.get("link") or "").encode()).hexdigest()[:16]),
            "titolo": (j.get("title") or "").strip(), "luogo": luogo, "paese": paese, "remoto": "remote" in (luogo + " " + (j.get("type") or "")).lower(),
            "url": j.get("link") or "", "data": (j.get("updated") or "")[:10], "testo": re.sub(r"\s+", " ", testo).strip(),
            "stipendio_testo": j.get("salary") or "", "sito_origine": j.get("source") or ""}


def chiave_ricerca(paese: str, parole: str, luogo: str, raggio_km: int) -> str:
    return f"{paese}|{parole.lower()}|{luogo.lower()}|{raggio_km}"


def da_rifare(memoria: dict, k: str, adesso: float | None = None) -> bool:
    """La ricerca non c'è nella memoria o è più vecchia di 20 ore."""
    v = memoria.get(k)
    return not v or (adesso or time.time()) - v.get("quando", 0) > VALIDITA_S


def pulisci(memoria: dict, adesso: float | None = None) -> dict:
    """Toglie le ricerche più vecchie di 14 giorni."""
    adesso = adesso or time.time()
    return {k: v for k, v in memoria.items() if adesso - v.get("quando", 0) <= CONSERVA_S}


def cerca(http: httpx.Client, paese: str, parole: str, luogo: str = "", raggio_km: int = 40, pagine: int = 2) -> list[dict]:
    """Una ricerca su Jooble (più pagine). LimiteJooble se la chiave ha finito le richieste del giorno."""
    k = chiave(paese)
    if not k:
        return []
    out = []
    for pagina in range(1, pagine + 1):
        r = http.post(f"{HOST[paese]}/api/{k}", json={"keywords": parole, "location": luogo, "radius": str(raggio_km), "page": str(pagina)})
        if r.status_code == 429:
            raise LimiteJooble(paese)
        if r.status_code != 200:
            break
        lavori = (r.json() or {}).get("jobs") or []
        out += [normalizza(paese, j) for j in lavori]
        if len(lavori) < 20:
            break
    return out
