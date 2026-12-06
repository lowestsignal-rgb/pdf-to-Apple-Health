"""PDF extraction: embedded text first, vision only for scanned pages.

Most MyChart PDFs carry embedded text, so extraction usually needs no
model at all. A page counts as text-poor (and gets flagged for vision)
when it yields very little extractable text — that is the scanned/photo
case. Text-poor pages are rendered to PNG at 200 DPI for the vision
model; nothing else is sent to any model.
"""

import pymupdf  # PyMuPDF

# A page with less extractable text than this is treated as scanned.
MIN_TEXT_CHARS = 50

# Render text-poor pages at this DPI for the vision model.
VISION_DPI = 200


def extract_pages(pdf_bytes: bytes):
    """Extract text from every page of a PDF.

    Returns a list of dicts, one per page:
        {"page": 1-based number, "text": str,
         "needs_vision": bool, "image_png": bytes | None}
    ``image_png`` is set only for pages that need vision.
    """
    pages = []
    with pymupdf.open(stream=pdf_bytes, filetype="pdf") as doc:
        for i, page in enumerate(doc, start=1):
            text = page.get_text("text") or ""
            needs_vision = len(text.strip()) < MIN_TEXT_CHARS
            image_png = None
            if needs_vision:
                pix = page.get_pixmap(dpi=VISION_DPI)
                image_png = pix.tobytes("png")
            pages.append({
                "page": i,
                "text": text,
                "needs_vision": needs_vision,
                "image_png": image_png,
            })
    return pages


def has_embedded_text(pdf_bytes: bytes) -> bool:
    """True if any page of the PDF carries usable embedded text."""
    return any(not p["needs_vision"] for p in extract_pages(pdf_bytes))
