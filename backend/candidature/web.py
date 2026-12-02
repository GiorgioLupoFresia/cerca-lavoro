"""Pagina web delle candidature: http://127.0.0.1:8200 (solo dal PC; dal telefono con Tailscale, vedi collegamento-tailscale.ps1).

    python -m candidature.web          (dalla cartella backend; lo avvia anche avvia-servizio.ps1)

Mostra le candidature con CV e lettera, i pulsanti (le stesse azioni del bot), le aziende col punteggio e gli annunci trovati.
"""
from __future__ import annotations

import json
import threading
import time
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from . import adatta, azioni, c3, c4, impostazioni, invio

DATI = Path(__file__).resolve().parents[2] / "dati"
PAGINA = Path(__file__).resolve().parent / "pagina" / "index.html"
app = FastAPI(title="Candidature")
LAVORO: dict = {"in_corso": None, "inizio": None, "esito": None}


def _json(f: Path, vuoto):
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else vuoto


@app.get("/", response_class=HTMLResponse)
def pagina():
    return PAGINA.read_text(encoding="utf8")


@app.get("/api/candidature")
def candidature():
    stato_reg = azioni.registro().stato()
    attivi = impostazioni.paesi_attivi()
    out, nascoste = [], 0
    for d in c4.CARTELLA.glob("*/scheda.json"):
        s = json.loads(d.read_text(encoding="utf8"))
        cartella = d.parent.name
        if not impostazioni.nel_paese_attivo(adatta.paese_annuncio(s["annuncio"]), attivi):
            nascoste += 1
            continue
        lettera = d.parent / "lettera.txt"
        out.append({"cartella": cartella, "stato": s.get("stato"), "preparata_il": s.get("preparata_il"), "annuncio": s["annuncio"],
                    "azienda": s.get("azienda"), "come": s["come_candidarsi"], "variante_cv": s.get("variante_cv"), "lingua": s.get("lingua_lettera"),
                    "parole_chiave": s.get("parole_chiave"), "ats": s.get("ats_cv"), "pagine": s.get("pagine_cv"),
                    "lettera_autore": (s.get("lettera") or {}).get("autore"), "lettera_motivo": (s.get("lettera") or {}).get("motivo"),
                    "ha_lettera": c4.ha_lettera(s),
                    "modifica": s.get("modifica"), "lettera": lettera.read_text(encoding="utf8") if lettera.exists() else "",
                    "file": sorted(p.name for p in d.parent.glob("*.pdf")), "ultimo_evento": stato_reg.get(cartella)})
    ordine = {"da_rivedere": 0, "da_inviare_tu": 1, "inviata": 2, "scartata": 3, "scaduta": 4}
    out.sort(key=lambda x: (ordine.get(x["stato"], 9), c4.PRIORITA_PAESE.get(adatta.paese_annuncio(x["annuncio"]), 9), -((x["azienda"] or {}).get("punteggio") or 0)))
    solleciti = {v["cartella"] for v in invio.da_sollecitare(stato_reg)}
    for x in out:
        x["sollecito"] = x["cartella"] in solleciti
    return {"candidature": out, "conteggi": dict(Counter(x["stato"] for x in out)), "lavoro": LAVORO, "nascoste": nascoste}


@app.get("/api/file/{cartella}/{nome}")
def file(cartella: str, nome: str):
    if azioni.leggi(cartella) is None or "/" in nome or "\\" in nome or not nome.endswith(".pdf"):
        raise HTTPException(404, "File non trovato")
    f = c4.CARTELLA / cartella / nome
    if not f.exists():
        raise HTTPException(404, "File non trovato")
    return FileResponse(f, media_type="application/pdf", headers={"Content-Disposition": f'inline; filename="{nome}"'})


@app.post("/api/azione")
def azione(dati: dict):
    tipo, cartella = str(dati.get("tipo") or ""), str(dati.get("cartella") or "")
    if tipo not in ("conferma", "inviata", "scarta", "modifica"):
        raise HTTPException(400, "Azione sconosciuta")
    return azioni.esegui(tipo, cartella, str(dati.get("richiesta") or ""))


def _in_sottofondo(nome: str, funzione) -> dict:
    if LAVORO["in_corso"]:
        return {"ok": False, "messaggio": f"Sto già lavorando: {LAVORO['in_corso']}."}

    def gira():
        try:
            LAVORO["esito"] = funzione()
        except Exception as e:  # noqa: BLE001
            LAVORO["esito"] = f"Non riuscito: {type(e).__name__}: {str(e)[:150]}"
        finally:
            LAVORO["in_corso"] = None
    LAVORO.update(in_corso=nome, inizio=time.time(), esito=None)
    threading.Thread(target=gira, daemon=True).start()
    return {"ok": True, "messaggio": f"Avviato: {nome}. La pagina si aggiorna da sola."}


