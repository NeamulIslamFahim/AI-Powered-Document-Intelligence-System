import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
load_dotenv(PROJECT_ROOT / ".env")


class Settings:
    database_url = os.getenv(
        "DATABASE_URL",
        "postgresql+psycopg://postgres:CHANGE_ME@localhost:5432/document_intelligence",
    )
    llm_api_key = os.getenv("LLM_API_KEY", "")
    llm_base_url = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/")
    llm_model = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
    # Free local model; downloads to the FastEmbed cache on first use.
    embedding_api_key = os.getenv("EMBEDDING_API_KEY", "")  # retained for older deployments
    embedding_model = os.getenv("LOCAL_EMBEDDING_MODEL", "BAAI/bge-small-en-v1.5")
    embedding_dimensions = 384
    tesseract_cmd = os.getenv("TESSERACT_CMD", "")
    storage_value = Path(os.getenv("LOCAL_STORAGE_PATH", "storage/uploads"))
    storage_path = (storage_value if storage_value.is_absolute() else PROJECT_ROOT / storage_value).resolve()
    max_file_size = int(os.getenv("MAX_FILE_SIZE_MB", "50")) * 1024 * 1024
    min_extraction_confidence = float(os.getenv("MIN_EXTRACTION_CONFIDENCE", "0.70"))
    if not 0 <= min_extraction_confidence <= 1:
        raise ValueError("MIN_EXTRACTION_CONFIDENCE must be between 0 and 1.")
    cors_origins = [value.strip() for value in os.getenv("CORS_ORIGINS", "http://localhost:3000").split(",") if value.strip()]
    api_auth_token = os.getenv("API_AUTH_TOKEN", "")


settings = Settings()
