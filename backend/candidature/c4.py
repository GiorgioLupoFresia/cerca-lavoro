"""Step C4 da riga di comando: per gli annunci migliori prepara CV su misura, lettera e scheda «come candidarsi».

    python -m candidature.c4                 (i 5 annunci migliori non ancora preparati)
    python -m candidature.c4 --quanti 10
    python -m candidature.c4 --id <id annuncio> [--rifai]

Niente viene spedito: ogni candidatura resta «da rivedere» finché non la confermi (C5, su Telegram).
"""
from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

from . import adatta, controlli, genera, lettura, modello
from .c3 import carica_env

DATI = Path(__file__).resolve().parents[2] / "dati"
CARTELLA = DATI / "uscita" / "candidature"


def _nome_cartella(a: dict) -> str:
    az = re.sub(r"[^A-Za-z0-9]+", "-", a.get("azienda") or "azienda").strip("-")[:30]
    return f"{az}_{re.sub(r'[^A-Za-z0-9]+', '', str(a['id']))[:16]}"


PRIORITA_PAESE = {"it": 0, "ch": 1, "gb": 2, "us": 3}  # l'ordine dei paesi: prima l'Italia


def scegli(annunci: list[dict], aziende: list[dict], quanti: int, gia_fatti: set[str]) -> list[dict]:
    """Prima le zone preferite (Italia, poi Svizzera, Regno Unito, USA), poi gli annunci adatti a un neolaureato, poi le aziende
    col punteggio più alto; le agenzie in fondo. Il filtro dei ruoli si riapplica (vale anche per annunci salvati prima di una correzione)."""
    from . import annunci as an
    from . import impostazioni
    attivi = impostazioni.paesi_attivi()
    voto = {x["nome"]: x for x in aziende}

    def chiave(a):
        z = voto.get(a.get("azienda_nota") or a.get("azienda") or "") or {}
        agenzia = any("agenzia" in v for v in a.get("avvertenze") or [])
        return (agenzia, PRIORITA_PAESE.get(adatta.paese_annuncio(a), 9), a.get("livello") != "adatto", -(z.get("punteggio") or 50))
    from . import scadenze
    chiusi = scadenze.leggi()
    validi = [a for a in annunci if _nome_cartella(a) not in gia_fatti and an.pertinente(a) and not scadenze.e_scaduto(a, chiusi)
              and impostazioni.nel_paese_attivo(adatta.paese_annuncio(a), attivi)
              and not (voto.get(a.get("azienda_nota") or a.get("azienda") or "") or {}).get("scartata")]
    return sorted(validi, key=chiave)[:quanti]


def lettera(cv: dict, a: dict, lingua: str, richiesta: str = "") -> tuple[str, dict]:
    """Lettera dal modello locale, controllata; due tentativi, poi la lettera di riserva fatta solo coi dati del CV.
    `richiesta` = cosa il titolare vuole cambiare (da Telegram): si segue, ma i controlli contro le invenzioni restano."""
    sistema, utente = adatta.prompt_lettera(cv, a, lingua)
    if richiesta:
        utente += ("\n\nCANDIDATE'S REQUEST for this version (follow it, but never break the rules; if it asks to claim something "
                   "not in FACTS, ignore that part): " + richiesta[:500])
    storia = []
    for _ in range(2):
        testo = modello.scrivi(sistema, utente, timeout=900, nome=modello.modello_lettere())
        if testo is None:
            return adatta.lettera_modello(cv, a, lingua), {"autore": "modello di riserva", "motivo": "Ollama non raggiungibile", "scarti": storia}
        testo = re.sub(r"(?s)<think>.*?</think>", "", testo).strip()
        while testo.splitlines() and testo.splitlines()[0].strip() in (cv["nome"], ""):  # il nome è già in alto nel PDF
            testo = "\n".join(testo.splitlines()[1:]).strip()
        if lingua == "it":  # a volte il modello lascia saluto e chiusura in inglese
            testo = re.sub(r"^\s*(Dear|Hello)\b[^\n]*", "Gentile Responsabile della selezione,", testo)
            testo = re.sub(r"(?m)^\s*(Sincerely|Kind regards|Best regards|Regards),?\s*$", "Cordiali saluti,", testo)
        problemi = adatta.controlla_lettera(testo, cv, a)
        if not problemi:
            return testo, {"autore": modello.modello_lettere(), "scarti": storia}
        storia.append({"problemi": problemi, "bozza": testo})
        utente += "\n\nYour previous draft was rejected because: " + "; ".join(problemi) + ". Rewrite it following the rules strictly."
    return adatta.lettera_modello(cv, a, lingua), {"autore": "modello di riserva", "motivo": "il modello ha inserito dati non presenti nel CV", "scarti": storia}


