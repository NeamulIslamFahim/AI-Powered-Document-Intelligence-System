import csv
import io
import logging
from pathlib import Path

import cv2
import numpy as np
import pymupdf as fitz
import pandas as pd
import pdfplumber
import pytesseract
from PIL import Image, ImageOps

from app.config import settings


class _MissingFontBBoxWarningFilter(logging.Filter):
    """Ignore pdfminer noise for PDFs with an absent, optional font bounding box."""

    def filter(self, record: logging.LogRecord) -> bool:
        return not (
            record.name == "pdfminer.pdffont"
            and record.levelno == logging.WARNING
            and record.getMessage() == "Could not get FontBBox from font descriptor because None cannot be parsed as 4 floats"
        )


logging.getLogger("pdfminer.pdffont").addFilter(_MissingFontBBoxWarningFilter())

if settings.tesseract_cmd:
    pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd


def _ocr_image(image: Image.Image) -> str:
    oriented = ImageOps.exif_transpose(image).convert("RGB")
    grayscale = cv2.cvtColor(np.asarray(oriented), cv2.COLOR_RGB2GRAY)
    if max(grayscale.shape) < 1600:
        grayscale = cv2.resize(grayscale, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    denoised = cv2.medianBlur(grayscale, 3)
    thresholded = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11,
    )
    return pytesseract.image_to_string(Image.fromarray(thresholded)).strip()


def _format_tables(tables) -> str:
    formatted = []
    for table in tables:
        for row in table:
            cells = [" ".join(str(cell or "").split()) for cell in row]
            if any(cells):
                formatted.append(" | ".join(cells))
    return "\n".join(formatted)


def process_pdf(source: bytes | Path):
    results = []
    structured_source = io.BytesIO(source) if isinstance(source, bytes) else source
    if isinstance(source, bytes):
        document_context = fitz.open(stream=source, filetype="pdf")
    else:
        document_context = fitz.open(source)
    with document_context as document, pdfplumber.open(structured_source) as structured_pdf:
        page_count = document.page_count
        for page_number, page in enumerate(document, start=1):
            text = page.get_text("text").strip()
            method = "pymupdf"
            tables = []
            if page_number <= len(structured_pdf.pages):
                tables = structured_pdf.pages[page_number - 1].extract_tables() or []
                table_text = _format_tables(tables)
                if table_text:
                    text = f"{text}\n{table_text}".strip()
                    method = "pymupdf+pdfplumber"
            if not text:
                try:
                    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                    image = Image.open(io.BytesIO(pixmap.tobytes("png")))
                    text = _ocr_image(image)
                    method = "tesseract"
                except pytesseract.TesseractNotFoundError as exc:
                    raise RuntimeError("Scanned PDF requires Tesseract OCR. Install Tesseract and set TESSERACT_CMD.") from exc
            results.append({"page_number": page_number, "text": text, "method": method, "tables": tables})
    methods = sorted({row["method"] for row in results})
    return results, page_count, 0, "+".join(methods)


def process_image(source: bytes | Path):
    rows = []
    try:
        with Image.open(io.BytesIO(source) if isinstance(source, bytes) else source) as image:
            frame_count = getattr(image, "n_frames", 1)
            for frame in range(frame_count):
                image.seek(frame)
                try:
                    text = _ocr_image(image.copy())
                except pytesseract.TesseractNotFoundError as exc:
                    raise RuntimeError("Image OCR requires Tesseract. Install Tesseract and set TESSERACT_CMD.") from exc
                rows.append({"page_number": frame + 1, "text": text, "method": "tesseract"})
    except OSError as exc:
        raise ValueError(f"Image file is corrupt or unreadable: {exc}") from exc
    return rows, len(rows), 0, "tesseract"


def _dataframe_rows(frame, sheet):
    rows = []
    frame = frame.fillna("")
    for row_number, values in enumerate(frame.itertuples(index=False, name=None), start=2):
        record = {
            str(frame.columns[index]).strip(): str(value).strip()
            for index, value in enumerate(values)
            if str(value).strip()
        }
        cells = [f"{column}: {value}" for column, value in record.items()]
        rows.append({
            "sheet_name": sheet,
            "row_number": row_number,
            "text": " | ".join(cells),
            "method": "pandas",
            "cells": record,
        })
    return rows


def process_spreadsheet(source: bytes | Path, file_type: str):
    rows = []
    if file_type == "csv":
        raw = source if isinstance(source, bytes) else source.read_bytes()
        decoded = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                decoded = raw.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if decoded is None:
            raise ValueError("CSV encoding could not be detected.")
        try:
            dialect = csv.Sniffer().sniff(decoded[:8192], delimiters=",;\t|")
        except csv.Error:
            dialect = csv.excel
        frame = pd.read_csv(io.StringIO(decoded), sep=dialect.delimiter, dtype=str, on_bad_lines="warn")
        rows.extend(_dataframe_rows(frame, "CSV"))
        return rows, 0, 1, "pandas"

    sheets = pd.read_excel(io.BytesIO(source) if isinstance(source, bytes) else source, sheet_name=None, dtype=str)
    for sheet_name, frame in sheets.items():
        rows.extend(_dataframe_rows(frame, str(sheet_name)))
    return rows, 0, len(sheets), "pandas"


def process_file(source: bytes | Path, file_type: str):
    if file_type == "pdf":
        return process_pdf(source)
    if file_type in {"jpg", "png", "tiff"}:
        return process_image(source)
    if file_type in {"xlsx", "xls", "csv"}:
        return process_spreadsheet(source, file_type)
    raise ValueError(f"Unsupported file type: {file_type}")
