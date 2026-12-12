import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select

from app.ai.embeddings import chunk_text, embed_texts
from app.ai.extraction import RateLimitDeferred, extract_invoice
from app.config import settings
from app.core.database import SessionLocal
from app.models import Document, DocumentEmbedding, ExtractedText, Invoice, LineItem, ProcessingJob, ValidationError
from app.processors.documents import process_file
from app.processors.ocr_invoices import extract_ocr_invoices
from app.processors.tabular_invoices import extract_tabular_invoices
from app.validators.financial import persist_validation

logger = logging.getLogger(__name__)


def _now():
    return datetime.now(timezone.utc)


def process_document(document_id: str, job_id: str):
    with SessionLocal() as db:
        document = db.get(Document, document_id)
        job = db.get(ProcessingJob, job_id)
        if document is None or job is None or job.document_id != document_id:
            return "missing"
        try:
            document.processing_status = "processing"
            job.job_status = "processing"
            job.started_at = _now()
            job.progress = 5
            db.query(ExtractedText).filter(ExtractedText.document_id == document_id).delete()
            db.commit()

            if document.file_data is not None:
                source = bytes(document.file_data)
            elif document.file_path:
                source = Path(document.file_path)  # compatibility for legacy rows before migration finishes
            else:
                raise RuntimeError("Document content is missing from PostgreSQL.")
            rows, pages, sheets, method = process_file(source, document.file_type)
            document.page_count = pages
            document.sheet_count = sheets
            document.extraction_method = method
            for index, row in enumerate(rows, start=1):
                db.add(ExtractedText(
                    document_id=document_id,
                    page_number=row.get("page_number"),
                    sheet_name=row.get("sheet_name"),
                    row_number=row.get("row_number"),
                    extracted_text=row.get("text", ""),
                    extraction_method=row.get("method", method),
                ))
                if index % 25 == 0:
                    job.progress = min(45, 5 + index // 25)
                    db.commit()
            source_parts = [row.get("text", "") for row in rows if row.get("text", "").strip()]
            embedding_chunks = chunk_text(source_parts)
            vectors = asyncio.run(embed_texts([f"passage: {chunk}" for chunk in embedding_chunks]))
            db.query(DocumentEmbedding).filter(
                DocumentEmbedding.document_id == document_id,
            ).delete()
            db.add_all([
                DocumentEmbedding(
                    document_id=document_id,
                    chunk_index=index,
                    content=chunk,
                    embedding=vector,
                )
                for index, (chunk, vector) in enumerate(zip(embedding_chunks, vectors))
            ])
            db.commit()
            try:
                if not source_parts:
                    raise RuntimeError("No readable text was extracted; verify the document or OCR configuration.")
                if document.file_type in {"xlsx", "xls", "csv"}:
                    data = extract_tabular_invoices(rows)
                    if not data:
                        raise RuntimeError(
                            "No recognizable invoice columns were found in this spreadsheet. "
                            "Extracted rows were retained for review; Groq was not called."
                        )
                elif document.file_type in {"pdf", "jpg", "png", "tiff"}:
                    local_records = extract_ocr_invoices(rows)
                    data = None
                    if settings.llm_api_key:
                        def update_extraction_progress(completed, total):
                            job.progress = 45 + int(45 * completed / total)
                            db.commit()

                        try:
                            data = asyncio.run(extract_invoice(source_parts, on_chunk=update_extraction_progress))
                            if isinstance(data, dict):
                                data = [data]
                        except RateLimitDeferred:
                            if not local_records:
                                raise
                            logger.warning("Groq quota reached for %s; using local OCR extraction", document_id)
                        except Exception:
                            if not local_records:
                                raise
                            logger.exception("Groq extraction failed for %s; using local OCR extraction", document_id)
                    if not data:
                        data = local_records
                    if not data:
                        raise RuntimeError(
                            "OCR completed, but invoice fields could not be mapped. "
                            "Extracted text was retained for manual review."
                        )
                else:
                    def update_extraction_progress(completed, total):
                        job.progress = 45 + int(45 * completed / total)
                        db.commit()

                    data = asyncio.run(extract_invoice(source_parts, on_chunk=update_extraction_progress))
                if isinstance(data, dict):
                    data = [data]
                if not data:
                    raise RuntimeError("No invoice records were returned; extracted source text was retained for review.")
            except RateLimitDeferred as exc:
                retry_at = _now() + timedelta(seconds=exc.retry_after + 15)
                retry_message = f"Groq daily token limit reached; automatically retrying after {retry_at.isoformat()}."
                document.processing_status = "queued"
                document.error_message = retry_message
                job.job_status = "queued"
                job.error_message = retry_message
                job.progress = 45
                job.available_at = retry_at
                job.completed_at = None
                db.commit()
                logger.warning("Deferred document %s until Groq quota reset at %s", document_id, retry_at.isoformat())
                return "queued"
            except RuntimeError as exc:
                document.processing_status = "needs_review"
                document.error_message = str(exc)
                job.job_status = "needs_review"
                job.error_message = str(exc)
                job.progress = 100
                job.completed_at = _now()
                db.add(ValidationError(
                    document_id=document_id,
                    rule_code="EXTRACTION_UNAVAILABLE",
                    severity="high",
                    message=str(exc),
                ))
                db.commit()
                return "needs_review"

            for old_invoice in db.scalars(select(Invoice).where(Invoice.document_id == document_id)).all():
                db.delete(old_invoice)
            db.flush()
            document_invoices = []
            all_issues = []
            invoice_fields = (
                "invoice_number", "invoice_date", "due_date", "supplier_name", "supplier_address",
                "supplier_tax_id", "customer_name", "customer_address", "subtotal", "discount",
                "tax", "shipping_cost", "total_amount", "currency", "payment_terms",
            )
            for record in data:
                invoice = Invoice(document_id=document_id)
                for field in invoice_fields:
                    setattr(invoice, field, record.get(field))
                invoice.field_metadata = record["field_metadata"]
                invoice.line_items.extend(LineItem(**{
                    key: item.get(key) for key in
                    ("description", "product_code", "quantity", "unit", "unit_price", "discount", "tax", "line_total")
                }) for item in record["line_items"])
                confidences = [
                    float(metadata["confidence"])
                    for metadata in record["field_metadata"].values()
                    if isinstance(metadata, dict)
                    and isinstance(metadata.get("confidence"), (int, float))
                    and 0 <= float(metadata["confidence"]) <= 1
                ]
                invoice.confidence = min(confidences) if confidences else None
                db.add(invoice)
                db.flush()
                all_issues.extend(persist_validation(
                    db, document, invoice, clear_existing=not document_invoices,
                ))
                document_invoices.append(invoice)
            document.processing_status = "needs_review" if all_issues else "completed"
            job.job_status = "completed"
            job.progress = 100
            job.completed_at = _now()
            db.commit()
            return document.processing_status
        except Exception as exc:
            logger.exception("Document processing failed: %s", document_id)
            db.rollback()
            document = db.get(Document, document_id)
            job = db.get(ProcessingJob, job_id)
            if document:
                document.processing_status = "failed"
                document.error_message = str(exc)
            if job:
                job.job_status = "failed"
                job.error_message = str(exc)
                job.completed_at = _now()
            db.commit()
            return "failed"
