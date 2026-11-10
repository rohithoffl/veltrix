"""Server-side PDFs (invoices and coaching plans). Built-in fonts lack the rupee sign, so 'Rs.' is used."""
from io import BytesIO
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..common import rupees

INK = colors.HexColor("#17151c")
MUTED = colors.HexColor("#6b6676")
ACCENT = colors.HexColor("#8b5cf6")
LINE = colors.HexColor("#e4e1ea")

_ss = getSampleStyleSheet()
H1 = ParagraphStyle("h1", parent=_ss["Heading1"], fontName="Helvetica-Bold", fontSize=18, textColor=INK, spaceAfter=2)
H2 = ParagraphStyle("h2", parent=_ss["Heading2"], fontName="Helvetica-Bold", fontSize=12, textColor=INK, spaceBefore=10, spaceAfter=4)
BODY = ParagraphStyle("body", parent=_ss["BodyText"], fontName="Helvetica", fontSize=9.5, textColor=INK, leading=13)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=8, textColor=MUTED, leading=10)
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)

GST_STATES = {
    "01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh", "05": "Uttarakhand",
    "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim",
    "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura", "17": "Meghalaya",
    "18": "Assam", "19": "West Bengal", "20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh",
    "24": "Gujarat", "26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka", "30": "Goa",
    "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman and Nicobar Islands",
    "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
}

