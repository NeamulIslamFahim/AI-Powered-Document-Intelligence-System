from scripts.evaluate_extraction import _normalize


def test_evaluation_normalizes_numeric_values_and_case_insensitive_text():
    assert _normalize("20.000", "total_amount") == _normalize(20, "total_amount")
    assert _normalize("Invoice 4", "supplier_name") == _normalize("  invoice   4 ", "supplier_name")
    assert _normalize("001", "invoice_number") != _normalize("1", "invoice_number")


def test_evaluation_normalizes_line_items_without_order_dependence():
    expected = [{"description": "Paper"}, {"description": "Ink"}]
    actual = [{"description": "Ink"}, {"description": "Paper"}]

    assert _normalize(expected, "line_items") == _normalize(actual, "line_items")


def test_evaluation_reports_measured_field_and_document_metrics(monkeypatch):
    import asyncio

    import scripts.evaluate_extraction as evaluation

    async def extract(_source_text):
        return {"invoice_number": "INV-9", "total_amount": 40}

    monkeypatch.setattr(evaluation, "extract_invoice", extract)
    report = asyncio.run(evaluation.evaluate([{
        "source_text": "invoice text",
        "expected": {"invoice_number": "INV-9", "total_amount": "40.00"},
    }]))

    assert report["document_success_rate"] == 1
    assert report["document_failure_rate"] == 0
    assert report["field_accuracy"]["invoice_number"]["accuracy"] == 1
    assert report["field_accuracy"]["total_amount"]["accuracy"] == 1
