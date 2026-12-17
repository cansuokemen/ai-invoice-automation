# ai-invoice-automation

**English** · [Türkçe](README.tr.md)

Reads PDF invoices, pulls out the fields and flags the ones that don't add up, so a person checks only the problem invoices instead of typing every one into a spreadsheet.

![The web app: three sample invoices are read, two are flagged with the reason, the missing invoice number is filled in and the invoice is approved after a re-check](docs/web-app.gif)

<sub>Screenshots of the running app; the reading wait was stretched so it shows.</sub>

**In short**

- **Use:** drop PDFs on a web page (works on a phone too). Vendor, tax ID, invoice number, date, currency and amounts are read by Claude.
- **Checks:** a missing field or subtotal + VAT ≠ total puts the invoice in "Needs review" with the reason. Fix it in place and it is checked again; export everything as CSV.
- **Measured:** 80 / 80 fields and 10 / 10 invoices correct on a 10-invoice test set ([details](#evaluation)).
- **Unattended mode:** the same engine runs in n8n, sorting PDFs from an inbox folder into `approved/` and `review/`.
- **Built with:** Python, FastAPI, Pydantic, Claude API, n8n, Docker, plain HTML/JS, pytest.

## Web app

Open http://localhost:8000 after `docker compose up` ([Run](#run)). Drop PDFs (or tap to pick them on a phone); each one is read, checked and shown as a card. Flagged invoices say why, and their fields can be fixed in place: saving sends them to `POST /validate`, which applies the same rules again. **Accept as is** overrides a flag, **Download CSV** exports everything with its status and whether a person changed it. **Try three sample invoices** loads fake invoices for a quick look.

<img src="docs/web-app-phone.png" width="400" alt="The web app on an Android phone: one invoice flagged because subtotal plus VAT doesn't equal the total">

<sub>Android emulator, Chrome. Results stay in the browser (localStorage); PDFs are not stored anywhere.</sub>

## Unattended mode (n8n)

An n8n workflow watches an inbox folder and calls the same extractor as an HTTP service; each invoice lands as JSON in `approved/` or `review/`.

![Two invoices dropped into the inbox; n8n routes the consistent one to approved/ and the one whose total doesn't add up to review/](docs/demo.gif)

<sub>Recorded from the running pipeline with `scripts/make_demo_gif.py`; every line is real output, only the wait is shortened.</sub>

## Architecture

```mermaid
flowchart TB
    inbox[/"files/inbox/*.pdf"/]
    subgraph compose ["docker compose"]
        trigger["n8n: folder trigger, read file"]
        api["extractor (FastAPI)<br/>PDF only, 10 MB max"]
        rules["rules: required fields,<br/>subtotal + VAT = total"]
        route{"n8n: needs_review?"}
    end
    claude[("Claude API")]

    inbox --> trigger
    trigger -->|"POST /extract"| api
    api -->|"PDF as document"| claude
    claude -->|"fields, parsed into the schema"| rules
    rules -->|"JSON + needs_review"| route
    route -->|no| approved[/"files/approved/*.json"/]
    route -->|yes| review[/"files/review/*.json"/]
```


## What it does

- **Extraction:** the PDF goes to Claude as a document; the reply is parsed into a Pydantic schema (vendor, tax id, invoice number, date, currency, subtotal, VAT, total). Turkish and English layouts, `10.000,00 TL` style amounts and `03.12.2026` style dates are handled without extra parsing code.
- **Validation:** an invoice is flagged for review when a required field is missing or `subtotal + VAT != total`. The model is told to return null instead of guessing.
- **Web app:** plain HTML/CSS/JS served by the same FastAPI app; no build step. Uploads run two at a time; text cells in the CSV are guarded against spreadsheet formula injection.
- **Service:** `POST /extract` rejects non-PDFs (415) and files over 10 MB (413); API failures return 502 instead of a fake result.
- **Workflow:** n8n folder trigger → extractor → IF → JSON file in `approved/` or `review/`.

## Evaluation

`samples/` holds 10 fake invoices (Turkish and English; TRY, EUR, USD, GBP; 0–25% VAT; two with a wrong total, one with no invoice number). Their expected values in `samples/expected.json` come from the same data that draws the PDFs.

| Metric | Result |
|---|---|
| Field accuracy | 80 / 80 (100%) |
| Documents fully correct | 10 / 10 |
| Review flag correct | 10 / 10 |

These are clean, machine-generated PDFs, so the set measures the pipeline and the validation logic more than the model's limits. Scanned or messy real invoices would be the next, harder test.

## Run

Needs Python 3.12+, Docker and an Anthropic API key.

```bash
cp .env.example .env               # put your key in .env (git ignores it)
```

**Whole pipeline (n8n + extractor):**

```bash
docker compose up -d --build            # web app: http://localhost:8000
docker compose exec n8n n8n import:workflow --input=/workflows/invoice-pipeline.json
docker compose exec n8n n8n publish:workflow --id=invoicePipeline01
docker compose restart n8n
cp samples/invoice-01.pdf files/inbox/   # result appears in files/approved/ within seconds
```

The n8n editor is at http://localhost:5678 (bound to this machine only). n8n disables its folder trigger by default; `docker-compose.yml` re-enables only that node and limits n8n's file access to `files/`.

**Extractor and eval without Docker:**

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
set -a; . ./.env; set +a
.venv/bin/python scripts/make_samples.py          # regenerate samples + expected.json
.venv/bin/python src/extract.py samples/*.pdf -o output/invoices.csv
.venv/bin/python src/eval.py output/invoices.csv samples/expected.json
.venv/bin/uvicorn service:app --app-dir src --port 8000   # web app alone
```

**Tests** (offline, the Claude call is replaced):

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

## Layout

```
src/extract.py        extraction + validation, CLI that writes a CSV
src/service.py        FastAPI: web app, /extract, /validate
src/web/              the web app (index.html, app.js, app.css)
src/eval.py           scores a CSV against expected.json
scripts/make_samples.py  fake invoices + ground truth
scripts/make_demo_gif.py records the running pipeline into docs/demo.gif (needs requirements-dev.txt)
tests/                service tests (pytest)
n8n/invoice-pipeline.json  the workflow
docker-compose.yml    extractor + n8n
```

## Next

- [ ] Email trigger (IMAP) next to the folder trigger
- [ ] Write approved invoices to a spreadsheet instead of JSON files
- [ ] Harder eval set: scanned and real-world layouts