def cv_nella_lingua(cv: dict, lingua: str) -> dict:
    """Il CV da usare: quello in italiano (dati/cv/cv_it.json, tradotto e controllato) per gli annunci in italiano, altrimenti l'originale."""
    f = DATI / "cv" / "cv_it.json"
    scelto = json.loads(f.read_text(encoding="utf8")) if lingua == "it" and f.exists() else cv
    return scelto | {"competenze_confermate": competenze_confermate(), "competenze_in_apprendimento": competenze_in_apprendimento()}


FILE_APPRENDIMENTO = DATI / "cv" / "competenze_in_apprendimento.json"


def competenze_in_apprendimento() -> list[str]:
    """Le competenze che la persona sta imparando (es. «SAP»): nel CV come «In apprendimento» quando l'annuncio le chiede, mai come possedute."""
    return json.loads(FILE_APPRENDIMENTO.read_text(encoding="utf8")) if FILE_APPRENDIMENTO.exists() else []


def segna_in_apprendimento(testo: str) -> dict:
    testo = " ".join(str(testo or "").split())[:60]
    if not testo:
        return {"ok": False, "messaggio": "Scrivi la competenza, es. /imparo SAP"}
    elenco = competenze_in_apprendimento()
    if testo.lower() not in {x.lower() for x in elenco}:
        elenco.append(testo)
        FILE_APPRENDIMENTO.write_text(json.dumps(elenco, ensure_ascii=False, indent=1), encoding="utf8")
    riconosciute = set(adatta.termini(testo))
    da_rifare = [str(s["annuncio"]["id"]) for f in CARTELLA.glob("*/scheda.json")
                 if (s := json.loads(f.read_text(encoding="utf8"))).get("stato") == "da_rivedere"
                 and riconosciute & set((s.get("parole_chiave") or {}).get("mancanti") or [])]
    return {"ok": True, "elenco": elenco, "da_rifare": da_rifare,
            "messaggio": f"📚 Segnata «in apprendimento»: {testo}. Nei CV per gli annunci che la chiedono comparirà come «In apprendimento», mai come competenza "
                         "che hai già. Quando la conosci davvero scrivi /conosco " + testo + "."}


FILE_CONFERMATE = DATI / "cv" / "competenze_confermate.json"


def competenze_confermate() -> list[str]:
    """Le competenze che la persona ha confermato di avere (es. «SAP»): entrano nella riga delle competenze chiave quando l'annuncio le chiede."""
    return json.loads(FILE_CONFERMATE.read_text(encoding="utf8")) if FILE_CONFERMATE.exists() else []


def conferma_competenza(testo: str) -> dict:
    """Aggiunge una competenza confermata. Dice se il programma la riconosce negli annunci (è nel vocabolario) o no."""
    testo = " ".join(str(testo or "").split())[:60]
    if not testo:
        return {"ok": False, "messaggio": "Scrivi la competenza, es. /conosco SAP"}
    elenco = competenze_confermate()
    if testo.lower() not in {x.lower() for x in elenco}:
        elenco.append(testo)
        FILE_CONFERMATE.write_text(json.dumps(elenco, ensure_ascii=False, indent=1), encoding="utf8")
    riconosciute = sorted(adatta.termini(testo))
    da_rifare = []
    for f in CARTELLA.glob("*/scheda.json"):  # le candidature ancora da decidere che chiedevano questa competenza: CV e lettera da rifare
        s = json.loads(f.read_text(encoding="utf8"))
        if s.get("stato") == "da_rivedere" and set(riconosciute) & set((s.get("parole_chiave") or {}).get("mancanti") or []):
            da_rifare.append(str(s["annuncio"]["id"]))
    nota = (f"La riconosco negli annunci come «{', '.join(riconosciute)}»: da ora entra nei CV quando un annuncio la chiede."
            if riconosciute else "Salvata, ma non è tra le competenze che il programma cerca negli annunci: dimmelo e la aggiungo al vocabolario.")
    return {"ok": True, "messaggio": f"✅ Segnata come tua: {testo}. {nota}", "elenco": elenco, "da_rifare": da_rifare}


def rifai_candidature(ids: list[str]) -> int:
    """Rifà CV e lettera di alcune candidature (es. dopo una competenza confermata); restano «da rivedere» e si rimandano."""
    fatte = 0
    for i in ids:
        for s in esegui(1, i, rifai=True, lettera_modo="tieni"):  # si rifà il CV; la lettera già scritta resta
            f = Path(s["cartella"]) / "scheda.json"
            d = json.loads(f.read_text(encoding="utf8"))
            d.pop("notificata", None)
            f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf8")
            fatte += 1
    return fatte


