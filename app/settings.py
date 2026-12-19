from __future__ import annotations

import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = PROJECT_ROOT / os.getenv("BSC_DATA_DIR", "data")
UPLOADS_DIR = DATA_DIR / "uploads"
OUTPUTS_DIR = DATA_DIR / "outputs"
MEMORY_DIR = DATA_DIR / "memory"
MEMORY_DB = PROJECT_ROOT / os.getenv("BSC_MEMORY_DB", "data/memory/bsc_memory.sqlite")
TEMPLATE_DIR = PROJECT_ROOT / "templates"
DOCS_DIR = PROJECT_ROOT / "docs"

BSC_TEMPLATE = TEMPLATE_DIR / "bsc_appeal_template.pdf"
CRF_TEMPLATE = TEMPLATE_DIR / "client_review_form_template.pdf"

OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
DEFAULT_OPENAI_MODEL = "gpt-6-luna"
_configured_model = os.getenv("OPENAI_MODEL", "").strip()
# Migrate the two GPT-4.1 mini IDs scheduled to shut down, including stale env overrides.
OPENAI_MODEL = (
    DEFAULT_OPENAI_MODEL
    if _configured_model in {"", "gpt-4.1-mini", "gpt-4.1-mini-2025-04-14"}
    else _configured_model
)

for path in [DATA_DIR, UPLOADS_DIR, OUTPUTS_DIR, MEMORY_DIR, TEMPLATE_DIR, DOCS_DIR]:
    path.mkdir(parents=True, exist_ok=True)
