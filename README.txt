Document Intelligence System

Requirements:
- Python 3.12+
- Node.js and npm
- PostgreSQL 15+

Setup:
1. Copy .env.example to .env in the project root.
2. Set DATABASE_URL to your PostgreSQL connection string and add your Groq key to LLM_API_KEY. If the password is still CHANGE_ME, npm start prompts for it without echoing and saves the URL-encoded value in the ignored root .env file.
3. Semantic search uses the free, local FastEmbed model BAAI/bge-small-en-v1.5 (384 dimensions); it does not use Groq or require an embedding API key. The model files download automatically the first time a document is processed or a semantic search is run, then inference runs locally. Optionally set LOCAL_EMBEDDING_MODEL in the root .env to choose another FastEmbed model. Embeddings are stored in PostgreSQL JSONB and cosine-ranked in batches, so a PostgreSQL vector extension is not required. Reprocess documents that were embedded with the old OpenAI model so they receive compatible local vectors; old vectors are ignored by semantic ranking.
4. Create the PostgreSQL database:
   psql -U postgres -d postgres -c "CREATE DATABASE document_intelligence;"
5. Start both applications from the project root in any terminal:
   npm start

The cross-platform launcher creates the Python environment and installs dependencies when needed, then starts the backend, frontend, and a dedicated document worker. Uploaded document bytes and processing metadata are stored in PostgreSQL; uploads do not require a local storage folder. Existing files from earlier versions are migrated to PostgreSQL on backend startup and removed from local storage only after their size and SHA-256 hash are verified. Uploads and reprocessing requests enter the PostgreSQL-backed processing_jobs queue; the worker claims jobs without blocking API request handling. The backend creates missing tables and applies versioned idempotent SQL migrations at startup. To initialize the schema manually, use:
   psql -U postgres -d document_intelligence -f database/schema.sql

Open http://localhost:3000. API docs are at http://localhost:8000/docs. The backend and frontend read configuration from the single root .env file. Scanned PDF/image OCR requires Tesseract; set TESSERACT_CMD in .env if it is not on PATH. Groq invoice extraction uses LLM_API_KEY for PDFs and images; if Groq is rate-limited, local extraction is used when the document layout can be parsed. Spreadsheet invoice rows are mapped locally and do not call Groq.
When API_AUTH_TOKEN is set, the frontend sends API requests through a same-origin Next.js server proxy, which adds X-API-Key server-side. The token is never exposed as a NEXT_PUBLIC variable.

Assignment coverage:
- Ingestion accepts PDF, JPG/JPEG, PNG, TIFF, XLSX, XLS, and CSV; PDF pages and multi-frame TIFF images are processed individually. Digital PDF text uses PyMuPDF with pdfplumber table extraction; image-only pages and images use OpenCV preprocessing followed by Tesseract OCR. Spreadsheet rows and sheets are persisted as searchable extracted text. Corrupt or mismatched files are rejected or marked failed.
- Digital PDF text is extracted with PyMuPDF and pdfplumber table detection; scanned PDF pages and images use Tesseract OCR with OpenCV preprocessing. Groq extracts structured invoice fields from PDF/image text, with a deterministic local OCR/table parser as a fallback. Excel/CSV rows are mapped directly from recognized columns, including multiple invoices and line items, without an LLM request. Unrecognized layouts keep their text for manual review.
- Validation covers required fields, finite amounts, invoice totals, line-item extensions/subtotals, low extraction confidence, and likely duplicates. Manual corrections are revalidated and written to the audit log.
- REST endpoints include upload, listing/detail, validation, job status/list, search, correction/audit, reprocessing, dashboard, mixed-format document comparison, and PDF-to-spreadsheet comparison. Cross-validation accepts multiple PDFs, images, spreadsheets, and CSVs and compares every extracted invoice record. The API reference is generated at /docs.
- Upload and reprocess jobs are persisted in PostgreSQL and claimed by the separate worker started by `npm start`. The worker uses PostgreSQL row locks so multiple worker processes can claim different jobs.
- Search provides keyword filtering and local FastEmbed cosine similarity. Its JSONB vector scan is exact but does not use a database vector index, so large corpora should use a pgvector-backed index or another vector store.
- The frontend exposes upload, processing, document detail, validation, review/correction, search, and verification workspaces.
- Automated tests cover extraction chunking, document/OCR/spreadsheet processing, financial rules, duplicate detection, API search/upload/corrections, and evaluation metrics.

Design choices:
- React/Next.js runs on Node.js for the interface; the API and worker use FastAPI instead of NestJS so Python OCR, PDF, and pandas libraries run directly in the processing service.
- PostgreSQL stores uploaded bytes, extraction results, jobs, validation/audit data, and embedding vectors. FastEmbed creates vectors locally; cosine similarity is calculated over PostgreSQL JSONB rather than adding a separate vector database or PostgreSQL extension. This keeps setup free and single-database for the current project scale; larger deployments can move the vectors to pgvector or a dedicated vector database.
- Groq is the configured LLM provider for unstructured PDF/image invoice extraction. Spreadsheet rows use deterministic mapping to reduce API calls and avoid sending structured tabular data to the LLM. A local OCR/table parser is the fallback when Groq is unavailable and the layout is recognizable.

Testing and evaluation:
- Run `npm test` after `npm start` has created the backend virtual environment and installed requirements. Tests use an isolated SQLite database and mocked OCR/LLM responses; they do not call paid providers or require PostgreSQL.
- Measure AI extraction quality with `backend\.venv\Scripts\python.exe scripts\evaluate_extraction.py --dataset path\to\labeled.jsonl --output evaluation-results.json` on Windows (use `backend/.venv/bin/python` on macOS/Linux). Each JSON Lines record must contain `source_text` and `expected`, where `expected` contains the fields to score. The runner reports per-field exact-match accuracy, extraction success/failure rates, and elapsed extraction time; it does not measure ingestion, OCR, or queue latency. No accuracy or throughput claims are available until a representative labeled dataset is supplied.
