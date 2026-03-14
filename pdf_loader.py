"""
PDF Loader — extracts raw text per page using PyMuPDF (fitz).
Falls back to pdfplumber if fitz is unavailable.
"""
from typing import Generator, Tuple

try:
    import fitz  # PyMuPDF

    def load_pages(pdf_path: str) -> Generator[Tuple[int, str], None, None]:
        """Yields (page_number, text) for every page (1-indexed)."""
        doc = fitz.open(pdf_path)
        for i, page in enumerate(doc, start=1):
            yield i, page.get_text()
        doc.close()

except ImportError:
    import pdfplumber

    def load_pages(pdf_path: str) -> Generator[Tuple[int, str], None, None]:
        """Yields (page_number, text) for every page (1-indexed)."""
        with pdfplumber.open(pdf_path) as pdf:
            for i, page in enumerate(pdf.pages, start=1):
                yield i, page.extract_text() or ""
