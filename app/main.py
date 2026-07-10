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
