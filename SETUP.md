# Setup

These steps prepare a local development environment. Run commands from the project root unless a step says otherwise.

## 1. Install prerequisites

Install:

- Node.js with npm
- Python 3.12
- PostgreSQL 15 or newer, and make sure the server is running
- Tesseract OCR if you need scanned PDF or image processing

Confirm Node and Python are available:

```sh
node --version
npm --version
python --version
```

On Windows, the launcher uses the Python 3.12 launcher command `py -3.12`. On macOS/Linux, it uses `python3`.

## 2. Configure environment

Create a `.env` file in the project root and add a PostgreSQL connection string. For a default local PostgreSQL installation, use:

```dotenv
DATABASE_URL=postgresql+psycopg://postgres:CHANGE_ME@localhost:5432/document_intelligence
```

Set `DATABASE_URL` to your local PostgreSQL database. The example URL uses the `postgres` user and the database `document_intelligence`; the starter password is `CHANGE_ME`. You may replace the placeholder yourself or let `npm start` prompt for the password with hidden input. Password characters are URL-encoded before the launcher saves the updated URL.

Set `LLM_API_KEY` to a Groq API key for LLM-assisted extraction. This is optional; deterministic local extraction is used where supported if the key is absent or the service is unavailable. You can leave the other settings at their defaults for a local run. Set `TESSERACT_CMD` only if Tesseract is not available on `PATH`.

Optional settings are `LLM_BASE_URL` (defaults to `https://api.groq.com/openai/v1`), `LLM_MODEL` (defaults to `openai/gpt-oss-120b`), `LOCAL_EMBEDDING_MODEL` (defaults to `BAAI/bge-small-en-v1.5`), `TESSERACT_CMD`, `MAX_FILE_SIZE_MB` (defaults to `50`), `MIN_EXTRACTION_CONFIDENCE` (defaults to `0.70`), `CORS_ORIGINS` (defaults to `http://localhost:3000`), and `API_AUTH_TOKEN` (unset by default).

Do not commit `.env` or put secrets in frontend `NEXT_PUBLIC_*` variables.

## 3. Create the PostgreSQL database

Using a PostgreSQL shell or `psql`, create the database:

```sh
psql -U postgres -d postgres -c "CREATE DATABASE document_intelligence;"
```

If your PostgreSQL user, password, host, or port differs, update `DATABASE_URL` in `.env`. The backend creates tables and applies migrations automatically on startup. To initialize from the checked-in SQL schema manually, use:

```sh
psql -U postgres -d document_intelligence -f database/schema.sql
```

## 4. Install dependencies and start

Run:

```sh
npm start
```

The launcher creates a Python virtual environment in `backend/.venv`, installs `backend/requirements.txt` when it changes, installs frontend npm packages when needed, starts the API, waits for its database health check, and then starts the processing worker and frontend. The first install and first FastEmbed model download can take several minutes.

Open:

- http://localhost:3000 for the application
- http://localhost:8000/docs for API documentation
- http://localhost:8000/health to check API/database status

Use Ctrl+C in the launcher terminal to stop the services.

## 5. Optional manual development commands

If you want to run components separately, first install backend dependencies in a Python 3.12 virtual environment and run `npm install` from `frontend/`. Run the backend commands from `backend/` so Python can import the `app` package:

```sh
# Windows PowerShell, after Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

```sh
# macOS/Linux, after cd backend
../.venv/bin/python -m uvicorn app.main:app --reload
```

In another terminal, start the worker from `backend/`:

```sh
# Windows PowerShell
..\.venv\Scripts\python.exe -m app.worker

# macOS/Linux
../.venv/bin/python -m app.worker
```

In a third terminal, start the frontend from `frontend/`:

```sh
npm run dev
```

The root `npm start` launcher is the simplest option because it coordinates startup and shutdown.

## Troubleshooting

- **Database connection refused:** Check that PostgreSQL is running, the database exists, and `DATABASE_URL` has the correct host, port, user, and password.
- **Password authentication failed:** Check the password in `.env`. If using the launcher prompt, ensure the URL user and host match the PostgreSQL role.
- **Launcher says Python 3.12 is unavailable:** Install Python 3.12 and ensure `py -3.12` works on Windows or `python3` resolves to Python 3.12 on macOS/Linux.
- **Scanned files produce no text:** Install Tesseract and ensure it is on `PATH`, or set `TESSERACT_CMD` to its executable path in `.env`.
- **Groq extraction unavailable:** Check `LLM_API_KEY` and network access. Local extraction handles supported layouts without Groq.
- **First semantic search is slow:** FastEmbed downloads the configured model on first use; later inference runs locally.
- **Frontend proxy authentication errors:** If `API_AUTH_TOKEN` is set, restart the launcher after changing `.env` so the frontend proxy receives the new value.
