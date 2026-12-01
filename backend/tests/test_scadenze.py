"""Annunci scaduti (01/12): come si riconoscono, memoria dei controlli, candidature spostate in «Scadute»."""
import json

from candidature import scadenze as sc


class Risposta:
    def __init__(self, stato, url):
        self.status_code, self.url = stato, url


class Http:
    def __init__(self, risposte):
        self.risposte, self.chiamate = risposte, []

    def get(self, url, follow_redirects=True):
        self.chiamate.append(url)
        return self.risposte[url]


J_CHIUSO = {"fonte": "jooble", "id": "1", "url": "https://it.jooble.org/away/1"}
J_APERTO = {"fonte": "jooble", "id": "2", "url": "https://it.jooble.org/away/2"}
J_BLOCCATO = {"fonte": "jooble", "id": "3", "url": "https://jooble.org/desc/3"}
LINKEDIN = {"fonte": "linkedin", "id": "9", "url": "https://www.linkedin.com/jobs/view/9/"}
HTTP = {J_CHIUSO["url"]: Risposta(200, "https://it.jooble.org/SearchResult?ukw=x"), J_APERTO["url"]: Risposta(200, J_APERTO["url"]),
        J_BLOCCATO["url"]: Risposta(403, J_BLOCCATO["url"])}


def test_esiti():
    m = {}
    http = Http(HTTP)
    assert sc.controlla(http, J_CHIUSO, {}, m) == "scaduto"
    assert sc.controlla(http, J_APERTO, {}, m) == "sconosciuto"  # la pagina di passaggio di Jooble non dice che è aperto (PwC)
    assert sc.controlla(http, J_BLOCCATO, {}, m) == "sconosciuto"  # bloccato: resta
    assert sc.controlla(http, LINKEDIN, {}, m) == "sconosciuto"
    assert all("linkedin" not in u for u in http.chiamate)  # LinkedIn mai interrogato
    assert sc.esito_api(404) == "scaduto" and sc.esito_api(200) == "aperto" and sc.esito_api(500) == "sconosciuto"


def test_memoria_non_richiede_di_nuovo():
    m = {}
    http = Http(HTTP)
    sc.controlla(http, J_CHIUSO, {}, m, adesso=1000)
    sc.controlla(http, J_APERTO, {}, m, adesso=1000)
    sc.controlla(http, J_CHIUSO, {}, m, adesso=1000 + 10 * 86400)  # scaduto resta scaduto
    sc.controlla(http, J_APERTO, {}, m, adesso=1000 + 3600)        # aperto: ricontrollato solo dopo 20 ore
    assert len(http.chiamate) == 2
    sc.controlla(http, J_APERTO, {}, m, adesso=1000 + 21 * 3600)
    assert len(http.chiamate) == 3


def test_indirizzi_delle_piattaforme():
    sr = {"fonte": "smartrecruiters", "id": "744", "url": "https://jobs.smartrecruiters.com/BoschGroup/744"}
    assert sc.indirizzo_controllo(sr, {}) == "https://api.smartrecruiters.com/v1/companies/BoschGroup/postings/744"
    gh = {"fonte": "greenhouse", "id": "5", "azienda": "Acme"}
    assert sc.indirizzo_controllo(gh, {"Acme": {"fonte": "greenhouse", "slug": "acme"}}) == "https://boards-api.greenhouse.io/v1/boards/acme/jobs/5"
    assert sc.indirizzo_controllo(gh, {}) is None


def test_candidature_scadute(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "FILE", tmp_path / "scadenze.json")
    for nome, a, stato in (("chiusa", J_CHIUSO, "da_rivedere"), ("aperta", J_APERTO, "da_rivedere"), ("inviata", J_CHIUSO | {"id": "4"}, "inviata")):
        (tmp_path / nome).mkdir()
        (tmp_path / nome / "scheda.json").write_text(json.dumps({"stato": stato, "annuncio": a | {"azienda": "X", "titolo": nome}}), encoding="utf8")
    chiuse = sc.chiudi_candidature_scadute(Http(HTTP), tmp_path)
    assert chiuse == ["X – chiusa"]
    assert json.loads((tmp_path / "chiusa" / "scheda.json").read_text(encoding="utf8"))["stato"] == "scaduta"
    assert json.loads((tmp_path / "inviata" / "scheda.json").read_text(encoding="utf8"))["stato"] == "inviata"  # già inviata: non si tocca
    aperti, tolti = sc.togli_scaduti(Http(HTTP), [J_CHIUSO, J_APERTO, LINKEDIN])
    assert tolti == 1 and [a["id"] for a in aperti] == ["2", "9"]
    sc.segna_scaduto(LINKEDIN)
    assert sc.e_scaduto(LINKEDIN)


def test_freno_quando_jooble_blocca():
    freno, http = {}, Http(HTTP)
    assert sc.controlla(http, J_BLOCCATO, {}, {}, freno=freno) == "sconosciuto" and freno["jooble"]
    assert sc.controlla(http, J_CHIUSO, {}, {}, freno=freno) == "sconosciuto"
    assert len(http.chiamate) == 1  # dopo il blocco Jooble non si interroga più


def test_blocco_ricordato_e_giro_lento(tmp_path, monkeypatch):
    monkeypatch.setattr(sc, "FILE", tmp_path / "scadenze.json")
    monkeypatch.setattr(sc, "_piattaforme", lambda: {})
    cart = tmp_path / "cand"
    (cart / "c1").mkdir(parents=True)
    (cart / "c1" / "scheda.json").write_text(json.dumps({"stato": "da_rivedere", "annuncio": J_CHIUSO | {"azienda": "X", "titolo": "t"}}), encoding="utf8")
    elenco = tmp_path / "annunci.json"
    elenco.write_text(json.dumps([J_APERTO, J_BLOCCATO, J_CHIUSO | {"id": "5"}, LINKEDIN]), encoding="utf8")
    risposte = dict(HTTP)
    http = Http(risposte)
    chiuse, tolti = sc.giro_lento(http, cart, elenco, quanti=2, adesso=1000)
    assert chiuse == ["X – t"] and len(http.chiamate) == 2  # prima la candidatura, poi un annuncio
    assert json.loads((cart / "c1" / "scheda.json").read_text(encoding="utf8"))["stato"] == "scaduta"
    sc.giro_lento(http, cart, elenco, quanti=5, adesso=1100)  # J_BLOCCATO fa scattare il freno: J_CHIUSO 5 aspetta
    assert sc.leggi()[sc.FRENO] > 1100
    n = len(http.chiamate)
    sc.giro_lento(http, cart, elenco, quanti=5, adesso=1200)
    assert len(http.chiamate) == n  # durante il freno Jooble non si interroga
    risposte[J_BLOCCATO["url"]] = Risposta(200, "https://it.jooble.org/SearchResult?x")
    risposte["https://it.jooble.org/away/1"] = Risposta(200, "https://it.jooble.org/SearchResult?x")
    _, tolti = sc.giro_lento(http, cart, elenco, quanti=5, adesso=1000 + 4 * 3600)
    rimasti = [a["id"] for a in json.loads(elenco.read_text(encoding="utf8"))]
    assert "9" in rimasti and "2" in rimasti and "3" not in rimasti
