"""Data check of 2026-12-15: a profile of the FinanceBench question file (docs/DATA.md).

A check of the data, not part of the pipeline: it counts fields and ids and writes no question
text. It also applies two selections that SPEC fixes before any run: the single-number answers
of SPEC 11.2 and the three example questions of SPEC 18.

Run from the repository root (the file is untrusted input, so Python runs isolated):

    uv run --no-project --python 3.13 python -I docs/checks/questions_profile.py \
        data/financebench/financebench_merged.jsonl docs/checks/questions_profile.json
"""

import collections
import hashlib
import json
import math
import random
import re
import sys
import time
from pathlib import Path

NUMBER_ANSWER = re.compile(r"^\(?[-−]?\$?\d[\d,]*(?:\.\d+)?%?\)?$")  # SPEC 11.2
TRACE_SEED = 20261215  # SPEC 18


def main(dataset: Path, out: Path) -> None:
    raw = dataset.read_bytes()
    rows = [json.loads(line) for line in raw.decode("utf-8").splitlines() if line.strip()]
    ids = [r["financebench_id"] for r in rows]
    docs: dict[str, dict] = {}
    for r in rows:
        docs.setdefault(r["doc_name"], {"doc_type": r["doc_type"], "company": r["company"]})
    evidence = [ev for r in rows for ev in r["evidence"]]
    same_page = sum(
        1
        for r in rows
        if len({ev["evidence_page_num"] for ev in r["evidence"]}) < len(r["evidence"])
    )
    numeric = [r for r in rows if NUMBER_ANSWER.match(r["answer"].strip())]
    rng = random.Random(TRACE_SEED)
    traces = []
    for qtype in sorted({r["question_type"] for r in rows}):
        of_type = [r["financebench_id"] for r in rows if r["question_type"] == qtype]
        traces.append(of_type[math.floor(rng.random() * len(of_type))])
    profile = {
        "meta": {
            "command": " ".join(["python -I docs/checks/questions_profile.py", *sys.argv[1:]]),
            "date_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        "file": {
            "bytes": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "git_blob_sha1": hashlib.sha1(b"blob %d\0" % len(raw) + raw).hexdigest(),
        },
        "rows": len(rows),
        "fields": sorted({k for r in rows for k in r}),
        "ids_unique": len(set(ids)) == len(ids),
        "first_id": ids[0],
        "last_id": ids[-1],
        "question_list_sha256": hashlib.sha256(("\n".join(ids) + "\n").encode()).hexdigest(),
        "questions_by_doc_type": dict(collections.Counter(r["doc_type"] for r in rows)),
        "questions_by_question_type": dict(collections.Counter(r["question_type"] for r in rows)),
        "questions_by_doc_period": dict(
            sorted(collections.Counter(r["doc_period"] for r in rows).items())
        ),
        "documents": len(docs),
        "documents_by_doc_type": dict(collections.Counter(d["doc_type"] for d in docs.values())),
        "companies": len({d["company"] for d in docs.values()}),
        "evidence_items": len(evidence),
        "questions_by_evidence_count": dict(
            sorted(collections.Counter(len(r["evidence"]) for r in rows).items())
        ),
        "evidence_on_own_document": sum(
            1 for r in rows for ev in r["evidence"] if ev["doc_name"] == r["doc_name"]
        ),
        "evidence_page_num_min": min(ev["evidence_page_num"] for ev in evidence),
        "evidence_page_num_max": max(ev["evidence_page_num"] for ev in evidence),
        "evidence_page_num_zero": sum(1 for ev in evidence if ev["evidence_page_num"] == 0),
        "questions_with_two_items_on_one_page": same_page,
        "doc_link_hosts": dict(
            collections.Counter(r["doc_link"].split("/")[2] for r in rows).most_common(5)
        ),
        "number_answers": {
            "ids": [r["financebench_id"] for r in numeric],
            "by_question_type": dict(collections.Counter(r["question_type"] for r in numeric)),
            "by_doc_type": dict(collections.Counter(r["doc_type"] for r in numeric)),
            "percent": sum(1 for r in numeric if "%" in r["answer"]),
            "dollar": sum(1 for r in numeric if "$" in r["answer"]),
        },
        "trace_ids": traces,
        "document_names": sorted(docs),
    }
    out.write_text(json.dumps(profile, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in profile.items() if k != "document_names"}, indent=1))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
