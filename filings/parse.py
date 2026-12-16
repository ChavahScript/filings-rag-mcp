"""The PDF parser (SPEC 3.1, 23.1)."""

from __future__ import annotations

from pathlib import Path

import pypdfium2

from filings.textnorm import clean_page_text


def parse_pdf(path: Path) -> list[str]:
    """The clean text of each page of the PDF at `path`; item i is page i + 1 (SPEC 3.1, 3.2).

    Page n is `pdf[n - 1]`, and its raw text `page.get_textpage().get_text_bounded()`. A file
    that does not open, or a page whose text call raises, raises RuntimeError naming the file
    and, for a page, `page <n>`, from the original exception: no page is skipped.
    """
    try:
        pdf = pypdfium2.PdfDocument(path)
    except Exception as exc:
        raise RuntimeError(f"{path}: the PDF does not open") from exc
    try:
        pages = []
        for n in range(1, len(pdf) + 1):
            try:
                raw = _raw_text(pdf, n)
            except Exception as exc:
                raise RuntimeError(f"{path}: the text of page {n} cannot be read") from exc
            pages.append(clean_page_text(raw))
        return pages
    finally:
        pdf.close()


def _raw_text(pdf: pypdfium2.PdfDocument, n: int) -> str:
    """The raw text of page n, counted from 1; the text page and the page are closed after."""
    page = pdf[n - 1]
    try:
        textpage = page.get_textpage()
        try:
            return textpage.get_text_bounded()
        finally:
            textpage.close()
    finally:
        page.close()
