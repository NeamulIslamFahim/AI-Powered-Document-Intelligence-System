import asyncio
import json
import math
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core.database import get_db
from app.ai.embeddings import embed_texts
from app.models import AuditLog, Document, DocumentEmbedding, ExtractedText, Invoice, LineItem, ProcessingJob, ValidationError
from app.schemas import Correction
from app.storage import delete_file
from app.utils import detect_file_type, safe_filename, sha256

router = APIRouter(tags=["documents"])


def serialize_invoice(invoice, include_line_items: bool = True):
    fields = (
        "invoice_number", "invoice_date", "due_date", "supplier_name", "supplier_address",
        "supplier_tax_id", "customer_name", "customer_address", "subtotal", "discount",
        "tax", "shipping_cost", "total_amount", "currency", "payment_terms", "confidence",
        "review_status", "field_metadata",
    )
    return {"id": invoice.id} | {field: getattr(invoice, field) for field in fields} | {
        "line_items": [
            {field: getattr(item, field) for field in (
                "description", "product_code", "quantity", "unit", "unit_price", "discount", "tax", "line_total",
            )}
            for item in invoice.line_items
        ] if include_line_items else [],
    }


def serialize_document(document, include_text: bool = True, include_invoices: bool = True):
    invoice_rows = document.invoices if include_invoices else document.invoices[:1]
    invoices = [serialize_invoice(invoice, include_line_items=include_invoices) for invoice in invoice_rows]
    return {
        "id": document.id,
        "original_filename": document.original_filename,
        "file_type": document.file_type,
        "file_size": document.file_size,
        "page_count": document.page_count,
        "sheet_count": document.sheet_count,
        "processing_status": document.processing_status,
        "extraction_method": document.extraction_method,
        "error_message": document.error_message,
        "created_at": document.created_at,
        "invoice": invoices[0] if invoices else None,
        "invoices": invoices,
        "invoice_count": len(document.invoices),
        "text": [
            {"page_number": row.page_number, "sheet_name": row.sheet_name, "row_number": row.row_number, "text": row.extracted_text}
            for row in document.text_rows
        ] if include_text else [],
    }


@router.post("/documents/upload", status_code=202)
async def upload_documents(files: list[UploadFile] = File(...), db: Session = Depends(get_db)):
    if not files:
        raise HTTPException(400, "Select at least one file.")
    results = []
    for upload in files:
        content = await upload.read(settings.max_file_size + 1)
        filename = upload.filename or "upload"
        if not content:
            results.append({"filename": filename, "status": "rejected", "error": "File is empty."})
            continue
        if len(content) > settings.max_file_size:
            results.append({"filename": filename, "status": "rejected", "error": "File exceeds the configured size limit."})
            continue
        try:
            file_type = detect_file_type(filename, content)
        except ValueError as exc:
            results.append({"filename": filename, "status": "rejected", "error": str(exc)})
            continue
        digest = sha256(content)
        duplicate = db.scalar(select(Document).where(Document.file_hash == digest))
        if duplicate:
            results.append({"filename": filename, "status": "duplicate", "document_id": duplicate.id})
            continue
        document_id, job_id = str(uuid.uuid4()), str(uuid.uuid4())
        original_filename = Path(filename.replace("\\", "/")).name[:255]
        stored_filename = f"{document_id}_{safe_filename(original_filename)}"
        document = Document(
            id=document_id, original_filename=original_filename, stored_filename=stored_filename,
            file_path=None, file_data=content, file_type=file_type, file_size=len(content), file_hash=digest,
            processing_status="queued",
        )
        job = ProcessingJob(id=job_id, document_id=document_id)
        db.add_all([document, job])
        db.commit()
        results.append({"filename": original_filename, "status": "queued", "document_id": document_id, "job_id": job_id})
    return {"results": results, "accepted": sum(row["status"] == "queued" for row in results)}