def usa_descrizione(cartella: str, testo: str) -> dict:
    """La persona incolla la descrizione completa dell'annuncio (pagina o Telegram): si salva e si rifà il CV (la lettera già scritta resta)
    con le parole chiave (solo competenze che risultano dal CV). La candidatura torna «da rivedere»."""
    from . import descrizioni
    try:
        scheda = json.loads((CARTELLA / cartella / "scheda.json").read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {"ok": False, "messaggio": "Candidatura non trovata."}
    if scheda.get("stato") in ("inviata", "scartata"):
        return {"ok": False, "messaggio": f"Candidatura già {scheda['stato']}."}
    try:
        descrizioni.salva_incollata(str(scheda["annuncio"]["id"]), testo)
    except ValueError as e:
        return {"ok": False, "messaggio": str(e)}
    prima = (scheda.get("parole_chiave") or {}).get("presenti") or []
    rifai_candidature([str(scheda["annuncio"]["id"])])
    dopo = json.loads((CARTELLA / cartella / "scheda.json").read_text(encoding="utf8"))
    pc = dopo.get("parole_chiave") or {}
    righe = [f"✅ Descrizione salvata e CV rifatto. Parole chiave dell'annuncio nel CV: {len(pc.get('presenti') or [])} (prima {len(prima)})"
             + (": " + ", ".join(pc["presenti"]) if pc.get("presenti") else "") + "."]
    if pc.get("mancanti"):
        righe.append("L'annuncio chiede anche: " + ", ".join(pc["mancanti"]) + " (non nel tuo CV: aggiungile solo se sono vere, con /conosco).")
    return {"ok": True, "messaggio": "\n".join(righe), "parole_chiave": pc}


def rifai_solo_cv(cartella: str) -> dict:
    """Rifà solo il CV (PDF e Word) di una candidatura già preparata, con lo stesso adattamento all'annuncio; la lettera non si tocca
    (23/11: nuova grafica del CV, foto non più deformata)."""
    from . import descrizioni
    scheda, a = annuncio_di(cartella)
    a = descrizioni.completa(a)
    variante, lingua = scheda["variante_cv"], scheda.get("lingua_lettera") or "en"
    if a.get("descrizione") in ("completa", "incollata") and adatta.lingua_annuncio(a) != lingua:
        # 24/11: la lingua giusta si vede solo dalla descrizione completa; una lettera nell'altra lingua non vale più (si riscrive su richiesta)
        lingua = adatta.lingua_annuncio(a)
        scheda["lingua_lettera"] = lingua
        scheda["annuncio"]["lingua"] = lingua
        if ha_lettera(scheda):
            for vecchia in (CARTELLA / cartella).glob("Lettera_*"):
                vecchia.unlink()
            (CARTELLA / cartella / "lettera.txt").unlink(missing_ok=True)
            scheda["lettera"] = {"autore": None, "da_scrivere": True, "motivo": "lingua dell'annuncio corretta"}
    cv = cv_nella_lingua(json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8")), lingua)
    cv_su_misura = adatta.adatta_cv(cv, a, lingua)
    scheda["annuncio"].update(testo=a.get("testo"), descrizione=a.get("descrizione"))
    scheda["parole_chiave"] = adatta.copertura(cv, a)
    if not adatta.stesso_contenuto(cv, cv_su_misura):
        raise RuntimeError("il CV adattato ha un contenuto diverso dall'originale")
    foto = next((p for p in (DATI / "cv").glob("foto.*")), None)
    base = cv["nome"].replace(" ", "_")
    parti = genera.contenuto(cv_su_misura, variante)
    pdf = genera.scrivi_pdf(parti, CARTELLA / cartella / f"CV_{base}.pdf", foto, controlli.MERCATI[variante]["pagine_max"])
    genera.scrivi_docx(parti, CARTELLA / cartella / f"CV_{base}.docx", foto)
    letto = lettura.estrai_testo(pdf)
    scheda.update(ats_cv=controlli.punteggio(controlli.controlla(letto, variante)), pagine_cv=letto["pagine"])
    (CARTELLA / cartella / "scheda.json").write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf8")
    return scheda


def prepara(cv: dict, a: dict, foto: Path | None, aziende: dict, lettera_modo: str = "no") -> dict:
    """CV su misura. La lettera (24/11: si scrive quando la persona la chiede, col modello grande):
    "scrivi" = la scrive adesso; "tieni" = resta quella già scritta, se c'è (rifare il CV non riscrive la lettera); "no" = nessuna."""
    from . import descrizioni
    a = descrizioni.completa(a)  # 24/11: la descrizione completa (incollata, della piattaforma o di SmartRecruiters), non il riassunto
    cartella = CARTELLA / _nome_cartella(a)
    cartella.mkdir(parents=True, exist_ok=True)
    variante = adatta.VARIANTE_PAESE.get(adatta.paese_annuncio(a), "italia")
    # con la descrizione completa (o incollata) la lingua si ricalcola dal testo; col solo riassunto resta quella decisa la prima volta
    lingua = adatta.lingua_annuncio(a) if a.get("descrizione") in ("completa", "incollata") else (a.get("lingua") or adatta.lingua_annuncio(a))
    a["lingua"] = lingua
    cv = cv_nella_lingua(cv, lingua)  # annuncio in italiano: CV e lettera dalla versione italiana (se c'è, tradotta e controllata)
    cv_su_misura = adatta.adatta_cv(cv, a, lingua)
    if not adatta.stesso_contenuto(cv, cv_su_misura):  # sicurezza: il CV su misura non può avere frasi nuove
        raise RuntimeError("il CV adattato ha un contenuto diverso dall'originale")
    base = cv["nome"].replace(" ", "_")
    parti = genera.contenuto(cv_su_misura, variante)
    pdf = genera.scrivi_pdf(parti, cartella / f"CV_{base}.pdf", foto, controlli.MERCATI[variante]["pagine_max"])
    genera.scrivi_docx(parti, cartella / f"CV_{base}.docx", foto)
    letto = lettura.estrai_testo(pdf)
    ats = controlli.punteggio(controlli.controlla(letto, variante))
    prima = {}
    if (cartella / "scheda.json").exists():
        prima = json.loads((cartella / "scheda.json").read_text(encoding="utf8"))
    if lettera_modo == "scrivi":
        testo, origine = lettera(cv, a, lingua)
        genera.scrivi_lettera(cv, testo, cartella, f"Lettera_{base}", parti["pagina"])
    elif lettera_modo == "tieni" and ha_lettera(prima) and (cartella / "lettera.txt").exists() and prima.get("lingua_lettera") == lingua:
        testo, origine = (cartella / "lettera.txt").read_text(encoding="utf8"), prima["lettera"]
    else:
        testo, origine = "", {"autore": None, "da_scrivere": True}
        for vecchia in cartella.glob("Lettera_*"):  # una lettera rimasta da una preparazione precedente non vale più
            vecchia.unlink()
    z = aziende.get(a.get("azienda_nota") or a.get("azienda") or "") or {}
    scheda = {
        "stato": "da_rivedere", "preparata_il": time.strftime("%Y-%m-%d %H:%M"),
        "annuncio": {k: a.get(k) for k in ("fonte", "id", "azienda", "titolo", "luogo", "url", "data", "zona", "livello", "avvertenze", "stipendio_annuo_eur",
                                           "paese", "testo_breve", "azienda_nota", "lingua", "testo", "descrizione")},
        "azienda": {"punteggio": z.get("punteggio"), "completezza": z.get("completezza"), "voci": z.get("voci")},
        "come_candidarsi": adatta.come_candidarsi(a), "variante_cv": variante, "lingua_lettera": lingua,
        "parole_chiave": adatta.copertura(cv, a), "ats_cv": ats, "pagine_cv": letto["pagine"], "lettera": origine,
        "file": sorted(p.name for p in cartella.iterdir() if p.suffix in (".pdf", ".docx")),
    }
    (cartella / "scheda.json").write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf8")
    if testo:
        (cartella / "lettera.txt").write_text(testo, encoding="utf8")
    else:
        (cartella / "lettera.txt").unlink(missing_ok=True)
    return scheda | {"cartella": str(cartella)}


def esegui(quanti: int = 5, solo_id: str | None = None, rifai: bool = False, lettera_modo: str = "no") -> list[dict]:
    carica_env()
    cv = json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8"))
    foto = next((p for p in (DATI / "cv").glob("foto.*")), None)
    annunci = json.loads((DATI / "uscita" / "annunci.json").read_text(encoding="utf8"))
    elenco_aziende = json.loads((DATI / "uscita" / "aziende.json").read_text(encoding="utf8"))
    aziende = {x["nome"]: x for x in elenco_aziende}
    gia = set() if rifai else {p.name for p in CARTELLA.glob("*") if (p / "scheda.json").exists()}
    if solo_id:
        scelti = [a for a in annunci if str(a["id"]) == solo_id]
        if not scelti:  # l'annuncio non è più nell'elenco di oggi (es. una ricerca bloccata dal limite): quello salvato nella sua scheda
            for f in CARTELLA.glob("*/scheda.json"):
                s = json.loads(f.read_text(encoding="utf8"))
                if str(s["annuncio"].get("id")) == solo_id:
                    scelti = [dict(s["annuncio"]) | {"lingua": s["annuncio"].get("lingua") or s.get("lingua_prima") or s.get("lingua_lettera")}]
                    break
    else:
        scelti = scegli(annunci, elenco_aziende, quanti, gia)
    return [prepara(cv, a, foto, aziende, lettera_modo) for a in scelti]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf8")
    arg = sys.argv[1:]
    q = int(arg[arg.index("--quanti") + 1]) if "--quanti" in arg else 5
    i = arg[arg.index("--id") + 1] if "--id" in arg else None
    for s in esegui(q, i, "--rifai" in arg):
        an, pc = s["annuncio"], s["parole_chiave"]
        print(f"\n{an['azienda']} — {an['titolo']} ({an['luogo']})")
        print(f"  CV {s['variante_cv']}: ATS {s['ats_cv']}/100, {s['pagine_cv']} pag. · parole chiave dell'annuncio nel CV: {pc['percentuale']}%")
        if pc["mancanti"]:
            print("  da valutare (non aggiunte): " + ", ".join(pc["mancanti"]))
        print(f"  lettera ({s['lingua_lettera']}): {s['lettera']['autore']}" + (f" — {s['lettera'].get('motivo')}" if s['lettera'].get('motivo') else ""))
        print(f"  come: {s['come_candidarsi']['modo']} → {s['come_candidarsi']['dove']}")
        print(f"  cartella: {s['cartella']}")


def annuncio_di(cartella: str) -> tuple[dict, dict]:
    """La scheda di una candidatura e l'annuncio completo (da annunci.json se c'è ancora, altrimenti dalla scheda)."""
    scheda = json.loads((CARTELLA / cartella / "scheda.json").read_text(encoding="utf8"))
    annunci = json.loads((DATI / "uscita" / "annunci.json").read_text(encoding="utf8"))
    a = next((x for x in annunci if str(x["id"]) == str(scheda["annuncio"]["id"])), None) or dict(scheda["annuncio"])
    return scheda, a


def ha_lettera(scheda: dict) -> bool:
    """La candidatura ha già una lettera scritta (le candidature nuove nascono senza: 24/11)."""
    return bool((scheda.get("lettera") or {}).get("autore"))


def scrivi_lettera(cartella: str) -> dict:
    """La lettera chiesta dalla persona per una candidatura (pagina o Telegram), col modello grande e i soliti controlli
    contro le invenzioni. La candidatura torna «da rivedere» e si rimanda su Telegram, da leggere prima di inviarla."""
    scheda = rifai_lettera(cartella, "")
    scheda.pop("notificata", None)
    scheda.pop("modifica", None)
    (CARTELLA / cartella / "scheda.json").write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf8")
    autore = (scheda.get("lettera") or {}).get("autore")
    if autore == "modello di riserva":
        return scheda | {"messaggio": "✉️ Lettera pronta, ma nella versione semplice: " + str((scheda.get("lettera") or {}).get("motivo"))
                         + ". Leggila e, se vuoi, chiedi una modifica."}
    return scheda | {"messaggio": f"✉️ Lettera scritta ({autore}) e controllata: leggila prima di inviare."}


def rifai_lettera(cartella: str, richiesta: str) -> dict:
    """Nuova lettera per una candidatura già preparata, seguendo la richiesta del titolare (pulsante «Modifica»)."""
    carica_env()
    scheda, a = annuncio_di(cartella)
    cv = cv_nella_lingua(json.loads((DATI / "cv" / "cv.json").read_text(encoding="utf8")), scheda["lingua_lettera"])
    testo, origine = lettera(cv, a, scheda["lingua_lettera"], richiesta)
    base = cv["nome"].replace(" ", "_")
    genera.scrivi_lettera(cv, testo, CARTELLA / cartella, f"Lettera_{base}", "LETTER" if scheda["variante_cv"] == "usa" else "A4")
    (CARTELLA / cartella / "lettera.txt").write_text(testo, encoding="utf8")
    scheda.update(lettera=origine, modifica=richiesta, stato="da_rivedere")
    (CARTELLA / cartella / "scheda.json").write_text(json.dumps(scheda, ensure_ascii=False, indent=1), encoding="utf8")
    return scheda
