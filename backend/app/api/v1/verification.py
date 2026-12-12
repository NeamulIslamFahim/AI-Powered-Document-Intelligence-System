import re
import uuid
from decimal import Decimal, InvalidOperation

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models import Document, ExtractedText, Invoice

router = APIRouter(prefix="/api/v1/verification", tags=["verification"])
FIELDS = ("invoice_number", "invoice_date", "supplier_name", "customer_name", "subtotal", "tax", "total_amount", "currency")
NUMERIC_FIELDS = {"subtotal", "tax", "total_amount"}
SUPPORTED_DOCUMENT_TYPES = {"pdf", "jpg", "png", "tiff", "xlsx", "xls", "csv"}


class CompareRequest(BaseModel):
    document_ids: list[str] = Field(default_factory=list, max_length=20)
    source_document_ids: list[str] = Field(default_factory=list, max_length=20)
    target_document_ids: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_selection(self):
        if self.source_document_ids or self.target_document_ids:
            if not self.source_document_ids or not self.target_document_ids:
                raise ValueError("Select files for both sides of the comparison.")
            if set(self.source_document_ids) & set(self.target_document_ids):
                raise ValueError("A file cannot be compared with itself.")
            if len(self.source_document_ids) != len(set(self.source_document_ids)):
                raise ValueError("Select each source file only once.")
            if len(self.target_document_ids) != len(set(self.target_document_ids)):
                raise ValueError("Select each comparison file only once.")
        elif len(self.document_ids) < 2:
            raise ValueError("Select at least two files to compare.")
        elif len(self.document_ids) != len(set(self.document_ids)):
            raise ValueError("Select each file only once.")
        return self


def normalize(value):
    return re.sub(r"\s+", " ", str(value or "")).strip().casefold()


def equal(field, left, right, tolerance=Decimal("0.02")):
    if left is None or right is None:
        return left is right
    if field in {"subtotal", "tax", "total_amount"}:
        try:
            return abs(Decimal(str(left)) - Decimal(str(right))) <= tolerance
        except InvalidOperation:
            return False
    return normalize(left) == normalize(right)


def _field_results(left, right, tolerance=Decimal("0.02")):
    fields = []
    for name in FIELDS:
        left_value = getattr(left, name, None) if left else None
        right_value = getattr(right, name, None) if right else None
        fields.append({
            "field": name,
            "left_value": str(left_value) if isinstance(left_value, Decimal) else left_value,
            "right_value": str(right_value) if isinstance(right_value, Decimal) else right_value,
            "status": "match" if equal(name, left_value, right_value, tolerance) else "missing" if left_value is None or right_value is None else "mismatch",
        })
    return fields


def _result_status(fields):
    statuses = {field["status"] for field in fields}
    if "mismatch" in statuses:
        return "mismatch"
    if "missing" in statuses:
        return "missing"
    return "match"


