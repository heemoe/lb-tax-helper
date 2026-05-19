from __future__ import annotations

from pathlib import Path

from pypdf import PdfReader

from .models import PdfReadResult


def read_pdf_text(path: Path, passwords: list[str]) -> PdfReadResult:
    try:
        reader = PdfReader(str(path))
    except Exception as exc:  # pragma: no cover - defensive for malformed PDFs
        return PdfReadResult(path=path, password_used=None, text="", pages=0, error=f"read error: {exc}")

    password_used: str | None = None
    if reader.is_encrypted:
        for password in passwords:
            try:
                if reader.decrypt(password):
                    password_used = password
                    break
            except Exception:
                continue
        if password_used is None:
            return PdfReadResult(path=path, password_used=None, text="", pages=0, error="unable to decrypt")

    try:
        page_texts: list[str] = []
        for index, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            page_texts.append(f"\n[[PAGE:{index}]]\n{text}")
        return PdfReadResult(
            path=path,
            password_used=password_used,
            text="\n".join(page_texts),
            pages=len(reader.pages),
            error=None,
        )
    except Exception as exc:
        return PdfReadResult(path=path, password_used=password_used, text="", pages=0, error=f"extract error: {exc}")
