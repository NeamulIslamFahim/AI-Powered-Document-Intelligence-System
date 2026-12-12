import pandas as pd
import pymupdf
from PIL import Image

from app.processors import documents


def test_process_pdf_extracts_digital_text(tmp_path):
    path = tmp_path / "invoice.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Invoice 42 total 19.99")
    pdf.save(path)
    pdf.close()

    rows, pages, sheets, method = documents.process_pdf(path)

    assert pages == 1
    assert sheets == 0
    assert "Invoice 42 total 19.99" in rows[0]["text"]
    assert method == "pymupdf"


def test_process_pdf_uses_ocr_for_scanned_pages(tmp_path, monkeypatch):
    path = tmp_path / "scan.pdf"
    pdf = pymupdf.open()
    pdf.new_page()
    pdf.save(path)
    pdf.close()
    monkeypatch.setattr(documents, "_ocr_image", lambda _image: "OCR invoice text")

    rows, pages, _, method = documents.process_pdf(path)

    assert pages == 1
    assert rows[0]["text"] == "OCR invoice text"
    assert method == "tesseract"


def test_process_pdf_includes_pdfplumber_table_text(tmp_path, monkeypatch):
    path = tmp_path / "tabular-invoice.pdf"
    pdf = pymupdf.open()
    page = pdf.new_page()
    page.insert_text((72, 72), "Invoice 42")
    pdf.save(path)
    pdf.close()

    class TablePage:
        def extract_tables(self):
            return [[["Description", "Amount"], ["Service", "25.00"]]]

    class StructuredPDF:
        pages = [TablePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    monkeypatch.setattr(documents.pdfplumber, "open", lambda _path: StructuredPDF())

    rows, _, _, method = documents.process_pdf(path)

    assert "Invoice 42" in rows[0]["text"]
    assert "Description | Amount" in rows[0]["text"]
    assert "Service | 25.00" in rows[0]["text"]
    assert method == "pymupdf+pdfplumber"


def test_ocr_image_uses_opencv_preprocessing(tmp_path, monkeypatch):
    image = Image.new("RGB", (100, 80), color="white")
    captured = {}

    def recognize(preprocessed):
        captured["image"] = preprocessed
        return "recognized"

    monkeypatch.setattr(documents.pytesseract, "image_to_string", recognize)

    assert documents._ocr_image(image) == "recognized"
    assert captured["image"].mode == "L"
    assert captured["image"].size == (200, 160)


def test_process_image_handles_multiple_tiff_frames(tmp_path, monkeypatch):
    path = tmp_path / "scans.tiff"
    first, second = Image.new("RGB", (10, 10)), Image.new("RGB", (10, 10))
    first.save(path, save_all=True, append_images=[second])
    monkeypatch.setattr(documents, "_ocr_image", lambda _image: "recognized")

    rows, pages, _, _ = documents.process_image(path)

    assert pages == 2
    assert [row["page_number"] for row in rows] == [1, 2]


def test_process_csv_and_xlsx_spreadsheets(tmp_path):
    csv_path = tmp_path / "invoice.csv"
    csv_path.write_text("Invoice Number,Total\nINV-7,20.00\n", encoding="utf-8")
    csv_rows, _, csv_sheets, _ = documents.process_spreadsheet(csv_path, "csv")
    xlsx_path = tmp_path / "invoice.xlsx"
    with pd.ExcelWriter(xlsx_path) as writer:
        pd.DataFrame([{"Invoice Number": "INV-7", "Total": "20.00"}]).to_excel(writer, sheet_name="Invoices", index=False)
    xlsx_rows, _, xlsx_sheets, _ = documents.process_spreadsheet(xlsx_path, "xlsx")

    assert "Invoice Number: INV-7" in csv_rows[0]["text"]
    assert csv_sheets == 1
    assert "Invoice Number: INV-7" in xlsx_rows[0]["text"]
    assert xlsx_sheets == 1
