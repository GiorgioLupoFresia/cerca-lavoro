"""Email d'avviso di LinkedIn in italiano (25/11): righe di contorno («64 ex dipendenti», «Questa azienda sta assumendo…»)
tra il luogo e il link; prima finivano come luogo e il titolo si perdeva, così nessun annuncio passava il filtro delle zone."""
from candidature import avvisi_email as ae

TESTO = """Il tuo avviso di offerte di lavoro per "Ingegnere gestionale" (Saronno)

Manufacturing & Process Engineer
Capgemini Engineering
Milano

64 ex dipendenti
Visualizza offerta di lavoro: https://www.linkedin.com/comm/jobs/view/4446309178/?trackingId=abc

---------------------------------------------------------


Process Improvement Specialist Intern - 2027
Amazon
Milano
Questa azienda sta assumendo attivamente

1 ex studente
Visualizza offerta di lavoro: https://www.linkedin.com/comm/jobs/view/4469742339/?trackingId=def
"""

HTML = ('<a href="https://www.linkedin.com/comm/jobs/view/4446309178/?x=1">Manufacturing &amp; Process Engineer</a>'
        '<table><tr><td>Capgemini Engineering · Milano (In sede)</td></tr></table><td class="job-card-flavor__co')


def test_testo_semplice_italiano():
    a = {x["id"]: x for x in ae.annunci_da_email("linkedin", "", TESTO)}
    assert a["4446309178"]["titolo"] == "Manufacturing & Process Engineer"
    assert (a["4446309178"]["azienda"], a["4446309178"]["luogo"]) == ("Capgemini Engineering", "Milano")
    assert (a["4469742339"]["titolo"], a["4469742339"]["azienda"], a["4469742339"]["luogo"]) == (
        "Process Improvement Specialist Intern - 2027", "Amazon", "Milano")


def test_html_azienda_e_luogo_sulla_stessa_riga():
    (a,) = ae.annunci_da_email("linkedin", HTML, "")
    assert (a["titolo"], a["azienda"], a["luogo"]) == ("Manufacturing & Process Engineer", "Capgemini Engineering", "Milano")
