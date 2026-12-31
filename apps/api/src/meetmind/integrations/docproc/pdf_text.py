from __future__ import annotations

import io

from pypdf import PdfReader


def read_pdf_text(pdf: bytes) -> str:
    reader = PdfReader(io.BytesIO(pdf))
    pages = []
    for number, page in enumerate(reader.pages, start=1):
        text = page.extract_text().strip()
        if text:
            pages.append(f"(trang {number}) {text}")
    return "\n".join(pages)
