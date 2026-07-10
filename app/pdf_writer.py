from __future__ import annotations

import io
import os
import tempfile
from datetime import datetime
from pathlib import Path

import fitz  # PyMuPDF - used to add editable PDF form fields

from pypdf import PdfReader, PdfWriter
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas
from reportlab.lib.utils import simpleSplit

from .settings import BSC_TEMPLATE, CRF_TEMPLATE

PAGE_W, PAGE_H = A4


def _clean(s: object) -> str:
    if s is None:
        return ""
    return str(s).replace("\r", " ").replace("\n", " ").strip()


def _clean_multiline(s: object) -> str:
    if s is None:
        return ""
    text = str(s).replace("\r", "\n")
    # Keep paragraph breaks so continuation pages are readable.
    parts = []
    for para in text.split("\n"):
        para = " ".join(para.split())
        parts.append(para)
    out = "\n".join(parts)
    while "\n\n\n" in out:
        out = out.replace("\n\n\n", "\n\n")
    return out.strip()


def _draw_wrapped(c: canvas.Canvas, text: str, x: float, y_top: float, width: float, height: float,
                  font: str = "Helvetica", size: float = 9, leading: float | None = None) -> tuple[float, str]:
    """Draw within box. Returns (last_y, leftover_text). y_top is PDF coordinate from bottom."""
    if leading is None:
        leading = size * 1.22
    c.setFont(font, size)
    lines: list[str] = []
    for para in str(text).split("\n"):
        para = para.strip()
        if not para:
            lines.append("")
        else:
            lines.extend(simpleSplit(para, font, size, width))
    max_lines = int(height // leading)
    drawn = lines[:max_lines]
    leftover = lines[max_lines:]
    y = y_top
    for line in drawn:
        if line:
            c.drawString(x, y, line)
        y -= leading
    if leftover:
        # Recompose line-based leftover; good enough for continuation pages.
        return y, "\n".join(leftover)
    return y, ""






def _has_wrapped_leftover(text: str, width: float, height: float,
                          font: str = "Helvetica", size: float = 9, leading: float | None = None) -> bool:
    """Return True if wrapped text exceeds the given rectangular area."""
    if leading is None:
        leading = size * 1.22
    lines: list[str] = []
    for para in str(text).split("\n"):
        para = para.strip()
        if not para:
            lines.append("")
        else:
            lines.extend(simpleSplit(para, font, size, width))
    return len(lines) > int(height // leading)

def _draw_fitted_text(c: canvas.Canvas, text: str, x: float, y: float, width: float,
                      size: float = 9, font: str = "Helvetica", align: str = "left",
                      white_bg: bool = False, bg_pad: float = 1.5) -> None:
    """Draw single-line text inside a fixed field, shrinking if needed."""
    value = _clean(text)
    if not value:
        return
    draw_size = size
    while draw_size > 5.5 and c.stringWidth(value, font, draw_size) > width:
        draw_size -= 0.4
    if white_bg:
        c.setFillColorRGB(1, 1, 1)
        c.rect(x - bg_pad, y - 2, min(width, c.stringWidth(value, font, draw_size) + bg_pad * 2), draw_size + 5, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
    c.setFont(font, draw_size)
    if align == "center":
        c.drawCentredString(x + width / 2, y, value)
    elif align == "right":
        c.drawRightString(x + width, y, value)
    else:
        c.drawString(x, y, value)


def _draw_wrapped_with_bg(c: canvas.Canvas, text: str, x: float, y_top: float, width: float, height: float,
                          font: str = "Helvetica", size: float = 9, leading: float | None = None,
                          bg: bool = False) -> tuple[float, str]:
    if bg:
        c.setFillColorRGB(1, 1, 1)
        c.rect(x - 2, y_top - height + 2, width + 4, height + 4, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
    return _draw_wrapped(c, text, x, y_top, width, height, font=font, size=size, leading=leading)

def _overlay_pdf(page_size=A4) -> tuple[io.BytesIO, canvas.Canvas]:
    packet = io.BytesIO()
    c = canvas.Canvas(packet, pagesize=page_size)
    return packet, c


def _merge_overlay(base_page, overlay_stream: io.BytesIO):
    overlay_stream.seek(0)
    overlay_pdf = PdfReader(overlay_stream)
    overlay_page = overlay_pdf.pages[0]
    base_page.merge_page(overlay_page)
    return base_page


def _continuation_pdf(title: str, body: str, source_label: str = "", draw_body: bool = True) -> io.BytesIO:
    packet = io.BytesIO()
    c = canvas.Canvas(packet, pagesize=A4)
    c.setFont("Helvetica-Bold", 12)
    c.drawString(60, PAGE_H - 70, title)
    if source_label:
        c.setFont("Helvetica", 8)
        c.drawRightString(PAGE_W - 60, PAGE_H - 70, source_label)
    c.line(60, PAGE_H - 82, PAGE_W - 60, PAGE_H - 82)
    if draw_body:
        _draw_wrapped(c, body, 60, PAGE_H - 110, PAGE_W - 120, PAGE_H - 180, size=9, leading=11)
    c.save()
    packet.seek(0)
    return packet


def _observations_text(observations: list[str]) -> str:
    out = []
    for obs in observations:
        obs = " ".join(str(obs).split())
        # The official form has limited space for infraction details. Keep
        # the display concise and retain the full text in the extraction JSON.
        if len(obs) > 210:
            obs = obs[:207].rstrip() + "..."
        out.append(obs)
    return "\n".join(out)



def _rl_rect(x: float, y_bottom: float, width: float, height: float) -> "fitz.Rect":
    """Convert ReportLab bottom-left coordinates into PyMuPDF top-left coordinates."""
    return fitz.Rect(x, PAGE_H - (y_bottom + height), x + width, PAGE_H - y_bottom)


def _add_text_widget(
    page: "fitz.Page",
    name: str,
    value: object,
    rect: "fitz.Rect",
    fontsize: float = 9,
    multiline: bool = False,
    fill: tuple[float, float, float] | None = None,
) -> None:
    """Add an editable text field with a clean printable appearance."""
    w = fitz.Widget()
    w.field_name = name
    w.field_type = fitz.PDF_WIDGET_TYPE_TEXT
    w.rect = rect
    w.field_value = _clean_multiline(value) if multiline else _clean(value)
    w.text_font = "helv"
    w.text_fontsize = fontsize
    w.text_color = (0, 0, 0)
    if fill is not None:
        w.fill_color = fill
        w.border_color = fill
    w.border_width = 0
    w.text_format = 0  # left aligned
    if multiline:
        w.field_flags = fitz.PDF_TX_FIELD_IS_MULTILINE
    page.add_widget(w)


def _add_bsc_editable_fields(pdf_path: Path, case: dict, obs_text: str, appeal_text: str, continuation_needed: bool) -> None:
    """Turn generated BSC Appeal Form content into editable AcroForm fields."""
    tmp = Path(tempfile.mkstemp(suffix=".pdf")[1])
    doc = fitz.open(str(pdf_path))
    page = doc[0]
    prefix = f"bsc_{_clean(case.get('policy_number')).replace('/', '_') or 'case'}"

    # Header table fields.
    header_fields = [
        ("policy_number", case.get("policy_number"), 166, 646, 124, 16, 8.7),
        ("client_name", case.get("client_name"), 397, 646, 128, 16, 8.7),
        ("rep_name", case.get("rep_name"), 166, 622, 124, 16, 8.3),
        ("rep_code", case.get("rep_code"), 403, 622, 122, 16, 8.7),
        ("manager_name", case.get("manager_name"), 166, 598, 124, 16, 8.3),
        ("measurement_quarter", case.get("measurement_quarter"), 420, 598, 105, 16, 8.7),
        ("director_name", case.get("director_name"), 166, 574, 124, 16, 8.3),
        ("result_category", case.get("result_category"), 499, 574, 34, 16, 8.3),
    ]
    for field, value, x, y, w, h, size in header_fields:
        _add_text_widget(page, f"{prefix}_{field}", value, _rl_rect(x, y, w, h), fontsize=size)

    # Upper infraction/observation text box.
    _add_text_widget(
        page,
        f"{prefix}_observations",
        obs_text,
        _rl_rect(70, 416, 456, 122),
        fontsize=5.3,
        multiline=True,
    )

    # Appeal Justification text box. If there is a continuation page, page 1 keeps only the refer note,
    # and the full justification is editable on the continuation page.
    appeal_page1 = "Refer to page 2 for Appeal Justification continuation." if continuation_needed else appeal_text
    _add_text_widget(
        page,
        f"{prefix}_appeal_justification",
        appeal_page1,
        _rl_rect(70, 166, 456, 226),
        fontsize=7.6,
        multiline=True,
    )

    if continuation_needed and len(doc) > 1:
        cont_page = doc[1]
        _add_text_widget(
            cont_page,
            f"{prefix}_appeal_justification_continuation",
            appeal_text,
            fitz.Rect(58, 96, PAGE_W - 58, PAGE_H - 72),
            fontsize=8.6,
            multiline=True,
        )

    doc.need_appearances(True)
    doc.save(str(tmp), garbage=4, deflate=True)
    doc.close()
    os.replace(tmp, pdf_path)


def _add_crf_editable_fields(pdf_path: Path, case: dict, crf_text: str, continuation_needed: bool, today: str, tfp_date: str) -> None:
    """Turn generated Client Review Form content into editable AcroForm fields."""
    tmp = Path(tempfile.mkstemp(suffix=".pdf")[1])
    doc = fitz.open(str(pdf_path))
    page = doc[0]
    prefix = f"crf_{_clean(case.get('policy_number')).replace('/', '_') or 'case'}"
    rep = f"{_clean(case.get('rep_name'))} / {_clean(case.get('rep_code'))}".strip(" / ")

    # Top form fields. Rectangles are slightly taller than the typed text so the values sit neatly on the form lines.
    _add_text_widget(page, f"{prefix}_date_of_review", today, _rl_rect(223, 646, 70, 17), fontsize=8.8)
    _add_text_widget(page, f"{prefix}_client_name", case.get("client_name"), _rl_rect(393, 646, 136, 17), fontsize=8.8)
    _add_text_widget(page, f"{prefix}_policy_number", case.get("policy_number"), _rl_rect(205, 622, 88, 17), fontsize=8.8)
    _add_text_widget(page, f"{prefix}_rep_name_code", rep, _rl_rect(392, 622, 137, 17), fontsize=8.3)
    _add_text_widget(page, f"{prefix}_tfp_date", tfp_date, _rl_rect(429, 583.5, 84, 17), fontsize=8.3, fill=(1, 1, 1))

    crf_page1 = "Refer to attached Client Review Form rectification continuation page(s)." if continuation_needed else crf_text
    _add_text_widget(
        page,
        f"{prefix}_rectification_wording",
        crf_page1,
        _rl_rect(60, 316, 476, 220),
        fontsize=8.0,
        multiline=True,
    )

    # Names below signature lines. Actual signatures remain blank but name text is editable.
    _add_text_widget(page, f"{prefix}_policy_owner_name", case.get("client_name"), _rl_rect(62, 252, 190, 19), fontsize=7.8, fill=(1, 1, 1))
    _add_text_widget(page, f"{prefix}_rep_signature_name", rep, _rl_rect(62, 178, 230, 19), fontsize=7.8, fill=(1, 1, 1))
    _add_text_widget(page, f"{prefix}_supervisor_name", case.get("manager_name"), _rl_rect(62, 116, 190, 18), fontsize=7.8, fill=(1, 1, 1))

    if continuation_needed and len(doc) > 1:
        cont_page = doc[1]
        _add_text_widget(
            cont_page,
            f"{prefix}_rectification_wording_continuation",
            crf_text,
            fitz.Rect(58, 96, PAGE_W - 58, PAGE_H - 72),
            fontsize=8.6,
            multiline=True,
        )

    doc.need_appearances(True)
    doc.save(str(tmp), garbage=4, deflate=True)
    doc.close()
    os.replace(tmp, pdf_path)

def make_bsc_appeal_pdf(case: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(str(BSC_TEMPLATE))
    writer = PdfWriter()

    page1 = reader.pages[0]
    # Keep page 1 as the official template. All generated values are added as
    # editable AcroForm fields after the PDF is assembled.
    writer.add_page(page1)

    obs_text = _observations_text(case.get("observations") or [])
    appeal = _clean_multiline(case.get("appeal_justification"))
    continuation_needed = _has_wrapped_leftover(appeal, 452, 226, size=7.5, leading=8.6)

    if continuation_needed:
        cont_reader = PdfReader(_continuation_pdf(
            "Appeal Justification (Continuation)",
            appeal,
            _clean(case.get("policy_number")),
            draw_body=False,
        ))
        for p in cont_reader.pages:
            writer.add_page(p)

    # Page 2 official Appeal Outcome section left blank.
    if len(reader.pages) > 1:
        writer.add_page(reader.pages[1])

    with open(output_path, "wb") as f:
        writer.write(f)

    _add_bsc_editable_fields(output_path, case, obs_text, appeal, continuation_needed)
    return output_path

def make_client_review_pdf(case: dict, output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    reader = PdfReader(str(CRF_TEMPLATE))
    writer = PdfWriter()

    today = datetime.now().strftime("%d/%m/%Y")
    tfp_date = _clean((case.get("tfp_summary") or {}).get("date_signed")) or "[TO CONFIRM]"
    crf_text = _clean_multiline(case.get("crf_wording"))
    continuation_needed = _has_wrapped_leftover(crf_text, 472, 230, size=8.2, leading=9.6)

    # Keep the official template page. All generated values are added as editable fields.
    writer.add_page(reader.pages[0])
    if continuation_needed:
        cont_reader = PdfReader(_continuation_pdf(
            "Client Review Form - Rectification Details (Continuation)",
            crf_text,
            _clean(case.get("policy_number")),
            draw_body=False,
        ))
        for p in cont_reader.pages:
            writer.add_page(p)

    with open(output_path, "wb") as f:
        writer.write(f)

    _add_crf_editable_fields(output_path, case, crf_text, continuation_needed, today, tfp_date)
    return output_path

