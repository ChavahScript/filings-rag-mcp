"""Data check of 2026-12-15: the downloaded PDFs against the pinned GitHub tree (docs/DATA.md).

Compares the size and the git blob SHA-1 of each referenced PDF with the tree listing of the
pinned commit, and reads the size and blob of the six development files (SPEC 21) from it.
The tree listing comes from the GitHub API:

    curl -sSf -o <tree.json> \
        https://api.github.com/repos/patronus-ai/financebench/git/trees/<commit>?recursive=1

Run from the repository root (the files are untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 python -I docs/checks/pdf_files.py <tree.json> \
        data/financebench/financebench_merged.jsonl data/financebench/pdfs
"""

import hashlib
import json
import sys
from pathlib import Path

DEV_DOCS = [  # SPEC 21
    "APPLE_2022_10K",
    "MCDONALDS_2022_10K",
    "ORACLE_2023_10K",
    "SALESFORCE_2023_10K",
    "EBAY_2023Q2_10Q",
    "INTEL_2023Q1_EARNINGS",
]


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main(tree_path: Path, dataset: Path, pdf_dir: Path) -> None:
    tree = json.loads(tree_path.read_text(encoding="utf-8"))
    blobs = {
        e["path"][len("pdfs/") : -len(".pdf")]: e
        for e in tree["tree"]
        if e["type"] == "blob" and e["path"].startswith("pdfs/") and e["path"].endswith(".pdf")
    }
    rows = [json.loads(line) for line in dataset.read_text(encoding="utf-8").splitlines() if line]
    names = sorted({r["doc_name"] for r in rows})
    matched, mismatched, sizes = 0, [], []
    for name in names:
        data = (pdf_dir / f"{name}.pdf").read_bytes()
        entry = blobs[name]
        ok = len(data) == entry["size"] and git_blob_sha1(data) == entry["sha"]
        ok = ok and data.startswith(b"%PDF-")
        matched += ok
        if not ok:
            mismatched.append(name)
        sizes.append(len(data))
    dev = {
        name: {"bytes": blobs[name]["size"], "git_blob_sha1": blobs[name]["sha"]}
        for name in DEV_DOCS
    }
    companies = {r["company"] for r in rows}
    result = {
        "tree_sha": tree["sha"],
        "tree_truncated": tree["truncated"],
        "pdfs_in_tree": len(blobs),
        "pdf_bytes_in_tree": sum(e["size"] for e in blobs.values()),
        "referenced": len(names),
        "referenced_bytes": sum(sizes),
        "referenced_largest": max(sizes),
        "referenced_smallest": min(sizes),
        "size_blob_and_magic_match": matched,
        "mismatched": mismatched,
        "dev_docs": dev,
        "dev_bytes": sum(d["bytes"] for d in dev.values()),
        "test_companies": len(companies),
    }
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
