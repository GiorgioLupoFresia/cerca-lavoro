"""Step C3 da riga di comando: aziende, dati pubblici, annunci ufficiali, zone, punteggio «posto dove crescere».

    python -m candidature.c3            (dalla cartella backend; la prima volta qualche minuto)
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from . import annunci as an
from . import jooble
from . import aziende as az
from . import profilo as pr
from .luoghi import Geocoder, zona_annuncio
from .rete import client

BACKEND = Path(__file__).resolve().parents[1]
DATI = BACKEND.parent / "dati"
CACHE = DATI / "cache"


def _memoria(nome: str) -> dict:
    f = CACHE / nome
    return json.loads(f.read_text(encoding="utf8")) if f.exists() else {}


def _salva(nome: str, d) -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / nome).write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf8")


def trova_piattaforma(http, azienda: dict) -> dict | None:
    """Su quale sistema di annunci pubblico è l'azienda (controllando che il nome corrisponda, per evitare omonimi)."""
    fisso = azienda.get("slug") or {}
    for fonte, slug in fisso.items():
        return {"fonte": fonte, "slug": slug, "verificato": True}
    slug_list = an.candidati_slug(azienda["nome"])
    for slug in slug_list:
        r = http.get(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings", params={"limit": 1})
        if r.status_code == 200 and (r.json().get("content") or []):
            nome = ((r.json()["content"][0].get("company") or {}).get("name"))
            if an.nome_corrisponde(azienda["nome"], [], "smartrecruiters", nome):
                return {"fonte": "smartrecruiters", "slug": slug, "verificato": True}
        r = http.get(f"https://boards-api.greenhouse.io/v1/boards/{slug}")
        if r.status_code == 200 and an.nome_corrisponde(azienda["nome"], [], "greenhouse", r.json().get("name")):
            return {"fonte": "greenhouse", "slug": slug, "verificato": True}
    esatto = slug_list[0]  # Lever e Ashby non dichiarano il nome: solo il nome completo, e da verificare
    for fonte, url in (("lever", f"https://api.lever.co/v0/postings/{esatto}?mode=json&limit=1"),
                       ("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{esatto}")):
        r = http.get(url)
        if r.status_code == 200 and r.json():
            return {"fonte": fonte, "slug": esatto, "verificato": False}
    return None


def carica_env() -> None:
    """Le chiavi dal file .env del progetto (mai su GitHub) nelle variabili d'ambiente."""
    f = BACKEND.parent / ".env"
    if f.exists():
        for r in f.read_text(encoding="utf-8-sig").splitlines():
            if "=" in r and not r.lstrip().startswith("#"):
                k, v = r.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def annunci_jooble(http, profilo: dict, geo, nomi_aziende: dict) -> list[dict]:
    """Annunci da Jooble per ogni ricerca del profilo nei paesi con la chiave: pertinenti, del livello giusto, nelle zone."""
    visti, out = set(), []
    memoria = jooble.pulisci(_memoria("jooble.json"))
    finite: set[str] = set()  # paesi la cui chiave ha finito le richieste del giorno
    for ric in pr.ricerche(profilo):
        if not jooble.chiave(ric["paese"]):
            continue
        k = jooble.chiave_ricerca(ric["paese"], ric["parole"], ric["luogo"], ric["raggio_km"] or 40)
        if ric["paese"] not in finite and jooble.da_rifare(memoria, k):
            try:
                pagine = 1 if ric["ruolo"].startswith("stage ") else 2  # le ricerche mirate per società: una pagina basta
                memoria[k] = {"quando": time.time(), "risultati": jooble.cerca(http, ric["paese"], ric["parole"], ric["luogo"], ric["raggio_km"] or 40, pagine)}
            except jooble.LimiteJooble:
                finite.add(ric["paese"])
                print(f"Jooble ({ric['paese'].upper()}): finite le richieste di oggi; uso gli annunci già visti negli ultimi 14 giorni.")
            except Exception as e:  # noqa: BLE001
                print("Jooble non letto:", ric["parole"], e)
        trovati = (memoria.get(k) or {}).get("risultati") or []  # anche quelli ricordati: non spariscono se oggi il limite scatta
        for x in trovati:
            x = dict(x)
            chiave_unica = (x["azienda"].lower(), x["titolo"].lower(), x["luogo"].lower())
            if chiave_unica in visti:
                continue
            visti.add(chiave_unica)
            pronto = prepara_esterno(x, profilo, geo, nomi_aziende)
            if pronto:
                out.append(pronto)
    _salva("jooble.json", memoria)
    return out


def prepara_esterno(x: dict, profilo: dict, geo, nomi_aziende: dict) -> dict | None:
    """Un annuncio di Jooble o di un avviso via email: pertinente, del livello giusto, nelle zone; None altrimenti."""
    if not an.pertinente(x):
        return None
    x["livello"] = pr.livello(x["titolo"], x.get("testo", ""))
    if x["livello"] == "troppo_alto":
        return None
    z = zona_annuncio(x, profilo["zone"], geo)
    if not z:
        return None
    x["zona"], x["avvertenze"] = z, an.avvertenze(x)
    if az.e_agenzia(x.get("azienda", "")):
        x["avvertenze"].append("annuncio di un'agenzia di selezione: l'azienda vera non è indicata")
    x["stipendio_annuo_eur"] = az.stipendio_annuo(x.get("stipendio_testo") or x.get("testo", ""))
    x["azienda_nota"] = nomi_aziende.get(az.norm_nome(x.get("azienda", "")))
    return x | {"testo": (x.get("testo") or "")[:8000], "testo_breve": (x.get("testo") or "")[:600]}


SCADUTI: dict = {}  # 01/12: annunci e candidature tolti perché l'annuncio è chiuso (per il messaggio del mattino)
LETTURA_EMAIL: dict = {}  # resoconto dell'ultima lettura della casella (per il messaggio del mattino)


def annunci_email(profilo: dict, geo, nomi_aziende: dict) -> list[dict]:
    """Annunci dagli avvisi arrivati nella casella (LinkedIn, Indeed, ...), in sola lettura. Senza password nel .env: nessuno."""
    from collections import Counter

    from . import avvisi_email as ae
    LETTURA_EMAIL.clear()
    indirizzo, password = os.environ.get("EMAIL_INDIRIZZO", "").strip(), os.environ.get("EMAIL_PASSWORD_APP", "").replace(" ", "")
    if not indirizzo or not password:
        LETTURA_EMAIL.update(configurata=False)
        return []
    try:
        trovati = ae.leggi_casella(indirizzo, password, giorni=30)
    except Exception as e:  # noqa: BLE001
        print("Avvisi via email non letti:", type(e).__name__, str(e)[:120])
        LETTURA_EMAIL.update(configurata=True, errore=f"{type(e).__name__}: {str(e)[:120]}")
        return []
    out = []
    for x in trovati:
        x.setdefault("paese", "")
        x.setdefault("remoto", "remote" in (x.get("luogo") or "").lower())
        p = prepara_esterno(x, profilo, geo, nomi_aziende)
        if p:
            out.append(p)
    LETTURA_EMAIL.update(configurata=True, letti=dict(Counter(x.get("fonte") for x in trovati)), tenuti=dict(Counter(x.get("fonte") for x in out)))
    return out


def testo_lettura_email(r: dict) -> str:
    """Il resoconto per Telegram: quanti annunci dagli avvisi via email (LinkedIn, Indeed…) e quanti adatti alle tue zone e al livello."""
    if not r or r.get("configurata") is False:
        return "📬 Avvisi via email: casella non collegata (EMAIL_INDIRIZZO e EMAIL_PASSWORD_APP nel file .env)."
    if r.get("errore"):
        return f"📬 Avvisi via email: casella non letta ({r['errore']})."
    letti, tenuti = r.get("letti") or {}, r.get("tenuti") or {}
    if not letti:
        return ("📬 Avvisi via email: nessun annuncio di LinkedIn o Indeed nelle email degli ultimi 30 giorni. "
                "Controlla che gli avvisi di LinkedIn arrivino per email (Impostazioni dell'avviso → «Email», ogni giorno).")
    nomi = {"linkedin": "LinkedIn", "indeed": "Indeed"}
    parti = [f"{nomi.get(f, f)} {n} (adatti {tenuti.get(f, 0)})" for f, n in sorted(letti.items(), key=lambda x: -x[1])]
    return "📬 Avvisi via email degli ultimi 30 giorni: " + ", ".join(parti) + ". «Adatti» = nelle tue zone e del tuo livello."


def valuta_nuove(http, annunci: list[dict], wd: dict, sponsor, profilo: dict, paesi_profilo: set[str]) -> list[dict]:
    """Le aziende trovate negli annunci ma non nell'elenco: dati pubblici (Wikidata) e lo stesso punteggio, agenzie escluse."""
    gruppi: dict[str, list[dict]] = {}
    nomi: dict[str, str] = {}
    for x in annunci:
        nome = (x.get("azienda") or "").strip()
        if not nome or x.get("azienda_nota") or az.e_agenzia(nome):
            continue
        k = az.norm_nome(nome)
        gruppi.setdefault(k, []).append(x)
        nomi.setdefault(k, nome)
    out = []
    for k, suoi in gruppi.items():
        nome = nomi[k]
        if nome not in wd or "errore" in wd[nome]:
            try:
                wd[nome] = az.arricchisci(http, {"nome": nome})
                _salva("wikidata.json", wd)
            except Exception as e:  # noqa: BLE001
                print("Wikidata non letto per", nome, e)
        dati = wd.get(nome) or {}
        zone = sorted({(x.get("zona") or {}).get("paese") or x.get("paese") for x in suoi} - {None, ""})
        a = {"nome": nome, "tipo": "da_annunci", "settore": "", "zone": zone, "nuova": True}
        is_sponsor = (az.e_sponsor(dati.get("nome_wikidata") or nome, sponsor) or az.e_sponsor(nome, sponsor)) if sponsor else None
        v = az.punteggio(a, dati, [x | {"pertinente": True} for x in suoi], profilo.get("priorita") or pr.PESI_PREDEFINITI, is_sponsor, paesi_profilo)
        v["annunci_nelle_tue_zone"] = len(suoi)
        out.append({"nome": nome, "tipo": "da_annunci", "settore": "", "zone": zone, "dati": dati, "piattaforma": None, "nuova": True, **v})
    return out


def togli_scaduti_e_chiudi(http):
    """Toglie gli annunci chiusi e porta a «scaduta» le candidature preparate il cui annuncio è chiuso (un controllo al secondo)."""
    from . import invio
    from . import scadenze
    from .rete import Cortese
    cortese, freno = Cortese(3.0), {}

    def fai(annunci: list[dict]) -> tuple[list[dict], int]:
        # prima le candidature preparate (contano di più), poi gli annunci: se Jooble blocca, ci si ferma lì fino a domani
        SCADUTI["candidature"] = scadenze.chiudi_candidature_scadute(http, DATI / "uscita" / "candidature",
                                                                     invio.Registro(DATI / "uscita" / "registro.json"),
                                                                     pausa=cortese.aspetta, freno=freno)
        return scadenze.togli_scaduti(http, annunci, pausa=cortese.aspetta, freno=freno)
    return fai


def testo_scaduti(r: dict) -> str | None:
    """Il messaggio per Telegram sugli annunci chiusi trovati oggi (None se nessuno)."""
    cand, n = r.get("candidature") or [], r.get("annunci") or 0
    if not cand and not n:
        return None
    righe = [f"⌛ Annunci chiusi tolti oggi: {n}."] if n else []
    if cand:
        righe.append("Candidature preparate ma con l'annuncio ormai chiuso (spostate in «Scadute»):\n" + "\n".join("• " + c for c in cand))
    return "\n".join(righe)


def elenco_aziende(profilo: dict) -> list[dict]:
    """Le aziende di cui leggere gli annunci sui loro siti: dati/aziende_base.json se la persona ne ha uno suo; altrimenti
    quello del programma (industria e consulenza), che si spegne con "usa_elenco_aziende": false nel profilo (01/12)."""
    propria = DATI / "aziende_base.json"
    if propria.exists():
        return json.loads(propria.read_text(encoding="utf-8-sig"))["aziende"]
    if profilo.get("usa_elenco_aziende", True) is False:
        return []
    return json.loads((BACKEND / "aziende_base.json").read_text(encoding="utf-8-sig"))["aziende"]


def esegui(aggiorna_piattaforme: bool = False) -> dict:
    carica_env()
    profilo = pr.carica(DATI / "profilo.json")
    from . import impostazioni
    attivi = impostazioni.paesi_attivi()
    profilo["zone"] = [z for z in profilo["zone"] if z["paese"] in attivi]  # i paesi spenti non si cercano
    paesi_profilo = {z["paese"] for z in profilo["zone"]}
    base = elenco_aziende(profilo)
    wd, piatt = _memoria("wikidata.json"), _memoria("piattaforme.json")
    http = client(30)
    geo = Geocoder(CACHE / "luoghi.json", http)
    try:
        sponsor = az.sponsor_uk(http)
    except Exception as e:  # noqa: BLE001
        print("Registro degli sponsor UK non letto:", e)
        sponsor = None
    risultati, tutti_annunci = [], []
    for a in base:
        if not set(a["zone"]) & paesi_profilo:
            continue
        if a["nome"] not in wd or "errore" in wd[a["nome"]]:
            try:
                wd[a["nome"]] = az.arricchisci(http, a)
                _salva("wikidata.json", wd)
            except Exception as e:  # noqa: BLE001  (l'errore non si salva: si riprova la volta dopo)
                print("Wikidata non letto per", a["nome"], e)
        if a["nome"] not in piatt or aggiorna_piattaforme:
            try:
                piatt[a["nome"]] = trova_piattaforma(http, a)
            except Exception as e:  # noqa: BLE001
                piatt[a["nome"]] = None
                print("Piattaforma non cercata per", a["nome"], e)
            _salva("piattaforme.json", piatt)
        annunci = []
        p = piatt.get(a["nome"])
        if p:
            try:
                annunci = an.leggi_piattaforma(http, p["fonte"], p["slug"], a["nome"]) or []
            except Exception as e:  # noqa: BLE001
                print("Annunci non letti per", a["nome"], e)
        for x in annunci:
            x["pertinente"] = an.pertinente(x)
            x["stipendio_annuo_eur"] = az.stipendio_annuo(x.get("testo", "")) if x["pertinente"] else None
        utili = []
        for x in (y for y in annunci if y["pertinente"]):
            x["livello"] = pr.livello(x["titolo"], x.get("testo", ""))
            x["avvertenze"] = an.avvertenze(x)
            if x["livello"] == "troppo_alto":
                continue
            z = zona_annuncio(x, profilo["zone"], geo)
            if z:
                x["zona"] = z
                utili.append(x | {"testo": (x.get("testo") or "")[:8000], "testo_breve": (x.get("testo") or "")[:600]})
        dati = wd.get(a["nome"]) or {}
        is_sponsor = (az.e_sponsor(dati.get("nome_wikidata") or a["nome"], sponsor) or az.e_sponsor(a["nome"], sponsor)) if sponsor else None
        v = az.punteggio(a, dati, [x for x in annunci if x["pertinente"]] + [x for x in annunci if not x["pertinente"] and "graduate" in x["titolo"].lower()],
                         profilo.get("priorita") or pr.PESI_PREDEFINITI, is_sponsor, paesi_profilo)
        v["annunci_nelle_tue_zone"] = len(utili)
        risultati.append({"nome": a["nome"], "tipo": a["tipo"], "settore": a["settore"], "zone": a["zone"], "dati": dati,
                          "piattaforma": p, **v})
        tutti_annunci += utili
    nomi = {az.norm_nome(r["nome"]): r["nome"] for r in risultati}
    da_jooble = annunci_jooble(http, profilo, geo, nomi)
    tutti_annunci += da_jooble
    da_email = annunci_email(profilo, geo, nomi)
    tutti_annunci += da_email
    esterni = da_jooble + da_email
    for r in risultati:  # gli annunci di Jooble e degli avvisi delle aziende dell'elenco contano per loro
        suoi = [x for x in esterni if x["azienda_nota"] == r["nome"]]
        r["annunci_nelle_tue_zone"] += len(suoi)
    risultati += valuta_nuove(http, esterni, wd, sponsor, profilo, paesi_profilo)
    risultati.sort(key=lambda r: (r["scartata"], -r["punteggio"]))
    tutti_annunci, SCADUTI["annunci"] = togli_scaduti_e_chiudi(http)(tutti_annunci)
    tutti_annunci.sort(key=lambda x: (x["livello"] != "adatto", x["azienda"]))
    uscita = DATI / "uscita"
    uscita.mkdir(exist_ok=True)
    (uscita / "aziende.json").write_text(json.dumps(risultati, ensure_ascii=False, indent=1), encoding="utf8")
    (uscita / "annunci.json").write_text(json.dumps(tutti_annunci, ensure_ascii=False, indent=1), encoding="utf8")
    return {"aziende": risultati, "annunci": tutti_annunci, "quando": time.strftime("%Y-%m-%d %H:%M")}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    r = esegui("--piattaforme" in sys.argv)
    for x in r["aziende"]:
        stato = "SCARTATA: " + "; ".join(x["motivi_scarto"]) if x["scartata"] else ""
        p = x["piattaforma"]["fonte"] if x["piattaforma"] else "-"
        print(f"{x['punteggio']:3d} ({x['completezza']:3d}% dati) {x['nome'][:28]:28s} {p:15s} annunci nelle zone {x['annunci_nelle_tue_zone']:3d} {stato}")
    print(len(r["annunci"]), "annunci pertinenti nelle tue zone:", {f: sum(1 for a in r["annunci"] if a["fonte"] == f) for f in {a["fonte"] for a in r["annunci"]}})
    nuove = [x for x in r["aziende"] if x.get("nuova")]
    print(len(nuove), "aziende nuove trovate negli annunci (agenzie escluse),", sum(1 for x in nuove if x["completezza"] >= 25), "con dati pubblici")
    agenzie = sum(1 for a in r["annunci"] if any("agenzia" in v for v in a.get("avvertenze") or []))
    print(agenzie, "annunci di agenzie di selezione (tenuti, con l'avvertenza)")
