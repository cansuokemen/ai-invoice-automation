"""Write fake invoice PDFs and their expected values to samples/.

All companies, numbers and tax ids are made up. The expected values come from
the same data that draws each PDF, so samples/expected.json is the eval set's
ground truth. Some invoices are broken on purpose (wrong total, missing number)
to check the review flag.
No dependencies: the PDFs are written by hand with a built-in font.

Usage:
    python scripts/make_samples.py
"""

import json
from datetime import date
from pathlib import Path

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

# printed_total differs from subtotal + vat when the invoice itself is wrong.
INVOICES = [
    dict(file="invoice-01.pdf", style="tr", vendor_name="ORNEK YAZILIM LTD. STI.", vendor_tax_id="1234567890",
         invoice_number="ORN2026000123", invoice_date=date(2026, 12, 3), currency="TRY",
         items=[("Web sitesi bakim hizmeti (Aralik)", 10000.00)], vat_rate=20),
    dict(file="invoice-02.pdf", style="en", vendor_name="Northwind Cloud GmbH", vendor_tax_id="DE999999999",
         invoice_number="NW-88412", invoice_date=date(2026, 11, 28), currency="EUR",
         items=[("Cloud hosting, November", 420.00)], vat_rate=19),
    dict(file="invoice-03-bad-total.pdf", style="tr", vendor_name="DENEME KIRTASIYE A.S.", vendor_tax_id="9876543210",
         invoice_number="DKA-2026-0457", invoice_date=date(2026, 12, 10), currency="TRY",
         items=[("Ofis malzemesi", 1500.00)], vat_rate=20, printed_total=1850.00),
    dict(file="invoice-04.pdf", style="tr", vendor_name="KARADENIZ LOJISTIK A.S.", vendor_tax_id="4567890123",
         invoice_number="KRL2026001988", invoice_date=date(2026, 10, 15), currency="TRY",
         items=[("Nakliye Istanbul-Trabzon", 18250.00), ("Sigorta bedeli", 750.00), ("Yukleme hizmeti", 1200.00)],
         vat_rate=20),
    dict(file="invoice-05.pdf", style="en", vendor_name="Bluebird Design Studio LLC", vendor_tax_id="US-84-1234567",
         invoice_number="BB-2026-117", invoice_date=date(2026, 9, 2), currency="USD",
         items=[("Logo design", 1200.00), ("Brand guideline document", 800.00)], vat_rate=0),
    dict(file="invoice-06.pdf", style="tr", vendor_name="ANADOLU GIDA SAN. TIC. LTD. STI.", vendor_tax_id="3216549870",
         invoice_number="AGS2026004410", invoice_date=date(2026, 11, 7), currency="TRY",
         items=[("Kuru gida kolisi x 40", 24800.00)], vat_rate=10),
    dict(file="invoice-07-no-number.pdf", style="tr", vendor_name="YILDIZ ELEKTRIK MUH.", vendor_tax_id="7418529630",
         invoice_number=None, invoice_date=date(2026, 12, 1), currency="TRY",
         items=[("Pano bakimi", 3400.00), ("Kablo degisimi", 1100.00)], vat_rate=20),
    dict(file="invoice-08.pdf", style="en", vendor_name="Fjord Analytics AS", vendor_tax_id="NO912345678MVA",
         invoice_number="FA-0042", invoice_date=date(2026, 8, 31), currency="EUR",
         items=[("Data pipeline consulting, 12 h", 1440.00), ("Dashboard setup", 560.00)], vat_rate=25),
    dict(file="invoice-09.pdf", style="tr", vendor_name="MAVI DENIZ OTELCILIK A.S.", vendor_tax_id="1597534862",
         invoice_number="MDO2026000876", invoice_date=date(2026, 7, 19), currency="TRY",
         items=[("Konaklama 3 gece", 13500.00), ("Toplanti salonu", 4000.00)], vat_rate=10),
    dict(file="invoice-10-bad-total.pdf", style="en", vendor_name="Copperline Print Ltd", vendor_tax_id="GB123456789",
         invoice_number="CP-55120", invoice_date=date(2026, 11, 20), currency="GBP",
         items=[("Business cards x 500", 95.00), ("Flyers x 1000", 180.00)], vat_rate=20, printed_total=300.00),
]


def money(amount: float, style: str) -> str:
    s = f"{amount:,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".") if style == "tr" else s


def amounts(inv: dict) -> tuple[float, float, float]:
    subtotal = round(sum(price for _, price in inv["items"]), 2)
    vat = round(subtotal * inv["vat_rate"] / 100, 2)
    return subtotal, vat, inv.get("printed_total", round(subtotal + vat, 2))


def lines(inv: dict) -> list[str]:
    tr = inv["style"] == "tr"
    cur = "TL" if inv["currency"] == "TRY" else inv["currency"]
    subtotal, vat, total = amounts(inv)
    d = inv["invoice_date"]

    def row(label: str, amount: float) -> str:
        value = f"{money(amount, inv['style'])} {cur}"
        return f"{label:<36}{value:>18}"

    out = [inv["vendor_name"], f"{'Vergi No' if tr else 'Tax ID'}: {inv['vendor_tax_id']}", "",
           "FATURA" if tr else "INVOICE"]
    if inv["invoice_number"]:
        out.append(f"{'Fatura No' if tr else 'Invoice #'}: {inv['invoice_number']}")
    out += [f"Tarih: {d:%d.%m.%Y}" if tr else f"Date: {MONTHS[d.month - 1]} {d.day}, {d.year}", ""]
    out += [row(desc, price) for desc, price in inv["items"]]
    out += ["", row("Ara Toplam:" if tr else "Subtotal:", subtotal),
            row(f"KDV %{inv['vat_rate']}:" if tr else f"VAT {inv['vat_rate']}%:", vat),
            row("Genel Toplam:" if tr else "Total due:", total)]
    return out


def expected(inv: dict) -> dict:
    subtotal, vat, total = amounts(inv)
    return {"vendor_name": inv["vendor_name"], "vendor_tax_id": inv["vendor_tax_id"],
            "invoice_number": inv["invoice_number"], "invoice_date": inv["invoice_date"].isoformat(),
            "currency": inv["currency"], "subtotal": subtotal, "vat_amount": vat, "total": total,
            "needs_review": inv["invoice_number"] is None or abs(subtotal + vat - total) > 0.02}


def pdf_bytes(text_lines: list[str]) -> bytes:
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text = ["BT", "/F1 10 Tf", "14 TL", "50 790 Td"]
    for line in text_lines:
        text += [f"({esc(line)}) Tj", "T*"]
    text.append("ET")
    stream = "\n".join(text).encode("latin-1")

    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Courier >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + obj + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return bytes(out)


def main() -> None:
    target = Path(__file__).resolve().parent.parent / "samples"
    target.mkdir(exist_ok=True)
    for inv in INVOICES:
        (target / inv["file"]).write_bytes(pdf_bytes(lines(inv)))
    truth = {inv["file"]: expected(inv) for inv in INVOICES}
    (target / "expected.json").write_text(json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(INVOICES)} invoices + expected.json -> {target}")


if __name__ == "__main__":
    main()