_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def _two(n: int) -> str:
    return _ONES[n] if n < 20 else _TENS[n // 10] + ("" if n % 10 == 0 else "-" + _ONES[n % 10])


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(_ONES[h] + " hundred")
    if r:
        parts.append(_two(r))
    return " ".join(parts)


def words_inr(paise: int) -> str:
    """1234567 paise -> 'Twelve thousand three hundred forty-five rupees and sixty-seven paise only'."""
    rupees_part, p = divmod(int(paise), 100)
    if rupees_part == 0:
        words = "zero"
    else:
        chunks = []
        crore, rest = divmod(rupees_part, 10_000_000)
        lakh, rest = divmod(rest, 100_000)
        thousand, rest = divmod(rest, 1000)
        if crore:
            chunks.append(_three(crore) + " crore")
        if lakh:
            chunks.append(_two(lakh) + " lakh")
        if thousand:
            chunks.append(_two(thousand) + " thousand")
        if rest:
            chunks.append(_three(rest))
        words = " ".join(chunks)
    text = f"{words} rupees" + (f" and {_two(p)} paise" if p else "") + " only"
    return text[0].upper() + text[1:]


def _doc(buf, title: str):
    return SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                             bottomMargin=16 * mm, title=title, author="Veltrix")


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(18 * mm, 10 * mm, "Generated with Veltrix")
    canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def _grid(data, widths, header=True, align_right_cols=()):
    t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
    style = [
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("TEXTCOLOR", (0, 0), (-1, -1), INK),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]
    if header:
        style += [("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 8.5), ("TEXTCOLOR", (0, 0), (-1, 0), MUTED)]
    for c in align_right_cols:
        style.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    t.setStyle(TableStyle(style))
    return t


def _e(value) -> str:
    """Escapes text for reportlab Paragraph markup, so names and notes can never inject tags."""
    return xml_escape(str(value if value is not None else ""))


def _logo_flowable(png: bytes | None, max_w=34 * mm, max_h=18 * mm):
    if not png:
        return ""
    try:
        reader = ImageReader(BytesIO(png))
        w, h = reader.getSize()
        scale = min(max_w / w, max_h / h)
        return Image(BytesIO(png), width=w * scale, height=h * scale, hAlign="LEFT")
    except Exception:  # a bad logo must never stop an invoice from being produced
        return ""


def invoice_pdf(inv: dict, logo_png: bytes | None = None) -> bytes:
    buf = BytesIO()
    seller = inv["seller"]
    is_tax = bool(seller.get("gstin")) and inv["tax_paise"] > 0
    story = []
    logo = _logo_flowable(logo_png)
    name_cell = [logo, Paragraph(f"<b>{_e(seller['name'])}</b>", H1)] if logo else Paragraph(f"<b>{_e(seller['name'])}</b>", H1)
    # Gym invoices leave these keys out and look as before; Veltrix's own invoices set them (see veltrix_invoice_pdf).
    title = inv.get("title") or ("TAX INVOICE" if is_tax else "RECEIPT")
    if "place_of_supply" in inv:
        place = f"<br/>Place of supply: {_e(inv['place_of_supply'])}" if inv["place_of_supply"] else ""
    else:
        place = f"<br/>Place of supply: {GST_STATES.get(seller['gstin'][:2], '')} ({seller['gstin'][:2]})" if seller.get("gstin") else ""
    due = f"<br/>Due: {inv['due_on']:%d %b %Y}" if inv.get("due_on") else ""
    head = [
        [name_cell, Paragraph(f"<b>{_e(title)}</b>", ParagraphStyle("t", parent=RIGHT, fontSize=13, textColor=ACCENT))],
        [Paragraph("<br/>".join(_e(x) for x in [seller.get("address", ""), seller.get("phone", ""), seller.get("email", ""), f"GSTIN: {seller['gstin']}" if seller.get("gstin") else ""] if x), SMALL),
         Paragraph(f"No. <b>{_e(inv['number'])}</b><br/>Date: {inv['issued_on']:%d %b %Y}{due}{place}", RIGHT)],
    ]
    t = Table(head, colWidths=[110 * mm, 64 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story += [t, Spacer(1, 8 * mm), Paragraph("Billed to", SMALL), Paragraph(f"<b>{_e(inv['bill_to_name'])}</b>", BODY)]
    extra = [x for x in inv.get("bill_to_lines", []) if x]
    if extra:
        story.append(Paragraph("<br/>".join(_e(x) for x in extra), SMALL))
    if inv.get("plan_name") and inv.get("period_from") and inv.get("period_to"):
        story += [Spacer(1, 3 * mm), Paragraph("Package and period", SMALL),
                  Paragraph(f"<b>{_e(inv['plan_name'])}</b>: {inv['period_from']:%d %b %Y} to {inv['period_to']:%d %b %Y}", BODY)]
    story.append(Spacer(1, 6 * mm))

    rows = [["Description", "SAC", "Qty", "Amount (Rs.)"]]
    for line in inv["lines"]:
        rows.append([Paragraph(_e(line["description"]), BODY), line.get("sac", ""), str(line.get("qty", 1)), rupees(line["amount_paise"])])
    story.append(_grid(rows, [96 * mm, 26 * mm, 14 * mm, 38 * mm], align_right_cols=(3,)))

    totals = [["Taxable value" if is_tax else "Subtotal", rupees(inv["taxable_paise"])]]
    if is_tax and inv.get("igst"):
        totals.append([f"IGST @ {float(inv['gst_rate']):g}%", rupees(inv["tax_paise"])])
    elif is_tax:
        half_rate = float(inv["gst_rate"]) / 2
        cgst = inv["tax_paise"] // 2
        sgst = inv["tax_paise"] - cgst
        totals += [[f"CGST @ {half_rate:g}%", rupees(cgst)], [f"SGST @ {half_rate:g}%", rupees(sgst)]]
    totals.append(["Total", rupees(inv["total_paise"])])
    tt = Table(totals, colWidths=[50 * mm, 38 * mm], hAlign="RIGHT")
    tt.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 9),
        ("FONT", (0, -1), (-1, -1), "Helvetica-Bold", 10.5),
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("LINEABOVE", (0, -1), (-1, -1), 0.8, INK),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
    ]))
    story += [Spacer(1, 4 * mm), tt, Spacer(1, 4 * mm), Paragraph(f"Amount in words: {words_inr(inv['total_paise'])}", SMALL)]
    if "no_tax_note" in inv:
        if inv["no_tax_note"]:
            story.append(Paragraph(_e(inv["no_tax_note"]), SMALL))
    elif not is_tax:
        story.append(Paragraph("This business is not registered for GST, so no GST is charged.", SMALL))
    for block in inv.get("extra_blocks", []):  # [(heading, text)] such as how to pay, notes and terms
        if block[1]:
            story += [Spacer(1, 4 * mm), Paragraph(_e(block[0]), SMALL), Paragraph(_e(block[1]).replace("\n", "<br/>"), BODY)]
    story += [Spacer(1, 10 * mm), Paragraph(_e(inv.get("closing", "Thank you for training with us.")), BODY),
              Paragraph("This is a computer-generated document and needs no signature.", SMALL)]
    _doc(buf, inv["number"]).build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def plan_pdf(member_name: str, gym_name: str, plan: dict, created_on: str) -> bytes:
    buf = BytesIO()
    d = plan
    story = [
        Paragraph(f"{_e(member_name)}'s plan", H1),
        Paragraph(f"{_e(gym_name)} · made on {_e(created_on)}", SMALL),
        Spacer(1, 4 * mm),
    ]
    if d.get("about"):
        story += [Paragraph("About you", H2), Paragraph(_e(d["about"]), BODY)]
    tg = d["targets"]
    story += [
        Paragraph("Daily targets", H2),
        _grid([
            ["Calories", "Protein", "Carbs", "Fat"],
            [f"{tg['calories']} kcal", f"{tg['protein_g']} g", f"{tg['carbs_g']} g", f"{tg['fat_g']} g"],
        ], [43 * mm] * 4),
        Paragraph(_e(tg.get("note", "")), SMALL),
    ]
    tr = d["training"]
    story.append(Paragraph(f"Training: {_e(tr['split_name'])}", H2))
    story.append(Paragraph(_e(tr.get("note", "")), SMALL))
    for day in tr["days"]:
        rows = [["Exercise", "Sets", "Reps", "Main muscle"]]
        rows += [[Paragraph(_e(e["name"]), BODY), str(e["sets"]), _e(e["reps"]), _e(e["muscle"])] for e in day["exercises"]]
        story.append(KeepTogether([Paragraph(_e(day["title"]), ParagraphStyle("d", parent=BODY, fontName="Helvetica-Bold", spaceBefore=6, spaceAfter=3)),
                                   _grid(rows, [80 * mm, 18 * mm, 30 * mm, 46 * mm])]))
    meals = d.get("meals")
    if meals:
        story.append(Paragraph(f"Meals ({_e(meals['diet_label'])})", H2))
        for meal in meals["meals"]:
            items = ", ".join(_e(f"{i['amount']} {i['name']}") for i in meal["items"])
            story.append(Paragraph(f"<b>{_e(meal['name'])}</b> · about {meal['kcal']} kcal, {meal['protein_g']} g protein<br/>{items}", BODY))
            story.append(Spacer(1, 2 * mm))
        story.append(Paragraph(_e(meals.get("note", "")), SMALL))
    if d.get("coach_notes"):
        story += [Paragraph("Notes from your coach", H2), Paragraph(_e(d["coach_notes"]).replace("\n", "<br/>"), BODY)]
    story += [Spacer(1, 6 * mm), Paragraph(_e(d.get("disclaimer", "")), SMALL)]
    _doc(buf, f"{member_name} plan").build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()
