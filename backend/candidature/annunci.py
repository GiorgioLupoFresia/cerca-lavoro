"""Annunci dalle fonti ufficiali e pubbliche (C3).

- Sistemi di selezione delle aziende con accesso pubblico pensato per essere letto da altri: SmartRecruiters, Greenhouse,
  Lever, Ashby (nessuna chiave, nessun login).
- Jooble (API gratuita con chiave), avvisi via email (fonti/avvisi_email.py).
Ogni annuncio diventa lo stesso dizionario: fonte, azienda, titolo, luogo, paese, remoto, url, data, testo.
"""
from __future__ import annotations

import html
import re

import httpx

from . import profilo as pr

PIATTAFORME = ("smartrecruiters", "greenhouse", "lever", "ashby")


def _pulisci(t: str | None) -> str:
    t = html.unescape(re.sub(r"<[^>]+>", " ", t or ""))
    return re.sub(r"\s+", " ", t).strip()


def candidati_slug(nome: str) -> list[str]:
    """I nomi brevi con cui un'azienda può comparire nell'indirizzo del suo sistema (es. «Bosch Group» → boschgroup, bosch-group, bosch)."""
    base = re.sub(r"(?i)\b(s\.?p\.?a\.?|s\.?r\.?l\.?|ag|sa|ltd|plc|inc\.?|llc|group|gruppo|corporation|corp\.?|company|co\.?)\b", "", nome)
    parole = re.findall(r"[a-z0-9]+", base.lower())
    tutte = re.findall(r"[a-z0-9]+", nome.lower())
    out = []
    for v in ("".join(tutte), "-".join(tutte), "".join(parole), "-".join(parole), parole[0] if parole else ""):
        if v and v not in out:
            out.append(v)
    return out


def normalizza(fonte: str, azienda: str, d: dict) -> dict:
    """Un annuncio della piattaforma → il formato comune."""
    if fonte == "smartrecruiters":
        loc = d.get("location") or {}
        return {"fonte": fonte, "azienda": azienda, "id": str(d.get("id")), "titolo": d.get("name", ""),
                "luogo": ", ".join(x for x in (loc.get("city"), loc.get("region")) if x), "paese": (loc.get("country") or "").lower(),
                "remoto": bool(loc.get("remote")), "url": f"https://jobs.smartrecruiters.com/{d.get('company', {}).get('identifier', '')}/{d.get('id')}",
                "data": (d.get("releasedDate") or "")[:10], "testo": _pulisci(((d.get("jobAd") or {}).get("sections") or {}).get("jobDescription", {}).get("text"))}
    if fonte == "greenhouse":
        luogo = (d.get("location") or {}).get("name", "")
        return {"fonte": fonte, "azienda": azienda, "id": str(d.get("id")), "titolo": d.get("title", ""), "luogo": luogo, "paese": "",
                "remoto": "remote" in luogo.lower(), "url": d.get("absolute_url", ""), "data": (d.get("updated_at") or "")[:10],
                "testo": _pulisci(d.get("content"))}
    if fonte == "lever":
        cat = d.get("categories") or {}
        luogo = cat.get("location") or ""
        return {"fonte": fonte, "azienda": azienda, "id": str(d.get("id")), "titolo": d.get("text", ""), "luogo": luogo,
                "paese": (d.get("country") or "").lower(), "remoto": d.get("workplaceType") == "remote" or "remote" in luogo.lower(),
                "url": d.get("hostedUrl", ""), "data": "", "testo": _pulisci(d.get("descriptionPlain") or d.get("description"))}
    if fonte == "ashby":
        luogo = d.get("location") or ""
        return {"fonte": fonte, "azienda": azienda, "id": str(d.get("id")), "titolo": d.get("title", ""), "luogo": luogo,
                "paese": "", "remoto": bool(d.get("isRemote")), "url": d.get("jobUrl", ""), "data": (d.get("publishedAt") or "")[:10],
                "testo": _pulisci(d.get("descriptionPlain") or d.get("descriptionHtml"))}
    raise ValueError(fonte)


