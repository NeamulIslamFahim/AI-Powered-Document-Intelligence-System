import re
from collections import OrderedDict
from decimal import Decimal, InvalidOperation


HEADER_ALIASES = {
    "invoice_number": {"invoice", "invoicenumber", "invoiceno", "invoicenum", "invoiceid", "invoicereference"},
    "invoice_date": {"date", "invoicedate", "issuedate", "dateissued"},
    "due_date": {"duedate", "paymentduedate"},
    "supplier_name": {"supplier", "suppliername", "vendor", "vendorname", "sellername", "merchantname"},
    "supplier_address": {"supplieraddress", "vendoraddress", "selleraddress"},
    "supplier_tax_id": {"suppliertaxid", "vendortaxid", "taxid", "vatnumber", "vatid"},
    "customer_name": {"customer", "customername", "clientname", "buyername", "billtoname"},
    "customer_address": {"customeraddress", "clientaddress", "buyeraddress", "billtoaddress"},
    "subtotal": {"subtotal", "sub_total", "netamount"},
    "discount": {"discount", "discountamount"},
    "tax": {"tax", "taxamount", "vat", "vatamount"},
    "shipping_cost": {"shipping", "shippingcost", "freight", "deliverycost"},
    "total_amount": {"total", "totalamount", "grandtotal", "amountdue", "invoicetotal"},
    "currency": {"curr", "currency", "currencycode"},
    "payment_terms": {"paymentterms", "paymentterm"},
    "line_items_text": {"lineitems", "items", "itemdetails", "products"},
    "description": {"description", "itemdescription", "productdescription", "productname", "itemname"},
    "product_code": {"productcode", "itemcode", "sku", "code"},
    "quantity": {"quantity", "qty", "units"},
    "unit": {"unit", "unitofmeasure", "uom"},
    "unit_price": {"unitprice", "priceperunit", "rate"},
    "line_total": {"linetotal", "extendedamount", "lineamount", "amount"},
}
HEADER_ALIASES["subtotal"].add("sub_total")

INVOICE_FIELDS = (
    "invoice_number", "invoice_date", "due_date", "supplier_name", "supplier_address",
    "supplier_tax_id", "customer_name", "customer_address", "subtotal", "discount",
    "tax", "shipping_cost", "total_amount", "currency", "payment_terms",
)
MONEY_FIELDS = {"subtotal", "discount", "tax", "shipping_cost", "total_amount", "unit_price", "line_total"}
ITEM_PATTERN = re.compile(
    r"^(?P<description>.*?)\s*\(Qty:\s*(?P<quantity>[\d,]+(?:\.\d+)?)\s*@\s*(?P<unit_price>[^)]+)\)\s*$",
    flags=re.IGNORECASE,
)
PDF_ITEM_PATTERN = re.compile(
    r"^\s*(?P<quantity>[\d,]+(?:\.\d+)?)\s*[�×xX*]\s*(?P<description>.+?)\s*@\s*(?P<unit_price>[\d,]+(?:\.\d+)?)\s*(?:=\s*(?P<line_total>[\d,]+(?:\.\d+)?))?\s*$",
    flags=re.IGNORECASE | re.MULTILINE | re.DOTALL,
)


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]", "", value.casefold())


