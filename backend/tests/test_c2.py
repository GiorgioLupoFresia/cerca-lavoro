import json
from pathlib import Path

from candidature import profilo as pr

ESEMPIO = json.loads((Path(__file__).parents[1] / "profilo.esempio.json").read_text(encoding="utf8"))


def test_profilo_e_ricerche():
    assert pr.controlla(ESEMPIO) == []
    assert "Paese non gestito: fr" in pr.controlla(ESEMPIO | {"zone": [{"paese": "fr", "luogo": "Paris"}]})
    r = pr.ricerche(ESEMPIO)
    it = [x for x in r if x["paese"] == "it"]
    assert {"ingegnere miglioramento continuo", "continuous improvement engineer"} <= {x["parole"] for x in it}
    assert all(x["parole"] == pr_en for x, pr_en in [(y, y["ruolo"]) for y in r if y["paese"] != "it"])


def test_livello():
    assert pr.livello("Senior Lean Manager") == "troppo_alto"
    assert pr.livello("Graduate Continuous Improvement Engineer") == "adatto"
    assert pr.livello("Lean Engineer", "We welcome recent graduates (0-2 years)") == "adatto"
    assert pr.livello("Process Engineer") == "da_valutare"


def test_linkedin():
    t = "Esperienza\nLeonardo\nIndustrial Engineering Intern\nmarzo 2026 - luglio 2026 (5 mesi)\nNerviano, Lombardia, Italia\nAcme\nAnalyst\naprile 2024 - Present (1 anno)\nMilano"
    e = pr.esperienze_da_linkedin(t)
    assert e[0] == {"azienda": "Leonardo", "ruolo": "Industrial Engineering Intern", "inizio": "2026-03", "fine": "2026-07", "luogo": "Nerviano, Lombardia, Italia"}
    assert e[1]["fine"] is None and e[1]["inizio"] == "2024-04"
