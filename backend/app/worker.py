import logging
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.models import Document, ProcessingJob
from app.services.processing import process_document

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("document-intelligence.worker")


def claim_next_job():
    with SessionLocal() as db:
        job = db.scalar(
            select(ProcessingJob)
            .where(
                ProcessingJob.job_status == "queued",
                (ProcessingJob.available_at.is_(None)) | (ProcessingJob.available_at <= datetime.now(timezone.utc)),
            )
            .order_by(ProcessingJob.started_at.nullsfirst(), ProcessingJob.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if job is None:
            return None
        job.job_status = "processing"
        document_id, job_id = job.document_id, job.id
        document = db.get(Document, document_id)
        if document is not None:
            document.processing_status = "processing"
        db.commit()
        return document_id, job_id


def run_worker(poll_interval=1):
    logger.info("Document processing worker started.")
    while True:
        try:
            claimed = claim_next_job()
            if claimed is None:
                time.sleep(poll_interval)
                continue
            process_document(*claimed)
        except SQLAlchemyError:
            logger.exception("Could not claim a queued document job.")
            time.sleep(5)


if __name__ == "__main__":
    run_worker()
