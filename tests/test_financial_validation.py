from decimal import Decimal

from app.models import Document, Invoice, LineItem
from app.validators.financial import persist_validation, validate_invoice


def make_invoice(document_id, **overrides):
    values = {
        "document_id": document_id,
        "invoice_number": "INV-1",
        "invoice_date": "2025-01-10",
        "supplier_name": "Contoso",
        "subtotal": Decimal("20"),
        "tax": Decimal("2"),
        "total_amount": Decimal("22"),
        "currency": "USD",
        "confidence": 0.95,
    }
    values.update(overrides)
    return Invoice(**values)


def test_validation_accepts_consistent_invoice_and_line_item():
    invoice = make_invoice("doc-1")
    invoice.line_items.append(LineItem(
        description="Product",
        quantity=Decimal("2"),
        unit_price=Decimal("10"),
        tax=Decimal("2"),
        line_total=Decimal("22"),
    ))

    assert validate_invoice(invoice) == []


def test_validation_flags_inconsistent_amounts_and_low_confidence():
    invoice = make_invoice("doc-1", total_amount=Decimal("25"), confidence=0.2)
    invoice.line_items.append(LineItem(
        description="Product",
        quantity=Decimal("2"),
        unit_price=Decimal("10"),
        tax=Decimal("2"),
        line_total=Decimal("24"),
    ))

    codes = {code for code, _, _ in validate_invoice(invoice)}

    assert {"TOTAL_MISMATCH", "LINE_TOTAL_MISMATCH", "LOW_CONFIDENCE"} <= codes


def test_duplicate_invoice_is_flagged_for_manual_review(db_session):
    first = Document(
        id="doc-1", original_filename="one.pdf", stored_filename="one.pdf", file_path="one",
        file_type="pdf", file_size=1, file_hash="a" * 64,
    )
    second = Document(
        id="doc-2", original_filename="two.pdf", stored_filename="two.pdf", file_path="two",
        file_type="pdf", file_size=1, file_hash="b" * 64,
    )
    first.invoice = make_invoice("doc-1")
    second.invoice = make_invoice("doc-2", invoice_number=" inv-1 ", supplier_name="CONTOSO")
    db_session.add_all([first, second])
    db_session.flush()

    persist_validation(db_session, second, second.invoice)
    db_session.flush()

    assert second.processing_status == "needs_review"
    assert any(issue.rule_code == "POTENTIAL_DUPLICATE" for issue in second.validation_errors)


def test_non_finite_amounts_are_reported():
    invoice = make_invoice("doc-1", subtotal=Decimal("NaN"))

    assert "INVALID_AMOUNT" in {code for code, _, _ in validate_invoice(invoice)}
