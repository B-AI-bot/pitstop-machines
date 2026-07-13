import json
import os
import re
import sys
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

CURRENCY_SYMBOLS = {"EUR": "EUR ", "USD": "$", "GBP": "GBP "}
GREEN = RGBColor(0x1A, 0x3A, 0x2A)
GREY = RGBColor(0x88, 0x88, 0x88)
LIGHT_GREY = RGBColor(0xCC, 0xCC, 0xCC)


def decimal_value(value: object, default: str = "0") -> Decimal:
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def money(value: Decimal) -> str:
    return f"{value.quantize(Decimal('0.01')):,.2f}"


def currency_symbol(currency: str) -> str:
    return CURRENCY_SYMBOLS.get(currency.upper(), f"{currency} ")


def parse_net_days(payment_terms: str) -> int:
    match = re.search(r"Net\s+(\d+)", payment_terms, re.IGNORECASE)
    return int(match.group(1)) if match else 30


def display_date(value: str) -> str:
    return date.fromisoformat(value).strftime("%B %d, %Y")


def add_run(paragraph, text: str, *, bold=False, size=None, color=None, italic=False):
    run = paragraph.add_run(text)
    run.bold = bold
    run.italic = italic
    if size:
        run.font.size = size
    if color:
        run.font.color.rgb = color
    run.font.name = "Calibri"
    return run


def set_cell_shading(cell, color_hex: str) -> None:
    tc_pr = cell._element.get_or_add_tcPr()
    elem = tc_pr.makeelement(qn("w:shd"), {qn("w:fill"): color_hex, qn("w:val"): "clear"})
    tc_pr.append(elem)


def set_table_borders(table) -> None:
    tbl = table._element
    tbl_pr = tbl.tblPr if tbl.tblPr is not None else tbl.makeelement(qn("w:tblPr"), {})
    borders = tbl_pr.makeelement(qn("w:tblBorders"), {})
    for name in ["top", "left", "bottom", "right", "insideH", "insideV"]:
        border = borders.makeelement(
            qn(f"w:{name}"),
            {
                qn("w:val"): "single",
                qn("w:sz"): "4",
                qn("w:space"): "0",
                qn("w:color"): "CCCCCC",
            },
        )
        borders.append(border)
    tbl_pr.append(borders)


def line_amount(line: dict) -> Decimal:
    if line.get("amount") is not None:
        return decimal_value(line["amount"])
    return decimal_value(line.get("quantity", 1)) * decimal_value(line["unit_price"])


