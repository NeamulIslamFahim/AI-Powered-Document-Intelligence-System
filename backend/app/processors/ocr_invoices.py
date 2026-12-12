import re
from collections import OrderedDict

from app.processors.tabular_invoices import (
    INVOICE_FIELDS,
    PDF_ITEM_PATTERN,
    _canonical_columns,
    _decimal,
    _parse_date,
    _parse_line_items,
    extract_tabular_invoices,
)


def extract_pdf_table_invoices(rows: list[dict]) -> list[dict]:
    """Read invoice tables found in a PDF, including tables on scanned/OCR pages."""
    table_rows = []
    for page in rows:
        for table in page.get("tables", []):
            if len(table) < 2:
                continue
            headers = [" ".join(str(value or "").split()) for value in table[0]]
            mapped_headers = _canonical_columns({header: "x" for header in headers})
            if "invoice_number" not in mapped_headers:
                continue
            for values in table[1:]:
                cells = {
                    header: str(value or "").strip()
                    for header, value in zip(headers, values)
                }
                table_rows.append({
                    "cells": cells,
                    "text": " | ".join(" ".join(value.split()) for value in cells.values()),
                })
    return extract_tabular_invoices(table_rows)


def _label_value(block: str, labels: str):
    match = re.search(
        rf"(?im)^\s*(?:{labels})\s*(?:[:#-])\s*(.+?)\s*$",
        block,
    )
    return " ".join(match.group(1).split()) if match else None


def _extract_block(block: str):
    record = {field: None for field in INVOICE_FIELDS}
    record["line_items"] = []
    record["invoice_number"] = _label_value(block, r"invoice\s*(?:number|no\.?|#|id)")
    if not record["invoice_number"]:
        match = re.search(r"\b(INV[-/ ]?[A-Z0-9][A-Z0-9/-]{2,})\b", block, re.IGNORECASE)
        record["invoice_number"] = re.sub(r"\s+", "", match.group(1)) if match else None
    record["invoice_date"] = _parse_date(_label_value(block, r"invoice\s*date|issue\s*date|date\s*issued"))
    record["due_date"] = _parse_date(_label_value(block, r"due\s*date|payment\s*due"))
    record["supplier_name"] = _label_value(block, r"supplier(?:\s*name)?|vendor(?:\s*name)?|seller")
    record["supplier_address"] = _label_value(block, r"supplier\s*address|vendor\s*address")
    record["supplier_tax_id"] = _label_value(block, r"(?:supplier\s*)?(?:tax\s*id|vat\s*(?:number|id))")
    record["customer_name"] = _label_value(block, r"customer(?:\s*name)?|client(?:\s*name)?|bill\s*to")
    record["customer_address"] = _label_value(block, r"customer\s*address|client\s*address|billing\s*address")
    record["payment_terms"] = _label_value(block, r"payment\s*terms?")

    amount_labels = {
        "subtotal": r"sub\s*total|subtotal",
        "discount": r"discount",
        "tax": r"tax|vat",
        "shipping_cost": r"shipping|freight|delivery",
        "total_amount": r"grand\s*total|total\s*(?:amount|due)?|amount\s*due",
    }
    for field, labels in amount_labels.items():
        value = _label_value(block, labels)
        if value:
            record[field] = _decimal(value)

    currency = re.search(r"\b(USD|EUR|GBP|CAD|AUD|BDT|INR|JPY|CNY)\b", block, re.IGNORECASE)
    record["currency"] = currency.group(1).upper() if currency else None

    item_lines = []
    in_items = False
    for line in block.splitlines():
        clean = " ".join(line.split())
        if re.search(r"line\s*items?|description\s+(?:qty|quantity)|item\s+description", clean, re.IGNORECASE):
            in_items = True
            continue
        if in_items and re.match(r"(?:sub\s*total|tax|shipping|grand\s*total|total\b)", clean, re.IGNORECASE):
            in_items = False
        if in_items or PDF_ITEM_PATTERN.match(clean):
            item_lines.append(clean)
    if item_lines:
        record["line_items"] = _parse_line_items("\n".join(item_lines))

    populated = sum(record.get(field) not in (None, "") for field in INVOICE_FIELDS)
    if not record["invoice_number"] and populated < 3:
        return None
    record["field_metadata"] = {
        "overall": {"confidence": 0.75, "source_text": block[:1000]}
    }
    return record


def extract_ocr_invoices(rows: list[dict]) -> list[dict]:
    """Structure OCR text locally for PDFs/images without calling an LLM API."""
    if any(row.get("tables") for row in rows):
        table_records = extract_pdf_table_invoices(rows)
        if table_records:
            return table_records

    text = "\n".join(row.get("text", "") for row in rows if row.get("text"))
    if not text.strip():
        return []
    invoice_marker = re.compile(
        r"(?im)^\s*(?:invoice\s*(?:number|no\.?|#|id)\s*[:#-]\s*|INV[-/ ]?[A-Z0-9][A-Z0-9/-]{2,})"
    )
    matches = list(invoice_marker.finditer(text))
    blocks = []
    if len(matches) > 1:
        if matches[0].start() > 0:
            blocks.append(text[:matches[0].start()])
        blocks.extend(text[m.start():matches[index + 1].start() if index + 1 < len(matches) else len(text)] for index, m in enumerate(matches))
    else:
        blocks = [text]

    records = OrderedDict()
    for block in blocks:
        record = _extract_block(block)
        if record is None:
            continue
        identity = (str(record.get("invoice_number") or "").casefold(), str(record.get("supplier_name") or "").casefold())
        if identity in records:
            current = records[identity]
            for field in INVOICE_FIELDS:
                if current.get(field) in (None, "") and record.get(field) not in (None, ""):
                    current[field] = record[field]
            current["line_items"].extend(record["line_items"])
            current["field_metadata"]["overall"]["source_text"] = (
                current["field_metadata"]["overall"]["source_text"] + "\n" + block
            )[:1000]
        else:
            records[identity] = record
    return list(records.values())
