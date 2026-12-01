"""Step C4: CV e lettera su misura per un annuncio (logica pura, testata).

Regola d'oro: niente di inventato. Il CV adattato contiene solo ciò che c'è già in cv.json, messo in un ordine diverso
(prima i punti e le competenze che l'annuncio chiede). Le parole chiave dell'annuncio che nel CV mancano non si
aggiungono: finiscono in un elenco «da valutare» che decide la persona (sono vere? allora si aggiungono a cv.json).
La lettera scritta dal modello si controlla: numeri e competenze devono stare nel CV, altrimenti si scarta.
"""
from __future__ import annotations

import copy
import re

# Termini che un ATS o un selezionatore cerca negli annunci di operations / miglioramento continuo.
# Ogni voce: nome mostrato → espressioni equivalenti.
VOCABOLARIO: dict[str, list[str]] = {
    "continuous improvement": ["continuous improvement", "miglioramento continuo", "kontinuierliche verbesserung", "kvp", "cip"],
    "operational excellence": ["operational excellence", "operations excellence", "operational efficiency", "eccellenza operativa", "opex"],
    "manufacturing engineering": ["manufacturing engineering", "manufacturing engineer", "ingegneria di produzione"],
    "process engineering": ["process engineering", "process engineer", "ingegneria di processo", "ingegnere di processo"],
    "industrial engineering": ["industrial engineering", "industrial engineer", "ingegneria industriale", "ingegnere industriale"],
    "management engineering": ["management engineering", "ingegneria gestionale", "ingegnere gestionale"],
    "operations management": ["operations management", "gestione delle operations"],
    "Toyota Production System": ["toyota production system", "tps"],
    "PDCA": ["pdca", "plan-do-check-act"],
    "gemba": ["gemba", "gemba walk"],
    "problem solving": ["problem solving", "problem-solving", "structured problem solving"],
    "lead time": ["lead time", "lead-time", "throughput time", "cycle time", "tempo di attraversamento"],
    "safety stock": ["safety stock", "scorta di sicurezza", "scorte di sicurezza", "inventory optimization"],
    "MATLAB": ["matlab"],
    "lean": ["lean", "lean manufacturing", "lean production", "lean management"],
    "kaizen": ["kaizen"],
    "six sigma": ["six sigma", "lean six sigma", "green belt", "yellow belt", "black belt"],
    "dmaic": ["dmaic"],
    "value stream mapping": ["value stream mapping", "value stream map", "vsm", "value stream design", "vsd"],
    "5S": ["5s"],
    "kanban": ["kanban"],
    "OEE": ["oee", "overall equipment effectiveness"],
    "SMED": ["smed", "changeover reduction", "set-up reduction", "setup reduction"],
    "root cause analysis": ["root cause analysis", "root cause", "rca", "ishikawa", "5 why", "5 whys"],
    "8D": ["8d"],
    "FMEA": ["fmea", "pfmea"],
    "A3": ["a3 problem solving", "a3 report"],
    "poka-yoke": ["poka-yoke", "poka yoke", "error proofing"],
    "TPM": ["tpm", "total productive maintenance"],
    "standard work": ["standard work", "standardized work", "standardised work", "work instructions", "process standardization",
                      "process standardisation", "standardization", "standardisation", "standardizzazione"],
    "line balancing": ["line balancing", "line balance", "bilanciamento"],
    "time study": ["time study", "time and motion", "time & motion", "time and methods", "time & methods", "methods analysis", "methods engineering",
                   "tempi e metodi", "mtm"],
    "WIP": ["wip", "work-in-process", "work in process", "work-in-progress", "work in progress"],
    "one-piece flow": ["one-piece flow", "one piece flow", "single piece flow", "flow production", "cell design", "manufacturing cell"],
    "bottleneck": ["bottleneck", "collo di bottiglia", "constraint"],
    "pull system": ["pull system", "pull production", "supermarket"],
    "process optimization": ["process optimization", "process optimisation", "process improvement", "ottimizzazione dei processi"],
    "KPI": ["kpi", "kpis", "key performance indicator", "performance indicators"],
    "data analysis": ["data analysis", "data analytics", "analisi dei dati", "analytical skills"],
    "Excel": ["excel", "ms excel", "microsoft excel", "vba"],
    "Power BI": ["power bi", "powerbi"],
    "Tableau": ["tableau"],
    "SQL": ["sql"],
    "Python": ["python"],
    "Minitab": ["minitab"],
    "SAP": ["sap", "s/4hana", "sap pp", "sap mm"],
    "ERP": ["erp"],
    "MES": ["mes", "manufacturing execution"],
    "CAD": ["cad", "autocad", "solidworks", "catia", "creo", "3d modeling", "3d modelling"],
    "simulation": ["simulation", "simulazione", "plant simulation", "anylogic"],
    "industry 4.0": ["industry 4.0", "industria 4.0", "digital manufacturing", "smart factory"],
    "automation": ["automation", "automazione"],
    "production planning": ["production planning", "pianificazione della produzione", "scheduling", "capacity planning", "mrp"],
    "supply chain": ["supply chain", "logistics", "logistica", "inventory", "warehouse"],
    "S&OP": ["s&op", "sales and operations planning"],
    "demand forecasting": ["demand forecasting", "forecasting", "demand planning", "previsione della domanda", "previsioni della domanda"],
    "inventory management": ["inventory management", "inventory performance", "inventory control", "consignment inventory",
                             "consignment stock", "gestione delle scorte", "gestione scorte"],
    "procurement": ["procurement", "purchasing", "acquisti", "sourcing"],
    "quality": ["quality management", "quality assurance", "iso 9001", "iatf", "qualità"],
    "cost reduction": ["cost reduction", "cost savings", "riduzione dei costi", "productivity"],
    "project management": ["project management", "gestione progetti", "pmp", "prince2"],
    "change management": ["change management"],
    "stakeholder management": ["stakeholder", "stakeholders", "cross-functional", "cross functional"],
    "training": ["training", "coaching", "formazione degli operatori", "train operators"],
    "consulting": ["consulting", "consultant", "consulenza", "client-facing", "clients"],
    "presentation skills": ["presentation", "presentations", "communication skills", "storytelling"],
    "English": ["english", "inglese"],
    "German": ["german", "deutsch", "tedesco"],
    "French": ["french", "français", "francese"],
}


