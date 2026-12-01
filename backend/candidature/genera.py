"""CV ottimizzato per gli ATS da cv.json (C1): una colonna, titoli standard, contatti in testo semplice,
caratteri standard, niente tabelle né icone; PDF (reportlab) e Word (python-docx), una versione per mercato.
"""
from __future__ import annotations

import re
from pathlib import Path
from xml.sax.saxutils import escape

VARIANTI = {
    "italia": {"foto": True, "gdpr": True, "indirizzo": True, "pagina": "A4", "rilevanza_min": 1},
    "svizzera": {"foto": True, "gdpr": False, "indirizzo": False, "pagina": "A4", "rilevanza_min": 1},  # 24/11: tutti i progetti (niente tagli)
    "uk": {"foto": False, "gdpr": False, "indirizzo": False, "pagina": "A4", "rilevanza_min": 1},
    "usa": {"foto": False, "gdpr": False, "indirizzo": False, "pagina": "LETTER", "rilevanza_min": 3},
}

TITOLI = ["Profile", "Work Experience", "Education", "Academic Projects", "Skills", "Languages", "Leadership & Activities"]


def periodo(inizio: str, fine: str) -> str:
    return inizio if inizio == fine or not fine else f"{inizio} – {fine}"


ETICHETTE = {
    "en": {"Profile": "Profile", "Work Experience": "Work Experience", "Education": "Education", "Academic Projects": "Academic Projects",
           "Skills": "Skills", "Languages": "Languages", "Leadership & Activities": "Leadership & Activities", "Phone": "Phone", "Grade": "Grade"},
    "it": {"Profile": "Profilo", "Work Experience": "Esperienze lavorative", "Education": "Formazione", "Academic Projects": "Progetti universitari",
           "Skills": "Competenze", "Languages": "Lingue", "Leadership & Activities": "Attività e leadership", "Phone": "Telefono", "Grade": "Voto"},
}


CONSENSO_IT = ("Autorizzo il trattamento dei miei dati personali ai sensi del Regolamento UE 2016/679 (GDPR) "
               "e del D.Lgs. 196/2003.")


def contenuto(cv: dict, variante: str) -> dict:
    """Le parti del CV per la variante: logica pura, uguale per PDF e Word (e testata). `cv["lingua_cv"]` = "it" per il CV in italiano."""
    v = VARIANTI[variante]
    L = ETICHETTE.get(cv.get("lingua_cv") or "en", ETICHETTE["en"])
    c = cv["contatti"]
    luogo = c["indirizzo"] if v["indirizzo"] else c["citta"]
    contatti = [luogo, f"{L['Phone']}: {c['telefono']}", f"Email: {c['email']}", f"LinkedIn: {c['linkedin']}"]
    sezioni: list[tuple[str, list[dict]]] = [(L["Profile"], [{"testo": cv["profilo"]}])]
    sezioni.append((L["Work Experience"], [
        {"titolo": e["ruolo"], "ente": e["azienda"], "destra": periodo(e["inizio"], e["fine"]), "sotto": e["luogo"], "punti": e["punti"]}
        for e in cv["esperienze"]]))
    sezioni.append((L["Education"], [
        {"titolo": f["titolo"], "ente": f["ente"], "destra": periodo(f["inizio"], f["fine"]), "sotto": f["luogo"],
         "righe": list(f.get("dettagli") or []) + ([f"{L['Grade']}: {f['voto']}"] if f.get("mostra_voto") and f.get("voto") else [])}
        for f in cv["formazione"]]))
    progetti = [p for p in cv.get("progetti") or [] if p.get("rilevanza", 1) >= v["rilevanza_min"]]
    if progetti:
        sezioni.append((L["Academic Projects"], [{"titolo": p["titolo"], "destra": p["anno"], "punti": p["punti"]} for p in progetti]))
    sezioni.append((L["Skills"], [{"etichetta": g["gruppo"], "testo": ", ".join(g["voci"])} for g in cv["competenze"]]))
    sezioni.append((L["Languages"], [{"testo": ", ".join(f"{x['lingua']} ({x['livello']})" for x in cv["lingue"])}]))
    if cv.get("attivita"):
        sezioni.append((L["Leadership & Activities"], [{"titolo": a["titolo"], "punti": a["punti"]} for a in cv["attivita"]]))
    gdpr = cv.get("consenso_gdpr", "") if v["gdpr"] else ""
    if gdpr and cv.get("lingua_cv") == "it":  # nel CV in italiano anche il consenso è in italiano
        gdpr = CONSENSO_IT
    return {"nome": cv["nome"], "titolo": cv.get("titolo", ""), "contatti": contatti, "sezioni": sezioni,
            "gdpr": gdpr, "foto": v["foto"], "pagina": v["pagina"]}


