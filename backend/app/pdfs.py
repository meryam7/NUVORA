import io
import re
from xml.sax.saxutils import escape
import arabic_reshaper
from bidi.algorithm import get_display
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from . import config, db

FONTS = config.ROOT / "backend" / "assets" / "fonts"
pdfmetrics.registerFont(TTFont("Body", str(FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("BodyBold", str(FONTS / "DejaVuSans-Bold.ttf")))
NAVY, GOLD, LINE, IVORY = (colors.HexColor(c) for c in ("#202D3A", "#B99A70", "#E8DFD0", "#F8F6F0"))
P = ParagraphStyle("p", fontName="Body", fontSize=8.5, leading=12.5, textColor=colors.HexColor("#292929"))
SMALL = ParagraphStyle("s", parent=P, fontSize=7.5, leading=11, textColor=colors.HexColor("#5b6166"))
H1 = ParagraphStyle("h1", parent=P, fontName="BodyBold", fontSize=15, leading=20, textColor=NAVY)
H2 = ParagraphStyle("h2", parent=P, fontName="BodyBold", fontSize=9.5, leading=14, textColor=NAVY, spaceBefore=10, spaceAfter=4)
RIGHT = ParagraphStyle("r", parent=P, alignment=2)
HEAD = ParagraphStyle("hd", parent=P, fontName="BodyBold", fontSize=7.5, leading=10, textColor=NAVY)

def shape(v):
    s = "" if v is None else str(v)
    return get_display(arabic_reshaper.reshape(s)) if re.search(r"[\u0600-\u06FF]", s) else s

def para(v, style=P):
    return Paragraph(escape(shape(v)).replace("\n", "<br/>"), style)

def fmt(v, cur=""):
    return f"{float(v):,.2f} {cur}".strip()

def _doc(title, pagesize=A4):
    buf = io.BytesIO()
    def frame(c, d):
        c.saveState()
        w, h = pagesize
        c.setFont("BodyBold", 11); c.setFillColor(NAVY); c.drawString(18 * mm, h - 15 * mm, "N U V O R A")
        c.setStrokeColor(GOLD); c.setLineWidth(0.8); c.line(18 * mm, h - 18 * mm, w - 18 * mm, h - 18 * mm)
        c.setFont("Body", 7); c.setFillColor(colors.HexColor("#5b6166"))
        c.drawRightString(w - 18 * mm, 10 * mm, f"Page {d.page}"); c.drawString(18 * mm, 10 * mm, title)
        c.restoreState()
    doc = SimpleDocTemplate(buf, pagesize=pagesize, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=25 * mm, bottomMargin=18 * mm, title=title, author="NUVORA")
    return buf, doc, frame

def _table(data, widths, extra=()):
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), IVORY), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4), *extra]))
    return t