def build_invoice(payload: dict, output_path: Path) -> None:
    entity = payload["from"]
    client = payload["to"]
    currency = payload.get("currency", "USD")
    payment_terms = payload.get("payment_terms", "Net 15")
    sym = currency_symbol(currency)

    doc = Document()
    for section in doc.sections:
        section.top_margin = Cm(2)
        section.bottom_margin = Cm(2)
        section.left_margin = Cm(2.5)
        section.right_margin = Cm(2.5)

    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(10)
    style.paragraph_format.space_after = Pt(4)

    paragraph = doc.add_paragraph()
    add_run(paragraph, entity["name"], bold=True, size=Pt(18), color=GREEN)

    paragraph = doc.add_paragraph()
    add_run(paragraph, "INVOICE", bold=True, size=Pt(28), color=GREEN)

    meta_table = doc.add_table(rows=0, cols=2)
    meta_table.columns[0].width = Cm(8)
    meta_table.columns[1].width = Cm(8)
    row = meta_table.add_row()

    left = row.cells[0]
    left.text = ""
    paragraph = left.paragraphs[0]
    add_run(paragraph, "BILL TO", bold=True, size=Pt(9), color=GREY)
    paragraph = left.add_paragraph()
    add_run(paragraph, client["company"], bold=True, size=Pt(11))
    paragraph = left.add_paragraph()
    add_run(paragraph, f"Attn: {client['attention']}", size=Pt(10))
    for address_line in client["address_lines"]:
        paragraph = left.add_paragraph()
        add_run(paragraph, address_line, size=Pt(10))

    right = row.cells[1]
    right.text = ""
    details = [("Invoice Number:", payload["invoice_number"])]
    issue_date = payload.get("issue_date")
    if issue_date:
        invoice_day = date.fromisoformat(issue_date)
        details.append(("Invoice Date:", display_date(issue_date)))
        details.append(
            (
                "Due Date:",
                (invoice_day + timedelta(days=parse_net_days(payment_terms))).strftime("%B %d, %Y"),
            )
        )
    details.append(("Payment Terms:", payment_terms))
    for label, value in details:
        paragraph = right.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        add_run(paragraph, label + " ", bold=True, size=Pt(10), color=GREY)
        add_run(paragraph, value, size=Pt(10))

    doc.add_paragraph()

    table = doc.add_table(rows=1, cols=4)
    table.columns[0].width = Cm(9)
    table.columns[1].width = Cm(2)
    table.columns[2].width = Cm(3)
    table.columns[3].width = Cm(3)
    set_table_borders(table)
    for idx, header in enumerate(["Description", "Qty", "Unit Price", "Amount"]):
        cell = table.rows[0].cells[idx]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        run = add_run(paragraph, header, bold=True, size=Pt(9))
        run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        set_cell_shading(cell, "1A3A2A")
        if idx > 0:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT

    subtotal = Decimal("0")
    for line in payload["lines"]:
        qty = decimal_value(line.get("quantity", 1))
        unit_price = decimal_value(line["unit_price"])
        amount = line_amount(line)
        subtotal += amount

        row = table.add_row()
        cell = row.cells[0]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        add_run(paragraph, line["description"], bold=True, size=Pt(10))
        if line.get("detail"):
            paragraph = cell.add_paragraph()
            add_run(paragraph, line["detail"], size=Pt(9), color=RGBColor(0x66, 0x66, 0x66))

        for idx, value in [
            (1, str(qty.normalize())),
            (2, f"{sym}{money(unit_price)}"),
            (3, f"{sym}{money(amount)}"),
        ]:
            cell = row.cells[idx]
            cell.text = ""
            paragraph = cell.paragraphs[0]
            paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            add_run(paragraph, value, bold=idx == 3, size=Pt(10))

    doc.add_paragraph()

    totals_table = doc.add_table(rows=0, cols=2)
    totals_table.columns[0].width = Cm(12)
    totals_table.columns[1].width = Cm(4)
    totals_table.alignment = WD_TABLE_ALIGNMENT.RIGHT
    for label, value, bold in [
        ("Subtotal", f"{sym}{money(subtotal)}", False),
        ("Tax", "N/A", False),
        ("TOTAL DUE", f"{sym}{money(subtotal)}", True),
    ]:
        row = totals_table.add_row()
        cell = row.cells[0]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        add_run(paragraph, label, bold=bold, size=Pt(11) if bold else Pt(10))
        cell = row.cells[1]
        cell.text = ""
        paragraph = cell.paragraphs[0]
        paragraph.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        add_run(
            paragraph,
            value,
            bold=bold,
            size=Pt(14) if bold else Pt(10),
            color=GREEN if bold else None,
        )

    doc.add_paragraph()
    paragraph = doc.add_paragraph()
    add_run(paragraph, payload.get("tax_note", "No tax applicable"), size=Pt(9), color=GREY)

    payment_details = payload.get("payment_details")
    if payment_details:
        doc.add_paragraph()
        paragraph = doc.add_paragraph()
        add_run(paragraph, "PAYMENT DETAILS", bold=True, size=Pt(11), color=GREEN)
        for label, value in [
            ("Method:", payment_details.get("method", "Wire Transfer")),
            ("Bank:", payment_details.get("bank")),
            ("Beneficiary:", payment_details.get("beneficiary")),
            ("Routing Number:", payment_details.get("routing_number")),
            ("Account Number:", payment_details.get("account_number")),
        ]:
            if value:
                paragraph = doc.add_paragraph()
                add_run(paragraph, label + " ", bold=True, size=Pt(10))
                add_run(paragraph, value, size=Pt(10))
        if payment_details.get("notes"):
            paragraph = doc.add_paragraph()
            add_run(paragraph, payment_details["notes"], size=Pt(9), color=GREY)

    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run(paragraph, "-" * 60, color=LIGHT_GREY)

    paragraph = doc.add_paragraph()
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_run(paragraph, entity["name"], bold=True, size=Pt(9), color=GREEN)
    footer_parts = [value for value in [entity.get("email"), entity.get("website")] if value]
    if footer_parts:
        add_run(paragraph, "  |  " + "  |  ".join(footer_parts), size=Pt(9), color=GREY)
    if entity.get("tagline"):
        paragraph = doc.add_paragraph()
        paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_run(paragraph, entity["tagline"], size=Pt(8), color=RGBColor(0xAA, 0xAA, 0xAA))

    doc.save(output_path)


def main() -> int:
    payload = json.load(sys.stdin)
    artifact_dir = Path(os.environ["PITSTOP_ARTIFACT_DIR"])
    artifact_dir.mkdir(parents=True, exist_ok=True)
    build_invoice(payload, artifact_dir / "invoice.docx")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