def _registra_caratteri() -> str:
    """Arial incorporato (TrueType, con la mappa Unicode: un ATS legge bene anche «•» e gli accenti); ripiego su Helvetica."""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    cartella = Path(r"C:\Windows\Fonts")
    file = {"CV": "arial.ttf", "CV-Bold": "arialbd.ttf", "CV-Italic": "ariali.ttf"}
    if not all((cartella / f).exists() for f in file.values()):
        return "Helvetica"
    if "CV" not in pdfmetrics.getRegisteredFontNames():
        for nome, f in file.items():
            pdfmetrics.registerFont(TTFont(nome, str(cartella / f)))
    return "CV"


ACCENTO = "#1F3A5F"   # blu scuro: nome, titoli delle sezioni, linee
GRIGIO = "#5A6472"


def foto_tonda(foto: Path) -> Path:
    """La foto ritagliata in un quadrato (senza deformarla: il volto sta nella parte alta) e resa tonda con i bordi morbidi.
    Si rifà solo se la foto originale cambia."""
    from PIL import Image, ImageDraw

    uscita = foto.with_name(foto.stem + "_tonda.png")
    if uscita.exists() and uscita.stat().st_mtime >= foto.stat().st_mtime:
        return uscita
    im = Image.open(foto).convert("RGB")
    w, h = im.size
    lato = min(w, h)
    x = (w - lato) // 2
    y = int((h - lato) * 0.25)  # un poco più in alto del centro: il volto
    im = im.crop((x, y, x + lato, y + lato)).resize((600, 600), Image.LANCZOS)
    grande = 600 * 4  # maschera disegnata più grande e poi ridotta: bordo liscio
    maschera = Image.new("L", (grande, grande), 0)
    ImageDraw.Draw(maschera).ellipse((0, 0, grande - 1, grande - 1), fill=255)
    maschera = maschera.resize((600, 600), Image.LANCZOS)
    tonda = Image.new("RGBA", (600, 600), (255, 255, 255, 0))
    tonda.paste(im, (0, 0), maschera)
    tonda.save(uscita)
    return uscita


def scrivi_pdf(parti: dict, uscita: Path, foto: Path | None = None, pagine_max: int | None = None) -> Path:
    """Scrive il PDF a misura piena; solo se supera `pagine_max` stringe un poco caratteri e spazi (fino all'88%).
    24/11: niente più CV stretti a forza in una pagina (il titolare preferisce la versione di due pagine, completa e leggibile)."""
    for scala in (1.0, 0.96, 0.92, 0.88):
        pagine = _costruisci_pdf(parti, uscita, foto, scala)
        if not pagine_max or pagine <= pagine_max:
            break
    return uscita


