import hashlib
import logging
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select

from app.config import settings
from app.core.database import SessionLocal
from app.models import Document, ProcessingJob
from app.utils import detect_file_type

logger = logging.getLogger(__name__)


def delete_file(path: str) -> None:
    root = settings.storage_path.resolve()
    target = Path(path).resolve()
    if root not in target.parents:
        raise ValueError("Stored path is outside the configured storage directory.")
    target.unlink(missing_ok=True)


def migrate_local_files_to_database() -> None:
    """Copy legacy uploads to PostgreSQL, verify persisted bytes, then unlink sources."""
    root = settings.storage_path.resolve()
    if not root.is_dir():
        return

    with SessionLocal() as db:
        documents = db.scalars(select(Document).where(Document.file_path.is_not(None))).all()
        for document in documents:
            path = Path(document.file_path).resolve()
            try:
                path.relative_to(root)
            except ValueError:
                logger.warning("Leaving legacy file outside upload storage for document %s", document.id)
                continue
            if not path.is_file():
                logger.warning("Legacy file missing for document %s; keeping its database path", document.id)
                continue
            try:
                source_bytes = path.read_bytes()
                source_hash = hashlib.sha256(source_bytes).hexdigest()
                if len(source_bytes) != document.file_size or source_hash != document.file_hash:
                    logger.error("Legacy file integrity check failed for document %s; preserving source", document.id)
                    continue

                if document.file_data is None:
                    document.file_data = source_bytes
                    db.commit()

                persisted_bytes = bytes(document.file_data or b"")
                if (
                    len(persisted_bytes) != document.file_size
                    or hashlib.sha256(persisted_bytes).hexdigest() != document.file_hash
                ):
                    logger.error("PostgreSQL content verification failed for document %s; preserving source", document.id)
                    db.rollback()
                    continue

                document.file_path = None
                db.commit()
                path.unlink(missing_ok=True)
                logger.info("Migrated and verified document %s in PostgreSQL", document.id)
            except OSError:
                db.rollback()
                logger.exception("Could not migrate legacy file for document %s", document.id)

        # Remove only unreferenced files whose full content matches a verified DB object.
        remaining = db.scalars(select(Document).where(Document.file_data.is_not(None))).all()
        hashes = {item.file_hash: (item.file_size, bytes(item.file_data)) for item in remaining}
        for path in root.iterdir():
            if not path.is_file():
                continue
            try:
                content = path.read_bytes()
            except OSError:
                logger.exception("Could not inspect leftover upload; preserving it")
                continue
            digest = hashlib.sha256(content).hexdigest()
            stored = hashes.get(digest)
            if stored and len(content) == stored[0] and content == stored[1]:
                path.unlink(missing_ok=True)
                logger.info("Removed verified duplicate local upload %s", path.name)
                continue

            # Older runs may have written a file but failed before creating its DB row.
            # Recover recognized UUID-prefixed uploads so cleanup never discards their bytes.
            try:
                id_part, original_filename = path.name.split("_", 1)
                document_id = str(UUID(id_part))
                file_type = detect_file_type(original_filename, content)
            except (ValueError, TypeError):
                logger.warning("Preserving local file that cannot be safely identified: %s", path.name)
                continue

            existing = db.scalar(select(Document).where(Document.file_hash == digest))
            if existing is not None:
                logger.warning("Preserving upload with a conflicting database record: %s", path.name)
                continue
            if db.get(Document, document_id) is not None:
                document_id = str(uuid4())
            document = Document(
                id=document_id,
                original_filename=original_filename[:255],
                stored_filename=path.name[:255],
                file_path=None,
                file_data=content,
                file_type=file_type,
                file_size=len(content),
                file_hash=digest,
                processing_status="queued",
            )
            job = ProcessingJob(id=str(uuid4()), document_id=document_id)
            try:
                db.add_all([document, job])
                db.commit()
                persisted = db.get(Document, document_id)
                persisted_bytes = bytes(persisted.file_data or b"") if persisted else b""
                if (
                    persisted is None
                    or len(persisted_bytes) != len(content)
                    or hashlib.sha256(persisted_bytes).hexdigest() != digest
                ):
                    logger.error("Recovered upload verification failed; preserving source %s", path.name)
                    continue
                hashes[digest] = (len(content), persisted_bytes)
                path.unlink(missing_ok=True)
                logger.info("Recovered and verified upload %s in PostgreSQL", path.name)
            except Exception:
                db.rollback()
                logger.exception("Could not recover local upload; preserving %s", path.name)

    # Remove empty upload/storage directories only; never recurse through unknown contents.
    try:
        root.rmdir()
        root.parent.rmdir()
    except OSError:
        pass
