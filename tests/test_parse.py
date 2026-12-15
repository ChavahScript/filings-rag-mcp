"""TESTING section 3, T3.5 to T3.7: the parser (SPEC 3.1, 3.2, 3.3).

The data tests parse the 84 FinanceBench PDFs once per run and check page counts, ids
and pages only.
"""

from __future__ import annotations

import functools
import json
from pathlib import Path

import pypdfium2
import pytest
from testsupport import expect_error

from filings.parse import parse_pdf
from filings.textnorm import alnum_stream


@functools.cache
def _parsed(path: str) -> tuple[str, ...]:
    return tuple(parse_pdf(Path(path)))


def _rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _doc_names(financebench_file: Path) -> list[str]:
    return sorted({row["doc_name"] for row in _rows(financebench_file)})


@pytest.mark.data
def test_t3_5_page_counts(financebench_file, financebench_pdfs):
    """T3.5: parse_pdf page counts (SPEC 3.1)."""
    for doc, pages in [
        ("FOOTLOCKER_2022_8K_dated-2022-05-20", 4),
        ("PEPSICO_2021_10K", 549),
        ("3M_2018_10K", 160),
        ("Pfizer_2023Q2_10Q", 72),  # encrypted with an empty user password
    ]:
        assert len(_parsed(str(financebench_pdfs / f"{doc}.pdf"))) == pages, doc
    docs = _doc_names(financebench_file)
    assert len(docs) == 84
    assert sum(len(_parsed(str(financebench_pdfs / f"{doc}.pdf"))) for doc in docs) == 12_013


@pytest.mark.data
def test_t3_6_evidence_on_the_clean_text(financebench_file, financebench_pdfs):
    """T3.6: each evidence text within its gold page, by alnum_stream (SPEC 3.1, 3.3).

    The gold page is evidence_page_num + 1 (SPEC 3.1).
    """
    found = 0
    not_found = []
    total = 0
    for row in _rows(financebench_file):
        for item in row["evidence"]:
            total += 1
            doc, page = item["doc_name"], item["evidence_page_num"] + 1
            pages = _parsed(str(financebench_pdfs / f"{doc}.pdf"))
            on_page = 1 <= page <= len(pages) and alnum_stream(
                item["evidence_text"]
            ) in alnum_stream(pages[page - 1])
            if on_page:
                found += 1
            else:
                not_found.append((row["financebench_id"], doc, page))
    assert total == 189
    assert found == 188
    assert not_found == [("financebench_id_01198", "AMD_2022_10K", 43)]


def _three_page_pdf(path: Path) -> Path:
    """A PDF of three blank pages, 200, 300 and 400 points wide."""
    pdf = pypdfium2.PdfDocument.new()
    try:
        for width in (200, 300, 400):
            pdf.new_page(width, 100).close()
        pdf.save(path)
    finally:
        pdf.close()
    return path


def test_t3_7_a_page_whose_text_call_raises(tmp_path, monkeypatch):
    """T3.7: a page whose text call raises makes parse_pdf raise; no page is skipped (SPEC 3.1).

    The raw text of a page is page.get_textpage().get_text_bounded() (SPEC 3.1); the
    fake makes that call raise for page 2.
    """
    path = _three_page_pdf(tmp_path / "three.pdf")
    original = pypdfium2.PdfTextPage.get_text_bounded
    calls = []

    class PageTextError(Exception):
        pass

    def get_text_bounded(self, *args, **kwargs):
        width = round(self.page.get_size()[0])
        calls.append(width)
        if width == 300:
            raise PageTextError("the text call of page 2 fails")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(pypdfium2.PdfTextPage, "get_text_bounded", get_text_bounded)
    expect_error(parse_pdf, path)
    assert 300 in calls, "parse_pdf did not ask for the text of page 2"

    monkeypatch.setattr(pypdfium2.PdfTextPage, "get_text_bounded", original)
    # The same file without the fake: three pages, each with empty clean text (SPEC 3.2).
    assert parse_pdf(path) == ["", "", ""]
