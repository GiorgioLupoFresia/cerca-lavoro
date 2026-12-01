"""Aziende e punteggio «posto dove crescere» (C3).

Dati solo da fonti pubbliche e ufficiali:
- Wikidata (dipendenti, sede, paese, sito): API pubblica della Wikimedia Foundation.
- Registro degli sponsor del visto di lavoro del Regno Unito (gov.uk, file pubblico aggiornato ogni giorno).
- Gli annunci aperti dell'azienda (annunci.py): programmi per neolaureati, ruoli pertinenti, stipendi quando dichiarati.
Il punteggio è calcolato con regole fisse, spiegate voce per voce; quando un dato manca lo dice («non noto»), non lo inventa.
"""
from __future__ import annotations

import csv
import io
import math
import re
import statistics

import httpx

WIKIDATA = "https://www.wikidata.org/w/api.php"
PAESI_WD = {"Q38": "it", "Q39": "ch", "Q145": "gb", "Q30": "us", "Q183": "de", "Q142": "fr", "Q55": "nl", "Q33": "fi", "Q34": "se",
            "Q31": "be", "Q17": "jp", "Q40": "at", "Q29": "es", "Q20": "no", "Q35": "dk", "Q347": "li", "Q27": "ie", "Q41": "gr", "Q16": "ca"}


# ---------- Wikidata ----------

_cortese_wd = None


def _wd(http: httpx.Client, params: dict) -> dict:
    """Una richiesta a Wikidata, al massimo una al secondo; se risponde «troppe richieste» aspetta e riprova."""
    global _cortese_wd
    import time

    from .rete import Cortese

    _cortese_wd = _cortese_wd or Cortese(1.0)
    for tentativo in range(4):
        _cortese_wd.aspetta()
        r = http.get(WIKIDATA, params=params | {"format": "json", "maxlag": 5})
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("application/json") and "error" not in r.json():
            return r.json()
        time.sleep(int(r.headers.get("retry-after") or 0) or 5 * (tentativo + 1))
    raise RuntimeError(f"Wikidata non risponde (codice {r.status_code})")

def cerca_wikidata(http: httpx.Client, nome: str) -> str | None:
    risultati = _wd(http, {"action": "wbsearchentities", "search": nome, "language": "en", "type": "item", "limit": 5}).get("search") or []
    chiave = set(re.findall(r"[a-z0-9]{3,}", nome.lower())) - {"group", "the", "inc", "company", "corporation", "spa", "srl", "ltd"}
    for x in risultati:  # prima un risultato che sia chiaramente un'azienda e con lo stesso nome (niente omonimi)
        etichetta = set(re.findall(r"[a-z0-9]{3,}", ((x.get("label") or "") + " " + " ".join(x.get("aliases") or [])).lower()))
        if chiave and not chiave & etichetta:
            continue
        if re.search(r"(?i)compan|corporat|manufactur|conglomerat|consult|multinational|group|business|firm|enterprise|producer|maker", x.get("description", "")):
            return x["id"]
    return None  # nessun risultato che sia un'azienda (es. una persona con lo stesso nome): meglio nessun dato che uno sbagliato


def _valore(claims: dict, prop: str) -> list:
    out = []
    for c in claims.get(prop) or []:
        v = ((c.get("mainsnak") or {}).get("datavalue") or {}).get("value")
        if v is not None:
            out.append((c.get("rank"), c.get("qualifiers") or {}, v))
    return out


def dati_wikidata(entita: dict) -> dict:
    """Dipendenti (il dato più recente), paese della sede, sito e numero di filiali da un'entità di Wikidata."""
    claims = entita.get("claims") or {}
    dip = []
    for rank, qual, v in _valore(claims, "P1128"):
        quando = ((((qual.get("P585") or [{}])[0].get("datavalue") or {}).get("value") or {}).get("time") or "")[1:5]
        try:
            dip.append((rank == "preferred", quando or "0000", int(float(v["amount"]))))
        except (KeyError, ValueError, TypeError):
            pass
    dip.sort()
    paese = next((PAESI_WD.get(v.get("id"), v.get("id")) for _, _, v in _valore(claims, "P17")), None)
    sito = next((v for _, _, v in _valore(claims, "P856")), None)
    return {"wikidata": entita.get("id"), "nome_wikidata": ((entita.get("labels") or {}).get("en") or {}).get("value"),
            "dipendenti": dip[-1][2] if dip else None, "dipendenti_anno": (dip[-1][1] if dip and dip[-1][1] != "0000" else None),
            "paese_sede": paese, "sito": sito, "filiali": len(claims.get("P355") or [])}


