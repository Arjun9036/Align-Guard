"""Document text extraction utilities for PDF, DOCX, and plain text uploads."""

from io import BytesIO

from docx import Document
from pypdf import PdfReader


def extract_text_from_upload(filename: str, content: bytes) -> str:
    """Extract normalized text lines from uploaded .pdf, .docx, .md, or .txt files."""
    lower = (filename or "").lower()

    if lower.endswith(".pdf"):
        reader = PdfReader(BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
        return "\n".join(p.strip() for p in pages if p.strip())

    if lower.endswith(".docx"):
        doc = Document(BytesIO(content))
        parts = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        return "\n".join(parts)

    if lower.endswith(".txt") or lower.endswith(".md") or not lower:
        return content.decode("utf-8", errors="replace").strip()

    raise ValueError("Unsupported file format. Upload a .pdf, .docx, .md, or .txt policy document.")
