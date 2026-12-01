"""Step C4: CV su misura senza contenuti nuovi, controllo della lettera, modo di candidarsi (CV finto, nessun dato vero)."""
from candidature import adatta as ad

CV = {
    "nome": "Mario Prova", "titolo": "Operations graduate", "profilo": "Engineer focused on lean and process optimisation.",
    "contatti": {"citta": "Milano", "telefono": "+39 000", "email": "x@y.z", "linkedin": "linkedin.com/in/x", "indirizzo": "Via X"},
    "esperienze": [{"ruolo": "Intern", "azienda": "Acme", "luogo": "Milano", "inizio": "Apr 2024", "fine": "Jul 2024",
                    "punti": ["Built an Excel KPI tool for the plant.", "Applied SMED, reducing changeover to 3 hours.",
                              "Mapped the value stream (VSM) and cut operator time by 43%."]}],
    "formazione": [{"titolo": "MSc Management Engineering", "ente": "Politecnico di Milano", "luogo": "Milano", "inizio": "Sep 2024", "fine": "Dec 2026"}],
    "progetti": [{"titolo": "Marketing plan", "anno": "2025", "punti": ["Brand study"]},
                 {"titolo": "Kanban redesign", "anno": "2025", "punti": ["Designed a 3-loop kanban"]}],
    "competenze": [{"gruppo": "Tools", "voci": ["Python", "Excel", "Power BI"]}, {"gruppo": "Lean", "voci": ["5S", "SMED", "Kanban"]}],
    "lingue": [{"lingua": "English", "livello": "B2"}],
}
ANN = {"titolo": "Continuous Improvement Engineer", "azienda": "Beta", "luogo": "Milano",
       "testo": "We need lean, SMED, kanban and value stream mapping experience. SAP knowledge is a plus. Strong Excel."}


def test_copertura():
    c = ad.copertura(CV, ANN)
    assert {"SMED", "kanban", "value stream mapping", "Excel", "lean"} <= set(c["presenti"])
    assert c["mancanti"] == ["SAP", "continuous improvement"]


def test_adatta_solo_ordine():
    n = ad.adatta_cv(CV, ANN)
    assert ad.stesso_contenuto(CV, n)
    assert n["progetti"][0]["titolo"] == "Kanban redesign"
    assert n["competenze"][0]["_chiave"] and n["competenze"][1]["gruppo"] == "Lean"  # prima la riga delle competenze chiave, poi i gruppi riordinati
    assert "SMED" in ad.adatta_cv(CV, {"titolo": "SMED specialist"})["esperienze"][0]["punti"][0]
    assert CV["progetti"][0]["titolo"] == "Marketing plan"  # l'originale non cambia
    cambiato = ad.adatta_cv(CV, ANN)
    cambiato["esperienze"][0]["punti"].append("Led a team of 50.")
    assert not ad.stesso_contenuto(CV, cambiato)


def test_controllo_lettera():
    buona = ("Dear Hiring Team,\n\n" + "I applied SMED and value stream mapping at Acme, cutting operator time by 43%. " * 8
             + "\n\nI am eager to learn SAP with your team.\n\nKind regards,\nMario Prova")
    assert ad.controlla_lettera(buona, CV, ANN) == []
    inventata = buona.replace("43%", "60%") + " I am an expert in SAP."
    p = ad.controlla_lettera(inventata, CV, ANN)
    assert any("60" in x for x in p) and any("SAP" in x for x in p)
    assert any("segnaposto" in x for x in ad.controlla_lettera(buona + " [Company]", CV, ANN))


def test_lettera_di_riserva_e_lingua():
    for lingua in ("it", "en"):
        t = ad.lettera_modello(CV, ANN, lingua)
        assert ad.controlla_lettera(t, CV, ANN) == [], t
    assert ad.lingua_annuncio({"titolo": "Ingegnere di processo", "testo": "Cerchiamo una persona con esperienza nel lean per la nostra sede di Saronno, che conosca il miglioramento continuo e i requisiti della qualità"}) == "it"
    assert ad.lingua_annuncio(ANN) == "en"


def test_come_candidarsi():
    assert ad.come_candidarsi({"url": "https://www.linkedin.com/jobs/view/1/"})["modo"] == "linkedin"
    assert ad.come_candidarsi({"fonte": "greenhouse", "url": "https://x"})["modo"] == "modulo"
    assert ad.come_candidarsi({"testo": "Send your CV to jobs@beta.it"})["dove"] == "jobs@beta.it"