def _decimal(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    negative = text.startswith("(") and text.endswith(")")
    text = re.sub(r"[^0-9,.\-]", "", text)
    if "," in text and "." in text:
        text = text.replace(",", "") if text.rfind(".") > text.rfind(",") else text.replace(".", "").replace(",", ".")
    elif "," in text:
        tail = text.rsplit(",", 1)[-1]
        text = text.replace(",", ".") if len(tail) in (1, 2, 3) and len(text.split(",")) == 2 else text.replace(",", "")
    try:
        number = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    return -abs(number) if negative else number


def _canonical_columns(record: dict[str, str]) -> dict[str, str]:
    aliases = {}
    for canonical, names in HEADER_ALIASES.items():
        for name in names:
            aliases[_key(name)] = canonical
    mapped = {}
    for source, value in record.items():
        normalized = _key(source)
        canonical = aliases.get(normalized)
        if canonical is None and normalized.startswith("lineitems"):
            canonical = "line_items_text"
        if canonical and value not in (None, "") and canonical not in mapped:
            mapped[canonical] = value
    return mapped


def _parse_date(value):
    if not value:
        return None
    text = str(value).strip()
    try:
        import pandas as pd
        parsed = pd.to_datetime(text, errors="coerce")
        if not pd.isna(parsed):
            return parsed.date().isoformat()
    except (ValueError, TypeError, OverflowError):
        pass
    return text[:40]


def _parse_line_items(text: str):
    normalized = re.sub(r"(@\s*[\d,.]+)\s*\n\s*=\s*", r"\1 = ", text.strip())
    pdf_items = []
    for match in PDF_ITEM_PATTERN.finditer(normalized):
        quantity = _decimal(match.group("quantity"))
        unit_price = _decimal(match.group("unit_price"))
        line_total = _decimal(match.group("line_total"))
        pdf_items.append({
            "description": " ".join(match.group("description").split()),
            "product_code": None,
            "quantity": quantity,
            "unit": None,
            "unit_price": unit_price,
            "discount": None,
            "tax": None,
            "line_total": line_total if line_total is not None else (
                quantity * unit_price if quantity is not None and unit_price is not None else None
            ),
        })
    if pdf_items:
        return pdf_items

    items = []
    for part in re.split(r"\s*;\s*", text.strip()):
        if not part:
            continue
        match = ITEM_PATTERN.match(part)
        if not match:
            items.append({
                "description": part,
                "product_code": None,
                "quantity": None,
                "unit": None,
                "unit_price": None,
                "discount": None,
                "tax": None,
                "line_total": None,
            })
            continue
        description = match.group("description").strip()
        quantity = _decimal(match.group("quantity"))
        unit_price = _decimal(match.group("unit_price"))
        items.append({
            "description": description or None,
            "product_code": None,
            "quantity": quantity,
            "unit": None,
            "unit_price": unit_price,
            "discount": None,
            "tax": None,
            "line_total": quantity * unit_price if quantity is not None and unit_price is not None else None,
        })
    return items


def extract_tabular_invoices(rows: list[dict]) -> list[dict]:
    """Build invoice records directly from recognizable spreadsheet columns."""
    groups = OrderedDict()
    for row_index, row in enumerate(rows):
        raw = row.get("cells")
        if not isinstance(raw, dict) or not raw:
            continue
        values = _canonical_columns(raw)
        if not values or not any(key in values for key in ("invoice_number", "supplier_name", "total_amount", "subtotal")):
            continue

        number = (values.get("invoice_number") or "").strip()
        number = re.sub(r"\s+", "", number)
        supplier = " ".join((values.get("supplier_name") or "").split()).casefold()
        identity = (number.casefold(), supplier) if number else ("row", row_index)
        record = groups.setdefault(identity, {field: None for field in INVOICE_FIELDS} | {"line_items": [], "_source": []})
        for field in INVOICE_FIELDS:
            value = values.get(field)
            if not value or record[field] is not None:
                continue
            if field == "invoice_number":
                record[field] = number or None
            elif field == "supplier_name":
                record[field] = " ".join(str(value).split())
            else:
                record[field] = _decimal(value) if field in MONEY_FIELDS else str(value).strip()
        record["invoice_date"] = _parse_date(record["invoice_date"])
        record["due_date"] = _parse_date(record["due_date"])
        if record["currency"]:
            record["currency"] = record["currency"].upper()

        line_items_text = values.get("line_items_text")
        if line_items_text:
            record["line_items"].extend(_parse_line_items(line_items_text))
        elif values.get("description"):
            quantity = _decimal(values.get("quantity"))
            unit_price = _decimal(values.get("unit_price"))
            line_total = _decimal(values.get("line_total"))
            record["line_items"].append({
                "description": values["description"],
                "product_code": values.get("product_code"),
                "quantity": quantity,
                "unit": values.get("unit"),
                "unit_price": unit_price,
                "discount": _decimal(values.get("discount")),
                "tax": _decimal(values.get("tax")),
                "line_total": line_total if line_total is not None else (
                    quantity * unit_price if quantity is not None and unit_price is not None else None
                ),
            })
        record["_source"].append(row.get("text", ""))

    results = []
    for record in groups.values():
        if not record.get("invoice_number") and not record.get("total_amount") and not record.get("subtotal"):
            continue
        source_text = "\n".join(record.pop("_source"))[:1000]
        record["field_metadata"] = {
            "overall": {"confidence": 1.0, "source_text": source_text or "Mapped directly from spreadsheet columns."}
        }
        results.append(record)
    return results