@router.post("/documents-to-documents")
@router.post("/pdf-to-pdf", include_in_schema=False)
def compare_pdfs(request: CompareRequest, db: Session = Depends(get_db)):
    source_ids = request.source_document_ids or request.document_ids
    target_ids = request.target_document_ids or request.document_ids
    selected_ids = list(dict.fromkeys(source_ids + target_ids))
    documents = db.scalars(
        select(Document).options(selectinload(Document.invoices)).where(Document.id.in_(selected_ids))
    ).all()
    mapped = {document.id: document for document in documents}
    if len(mapped) != len(selected_ids):
        raise HTTPException(404, "One or more documents were not found.")
    if any(mapped[document_id].file_type not in SUPPORTED_DOCUMENT_TYPES for document_id in selected_ids):
        raise HTTPException(422, "One or more selected files have an unsupported type.")
    results = []
    pairs = (
        [(source_id, target_id) for source_id in source_ids for target_id in target_ids]
        if request.source_document_ids or request.target_document_ids
        else [(source_id, target_id) for index, source_id in enumerate(source_ids) for target_id in source_ids[index + 1:]]
    )
    for first_id, second_id in pairs:
        first, second = mapped[first_id], mapped[second_id]
        right_invoices = list(second.invoices)
        matched_right = set()
        if not first.invoices and not right_invoices:
            results.append({
                "source_document_id": first_id,
                "target_document_id": second_id,
                "source_filename": first.original_filename,
                "target_filename": second.original_filename,
                "status": "no_invoice_data",
                "invoice_number": None,
                "fields": [],
            })
            continue
        if not first.invoices:
            for right_invoice in right_invoices:
                fields = _field_results(None, right_invoice)
                results.append({
                    "source_document_id": first_id,
                    "target_document_id": second_id,
                    "source_filename": first.original_filename,
                    "target_filename": second.original_filename,
                    "invoice_number": right_invoice.invoice_number,
                    "status": "missing_record",
                    "fields": fields,
                })
            continue
        for left_invoice in first.invoices:
            left_number = normalize(left_invoice.invoice_number)
            candidates = [
                (index, invoice) for index, invoice in enumerate(right_invoices)
                if index not in matched_right
                and left_number
                and normalize(invoice.invoice_number) == left_number
            ]
            if left_invoice.supplier_name:
                same_supplier = [
                    item for item in candidates
                    if not item[1].supplier_name or normalize(item[1].supplier_name) == normalize(left_invoice.supplier_name)
                ]
                candidates = same_supplier or candidates
            if candidates:
                index, right_invoice = candidates[0]
                matched_right.add(index)
                fields = _field_results(left_invoice, right_invoice)
                results.append({
                    "source_document_id": first_id,
                    "target_document_id": second_id,
                    "source_filename": first.original_filename,
                    "target_filename": second.original_filename,
                    "invoice_number": left_invoice.invoice_number,
                    "status": _result_status(fields),
                    "fields": fields,
                })
            else:
                fields = _field_results(left_invoice, None)
                results.append({
                    "source_document_id": first_id,
                    "target_document_id": second_id,
                    "source_filename": first.original_filename,
                    "target_filename": second.original_filename,
                    "invoice_number": left_invoice.invoice_number,
                    "status": "missing_record",
                    "fields": fields,
                })
        for index, right_invoice in enumerate(right_invoices):
            if index in matched_right:
                continue
            fields = _field_results(None, right_invoice)
            results.append({
                "source_document_id": first_id,
                "target_document_id": second_id,
                "source_filename": first.original_filename,
                "target_filename": second.original_filename,
                "invoice_number": right_invoice.invoice_number,
                "status": "missing_record",
                "fields": fields,
            })
    return {"comparison_id": str(uuid.uuid4()), "comparisons": results}


class PdfSpreadsheetRequest(BaseModel):
    pdf_document_ids: list[str] = Field(min_length=1, max_length=20)
    spreadsheet_document_ids: list[str] = Field(default_factory=list, max_length=20)
    spreadsheet_document_id: str | None = None
    column_mapping: dict[str, str] = Field(default_factory=dict)
    tolerance: Decimal = Decimal("0.02")

    @model_validator(mode="after")
    def validate_selection(self):
        if not self.spreadsheet_document_ids and self.spreadsheet_document_id:
            self.spreadsheet_document_ids = [self.spreadsheet_document_id]
        if not self.spreadsheet_document_ids:
            raise ValueError("Select at least one spreadsheet.")
        if len(self.pdf_document_ids) != len(set(self.pdf_document_ids)):
            raise ValueError("Select each PDF only once.")
        if len(self.spreadsheet_document_ids) != len(set(self.spreadsheet_document_ids)):
            raise ValueError("Select each spreadsheet only once.")
        return self


def parse_cells(text):
    parsed = {}
    for cell in text.split(" | "):
        if ": " in cell:
            key, value = cell.split(": ", 1)
            parsed[normalize(key)] = value
    return parsed