def _testo_cv(cv: dict) -> str:
    parti = [cv.get("titolo", ""), cv.get("profilo", "")]
    for e in cv.get("esperienze") or []:
        parti += [e.get("ruolo", ""), *e.get("punti", [])]
    for f in cv.get("formazione") or []:
        parti += [f.get("titolo", ""), *(f.get("dettagli") or [])]
    for p in cv.get("progetti") or []:
        parti += [p.get("titolo", ""), *p.get("punti", [])]
    for g in cv.get("competenze") or []:
        parti += [g.get("gruppo", ""), *g.get("voci", [])]
    parti += [x.get("lingua", "") for x in cv.get("lingue") or []]
    for a in cv.get("attivita") or []:
        parti += [a.get("titolo", ""), *a.get("punti", [])]
    parti += list(cv.get("competenze_confermate") or [])  # competenze che la persona ha confermato di avere (es. «SAP»)
    return "\n".join(parti)


def _regex(espressione: str) -> re.Pattern:
    return re.compile(r"(?<![a-z0-9])" + re.escape(espressione.lower()) + r"(?:s|es)?(?![a-z0-9])")  # anche il plurale


_COMPILATI = {k: [_regex(x) for x in v] for k, v in VOCABOLARIO.items()}
_CACHE_VOC: dict[str, dict] = {}


def _compilati(voc: dict | None) -> dict:
    if voc is None or voc is VOCABOLARIO:
        return _COMPILATI
    chiave = repr(sorted(voc.items()))
    if chiave not in _CACHE_VOC:
        _CACHE_VOC[chiave] = {k: [_regex(x) for x in v] for k, v in voc.items()}
    return _CACHE_VOC[chiave]


def termini(testo: str, voc: dict | None = None) -> set[str]:
    """I termini del vocabolario presenti nel testo (con i loro sinonimi)."""
    t = (testo or "").lower()
    return {k for k, rr in _compilati(voc).items() if any(r.search(t) for r in rr)}


