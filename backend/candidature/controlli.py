"""Controlli ATS sul testo del CV (C1): regole fisse e spiegate, nessun modello linguistico.

Ogni controllo restituisce {codice, esito: "ok"|"attenzione"|"problema", titolo, dettaglio, come_fare}.
Le parole chiave mancanti si segnalano ma vanno aggiunte SOLO se vere: il programma non inventa competenze.
"""
from __future__ import annotations

import re
import unicodedata

MERCATI = {
    "italia": {"nome": "Italia", "foto": "facoltativa", "consenso_gdpr": True, "pagine_max": 2},
    "svizzera": {"nome": "Svizzera", "foto": "facoltativa", "consenso_gdpr": False, "pagine_max": 2},
    "uk": {"nome": "Regno Unito", "foto": "no", "consenso_gdpr": False, "pagine_max": 2},
    "usa": {"nome": "Stati Uniti", "foto": "no", "consenso_gdpr": False, "pagine_max": 1},
}

SEZIONI = {
    "esperienza": ["work experience", "experience", "professional experience", "esperienza", "esperienze lavorative", "esperienza professionale"],
    "formazione": ["education", "formazione", "istruzione"],
    "competenze": ["skills", "competenze", "technical skills"],
}

# Parole chiave tipiche degli annunci di continuous improvement / operations (C1, poi dagli annunci veri in C4)
PAROLE_CHIAVE_CI = [
    "continuous improvement", "lean", "kaizen", "six sigma", "dmaic", "value stream mapping", "5s", "kanban",
    "oee", "smed", "root cause analysis", "process optimization", "standard work", "bottleneck", "kpi",
    "pull system", "waste reduction", "data analysis", "power bi", "python", "minitab", "production planning",
    "supply chain", "operations", "project management", "stakeholder",
]

def verbo_azione(parola: str) -> bool:
    """Verbo d'azione in inglese (elenco) o participio passato italiano («Condotta», «Guidata», «Sviluppato», «Ridotto»…):
    24/11, prima i CV in italiano perdevano punti per un falso allarme."""
    p = parola.lower()
    return p in VERBI_AZIONE or bool(re.fullmatch(r"[a-zàèéìòù]{3,}(at[oaie]|it[oaie]|ut[oaie]|ott[oaie]|tt[oaie]|ss[oaie]|st[oaie]|ust[oaie])", p))


VERBI_AZIONE = {
    "led", "designed", "developed", "implemented", "analyzed", "analysed", "optimized", "optimised", "reduced", "increased",
    "improved", "conducted", "created", "built", "deployed", "managed", "coordinated", "delivered", "launched", "redesigned",
    "performed", "utilized", "applied", "assessed", "evaluated", "supported", "streamlined", "integrated", "served", "learned", "mapped", "standardized", "automated", "trained", "achieved",
}

# Testo che resta delle icone dei modelli grafici (moderncv, Canva, Europass) quando un ATS legge il PDF
RESTI_ICONE = re.compile(r"obile-alt|linkedin-in|envelope|fa-[a-z]+|♂|¶|[-]")


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKC", t).lower()


def _voce(codice: str, esito: str, titolo: str, dettaglio: str = "", come_fare: str = "") -> dict:
    return {"codice": codice, "esito": esito, "titolo": titolo, "dettaglio": dettaglio, "come_fare": come_fare}


def righe_elenco(testo: str) -> list[str]:
    """Le righe dei punti elenco (•, ○, -, *): sono le frasi delle esperienze."""
    righe = [r.strip() for r in testo.splitlines()]
    punti: list[str] = []
    dentro = False
    for r in righe:
        if r and r[0] in "•○◦-*▪●":
            punti.append(r[1:].strip())  # a volte il pallino resta da solo sulla riga: il testo arriva dopo
            dentro = True
        elif dentro and r and not r.isupper() and " — " not in r and not _titolo_voce(r):
            punti[-1] = (punti[-1] + " " + r).strip()  # il punto continua sulla riga dopo
        else:
            dentro = False
    return [x for x in punti if x]


