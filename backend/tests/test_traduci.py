"""CV in italiano: traduzione controllata frase per frase (CV finto, modello finto)."""
from candidature import genera, traduci as tr

CV = {"nome": "Mario Prova", "titolo": "Operations Engineer", "profilo": "Engineer focused on lean manufacturing.",
      "contatti": {"citta": "Milano", "telefono": "+39 000", "email": "x@y.z", "linkedin": "l/x", "indirizzo": "Via X"},
      "esperienze": [{"ruolo": "Intern", "azienda": "Acme", "luogo": "Milano", "inizio": "Apr 2024", "fine": "Jul 2024",
                      "punti": ["Applied SMED, cutting setup time by 43%."]}],
      "formazione": [{"titolo": "MSc in Management Engineering", "ente": "Politecnico di Milano", "luogo": "Milano", "inizio": "Sep 2024", "fine": "Dec 2026"}],
      "competenze": [{"gruppo": "Data Analysis", "voci": ["Python", "Excel"]}], "lingue": [{"lingua": "Italian", "livello": "Native"}]}

GIUSTE = {"Operations Engineer": "Ingegnere delle operations", "Engineer focused on lean manufacturing.": "Ingegnere specializzato in lean manufacturing.",
          "Intern": "Tirocinante", "Applied SMED, cutting setup time by 43%.": "Applicato lo SMED, riducendo il tempo di setup del 43%.",
          "MSc in Management Engineering": "Laurea magistrale (MSc) in Ingegneria Gestionale", "Data Analysis": "Analisi dei dati"}


def test_controlli():
    assert tr.problemi("Cut time by 43%.", "Ridotto il tempo del 43%.") == []
    assert any("numeri" in p for p in tr.problemi("Cut time by 43%.", "Ridotto il tempo del 45%."))
    assert any("competenze" in p for p in tr.problemi("Cut time by 43%.", "Ridotto il tempo del 43% con Six Sigma."))
    assert any("spiegazioni" in p for p in tr.problemi("Intern", "Ecco la traduzione: Tirocinante"))


def test_traduzione_e_cv_in_italiano():
    sbagliata = {"Applied SMED, cutting setup time by 43%.": "Applicato lo SMED, riducendo il setup del 50%."}
    cv_it, rapporto = tr.traduci_cv(CV, lambda s, t: sbagliata.get(t, GIUSTE[t]))
    assert cv_it["esperienze"][0]["punti"] == ["Applied SMED, cutting setup time by 43%."]  # numero cambiato: resta in inglese
    assert any(r["problemi"] for r in rapporto)
    assert cv_it["profilo"].startswith("Ingegnere") and cv_it["esperienze"][0]["inizio"] == "apr 2024" and cv_it["lingue"][0] == {"lingua": "Italiano", "livello": "madrelingua"}
    parti = genera.contenuto(cv_it, "italia")
    assert [s[0] for s in parti["sezioni"]][:3] == ["Profilo", "Esperienze lavorative", "Formazione"] and parti["contatti"][1].startswith("Telefono")
    assert CV["profilo"] == "Engineer focused on lean manufacturing."  # l'originale non cambia


def test_titoli_di_studio_fissi_e_mappa():
    assert tr.titolo_di_studio("MSc in Management Engineering") == "Laurea magistrale in Ingegneria Gestionale"
    assert tr.titolo_di_studio("BSc in Mechanical Engineering") == "Laurea triennale in Ingegneria Meccanica"
    cv_it, rapporto = tr.traduci_cv(CV, lambda s, t: "Master di II livello" if "MSc" in t else GIUSTE[t])
    assert cv_it["formazione"][0]["titolo"] == "Laurea magistrale in Ingegneria Gestionale"  # il modello non viene nemmeno chiamato
    cv_m, r = tr.da_mappa(CV, {"profilo": "Ingegnere esperto di Six Sigma.", "esperienze/0/ruolo": "Tirocinante"})
    assert cv_m["profilo"] == CV["profilo"] and cv_m["esperienze"][0]["ruolo"] == "Tirocinante"  # Six Sigma non è nell'originale: resta l'inglese
