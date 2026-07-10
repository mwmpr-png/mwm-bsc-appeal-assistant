from __future__ import annotations

import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import fitz
from pypdf import PdfReader


@dataclass
class ScorecardCase:
    policy_number: str
    plan_name: str
    result_category: str
    rectification_required: str
    observations: list[str]


def clean_text(text: str) -> str:
    replacements = {
        "\u201c": '"', "\u201d": '"', "\u2018": "'", "\u2019": "'",
        "\ufb01": "fi", "\ufb02": "fl", "\u2013": "-", "\u2014": "-",
        "\xa0": " ", "\r": "\n",
    }
    for a, b in replacements.items():
        text = text.replace(a, b)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_text(path: Path) -> str:
    parts: list[str] = []
    try:
        reader = PdfReader(str(path))
        for page in reader.pages:
            parts.append(page.extract_text() or "")
    except Exception:
        pass
    text = clean_text("\n".join(parts))
    # Some flattened TFP PDFs have better text through PyMuPDF.
    if len(text) < 1000:
        try:
            doc = fitz.open(path)
            text2 = "\n".join(page.get_text("text") for page in doc)
            if len(text2) > len(text):
                text = clean_text(text2)
        except Exception:
            pass
    return text


def extract_form_values(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    try:
        reader = PdfReader(str(path))
        fields = reader.get_fields() or {}
        for key, val in fields.items():
            raw = val.get('/V')
            if raw is None:
                continue
            s = str(raw).strip()
            if not s or s == "/Off":
                continue
            values[key] = s
    except Exception:
        pass
    return values


def find_first(values: dict[str, str], keys: list[str]) -> str:
    for k in keys:
        if k in values and values[k].strip() and values[k].strip() not in {"NA", "/Off"}:
            return values[k].replace("/", "").strip() if values[k].startswith("/") else values[k].strip()
    return ""


def parse_tfp(path: Path) -> dict[str, Any]:
    text = extract_text(path)
    fields = extract_form_values(path)
    filename = path.name

    client_name = find_first(fields, ["client_name", "Clientname", "Client Name", "Client 2"])
    fa_name = find_first(fields, ["fa_name", "FAname", "FA Name", "FA 2"])
    supervisor_name = find_first(fields, ["supervisor_name", "Name of Supervisor", "Supervisor Name"])
    risk_profile = find_first(fields, ["assigned_risk_profile", "5 Clients Risk Profile", "risk_profile", "S  L  JO"])
    product = find_first(fields, ["product_1", "Name of Products", "Product Name"])
    insurer = find_first(fields, ["insurer_1", "Company1"])
    fund = find_first(fields, ["fundmanager1", "assetclass1"])
    business_trail = find_first(fields, [
        "business_trail",
        "Business Trail and why was the products andor funds selected Cont If the client has any deviation from your recommendations please also note down the reason here Please include any factors which may significantly increase or decrease the clients income and expense  assets and liabilities in the next 12 months that may impact the clients affordability eg inheritance proceeds from the sale of a property or planning to purchase of a property",
    ])
    date_signed = find_first(fields, ["date_today", "Date167_af_date", "Date145_af_date", "Date23_af_client", "Date21_af_client_1", "date"])
    premium = find_first(fields, ["premiums_1", "fill_23"])
    age = find_first(fields, ["age", "Age Next Birthday ANB"])
    occupation = find_first(fields, ["occupation", "undefined_9"])
    retirement_shortfall = find_first(fields, ["retirement_shortfall"])
    retirement_amt = find_first(fields, ["retirement_amt"])

    # Fallback from file name / visible page text for flattened scans.
    if not client_name:
        m = re.search(r"Specially\s+for:.*?\n\s*([A-Z][A-Z ,.'-]{4,})\s+\n\s*CHUA", text, re.S)
        if m:
            client_name = " ".join(m.group(1).split())
        else:
            stem = re.sub(r"\s+tfp\s*-.*$", "", path.stem, flags=re.I)
            stem = re.sub(r"\s+TFP\s*-.*$", "", stem, flags=re.I)
            client_name = stem.strip()
    if not fa_name:
        m = re.search(r"Your FA Representative\(s\).*?\n\s*([A-Z][A-Z ]*IVAN|Ivan Chua Lye Kiat|CHUA LYE KIAT.*?)\s", text, re.S | re.I)
        if m:
            fa_name = " ".join(m.group(1).split())

    # Policy suffix is usually in the TFP filename and matches scorecard after slash.
    policy_suffixes = re.findall(r"\b\d{10}\b", filename + "\n" + text[:10000])
    policy_suffix = policy_suffixes[0] if policy_suffixes else ""

    return {
        "filename": filename,
        "text": text,
        "fields": fields,
        "client_name": client_name,
        "fa_name": fa_name,
        "supervisor_name": supervisor_name,
        "risk_profile": risk_profile,
        "product": product,
        "insurer": insurer,
        "fund": fund,
        "business_trail": business_trail,
        "date_signed": date_signed,
        "premium": premium,
        "age": age,
        "occupation": occupation,
        "retirement_shortfall": retirement_shortfall,
        "retirement_amt": retirement_amt,
        "policy_suffix": policy_suffix,
    }


def parse_scorecard(path: Path) -> dict[str, Any]:
    text = extract_text(path)
    rep_code = ""
    rep_name = ""
    supervisor = ""
    measurement_quarter = "Q1 2026"

    m = re.search(r"Measurement Quarter:\s*([^\n]+)", text, re.I)
    if m:
        qraw = m.group(1).strip()
        if "JANUARY" in qraw.upper() and "2026" in qraw:
            measurement_quarter = "Q1 2026"
        else:
            measurement_quarter = qraw
    m = re.search(r"Code and Name of Rep:\s*(D\d{6})\s+([^\n]+)", text, re.I)
    if m:
        rep_code = m.group(1).strip()
        rep_name = " ".join(m.group(2).strip().split())
    else:
        m = re.search(r"\b(D\d{6})\s+([A-Z][A-Z ]+)\s+Q\d\s+\d{4}", text)
        if m:
            rep_code = m.group(1)
            rep_name = " ".join(m.group(2).split())
    m = re.search(r"Supervisor/Organisation:\s*([^\n]+)", text, re.I)
    if m:
        supervisor = " ".join(m.group(1).strip().split())

    cases = parse_scorecard_cases(text)
    return {
        "filename": path.name,
        "text": text,
        "rep_code": rep_code,
        "rep_name": rep_name,
        "supervisor": supervisor,
        "measurement_quarter": measurement_quarter,
        "cases": [asdict(c) for c in cases],
    }


def parse_scorecard_cases(text: str) -> list[ScorecardCase]:
    # The table is extracted as sequence of policy id, plan, Cat, rectification flag, then observations.
    starts = [m for m in re.finditer(r"(?m)^\s*(\d{6}/\d{10})\s+(.+?)\s+(Cat\s*\d)\s+([YN])\s+", text)]
    cases: list[ScorecardCase] = []
    if not starts:
        # Looser fallback for no newlines.
        pattern = re.compile(r"(\d{6}/\d{10})\s+(.+?)\s+(Cat\s*\d)\s+([YN])\s+(.*?)(?=\d{6}/\d{10}\s+|INITIAL BSC RESULTS SUMMARY|$)", re.S | re.I)
        for m in pattern.finditer(text):
            cases.append(_case_from_match(m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)))
        return cases

    for i, m in enumerate(starts):
        start = m.end()
        end = starts[i + 1].start() if i + 1 < len(starts) else len(text)
        body = text[start:end]
        body = re.split(r"INITIAL BSC RESULTS SUMMARY", body, flags=re.I)[0]
        cases.append(_case_from_match(m.group(1), m.group(2), m.group(3), m.group(4), body))
    return cases


