# MWM / PromiseLand BSC Appeal Assistant

This is a web app for preparing BSC appeal packs from:

1. One BSC scorecard PDF
2. One related TFP PDF

For each upload, the app generates:

- Completed **BSC Appeal Form 2026** PDF with case details and Appeal Justification filled.
- Completed **Client Review Form** PDF with rectification wording filled.
- A JSON extraction file for checking the detected case details.

The official Appeal Outcome page is preserved but kept blank.

## How to run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate    # Mac/Linux
pip install -r requirements.txt
copy .env.example .env         # Windows
# cp .env.example .env         # Mac/Linux
uvicorn app.main:app --reload
```

Open the link shown by Uvicorn, usually:

```text
http://127.0.0.1:8000
```

## Optional AI drafting

Add your OpenAI API key in `.env` to allow model-assisted drafting. If no key is provided, the app still works using the built-in BSC drafting rules.

## Deploying to Railway

Use this start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Add these environment variables in Railway if you want OpenAI-assisted drafting:

```text
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL=gpt-4.1-mini
```

## Included reference documents

Reference documents provided in this conversation are included under `/docs`, including the BSC Appeal Form, Client Review Form, scorecard, TFPs, BSC circular, BOR training deck, and the example completed appeal form.


## Editable PDF output

Generated BSC Appeal Forms and Client Review Forms are fillable/editable AcroForm PDFs. The case fields, generated Appeal Justification, and Client Review Form rectification wording can be clicked and edited in common PDF viewers such as Adobe Acrobat and browser PDF viewers. The official BSC Appeal Outcome page remains blank.