def _costruisci_pdf(parti: dict, uscita: Path, foto: Path | None, scala: float) -> int:
    """Una colonna sola e solo testo vero (gli ATS lo leggono nell'ordine giusto); la data allineata a destra sulla riga del ruolo
    è un secondo paragrafo sovrapposto, non una tabella."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4, LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer

    f = _registra_caratteri()
    fb, fi = (f + "-Bold", f + "-Italic") if f == "CV" else ("Helvetica-Bold", "Helvetica-Oblique")
    formato = LETTER if parti["pagina"] == "LETTER" else A4
    usa_foto = bool(parti["foto"] and foto and foto.exists())
    lato_foto = 2.9 * cm
    spazio_foto = lato_foto + 0.5 * cm if usa_foto else 0
    k = scala
    accento, grigio = colors.HexColor(ACCENTO), colors.HexColor(GRIGIO)

    def stile(nome, font, dim, interl, **extra):
        return ParagraphStyle(nome, fontName=font, fontSize=dim * k, leading=interl * k, **extra)

    st = {
        "nome": stile("nome", fb, 21, 25, rightIndent=spazio_foto, textColor=accento),
        "titolo": stile("titolo", f, 10.5, 14, rightIndent=spazio_foto, textColor=grigio, spaceBefore=1),
        "contatti": stile("contatti", f, 8.8, 12, rightIndent=spazio_foto, textColor=colors.HexColor("#333333"), spaceBefore=3 * k),
        "sezione": stile("sezione", fb, 10.5, 13, spaceBefore=7.5 * k, spaceAfter=0, textColor=accento),
        "voce": stile("voce", fb, 9.8, 12.2, spaceBefore=3.5 * k, rightIndent=4.2 * cm),
        "data": stile("data", f, 9, 12.2, alignment=TA_RIGHT, textColor=grigio),
        "ente": stile("ente", fi, 9.2, 11.6, textColor=colors.HexColor("#333333")),
        "testo": stile("testo", f, 9.4, 11.9),
        "punto": stile("punto", f, 9.4, 11.9, leftIndent=11, firstLineIndent=-8, spaceBefore=0.4 * k),
        "gdpr": stile("gdpr", f, 7.2, 9, spaceBefore=10 * k, textColor=colors.HexColor("#777777")),
    }
    pallino = f'<font color="{ACCENTO}">•</font>&nbsp;'
    storia: list = []
    if usa_foto:
        img = Image(str(foto_tonda(foto)), width=lato_foto, height=lato_foto, mask="auto")
        img.hAlign = "RIGHT"
        storia.append(img)
        storia.append(Spacer(0, -lato_foto))  # la foto resta a destra, l'intestazione le scorre accanto
    storia.append(Paragraph(escape(parti["nome"]), st["nome"]))
    if parti["titolo"]:
        storia.append(Paragraph(escape(parti["titolo"]), st["titolo"]))
    separatore = f'&nbsp;&nbsp;<font color="{ACCENTO}">|</font> '
    # il luogo su una riga, telefono / email / LinkedIn sulla seconda: nessun contatto spezzato a metà
    luogo, *altri = parti["contatti"]
    storia.append(Paragraph(escape(luogo) + "<br/>" + separatore.join(escape(x).replace(" ", "&nbsp;") for x in altri), st["contatti"]))
    if usa_foto:
        storia.append(Spacer(0, 0.35 * cm))
    for titolo, voci in parti["sezioni"]:
        testa = [Paragraph(escape(titolo.upper()), st["sezione"]), HRFlowable(width="100%", thickness=0.8, color=accento, spaceBefore=1, spaceAfter=3)]
        for n, v in enumerate(voci):
            blocco: list = []
            if "etichetta" in v:
                blocco.append(Paragraph(f'<font name="{fb}">{escape(v["etichetta"])}:</font> {escape(v["testo"])}', st["testo"]))
            elif "testo" in v:
                blocco.append(Paragraph(escape(v["testo"]), st["testo"]))
            else:
                blocco.append(Paragraph(escape(v["titolo"]), st["voce"]))
                if v.get("destra"):
                    blocco.append(Spacer(0, -st["voce"].leading))
                    blocco.append(Paragraph(escape(v["destra"]), st["data"]))
                sotto = " · ".join(escape(x) for x in (v.get("ente"), v.get("sotto")) if x)
                if sotto:
                    blocco.append(Paragraph(sotto, st["ente"]))
                for r in v.get("righe") or []:
                    blocco.append(Paragraph(escape(r), st["testo"]))
                for p in v.get("punti") or []:
                    blocco.append(Paragraph(pallino + escape(p), st["punto"]))
            # il titolo della sezione non resta mai da solo in fondo alla pagina; una voce non si spezza
            storia.append(KeepTogether((testa if n == 0 else []) + blocco))
    if parti["gdpr"]:
        storia.append(Paragraph(escape(parti["gdpr"]), st["gdpr"]))
    uscita.parent.mkdir(parents=True, exist_ok=True)
    margine = 1.6 * cm
    doc = SimpleDocTemplate(str(uscita), pagesize=formato, leftMargin=margine, rightMargin=margine, topMargin=1.2 * cm, bottomMargin=1.1 * cm,
                            title=f"{parti['nome']} - CV", author=parti["nome"], subject="Curriculum Vitae")
    doc.build(storia)
    return doc.page


def scrivi_docx(parti: dict, uscita: Path, foto: Path | None = None) -> Path:
    import docx
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt

    d = docx.Document()
    sez = d.sections[0]
    if parti["pagina"] == "LETTER":
        sez.page_width, sez.page_height = Cm(21.59), Cm(27.94)
    else:
        sez.page_width, sez.page_height = Cm(21.0), Cm(29.7)
    for lato in ("left_margin", "right_margin"):
        setattr(sez, lato, Cm(1.8))
    sez.top_margin = sez.bottom_margin = Cm(1.5)
    base = d.styles["Normal"]
    base.font.name, base.font.size = "Calibri", Pt(10)
    base.paragraph_format.space_after = Pt(1)
    from docx.shared import RGBColor

    blu, grigio = RGBColor.from_string(ACCENTO[1:]), RGBColor.from_string(GRIGIO[1:])
    if parti["foto"] and foto and foto.exists():
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p.add_run().add_picture(str(foto_tonda(foto)), width=Cm(2.6))  # quadrata: larghezza = altezza, niente deformazioni
    r = d.add_paragraph().add_run(parti["nome"])
    r.bold, r.font.size, r.font.color.rgb = True, Pt(20), blu
    if parti["titolo"]:
        d.add_paragraph(parti["titolo"]).runs[0].font.color.rgb = grigio
    d.add_paragraph("  |  ".join(parti["contatti"])).runs[0].font.size = Pt(9)
    for titolo, voci in parti["sezioni"]:
        h = d.add_paragraph()
        h.paragraph_format.space_before = Pt(8)
        rr = h.add_run(titolo.upper())
        rr.bold, rr.font.size, rr.font.color.rgb = True, Pt(11), blu
        for v in voci:
            if "etichetta" in v:
                p = d.add_paragraph()
                p.add_run(v["etichetta"] + ": ").bold = True
                p.add_run(v["testo"])
                continue
            if "testo" in v:
                d.add_paragraph(v["testo"])
                continue
            p = d.add_paragraph()
            p.add_run(v["titolo"]).bold = True
            if v.get("destra"):
                rd = p.add_run(f" — {v['destra']}")
                rd.font.color.rgb = grigio
            sotto = " · ".join(x for x in (v.get("ente"), v.get("sotto")) if x)
            if sotto:
                d.add_paragraph(sotto).runs[0].italic = True
            for riga in v.get("righe") or []:
                d.add_paragraph(riga)
            for punto in v.get("punti") or []:
                d.add_paragraph(punto, style="List Bullet")
    if parti["gdpr"]:
        g = d.add_paragraph(parti["gdpr"])
        g.runs[0].font.size = Pt(7.5)
    d.core_properties.author = parti["nome"]
    d.core_properties.title = f"{parti['nome']} - CV"
    uscita.parent.mkdir(parents=True, exist_ok=True)
    d.save(str(uscita))
    return uscita


def scrivi_lettera(cv: dict, testo: str, cartella: Path, base: str, pagina: str = "A4") -> list[Path]:
    """La lettera in PDF (caratteri incorporati, leggibile dagli ATS) e in Word, con nome e contatti in alto."""
    import docx
    from docx.shared import Pt
    from reportlab.lib.pagesizes import A4, LETTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
    from xml.sax.saxutils import escape

    c = cv["contatti"]
    contatti = f"{c['citta']} · {c['telefono']} · {c['email']} · {c['linkedin']}"
    paragrafi = [p.strip() for p in re.split(r"\n\s*\n", testo.strip()) if p.strip()]
    font = _registra_caratteri()
    grassetto = "CV-Bold" if font == "CV" else "Helvetica-Bold"
    pdf = cartella / f"{base}.pdf"
    doc = SimpleDocTemplate(str(pdf), pagesize=LETTER if pagina == "LETTER" else A4,
                            leftMargin=2.2 * cm, rightMargin=2.2 * cm, topMargin=2 * cm, bottomMargin=2 * cm)
    normale = ParagraphStyle("l", fontName=font, fontSize=10.5, leading=14.5, spaceAfter=8)
    storia = [Paragraph(escape(cv["nome"]), ParagraphStyle("n", fontName=grassetto, fontSize=15, leading=18)),
              Paragraph(escape(contatti), ParagraphStyle("c", fontName=font, fontSize=9, leading=12, textColor="#444444")), Spacer(1, 16)]
    storia += [Paragraph(escape(p).replace("\n", "<br/>"), normale) for p in paragrafi]
    doc.build(storia)
    d = docx.Document()
    st = d.styles["Normal"]
    st.font.name, st.font.size = "Arial", Pt(10.5)
    t = d.add_paragraph()
    r = t.add_run(cv["nome"])
    r.bold, r.font.size = True, Pt(15)
    d.add_paragraph(contatti).runs[0].font.size = Pt(9)
    for p in paragrafi:
        d.add_paragraph(p)
    w = cartella / f"{base}.docx"
    d.save(str(w))
    return [pdf, w]
