"""Data check of 2026-12-15: characters in pypdfium2 page text, for SPEC 3.2 (docs/DATA.md).

Counts line ends, control and private-use characters and non-ASCII spaces in the raw text of
every page of the referenced PDFs, and where U+0002 occurs. Runs no retrieval and no model.

Run from the repository root (the PDFs are untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 --with pypdfium2==5.15.2 python -I \
        docs/checks/pdf_chars.py data/financebench/pdfs docs/checks/pdf_chars.json
"""

import collections
import json
import sys
import time
import unicodedata
from importlib import metadata
from pathlib import Path

import pypdfium2 as pdfium

ODD = ("Cc", "Cf", "Co", "Cs", "Cn", "Zl", "Zp")


def main(pdf_dir: Path, out: Path) -> None:
    started = time.time()
    categories: collections.Counter = collections.Counter()
    odd: collections.Counter = collections.Counter()
    spaces: collections.Counter = collections.Counter()
    stx_before: collections.Counter = collections.Counter()
    pages = crlf = lf = cr = 0
    for path in sorted(pdf_dir.glob("*.pdf")):
        pdf = pdfium.PdfDocument(str(path))
        try:
            for i in range(len(pdf)):
                page = pdf[i]
                textpage = page.get_textpage()
                text = textpage.get_text_bounded()
                textpage.close()
                page.close()
                pages += 1
                crlf += text.count("\r\n")
                lf += text.count("\n") - text.count("\r\n")
                cr += text.count("\r") - text.count("\r\n")
                for j, ch in enumerate(text):
                    cat = unicodedata.category(ch)
                    categories[cat] += 1
                    if cat in ODD and ch not in "\r\n":
                        odd[f"U+{ord(ch):04X} {cat}"] += 1
                    if cat == "Zs" and ch != " ":
                        spaces[f"U+{ord(ch):04X}"] += 1
                    if ch == "\x02":
                        before = text[j - 1] if j else ""
                        stx_before["letter" if before.isalpha() else repr(before)] += 1
        finally:
            pdf.close()
    result = {
        "meta": {
            "command": " ".join(["python -I docs/checks/pdf_chars.py", *sys.argv[1:]]),
            "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "seconds": round(time.time() - started, 1),
            "pypdfium2": metadata.version("pypdfium2"),
        },
        "pages": pages,
        "line_ends": {"crlf": crlf, "lf_alone": lf, "cr_alone": cr},
        "categories": dict(categories.most_common()),
        "control_format_private": dict(odd.most_common()),
        "private_use_total": sum(n for key, n in odd.items() if key.endswith(" Co")),
        "non_ascii_spaces": dict(spaces.most_common()),
        "u0002_preceded_by": dict(stx_before.most_common()),
    }
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