def leggi_piattaforma(http: httpx.Client, fonte: str, slug: str, azienda: str) -> list[dict] | None:
    """Tutti gli annunci pubblici dell'azienda sulla piattaforma; None se l'azienda lì non c'è."""
    if fonte == "smartrecruiters":
        out, offset = [], 0
        while True:
            r = http.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings", params={"limit": 100, "offset": offset})
            if r.status_code != 200:
                return None
            d = r.json()
            out += d.get("content") or []
            offset += 100
            if offset >= (d.get("totalFound") or 0) or offset >= 2000:
                break
        if not out:
            return None
        return [normalizza(fonte, azienda, x) for x in out]
    url = {"greenhouse": f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
           "lever": f"https://api.lever.co/v0/postings/{slug}?mode=json",
           "ashby": f"https://api.ashbyhq.com/posting-api/job-board/{slug}"}[fonte]
    r = http.get(url)
    if r.status_code != 200:
        return None
    d = r.json()
    righe = d.get("jobs") if isinstance(d, dict) else d
    if not righe:
        return None
    return [normalizza(fonte, azienda, x) for x in righe]


def nome_corrisponde(azienda: str, annunci: list[dict], fonte: str, risposta_nome: str | None = None) -> bool:
    """Evita gli omonimi: lo slug «acme» potrebbe essere un'altra azienda. Si controlla il nome dichiarato dalla piattaforma."""
    if not risposta_nome:
        return fonte in ("lever", "ashby")  # queste non dichiarano il nome: si accetta, segnato «da verificare»
    a = set(re.findall(r"[a-z0-9]{3,}", azienda.lower()))
    b = set(re.findall(r"[a-z0-9]{3,}", risposta_nome.lower()))
    return bool(a & b)


PAROLE_RUOLO = re.compile(
    r"(?i)continuous improvement|\blean\b|operational excellence|operations excellence|process (improvement|engineer)|industrial engineer|"
    r"manufacturing engineer|production engineer|\bkaizen\b|six sigma|operations (analyst|consultant|engineer|graduate)|supply chain (analyst|engineer)|"
    r"miglioramento continuo|ingegner[ei] (di processo|industriale|di produzione|gestionale)|tempi e metodi|\bgraduate\b|\btrainee\b|"
    r"industrial engineering|process engineering|operations management|"
    r"kontinuierliche verbesserung|industrial ingenieur|prozessingenieur|produktionsingenieur|\bbps\b|"
    r"amélioration continue|ingénieur (méthodes|process|industriel|production)|"
    # logistica (richiesta del 23/11): ruoli d'ufficio e d'ingegneria, non di magazzino
    r"logistic\w* (engineer|analyst|specialist|planner|graduate|consultant|coordinator|manager trainee)|ingegner[ei] (della )?logistica|"
    r"supply chain (planner|specialist|graduate|consultant|consulting|management|analyst|engineer)|demand planner|material planner|"
    # 25/11, dagli avvisi di LinkedIn: progettazione di soluzioni logistiche, consulenza sui processi, pianificazione della produzione
    r"logistic\w* solution design\w*|process consultant|supply chain\b.{0,30}\b(operations?|planning)\b|production planner|scheduling planner|"
    r"(analista|specialista|ingegnere|responsabile|pianificatore|planner) (della )?(logistica|supply chain)|"
    # stage e tirocini (anche nelle società di consulenza) nel proprio campo
    r"(stage|tirocinio|internship|intern)\b.{0,60}\b(operations|supply chain|logistic\w*|procurement|manufacturing|performance improvement|lean)|"
    r"(operations|supply chain|logistic\w*|procurement|manufacturing|performance improvement|lean)\b.{0,60}\b(stage|tirocinio|internship|intern)\b")

