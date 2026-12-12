# AI-Powered Document Intelligence System

An invoice and document processing application with a Next.js interface, a FastAPI backend, and a PostgreSQL database. It accepts PDF, image, Excel, and CSV files, extracts invoice data, validates financial fields, supports manual review, and provides keyword and semantic search.

## Features

- Upload PDF, JPG/JPEG, PNG, TIFF, XLSX, XLS, and CSV files.
- Extract digital PDF text and tables, use OCR for scanned pages and images, and map spreadsheet rows locally.
- Use Groq for structured extraction from unstructured PDF/image content, with local parsing as a fallback.
- Validate invoice fields, totals, line items, confidence, and likely duplicates; record manual corrections in an audit log.
- Search by text and local semantic similarity using FastEmbed.
- Compare extracted records across multiple documents.
- Process uploads and reprocessing requests through a PostgreSQL-backed job queue and worker.

## Requirements

- Node.js and npm
- Python 3.12
- PostgreSQL 15 or newer
- Tesseract OCR for scanned PDFs and images
- A Groq API key for LLM-assisted PDF/image extraction (optional; local parsing remains available)

See the [Setup Guide (PDF)](SETUP.pdf) for installation, configuration, and troubleshooting steps. The Markdown source is also available in [SETUP.md](SETUP.md).

## Start the application

After completing setup, run this from the project root:

```sh
npm start
```

The launcher creates `backend/.venv`, installs Python and frontend dependencies when needed, then starts the API, processing worker, and Next.js development server.

- Web app: http://localhost:3000
- API documentation: http://localhost:8000/docs
- API health: http://localhost:8000/health

Press Ctrl+C to stop all services.

## Configuration

All application settings are read from the root `.env` file. See [SETUP.md](SETUP.md) for the required database setting and optional configuration variables. The launcher prompts for the PostgreSQL password when it finds the default `CHANGE_ME` placeholder and saves the URL-encoded password in `.env`. Keep `.env` private; it is ignored by Git.

FastEmbed downloads its model the first time embedding or semantic search is needed, then runs locally. No embedding API key or PostgreSQL vector extension is required. OCR requires Tesseract to be installed separately; set `TESSERACT_CMD` if its executable is not on `PATH`.

When `API_AUTH_TOKEN` is configured, the Next.js server proxy supplies `X-API-Key` to protected API mutations. The token is not exposed as a public frontend variable.

## Data and database

PostgreSQL stores uploaded file bytes, extracted content, invoices, validation and audit data, embeddings, and processing jobs. On API startup, SQLAlchemy creates missing tables and the backend applies versioned migrations in `database/migrations/`. It also migrates legacy local uploads to PostgreSQL after verifying file size and SHA-256 hash.

Embeddings are stored as JSONB and ranked with cosine similarity in batches. This avoids an additional vector extension, though scans may become slow for large collections.

## Development and evaluation

Run the automated suite with `npm test`. The Python tests use an isolated SQLite database and mocked OCR/LLM responses; PostgreSQL is not required for the test database.

To evaluate extraction against a labeled JSON Lines dataset:

```sh
# Windows
backend\.venv\Scripts\python.exe scripts\evaluate_extraction.py --dataset path\to\labeled.jsonl --output evaluation-results.json

# macOS/Linux
backend/.venv/bin/python scripts/evaluate_extraction.py --dataset path/to/labeled.jsonl --output evaluation-results.json
```

Each line must contain `source_text` and `expected`, with `expected` holding the fields to score. The report includes per-field exact-match accuracy, success/failure rates, and extraction time. It does not measure OCR, ingestion, or queue latency.

## Project layout

```text
backend/       FastAPI API, extraction, OCR, validation, and worker
database/      PostgreSQL schema and versioned migrations
frontend/      Next.js application
scripts/       Development launcher, test runner, and evaluation utilities
tests/         Backend and frontend-proxy tests
```
