"""Step C1: controlli ATS e CV generato riletto come lo legge un ATS (dati finti, nessun dato personale)."""
from candidature import controlli as c
from candidature import genera, lettura

CV = {
    "nome": "Mario Rossi Bianchi",
    "titolo": "Operations Engineer",
    "contatti": {"indirizzo": "Via Roma 1, 20100 Milano, Italy", "citta": "Milan, Italy", "telefono": "+39 333 000 0000",
                 "email": "mario@example.com", "linkedin": "linkedin.com/in/mario"},
    "profilo": "Engineer focused on lean manufacturing and continuous improvement. " * 4,
    "esperienze": [{"ruolo": "Intern", "azienda": "Acme", "luogo": "Milan", "inizio": "Mar 2025", "fine": "Sep 2025",
                    "punti": ["Reduced stock by 20% with a Kanban system.", "Led 5S workshops with 12 operators."]}],
    "formazione": [{"titolo": "MSc in Management Engineering", "ente": "Politecnico di Milano", "luogo": "Milan", "inizio": "Sep 2024",
                    "fine": "Dec 2026 (expected)", "dettagli": ["Focus: Operations."], "voto": "103/110", "mostra_voto": False}],
    "progetti": [{"titolo": "Fleet model", "anno": "2024", "rilevanza": 3, "punti": ["Built a Python routing model."]},
                 {"titolo": "Finance case", "anno": "2023", "rilevanza": 1, "punti": ["Assessed balance sheets."]}],
    "competenze": [{"gruppo": "Lean", "voci": ["Kanban", "5S"]}],
    "lingue": [{"lingua": "Italian", "livello": "Native"}, {"lingua": "English", "livello": "B2"}],
    "attivita": [],
    "consenso_gdpr": "I authorize the processing of my personal data pursuant to the GDPR (EU Regulation 2016/679).",
}


def test_testo_sporco_e_contatti():
    letto = {"testo": "Mario\n♂¶obile-alt +39 333\n/linkedin-in mario\nWork Experience\n" + "x " * 200, "pagine": 1, "immagini": 1}
    voci = {v["codice"]: v for v in c.controlla(letto, "usa")}
    assert voci["icone"]["esito"] == "problema" and voci["linkedin"]["esito"] == "attenzione"
    assert voci["foto"]["esito"] == "problema" and voci["sezioni"]["esito"] == "problema"
    assert c.controlla({"testo": "corto"}, "italia")[0]["esito"] == "problema"


def test_punti_elenco():
    t = "• Reduced stock\n•\nLed workshops\n\n- Built a model\non two lines\n\nnormale"
    assert c.righe_elenco(t) == ["Reduced stock", "Led workshops", "Built a model on two lines"]
    assert "kanban" in c.parole_chiave("Designed a Kanban pull system")["presenti"]
    assert "lean" not in c.parole_chiave("clean room")["presenti"]  # niente parole dentro altre parole


def test_varianti():
    it, us = genera.contenuto(CV, "italia"), genera.contenuto(CV, "usa")
    assert it["gdpr"] and it["foto"] and "Via Roma" in it["contatti"][0]
    assert not us["gdpr"] and not us["foto"] and us["contatti"][0] == "Milan, Italy"
    assert [t for t, _ in it["sezioni"]].count("Academic Projects") == 1
    assert len(dict(us["sezioni"])["Academic Projects"]) == 1  # negli USA solo i progetti più rilevanti
    assert genera.periodo("2024", "2024") == "2024" and genera.periodo("2024", "2026") == "2024 – 2026"


def test_pdf_riletto_come_un_ats(tmp_path):
    for m in ("italia", "usa"):
        pdf = genera.scrivi_pdf(genera.contenuto(CV, m), tmp_path / f"cv_{m}.pdf", None, c.MERCATI[m]["pagine_max"])
        letto = lettura.estrai_testo(pdf)
        t = letto["testo"]
        assert "Mario Rossi Bianchi" in t and "linkedin.com/in/mario" in t and "\x7f" not in t
        assert "Reduced stock by 20%" in " ".join(t.split())
        voci = {v["codice"]: v["esito"] for v in c.controlla(letto, m)}
        assert voci["icone"] == voci["sezioni"] == voci["date"] == voci["verbi"] == voci["numeri"] == "ok", voci
        assert ("gdpr" in voci) is False
        assert letto["pagine"] <= c.MERCATI[m]["pagine_max"]
    docx = genera.scrivi_docx(genera.contenuto(CV, "uk"), tmp_path / "cv.docx")
    letto = lettura.estrai_testo(docx)
    assert "WORK EXPERIENCE" in letto["testo"] and letto["tabelle"] == 0