@app.post("/api/prepara")
def prepara(dati: dict):
    quanti = max(1, min(10, int(dati.get("quanti") or 3)))
    return _in_sottofondo(f"preparo {quanti} candidature", lambda: f"Preparate {len(c4.esegui(quanti))} candidature.")


@app.post("/api/cerca")
def cerca():
    return _in_sottofondo("cerco gli annunci nuovi", lambda: f"Ricerca finita: {len(c3.esegui()['annunci'])} annunci pertinenti.")


@app.get("/api/aziende")
def aziende():
    elenco = _json(DATI / "uscita" / "aziende.json", [])
    return {"aziende": [{k: a.get(k) for k in ("nome", "tipo", "settore", "zone", "punteggio", "completezza", "voci", "annunci_nelle_tue_zone",
                                                 "scartata", "motivi_scarto", "nuova", "sponsor_visto_uk")} | {"dipendenti": (a.get("dati") or {}).get("dipendenti"),
                                                                                                         "sede": (a.get("dati") or {}).get("paese_sede")}
                        for a in elenco]}


@app.get("/api/annunci")
def annunci():
    elenco = _json(DATI / "uscita" / "annunci.json", [])
    from . import annunci as an
    fatti = {p.name for p in c4.CARTELLA.glob("*") if (p / "scheda.json").exists()}
    from . import scadenze
    out, attivi, chiusi, segnati = [], impostazioni.paesi_attivi(), scadenze.leggi(), _json(FILE_SEGNATI, {})
    for a in elenco:
        if scadenze.e_scaduto(a, chiusi):  # segnati a mano dopo l'ultima ricerca
            continue
        if not an.pertinente(a) or not impostazioni.nel_paese_attivo(adatta.paese_annuncio(a), attivi):
            continue
        out.append({k: a.get(k) for k in ("fonte", "id", "azienda", "titolo", "luogo", "url", "data", "livello", "avvertenze", "stipendio_annuo_eur", "sito_origine")}
                   | {"zona": (a.get("zona") or {}).get("zona"), "paese": adatta.paese_annuncio(a), "preparata": c4._nome_cartella(a) in fatti,
                      "candidata_il": (segnati.get(scadenze.chiave(a)) or {}).get("quando")})
    out.sort(key=lambda x: (bool(x["candidata_il"]), c4.PRIORITA_PAESE.get(x["paese"], 9), x["livello"] != "adatto", x["azienda"] or ""))
    return {"annunci": out, "per_zona": dict(Counter(x["zona"] for x in out))}


FILE_SEGNATI = DATI / "cache" / "annunci_segnati.json"  # 01/12: annunci a cui la persona si è candidata da sola (col suo Claude)


def _annuncio(ident) -> dict:
    a = next((x for x in _json(DATI / "uscita" / "annunci.json", []) if str(x.get("id")) == str(ident)), None)
    if a is None:
        raise HTTPException(404, "Annuncio non trovato: rifai la pagina.")
    return a


@app.post("/api/per_claude")
def per_claude(dati: dict):
    """Il testo da incollare nel proprio Claude (insieme al CV) per avere CV su misura e lettera."""
    from . import per_claude as pc
    from . import profilo as pr
    from . import descrizioni
    a = _annuncio(dati.get("id"))
    if (dati.get("descrizione") or "").strip():  # la persona ha incollato la descrizione completa presa dal link
        try:
            descrizioni.salva_incollata(str(a.get("id")), dati["descrizione"])
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
    try:
        a = descrizioni.completa(a)  # incollata prima, poi quella della piattaforma; altrimenti resta il riassunto
    except Exception:  # noqa: BLE001
        a = a | {"descrizione": "riassunto"}
    completa = a.get("descrizione") in ("incollata", "completa")
    return {"testo": pc.testo(a | {"completa": completa}, pr.attivo()), "completa": completa, "url": a.get("url")}


# ---------- collegamenti (01/12): Jooble, Gmail con gli avvisi, Telegram, impostati dalla pagina ----------
@app.get("/api/collegamenti")
def collegamenti_stato():
    from . import collegamenti as co
    from . import profilo as pr
    p = pr.attivo()
    zone = p.get("zone") or []
    return {"stato": co.stato(), "paesi": sorted({z.get("paese") for z in zone if z.get("paese")}),
            "ruolo": next((r.get("it") or r.get("en") for r in p.get("ruoli") or []), ""), "luogo": next((z.get("luogo") for z in zone), "")}


