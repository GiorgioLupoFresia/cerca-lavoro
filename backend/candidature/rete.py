"""Collegamenti in rete: certificati del sistema (su Windows comprendono quelli dell'antivirus), nome del programma, pause."""
from __future__ import annotations

import ssl
import time

import httpx

CONTESTO_SSL = ssl.create_default_context()
INTESTAZIONI = {"User-Agent": "candidature/0.1 (strumento personale di ricerca lavoro)"}


def client(timeout: float = 30) -> httpx.Client:
    return httpx.Client(timeout=timeout, verify=CONTESTO_SSL, headers=INTESTAZIONI, follow_redirects=True)


class Cortese:
    """Al massimo una richiesta ogni `pausa` secondi allo stesso servizio (regola di Nominatim e buona educazione con gli altri)."""

    def __init__(self, pausa: float = 1.0):
        self.pausa, self.ultima = pausa, 0.0

    def aspetta(self) -> None:
        attesa = self.pausa - (time.monotonic() - self.ultima)
        if attesa > 0:
            time.sleep(attesa)
        self.ultima = time.monotonic()