def _case_from_match(policy: str, plan: str, result: str, rect: str, body: str) -> ScorecardCase:
    plan = " ".join(plan.split())
    result = " ".join(result.split())
    body = clean_text(body)
    obs_matches = list(re.finditer(r"OBSERVATION\s+(\d+):", body, re.I))
    observations: list[str] = []
    if obs_matches:
        for idx, om in enumerate(obs_matches):
            start = om.start()
            end = obs_matches[idx + 1].start() if idx + 1 < len(obs_matches) else len(body)
            obs = body[start:end].strip()
            obs = re.sub(r"\s+", " ", obs)
            observations.append(obs)
    elif body:
        observations.append(re.sub(r"\s+", " ", body))
    return ScorecardCase(policy, plan, result, rect, observations)


def match_case(scorecard: dict[str, Any], tfp: dict[str, Any]) -> dict[str, Any]:
    suffix = tfp.get("policy_suffix") or ""
    cases = scorecard.get("cases") or []
    selected = None
    if suffix:
        for c in cases:
            if str(c.get("policy_number", "")).endswith(suffix):
                selected = c
                break
    if selected is None and cases:
        selected = cases[0]

    selected = selected or {"policy_number": "", "plan_name": "", "result_category": "", "rectification_required": "", "observations": []}

    rep_name = scorecard.get("rep_name") or tfp.get("fa_name") or "[TO CONFIRM]"
    rep_code = scorecard.get("rep_code") or "[TO CONFIRM]"
    manager = scorecard.get("supervisor") or tfp.get("supervisor_name") or "[TO CONFIRM]"
    director = scorecard.get("supervisor") or tfp.get("supervisor_name") or rep_name

    return {
        "policy_number": selected.get("policy_number", ""),
        "client_name": tfp.get("client_name") or "[TO CONFIRM]",
        "rep_name": rep_name,
        "rep_code": rep_code,
        "manager_name": manager,
        "director_name": director,
        "measurement_quarter": scorecard.get("measurement_quarter") or "Q1 2026",
        "result_category": selected.get("result_category", ""),
        "rectification_required": selected.get("rectification_required", ""),
        "plan_name": selected.get("plan_name") or tfp.get("product") or "",
        "observations": selected.get("observations", []),
        "tfp_summary": {
            "client_name": tfp.get("client_name"),
            "fa_name": tfp.get("fa_name"),
            "supervisor_name": tfp.get("supervisor_name"),
            "risk_profile": tfp.get("risk_profile"),
            "product": tfp.get("product"),
            "insurer": tfp.get("insurer"),
            "fund": tfp.get("fund"),
            "date_signed": tfp.get("date_signed"),
            "premium": tfp.get("premium"),
            "age": tfp.get("age"),
            "occupation": tfp.get("occupation"),
            "retirement_shortfall": tfp.get("retirement_shortfall"),
            "retirement_amt": tfp.get("retirement_amt"),
            "business_trail": tfp.get("business_trail"),
        },
        "scorecard_filename": scorecard.get("filename"),
        "tfp_filename": tfp.get("filename"),
    }
