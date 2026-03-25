"""
tools/pdf_parser.py — PDF Text Extraction
==========================================

Extracts raw text from a digitally-typed PDF using pdfplumber.

LIMITATION: This tool only works with PDFs that have selectable/copyable text.
Scanned image PDFs (where you cannot highlight text) will fail with a clear
error message. OCR support for scanned PDFs is documented in docs/NEXT_PHASE.md.
"""

import pdfplumber


def extract_pdf_text(pdf_path: str) -> str:
    """
    Extract all text from a PDF file, page by page.

    Args:
        pdf_path: Path to the PDF file (absolute or relative).

    Returns:
        A single string containing all extracted text, with pages separated
        by double newlines.

    Raises:
        FileNotFoundError: If the file does not exist.
        ValueError: If no text could be extracted (e.g. scanned PDF).
    """
    all_pages: list[str] = []

    with pdfplumber.open(pdf_path) as pdf:
        total_pages = len(pdf.pages)
        print(f"   PDF has {total_pages} page(s).")

        for i, page in enumerate(pdf.pages):
            text = page.extract_text()
            if text and text.strip():
                all_pages.append(text.strip())

    if not all_pages:
        raise ValueError(
            f"No extractable text found in '{pdf_path}'.\n"
            "This usually means the PDF is a scanned image rather than a\n"
            "digitally-typed document. See docs/NEXT_PHASE.md for OCR options."
        )

    return "\n\n".join(all_pages)