def reservation_pdf(r, kind, hotel):
    cur = hotel.get("currency", "TND")
    title = f"{'Invoice' if kind == 'invoice' else 'Booking confirmation' if r['status'] in ('confirmed', 'completed') else 'Booking request'} {r['reference']}"
    buf, doc, frame = _doc(title)
    el = [para(title, H1), para(f"Issued {db.today():%d %B %Y}. Status: {r['status'].replace('_', ' ')}. Payment: {'partially paid' if r['payment_status'] == 'partial' else r['payment_status'].replace('_', ' ')}.", SMALL), Spacer(1, 8)]
    el.append(Table([[para(f"{hotel.get('name', 'NUVORA')}\n{hotel.get('address', '')}\n{hotel.get('phone', '')}\n{hotel.get('email', '')}" +
                           (f"\nTax ID: {hotel['tax_id']}" if hotel.get("tax_id") else "")),
                      para(f"{r['contact_name']}\n{r['contact_email']}\n{r['contact_phone']}\n{r['contact_country'] or ''}")]], colWidths=[87 * mm, 87 * mm],
                    style=[("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
    for i in r["items"]:
        el.append(para(f"{i['quantity']} × {i['category_name']}, {i['check_in']:%d %b %Y} to {i['check_out']:%d %b %Y}", H2))
        el.append(para(f"{i['adults']} adults, {i['children']} children. {i['meal_plan_name']}.", SMALL))
        rows = [[para("Item", HEAD), para("Calculation", HEAD), para("Amount", ParagraphStyle("x", parent=HEAD, alignment=2))]]
        for l in i["lines"]:
            calc = fmt(l["unit_price"])
            if l["kind"] == "room":
                calc += f" × {l['nights']} nights" + (f" × {l['quantity']} rooms" if l["quantity"] > 1 else "") + (f" ({l['note']})" if l.get("note") else "")
            elif l["kind"] == "meal":
                calc += f" × {l['quantity']} {l['who']} × {l['nights']} nights"
            else:
                if l["unit"] in ("person", "person_night"): calc += f" × {l['guests']} guests"
                if l["unit"] in ("night", "person_night"): calc += f" × {l['nights']} nights"
                if l["quantity"] > 1: calc += f" × {l['quantity']}"
            rows.append([para(l["label"]), para(calc), para(fmt(l["amount"]), RIGHT)])
        el.append(_table(rows, [58 * mm, 82 * mm, 34 * mm]))
    s = [("Subtotal", r["subtotal"])]
    if r["discount"]: s.append((f"Discount ({r['promo_code']})", -r["discount"]))
    if r["adjustment"]: s.append(("Price adjustment", r["adjustment"]))
    s += [(t["name"], t["amount"]) for t in r["tax_lines"]] + [("Total", r["total"]), ("Paid", r["paid"]), ("Balance due", r["balance"])]
    bold = ParagraphStyle("b", parent=P, fontName="BodyBold")
    el += [Spacer(1, 10), Table([["", para(k, bold if k in ("Total", "Balance due") else P), para(fmt(v, cur), ParagraphStyle("z", parent=RIGHT, fontName="BodyBold") if k in ("Total", "Balance due") else RIGHT)]
                                 for k, v in s], colWidths=[84 * mm, 50 * mm, 40 * mm], style=[("LINEABOVE", (1, -3), (-1, -3), 0.6, GOLD)])]
    if any(p["is_demo"] for p in r["payments"]):
        el += [Spacer(1, 6), para("This booking includes demo payments. They are not real transactions.", SMALL)]
    c = db.setting("cancellation_policy", {})
    el += [Spacer(1, 10), para(f"Free cancellation up to {c.get('free_days', 3)} days before arrival. Later cancellations are charged {c.get('late_fee_percent', 50)}% of the total.", SMALL)]
    doc.build(el, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()

def report_pdf(title, period, columns, rows, summary):
    size = landscape(A4)
    buf, doc, frame = _doc(title, size)
    el = [para(title, H1), para(period, SMALL), Spacer(1, 6)]
    if summary:
        el += [_table([[para(k, HEAD) for k, _ in summary], [para(v) for _, v in summary]], [261 * mm / len(summary)] * len(summary)), Spacer(1, 10)]
    if rows:
        numeric = [c.get("type") in ("money", "int", "percent") for c in columns]
        weights = [c.get("weight", 0.8 if n else 1.3) for c, n in zip(columns, numeric)]
        data = [[para(c["label"], ParagraphStyle("h", parent=HEAD, alignment=2 if n else 0)) for c, n in zip(columns, numeric)]]
        for r in rows:
            data.append([para(display(r.get(c["key"]), c.get("type")), RIGHT if n else P) for c, n in zip(columns, numeric)])
        el.append(_table(data, [261 * mm * w / sum(weights) for w in weights]))
    else:
        el.append(para("No records for this period."))
    doc.build(el, onFirstPage=frame, onLaterPages=frame)
    return buf.getvalue()

def display(v, t=None):
    if v is None:
        return ""
    if t == "money":
        return fmt(v)
    if t == "percent":
        return f"{float(v):.1f}%"
    if hasattr(v, "strftime") and hasattr(v, "year"):
        return v.strftime("%d %b %Y")
    if isinstance(v, bool):
        return "Yes" if v else "No"
    return str(v)
