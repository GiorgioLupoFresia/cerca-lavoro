"""Step C3: annunci, aziende, punteggio, luoghi (logica pura, senza rete)."""
from candidature import annunci as an
from candidature import aziende as az
from candidature import luoghi as lu

PESI = {"formazione": 0.3, "stipendio": 0.25, "dimensione": 0.2, "internazionalita": 0.25}


def test_slug_e_nome():
    assert an.candidati_slug("Bosch Group")[:3] == ["boschgroup", "bosch-group", "bosch"]
    assert "kuhne-nagel" in an.candidati_slug("Kuhne + Nagel")
    assert an.nome_corrisponde("Bosch", [], "smartrecruiters", "Bosch Group")
    assert not an.nome_corrisponde("Bosch", [], "greenhouse", "Acme Robotics")


def test_pertinente():
    assert an.pertinente({"titolo": "Continuous Improvement Engineer"})
    assert an.pertinente({"titolo": "Graduate Programme", "testo": "rotations in manufacturing and operations"})
    assert not an.pertinente({"titolo": "Graduate Programme", "testo": "marketing and brand"})
    assert not an.pertinente({"titolo": "Lean Software Developer"})
    assert not an.pertinente({"titolo": "Accountant"})
    assert not an.pertinente({"titolo": "Cleanroom Support Specialist"})  # «lean» dentro un'altra parola
    assert not an.pertinente({"titolo": "Manufacturing Engineering Grinding Technician"})
    assert an.pertinente({"titolo": "BPS/Lean und IE (Industrial Ingenieur) Spezialist"})
    assert "tedesco" in an.avvertenze({"titolo": "Lean Spezialist 100% (w/m/div.)"})[0]
    assert "curriculare" in an.avvertenze({"titolo": "AI Manufacturing Engineer – CURRICULAR INTERNSHIP"})[0]


def test_normalizza_smartrecruiters():
    d = {"id": "1", "name": "Lean Engineer", "company": {"identifier": "BoschGroup"}, "releasedDate": "2026-11-01T10:00",
         "location": {"city": "Milano", "region": "Lombardia", "country": "it", "remote": False}}
    a = an.normalizza("smartrecruiters", "Bosch", d)
    assert a["paese"] == "it" and a["luogo"] == "Milano, Lombardia" and a["url"].endswith("/BoschGroup/1")


def test_stipendio():
    assert az.stipendio_annuo("Salary £32,000 - £36,000 per annum") == round(34000 * 1.17)
    assert az.stipendio_annuo("CHF 85'000") == round(85000 * 1.05)
    assert az.stipendio_annuo("$70k-$80k") == round(75000 * 0.92)
    assert az.stipendio_annuo("£12.50 per hour") is None and az.stipendio_annuo("nessuna cifra") is None


def test_wikidata():
    ent = {"id": "Q1", "labels": {"en": {"value": "Acme"}}, "claims": {
        "P1128": [{"rank": "normal", "mainsnak": {"datavalue": {"value": {"amount": "+1000"}}}, "qualifiers": {"P585": [{"datavalue": {"value": {"time": "+2020-01-01"}}}]}},
                  {"rank": "normal", "mainsnak": {"datavalue": {"value": {"amount": "+1200"}}}, "qualifiers": {"P585": [{"datavalue": {"value": {"time": "+2024-01-01"}}}]}}],
        "P17": [{"mainsnak": {"datavalue": {"value": {"id": "Q39"}}}}]}}
    d = az.dati_wikidata(ent)
    assert d["dipendenti"] == 1200 and d["dipendenti_anno"] == "2024" and d["paese_sede"] == "ch"


