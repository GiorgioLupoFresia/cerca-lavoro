"""Dove sta un annuncio rispetto alle zone del profilo: coordinate da Nominatim (OpenStreetMap, al massimo 1 richiesta
al secondo, con memoria su file come chiede la sua politica d'uso) e distanza in linea d'aria."""
from __future__ import annotations

import json
import math
import re
from pathlib import Path

import httpx

from .rete import Cortese

NOMI_PAESI = {"it": ["italy", "italia"], "ch": ["switzerland", "schweiz", "suisse", "svizzera"],
              "gb": ["united kingdom", "uk", "england", "scotland", "wales", "great britain"], "us": ["united states", "usa", "us"]}


def distanza_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    la1, lo1, la2, lo2 = map(math.radians, (*a, *b))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def paese_dal_testo(luogo: str) -> str | None:
    t = (luogo or "").lower()
    for cc, nomi in NOMI_PAESI.items():
        if any(re.search(r"(?<![a-z])" + re.escape(n) + r"(?![a-z])", t) for n in nomi):
            return cc
    if re.search(r",\s*[A-Z]{2}\b", luogo or "") and re.search(r"\b(AL|AZ|CA|CO|CT|FL|GA|IL|IN|MA|MI|MN|NC|NJ|NY|OH|PA|TX|VA|WA|WI)\b", luogo or ""):
        return "us"
    return None


class Geocoder:
    def __init__(self, file_memoria: Path, http: httpx.Client):
        self.file, self.http, self.cortese = file_memoria, http, Cortese(1.1)
        self.memoria: dict = json.loads(file_memoria.read_text(encoding="utf8")) if file_memoria.exists() else {}

    def coordinate(self, luogo: str, paese: str | None = None) -> dict | None:
        chiave = f"{luogo}|{paese or ''}".lower().strip()
        if not luogo.strip():
            return None
        if chiave not in self.memoria:
            self.cortese.aspetta()
            params = {"q": luogo, "format": "json", "limit": 1, "addressdetails": 1}
            if paese:
                params["countrycodes"] = paese
            try:
                r = self.http.get("https://nominatim.openstreetmap.org/search", params=params)
                d = r.json() if r.status_code == 200 else []
            except (httpx.HTTPError, ValueError):
                return None
            self.memoria[chiave] = ({"lat": float(d[0]["lat"]), "lon": float(d[0]["lon"]),
                                     "paese": (d[0].get("address") or {}).get("country_code")} if d else None)
            self.file.parent.mkdir(parents=True, exist_ok=True)
            self.file.write_text(json.dumps(self.memoria, ensure_ascii=False), encoding="utf8")
        return self.memoria[chiave]


def zona_annuncio(annuncio: dict, zone: list[dict], geo: Geocoder) -> dict | None:
    """La prima zona del profilo in cui cade l'annuncio (o da remoto nel paese), con la distanza."""
    paese = annuncio.get("paese") or paese_dal_testo(annuncio.get("luogo", ""))
    pezzi = [p.strip() for p in re.split(r"[;|/]| or ", annuncio.get("luogo") or "") if p.strip()]
    for z in zone:
        if paese and paese != z["paese"]:
            continue
        if annuncio.get("remoto") and z.get("anche_remoto") and paese == z["paese"]:
            return {"zona": z["luogo"] or z["paese"].upper(), "km": None, "remoto": True, "paese": z["paese"]}
        if not z.get("luogo"):  # tutto il paese (es. USA)
            if paese == z["paese"]:
                return {"zona": z["paese"].upper(), "km": None, "remoto": False, "paese": z["paese"]}
            continue
        centro = geo.coordinate(z["luogo"], z["paese"])
        if not centro:
            continue
        for p in pezzi[:3]:
            c = geo.coordinate(p, z["paese"])
            if c and c.get("paese") == z["paese"]:
                km = distanza_km((centro["lat"], centro["lon"]), (c["lat"], c["lon"]))
                if km <= z.get("raggio_km", 30):
                    return {"zona": z["luogo"], "km": round(km), "remoto": False, "paese": z["paese"]}
    return None