def forme_voce(voce: str) -> list[str]:
    """Come un annuncio può scrivere una competenza del CV: «Value Stream Mapping (VSM/VSD)» → value stream mapping, vsm, vsd.
    Le forme di una lettera sola (es. «R») non si cercano: troppi falsi ritrovamenti."""
    principale = re.sub(r"\(.*?\)", "", voce).strip()
    dentro = [x.strip() for d in re.findall(r"\((.*?)\)", voce) for x in re.split(r"[/,;]", d)]
    uscita = []
    for f in [principale, *dentro]:
        f = f.lower().strip(" .")
        if len(f) >= 2 and f not in uscita and f not in ("dashboards", "dashboard", "tools", "software"):
            uscita.append(f)
    return uscita


def vocabolario(cv: dict) -> dict[str, list[str]]:
    """Il vocabolario comune più le competenze del CV che non vi rientrano già (24/11: prima un annuncio che nominava una cosa
    che la persona sa fare, ma fuori dal vocabolario, non la trovava). Solo voci scritte nel CV o confermate: niente di inventato."""
    voc = dict(VOCABOLARIO)
    voci = [v for g in cv.get("competenze") or [] if not g.get("_chiave") and not g.get("_apprendimento") for v in g.get("voci") or []]
    for v in voci + list(cv.get("competenze_confermate") or []):
        if termini(v):
            continue  # già nel vocabolario comune (con i suoi sinonimi)
        forme = forme_voce(v)
        if forme:
            voc[re.sub(r"\s*\(.*?\)", "", v).strip()] = forme
    return voc


def copertura(cv: dict, annuncio: dict) -> dict:
    """Cosa chiede l'annuncio, cosa c'è nel CV, cosa manca (da valutare dalla persona: mai aggiunto da solo)."""
    voc = vocabolario(cv)
    richiesti = termini((annuncio.get("titolo") or "") + "\n" + (annuncio.get("testo") or annuncio.get("testo_breve") or ""), voc)
    nel_cv = termini(_testo_cv(cv), voc)
    nel_cv |= _impliciti(nel_cv)  # es. «process optimization» segue da lean e SMED
    presenti = sorted(richiesti & nel_cv)
    mancanti = sorted(richiesti - nel_cv - IMPLICITI_GENERICI)  # termini generici (consulenza, qualità…) non sono competenze da aggiungere
    return {"richiesti": sorted(richiesti), "presenti": presenti, "mancanti": mancanti,
            "percentuale": round(100 * len(presenti) / len(richiesti)) if richiesti else None}


def _peso(testo: str, richiesti: set[str], voc: dict | None = None) -> int:
    return len(termini(testo, voc) & richiesti)


def testo_annuncio(annuncio: dict) -> str:
    return (annuncio.get("titolo") or "") + "\n" + (annuncio.get("testo") or annuncio.get("testo_breve") or "")


def forma_nell_annuncio(chiave: str, testo: str, voc: dict | None = None) -> str:
    """Come l'annuncio scrive una competenza (gli ATS cercano spesso la parola letterale: «Lean Manufacturing», non «lean»).
    Si prende l'espressione più lunga del vocabolario trovata nel testo, con le maiuscole dell'annuncio; se non c'è, il nome della voce."""
    for espressione in sorted((voc or VOCABOLARIO)[chiave], key=len, reverse=True):
        m = _regex(espressione).search(testo.lower())
        if m:
            trovato = testo[m.start():m.end()]
            if re.search(r"(?i)\b(engineer|ingegnere)$", trovato):  # «Industrial Engineer» è un ruolo: nel CV la competenza
                return " ".join(p.capitalize() for p in chiave.split()) if chiave.islower() else chiave
            if trovato.isupper() and len(trovato) > 5 and trovato.replace(" ", "").replace("-", "").isalpha():  # titolo tutto maiuscolo («CONTINUOUS IMPROVEMENT»): si scrive normale; le sigle (SMED, KPI) restano
                return " ".join(p if len(p) <= 4 else p.capitalize() for p in trovato.split())
            return trovato if any(c.isupper() for c in trovato) else (trovato[:1].upper() + trovato[1:])
    return chiave


ETICHETTA_CHIAVE = {"it": "Competenze chiave per questo ruolo", "en": "Key skills for this role"}


