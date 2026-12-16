"""Write fake invoice PDFs to samples/ for testing the extractor.

All companies, numbers and tax ids are made up. One invoice has a total that
doesn't match subtotal + VAT, so the review flag can be checked.
No dependencies: the PDFs are written by hand with a built-in font.

Usage:
    python scripts/make_samples.py
"""

from pathlib import Path

INVOICES = [
    ("invoice-01.pdf", [
        "ORNEK YAZILIM LTD. STI.", "Vergi No: 1234567890", "",
        "FATURA", "Fatura No: ORN2026000123", "Tarih: 03.12.2026", "",
        "Web sitesi bakim hizmeti (Aralik)      10.000,00 TL",
        "Ara Toplam:                            10.000,00 TL",
        "KDV %20:                                2.000,00 TL",
        "Genel Toplam:                          12.000,00 TL",
    ]),
    ("invoice-02.pdf", [
        "Northwind Cloud GmbH", "VAT ID: DE999999999", "",
        "INVOICE", "Invoice #: NW-88412", "Date: 2026-11-28", "",
        "Cloud hosting, November           420.00 EUR",
        "Subtotal:                         420.00 EUR",
        "VAT 19%:                           79.80 EUR",
        "Total due:                        499.80 EUR",
    ]),
    ("invoice-03-bad-total.pdf", [
        "DENEME KIRTASIYE A.S.", "Vergi No: 9876543210", "",
        "FATURA", "Fatura No: DKA-2026-0457", "Tarih: 10.12.2026", "",
        "Ofis malzemesi                          1.500,00 TL",
        "Ara Toplam:                             1.500,00 TL",
        "KDV %20:                                  300,00 TL",
        "Genel Toplam:                           1.850,00 TL",
    ]),
]


def pdf_bytes(lines: list[str]) -> bytes:
    def esc(s: str) -> str:
        return s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    text = ["BT", "/F1 11 Tf", "14 TL", "60 780 Td"]
    for line in lines:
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
    for name, lines in INVOICES:
        (target / name).write_bytes(pdf_bytes(lines))
        print(target / name)


if __name__ == "__main__":
    main()
