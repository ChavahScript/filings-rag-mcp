"""Data check of 2026-12-15: what FinanceBench's `doc_link` values point to (docs/DATA.md).

A check of the data, not part of the pipeline: it reads only the document fields of the question
file (`doc_name` and `doc_link`) and writes hosts, counts and document names, no question text.
It is why the page links of SPEC 8 point to the pinned GitHub copy of each PDF, and `doc_link`
is kept as the source link only.

Run from the repository root (the file is untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 python -I docs/checks/doc_links.py \
        data/financebench/financebench_merged.jsonl docs/checks/doc_links.json
"""

import collections
import json
import sys
import time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit


def kind(url: str) -> str:
    parts = urlsplit(url)
    if parts.path.lower().endswith(".pdf"):
        return "pdf_path"
    if parts.netloc == "www.adobe.com" and "pdfTarget" in parse_qs(parts.query):
        return "adobe_wrapper"
    return "other"


def main(dataset: Path, out: Path) -> None:
    rows = [json.loads(line) for line in dataset.read_text("utf-8").splitlines() if line.strip()]
    links: dict[str, set[str]] = collections.defaultdict(set)
    for r in rows:
        links[r["doc_name"]].add(r["doc_link"])
    docs = sorted(links)
    one_link = {d: next(iter(links[d])) for d in docs if len(links[d]) == 1}
    kinds = {d: kind(url) for d, url in one_link.items()}
    report = {
        "meta": {
            "command": " ".join(["python -I docs/checks/doc_links.py", *sys.argv[1:]]),
            "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        "documents": len(docs),
        "documents_with_one_link": len(one_link),
        "by_kind": dict(sorted(collections.Counter(kinds.values()).items())),
        "hosts_by_document": dict(
            collections.Counter(urlsplit(u).netloc for u in one_link.values()).most_common()
        ),
        "not_pdf_path": [
            {"doc_name": d, "host": urlsplit(one_link[d]).netloc, "kind": kinds[d]}
            for d in docs
            if d in kinds and kinds[d] != "pdf_path"
        ],
    }
    out.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n", "utf-8")
    print(json.dumps({k: report[k] for k in ("documents", "documents_with_one_link", "by_kind")}))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