def riga_chiave(cv: dict, annuncio: dict, lingua: str = "en", massimo: int = 12) -> dict | None:
    """La riga «Competenze chiave per questo ruolo»: le competenze chieste dall'annuncio che risultano dal CV (o confermate dalla persona),
    scritte con le parole dell'annuncio, nell'ordine in cui le nomina. Mai competenze che non risultano."""
    testo = testo_annuncio(annuncio)
    voc = vocabolario(cv)
    comp = _compilati(voc)
    presenti = [k for k in copertura(cv, annuncio)["presenti"] if k not in IMPLICITI_GENERICI]
    # solo quelle che l'annuncio scrive davvero (non quelle dedotte, es. «process optimization» da lean)
    posizione = {k: min((m.start() for r in comp[k] if (m := r.search(testo.lower()))), default=10**9) for k in presenti}
    presenti = [k for k in presenti if posizione[k] < 10**9]
    if not presenti:
        return None
    voci = []
    for k in sorted(presenti, key=posizione.get)[:massimo]:
        f = forma_nell_annuncio(k, testo, voc)
        if f.lower() not in {v.lower() for v in voci}:
            voci.append(f)
    return {"gruppo": ETICHETTA_CHIAVE.get(lingua, ETICHETTA_CHIAVE["en"]), "voci": voci, "_chiave": True}


def adatta_cv(cv: dict, annuncio: dict, lingua: str = "en") -> dict:
    """Copia del CV con lo stesso contenuto in un ordine più adatto all'annuncio, più la riga delle competenze chiave
    (solo competenze che risultano dal CV o confermate, con le parole dell'annuncio). Nessun'altra frase nuova."""
    richiesti = set(copertura(cv, annuncio)["richiesti"])
    voc = vocabolario(cv)
    nuovo = copy.deepcopy(cv)
    if not richiesti:
        return nuovo
    for e in nuovo.get("esperienze") or []:  # l'ordine delle esperienze resta cronologico; dentro, prima i punti pertinenti
        e["punti"] = sorted(e.get("punti") or [], key=lambda p: -_peso(p, richiesti, voc))
    for p in nuovo.get("progetti") or []:
        p["punti"] = sorted(p.get("punti") or [], key=lambda x: -_peso(x, richiesti, voc))
    nuovo["progetti"] = sorted(nuovo.get("progetti") or [], key=lambda p: -_peso(p.get("titolo", "") + " " + " ".join(p.get("punti") or []), richiesti, voc))
    for g in nuovo.get("competenze") or []:
        g["voci"] = sorted(g.get("voci") or [], key=lambda v: -_peso(v, richiesti, voc))
    nuovo["competenze"] = sorted(nuovo.get("competenze") or [], key=lambda g: -_peso(g.get("gruppo", "") + " " + " ".join(g.get("voci") or []), richiesti, voc))
    riga = riga_chiave(cv, annuncio, lingua)
    if riga:
        nuovo["competenze"].insert(0, riga)
    # competenze che la persona sta imparando: solo quelle chieste dall'annuncio, dichiarate come «in apprendimento» (mai come possedute)
    imparo = [x for x in cv.get("competenze_in_apprendimento") or [] if termini(x) & richiesti]
    if imparo:
        nuovo["competenze"].append({"gruppo": ETICHETTA_APPRENDIMENTO.get(lingua, ETICHETTA_APPRENDIMENTO["en"]), "voci": imparo, "_apprendimento": True})
    return nuovo


ETICHETTA_APPRENDIMENTO = {"it": "In apprendimento", "en": "Currently learning"}


def stesso_contenuto(a: dict, b: dict) -> bool:
    """Controllo di sicurezza: l'adattamento ha solo cambiato l'ordine (stesse frasi); l'unica riga nuova ammessa è quella delle
    competenze chiave, e solo se ogni sua voce è una competenza che risulta dal CV originale (o confermata dalla persona)."""
    def senza_chiave(cv):
        return cv | {"competenze": [g for g in cv.get("competenze") or [] if not g.get("_chiave") and not g.get("_apprendimento")]}
    for g in b.get("competenze") or []:  # la riga «in apprendimento» può contenere solo ciò che la persona ha detto di stare imparando
        if g.get("_apprendimento") and not set(g.get("voci") or []) <= set(a.get("competenze_in_apprendimento") or []):
            return False

    def frasi(cv):
        return sorted(r.strip() for r in _testo_cv(senza_chiave(cv)).splitlines() if r.strip())
    if frasi(a) != frasi(b):
        return False
    voc = vocabolario(a)
    nel_cv = termini(_testo_cv(a), voc)
    nel_cv |= _impliciti(nel_cv)
    for g in b.get("competenze") or []:
        if g.get("_chiave"):
            for v in g.get("voci") or []:
                if not termini(v, voc) or not termini(v, voc) <= nel_cv:
                    return False
    return True


