"""Descrizione completa degli annunci (24/11: «i miei CV non hanno mai parole chiave»).

Perché: Jooble (la fonte di quasi tutti gli annunci) dà solo un riassunto di ~300 caratteri e le sue pagine sono protette contro
la lettura automatica (Cloudflare: non si aggira). Senza la descrizione le parole chiave dell'annuncio non si trovano.
Quindi, in ordine:
1. la descrizione incollata dalla persona (pagina o Telegram), salvata per annuncio;
2. il testo già completo della piattaforma (Greenhouse, Lever, Ashby);
3. SmartRecruiters: il dettaglio dell'annuncio dalla sua API pubblica;
4. altrimenti resta il riassunto, segnalato come tale («descrizione»: "riassunto") così la persona sa che può incollarla.
"""
from __future__ import annotations

import html
import json
import re
import ssl
import time
from pathlib import Path

import httpx

DATI = Path(__file__).resolve().parents[2] / "dati"
FILE = DATI / "cache" / "descrizioni.json"
COMPLETA = 800  # sotto questi caratteri è un riassunto
MASSIMO = 15000
MINIMO_INCOLLATA = 200


def pulisci(testo: str) -> str:
    """Da HTML o testo incollato a testo semplice su più righe."""
    t = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", testo or "")
    t = re.sub(r"(?i)<\s*li[^>]*>", "\n• ", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t)).replace("\xa0", " ")
    t = "\n".join(re.sub(r"[ \t]+", " ", r).strip() for r in t.splitlines())
    return re.sub(r"\n{3,}", "\n\n", t).strip()[:MASSIMO]


def _memoria() -> dict:
    try:
        return json.loads(FILE.read_text(encoding="utf8")) if FILE.exists() else {}
    except ValueError:
        return {}


def _salva(m: dict) -> None:
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(m, ensure_ascii=False), encoding="utf8")


def salva_incollata(ident: str, testo: str) -> str:
    """La descrizione incollata dalla persona per un annuncio. ValueError se è troppo corta per essere la descrizione."""
    t = pulisci(testo)
    if len(t) < MINIMO_INCOLLATA:
        raise ValueError(f"Il testo è troppo corto ({len(t)} caratteri): incolla tutta la descrizione dell'annuncio.")
    m = _memoria()
    m[str(ident)] = {"testo": t, "origine": "incollata", "quando": time.strftime("%Y-%m-%d %H:%M")}
    _salva(m)
    return t


def da_smartrecruiters(http: httpx.Client, url: str) -> str | None:
    m = re.search(r"smartrecruiters\.com/([^/?#]+)/(\d+)", url or "")
    if not m:
        return None
    r = http.get(f"https://api.smartrecruiters.com/v1/companies/{m.group(1)}/postings/{m.group(2)}")
    if r.status_code != 200:
        return None
    sezioni = ((r.json().get("jobAd") or {}).get("sections")) or {}
    parti = [pulisci((sezioni.get(k) or {}).get("text") or "") for k in ("jobDescription", "qualifications", "additionalInformation", "companyDescription")]
    return "\n\n".join(p for p in parti if p) or None


def completa(a: dict, http: httpx.Client | None = None) -> dict:
    """L'annuncio con la descrizione migliore disponibile in «testo» e da dove viene in «descrizione»
    (incollata / completa / riassunto). Non modifica l'annuncio ricevuto."""
    a = dict(a)
    ident = str(a.get("id") or "")
    m = _memoria()
    if ident in m:
        return a | {"testo": m[ident]["testo"], "descrizione": m[ident]["origine"]}
    testo = a.get("testo") or a.get("testo_breve") or ""
    if len(testo) >= COMPLETA:
        return a | {"testo": testo, "descrizione": "completa"}
    trovato = None
    if a.get("fonte") == "smartrecruiters":
        proprio = http is None
        http = http or httpx.Client(timeout=25, verify=ssl.create_default_context(), trust_env=False)
        try:
            trovato = da_smartrecruiters(http, a.get("url") or "")
        except httpx.HTTPError:
            trovato = None
        finally:
            if proprio:
                http.close()
    if trovato and len(trovato) > len(testo):
        m[ident] = {"testo": trovato, "origine": "completa", "quando": time.strftime("%Y-%m-%d %H:%M")}
        _salva(m)
        return a | {"testo": trovato, "descrizione": "completa"}
    return a | {"testo": testo, "descrizione": "riassunto"}
