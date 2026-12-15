"""Data check of 2026-12-15: FinanceBench page numbering and evidence text (docs/DATA.md).

This is a check of the data, not part of the pipeline: it runs no retrieval and no model.
It reads the FinanceBench file and the 84 referenced PDFs, extracts the text of every page
with two parsers (pypdfium2, the parser of SPEC 3, and pypdf as an independent second one),
and answers two questions:

1. Is `evidence_page_num` 0-based or 1-based? For each evidence item, FinanceBench's own page
   text (`evidence_text_full_page`) is compared with parsed pages p-2 .. p+2, where p is the
   recorded number read as a 0-based index. The best-matching page gives the offset:
   0 means 0-based, -1 means 1-based.
2. After the normalisation of SPEC 3.3, how often is `evidence_text` found on its page?

Run from the repository root (the PDFs are untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 --with pypdfium2==5.15.2 --with pypdf==7.4.0 \
        --with cryptography==51.0.1 python -I docs/checks/evidence_pages.py \
        data/financebench/financebench_merged.jsonl data/financebench/pdfs \
        docs/checks/evidence_pages.json
"""

import hashlib
import json
import logging
import platform
import re
import sys
import time
import unicodedata
from importlib import metadata
from pathlib import Path

import pypdf
import pypdfium2 as pdfium

OFFSETS = (-2, -1, 0, 1, 2)
SHINGLE = 3
# SPEC 3.3: characters mapped before whitespace is collapsed.
CHAR_MAP = str.maketrans(
    {
        "‘": "'",
        "’": "'",
        "“": '"',
        "”": '"',
        "‐": "-",
        "‑": "-",
        "‒": "-",
        "–": "-",
        "—": "-",
        "−": "-",
        "­": None,
    }
)
WORD = re.compile(r"[^\W_]+")
SPACE = re.compile(r"\s+")


def norm_text(s: str) -> str:
    """SPEC 3.3, level 1: NFKC, case-fold, map quotes and dashes, collapse whitespace."""
    s = unicodedata.normalize("NFKC", s).casefold().translate(CHAR_MAP)
    return SPACE.sub(" ", s).strip()


def alnum_stream(s: str) -> str:
    """SPEC 3.3, level 2: level 1 with every character that is not a letter or digit removed."""
    return "".join(ch for ch in norm_text(s) if ch.isalnum())