@router.get("/documents")
def list_documents(
    q: str | None = None,
    file_type: str | None = None,
    status: str | None = None,
    include_invoices: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    invoice_load = selectinload(Document.invoices)
    if include_invoices:
        invoice_load = invoice_load.selectinload(Invoice.line_items)
    statement = select(Document).options(invoice_load)
    if q:
        statement = statement.where(or_(Document.original_filename.ilike(f"%{q}%"), Document.id.ilike(f"%{q}%")))
    if file_type:
        statement = statement.where(Document.file_type == file_type.lower())
    if status:
        statement = statement.where(Document.processing_status == status)
    total = db.scalar(select(func.count()).select_from(statement.subquery())) or 0
    rows = db.scalars(statement.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"items": [serialize_document(row, include_text=False, include_invoices=include_invoices) for row in rows], "total": total, "page": page, "page_size": page_size}


@router.get("/documents/{document_id}")
def get_document(document_id: str, db: Session = Depends(get_db)):
    document = db.execute(
        select(Document).options(
            selectinload(Document.invoices).selectinload(Invoice.line_items),
            selectinload(Document.text_rows),
        ).where(Document.id == document_id)
    ).unique().scalar_one_or_none()
    if document is None:
        raise HTTPException(404, "Document not found.")
    return serialize_document(document)


@router.delete("/documents/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    if document.file_path:
        try:
            delete_file(document.file_path)
        except (ValueError, OSError) as exc:
            raise HTTPException(500, "Stored document could not be safely removed.") from exc
    db.add(AuditLog(document_id=document_id, action="document_deleted", reason="Deleted by workspace user."))
    db.delete(document)
    db.commit()
    return {"deleted": True, "document_id": document_id}


@router.get("/documents/{document_id}/validation")
def get_validation(document_id: str, db: Session = Depends(get_db)):
    if db.get(Document, document_id) is None:
        raise HTTPException(404, "Document not found.")
    errors = db.scalars(select(ValidationError).where(ValidationError.document_id == document_id).order_by(ValidationError.created_at.desc())).all()
    return {"document_id": document_id, "status": "requires_review" if errors else "passed", "errors": [
        {"rule_code": item.rule_code, "severity": item.severity, "message": item.message, "status": item.status}
        for item in errors
    ]}


@router.patch("/documents/{document_id}/corrections")
def correct_invoice(
    document_id: str,
    corrections: list[Correction],
    invoice_id: int | None = Query(None),
    db: Session = Depends(get_db),
):
    invoice_query = select(Invoice).where(Invoice.document_id == document_id).order_by(Invoice.id)
    if invoice_id is not None:
        invoice_query = invoice_query.where(Invoice.id == invoice_id)
    invoice = db.scalar(invoice_query)
    if invoice is None:
        raise HTTPException(404, "Invoice extraction not found.")
    allowed = {
        "invoice_number", "invoice_date", "due_date", "supplier_name", "supplier_address", "supplier_tax_id",
        "customer_name", "customer_address", "subtotal", "discount", "tax", "shipping_cost", "total_amount",
        "currency", "payment_terms", "line_items",
    }
    document = db.get(Document, document_id)
    from decimal import Decimal, InvalidOperation
    from app.validators.financial import persist_validation
    for correction in corrections:
        if correction.field_name not in allowed:
            raise HTTPException(422, f"Unsupported field: {correction.field_name}")
        if correction.field_name == "line_items":
            if not isinstance(correction.corrected_value, list):
                raise HTTPException(422, "Line item correction must be a list.")
            if any(
                value is not None and not value.is_finite()
                for item in correction.corrected_value
                for value in (item.quantity, item.unit_price, item.discount, item.tax, item.line_total)
            ):
                raise HTTPException(422, "Line item amounts must be finite numbers.")
            previous_items = [
                {field: getattr(item, field) for field in (
                    "description", "product_code", "quantity", "unit", "unit_price",
                    "discount", "tax", "line_total",
                )}
                for item in invoice.line_items
            ]
            replacement_items = [item.model_dump() for item in correction.corrected_value]
            invoice.line_items.clear()
            invoice.line_items.extend(LineItem(**item) for item in replacement_items)
            metadata = dict(invoice.field_metadata or {})
            metadata["line_items"] = {
                "confidence": 1.0,
                "source": "manual_review",
                "source_text": f"Manually corrected: {correction.reason}",
            }
            invoice.field_metadata = metadata
            db.add(AuditLog(
                document_id=document_id,
                action="field_corrected",
                field_name="line_items",
                old_value=json.dumps(previous_items, default=str),
                new_value=json.dumps(replacement_items, default=str),
                reason=correction.reason,
            ))
            continue
        old = getattr(invoice, correction.field_name)
        value = correction.corrected_value
        if correction.field_name in {"subtotal", "discount", "tax", "shipping_cost", "total_amount"} and value is not None:
            try:
                value = Decimal(str(value))
            except (InvalidOperation, ValueError) as exc:
                raise HTTPException(422, "Financial correction must be numeric.") from exc
            if not value.is_finite():
                raise HTTPException(422, "Financial correction must be a finite number.")
        setattr(invoice, correction.field_name, value)
        metadata = dict(invoice.field_metadata or {})
        metadata[correction.field_name] = {
            "confidence": 1.0,
            "source": "manual_review",
            "source_text": f"Manually corrected: {correction.reason}",
        }
        invoice.field_metadata = metadata
        db.add(AuditLog(document_id=document_id, action="field_corrected", field_name=correction.field_name, old_value=str(old) if old is not None else None, new_value=str(value) if value is not None else None, reason=correction.reason))
    confidence_scores = [
        float(item["confidence"])
        for item in invoice.field_metadata.values()
        if isinstance(item, dict)
        and isinstance(item.get("confidence"), (int, float))
        and 0 <= float(item["confidence"]) <= 1
    ]
    invoice.confidence = min(confidence_scores) if confidence_scores else None
    related_invoices = db.scalars(select(Invoice).where(Invoice.document_id == document_id).order_by(Invoice.id)).all()
    for index, related_invoice in enumerate(related_invoices):
        persist_validation(db, document, related_invoice, clear_existing=index == 0)
    document.processing_status = "needs_review" if db.scalar(
        select(func.count(ValidationError.id)).where(ValidationError.document_id == document_id)
    ) else "completed"
    db.commit()
    return {"saved": len(corrections), "review_status": invoice.review_status}


@router.get("/documents/{document_id}/audit")
def get_audit(document_id: str, db: Session = Depends(get_db)):
    if db.get(Document, document_id) is None:
        raise HTTPException(404, "Document not found.")
    entries = db.scalars(select(AuditLog).where(AuditLog.document_id == document_id).order_by(AuditLog.created_at.desc())).all()
    return [{"action": row.action, "field_name": row.field_name, "old_value": row.old_value, "new_value": row.new_value, "reason": row.reason, "created_at": row.created_at} for row in entries]


@router.get("/processing/{job_id}/status")
def get_job(job_id: str, db: Session = Depends(get_db)):
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(404, "Processing job not found.")
    return {"job_id": job.id, "document_id": job.document_id, "status": job.job_status, "progress": job.progress, "error": job.error_message}


@router.get("/jobs")
def list_jobs(db: Session = Depends(get_db)):
    rows = db.scalars(select(ProcessingJob).order_by(ProcessingJob.started_at.desc().nullslast()).limit(100)).all()
    return [{"id": row.id, "document_id": row.document_id, "status": row.job_status, "progress": row.progress, "error": row.error_message} for row in rows]


@router.post("/documents/{document_id}/reprocess", status_code=202)
def reprocess_document(document_id: str, db: Session = Depends(get_db)):
    document = db.get(Document, document_id)
    if document is None:
        raise HTTPException(404, "Document not found.")
    job_id = str(uuid.uuid4())
    job = ProcessingJob(id=job_id, document_id=document_id)
    job.available_at = None
    document.processing_status = "queued"
    document.error_message = None
    db.add(job)
    db.commit()
    return {"document_id": document_id, "job_id": job_id, "status": "queued"}


@router.get("/search")
def search_documents(
    q: str = Query(min_length=1, max_length=300),
    mode: str = Query("keyword", pattern="^(keyword|semantic)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    if mode == "semantic":
        try:
            query_vector = asyncio.run(embed_texts([f"query: {q}"]))[0]
        except RuntimeError as exc:
            raise HTTPException(503, str(exc)) from exc
        import numpy as np

        query_array = np.asarray(query_vector, dtype=np.float32)
        query_norm = float(np.linalg.norm(query_array))
        distances = {}
        vectors = db.execute(
            select(DocumentEmbedding.document_id, DocumentEmbedding.embedding)
            .execution_options(stream_results=True, yield_per=256)
        )
        for document_id, embedding in vectors:
            vector = np.asarray(embedding, dtype=np.float32)
            if vector.shape != query_array.shape:
                continue
            vector_norm = float(np.linalg.norm(vector))
            if vector_norm == 0 or query_norm == 0:
                continue
            distance = 1 - float(np.dot(query_array, vector) / (query_norm * vector_norm))
            distances[document_id] = min(distance, distances.get(document_id, math.inf))
        ranked_ids = [
            document_id for document_id, _ in sorted(distances.items(), key=lambda item: item[1])
        ][(page - 1) * page_size:page * page_size]
        documents = db.scalars(
            select(Document).options(selectinload(Document.invoices)).where(Document.id.in_(ranked_ids))
        ).all() if ranked_ids else []
        by_id = {document.id: document for document in documents}
        rows = [by_id[document_id] for document_id in ranked_ids if document_id in by_id]
        return {"mode": mode, "items": [{
            "document_id": row.id, "filename": row.original_filename, "file_type": row.file_type,
            "status": row.processing_status, "invoice_number": row.invoice.invoice_number if row.invoice else None,
            "supplier_name": row.invoice.supplier_name if row.invoice else None,
            "total_amount": row.invoice.total_amount if row.invoice else None,
        } for row in rows]}

    pattern = f"%{q}%"
    statement = select(Document).outerjoin(Invoice, Invoice.document_id == Document.id).outerjoin(ExtractedText, ExtractedText.document_id == Document.id).where(
        or_(Document.original_filename.ilike(pattern), Document.id.ilike(pattern), Invoice.invoice_number.ilike(pattern), Invoice.supplier_name.ilike(pattern), Invoice.customer_name.ilike(pattern), ExtractedText.extracted_text.ilike(pattern))
    ).distinct()
    rows = db.scalars(statement.order_by(Document.created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return {"mode": mode, "items": [{
        "document_id": row.id, "filename": row.original_filename, "file_type": row.file_type,
        "status": row.processing_status, "invoice_number": row.invoice.invoice_number if row.invoice else None,
        "supplier_name": row.invoice.supplier_name if row.invoice else None,
        "total_amount": row.invoice.total_amount if row.invoice else None,
    } for row in rows]}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count(Document.id))) or 0
    completed = db.scalar(select(func.count(Document.id)).where(Document.processing_status == "completed")) or 0
    failed = db.scalar(select(func.count(Document.id)).where(Document.processing_status == "failed")) or 0
    review = db.scalar(select(func.count(Document.id)).where(Document.processing_status == "needs_review")) or 0
    invoices = db.scalar(select(func.count(Invoice.id))) or 0
    errors = db.scalar(
        select(func.count(ValidationError.id))
        .join(Document, ValidationError.document_id == Document.id)
    ) or 0
    return {"total_documents": total, "completed": completed, "processing": total - completed - failed - review, "failed": failed, "needs_review": review, "invoices": invoices, "validation_errors": errors}