@router.post("/pdf-to-excel")
def compare_pdf_to_excel(request: PdfSpreadsheetRequest, db: Session = Depends(get_db)):
    spreadsheet_documents = db.scalars(
        select(Document).where(Document.id.in_(request.spreadsheet_document_ids))
    ).all()
    spreadsheet_map = {document.id: document for document in spreadsheet_documents}
    if len(spreadsheet_map) != len(request.spreadsheet_document_ids):
        raise HTTPException(404, "One or more spreadsheets were not found.")
    if any(document.file_type not in {"xlsx", "xls", "csv"} for document in spreadsheet_documents):
        raise HTTPException(422, "All selected comparison files must be spreadsheets or CSVs.")
    documents = db.scalars(
        select(Document).options(selectinload(Document.invoices)).where(Document.id.in_(request.pdf_document_ids))
    ).all()
    mapped = {document.id: document for document in documents}
    if len(mapped) != len(set(request.pdf_document_ids)):
        raise HTTPException(404, "One or more PDF documents were not found.")
    if any(mapped[item].file_type != "pdf" for item in request.pdf_document_ids):
        raise HTTPException(422, "Source documents must be PDFs.")
    rows_by_spreadsheet = {}
    for spreadsheet_id in request.spreadsheet_document_ids:
        extracted = db.scalars(select(ExtractedText).where(
            ExtractedText.document_id == spreadsheet_id, ExtractedText.row_number.is_not(None)
        )).all()
        rows_by_spreadsheet[spreadsheet_id] = [
            {"sheet": row.sheet_name, "row": row.row_number, "values": parse_cells(row.extracted_text)}
            for row in extracted
        ]
    column_mapping = request.column_mapping or {
        "invoice_number": "Invoice Number", "supplier_name": "Supplier Name",
        "customer_name": "Customer Name", "subtotal": "Subtotal", "tax": "Tax",
        "total_amount": "Total", "currency": "Currency",
    }
    matched_spreadsheet_rows = set()
    results = []
    for document_id in request.pdf_document_ids:
        pdf_document = mapped[document_id]
        if not pdf_document.invoices:
            results.append({"source_document_id": document_id, "pdf_filename": pdf_document.original_filename, "status": "no_invoice_data", "fields": []})
            continue
        for invoice in pdf_document.invoices:
            number_key = normalize(column_mapping.get("invoice_number", "Invoice Number"))
            matches = []
            for spreadsheet_id, spreadsheet_rows in rows_by_spreadsheet.items():
                for row in spreadsheet_rows:
                    if invoice.invoice_number and normalize(row["values"].get(number_key)) == normalize(invoice.invoice_number):
                        matches.append((spreadsheet_id, row))
            if not matches:
                results.append({
                    "source_document_id": document_id,
                    "pdf_filename": pdf_document.original_filename,
                    "invoice_number": invoice.invoice_number,
                    "status": "missing_record",
                    "fields": [],
                })
                continue
            for spreadsheet_id, row in matches:
                matched_spreadsheet_rows.add((spreadsheet_id, row["sheet"], row["row"]))
                compared = []
                for field, column in column_mapping.items():
                    if field not in FIELDS:
                        continue
                    left = getattr(invoice, field, None)
                    right = row["values"].get(normalize(column))
                    is_match = equal(field, left, right, request.tolerance)
                    diff = None
                    if field in NUMERIC_FIELDS and left is not None and right is not None:
                        try:
                            diff = str((Decimal(str(left)) - Decimal(str(right))).quantize(Decimal("0.01")))
                        except InvalidOperation:
                            pass
                    compared.append({
                        "field": field,
                        "pdf_value": str(left) if isinstance(left, Decimal) else left,
                        "spreadsheet_value": right,
                        "difference": diff,
                        "spreadsheet_document_id": spreadsheet_id,
                        "spreadsheet_filename": spreadsheet_map[spreadsheet_id].original_filename,
                        "sheet_name": row["sheet"],
                        "row_number": row["row"],
                        "status": "match" if is_match else "missing" if left is None or right is None else "mismatch",
                    })
                statuses = {item["status"] for item in compared}
                results.append({
                    "source_document_id": document_id,
                    "pdf_filename": pdf_document.original_filename,
                    "spreadsheet_document_id": spreadsheet_id,
                    "spreadsheet_filename": spreadsheet_map[spreadsheet_id].original_filename,
                    "sheet_name": row["sheet"],
                    "row_number": row["row"],
                    "invoice_number": invoice.invoice_number,
                    "status": "mismatch" if "mismatch" in statuses else "missing" if "missing" in statuses else "match",
                    "fields": compared,
                })

    unmatched = []
    for spreadsheet_id, spreadsheet_rows in rows_by_spreadsheet.items():
        for row in spreadsheet_rows:
            if (spreadsheet_id, row["sheet"], row["row"]) not in matched_spreadsheet_rows:
                unmatched.append({
                    "spreadsheet_document_id": spreadsheet_id,
                    "spreadsheet_filename": spreadsheet_map[spreadsheet_id].original_filename,
                    "sheet_name": row["sheet"],
                    "row_number": row["row"],
                    "invoice_number": row["values"].get(normalize(column_mapping.get("invoice_number", "Invoice Number"))),
                })
    return {
        "comparison_id": str(uuid.uuid4()),
        "summary": {
            "comparisons": len(results),
            "matches": sum(item["status"] == "match" for item in results),
            "mismatches": sum(item["status"] == "mismatch" for item in results),
            "missing_records": sum(item["status"] == "missing_record" for item in results),
            "unmatched_spreadsheet_records": len(unmatched),
        },
        "results": results,
        "unmatched_spreadsheet_records": unmatched,
    }