# ---------- Lingua, variante e modo di candidarsi ----------

ITALIANO = re.compile(r"(?i)\b(il|la|di|che|per|con|una|nel|della|sei|siamo|cerchiamo|esperienza|conoscenza|requisiti|offriamo)\b")
INGLESE = re.compile(r"(?i)\b(the|and|with|you|we|our|experience|skills|requirements|will|your)\b")
VARIANTE_PAESE = {"it": "italia", "ch": "svizzera", "gb": "uk", "us": "usa"}


TITOLO_ITALIANO = re.compile(r"(?i)\b(responsabile|ingegnere|addetto|addetta|processi|produzione|produttiv[io]|stabilimento|miglioramento|"
                             r"tirocinio|stage|neolaureat[oaie]|qualità|acquisti|pianificazione|tempi e metodi)\b")


QUOTA_INGLESE_BILINGUE = 0.4


def lingua_annuncio(a: dict) -> str:
    """La lingua dell'annuncio. Con la descrizione completa decide il testo (24/11, KPMG: titolo con parole italiane e annuncio
    bilingue, tutto in italiano e poi tutto in inglese → CV in italiano, sbagliato): se l'inglese è almeno il 40% è «en»
    (un annuncio anche in inglese accetta l'inglese). Col solo riassunto (Jooble, avvisi email) conta anche il titolo."""
    testo = a.get("testo") or a.get("testo_breve") or ""
    if len(testo) >= 800:
        it, en = len(ITALIANO.findall(testo)), len(INGLESE.findall(testo))
        return "en" if en >= QUOTA_INGLESE_BILINGUE * (it + en) else "it"
    if TITOLO_ITALIANO.search(a.get("titolo") or ""):  # titolo in italiano = annuncio italiano (l'anteprima di Jooble è troppo corta)
        return "it"
    t = (a.get("titolo") or "") + " " + (a.get("testo") or a.get("testo_breve") or "")
    return "it" if len(ITALIANO.findall(t)) > max(3, len(INGLESE.findall(t))) else "en"


def paese_annuncio(a: dict) -> str:
    return (a.get("zona") or {}).get("paese") or a.get("paese") or "it"


def come_candidarsi(a: dict) -> dict:
    """Dove e come si manda la candidatura. Solo l'email si può spedire dal programma; moduli e LinkedIn li completa la persona."""
    url = a.get("url") or ""
    fonte = a.get("fonte") or ""
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", a.get("testo") or a.get("testo_breve") or "")
    if email and not re.search(r"(?i)noreply|no-reply", email.group(0)):
        return {"modo": "email", "dove": email.group(0), "spiegazione": "L'annuncio indica un indirizzo email: il programma può spedire CV e lettera dopo la tua conferma."}
    if "linkedin.com" in url:
        return {"modo": "linkedin", "dove": url, "spiegazione": "Candidatura su LinkedIn: la apri tu dal link e carichi il CV (LinkedIn non permette invii automatici)."}
    if fonte in ("smartrecruiters", "greenhouse", "lever", "ashby"):
        return {"modo": "modulo", "dove": url, "spiegazione": "Modulo sul sito dell'azienda: lo compili tu dal link, CV e lettera sono già pronti da caricare."}
    return {"modo": "sito", "dove": url, "spiegazione": "Annuncio su un sito di offerte: dal link arrivi al modulo dell'azienda, che compili tu."}


# ---------- Lettera ----------

def _numeri(testo: str) -> set[str]:
    return {n.replace(",", ".").rstrip(".") for n in re.findall(r"\d+(?:[.,]\d+)?", testo or "")}


