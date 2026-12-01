"""Testo pronto da incollare in Claude (01/12): per chi non ha un PC adatto al modello locale, CV e lettera si fanno nel proprio
Claude caricando il CV e incollando questo testo. Logica pura con test.

Le stesse regole del programma: niente esperienze o competenze inventate, CV leggibile dai filtri ATS, lettera nella lingua
dell'annuncio, e l'elenco di ciò che l'annuncio chiede ma il CV non mostra (decide la persona se è vero).
"""
from __future__ import annotations

import html

ESTRATTO = 1200  # sotto questa lunghezza la descrizione è quasi certamente solo un estratto (Jooble, avvisi via email)


def lingua(a: dict) -> str:
    from . import adatta
    try:
        return "italiano" if adatta.lingua_annuncio(a) == "it" else "inglese"
    except Exception:  # noqa: BLE001
        return "la lingua dell'annuncio"


def testo(a: dict, profilo: dict | None = None) -> str:
    profilo = profilo or {}
    descr = html.unescape(a.get("testo") or a.get("testo_breve") or "").replace("\xa0", " ")
    descr = "\n".join(" ".join(r.split()) for r in descr.splitlines()).strip()
    corto = not a.get("completa") if "completa" in a else len(descr) < ESTRATTO
    righe = [
        "Ti allego il mio CV. Voglio candidarmi a questo annuncio:",
        "",
        f"Ruolo: {a.get('titolo') or ''}",
        f"Azienda: {a.get('azienda') or 'non indicata (forse un’agenzia di selezione)'}",
        f"Luogo: {a.get('luogo') or ''}",
        f"Link: {a.get('url') or ''}",
        "",
        "Descrizione" + (" (solo un estratto: incollo qui sotto il testo completo preso dal link)" if corto else "") + ":",
        descr or "(nessuna: la incollo qui sotto)",
    ]
    if corto:
        righe += ["", "[QUI INCOLLA LA DESCRIZIONE COMPLETA DELL'ANNUNCIO]"]
    obiettivo = profilo.get("obiettivo")
    righe += [
        "",
        "Cosa ti chiedo:",
        "1. Adatta il mio CV a questo annuncio. Usa le parole chiave dell'annuncio solo dove corrispondono a esperienze, "
        "studi e competenze che ho davvero: non inventare nulla e non esagerare i livelli. Formato semplice, leggibile dai "
        "filtri automatici (ATS): niente tabelle, colonne, grafici o testo nelle immagini; titoli delle sezioni standard; "
        "una pagina se possibile (due al massimo).",
        f"2. Scrivi una lettera di presentazione in {lingua(a)}: al massimo 250-300 parole, concreta, che colleghi 2 o 3 "
        "mie esperienze reali ai requisiti principali dell'annuncio, senza frasi fatte.",
        "3. Elenca i requisiti dell'annuncio che non risultano dal mio CV: deciderò io se sono veri e se aggiungerli.",
        "4. Dimmi in una riga se secondo te l'annuncio è adatto al mio profilo e perché.",
    ]
    if obiettivo:
        righe.append(f"(Il mio obiettivo: {obiettivo}.)")
    return "\n".join(righe)