def arricchisci(http: httpx.Client, azienda: dict) -> dict:
    q = cerca_wikidata(http, azienda.get("wikidata") or azienda["nome"])
    if not q:
        return {"wikidata": None}
    d = _wd(http, {"action": "wbgetentities", "ids": q, "props": "claims|labels", "languages": "en"})
    return dati_wikidata((d.get("entities") or {}).get(q) or {})


# ---------- Agenzie e aziende da non considerare ----------

AGENZIE = re.compile(r"(?i)\b(staffing|recruit\w*|talent|search|personnel|workforce|employment|headhunt\w*|placement|"
                     r"robert half|adecco|randstad|manpower\w*|kelly services|aerotek|insight global|hays|michael page|page personnel|"
                     r"gi group|umana|orienta|synergie|kforce|tekSystems|actalent|aston carter|allegis|express employment|volt|"
                     r"jobot|system one|laborup|cybercoders|lucas group|beacon hill|apex systems|motion recruitment|collabera|ettain|"
                     r"hospital|health system|university|college|school|county|city of|state of|department of)\b")


def e_agenzia(nome: str) -> bool:
    """Agenzia di selezione o di lavoro interinale (l'annuncio è per un cliente che non si conosce) o ente non aziendale."""
    return bool(AGENZIE.search(nome or ""))


# ---------- Sponsor del visto (Regno Unito) ----------

def sponsor_uk(http: httpx.Client) -> set[str]:
    """Nomi delle organizzazioni autorizzate a sponsorizzare il visto Skilled Worker (registro ufficiale gov.uk)."""
    meta = http.get("https://www.gov.uk/api/content/government/publications/register-of-licensed-sponsors-workers").json()
    url = next(a["url"] for a in meta["details"]["attachments"] if a.get("url", "").endswith(".csv"))
    testo = http.get(url).text
    nomi = set()
    for riga in csv.DictReader(io.StringIO(testo)):
        rotta = riga.get("Route") or ""
        if "Skilled Worker" in rotta or "Worker" in rotta:
            nomi.add(norm_nome(riga.get("Organisation Name") or ""))
    return nomi


def norm_nome(n: str) -> str:
    n = re.sub(r"(?i)\b(limited|ltd|plc|llp|uk|u\.k\.|the|group|holdings?|services|international|company|co|inc|s\.?p\.?a\.?|s\.?r\.?l\.?|ag|sa)\b", " ", n)
    return " ".join(re.findall(r"[a-z0-9&]+", n.lower()))


def e_sponsor(nome: str, sponsor: set[str]) -> bool:
    """L'azienda (o una sua società con lo stesso nome all'inizio) è nel registro."""
    n = norm_nome(nome)
    if not n:
        return False
    return n in sponsor or any(s.startswith(n + " ") for s in sponsor)


# ---------- Punteggio ----------

def voto_dimensione(dip: int | None) -> tuple[float, str]:
    if dip is None:
        return 0.5, "dipendenti non noti"
    v = min(1.0, max(0.1, (math.log10(max(dip, 10)) - 1.3) / 3.4))  # 20 → 0,1 · 1.000 → 0,5 · 50.000 → 1
    return round(v, 2), f"{dip:,} dipendenti".replace(",", ".")


def voto_internazionalita(az: dict, dati: dict) -> tuple[float, str]:
    zone = set(az.get("zone") or [])
    sede = dati.get("paese_sede")
    if az.get("nuova") and not sede:  # trovata dagli annunci, senza dati pubblici: i paesi degli annunci non bastano
        return 0.5, "non nota (azienda trovata negli annunci, senza dati pubblici)"
    if len(zone) >= 3 and (dati.get("dipendenti") or 0) >= 10000:
        return 1.0, f"multinazionale presente in {len(zone)} dei tuoi paesi"
    if sede and sede != "it":
        return 0.8, f"sede all'estero ({sede.upper()})"
    if len(zone) >= 2:
        return 0.7, "presente in più paesi"
    return 0.35, "attività soprattutto in un paese"


def voto_formazione(az: dict, annunci: list[dict]) -> tuple[float, str]:
    programmi = [a for a in annunci if re.search(r"(?i)graduate|trainee|academy|rotational|rotation|leadership program|young talent|neolaureat", a.get("titolo", ""))]
    if programmi:
        return 1.0, f"programma per neolaureati aperto: «{programmi[0]['titolo']}»"
    if az.get("tipo") == "consulenza":
        return 0.85, "società di consulenza: formazione strutturata e progetti diversi ogni pochi mesi (tipico del settore)"
    if re.search(r"(?i)toyota|danaher|lean", az.get("settore", "")):
        return 0.85, "sistema di produzione noto per il miglioramento continuo"
    return 0.5, "non noto: nessun programma per neolaureati trovato negli annunci (non vuol dire che non ci sia)"


