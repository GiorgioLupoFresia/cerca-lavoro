"""CV in italiano per gli annunci in italiano (23/11). Una traduzione sola, fatta frase per frase dal modello locale e CONTROLLATA:
ogni frase tradotta deve avere gli stessi numeri dell'originale e nessuna competenza in più (stesso vocabolario di adatta.py, che conosce
anche i sinonimi italiani); se una frase non passa resta in inglese ed è segnalata. Il risultato va riletto dalla persona.

    python -m candidature.traduci          (dalla cartella backend) → dati/cv/cv_it.json, rapporto e CV di prova in PDF
"""
from __future__ import annotations

import copy
import json
import re
import sys
from pathlib import Path

from . import adatta

DATI = Path(__file__).resolve().parents[2] / "dati"
MESI = {"Jan": "gen", "Feb": "feb", "Mar": "mar", "Apr": "apr", "May": "mag", "Jun": "giu", "Jul": "lug", "Aug": "ago",
        "Sep": "set", "Oct": "ott", "Nov": "nov", "Dec": "dic", "Present": "oggi"}
LINGUE = {"Italian": "Italiano", "English": "Inglese", "German": "Tedesco", "French": "Francese", "Spanish": "Spagnolo",
          "Native": "madrelingua", "Fluent": "fluente"}
ISTRUZIONI = ("Traduci in italiano per un curriculum professionale italiano. Regole:\n"
              "1. Stile dei CV italiani: frasi con il participio passato senza soggetto (es. «Guidata la riorganizzazione…», «Sviluppato…», «Formati gli operatori…»), "
              "mai «Ho…» né nomi d'azione come «Sviluppo e implementazione…».\n"
              "2. Mantieni esattamente numeri e percentuali, SEMPRE in cifre (3, non «tre»); sigle (SMED, VSM, VSD, KPI, MSc, BSc); nomi di aziende, università e software.\n"
              "3. Lascia in inglese i termini che in Italia si usano in inglese: operations, supply chain, lean, kanban, one-piece flow, lead time, setup, "
              "business analytics, last-mile, dashboard, end-to-end. «Shop floor» = «reparto»; «income statement» = «conto economico».\n"
              "4. Non aggiungere e non togliere informazioni. Rispondi solo con la traduzione, senza virgolette e senza spiegazioni.")


def data_it(d: str) -> str:
    """«Mar 2026» → «mar 2026»."""
    return " ".join(MESI.get(p, p) for p in str(d or "").split())


def testi(cv: dict) -> list[tuple[tuple, str]]:
    """Le frasi da tradurre con il loro percorso nel CV (nomi, aziende, luoghi, date e voci delle competenze restano)."""
    out: list[tuple[tuple, str]] = []
    if cv.get("titolo"):
        out.append((("titolo",), cv["titolo"]))
    out.append((("profilo",), cv["profilo"]))
    for i, e in enumerate(cv.get("esperienze") or []):
        out.append((("esperienze", i, "ruolo"), e["ruolo"]))
        out += [(("esperienze", i, "punti", k), p) for k, p in enumerate(e.get("punti") or [])]
    for i, f in enumerate(cv.get("formazione") or []):
        out.append((("formazione", i, "titolo"), f["titolo"]))
        out += [(("formazione", i, "dettagli", k), p) for k, p in enumerate(f.get("dettagli") or [])]
    for i, p in enumerate(cv.get("progetti") or []):
        out.append((("progetti", i, "titolo"), p["titolo"]))
        out += [(("progetti", i, "punti", k), x) for k, x in enumerate(p.get("punti") or [])]
    for i, g in enumerate(cv.get("competenze") or []):
        out.append((("competenze", i, "gruppo"), g["gruppo"]))
    for i, a in enumerate(cv.get("attivita") or []):
        out.append((("attivita", i, "titolo"), a["titolo"]))
        out += [(("attivita", i, "punti", k), x) for k, x in enumerate(a.get("punti") or [])]
    return out


def problemi(originale: str, tradotto: str | None) -> list[str]:
    """Una traduzione va bene se ha gli stessi numeri, nessuna competenza in più e una lunghezza ragionevole."""
    if not tradotto or not tradotto.strip():
        return ["traduzione vuota"]
    out = []
    if adatta._numeri(originale) != adatta._numeri(tradotto):
        out.append(f"numeri diversi ({sorted(adatta._numeri(originale))} → {sorted(adatta._numeri(tradotto))})")
    nuove = adatta.termini(tradotto) - adatta.termini(originale)
    if nuove:
        out.append("competenze in più: " + ", ".join(sorted(nuove)))
    if not 0.5 <= len(tradotto) / max(1, len(originale)) <= 2.2:
        out.append("lunghezza sospetta")
    if re.search(r"(?i)^(ecco|traduzione|here is)|\n", tradotto.strip()):
        out.append("contiene spiegazioni o più righe")
    return out