ESCLUSI = re.compile(r"(?i)\b(software|frontend|backend|full.?stack|data scientist|sales|marketing|accountant|legal|nurse|technician|techniker|"
                     r"lehrstelle|apprentice(ship)?|werkstudent\w*|working student|tecnico|operaio|sensortec|it operations|retail|store manager|negozio|"
                     r"operator|operatore|operatrice|magazziniere|magazziniera|driver|autista|carrellista|picker|warehouse (associate|worker|operative)|"
                     r"forklift|addett[oa]|corriere|courier|apprendist\w*|magazzin\w*|impiegat\w*|afc|lagerist\w*|logistikfachm\w*|kaufm\w*|"
                     r"sap consultant)\b")

TEDESCO = re.compile(r"(?i)\b(und|wir|sie|ihre|mit|für|aufgaben|erfahrung|kenntnisse|deutsch)\b")
FRANCESE = re.compile(r"(?i)\b(nous|vous|votre|avec|pour|expérience|compétences|français|poste)\b")


# 02/12: siti da cui Jooble prende annunci che non servono: joboru.com (quasi tutti gli svizzeri) ha link che portano a una
# pagina di ricerca e annunci spesso fuori luogo (es. uno «a Zurigo» che è a Potsdam). Si scartano sempre.
SITI_ESCLUSI = {"joboru.com"}


def pertinente(a: dict) -> bool:
    """L'annuncio riguarda il lavoro cercato, dal titolo. Con «parole_ruolo» nel profilo (01/12, per chi cerca un altro lavoro):
    il titolo deve contenerne una e nessuna delle «parole_escluse». Senza: le regole del titolare (continuous improvement /
    operations; per «graduate» serve anche l'area nel testo)."""
    if (a.get("sito_origine") or "").strip().lower() in SITI_ESCLUSI:
        return False
    t = a.get("titolo") or ""
    p = pr.attivo()
    proprie = pr.regex_da_parole(p.get("parole_ruolo"))
    if proprie:
        escluse = pr.regex_da_parole(p.get("parole_escluse"))
        return bool(proprie.search(t)) and not (escluse and escluse.search(t))
    if not PAROLE_RUOLO.search(t) or ESCLUSI.search(t):
        return False
    if re.search(r"(?i)\b(graduate|trainee|internship|intern)\b", t):
        # un programma generico vale solo se parla davvero del tuo campo (nel titolo o nel testo): «engineer» o «process» da soli non bastano
        if FUORI_CAMPO.search(t):
            return False
        campo = t + " " + (a.get("testo") or a.get("testo_breve") or "")[:2000]
        if not CAMPO.search(campo):
            return False
    return True


CAMPO = re.compile(r"(?i)operations?\b|manufactur|supply chain|\blean\b|continuous improvement|operational excellence|industrial engineer|"
                   r"production|process improvement|process engineer|logistic|procurement|purchasing|kaizen|six sigma|miglioramento continuo|"
                   r"produzione|stabilimento|plant\b")
FUORI_CAMPO = re.compile(r"(?i)\b(m&a|tax|audit|finance|financial|accounting|electronic|electrical|design(er)?|software|it|data|marketing|sales|"
                         r"legal|hr|human resources|trade processing|settlement|client solutions|field service|investment|banking|retail|store|management candidate|business analyst|actuar\w*)\b")


def avvertenze(a: dict) -> list[str]:
    """Cose da sapere prima di candidarsi: lingua dell'annuncio diversa da italiano/inglese, tirocinio solo per iscritti."""
    out = []
    testo = (a.get("titolo") or "") + " " + (a.get("testo") or "")[:3000]
    if len(TEDESCO.findall(testo)) >= 6 or re.search(r"\(w/m/(d|div)\.?\)|\(m/w/d\)", testo):
        out.append("annuncio in tedesco: probabilmente richiede il tedesco")
    elif len(FRANCESE.findall(testo)) >= 6:
        out.append("annuncio in francese: probabilmente richiede il francese")
    if re.search(r"(?i)curricular|curriculare", testo):
        data = ((pr.attivo().get("laurea") or {}).get("data") or "")[:10]
        fino = f" (fino alla laurea del {data[8:10]}/{data[5:7]})" if len(data) == 10 else ""
        out.append(f"tirocinio curriculare: solo per chi è ancora iscritto all'università{fino}")
    return out
