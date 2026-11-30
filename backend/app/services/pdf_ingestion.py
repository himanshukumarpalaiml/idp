from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

import fitz

from app.core.config import settings


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    layout: list[dict]
    tables_markdown: list[str]


def _sanitize_pdf_text(text: str) -> str:
    return text.replace("\x00", "")


def _markdown_table(rows: list[list[str | None]]) -> str:
    if not rows:
        return ""
    normalized = [
        [
            _sanitize_pdf_text(cell or "").strip().replace("|", r"\|").replace("\n", "<br>")
            for cell in row
        ]
        for row in rows
    ]
    width = max(len(row) for row in normalized)
    normalized = [row + [""] * (width - len(row)) for row in normalized]
    header = normalized[0]
    separator = ["---"] * width
    body = normalized[1:]
    return "\n".join(
        [
            "| " + " | ".join(header) + " |",
            "| " + " | ".join(separator) + " |",
            *("| " + " | ".join(row) + " |" for row in body),
        ]
    )


def _line_layout(page: fitz.Page) -> list[dict]:
    lines: list[dict] = []
    sizes: list[float] = []
    raw_lines: list[tuple[str, list[float], float, str]] = []
    for block in page.get_text("dict")["blocks"]:
        if block.get("type") != 0:
            continue
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            text = _sanitize_pdf_text("".join(span.get("text", "") for span in spans)).strip()
            if not text:
                continue
            size = max((float(span.get("size", 0)) for span in spans), default=0.0)
            font = _sanitize_pdf_text(
                next((span.get("font", "") for span in spans if span.get("text", "").strip()), "")
            )
            bbox = [float(value) for value in line.get("bbox", block.get("bbox", [0, 0, 0, 0]))]
            raw_lines.append((text, bbox, size, font))
            if size > 0:
                sizes.append(size)

    median_size = sorted(sizes)[len(sizes) // 2] if sizes else 0
    for text, bbox, size, font in raw_lines:
        is_header = size >= median_size * 1.2 if median_size else False
        lines.append(
            {
                "text": text,
                "bbox": bbox,
                "font_size": size,
                "font": font,
                "is_header": is_header,
            }
        )
    return lines


def _run_paddle_ocr(page: fitz.Page) -> list[dict]:
    try:
        import numpy as np
        from paddleocr import PaddleOCR
    except ImportError as exc:
        raise RuntimeError(
            "This PDF page has no embedded text. Install scanned-PDF OCR support with "
            "`.venv/bin/pip install -r requirements-ocr.txt`."
        ) from exc

    global _ocr_engine
    if _ocr_engine is None:
        _ocr_engine = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)

    pixmap = page.get_pixmap(dpi=200, colorspace=fitz.csRGB, alpha=False)
    image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(pixmap.height, pixmap.width, 3)
    result = _ocr_engine.ocr(image, cls=True)
    rows = result[0] if result and len(result) == 1 and isinstance(result[0], list) else result
    layout = []
    for row in rows or []:
        if not row or len(row) < 2:
            continue
        text = _sanitize_pdf_text(str(row[1][0])).strip()
        if not text:
            continue
        points = row[0]
        xs = [float(point[0]) for point in points]
        ys = [float(point[1]) for point in points]
        layout.append(
            {
                "text": text,
                "bbox": [min(xs), min(ys), max(xs), max(ys)],
                "font_size": 0.0,
                "font": "PaddleOCR",
                "is_header": False,
            }
        )
    return layout


_ocr_engine = None


def extract_pdf(path: Path) -> list[ExtractedPage]:
    extracted: list[ExtractedPage] = []
    with fitz.open(path) as pdf:
        if pdf.is_encrypted:
            raise ValueError("Password-protected PDFs are not supported.")
        for page_index, page in enumerate(pdf):
            layout = _line_layout(page)
            if not any(item["text"].strip() for item in layout):
                layout = _run_paddle_ocr(page)

            tables: list[str] = []
            if hasattr(page, "find_tables"):
                for table in page.find_tables().tables:
                    markdown = _markdown_table(table.extract())
                    if markdown:
                        tables.append(markdown)

            text = "\n".join(item["text"] for item in layout).strip()
            if tables:
                text = "\n\n".join([text, *tables]).strip()
            if not text:
                raise ValueError(f"No readable text found on page {page_index + 1}.")
            extracted.append(
                ExtractedPage(
                    page_number=page_index + 1,
                    text=text,
                    layout=layout,
                    tables_markdown=tables,
                )
            )
    if not extracted:
        raise ValueError("The PDF contains no pages.")
    return extracted


def _page_bbox(layout: list[dict]) -> list[float] | None:
    boxes = [item["bbox"] for item in layout if item.get("bbox")]
    if not boxes:
        return None
    return [
        min(box[0] for box in boxes),
        min(box[1] for box in boxes),
        max(box[2] for box in boxes),
        max(box[3] for box in boxes),
    ]


def make_chunks(page: ExtractedPage, document_id: int, filename: str) -> list[dict]:
    words = re.findall(r"\S+", page.text)
    if not words:
        return []

    parent_size = max(settings.ingestion_parent_words, settings.ingestion_child_words)
    child_size = max(settings.ingestion_child_words, 1)
    page_headers = [item["text"] for item in page.layout if item.get("is_header")]
    bbox = _page_bbox(page.layout)
    chunks: list[dict] = []
    for parent_start in range(0, len(words), parent_size):
        parent_words = words[parent_start : parent_start + parent_size]
        parent_text = " ".join(parent_words)
        parent_id = str(uuid4())
        for child_start in range(0, len(parent_words), child_size):
            child_words = parent_words[child_start : child_start + child_size]
            chunks.append(
                {
                    "id": str(uuid4()),
                    "document_id": document_id,
                    "page_number": page.page_number,
                    "parent_id": parent_id,
                    "content_text": " ".join(child_words),
                    "parent_text": parent_text,
                    "token_count": len(child_words),
                    "bounding_box": bbox,
                    "header_hierarchy": page_headers,
                    "file_name": filename,
                }
            )
    return chunks
