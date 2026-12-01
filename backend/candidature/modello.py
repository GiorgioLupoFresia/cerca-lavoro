"""Il modello linguistico locale (Ollama sul PC, nessun servizio esterno). Modello leggero per i lavori di routine (traduzioni);
le lettere con quello grande (qwen3.6:35b, più preciso: 24/11, «sono cose fondamentali»), scritte solo quando la persona le chiede."""
from __future__ import annotations

import os

import httpx

URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")


MODELLO_LETTERE = "qwen3.6:35b"


def modello() -> str:
    return os.environ.get("CANDIDATURE_MODELLO", "qwen3.5:9b")


def modello_lettere() -> str:
    return os.environ.get("CANDIDATURE_MODELLO_LETTERE", MODELLO_LETTERE)


def scrivi(sistema: str, utente: str, timeout: float = 300, nome: str | None = None) -> str | None:
    """Risposta del modello (`nome`, altrimenti quello leggero); None se Ollama non è raggiungibile.
    Il modello resta in memoria solo 2 minuti dopo l'ultima richiesta: libera subito la scheda video."""
    try:
        r = httpx.post(f"{URL}/api/chat", timeout=timeout, json={
            "model": nome or modello(), "stream": False, "think": False, "keep_alive": "2m",
            "options": {"temperature": 0.4, "num_ctx": 8192},
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": utente}]})
        r.raise_for_status()
        return ((r.json().get("message") or {}).get("content") or "").strip() or None
    except (httpx.HTTPError, ValueError):
        return None