def test_punteggio_e_scarti():
    grande = {"nome": "Acme", "tipo": "produzione", "settore": "automotive", "zone": ["it", "ch", "gb"]}
    p = az.punteggio(grande, {"dipendenti": 60000, "paese_sede": "de"}, [{"titolo": "Graduate Programme Operations", "pertinente": True}], PESI)
    assert p["voci"]["formazione"]["voto"] == 100 and not p["scartata"] and p["punteggio"] >= 75
    piccola = {"nome": "Mini", "tipo": "produzione", "settore": "meccanica", "zone": ["it"]}
    q = az.punteggio(piccola, {"dipendenti": 30, "paese_sede": "it"}, [], PESI)
    assert q["scartata"] and any("50 dipendenti" in m for m in q["motivi_scarto"])
    solo_uk = {"nome": "Brit", "tipo": "produzione", "settore": "x", "zone": ["gb"]}
    assert "visto" in " ".join(az.punteggio(solo_uk, {"dipendenti": 5000}, [], PESI, sponsor=False)["motivi_scarto"])
    solo_us = {"nome": "Yank", "tipo": "produzione", "settore": "x", "zone": ["us"]}
    assert not az.punteggio(solo_us, {"dipendenti": 5000}, [], PESI, sponsor=False)["scartata"]  # il registro UK non vale per gli USA
    ignota = az.punteggio(piccola, {}, [], PESI)
    assert "dipendenti non noti" in ignota["voci"]["dimensione"]["perche"] and ignota["voci"]["dimensione"]["voto"] is None
    assert "dimensione" in ignota["dati_mancanti"] and not ignota["scartata"]  # senza dati non si scarta


def test_sponsor():
    reg = {az.norm_nome("Rolls-Royce plc"), az.norm_nome("Siemens Mobility Limited")}
    assert az.e_sponsor("Rolls-Royce", reg) and az.e_sponsor("Siemens", reg) and not az.e_sponsor("Acme", reg)


def test_luoghi():
    assert round(lu.distanza_km((45.4642, 9.19), (45.6255, 9.0361))) == 22  # Milano - Saronno
    assert lu.paese_dal_testo("London, United Kingdom") == "gb" and lu.paese_dal_testo("Austin, TX") == "us"
    assert lu.paese_dal_testo("Milano") is None


class GeoFinto:
    posti = {"milano": (45.4642, 9.19, "it"), "saronno": (45.6255, 9.0361, "it"), "roma": (41.9, 12.5, "it")}

    def coordinate(self, luogo, paese=None):
        p = self.posti.get(luogo.split(",")[0].strip().lower())
        return {"lat": p[0], "lon": p[1], "paese": p[2]} if p else None


def test_zona_annuncio():
    zone = [{"paese": "it", "luogo": "Milano", "raggio_km": 35, "anche_remoto": True}, {"paese": "us", "luogo": "", "anche_remoto": True}]
    assert lu.zona_annuncio({"luogo": "Saronno, Lombardia", "paese": "it"}, zone, GeoFinto())["km"] == 22
    assert lu.zona_annuncio({"luogo": "Roma", "paese": "it"}, zone, GeoFinto()) is None
    assert lu.zona_annuncio({"luogo": "Roma", "paese": "it", "remoto": True}, zone, GeoFinto())["remoto"]
    assert lu.zona_annuncio({"luogo": "Austin, TX", "paese": ""}, zone, GeoFinto())["zona"] == "US"


def test_avvisi_email():
    from candidature import avvisi_email as ae
    h = ('<table><tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?trackingId=x&amp;refId=y">Continuous Improvement Engineer</a>'
         '</td></tr><tr><td>Acme S.p.A.</td></tr><tr><td>Milano, Lombardia, Italia</td></tr>'
         '<tr><td><a href="https://www.linkedin.com/comm/jobs/view/4012345678/?x=1">Visualizza</a></td></tr></table>')
    a = ae.annunci_da_email("linkedin", h)
    assert a == [{"fonte": "linkedin", "id": "4012345678", "titolo": "Continuous Improvement Engineer", "azienda": "Acme S.p.A.",
                  "luogo": "Milano, Lombardia, Italia", "url": "https://www.linkedin.com/jobs/view/4012345678/"}]
    t = "Lean Engineer\nBeta Srl\nSaronno\nView job: https://www.linkedin.com/comm/jobs/view/55/?a=b\n"
    assert ae.annunci_da_email("linkedin", "", t)[0]["azienda"] == "Beta Srl"
    assert ae.fonte_da_mittente("LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>") == "linkedin"


def test_jooble():
    from candidature import jooble
    a = jooble.normalizza("us", {"title": "Lean Engineer", "company": " Acme ", "location": "Austin, TX", "snippet": "<b>Lean</b> role",
                                 "salary": "$70k - $80k", "link": "https://x/1", "updated": "2026-11-20T10:00:00", "id": 5})
    assert a["azienda"] == "Acme" and a["testo"] == "Lean role" and a["paese"] == "us" and a["data"] == "2026-11-20"
    assert az.stipendio_annuo(a["stipendio_testo"]) == round(75000 * 0.92)


