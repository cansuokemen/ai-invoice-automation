# ai-invoice-automation

Extracts fields from PDF invoices with an LLM, validates them against a schema and writes them to a spreadsheet. An n8n workflow triggers it from email or a watched folder; low-confidence results go to a human-review step.

## Status

Work in progress.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env               # then put your key in .env (git ignores it)
set -a; . ./.env; set +a           # load it into this shell
.venv/bin/python src/extract.py samples/*.pdf -o output/invoices.csv
```

Each row of the CSV has `needs_review`: set when a required field is missing or `subtotal + vat != total`.

## Plan

- [ ] Core: PDF → text → LLM → schema-validated JSON → CSV
- [ ] Eval: field-level accuracy on a labelled sample set
- [ ] n8n workflow: trigger → extractor service → sheet, with human review
- [ ] Architecture diagram and demo GIF
