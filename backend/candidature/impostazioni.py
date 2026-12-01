"""Le scelte della persona che valgono per tutto il programma (23/11): per ora quali paesi sono accesi.
Un paese spento non si cerca, non si prepara e non si mostra; riaccendendolo torna tutto (le candidature già fatte restano nei file).
"""
from __future__ import annotations

import json
from pathlib import Path

DATI = Path(__file__).resolve().parents[2] / "dati"
FILE = DATI / "impostazioni.json"
PAESI = {"it": "Italia", "ch": "Svizzera", "gb": "Regno Unito", "us": "Stati Uniti"}


def leggi(file: Path = FILE) -> dict:
    try:
        d = json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() else {}
    except (ValueError, OSError):
        d = {}
    paesi = d.get("paesi") or {}
    return {"paesi": {k: bool(paesi.get(k, True)) for k in PAESI}}  # quelli mai toccati restano accesi


def paesi_attivi(file: Path = FILE) -> set[str]:
    return {k for k, acceso in leggi(file)["paesi"].items() if acceso}


def imposta_paese(codice: str, acceso: bool, file: Path = FILE) -> dict:
    if codice not in PAESI:
        raise ValueError(f"paese sconosciuto: {codice}")
    d = leggi(file)
    d["paesi"][codice] = bool(acceso)
    if not any(d["paesi"].values()):
        raise ValueError("Almeno un paese deve restare acceso.")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf8")
    return d


def nel_paese_attivo(paese: str, attivi: set[str]) -> bool:
    """Un annuncio senza paese conosciuto si tiene (meglio vederlo che perderlo)."""
    return not paese or paese not in PAESI or paese in attivi
