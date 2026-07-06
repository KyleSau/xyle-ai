from __future__ import annotations

from pathlib import Path


def extract_pdf_text(path: Path | str) -> str:
    """Extract text from PDF using PyMuPDF if available."""
    pdf_path = Path(path)
    if not pdf_path.exists():
        return ""

    try:
        import fitz  # PyMuPDF

        doc = fitz.open(pdf_path)
        parts: list[str] = []
        for page in doc:
            parts.append(page.get_text("text"))
        doc.close()
        return "\n\n".join(p.strip() for p in parts if p.strip())
    except Exception:
        return ""
