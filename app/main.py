from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from . import memory
from .drafting import draft_case
from .parser import parse_scorecard, parse_tfp, match_case
from .pdf_writer import make_bsc_appeal_pdf, make_client_review_pdf
from .settings import PROJECT_ROOT, UPLOADS_DIR, OUTPUTS_DIR

app = FastAPI(title="MWM BSC Appeal Assistant")
app.mount("/static", StaticFiles(directory=PROJECT_ROOT / "app" / "static"), name="static")
templates = Jinja2Templates(directory=PROJECT_ROOT / "app" / "templates")

memory.init_db()


def _safe_name(name: str) -> str:
    keep = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-_() []"
    return "".join(ch for ch in name if ch in keep).strip() or "uploaded.pdf"


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    history = memory.recent_generations(10)
    return templates.TemplateResponse(request=request, name="index.html", context={"history": history, "case": None})


@app.post("/generate", response_class=HTMLResponse)
async def generate(
    request: Request,
    scorecard_pdf: Annotated[UploadFile, File(description="BSC scorecard PDF")],
    tfp_pdf: Annotated[UploadFile, File(description="Related TFP PDF")],
):
    case_id = uuid.uuid4().hex[:12]
    upload_dir = UPLOADS_DIR / case_id
    output_dir = OUTPUTS_DIR / case_id
    upload_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    scorecard_path = upload_dir / _safe_name(scorecard_pdf.filename or "scorecard.pdf")
    tfp_path = upload_dir / _safe_name(tfp_pdf.filename or "tfp.pdf")

    with open(scorecard_path, "wb") as f:
        shutil.copyfileobj(scorecard_pdf.file, f)
    with open(tfp_path, "wb") as f:
        shutil.copyfileobj(tfp_pdf.file, f)

    scorecard = parse_scorecard(scorecard_path)
    tfp = parse_tfp(tfp_path)
    case = match_case(scorecard, tfp)
    case["id"] = case_id
    case = draft_case(case)

    bsc_pdf = output_dir / f"BSC_Appeal_Form_{case.get('policy_number','').replace('/','_') or case_id}.pdf"
    crf_pdf = output_dir / f"Client_Review_Form_{case.get('policy_number','').replace('/','_') or case_id}.pdf"
    make_bsc_appeal_pdf(case, bsc_pdf)
    make_client_review_pdf(case, crf_pdf)

    extraction_json = output_dir / "case_extraction.json"
    extraction_json.write_text(json.dumps(case, ensure_ascii=False, indent=2), encoding="utf-8")

    memory.save_generation(
        case_id,
        case,
        {
            "bsc_pdf": str(bsc_pdf.relative_to(PROJECT_ROOT)),
            "crf_pdf": str(crf_pdf.relative_to(PROJECT_ROOT)),
        },
    )
    history = memory.recent_generations(10)
    return templates.TemplateResponse(request=request, name="index.html", context={"history": history, "case": case, "case_id": case_id})


@app.get("/download/{case_id}/{doc_type}")
def download(case_id: str, doc_type: str):
    rows = [r for r in memory.recent_generations(200) if r["id"] == case_id]
    if not rows:
        return RedirectResponse("/")
    row = rows[0]
    if doc_type == "bsc":
        path = PROJECT_ROOT / row["bsc_pdf_path"]
        name = f"BSC Appeal Form - {row['client_name'] or case_id}.pdf"
    elif doc_type == "crf":
        path = PROJECT_ROOT / row["crf_pdf_path"]
        name = f"Client Review Form - {row['client_name'] or case_id}.pdf"
    elif doc_type == "json":
        path = OUTPUTS_DIR / case_id / "case_extraction.json"
        name = f"Case Extraction - {row['client_name'] or case_id}.json"
    else:
        return RedirectResponse("/")
    return FileResponse(path, media_type="application/octet-stream", filename=name)


@app.post("/save-lesson")
async def save_lesson(
    policy_number: Annotated[str, Form()] = "",
    client_name: Annotated[str, Form()] = "",
    original_appeal_text: Annotated[str, Form()] = "",
    corrected_appeal_text: Annotated[str, Form()] = "",
    original_crf_text: Annotated[str, Form()] = "",
    corrected_crf_text: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
):
    memory.add_lesson(
        policy_number or None,
        client_name or None,
        original_appeal_text or None,
        corrected_appeal_text or None,
        original_crf_text or None,
        corrected_crf_text or None,
        notes or None,
    )
    return RedirectResponse("/", status_code=303)


# Disposable sandbox-only integration check. Never merge this branch.
@app.on_event("startup")
def run_disposable_luna_provider_smoke():
    import threading
    def smoke():
        try:
            import io
            import re
            import tempfile
            from unittest.mock import patch
            from fastapi.testclient import TestClient
            from reportlab.pdfgen.canvas import Canvas
            from . import drafting

            def pdf(lines):
                buffer = io.BytesIO()
                doc = Canvas(buffer)
                text = doc.beginText(55, 780)
                for line in lines:
                    text.textLine(line)
                doc.drawText(text)
                doc.save()
                return buffer.getvalue()

            assert drafting.OPENAI_MODEL == "gpt-6-luna"
            assert drafting.OPENAI_API_KEY, "missing-sandbox-provider-key"
            rows = []
            def remember(case_id, case, paths):
                rows.append({"id": case_id, "client_name": "",
                             "bsc_pdf_path": paths["bsc_pdf"], "crf_pdf_path": paths["crf_pdf"]})
            score = pdf(["Measurement Quarter: Q1 2026", "Code and Name of Rep: D000000 SYNTHETIC EXAMPLE",
                         "000000/0000000011 Sample Plan Cat 1 Y",
                         "OBSERVATION 1: The limitations of the illustrated dividend yield were not documented."])
            tfp = pdf(["SYNTHETIC TEST DOCUMENT ONLY", "Policy 0000000011",
                       "Sample Plan. Dividend yields are not guaranteed."])
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                with patch.multiple(__name__, PROJECT_ROOT=root, UPLOADS_DIR=root / "uploads",
                                    OUTPUTS_DIR=root / "outputs"), patch.multiple(
                        memory, save_generation=remember, recent_generations=lambda n: rows
                ), patch.object(drafting, "similar_memory", return_value=[]):
                    client = TestClient(app)
                    out = client.post("/generate", files={
                        "scorecard_pdf": ("synthetic_scorecard.pdf", score, "application/pdf"),
                        "tfp_pdf": ("synthetic_tfp_0000000011.pdf", tfp, "application/pdf"),
                    })
                    assert out.status_code == 200, "generate-http-status"
                    match = re.search(r'href="(/download/[a-f0-9]+/json)"', out.text)
                    assert match, "generated-download-missing"
                    path = match.group(1)
                    data = client.get(path).json()
                    assert data["drafting_mode"] == "openai_style_guided", "model-draft-fell-back"
                    assert data["appeal_justification"].strip() and data["crf_wording"].strip() and data["observations"]
                    for kind in ("bsc", "crf"):
                        download = client.get(path.rsplit("/", 1)[0] + "/" + kind)
                        assert download.status_code == 200 and download.content.startswith(b"%PDF-")
            print("BSC_LUNA_SMOKE PASS: actual Luna drafting, both text fields and both PDF downloads", flush=True)
        except Exception as exc:
            allowed = {"missing-sandbox-provider-key", "generate-http-status", "generated-download-missing", "model-draft-fell-back"}
            label = str(exc) if str(exc) in allowed else type(exc).__name__
            print("BSC_LUNA_SMOKE FAIL: " + label, flush=True)
    threading.Thread(target=smoke, daemon=True).start()