def fatti_per_lettera(cv: dict, annuncio: dict) -> str:
    """Solo fatti veri dal CV, in testo, da dare al modello (gli unici che può usare)."""
    righe = [f"Name: {cv['nome']}", f"Profile: {cv.get('profilo', '')}"]
    adattato = adatta_cv(cv, annuncio)
    for e in adattato.get("esperienze") or []:
        righe.append(f"Experience: {e['ruolo']} at {e['azienda']} ({e['inizio']} - {e['fine']})")
        righe += [f"  - {p}" for p in e["punti"][:4]]
    for f in cv.get("formazione") or []:
        righe.append(f"Education: {f['titolo']}, {f['ente']} ({f['inizio']} - {f['fine']})")
    for p in (adattato.get("progetti") or [])[:2]:
        righe.append(f"Project: {p['titolo']}")
    righe.append("Skills: " + "; ".join(f"{g['gruppo']}: {', '.join(g['voci'])}" for g in cv.get("competenze") or [] if not g.get("_chiave")))
    if cv.get("competenze_confermate"):
        righe.append("Other skills confirmed by the candidate: " + ", ".join(cv["competenze_confermate"]))
    if cv.get("competenze_in_apprendimento"):
        righe.append("Currently LEARNING (not yet known: you may say the candidate is studying it, never that they know it): "
                     + ", ".join(cv["competenze_in_apprendimento"]))
    righe.append("Languages: " + ", ".join(f"{x['lingua']} ({x['livello']})" for x in cv.get("lingue") or []))
    return "\n".join(righe)


def prompt_lettera(cv: dict, annuncio: dict, lingua: str) -> tuple[str, str]:
    lingua_nome = "Italian" if lingua == "it" else "English"
    sistema = (
        f"You write cover letters in {lingua_nome}. Rules you must never break:\n"
        "1. Use ONLY the facts listed under FACTS. Never invent experiences, numbers, tools, certifications, dates or skills.\n"
        "2. If the job asks for something not in FACTS, do not claim it; you may say you are eager to learn it.\n"
        "3. Copy numbers exactly as they appear in FACTS. Do not round or create percentages.\n"
        "4. 220-320 words, 4 short paragraphs, no headings, no placeholders like [Name], no address block, no date.\n"
        "5. Start with the greeting line and end with the closing and the candidate's name, both in " + lingua_nome
        + (" (greeting «Gentile Responsabile della selezione,», closing «Cordiali saluti,»)" if lingua == "it" else "") + ".\n"
        "6. Concrete and sober tone; no clichés such as 'I am writing to express my interest'.\n"
        "7. Write in the first person ('I'), as the candidate. Never refer to the candidate as 'he' or 'his'.\n"
        "8. Do not repeat numbers from the job description (years of experience, salary, dates).")
    utente = (f"JOB\nCompany: {annuncio.get('azienda') or 'the company'}\nTitle: {annuncio.get('titolo')}\nLocation: {annuncio.get('luogo', '')}\n"
              f"Description: {(annuncio.get('testo') or annuncio.get('testo_breve') or '')[:2500]}\n\nFACTS\n{fatti_per_lettera(cv, annuncio)}\n\n"
              "Write the cover letter now. Output only the letter.")
    return sistema, utente


# Termini generici o qualità personali: descrivono un modo di lavorare, non una competenza tecnica verificabile.
IMPLICITI_GENERICI = {"consulting", "training", "quality", "supply chain", "stakeholder management", "presentation skills"}
# Termini «ombrello» che seguono da competenze concrete del CV (chi ha fatto lean e SMED ha fatto ottimizzazione dei processi).
DERIVATI = {
    "operational excellence": {"lean", "continuous improvement", "kaizen", "six sigma"},  # è il campo del miglioramento continuo
    "process optimization": {"lean", "continuous improvement", "SMED", "value stream mapping", "one-piece flow", "kanban", "bottleneck"},
    "cost reduction": {"SMED", "lean", "one-piece flow"},
    "data analysis": {"Python", "Power BI", "Minitab", "Excel"},
}


def _impliciti(competenze_cv: set[str]) -> set[str]:
    return {k for k, basi in DERIVATI.items() if basi & competenze_cv}


