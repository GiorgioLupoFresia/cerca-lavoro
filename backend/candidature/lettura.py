"""Lettura del CV come la fa un ATS: solo il testo, nell'ordine in cui il file lo contiene (C1)."""
from __future__ import annotations

from pathlib import Path


def estrai_testo(percorso: str | Path) -> dict:
    """Testo, numero di pagine e immagini di un CV in PDF o Word."""
    p = Path(percorso)
    if p.suffix.lower() == ".pdf":
        import pypdf

        r = pypdf.PdfReader(str(p))
        return {"testo": "\n".join(pg.extract_text() or "" for pg in r.pages), "pagine": len(r.pages),
                "immagini": sum(len(pg.images) for pg in r.pages), "formato": "pdf"}
    if p.suffix.lower() == ".docx":
        import docx

        d = docx.Document(str(p))
        righe = [par.text for par in d.paragraphs]
        for t in d.tables:  # gli ATS spesso leggono male le tabelle: le contiamo a parte
            for riga in t.rows:
                righe.append(" | ".join(c.text for c in riga.cells))
        return {"testo": "\n".join(righe), "pagine": None, "immagini": len(d.inline_shapes), "formato": "docx",
                "tabelle": len(d.tables)}
    raise ValueError(f"Formato non gestito: {p.suffix} (servono PDF o Word .docx)")
