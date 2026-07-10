from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .settings import MEMORY_DB


def connect() -> sqlite3.Connection:
    MEMORY_DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(MEMORY_DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS generations (
                id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                policy_number TEXT,
                client_name TEXT,
                rep_name TEXT,
                rep_code TEXT,
                result_category TEXT,
                scorecard_filename TEXT,
                tfp_filename TEXT,
                case_json TEXT,
                observations_json TEXT,
                appeal_text TEXT,
                crf_text TEXT,
                bsc_pdf_path TEXT,
                crf_pdf_path TEXT
            );

            CREATE TABLE IF NOT EXISTS lessons (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                policy_number TEXT,
                client_name TEXT,
                original_appeal_text TEXT,
                corrected_appeal_text TEXT,
                original_crf_text TEXT,
                corrected_crf_text TEXT,
                notes TEXT
            );
            """
        )


def save_generation(case_id: str, case: dict[str, Any], paths: dict[str, str]) -> None:
    init_db()
    with connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO generations (
                id, created_at, policy_number, client_name, rep_name, rep_code, result_category,
                scorecard_filename, tfp_filename, case_json, observations_json,
                appeal_text, crf_text, bsc_pdf_path, crf_pdf_path
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                datetime.now().isoformat(timespec="seconds"),
                case.get("policy_number"),
                case.get("client_name"),
                case.get("rep_name"),
                case.get("rep_code"),
                case.get("result_category"),
                case.get("scorecard_filename"),
                case.get("tfp_filename"),
                json.dumps(case, ensure_ascii=False, indent=2),
                json.dumps(case.get("observations", []), ensure_ascii=False, indent=2),
                case.get("appeal_justification"),
                case.get("crf_wording"),
                paths.get("bsc_pdf"),
                paths.get("crf_pdf"),
            ),
        )


def recent_generations(limit: int = 12) -> list[dict[str, Any]]:
    init_db()
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM generations ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def add_lesson(
    policy_number: str | None,
    client_name: str | None,
    original_appeal_text: str | None,
    corrected_appeal_text: str | None,
    original_crf_text: str | None,
    corrected_crf_text: str | None,
    notes: str | None,
) -> None:
    init_db()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO lessons (
                created_at, policy_number, client_name,
                original_appeal_text, corrected_appeal_text,
                original_crf_text, corrected_crf_text, notes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                datetime.now().isoformat(timespec="seconds"),
                policy_number,
                client_name,
                original_appeal_text,
                corrected_appeal_text,
                original_crf_text,
                corrected_crf_text,
                notes,
            ),
        )


def _tokens(text: str) -> set[str]:
    stop = {"the", "and", "that", "with", "client", "was", "were", "for", "from", "into", "this", "will", "may", "not", "are"}
    return {t.lower() for t in ''.join(ch if ch.isalnum() else ' ' for ch in text).split() if len(t) > 3 and t.lower() not in stop}


def similar_memory(observations: list[str], limit: int = 5) -> list[dict[str, Any]]:
    init_db()
    query_tokens = _tokens(" ".join(observations))
    if not query_tokens:
        return []
    with connect() as conn:
        rows = conn.execute(
            "SELECT id, created_at, policy_number, client_name, observations_json, appeal_text, crf_text FROM generations ORDER BY created_at DESC LIMIT 200"
        ).fetchall()
        lessons = conn.execute(
            "SELECT created_at, policy_number, client_name, corrected_appeal_text, corrected_crf_text, notes FROM lessons ORDER BY created_at DESC LIMIT 100"
        ).fetchall()
    scored: list[tuple[float, dict[str, Any]]] = []
    for row in rows:
        obs_text = row["observations_json"] or ""
        score = len(query_tokens & _tokens(obs_text)) / max(1, len(query_tokens))
        if score:
            scored.append((score, dict(row)))
    for row in lessons:
        text = " ".join([row["corrected_appeal_text"] or "", row["corrected_crf_text"] or "", row["notes"] or ""])
        score = len(query_tokens & _tokens(text)) / max(1, len(query_tokens))
        if score:
            item = dict(row)
            item["is_lesson"] = True
            scored.append((score + 0.2, item))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _, item in scored[:limit]]