def test_termini_derivati_e_plurali():
    assert "bottleneck" in ad.termini("resolved critical bottlenecks")
    lettera = ("Dear Hiring Team,\n\n" + "My work on lean and SMED at Acme was process optimization in practice, with cross-functional teams. " * 8
               + "\n\nKind regards,\nMario Prova")
    assert ad.controlla_lettera(lettera, CV, ANN) == []  # derivato da lean/SMED, qualità personale: ammessi
    assert ad.controlla_lettera(lettera + " I hold a Six Sigma Black Belt.", CV, ANN)  # competenza tecnica non nel CV: no


def test_copertura_senza_falsi_mancanti_e_lingua_dal_titolo():
    c = ad.copertura(CV, {"titolo": "Quality engineer", "testo": "process optimization, consulting, SAP"})
    assert c["mancanti"] == ["SAP"]
    assert ad.lingua_annuncio({"titolo": "Responsabile Processi Produttivi - Lean", "testo_breve": "We are looking for"}) == "it"


def test_riga_delle_competenze_chiave():
    ann = {"titolo": "Lean Manufacturing Engineer", "testo": "Experience with Value Stream Mapping, SMED and Kanban. SAP S/4HANA is required. Strong MS Excel."}
    r = ad.riga_chiave(CV, ann, "en")
    assert r["gruppo"] == "Key skills for this role" and r["voci"][:2] == ["Lean Manufacturing", "Value Stream Mapping"]  # parole dell'annuncio
    assert "MS Excel" in r["voci"] and not any("SAP" in v for v in r["voci"])  # SAP non risulta dal CV: non entra
    n = ad.adatta_cv(CV, ann, "it")
    assert n["competenze"][0]["gruppo"] == "Competenze chiave per questo ruolo" and ad.stesso_contenuto(CV, n)
    falso = ad.adatta_cv(CV, ann)
    falso["competenze"][0]["voci"].append("SAP S/4HANA")
    assert not ad.stesso_contenuto(CV, falso)  # una competenza inventata nella riga chiave viene fermata
    con_sap = CV | {"competenze_confermate": ["SAP"]}
    assert any("SAP" in v or "S/4HANA" in v for v in ad.riga_chiave(con_sap, ann)["voci"])  # confermata dalla persona: entra, con le parole dell'annuncio
    assert ad.stesso_contenuto(con_sap, ad.adatta_cv(con_sap, ann))


def test_maiuscole_e_tempi_e_metodi():
    assert ad.forma_nell_annuncio("continuous improvement", "JUNIOR CONTINUOUS IMPROVEMENT ENGINEER") == "Continuous Improvement"
    assert ad.forma_nell_annuncio("SMED", "Knowledge of SMED required") == "SMED"
    assert "time study" in ad.termini("Time & Methods analysis, Safety stock sizing")


def test_competenze_in_apprendimento():
    ann = {"titolo": "Lean Engineer", "testo": "SAP S/4HANA is required. Kanban."}
    cv = CV | {"competenze_in_apprendimento": ["SAP"]}
    n = ad.adatta_cv(cv, ann, "it")
    g = [x for x in n["competenze"] if x.get("_apprendimento")]
    assert g and g[0]["gruppo"] == "In apprendimento" and g[0]["voci"] == ["SAP"]
    assert not any("SAP" in v for x in n["competenze"] if x.get("_chiave") for v in x["voci"])  # mai tra le competenze possedute
    assert ad.stesso_contenuto(cv, n)
    g[0]["voci"].append("Six Sigma")
    assert not ad.stesso_contenuto(cv, n)  # nella riga «in apprendimento» solo ciò che la persona ha detto
    assert not [x for x in ad.adatta_cv(cv, {"titolo": "Lean Engineer", "testo": "Kanban"})["competenze"] if x.get("_apprendimento")]  # annuncio senza SAP
    assert ad.controlla_lettera("Gentile Responsabile,\n\n" + "Ho applicato lo SMED e il kanban in reparto riducendo il tempo del 43%. " * 8
                                + "Sto studiando SAP per supportare la pianificazione.\n\nCordiali saluti,\nMario Prova", cv, ann) == []
