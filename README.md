# ai-invoice-automation

Extracts fields from PDF invoices with an LLM, validates them against a schema and routes them: consistent invoices are approved, the rest go to human review. An n8n workflow watches an inbox folder and calls the extractor as an HTTP service.

![Two invoices dropped into the inbox; n8n routes the consistent one to approved/ and the one whose total doesn't add up to review/](docs/demo.gif)

<sub>Recorded from the running pipeline with `scripts/make_demo_gif.py`; every line is real output, only the wait is shortened.</sub>

## Architecture

```mermaid
flowchart LR
    pdf(["PDF invoice"]) -->|dropped into| inbox[/"files/inbox/"/]

    subgraph compose ["docker compose"]
        direction LR
        subgraph n8n ["n8n workflow"]
            direction TB
            trigger["Folder trigger"] --> read["Read file"]
            read --> post["HTTP POST /extract"]
            post --> check{"needs_review?"}
        end
        subgraph svc ["extractor (FastAPI)"]
            direction TB
            guard["Checks: PDF only, 10 MB max"] --> llm["Claude: document in, schema out"]
            llm --> rules["Rules: required fields, subtotal + VAT = total"]
        end
    end

    inbox --> trigger
    post -->|multipart PDF| guard
    rules -->|JSON + needs_review| check
    llm <-->|Messages API| claude[("Anthropic API")]
    check -->|no| approved[/"files/approved/*.json"/]
    check -->|yes| review[/"files/review/*.json"/]
```


## What it does

- **Extraction:** the PDF goes to Claude as a document; the reply is parsed into a Pydantic schema (vendor, tax id, invoice number, date, currency, subtotal, VAT, total). Turkish and English layouts, `10.000,00 TL` style amounts and `03.12.2026` style dates are handled without extra parsing code.
- **Validation:** an invoice is flagged for review when a required field is missing or `subtotal + VAT != total`. The model is told to return null instead of guessing.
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
docker compose up -d --build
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
```

## Layout

```
src/extract.py        extraction + validation, CLI that writes a CSV
src/service.py        FastAPI wrapper used by n8n
src/eval.py           scores a CSV against expected.json
scripts/make_samples.py  fake invoices + ground truth
scripts/make_demo_gif.py records the running pipeline into docs/demo.gif (needs requirements-dev.txt)
n8n/invoice-pipeline.json  the workflow
docker-compose.yml    extractor + n8n
```

## Next

- [ ] Email trigger (IMAP) next to the folder trigger
- [ ] Write approved invoices to a spreadsheet instead of JSON files
- [ ] Harder eval set: scanned and real-world layouts
