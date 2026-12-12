from sqlalchemy.orm import sessionmaker

from app import worker
from app.models import Document, ProcessingJob


def test_worker_claims_persisted_job_without_running_it(db_session, monkeypatch):
    document = Document(
        id="job-doc", original_filename="queued.pdf", stored_filename="queued.pdf", file_path="queued",
        file_type="pdf", file_size=10, file_hash="9" * 64, processing_status="queued",
    )
    job = ProcessingJob(id="job-1", document_id=document.id, job_status="queued")
    db_session.add_all([document, job])
    db_session.commit()
    monkeypatch.setattr(worker, "SessionLocal", sessionmaker(bind=db_session.get_bind(), expire_on_commit=False))

    claimed = worker.claim_next_job()
    db_session.expire_all()

    assert claimed == ("job-doc", "job-1")
    assert db_session.get(ProcessingJob, "job-1").job_status == "processing"
    assert db_session.get(Document, "job-doc").processing_status == "processing"