def shingles(s: str) -> set[tuple[str, ...]]:
    words = WORD.findall(norm_text(s))
    return {tuple(words[i : i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


def containment(part: set, whole: set) -> float:
    return len(part & whole) / len(part) if part else 0.0


def pages_pdfium(path: Path) -> list[str]:
    pdf = pdfium.PdfDocument(str(path))
    try:
        texts = []
        for i in range(len(pdf)):
            page = pdf[i]
            textpage = page.get_textpage()
            texts.append(textpage.get_text_bounded())
            textpage.close()
            page.close()
        return texts
    finally:
        pdf.close()


def pages_pypdf(path: Path) -> tuple[list[str], int, bool]:
    # Some files are encrypted with an empty user password; pypdf needs `cryptography` for AES.
    reader = pypdf.PdfReader(str(path))
    texts, errors = [], 0
    for page in reader.pages:
        try:
            texts.append(page.extract_text() or "")
        except Exception:  # a page pypdf cannot read counts as empty, and is counted
            texts.append("")
            errors += 1
    return texts, errors, bool(reader.is_encrypted)


def best_page(full_page: set, pages: list[set], p: int) -> dict:
    scores = {
        off: containment(full_page, pages[p + off]) for off in OFFSETS if 0 <= p + off < len(pages)
    }
    top = max(scores.values())
    best = [off for off, v in scores.items() if v == top]
    return {
        "offset": best[0] if len(best) == 1 else None,
        "tied_offsets": best if len(best) > 1 else [],
        "score_best": round(top, 4),
        "score_0based": round(scores.get(0, -1.0), 4),
        "score_1based": round(scores.get(-1, -1.0), 4),
    }


def main(dataset: Path, pdf_dir: Path, out: Path) -> None:
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    started = time.time()
    rows = [
        json.loads(line)
        for line in dataset.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    doc_names = sorted({r["doc_name"] for r in rows})
    parsed: dict[str, dict] = {}
    docs: dict[str, dict] = {}
    for name in doc_names:
        path = pdf_dir / f"{name}.pdf"
        a = pages_pdfium(path)
        b, b_errors, encrypted = pages_pypdf(path)
        parsed[name] = {
            "pdfium": a,
            "pypdf": b,
            "pdfium_sh": [shingles(t) for t in a],
            "pypdf_sh": [shingles(t) for t in b],
            "pdfium_alnum": [alnum_stream(t) for t in a],
        }
        docs[name] = {
            "pages_pdfium": len(a),
            "pages_pypdf": len(b),
            "pypdf_page_errors": b_errors,
            "encrypted": encrypted,
            "chars_pdfium": sum(len(t) for t in a),
            "pages_under_20_alnum_pdfium": sum(
                1 for t in parsed[name]["pdfium_alnum"] if len(t) < 20
            ),
        }
    items = []
    for r in rows:
        for k, ev in enumerate(r["evidence"]):
            doc, p = ev["doc_name"], ev["evidence_page_num"]
            d = parsed[doc]
            full = shingles(ev["evidence_text_full_page"])
            ev_alnum = alnum_stream(ev["evidence_text"])
            ev_sh = shingles(ev["evidence_text"])
            n = len(d["pdfium"])
            found_pages = [i for i, t in enumerate(d["pdfium_alnum"]) if ev_alnum and ev_alnum in t]
            item = {
                "financebench_id": r["financebench_id"],
                "evidence_index": k,
                "doc_name": doc,
                "evidence_page_num": p,
                "page_count": n,
                "in_range_0based": 0 <= p < n,
                "pdfium": best_page(full, d["pdfium_sh"], p) if 0 <= p < n else None,
                "pypdf": best_page(full, d["pypdf_sh"], p) if 0 <= p < len(d["pypdf"]) else None,
                "full_page_equal_pdfium": 0 <= p < n
                and alnum_stream(ev["evidence_text_full_page"]) == d["pdfium_alnum"][p],
                "evidence_alnum_chars": len(ev_alnum),
                "found_0based": 0 <= p < n and bool(ev_alnum) and ev_alnum in d["pdfium_alnum"][p],
                "found_1based": 1 <= p <= n
                and bool(ev_alnum)
                and ev_alnum in d["pdfium_alnum"][p - 1],
                "coverage_0based": round(containment(ev_sh, d["pdfium_sh"][p]), 4)
                if 0 <= p < n
                else None,
                "found_on_pages_0based": found_pages[:10],
            }
            items.append(item)

    def count(pred) -> int:
        return sum(1 for it in items if pred(it))

    summary = {
        "evidence_items": len(items),
        "out_of_range_0based": count(lambda it: not it["in_range_0based"]),
    }
    for parser in ("pdfium", "pypdf"):
        summary[f"{parser}_best_offset"] = {
            str(off): count(lambda it, o=off, k=parser: it[k] and it[k]["offset"] == o)
            for off in OFFSETS
        }
        summary[f"{parser}_ties"] = count(lambda it, k=parser: it[k] and it[k]["offset"] is None)
    summary["page_counts_agree"] = sum(
        1 for d in docs.values() if d["pages_pdfium"] == d["pages_pypdf"]
    )
    summary["found_exact_0based"] = count(lambda it: it["found_0based"])
    summary["found_exact_1based"] = count(lambda it: it["found_1based"])
    summary["found_exact_elsewhere_only"] = count(
        lambda it: not it["found_0based"] and it["found_on_pages_0based"]
    )
    summary["found_nowhere"] = count(lambda it: not it["found_on_pages_0based"])
    cov = [it["coverage_0based"] for it in items if it["coverage_0based"] is not None]
    summary["coverage_0based_bins"] = {
        "1.0": sum(1 for c in cov if c == 1.0),
        "[0.9, 1.0)": sum(1 for c in cov if 0.9 <= c < 1.0),
        "[0.5, 0.9)": sum(1 for c in cov if 0.5 <= c < 0.9),
        "[0, 0.5)": sum(1 for c in cov if c < 0.5),
    }
    summary["full_page_equal_pdfium"] = count(lambda it: it["full_page_equal_pdfium"])
    summary["corpus_pages_pdfium"] = sum(d["pages_pdfium"] for d in docs.values())
    summary["corpus_chars_pdfium"] = sum(d["chars_pdfium"] for d in docs.values())
    summary["pages_under_20_alnum_pdfium"] = sum(
        d["pages_under_20_alnum_pdfium"] for d in docs.values()
    )
    summary["pypdf_page_errors"] = sum(d["pypdf_page_errors"] for d in docs.values())
    summary["encrypted_docs"] = sorted(name for name, d in docs.items() if d["encrypted"])
    result = {
        "meta": {
            "command": " ".join(["python -I docs/checks/evidence_pages.py", *sys.argv[1:]]),
            "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seconds": round(time.time() - started, 1),
            "python": platform.python_version(),
            "pypdfium2": metadata.version("pypdfium2"),
            "pypdf": metadata.version("pypdf"),
            "cryptography": metadata.version("cryptography"),
            "dataset_sha256": hashlib.sha256(dataset.read_bytes()).hexdigest(),
            "offsets_tried": list(OFFSETS),
            "shingle_words": SHINGLE,
        },
        "summary": summary,
        "docs": docs,
        "items": items,
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