def voto_stipendio(az: dict, annunci: list[dict]) -> tuple[float, str]:
    cifre = [a["stipendio_annuo_eur"] for a in annunci if a.get("stipendio_annuo_eur")]
    if cifre:
        m = statistics.median(cifre)
        return round(min(1.0, max(0.2, (m - 25000) / 50000)), 2), f"stipendio negli annunci ≈ {m:,.0f} € l'anno (mediana di {len(cifre)})".replace(",", ".")
    if re.search(r"(?i)strategica|mckinsey|boston|bain", az.get("settore", "") + az["nome"]):
        return 0.85, "stima per settore (consulenza strategica): nessuno stipendio negli annunci"
    if az.get("tipo") == "consulenza" or re.search(r"(?i)farmaceutic|semicondutt|aerospazio", az.get("settore", "")):
        return 0.7, "stima per settore: nessuno stipendio negli annunci"
    return 0.5, "non noto (nessuno stipendio negli annunci)"


def punteggio(az: dict, dati: dict, annunci: list[dict], pesi: dict, sponsor: bool | None = None, paesi_profilo: set[str] | None = None) -> dict:
    """Punteggio 0-100 «posto dove crescere» con le voci spiegate, più gli scarti con il motivo."""
    voci = {"formazione": voto_formazione(az, annunci), "stipendio": voto_stipendio(az, annunci),
            "dimensione": voto_dimensione(dati.get("dipendenti")), "internazionalita": voto_internazionalita(az, dati)}
    # le voci senza dati valgono 50 (neutro): né premiano né puniscono; la completezza dice quanto del punteggio è su dati veri
    note = {k: v for k, v in voci.items() if not re.search(r"non not[aeio]", v[1])}
    peso_noto = sum(pesi[k] for k in note)
    totale = sum(pesi[k] * (note[k][0] if k in note else 0.5) for k in pesi)
    mancanti = [k for k in voci if k not in note]
    pertinenti = [a for a in annunci if a.get("pertinente")]
    motivi_scarto = []
    if dati.get("dipendenti") is not None and dati["dipendenti"] < 50:
        motivi_scarto.append("meno di 50 dipendenti: poche possibilità di crescita interna")
    if totale < 0.5 and peso_noto >= 0.5:
        motivi_scarto.append(f"punteggio basso ({round(totale * 100)}/100)")
    paesi = set(az.get("zone") or []) & (paesi_profilo or set(az.get("zone") or []))
    if paesi == {"gb"} and sponsor is False:  # il registro ufficiale degli sponsor vale solo per il Regno Unito
        motivi_scarto.append("solo Regno Unito e non risulta nel registro degli sponsor del visto")
    return {"punteggio": round(totale * 100), "completezza": round(peso_noto * 100), "dati_mancanti": mancanti,
            "voci": {k: {"voto": round(v[0] * 100) if k in note else None, "perche": v[1]} for k, v in voci.items()},
            "annunci_pertinenti": len(pertinenti), "sponsor_visto_uk": sponsor, "scartata": bool(motivi_scarto), "motivi_scarto": motivi_scarto}


# ---------- Stipendi dagli annunci ----------

CAMBI_EUR = {"€": 1.0, "eur": 1.0, "£": 1.17, "gbp": 1.17, "$": 0.92, "usd": 0.92, "chf": 1.05}


def stipendio_annuo(testo: str) -> float | None:
    """Stipendio annuo in euro se l'annuncio lo dichiara («£32,000 - £36,000 per annum», «CHF 85'000», «$70k»); altrimenti None."""
    m = re.search(r"(?i)(£|€|\$|chf|eur|gbp|usd)\s?(\d{2,3})(?:[,.' ](\d{3})|k)\b(?:\s?[-–]\s?(?:£|€|\$|chf|eur|gbp|usd)?\s?(\d{2,3})(?:[,.' ](\d{3})|k)\b)?", testo or "")
    if not m:
        return None
    valuta = m.group(1).lower()

    def num(a, b):
        return int(a) * 1000 + (int(b) if b else 0)

    basso = num(m.group(2), m.group(3))
    alto = num(m.group(4), m.group(5)) if m.group(4) else basso
    medio = (basso + alto) / 2
    if not 15000 <= medio <= 300000:  # orari, mensili o cifre che non sono stipendi
        return None
    return round(medio * CAMBI_EUR[valuta])