def _titolo_voce(r: str) -> bool:
    """Righe che non continuano un punto: titoli di voce («Ruolo, Azienda — 2024») o luoghi in corsivo («Milan, Italy»)."""
    return bool(re.search(r"\b(19|20)\d{2}\s*$", r)) or bool(re.fullmatch(r"[A-Z][\w .()'-]+, [A-Z][\w .()'-]+", r))


def parole_chiave(testo: str, elenco: list[str] = PAROLE_CHIAVE_CI) -> dict:
    t = _norm(testo)
    presenti = [k for k in elenco if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t)]
    return {"presenti": presenti, "mancanti": [k for k in elenco if k not in presenti]}


def controlla(lettura: dict, mercato: str = "italia") -> list[dict]:
    testo = lettura.get("testo") or ""
    t = _norm(testo)
    m = MERCATI[mercato]
    voci: list[dict] = []

    if len(testo.strip()) < 300:
        voci.append(_voce("testo", "problema", "Il testo non si legge",
                          "Un ATS legge solo il testo: questo file sembra un'immagine o una scansione.",
                          "Esporta il CV da Word o LaTeX come PDF con testo (non scansionato)."))
        return voci
    voci.append(_voce("testo", "ok", "Il testo si legge", f"{len(testo.split())} parole estratte nell'ordine del file."))

    resti = sorted(set(RESTI_ICONE.findall(testo)))
    if resti:
        voci.append(_voce("icone", "problema", "Le icone diventano testo sporco",
                          "Un ATS legge: " + ", ".join(repr(x) for x in resti[:5]) + ". Può sbagliare telefono o contatti.",
                          "Contatti in testo semplice: «Phone: +39 …», «Email: …», «LinkedIn: linkedin.com/in/…»."))
    else:
        voci.append(_voce("icone", "ok", "Nessun resto di icone"))

    if re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", testo):
        voci.append(_voce("email", "ok", "Email presente"))
    else:
        voci.append(_voce("email", "problema", "Email non trovata", come_fare="Scrivi l'email in chiaro in alto."))
    if re.search(r"\+\d{2}[\d\s]{8,}", testo):
        voci.append(_voce("telefono", "ok", "Telefono con prefisso internazionale"))
    else:
        voci.append(_voce("telefono", "attenzione", "Telefono senza prefisso internazionale",
                          come_fare="Scrivilo come +39 …: le aziende estere lo usano così."))
    if "linkedin.com/in/" in t:
        voci.append(_voce("linkedin", "ok", "Link LinkedIn completo"))
    else:
        voci.append(_voce("linkedin", "attenzione", "Link LinkedIn incompleto",
                          "C'è solo il nome del profilo: non è cliccabile né riconoscibile per un ATS.",
                          "Scrivi linkedin.com/in/<tuo-profilo>."))

    mancanti = [nome for nome, alias in SEZIONI.items() if not any(re.search(r"(?m)^\s*" + re.escape(a) + r"\s*$", t) for a in alias)]
    if mancanti:
        voci.append(_voce("sezioni", "problema", "Sezioni standard non riconosciute: " + ", ".join(mancanti),
                          come_fare="Usa titoli standard: Work Experience, Education, Skills."))
    else:
        voci.append(_voce("sezioni", "ok", "Sezioni standard riconosciute"))

    mesi = re.findall(r"(?i)\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec|gen|mag|giu|lug|ago|set|ott|dic)[a-z]*\.?\s+\d{4}|\b\d{1,2}/\d{4}\b", testo)
    if len(mesi) < 3:
        voci.append(_voce("date", "attenzione", "Date solo con l'anno",
                          "Molti ATS calcolano i mesi di esperienza: con il solo anno ne contano zero o li stimano male.",
                          "Scrivi mese e anno di inizio e fine (es. «Mar 2026 – Sep 2026»)."))
    else:
        voci.append(_voce("date", "ok", "Date con mese e anno"))

    punti = righe_elenco(testo)
    if punti:
        con_numeri = [p for p in punti if re.search(r"\d", p)]
        quota = len(con_numeri) / len(punti)
        if quota < 0.3:
            voci.append(_voce("numeri", "attenzione", f"Pochi risultati misurati ({len(con_numeri)} punti su {len(punti)})",
                              "Recruiter e ATS premiano i risultati con un numero (−20% scorte, 3 linee, 15 persone…).",
                              "Aggiungi i numeri VERI che conosci (anche stime prudenti dichiarate come tali)."))
        else:
            voci.append(_voce("numeri", "ok", f"Risultati misurati in {len(con_numeri)} punti su {len(punti)}"))
        deboli = [p for p in punti if not verbo_azione(_norm(p).split(" ")[0].strip(",."))]
        if deboli:
            voci.append(_voce("verbi", "attenzione", f"{len(deboli)} punti non iniziano con un verbo d'azione",
                              "Es.: «" + deboli[0][:80] + "»", "Inizia ogni punto con un verbo al passato (Led, Reduced, Designed…)."))
        else:
            voci.append(_voce("verbi", "ok", "Ogni punto inizia con un verbo d'azione"))

    if lettura.get("immagini"):
        if m["foto"] == "no":
            voci.append(_voce("foto", "problema", f"Foto nel CV ({m['nome']})",
                              "Nel mercato scelto la foto non si mette: molte aziende scartano il CV per evitare discriminazioni.",
                              "Usa la versione senza foto."))
        else:
            voci.append(_voce("foto", "ok", f"Foto ammessa ({m['nome']})", "L'ATS la ignora; le persone la vedono."))

    consenso = "gdpr" in t or "196/2003" in t or "679/2016" in t or "2016/679" in t
    if m["consenso_gdpr"] and not consenso:
        voci.append(_voce("gdpr", "attenzione", "Manca il consenso al trattamento dei dati",
                          come_fare="In Italia si aggiunge in fondo l'autorizzazione (Reg. UE 2016/679)."))
    elif not m["consenso_gdpr"] and consenso:
        voci.append(_voce("gdpr", "attenzione", f"Consenso privacy all'italiana ({m['nome']})",
                          "Fuori dall'Italia non serve e occupa spazio.", "Toglilo nella versione per questo mercato."))

    pag = lettura.get("pagine")
    if pag and pag > m["pagine_max"]:
        voci.append(_voce("pagine", "attenzione", f"{pag} pagine: per {m['nome']} da neolaureato al massimo {m['pagine_max']}",
                          come_fare="Togli i progetti meno legati al ruolo."))
    elif pag:
        voci.append(_voce("pagine", "ok", f"{pag} pagine"))

    if re.search(r"(?i)\b(msc|bsc|master|laurea)\b[^\n]{0,40}\bstudent\b|\bstudent\b[^\n]{0,10}\bin\b", testo) and not re.search(r"(?i)expected|prevista|graduation", testo):
        voci.append(_voce("laurea", "attenzione", "La data di laurea non c'è",
                          "«Student» senza data fa pensare che tu non sia disponibile presto.",
                          "Scrivi «Expected graduation: Dec 2026»."))

    pk = parole_chiave(testo)
    voci.append(_voce("parole_chiave", "ok" if len(pk["presenti"]) >= 10 else "attenzione",
                      f"Parole chiave del continuous improvement: {len(pk['presenti'])} su {len(PAROLE_CHIAVE_CI)}",
                      "Mancano: " + ", ".join(pk["mancanti"][:12]),
                      "Aggiungi solo quelle che hai usato davvero; per ogni annuncio il programma confronterà le sue (C4)."))
    return voci


def punteggio(voci: list[dict]) -> int:
    """Indicativo, 0-100: −15 per problema, −5 per attenzione."""
    return max(0, 100 - sum(15 if v["esito"] == "problema" else 5 if v["esito"] == "attenzione" else 0 for v in voci))