def applica(cv: dict, traduzioni: dict[tuple, str]) -> dict:
    """Il CV in italiano: le frasi tradotte al loro posto, mesi e lingue con la tabella fissa, `lingua_cv` = "it"."""
    nuovo = copy.deepcopy(cv)
    for percorso, testo in traduzioni.items():
        dove = nuovo
        for passo in percorso[:-1]:
            dove = dove[passo]
        dove[percorso[-1]] = testo
    for sez in ("esperienze", "formazione"):
        for x in nuovo.get(sez) or []:
            x["inizio"], x["fine"] = data_it(x.get("inizio")), data_it(x.get("fine")).replace("(expected)", "(prevista)")
            if x.get("luogo"):
                x["luogo"] = re.sub(r"\bItaly\b", "Italia", re.sub(r"\bMilan\b", "Milano", x["luogo"]))
            if x.get("azienda"):
                x["azienda"] = re.sub(r"\((\w+) plant\)", r"(stabilimento \1)", x["azienda"].replace("(Space Division)", "(Divisione Spazio)"))
    for x in nuovo.get("lingue") or []:
        x["lingua"], x["livello"] = LINGUE.get(x["lingua"], x["lingua"]), LINGUE.get(x["livello"], x["livello"])
    nuovo["lingua_cv"] = "it"
    return nuovo


TITOLI_STUDIO = [  # i titoli di studio non si lasciano al modello (una volta ha scritto «Master di II livello» per MSc: un titolo diverso)
    (r"^MSc in (.+)$", "Laurea magistrale in {}"), (r"^M\.?Sc\.? (.+)$", "Laurea magistrale in {}"),
    (r"^BSc in (.+)$", "Laurea triennale in {}"), (r"^B\.?Sc\.? (.+)$", "Laurea triennale in {}"),
]
MATERIE = {"Management Engineering": "Ingegneria Gestionale", "Mechanical Engineering": "Ingegneria Meccanica",
           "Industrial Engineering": "Ingegneria Industriale", "Electrical Engineering": "Ingegneria Elettrica"}


def titolo_di_studio(t: str) -> str | None:
    for schema, modello in TITOLI_STUDIO:
        m = re.match(schema, t.strip())
        if m:
            return modello.format(MATERIE.get(m.group(1).strip(), m.group(1).strip()))
    return None


def da_mappa(cv: dict, mappa: dict[str, str]) -> tuple[dict, list[dict]]:
    """Una traduzione già scritta («percorso» → testo, es. «esperienze/1/punti/0»), con gli stessi controlli: le frasi che non passano restano in inglese."""
    traduzioni, rapporto = {}, []
    for percorso, testo in testi(cv):
        chiave = "/".join(map(str, percorso))
        t = mappa.get(chiave)
        p = problemi(testo, t)
        if t and not p:
            traduzioni[percorso] = t
        rapporto.append({"dove": chiave, "originale": testo, "tradotto": t if not p else None, "problemi": p})
    return applica(cv, traduzioni), rapporto


def traduci_cv(cv: dict, scrivi) -> tuple[dict, list[dict]]:
    """Traduce frase per frase con `scrivi(sistema, testo)` (due tentativi); restituisce il CV in italiano e il rapporto per frase."""
    traduzioni, rapporto = {}, []
    for percorso, testo in testi(cv):
        fisso = titolo_di_studio(testo) if percorso[0] == "formazione" and percorso[-1] == "titolo" else None
        if fisso:
            traduzioni[percorso] = fisso
            rapporto.append({"dove": "/".join(map(str, percorso)), "originale": testo, "tradotto": fisso, "problemi": []})
            continue
        esito, ultimo = None, []
        for _ in range(2):
            t = (scrivi(ISTRUZIONI, testo) or "").strip().strip('"«»').strip()
            ultimo = problemi(testo, t)
            if not ultimo:
                esito = t
                break
        if esito:
            traduzioni[percorso] = esito
        rapporto.append({"dove": "/".join(map(str, percorso)), "originale": testo, "tradotto": esito, "problemi": ultimo if not esito else []})
    return applica(cv, traduzioni), rapporto


def main() -> None:
    sys.stdout.reconfigure(encoding="utf8")
    from . import c3, controlli, genera, lettura, modello
    c3.carica_env()
    cv = json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8"))
    manuale = DATI / "cv" / "traduzione_manuale.json"
    if manuale.exists() and "--modello" not in sys.argv:  # la traduzione scritta e riletta vale più di quella del modello
        cv_it, rapporto = da_mappa(cv, json.loads(manuale.read_text(encoding="utf8")))
    else:
        cv_it, rapporto = traduci_cv(cv, modello.scrivi)
    (DATI / "cv" / "cv_it.json").write_text(json.dumps(cv_it, ensure_ascii=False, indent=1), encoding="utf8")
    (DATI / "cv" / "traduzione_rapporto.json").write_text(json.dumps(rapporto, ensure_ascii=False, indent=1), encoding="utf8")
    foto = next((p for p in (DATI / "cv").glob("foto.*")), None)
    uscita = DATI / "uscita" / "cv" / f"CV_{cv['nome'].replace(' ', '_')}_italia_in_italiano.pdf"
    genera.scrivi_pdf(genera.contenuto(cv_it, "italia"), uscita, foto, controlli.MERCATI["italia"]["pagine_max"])
    ats = controlli.punteggio(controlli.controlla(lettura.estrai_testo(uscita), "italia"))
    rimaste = [r for r in rapporto if not r["tradotto"]]
    print(f"Tradotte {len(rapporto) - len(rimaste)} frasi su {len(rapporto)}; CV in italiano: {uscita.name} (ATS {ats}/100)")
    for r in rimaste:
        print(f"  rimasta in inglese ({r['dove']}): {r['originale'][:80]} — {'; '.join(r['problemi'])}")


if __name__ == "__main__":
    main()
