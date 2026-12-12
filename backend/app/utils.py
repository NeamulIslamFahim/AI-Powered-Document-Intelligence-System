import hashlib
import re
import zipfile
from pathlib import Path


SUPPORTED_EXTENSIONS = {".pdf", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".xlsx", ".xls", ".csv"}


def detect_file_type(filename: str, content: bytes) -> str:
    extension = Path(filename).suffix.lower()
    if extension not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension: {extension or '(none)'}")
    valid = {
        ".pdf": content.startswith(b"%PDF"),
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        ".tif": content.startswith((b"II*\x00", b"MM\x00*")),
        ".tiff": content.startswith((b"II*\x00", b"MM\x00*")),
        ".xlsx": zipfile.is_zipfile(__import__("io").BytesIO(content)),
        ".xls": content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"),
        ".csv": bool(content.strip()) and b"\x00" not in content[:4096],
    }
    if not valid[extension]:
        raise ValueError("File content does not match its extension or is invalid.")
    return {".jpeg": "jpg", ".tif": "tiff", ".tiff": "tiff"}.get(extension, extension[1:])


def safe_filename(name: str) -> str:
    result = re.sub(r"[^A-Za-z0-9_.-]", "_", Path(name.replace("\\", "/")).name)
    return result[:200] or "upload"


def sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