@app.post("/api/collegamenti")
def collegamenti_imposta(dati: dict):
    """{nome, valore}: scrive la chiave nel .env (vuoto = toglie). Con il bot Telegram avvia anche il servizio."""
    from . import collegamenti as co
    nome = dati.get("nome") or ""
    valore = co.pulisci(nome, dati.get("valore") or "")
    problema = co.controlla(nome, valore)
    if problema:
        raise HTTPException(400, problema)
    co.imposta_env(co.CHIAVI[nome], valore)
    if nome == "telegram" and valore:
        import subprocess
        script = co.RADICE / "avvia-servizio.ps1"
        if script.exists():  # il bot parte subito (se c'era già acceso, lo script non lo riavvia)
            subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", str(script)],
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return {"messaggio": "Salvato." if valore else "Collegamento tolto."}


@app.post("/api/collegamenti/prova")
def collegamenti_prova(dati: dict):
    from . import collegamenti as co
    from .rete import client
    quale = dati.get("nome") or ""
    if quale.startswith("jooble_"):
        return co.prova_jooble(client(20), quale.split("_", 1)[1], dati.get("parole") or "lavoro", dati.get("luogo") or "")
    if quale == "email":
        return co.prova_email()
    if quale == "telegram":
        return co.prova_telegram(client(20))
    raise HTTPException(400, "Prova sconosciuta.")


@app.post("/api/annuncio_candidata")
def annuncio_candidata(dati: dict):
    """Segna (o toglie il segno) «mi sono candidata/o» su un annuncio dell'elenco."""
    from . import scadenze
    a = _annuncio(dati.get("id"))
    segnati = _json(FILE_SEGNATI, {})
    k = scadenze.chiave(a)
    if dati.get("togli"):
        segnati.pop(k, None)
        messaggio = "Segno tolto."
    else:
        segnati[k] = {"quando": time.strftime("%Y-%m-%d"), "titolo": a.get("titolo"), "azienda": a.get("azienda"), "url": a.get("url")}
        messaggio = f"✓ Segnata: {a.get('titolo')}. La trovi in fondo all'elenco."
    FILE_SEGNATI.parent.mkdir(parents=True, exist_ok=True)
    FILE_SEGNATI.write_text(json.dumps(segnati, ensure_ascii=False, indent=1), encoding="utf8")
    return {"messaggio": messaggio}


@app.post("/api/annuncio_scaduto")
def annuncio_scaduto(dati: dict):
    """L'annuncio è chiuso (visto aprendo il link): non compare più e non si prepara."""
    from . import scadenze
    a = next((x for x in _json(DATI / "uscita" / "annunci.json", []) if str(x.get("id")) == str(dati.get("id"))), None)
    if a is None:
        raise HTTPException(404, "Annuncio non trovato.")
    scadenze.segna_scaduto(a)
    return {"messaggio": f"⌛ Tolto: {a.get('titolo')}. Non lo vedrai più."}


@app.get("/api/impostazioni")
def leggi_impostazioni():
    """Anche cosa c'è su questo PC (01/12): il CV del programma (per preparare CV su misura) e il modello locale (per le lettere).
    Senza, la pagina mostra solo «Copia per Claude»."""
    return impostazioni.leggi() | {"nomi": impostazioni.PAESI, "ha_cv": (DATI / "cv" / "cv.json").exists(), "ha_modello": _ha_modello()}


def _ha_modello() -> bool:
    from . import modello
    if time.time() - _MODELLO.get("quando", 0) > 300:
        try:
            import httpx
            _MODELLO["si"] = httpx.get(f"{modello.URL}/api/tags", timeout=1.5).status_code == 200
        except Exception:  # noqa: BLE001
            _MODELLO["si"] = False
        _MODELLO["quando"] = time.time()
    return _MODELLO["si"]


_MODELLO: dict = {}


@app.post("/api/impostazioni/paese")
def cambia_paese(dati: dict):
    try:
        d = impostazioni.imposta_paese(str(dati.get("codice") or ""), bool(dati.get("acceso")))
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    nome = impostazioni.PAESI[str(dati.get("codice"))]
    return d | {"messaggio": f"{nome} {'acceso' if dati.get('acceso') else 'spento'}: "
                             + ("lo cerco e lo preparo di nuovo." if dati.get("acceso") else "non lo cerco, non lo preparo e non lo mostro più.")}


@app.get("/api/conosco")
def conosco_elenco():
    return {"competenze": c4.competenze_confermate()}


