"""Step C1 da riga di comando: controlla il CV originale e genera le versioni per gli ATS, poi le rilegge come un ATS.

    python -m candidature.c1            (dalla cartella backend)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import controlli, genera, lettura

DATI = Path(__file__).resolve().parents[2] / "dati"


def _originale() -> Path | None:
    for p in sorted((DATI / "cv").glob("*")):
        if p.suffix.lower() in (".pdf", ".docx") and not p.name.startswith("~"):
            return p
    return None


def esegui() -> dict:
    cv = json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8"))
    foto = next((p for p in (DATI / "cv").glob("foto.*")), None)
    rapporto: dict = {"originale": {}, "versioni": {}}
    orig = _originale()
    if orig:
        letto = lettura.estrai_testo(orig)
        for m in genera.VARIANTI:
            v = controlli.controlla(letto, m)
            rapporto["originale"][m] = {"punteggio": controlli.punteggio(v), "voci": v}
    cartella = DATI / "uscita" / "cv"
    base = cv["nome"].replace(" ", "_")
    for m in genera.VARIANTI:
        parti = genera.contenuto(cv, m)
        pdf = genera.scrivi_pdf(parti, cartella / f"CV_{base}_{m}.pdf", foto, controlli.MERCATI[m]["pagine_max"])
        genera.scrivi_docx(parti, cartella / f"CV_{base}_{m}.docx", foto)
        letto = lettura.estrai_testo(pdf)
        v = controlli.controlla(letto, m)
        rapporto["versioni"][m] = {"file": pdf.name, "pagine": letto["pagine"], "punteggio": controlli.punteggio(v), "voci": v}
    (cartella / "rapporto.json").write_text(json.dumps(rapporto, ensure_ascii=False, indent=1), encoding="utf8")
    return rapporto


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    r = esegui()
    for m, x in r["versioni"].items():
        prima = r["originale"].get(m, {}).get("punteggio")
        print(f"{m}: {prima} -> {x['punteggio']} ({x['pagine']} pag.)")
        for v in x["voci"]:
            if v["esito"] != "ok":
                print("   ", v["esito"], v["titolo"])
