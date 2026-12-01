"""Annunci dagli avvisi via email (C3): LinkedIn, Indeed, Glassdoor, InfoJobs mandano gli annunci nuovi alla casella del
titolare; il programma li legge da lì (le email sono sue: nessuna lettura dei siti). Gmail: IMAP con «password per le app».

La lettura dei messaggi (`annunci_da_email`) è pura e testata; il collegamento IMAP è in `leggi_casella`.
"""
from __future__ import annotations

import email
import email.policy
import html
import imaplib
import re
from datetime import date, timedelta

MITTENTI = {
    "linkedin": ["jobalerts-noreply@linkedin.com", "jobs-noreply@linkedin.com"],
    "indeed": ["alert@indeed.com", "donotreply@match.indeed.com", "alert@it.indeed.com"],
    "glassdoor": ["noreply@glassdoor.com"],
    "infojobs": ["noreply@infojobs.it"],
}

LINK_ANNUNCIO = {
    "linkedin": re.compile(r"https?://(?:www\.)?linkedin\.com/(?:comm/)?jobs/view/(\d+)"),
    "indeed": re.compile(r"https?://[a-z.]*indeed\.com/(?:rc/clk|viewjob|pagead/clk)[^\s\"'<>]*?jk=([0-9a-f]+)"),
    "glassdoor": re.compile(r"https?://(?:www\.)?glassdoor\.[a-z.]+/[^\s\"'<>]*?(?:jobListingId|jl)=(\d+)"),
    "infojobs": re.compile(r"https?://(?:www\.)?infojobs\.it/[^\s\"'<>]*?of-i([0-9a-f]+)"),
}


def _testo(html_: str) -> str:
    t = re.sub(r"(?is)<(script|style).*?</\1>", " ", html_)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|td|li|h\d|table)>", "\n", t)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(r for r in (re.sub(r"[ \t\xa0]+", " ", x).strip() for x in t.splitlines()) if r)


# righe di contorno tra titolo/azienda/luogo e il link (25/11: le email di LinkedIn in italiano le hanno, e finivano come luogo)
CONTORNO = re.compile(r"(?i)^(\d+\s+(ex dipendent\w*|ex student\w*|collegament\w*|alumni|connections?|former employees?)|questa azienda sta assumendo|"
                      r"candidati con curriculum|candidatura semplice|easy apply|actively recruiting|promoted|promosso|in evidenza|"
                      r"visualizza|view job|apply|candidati\b|nuovo\b|new\b|---)")


def _pulisci_frammento(html_: str) -> str:
    """Un pezzo di HTML tagliato a metà: via il tag iniziale e quello finale rimasti aperti (finivano nel testo come «<td class=…»)."""
    chiude, apre = html_.find(">"), html_.find("<")
    if chiude != -1 and (apre == -1 or chiude < apre):
        html_ = html_[chiude + 1:]
    ultimo = html_.rfind("<")
    return html_[:ultimo] if ultimo > html_.rfind(">") else html_


def _azienda_luogo(azienda: str, luogo: str) -> tuple[str, str]:
    """«Microsoft · Milano (In sede)» → azienda «Microsoft», luogo «Milano»."""
    if " · " in azienda and (not luogo or "<" in luogo or "·" in luogo):
        azienda, _, luogo = azienda.partition(" · ")
    luogo = re.sub(r"\s*\((in sede|ibrido|da remoto|on-site|hybrid|remote)\)\s*$", "", luogo.split(" · ")[0], flags=re.I)
    return azienda.strip(), ("" if "<" in luogo else luogo.strip())


def fonte_da_mittente(mittente: str) -> str | None:
    m = (mittente or "").lower()
    return next((f for f, ind in MITTENTI.items() if any(i in m for i in ind)), None)


