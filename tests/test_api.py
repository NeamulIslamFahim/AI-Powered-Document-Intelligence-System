from fastapi.testclient import TestClient

from app.api.v1 import documents as documents_api
from app.core.database import get_db
from app.main import app
from app.models import Document, DocumentEmbedding, Invoice, LineItem


def test_keyword_search_endpoint_uses_document_and_invoice_data(db_session):
    document = Document(
        id="doc-1", original_filename="invoice.pdf", stored_filename="invoice.pdf", file_path="invoice",
        file_type="pdf", file_size=10, file_hash="c" * 64, processing_status="completed",
    )
    document.invoice = Invoice(document_id="doc-1", invoice_number="INV-88", supplier_name="Fabrikam")
    db_session.add(document)
    db_session.commit()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        response = TestClient(app).get("/api/v1/search?q=INV-88")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["items"][0]["invoice_number"] == "INV-88"


def test_upload_endpoint_rejects_bad_file_content(db_session, monkeypatch):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    monkeypatch.setattr(documents_api.settings, "storage_path", __import__("pathlib").Path("unused-test-storage"))
    try:
        response = TestClient(app).post(
            "/api/v1/documents/upload",
            files=[("files", ("broken.pdf", b"not a pdf", "application/pdf"))],
        )
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 202
    assert response.json()["results"][0]["status"] == "rejected"


def test_manual_correction_updates_value_confidence_and_audit(db_session):
    document = Document(
        id="doc-2", original_filename="review.pdf", stored_filename="review.pdf", file_path="review",
        file_type="pdf", file_size=10, file_hash="d" * 64, processing_status="needs_review",
    )
    document.invoice = Invoice(document_id="doc-2", supplier_name="Old supplier", confidence=0.4)
    db_session.add(document)
    db_session.commit()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        client = TestClient(app)
        response = client.patch(
            "/api/v1/documents/doc-2/corrections",
            json=[{
                "field_name": "supplier_name",
                "corrected_value": "Verified supplier",
                "reason": "Confirmed against signed contract",
            }],
        )
        audit = client.get("/api/v1/documents/doc-2/audit")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["saved"] == 1
    assert audit.json()[0]["new_value"] == "Verified supplier"
    assert document.invoice.field_metadata["supplier_name"]["source"] == "manual_review"


def test_semantic_search_ranks_documents_by_cosine_similarity(db_session, monkeypatch):
    matching = Document(
        id="semantic-1", original_filename="match.pdf", stored_filename="match.pdf", file_path="match",
        file_type="pdf", file_size=10, file_hash="e" * 64,
    )
    distant = Document(
        id="semantic-2", original_filename="distant.pdf", stored_filename="distant.pdf", file_path="distant",
        file_type="pdf", file_size=10, file_hash="f" * 64,
    )
    db_session.add_all([
        matching,
        distant,
        DocumentEmbedding(document_id="semantic-1", chunk_index=0, content="related", embedding=[1.0, 0.0]),
        DocumentEmbedding(document_id="semantic-2", chunk_index=0, content="unrelated", embedding=[0.0, 1.0]),
    ])
    db_session.commit()

    async def fake_embedding(_texts):
        return [[1.0, 0.0]]

    def override_db():
        yield db_session

    monkeypatch.setattr(documents_api.settings, "embedding_api_key", "test-token")
    monkeypatch.setattr(documents_api, "embed_texts", fake_embedding)
    app.dependency_overrides[get_db] = override_db
    try:
        response = TestClient(app).get("/api/v1/search?q=related&mode=semantic")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert response.json()["items"][0]["document_id"] == "semantic-1"


def test_manual_review_can_replace_line_items_and_audit_the_change(db_session):
    document = Document(
        id="doc-lines", original_filename="lines.pdf", stored_filename="lines.pdf", file_path="lines",
        file_type="pdf", file_size=10, file_hash="7" * 64, processing_status="needs_review",
    )
    document.invoice = Invoice(document_id="doc-lines")
    document.invoice.line_items.append(LineItem(description="Wrong item", quantity=1, unit_price=10, line_total=10))
    db_session.add(document)
    db_session.commit()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        client = TestClient(app)
        response = client.patch(
            "/api/v1/documents/doc-lines/corrections",
            json=[{
                "field_name": "line_items",
                "corrected_value": [{
                    "description": "Correct item",
                    "product_code": "SKU-2",
                    "quantity": 2,
                    "unit": "each",
                    "unit_price": 5,
                    "discount": 1,
                    "tax": 0.9,
                    "line_total": 9.9,
                }],
                "reason": "Verified against source invoice",
            }],
        )
        audit = client.get("/api/v1/documents/doc-lines/audit")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    assert document.invoice.line_items[0].description == "Correct item"
    assert any(item["field_name"] == "line_items" for item in audit.json())
