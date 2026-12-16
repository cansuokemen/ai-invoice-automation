"""Extract invoice fields from PDF files with Claude and write them to a CSV.

Each PDF is sent to Claude as a document; the reply is parsed into the Invoice
schema. Results whose numbers don't add up are flagged for human review instead
of being trusted.

Requires ANTHROPIC_API_KEY in the environment (see .env.example).

Usage:
    python src/extract.py samples/*.pdf -o output/invoices.csv
"""

import argparse
import base64
import csv
import sys
from datetime import date
from pathlib import Path

import anthropic
from pydantic import BaseModel, Field

MODEL = "claude-sonnet-5"
TOTAL_TOLERANCE = 0.02  # currency units; absorbs rounding on the invoice itself

PROMPT = """Extract the invoice fields from this document.
Use the values exactly as printed. Amounts are plain numbers without currency symbols
or thousands separators. If a field is not on the document, return null for it;
do not guess."""


class Invoice(BaseModel):
    vendor_name: str | None = Field(description="Name of the company that issued the invoice")
    vendor_tax_id: str | None = Field(description="Issuer's tax number (VKN/TCKN or VAT id)")
    invoice_number: str | None
    invoice_date: date | None
    currency: str | None = Field(description="ISO 4217 code, e.g. TRY, EUR, USD")
    subtotal: float | None = Field(description="Total before VAT")
    vat_amount: float | None
    total: float | None = Field(description="Amount payable including VAT")


FIELDS = list(Invoice.model_fields)
CSV_COLUMNS = ["file", *FIELDS, "needs_review", "review_reason"]


def review_reason(inv: Invoice) -> str:
    """Return why a human should check this invoice, or '' if it looks consistent."""
    missing = [f for f in ("vendor_name", "invoice_number", "invoice_date", "total") if getattr(inv, f) is None]
    if missing:
        return "missing: " + ", ".join(missing)
    if inv.subtotal is not None and inv.vat_amount is not None:
        if abs(inv.subtotal + inv.vat_amount - inv.total) > TOTAL_TOLERANCE:
            return "subtotal + vat != total"
    return ""


def extract(client: anthropic.Anthropic, pdf: bytes) -> Invoice:
    data = base64.standard_b64encode(pdf).decode("ascii")
    response = client.messages.parse(
        model=MODEL,
        max_tokens=4096,
        messages=[{
            "role": "user",
            "content": [
                {"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": data}},
                {"type": "text", "text": PROMPT},
            ],
        }],
        output_format=Invoice,
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("model declined the document")
    if response.stop_reason == "max_tokens" or response.parsed_output is None:
        raise RuntimeError(f"no complete result (stop_reason={response.stop_reason})")
    return response.parsed_output


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("pdfs", nargs="+", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("output/invoices.csv"))
    args = parser.parse_args()

    client = anthropic.Anthropic()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    failures = 0

    with args.output.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for pdf in args.pdfs:
            try:
                inv = extract(client, pdf.read_bytes())
            except (anthropic.APIError, RuntimeError) as exc:
                # One bad file shouldn't stop the batch; it lands in the CSV for review.
                failures += 1
                print(f"FAIL {pdf.name}: {exc}", file=sys.stderr)
                writer.writerow({"file": pdf.name, "needs_review": True, "review_reason": f"error: {exc}"})
                continue
            reason = review_reason(inv)
            writer.writerow({"file": pdf.name, **inv.model_dump(), "needs_review": bool(reason), "review_reason": reason})
            print(f"{'REVIEW' if reason else 'OK':6} {pdf.name} {reason}")

    print(f"\n{len(args.pdfs)} file(s), {failures} failed -> {args.output}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