def test_agenzie_e_nuove():
    assert az.e_agenzia("Robert Half") and az.e_agenzia("Insight Global") and az.e_agenzia("Acme Staffing LLC")
    assert az.e_agenzia("Mayo Clinic Hospital") and not az.e_agenzia("Bosch") and not az.e_agenzia("Talentia Srl Meccanica")
    nuova = {"nome": "Ignota", "tipo": "da_annunci", "settore": "", "zone": ["us"], "nuova": True}
    p = az.punteggio(nuova, {}, [], PESI)
    assert p["voci"]["internazionalita"]["voto"] is None and p["completezza"] == 0 and not p["scartata"]


def test_programmi_neolaureati_solo_del_campo():
    assert an.pertinente({"titolo": "JUNIOR CONTINUOUS IMPROVEMENT ENGINEER"})
    assert an.pertinente({"titolo": "Graduate in Strategic Purchasing"})
    assert an.pertinente({"titolo": "Graduate Programme", "testo": "rotations in manufacturing plants and supply chain"})
    for t in ("Analyst - M&A (Graduate Programme)", "Graduate Program - International Corporate Tax Consulting", "Finance AI Transformation - Graduate",
              "FY27 Electronic Engineering Graduate Opportunities", "Product Designer - Graduate Development Program, Italy", "2026 Graduate - Field Service Engineer"):
        assert not an.pertinente({"titolo": t, "testo": "operations"}), t
    assert not an.pertinente({"titolo": "Graduate Programme", "testo": "you will be an engineer working on our process"})


def test_fuori_campo_negozi_e_it():
    for t in ("Graduate Leadership Trainee: Management Candidate Programme", "Business Analyst - Graduate Development Program",
              "FPS IT Operations engineer (Agrate)"):
        assert not an.pertinente({"titolo": t, "testo": "operations in our stores"}), t
    assert an.pertinente({"titolo": "Operations Excellence Intern"})


def test_logistica_e_stage_di_consulenza():
    for t in ("Logistics Engineer", "Supply Chain Planner", "Ingegnere della logistica", "Stage Operations Advisory - KPMG",
              "Internship Supply Chain Consulting", "Tirocinio Supply Chain - PwC", "Demand Planner Junior", "Logistics Analyst Graduate"):
        assert an.pertinente({"titolo": t, "testo": "supply chain and operations"}), t
    for t in ("Magazziniere carrellista", "Addetto logistica", "Warehouse Associate", "Autista patente C", "Stage Tax - KPMG",
              "Internship Audit Financial Services", "Logistics Operator"):
        assert not an.pertinente({"titolo": t, "testo": "logistics operations"}), t


def test_ricerche_stage_consulenza():
    from candidature import profilo as pr
    p = {"ruoli": [{"en": "lean engineer", "it": "lean"}], "stage_presso": ["KPMG"],
         "zone": [{"paese": "it", "luogo": "Milano"}, {"paese": "ch", "luogo": "Zurich"}, {"paese": "us", "luogo": ""}]}
    parole = [r["parole"] for r in pr.ricerche(p)]
    assert "KPMG stage" in parole and "KPMG internship" in parole and parole.count("KPMG internship") == 2  # Milano e Zurigo, non USA


def test_logistica_senza_impiegati_e_apprendisti():
    for t in ("Apprendisto impiegato/-a in logistica AFC - indirizzo magazzino", "Impiegato/a in Logistica AFC", "Magazzino - Logistica",
              "Impiegata/o amministrativo Acquisti e logistica", "LOGISTIKFACHMANN / WIRTSCHAFTSINGENIEUR - LAGERAUFBAU"):
        assert not an.pertinente({"titolo": t}), t
    assert an.pertinente({"titolo": "Supply Chain Planner"}) and an.pertinente({"titolo": "Analista supply chain junior"})


def test_memoria_jooble():
    from candidature import jooble
    m = {"a": {"quando": 1000.0, "risultati": []}, "b": {"quando": 1000.0 + 15 * 86400, "risultati": []}}
    assert not jooble.da_rifare(m, "a", 1000.0 + 3600) and jooble.da_rifare(m, "a", 1000.0 + 21 * 3600) and jooble.da_rifare(m, "x", 1000.0)
    assert set(jooble.pulisci(m, 1000.0 + 15 * 86400)) == {"b"}  # «a» ha più di 14 giorni