@app.post("/api/conosco")
def conosco(dati: dict):
    """Una competenza confermata dalla persona; poi, in sottofondo, CV e lettera delle candidature da decidere che la chiedevano."""
    esito = c4.conferma_competenza(str(dati.get("testo") or ""))
    if esito.get("ok") and esito.get("da_rifare"):
        avvio = _in_sottofondo(f"rifaccio {len(esito['da_rifare'])} candidature con la competenza nuova",
                               lambda: f"Rifatte {c4.rifai_candidature(esito['da_rifare'])} candidature.")
        esito["messaggio"] += " " + avvio["messaggio"]
    return esito


@app.post("/api/imparo")
def imparo(dati: dict):
    """Una competenza che la persona sta imparando; poi, in sottofondo, le candidature da decidere che la chiedevano."""
    esito = c4.segna_in_apprendimento(str(dati.get("testo") or ""))
    if esito.get("ok") and esito.get("da_rifare"):
        avvio = _in_sottofondo(f"rifaccio {len(esito['da_rifare'])} candidature", lambda: f"Rifatte {c4.rifai_candidature(esito['da_rifare'])} candidature.")
        esito["messaggio"] += " " + avvio["messaggio"]
    return esito


@app.post("/api/descrizione")
def descrizione(dati: dict):
    """La descrizione completa incollata dalla persona: CV e lettera rifatti con le parole chiave (in sottofondo: serve il modello)."""
    cartella, testo = str(dati.get("cartella") or ""), str(dati.get("testo") or "")
    if azioni.leggi(cartella) is None:
        raise HTTPException(404, "Candidatura non trovata")
    from . import descrizioni
    if len(descrizioni.pulisci(testo)) < descrizioni.MINIMO_INCOLLATA:
        raise HTTPException(400, "Il testo è troppo corto: incolla tutta la descrizione dell'annuncio.")
    return _in_sottofondo("rifaccio il CV con la descrizione completa", lambda: c4.usa_descrizione(cartella, testo)["messaggio"])


@app.post("/api/prepara_annuncio")
def prepara_annuncio(dati: dict):
    """Prepara CV e lettera per un annuncio scelto dall'elenco."""
    ident, con_lettera = str(dati.get("id") or ""), bool(dati.get("lettera"))
    return _in_sottofondo("preparo CV e lettera" if con_lettera else "preparo il CV",
                          lambda: f"Preparata: {len(c4.esegui(1, ident, lettera_modo='scrivi' if con_lettera else 'no'))} candidatura.")


@app.post("/api/lettera")
def scrivi_lettera(dati: dict):
    """La lettera di una candidatura, chiesta dalla persona: modello grande, qualche minuto, in sottofondo."""
    cartella = str(dati.get("cartella") or "")
    if azioni.leggi(cartella) is None:
        raise HTTPException(404, "Candidatura non trovata")
    return _in_sottofondo("scrivo la lettera con il modello grande", lambda: c4.scrivi_lettera(cartella)["messaggio"])


def _giro_senza_telegram() -> None:
    """Chi non usa il bot Telegram (01/12): la ricerca del mattino e il controllo lento degli annunci chiusi li fa la pagina.
    Con il bot configurato li fa già il servizio (candidature.servizio), quindi qui non parte nulla."""
    import os
    from datetime import date, datetime

    from . import scadenze
    from .rete import Cortese, client
    file_giro = DATI / "cache" / "giro_pagina.json"
    http, cortese, ultimo_controllo = client(20), Cortese(15.0), 0.0
    time.sleep(60)
    while True:
        try:
            if (os.environ.get("TELEGRAM_TOKEN_CANDIDATURE") or "").strip():
                return
            oggi, adesso = date.today().isoformat(), datetime.now()
            if _json(file_giro, {}).get("ultimo") != oggi and (adesso.hour, adesso.minute) >= (8, 30) and not LAVORO["in_corso"]:
                file_giro.parent.mkdir(parents=True, exist_ok=True)
                file_giro.write_text(json.dumps({"ultimo": oggi}), encoding="utf8")
                _in_sottofondo("cerco gli annunci nuovi (giro del mattino)", lambda: f"Ricerca finita: {len(c3.esegui()['annunci'])} annunci pertinenti.")
            if time.time() - ultimo_controllo >= 20 * 60 and not LAVORO["in_corso"]:
                ultimo_controllo = time.time()
                scadenze.giro_lento(http, c4.CARTELLA, DATI / "uscita" / "annunci.json", azioni.registro(), pausa=cortese.aspetta)
        except Exception as e:  # noqa: BLE001
            print("Giro della pagina non riuscito:", type(e).__name__, str(e)[:150])
        time.sleep(60)


def main() -> None:
    import uvicorn
    c3.carica_env()
    threading.Thread(target=_giro_senza_telegram, daemon=True, name="giro").start()
    uvicorn.run(app, host="127.0.0.1", port=8200, log_level="warning")


if __name__ == "__main__":
    main()
