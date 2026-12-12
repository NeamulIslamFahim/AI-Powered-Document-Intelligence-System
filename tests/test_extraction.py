import json

import pytest

from app.ai import extraction


def test_extract_invoice_sends_all_chunks_and_merges_line_items(monkeypatch):
    responses = [
        {"invoice_number": "INV-4", "line_items": [{"description": "Paper"}], "field_metadata": {"invoice_number": {"confidence": 0.9}}},
        {"supplier_name": "Northwind", "line_items": [{"description": "Ink"}], "field_metadata": {"supplier_name": {"confidence": 0.8}}},
    ]
    requests = []

    class Response:
        def __init__(self, value):
            self.value = value

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": json.dumps(self.value)}}]}

    class Client:
        def __init__(self, timeout):
            self.timeout = timeout

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def post(self, url, headers, json):
            requests.append(json["messages"][1]["content"])
            return Response(responses[len(requests) - 1])

    monkeypatch.setattr(extraction.settings, "llm_api_key", "test-token")
    monkeypatch.setattr(extraction.httpx, "AsyncClient", Client)
    progress = []
    result = __import__("asyncio").run(extraction.extract_invoice(
        "A" * (extraction.TEXT_CHUNK_SIZE + 1),
        lambda complete, total: progress.append((complete, total)),
    ))

    assert len(requests) == 2
    assert "".join(requests).replace("\n", "") == "A" * (extraction.TEXT_CHUNK_SIZE + 1)
    assert result["invoice_number"] == "INV-4"
    assert result["supplier_name"] == "Northwind"
    assert [item["description"] for item in result["line_items"]] == ["Paper", "Ink"]
    assert progress == [(1, 2), (2, 2)]


def test_invoice_validation_rejects_malformed_numeric_fields():
    with pytest.raises(ValueError, match="Invalid numeric value"):
        extraction._validate_invoice({"subtotal": "not a number"})


def test_invoice_merge_keeps_unknown_fields_null():
    result = extraction._merge_extractions([
        extraction._validate_invoice({"invoice_number": "INV-5"}),
        extraction._validate_invoice({"supplier_name": "Contoso"}),
    ])
    assert result["invoice_number"] == "INV-5"
    assert result["supplier_name"] == "Contoso"
    assert result["total_amount"] is None
