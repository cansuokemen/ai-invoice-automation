"""HTTP service around the extractor: a web app for people, an API for n8n.

GET  /         the web app (src/web): drop PDFs, review and fix results
POST /extract  multipart form, field "file": a PDF invoice
               -> 200 {file, <invoice fields>, needs_review, review_reason}
POST /validate JSON invoice fields (e.g. after a person corrected them)
               -> 200 {needs_review, review_reason}, same rules as /extract
GET  /samples/<name>.pdf  the fake sample invoices
GET  /health   -> 200 {"status": "ok"}

Requires ANTHROPIC_API_KEY in the environment.

Usage:
    uvicorn service:app --app-dir src --host 0.0.0.0 --port 8000
"""

from pathlib import Path

import anthropic
from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.staticfiles import StaticFiles

from extract import Invoice, extract, review_reason

MAX_BYTES = 10 * 1024 * 1024  # well under the API's 32 MB request limit

app = FastAPI(title="ai-invoice-automation")
client = anthropic.Anthropic()


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/extract")
def extract_invoice(file: UploadFile) -> dict:
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "file is larger than 10 MB")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "file is not a PDF")
    try:
        inv = extract(client, data)
    except anthropic.APIError as exc:
        raise HTTPException(502, f"extraction failed: {exc}") from exc
    except RuntimeError as exc:
        raise HTTPException(422, str(exc)) from exc
    reason = review_reason(inv)
    return {"file": file.filename, **inv.model_dump(mode="json"), "needs_review": bool(reason), "review_reason": reason}



@app.post("/validate")
def validate_invoice(inv: Invoice) -> dict:
    reason = review_reason(inv)
    return {"needs_review": bool(reason), "review_reason": reason}


# Fake invoices for the web app's "try a sample" button.
app.mount("/samples", StaticFiles(directory=Path(__file__).parent.parent / "samples"), name="samples")
# Last, so the API routes above take precedence over static files.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "web", html=True), name="web")