def controlla_lettera(lettera: str, cv: dict, annuncio: dict) -> list[str]:
    """Problemi della lettera: numeri o competenze che non stanno nel CV, segnaposto, lunghezza. Vuota = va bene."""
    problemi = []
    fonte_cv = _testo_cv(cv) + "\n" + "\n".join(f"{f['inizio']} {f['fine']}" for f in (cv.get("formazione") or []) + (cv.get("esperienze") or []))
    consentiti = _numeri(fonte_cv) | _numeri(annuncio.get("titolo") or "") | _numeri(annuncio.get("luogo") or "")
    inventati = sorted(_numeri(lettera) - consentiti - {"4.0"})
    if inventati:
        problemi.append("numeri che non sono nel CV: " + ", ".join(inventati))
    competenze_cv = termini(fonte_cv)
    # una competenza dell'annuncio citata nella lettera va bene solo se è nel CV o se la frase dice che è da imparare
    senza_titolo = lettera
    for nome in (annuncio.get("titolo"), annuncio.get("azienda")):  # citare il titolo dell'annuncio non è dichiarare una competenza
        if nome:
            senza_titolo = re.sub(re.escape(nome), " ", senza_titolo, flags=re.I)
    for frase in re.split(r"(?<=[.!?])\s+", senza_titolo):
        if re.search(r"(?i)eager to learn|keen to learn|look forward to learning|willing to learn|want to (grow|build)|career in|currently (learning|studying)|"
                     r"imparare|approfondire|voglio crescere|develop my|sto (studiando|imparando)|in apprendimento|in fase di apprendimento", frase):
            continue
        fuori = termini(frase) - competenze_cv - IMPLICITI_GENERICI - _impliciti(competenze_cv)
        if fuori:
            problemi.append(f"competenze dichiarate ma non nel CV ({', '.join(sorted(fuori))}): «{frase.strip()[:90]}»")
    if re.search(r"\[[^\]]+\]|\{[^}]+\}|<[^>]+>", lettera):
        problemi.append("contiene segnaposto da completare")
    if not re.match(r"(?i)\s*(dear|gentile|egregi|spett|hello|good morning|buongiorno)", lettera):
        problemi.append("manca il saluto iniziale (es. «Dear Hiring Team,»)")
    parole = len(lettera.split())
    if not 100 <= parole <= 380:
        problemi.append(f"lunghezza fuori misura ({parole} parole)")
    return problemi


def lettera_modello(cv: dict, annuncio: dict, lingua: str) -> str:
    """Lettera di riserva senza modello, solo con i fatti del CV (se il modello non è raggiungibile o sbaglia due volte)."""
    cop = copertura(cv, annuncio)
    e = (cv.get("esperienze") or [{}])[0]
    punti = adatta_cv(cv, annuncio)["esperienze"][0]["punti"][:2] if cv.get("esperienze") else []
    azienda = annuncio.get("azienda") or ("la vostra azienda" if lingua == "it" else "your company")
    temi = ", ".join(cop["presenti"][:4])
    lau = next((f for f in cv.get("formazione") or [] if f.get("fine")), {})
    if lingua == "it":
        return "\n\n".join([
            "Gentile responsabile della selezione,",
            f"vi scrivo per la posizione di {annuncio.get('titolo')} presso {azienda}. "
            f"Sto completando la {lau.get('titolo', 'laurea magistrale')} al {lau.get('ente', '')} ({lau.get('fine', '')}) "
            "e voglio crescere nel miglioramento continuo e nell'ottimizzazione dei processi.",
            f"Come {e.get('ruolo', '')} presso {e.get('azienda', '')} ho lavorato direttamente in produzione: " + " ".join(punti),
            (f"L'annuncio cita {temi}: sono temi su cui ho già lavorato e che vorrei approfondire con voi. " if temi else "")
            + "Porto metodo, attenzione ai dati e voglia di imparare dalle persone in reparto.",
            "Sarei felice di raccontarvi di più in un colloquio.",
            f"Cordiali saluti,\n{cv['nome']}"])
    return "\n\n".join([
        "Dear Hiring Team,",
        f"I am applying for the {annuncio.get('titolo')} position at {azienda}. I am completing my {lau.get('titolo', 'MSc')} "
        f"at {lau.get('ente', '')} ({lau.get('fine', '')}) and I want to build my career in continuous improvement and process optimisation.",
        f"As {e.get('ruolo', '')} at {e.get('azienda', '')} I worked hands-on on the shop floor: " + " ".join(punti),
        (f"Your posting mentions {temi}: I have already applied these in practice and I am keen to deepen them with your team. " if temi else "")
        + "I bring a structured method, attention to data and a willingness to learn from the people on the line.",
        "I would welcome the chance to discuss how I could contribute.",
        f"Kind regards,\n{cv['nome']}"])