def annunci_da_email(fonte: str, corpo_html: str, corpo_testo: str = "") -> list[dict]:
    """Gli annunci di un'email d'avviso: per ogni link a un annuncio, il titolo (testo del link) e le righe sotto
    (azienda, luogo). Se il titolo non c'è nel link, si prendono le righe prima del link nel testo semplice."""
    regola = LINK_ANNUNCIO[fonte]
    visti: dict[str, dict] = {}
    for m in re.finditer(r"(?is)<a\b[^>]*href=[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", corpo_html or ""):
        trovato = regola.search(html.unescape(m.group(1)))
        if not trovato:
            continue
        ident = trovato.group(1)
        titolo = _testo(m.group(2)).replace("\n", " ").strip()
        if ident in visti and visti[ident]["titolo"]:
            continue
        dopo = _testo(_pulisci_frammento((corpo_html or "")[m.end(): m.end() + 1500])).splitlines()
        righe = [r for r in dopo if not CONTORNO.search(r) and "<" not in r][:3]
        azienda, luogo = _azienda_luogo(righe[0] if righe else "", righe[1] if len(righe) > 1 else "")
        visti[ident] = {"fonte": fonte, "id": ident, "titolo": titolo, "azienda": azienda, "luogo": luogo,
                        "url": _url(fonte, ident, m.group(1))}
    if corpo_testo:
        righe = [r.strip() for r in corpo_testo.splitlines()]
        for i, r in enumerate(righe):
            trovato = regola.search(r)
            if not trovato:
                continue
            # il testo semplice è il più affidabile (titolo, azienda, luogo su tre righe): vince sull'HTML (25/11)
            prima, j = [], i - 1  # all'indietro fino al link o al separatore precedente: le righe vuote non contano
            while j >= 0 and len(prima) < 3 and i - j <= 25:
                x = righe[j]
                if "http" in x or x.startswith("---"):
                    break
                if x and not CONTORNO.search(x):
                    prima.insert(0, x)
                j -= 1
            if len(prima) == 3 or (len(prima) == 2 and not (visti.get(trovato.group(1)) or {}).get("titolo")):
                visti[trovato.group(1)] = {"fonte": fonte, "id": trovato.group(1), "titolo": prima[0], "azienda": prima[1] if len(prima) > 1 else "",
                                           "luogo": prima[2] if len(prima) > 2 else "", "url": _url(fonte, trovato.group(1), trovato.group(0))}
    return [v for v in visti.values() if v["titolo"] and len(v["titolo"]) < 150]


def _url(fonte: str, ident: str, originale: str) -> str:
    """Link pulito, senza i parametri di tracciamento."""
    if fonte == "linkedin":
        return f"https://www.linkedin.com/jobs/view/{ident}/"
    if fonte == "indeed":
        return f"https://www.indeed.com/viewjob?jk={ident}"
    return html.unescape(originale)


def leggi_casella(indirizzo: str, password_app: str, giorni: int = 14, server: str = "imap.gmail.com") -> list[dict]:
    """Legge (solo lettura, senza segnare come lette) le email d'avviso degli ultimi giorni."""
    out: list[dict] = []
    dal = (date.today() - timedelta(days=giorni)).strftime("%d-%b-%Y")
    with imaplib.IMAP4_SSL(server) as imap:
        imap.login(indirizzo, password_app)
        imap.select("INBOX", readonly=True)
        for fonte, mittenti in MITTENTI.items():
            for mitt in mittenti:
                _, dati = imap.search(None, "SINCE", dal, "FROM", f'"{mitt}"')
                for num in (dati[0] or b"").split():
                    _, parti = imap.fetch(num, "(BODY.PEEK[])")
                    msg = email.message_from_bytes(parti[0][1], policy=email.policy.default)
                    h = msg.get_body(("html",))
                    t = msg.get_body(("plain",))
                    for a in annunci_da_email(fonte, h.get_content() if h else "", t.get_content() if t else ""):
                        out.append(a | {"ricevuto": str(msg.get("Date", ""))})
    unici = {(a["fonte"], a["id"]): a for a in out}
    return list(unici.values())
