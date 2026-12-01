"""I file del programma non contengono caratteri di controllo finiti per sbaglio (es. «\b» diventato un backspace)."""
from pathlib import Path


def test_niente_caratteri_di_controllo():
    for f in (Path(__file__).parents[1] / "candidature").glob("*.py"):
        testo = f.read_text(encoding="utf8")
        strani = [c for c in testo if ord(c) < 32 and c not in "\n\r\t"]
        assert not strani, f"{f.name}: {[hex(ord(c)) for c in set(strani)]}"
