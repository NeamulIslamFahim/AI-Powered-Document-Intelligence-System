from decimal import Decimal, InvalidOperation

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Document, Invoice, ValidationError

MONEY_TOLERANCE = Decimal("0.02")
REQUIRED_FIELDS = ("invoice_number", "invoice_date", "supplier_name", "subtotal", "tax", "total_amount", "currency")
AMOUNT_FIELDS = ("subtotal", "discount", "tax", "shipping_cost", "total_amount")


def _decimal(value):
    if value is None:
        return None
    try:
        number = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None
    return number if number.is_finite() else None


def validate_invoice(invoice: Invoice) -> list[tuple[str, str, str]]:
    issues = []
    for field in REQUIRED_FIELDS:
        value = getattr(invoice, field, None)
        if value is None or value == "":
            issues.append(("MISSING_FIELD", "medium", f"Required field '{field}' is missing."))

    amounts = {}
    for field in AMOUNT_FIELDS:
        raw_value = getattr(invoice, field, None)
        if raw_value is not None:
            amount = _decimal(raw_value)
            if amount is None:
                issues.append(("INVALID_AMOUNT", "high", f"Amount field '{field}' is not a finite number."))
            else:
                amounts[field] = amount

    if all(field in amounts for field in ("subtotal", "tax", "total_amount")):
        expected = (
            amounts["subtotal"]
            - amounts.get("discount", Decimal("0"))
            + amounts["tax"]
            + amounts.get("shipping_cost", Decimal("0"))
        )
        if abs(expected - amounts["total_amount"]) > MONEY_TOLERANCE:
            issues.append((
                "TOTAL_MISMATCH",
                "high",
                "Total does not equal subtotal minus discount plus tax and shipping.",
            ))

    calculated_lines = []
    calculated_subtotal = []
    all_lines_calculable = bool(invoice.line_items)
    for item in invoice.line_items:
        parsed = {}
        for field in ("quantity", "unit_price", "discount", "tax", "line_total"):
            raw_value = getattr(item, field)
            parsed[field] = _decimal(raw_value)
            if raw_value is not None and parsed[field] is None:
                issues.append((
                    "INVALID_LINE_ITEM_AMOUNT",
                    "high",
                    f"Line item '{item.description or 'unnamed'}' has an invalid {field} value.",
                ))
        quantity = parsed["quantity"]
        unit_price = parsed["unit_price"]
        line_total = parsed["line_total"]
        discount = parsed["discount"] or Decimal("0")
        tax = parsed["tax"] or Decimal("0")
        if quantity is None or unit_price is None:
            all_lines_calculable = False
            continue
        expected_line_total = quantity * unit_price - discount + tax
        calculated_lines.append(expected_line_total)
        calculated_subtotal.append(quantity * unit_price - discount)
        if line_total is not None and abs(expected_line_total - line_total) > MONEY_TOLERANCE:
            issues.append((
                "LINE_TOTAL_MISMATCH",
                "high",
                f"Line item '{item.description or 'unnamed'}' total is inconsistent with quantity, price, discount, and tax.",
            ))

    if (
        all_lines_calculable
        and len(calculated_subtotal) == len(invoice.line_items)
        and "subtotal" in amounts
        and abs(sum(calculated_subtotal, Decimal("0")) - amounts["subtotal"]) > MONEY_TOLERANCE
    ):
        issues.append((
            "LINE_SUBTOTAL_MISMATCH",
            "high",
            "The sum of calculated line items does not equal the invoice subtotal.",
        ))

    if invoice.confidence is not None and invoice.confidence < settings.min_extraction_confidence:
        issues.append((
            "LOW_CONFIDENCE",
            "medium",
            f"Extraction confidence is below the configured threshold ({settings.min_extraction_confidence:.2f}).",
        ))
    return issues


def persist_validation(db: Session, document: Document, invoice: Invoice, clear_existing: bool = True):
    if clear_existing:
        db.query(ValidationError).filter(ValidationError.document_id == document.id).delete()
    issues = validate_invoice(invoice)

    if invoice.invoice_number and invoice.supplier_name:
        normalized_number = invoice.invoice_number.strip().casefold()
        normalized_supplier = invoice.supplier_name.strip().casefold()
        candidates = db.scalars(select(Invoice).where(
            Invoice.id != invoice.id,
            func.lower(func.trim(Invoice.invoice_number)) == normalized_number,
        )).all()
        for candidate in candidates:
            if (candidate.supplier_name or "").strip().casefold() == normalized_supplier:
                issues.append((
                    "POTENTIAL_DUPLICATE",
                    "high",
                    f"Matching invoice number and supplier found in document {candidate.document_id}.",
                ))

    for code, severity, message in issues:
        db.add(ValidationError(
            document_id=document.id,
            rule_code=code,
            severity=severity,
            message=message,
        ))
    invoice.review_status = "pending" if issues else "approved"
    if issues:
        document.processing_status = "needs_review"
    return issues
