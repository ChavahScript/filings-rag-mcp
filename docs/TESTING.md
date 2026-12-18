# Tests

Every test has a number and cites the [SPEC](SPEC.md) section it checks. Its expected values come from SPEC and this file, never from a run of the code.

Sections 1 to 21 follow the SPEC sections of the same number. SPEC 0 states the question and has no test; SPEC 22 (CI) runs the tests below; SPEC 23 is the interface the tests call. Two sections have letters, so that they do not collide with SPEC 22 and 23: H (repository hygiene, H1 to H8) and P (planted bugs, P1 to P33).

- Changing an expected value or a tolerance needs a derivation from SPEC, in its own commit, with the reason.
- Seeds are fixed below and are never drawn again after a failure.
- The tests are written separately, before the code is seen, and committed first, failing against stubs ([AGENT-WORKFLOW](AGENT-WORKFLOW.md)).

**How the expected values were made.** Every expected value in this file was computed twice by two separate methods, and the two agreed in every case: on 2026-12-15, on 2026-12-16 for those that the eighth fix pass and its parts b, c, d and e added, and on 2026-12-18 for those that the ninth fix pass added, those that its part b added or changed, and those that the twelfth fix pass and its parts b and c added or changed (LOG). The methods:

- exact fractions and floating point (RRF, Wilson, McNemar, costs, tolerances, kappa; in T17.6, T17.7 and T17.10 also the differences, means, rates and the ledger total);
- 80-digit decimals and floating point (the Wilson, Tango and Newcombe intervals of T17.6 and T17.7);
- two implementations of the same rule written apart from each other (text cleaning, normalisation, the numeric checker's word rule, prompt rendering, the bootstrap);
- a regular expression and a hand parser (the 52 single-number answers);
- a library call and a reimplementation of its algorithm (`random.shuffle`, `random.sample`, `random.random`);
- the rules of a fixture and its files as written (the counts of T17.6, its copies, those of T17.9, T17.7, and T17.10 and its copy, the citations and flips of T17.7 and the flips of T17.10 also counted by hand, the rows that the faults of T17.8 change, and the rows of T11.17's eighth case), and a text filled in from SPEC's wording by a program and one written out by hand (their verdict texts and those of T13.13).

Those scripts are not part of the repository, so no reference implementation sits next to the code. The data facts come from `docs/checks/evidence_pages.json` and DATA.md.

**Harness.** pytest, in `tests/`, with these markers:

| Marker | What the test needs |
|---|---|
| `db` | PostgreSQL at 127.0.0.1:5435 |
| `model` | the embedding model in `models/` |
| `data` | the FinanceBench file and PDFs, or the development PDFs, in `data/` |
| `gpu` | the GPU host with the vLLM server up; runs only there, with `-m gpu` |

A test whose needs are missing is **skipped**, with the reason, and never passed. `pyproject.toml` has `-m "not gpu"` in `addopts`, so a plain run deselects the `gpu` tests; a `-m` given on the command line replaces it. There is no `api` marker: no test calls the Anthropic API.

**Test names.** A test function's name is `test_`, then the number of the row it checks, in lower case with `_` for the dot, then `_` and words: `test_t7_1_rrf_two_lists` checks T7.1, `test_t11_5d_candidate_number` part (d) of T11.5, and `test_h6_…` H6. H7 matches the tests named by each planted bug (P) to its row by this prefix.

**No network.** A guard in `tests/conftest.py` stops every test from reaching the network (T19.8):

- `socket.getaddrinfo` and `socket.gethostbyname` raise the guard's error for any name other than `localhost`, `127.0.0.1` and `::1`;
- `socket.socket.connect` and `connect_ex` raise it for any internet address other than 127.0.0.1 and ::1. Unix sockets and pipes are not affected.

The guard is never lifted, whatever the marks of a test or the `-m` of a run. `tests/conftest.py` imports only the standard library and pytest, so that it also loads on the GPU host. The vLLM client and the EDGAR client are tested with injected openers and handmade fixtures; the Claude client is tested with fake clients that record their arguments.

**SDK objects.** A test that needs one of the SDK's errors (T10.5, T15.5, T20.8) builds it with `httpx2`, the HTTP library that `anthropic` 2.21.0 uses: `httpx2.Request` and `httpx2.Response` are the `request` and `response` that `anthropic.APIConnectionError`, `APITimeoutError` and `APIStatusError` with its subclasses take. `pyproject.toml` declares `httpx2` in the `dev` group, pinned at the version `uv.lock` holds, 2.18.1. No test sends a request through it.

**Databases.** A `db` test reaches PostgreSQL only at 127.0.0.1:5435, through DSNs that pass the guard of SPEC 2, and uses only these databases:

- **Toy rows** (T2.4, T4.8, T6.1 to T6.4, T7.5, T7.7, T8.2, T8.6, T8.8 for its `get_page` case, and T8.9). Each test creates its own database, `filings_test_` followed by 12 random hex digits, from a connection to the database `filings` (whose user, the container's `POSTGRES_USER`, may create databases). It creates the tables it needs by running the `sql` block of SPEC 23.2 as SPEC gives it, and loads its toy rows; T2.4 compares a database made by `create_schema` with one made from that block. It drops the database with `DROP DATABASE … WITH (FORCE)` when it ends, whether it passed or failed, and never reads or writes the tables of `filings`. T8.6 points `FILINGS_DSN` at its toy database, so that even a session that was not read-only could not write to the corpus.
- **The development corpus** (T4.10, T7.6, T7.8 and T8.4). The test connects read-only (`options="-c default_transaction_read_only=on"`) to `FILINGS_DSN`, or else the default DSN, and writes nothing. It is skipped, with the reason, unless each of the six development documents of SPEC 21 has chunks in corpus `dev` there; PLAN M3 ingests them.

**Messages.** A message for a person is a log record (SPEC 23), which a test reads with `caplog`, by logger, level and text. Under pytest, the `logging.basicConfig` of a `main` does nothing, because the root logger already has pytest's handlers: the record reaches `caplog`, not stderr. Only two tests read a message from stderr: T8.5, from that of the server's own process, and T2.5, the usage of `scripts/db.sh`, a shell script.

**No waiting, no real date.** Wherever a function under test takes `clock`, `now`, `sleep` or `rand` (SPEC 23), the test passes a fake `sleep` always, so that no test waits, and fakes for the others whenever a checked value depends on them. A fake `now` is a callable that returns a timezone-aware `datetime` in UTC. The arguments are keyword-only and take the names of SPEC 23: `grade_all`, `grade_live` and `filings.grade.main` take `now`, `sleep` and `rand`, and no `clock`; `read_stream` takes `clock` by keyword.

**No test question before the freeze.** Tests that retrieve or answer use the development documents or toy data, never the 150 FinanceBench questions (SPEC 14). The `data` tests of sections 1, 3, 11, 21 and H read the question file only to check the data itself, and T21.3 and H4 print ids and scores only; SPEC 14 lists them among the only readers outside the gate.

Run:

- on the Mac and in CI: `uv run pytest -q` (everything but `gpu`);
- the GPU tests, on the host with the server up: `cd ~/work/filings-rag-mcp && export PATH="$HOME/.local/bin:$PATH" && flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 --with pytest==9.2.0 python -m pytest -q -m gpu tests/test_gpu.py`. uv is `~/.local/bin/uv` on the host, which a non-interactive `ssh` shell does not have on `PATH` (SPEC 16). pytest still reads `pyproject.toml` from the repository root. `tests/test_gpu.py` imports only the standard library, pytest and `filings.hostrun`, like `hostrun` itself (SPEC 10.1).

## 1. Pins and data (SPEC 1, 3.1)

| # | Check | Pass |
|---|---|---|
| T1.1 (data) | the FinanceBench file | SHA-256 `7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b`; 150 rows; `doc_type` counts `10k` 112, `10q` 15, `8k` 9, `Earnings` 14; `question_type` counts 50, 50, 50; 84 documents; 32 companies; 189 evidence items; questions with 1, 2 and 3 evidence items: 115, 31, 4; every evidence item's `doc_name` equals its question's |
| T1.2 (data) | `shasum -a 256 -c pins/financebench.sha256` | 85 files OK |
| T1.3 | `load_questions` on a handmade file in the row format of SPEC 1: the synthetic row of SPEC 1, with `doc_name` `D` and three evidence items on `D` whose `evidence_page_num` values are 0, 41 and 41 | `gold_pages` is `(("D", 1), ("D", 42), ("D", 42))`; `justification` is `""` (null in the row); the other fields as SPEC 1 maps the synthetic row. The same row without `evidence`, with `evidence_page_num` `"4"` (a string), or with `doc_type` `"10K"` raises `ValueError` naming `financebench_id_99901` and the field |
| T1.4 (model) | the model files and `pins/bge-base-en-v1.5.sha256` | the pins file has six lines in the format `shasum -a 256` prints, each file named from the repository root, `models/bge-base-en-v1.5/…`, as in `pins/financebench.sha256` (DATA); `shasum -a 256 -c pins/bge-base-en-v1.5.sha256`, run from the root, finds all six OK; the line of `models/bge-base-en-v1.5/onnx/model.onnx` has SHA-256 `9bc579acdba21c253c62a9bf866891355a63ffa3442b52c8a37d75b2ccb91848` |
| T1.5 | `question_list_sha256` | `["a", "b"]` gives `911169ddaaf146aff539f58c26c489af3b892dff0fe283c1c264c65ae5aa59a2`; (data) the 150 ids give `9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693` |
| T1.6 | `load_dev_questions` on a handmade `questions.jsonl` with one item in the format of SPEC 21, on `APPLE_2022_10K`, whose evidence is on pages 1 and 2, and a handmade `documents.json` holding only the entry that SPEC 21 shows | `gold_pages` is `(("APPLE_2022_10K", 1), ("APPLE_2022_10K", 2))`, the pages unchanged; `company` is `Apple`, `doc_type` `10k` and `justification` `""`; `page_recall([("APPLE_2022_10K", 1)], gold_pages, 1)` is 0.5. An item on `ORACLE_2023_10K`, which that `documents.json` lacks, raises `ValueError` naming the item's `dev_id` |

## 2. Machines, services and ports (SPEC 2)

| # | Check | Pass |
|---|---|---|
| T2.1 | `check_dsn` | see below |
| T2.2 | `connect` with a DSN that `check_dsn` refuses (`host=/tmp port=5435 dbname=filings`), given as the argument and through `FILINGS_DSN`, and a fake `psycopg.connect` | raises `ValueError` (from `check_dsn`); the fake records no call |
| T2.3 | the text of `scripts/db.sh` | publishes only `127.0.0.1:5435:5432`; names only the container `filings-rag-pg` and the volume `filings-rag-pgdata`; names the image only as `pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061`, the pin of SPEC 1; contains no `docker rm`, `docker volume rm`, `prune` or `--force` |
| T2.4 (db) | `create_schema` on an empty database, then once more | the tables, columns, constraints and indexes of SPEC 23.2, read from `information_schema` and `pg_indexes`; the second run changes nothing; no index uses `hnsw` or `ivfflat`; `SELECT extversion FROM pg_extension WHERE extname = 'vector'` gives `1.0.0`, and `SHOW server_version` begins with `17.12` (the image of SPEC 1) |
| T2.5 | `scripts/db.sh`, run as a subprocess from the repository root with a fake `docker` first on `PATH`: a small script, written by the test in a temporary folder, that appends its arguments to a log there, prints on stdout and on stderr what the test gives it, and exits with the status the test gives it. No Docker is needed, and the real `docker` is never reached. One case at a time, each with an empty log | with no argument, and with the argument `bogus`: status 2, nothing on stdout, a usage on stderr that begins with `usage: scripts/db.sh`, and no docker call. `status`: exactly one call, the inspect command of SPEC 2; stdout is exactly the line `running` when the fake's inspect prints `running` and exits 0, the line `exited` when it prints `exited` and exits 0 (a script that always printed `running` would pass the other two cases), and the line `absent` when it prints a line on stderr and exits 1; status 0 and nothing on stderr each time. In each case of `start` and `stop` below, the inspect, when it is called, prints a line on stdout and one on stderr, and every other call prints the line `out` on stdout and the line `err` on stderr: the script's stdout is then exactly the line `out` and its stderr exactly the line `err`, those of the call after the inspect or of `stop`'s call. `start` with the inspect failing: the inspect, then exactly the create command of SPEC 2, its words as the `sh` block of SPEC 2 gives them, and no other call; with the inspect passing: the inspect, then `docker start filings-rag-pg`, and no other call. `stop`: exactly one call, `docker stop filings-rag-pg`. In no case does a call have the word `rm`, `prune` or `--rm`. When the call that follows `start`'s inspect (the create command, or `docker start`) or the call of `stop` exits with status 3, the script exits with status 3; when no call fails, with status 0 |

T2.1, `check_dsn` (with an empty environment unless one is given). A refused DSN raises `ValueError` whose message starts with the field given here and `": "` (SPEC 2: the first check that fails, in the order host, port, hostaddr, service):

| DSN | Result |
|---|---|
| `host=127.0.0.1 port=5435 dbname=filings user=filings` | accepted |
| `host=localhost port=5435 dbname=filings user=filings` | accepted |
| `postgresql://filings@127.0.0.1:5435/filings` | accepted |
| `host=127.0.0.1 port=5432 dbname=filings user=filings` | refused: `port` |
| `postgresql://filings@127.0.0.1/filings` | refused: `port` (none) |
| `host=10.0.0.5 port=5435 dbname=filings user=filings` | refused: `host` |
| `dbname=filings user=filings` | refused: `host` (none) |
| `host=/tmp port=5435 dbname=filings` | refused: `host` (a socket path) |
| `host=127.0.0.1,localhost port=5435,5435 dbname=filings` | refused: `host` (more than one) |
| `host=localhost hostaddr=10.0.0.5 port=5435 dbname=filings` | refused: `hostaddr` |
| `service=filings` | refused: `host` (none; the first check that fails) |
| the default DSN, with `PGHOSTADDR=10.0.0.5` in the environment | refused: `hostaddr` |
| the default DSN, with `PGSERVICE=filings` in the environment | refused: `service` |
| `host=127.0.0.1 port=5435 dbname=filings user=filings hostaddr=''` | refused: `hostaddr` (set, though empty) |
| `postgresql://filings@127.0.0.1:5435/filings?service=` | refused: `service` (set, though empty) |
| the default DSN, with `PGHOSTADDR` set to `""` in the environment | refused: `hostaddr` (set, though empty) |
| the default DSN, with `PGSERVICE` set to `""` in the environment | refused: `service` (set, though empty) |

## 3. Parsing and text (SPEC 3)

T3.1, `clean_page_text`. Inputs are Python literals; every character outside ASCII is written as a `\u` escape, in T3.2 and T3.3 as well:

| Input | Output |
|---|---|
| `"a\r\nb\rc\n"` | `"a\nb\nc"` |
| `"forward\x02looking"` | `"forward-looking"` |
| `"1\u00a0000\tx\u202fy"` | `"1 000 x y"` |
| `"x\n\uf0b7 item"` | `"x\n  item"` |
| `"a\u00adb\u200bc\ufeffd"` | `"abcd"` |
| `"end   \nnext  \n\n"` | `"end\nnext"` |
| `"\x00a\x07b\x1bc"` | `"abc"` |
| `"  \n  lead"` | `"lead"` |
| `""` | `""` |
| `"\x9f"` | `""` |
| `"Total\u2003revenue"` | `"Total revenue"` |
| `"a \r\nb"` | `"a\nb"` |
| `"p1\u2028p2"` | `"p1\np2"` |

T3.2, `norm_text`:

| Input | Output |
|---|---|
| `"  The \u2018Company\u2019\u2014\u201cNet\u201d Sales\u00a0 2022  "` | `"the 'company'-\"net\" sales 2022"` |
| `"Stra\u00dfe"` | `"strasse"` |
| `"\ufb01nance"` | `"finance"` |
| `"\uff11\uff12\uff13"` | `"123"` |
| `"\u22125\u20136"` | `"-5-6"` |
| `"co\u00adoperate"` | `"cooperate"` |
| `"Line1\r\n\tLine2"` | `"line1 line2"` |
| `""` | `""` |

T3.3, `alnum_stream`:

| Input | Output |
|---|---|
| `"Net sales: $1,234.5 (2022)"` | `"netsales123452022"` |
| `"\u2018Q4\u2019 \u2013 10-K"` | `"q410k"` |
| `"  "` | `""` |

| # | Check | Pass |
|---|---|---|
| T3.4 | `shingles` and `containment` | `shingles("A b, c d") == {("a", "b", "c"), ("b", "c", "d")}`; `containment({x}, {x, y}) == 1.0`; `containment({x, y}, {x}) == 0.5`; `containment(set(), {x}) == 0.0` |
| T3.5 (data) | `parse_pdf` page counts | `FOOTLOCKER_2022_8K_dated-2022-05-20` 4, `PEPSICO_2021_10K` 549, `3M_2018_10K` 160, `Pfizer_2023Q2_10Q` 72 (encrypted), all 84 together 12,013 |
| T3.6 (data) | the evidence check on the clean text: `alnum_stream(evidence_text)` within `alnum_stream` of the gold page | 188 of 189 found; the one not found is `financebench_id_01198` (`AMD_2022_10K`, gold page 43) |
| T3.7 | a fake page whose text call raises: page 2's `get_text_bounded` replaced by a function that raises an exception of the test's own class | `parse_pdf` raises `RuntimeError` naming the file and page 2, whose `__cause__` is the test's exception; no page is skipped |

## 4. Chunks and ingest (SPEC 4, 23.1)

T4.1, `window_bounds(n)` with size 384 and stride 320:

| n | Windows |
|---|---|
| 0 | `[]` |
| 1 | `[(0, 1)]` |
| 383 | `[(0, 383)]` |
| 384 | `[(0, 384)]` |
| 385 | `[(0, 384), (320, 385)]` |
| 704 | `[(0, 384), (320, 704)]` |
| 705 | `[(0, 384), (320, 704), (640, 705)]` |
| 1000 | `[(0, 384), (320, 704), (640, 1000)]` |
| 1024 | `[(0, 384), (320, 704), (640, 1024)]` |
| 1025 | `[(0, 384), (320, 704), (640, 1024), (960, 1025)]` |

| # | Check | Pass |
|---|---|---|
| T4.2 | `chunk_page("D", 1, "w0 w1 w2 w3 w4", tok, size=3, stride=2)` with a whitespace tokenizer whose offsets are the `\S+` runs | texts `["w0 w1 w2", "w2 w3 w4"]`, starts `[0, 6]`, ends `[8, 14]`, keys `D:p1:c0`, `D:p1:c1`; `chunk_page` on `""` gives `[]` |
| T4.3 | keys and chunk order | `chunk_key("3M_2018_10K", 59, 0) == "3M_2018_10K:p59:c0"`; `parse_chunk_key("EDGAR_66740_000006674025000010:p3:c1") == ("EDGAR_66740_000006674025000010", 3, 1)`; `sorted(["A:p10:c0", "A:p9:c1", "Pfizer_x:p1:c0", "PFIZER_x:p1:c0", "A:p9:c0"], key=chunk_order) == ["A:p9:c0", "A:p9:c1", "A:p10:c0", "PFIZER_x:p1:c0", "Pfizer_x:p1:c0"]` |
| T4.4 | form labels and header | `10k` → `Form 10-K`, `10q` → `Form 10-Q`, `8k` → `Form 8-K`, `Earnings` → `Earnings release`; `"10K"`, `"earnings"`, `"10-K"`, `"Form 10-K"`, `"20f"` and `""` each raise `ValueError`; `header("3M", "Form 10-K", "3M_2018_10K", 59) == "3M, Form 10-K, 3M_2018_10K, page 59"` |
| T4.5 (model, data) | every chunk of the 6 development documents | `n_tokens ≤ 384`; two consecutive windows of a page share exactly 64 tokens; the windows of a page cover all its tokens; chunk text equals `page_text[start:end]`; `embed_text` has at most 510 tokens |
| T4.6 | an `embed_text` over 510 tokens (fake tokenizer) | raises `ValueError`; nothing is truncated |
| T4.7 | `filings.ingest` and the pins (SPEC 23.1), in a temporary folder that holds `dev/documents.json` with only the entry that SPEC 21 shows, `data/dev/pdfs/APPLE_2022_10K.pdf` with the 9 bytes `not a pdf`, `pins/dev.sha256` with the one line `<their SHA-256>  data/dev/pdfs/APPLE_2022_10K.pdf`, and no `models/` | `corpus_documents("dev", <the folder>)` is `[IngestDocument("APPLE_2022_10K", "dev", "Apple", "Form 10-K", <the entry's source_url>, Path("data/dev/pdfs/APPLE_2022_10K.pdf"), <that SHA-256>)]`, and `check_files` on it returns `None`. With one byte of the PDF changed, `check_files` raises `ValueError` naming `data/dev/pdfs/APPLE_2022_10K.pdf`, and so does `main(["--corpus", "dev"])` run from the folder (`monkeypatch.chdir`) with `psycopg.connect` replaced by a fake that records its calls, as in T2.2: the fake records none, and since the folder has no `models/`, loading the model before the check would have raised another error. With the PDF removed, both raise `ValueError` naming it; with the line removed from the pins file, `corpus_documents` raises `ValueError` naming the PDF |
| T4.8 (db) | `store_document` on a toy database, whose rows are read through a second connection. The document is `IngestDocument("D", "dev", "Co", "Form 10-K", "https://example.com/d.pdf", Path("d.pdf"), "ab" * 32)`. A fake embedder: its `tokenizer` is the whitespace tokenizer of T4.2, and its `embed_passages(texts)` records its argument and returns an n × 768 float32 array whose row for a text t is 1 at index `len(t) % 768` and 0 elsewhere. A document E, `dataclasses.replace` of D with the `doc_id` `"E"`, is stored first in the same way, with the pages `["e0"]` | with the pages `["w0 w1 w2", "", "w3"]`, it returns 2. The `documents` row of D is `("D", "dev", "Co", "Form 10-K", "https://example.com/d.pdf", 3, "ab" * 32)`; its `pages` rows are pages 1 to 3 with those texts, the empty one included; its chunks are `D:p1:c0` (start 0, end 8, 3 tokens, `embed_text` `"Co, Form 10-K, D, page 1\nw0 w1 w2"`) and `D:p3:c0` (start 0, end 2, 1 token, `"Co, Form 10-K, D, page 3\nw3"`), each with corpus `dev`, company `Co` and, as embedding, the fake's row for its `embed_text`; `embed_passages` was called once for D, with those two texts in that order. Stored again with the same arguments, every row of the three tables, all columns read as text, is as before. Stored with the pages `["w9"]`, D has `pages` 1, one `pages` row and one chunk, `D:p1:c0`. The rows of E never change |
| T4.9 | `corpus_documents("edgar", <a temporary folder>)` on handmade files: `data/edgar/CIK0000066740.json`, which is `{"filings": {"recent": {"form": ["10-Q", "10-K"], "accessionNumber": ["0000066740-25-000020", "0000066740-25-000010"], "primaryDocument": ["mmm-20250331.htm", "mmm-20241231.htm"]}}}`; and `results/edgar-demo.json`, which is `{"meta": {}, "fetches": […]}` with two fetches: `https://data.sec.gov/submissions/CIK0000066740.json` with that file's SHA-256, then `https://www.sec.gov/Archives/edgar/data/66740/000006674025000010/mmm-20241231.htm` with the SHA-256 `"cd" * 32` (their other keys any values of their types) | `[IngestDocument("EDGAR_66740_000006674025000010", "edgar", "3M", "Form 10-K", "https://www.sec.gov/Archives/edgar/data/66740/000006674025000010/mmm-20241231.htm", Path("data/edgar/66740/000006674025000010/mmm-20241231.htm"), "cd" * 32)]`: the accession without its dashes, and the form of index 1, where the accession is, as `"Form "` and the form as filed. With one byte of the submissions JSON changed, it raises `ValueError` naming `data/edgar/CIK0000066740.json`; with index 1 taken out of the three lists and the first fetch's SHA-256 made that of the new file, `ValueError` naming `EDGAR_66740_000006674025000010` |
| T4.10 (db, data) | the development corpus (Databases, above), with `dev/documents.json` and the six PDFs | for each document, the `documents` row has corpus `dev`, the `company` and `source_url` of `dev/documents.json`, the form `form_label(doc_type)`, a `sha256` equal both to `hashlib.sha256` of the bytes of `data/dev/pdfs/<doc_id>.pdf` and to its line in `pins/dev.sha256`, and `pages` equal to the number of pages that `parse_pdf` gives; its `pages` rows are pages 1 to `pages`, with the texts that `parse_pdf` gives |

## 5. Embeddings (SPEC 5)

| # | Check | Pass |
|---|---|---|
| T5.1 (model) | `embed_passages` on 3 texts | shape `(3, 768)`, float32, every row's L2 norm within 1e-5 of 1 |
| T5.2 (model) | the same text embedded alone twice; then once alone and once as the first text of one batch of 32, whose other 31 texts are longer | identical bits the first way; cosine ≥ 0.99999 the second |
| T5.3 (model) | `embed_query("x")` | equals `embed_passages(["Represent this sentence for searching relevant passages: x"])[0]` exactly |
| T5.4 (model) | the ONNX Runtime session | providers exactly `["CPUExecutionProvider"]`; intra-op threads 4, inter-op 1 |
| T5.5 (model) | a sanity check of meaning | cos(q("total revenue"), p("Net sales increased in the year")) > cos(q("total revenue"), p("The weather was mild in the spring")) |
| T5.6 (model) | with n the number of tokens of `QUERY_INSTRUCTION`, encoded without special tokens by `tokenizers.Tokenizer.from_file` on the model's `tokenizer.json`: `embed_query(" ".join(["a"] * (510 - n)))`, then the same with one more `"a"` | a vector of shape (768,), the query and its instruction being exactly 510 tokens; then `ValueError` |

## 6. Full-text search (SPEC 6)

| # | Check | Pass |
|---|---|---|
| T6.1 (db) | the query of `"What was the revenue growth in 2022?"` as text | `'revenu' \| 'growth' \| '2022'`. "what", "was", "the" and "in" are English stop words, and Snowball stems "revenue" to "revenu". CHECK on PostgreSQL 17.12; if it differs, find out which side is wrong before changing anything. Settled at M5: it passed on the corpus database, PostgreSQL 17.12 (LOG, 2026-12-17, "Development runs, part a") |
| T6.2 (db) | `"what is the"` | an empty list, no error |
| T6.3 (db) | toy chunks A `"Revenue was flat."`, B `"Revenue growth was strong."`, C `"The weather was mild."`, query `"revenue growth"` | order `[B, A]`; C absent |
| T6.4 (db) | two chunks with the same text in `PFIZER_x` and `Pfizer_x` | `PFIZER_x` first (`COLLATE "C"`) |

## 7. Hybrid search (SPEC 7)

Keys in T7.1 to T7.3: A = `d:p1:c0`, B = `d:p2:c0`, C = `d:p3:c0`, D = `d:p4:c0`.

| # | Check | Pass (tolerance 1e-15) |
|---|---|---|
| T7.1 | `rrf_fuse([[A, B, C], [C, A, D]])` | `[(A, 123/3782 = 0.03252247488101534), (C, 124/3843 = 0.032266458495966696), (B, 1/62 = 0.016129032258064516), (D, 1/63 = 0.015873015873015872)]` |
| T7.2 | `rrf_fuse([[B], [A]])` | both 1/61; order `[A, B]` |
| T7.3 | a key at rank 50 of one list only | score 1/110 = 0.00909090909090909 |
| T7.4 | `top=10` with 15 distinct keys; with 3 keys | 10; 3 |
| T7.5 (db) | the scopes, with a development chunk and an EDGAR chunk whose text equals a FinanceBench chunk | `single` returns only its document; `shared` returns only corpus `financebench` |
| T7.6 (db, model) | the vector list against a numpy brute-force cosine search over the same scope, for the five queries below, each over `Scope("dev")`; the reference distances are computed in float64 from the stored vectors | the same keys in the same order, except among ties: at every rank i ≤ 50, the float64 distance of the database's key and the reference distance at rank i differ by at most 1e-6, and two keys may swap places only if their reference distances differ by at most 1e-6 |
| T7.7 (db) | two equal vectors in `PFIZER_x` and `Pfizer_x` | `PFIZER_x` first |
| T7.8 (db, model, data) | `hybrid_search(conn, embedder, q, Scope("dev", doc_id=D))` for each development document D and each of the five queries below | at most 10 passages, all from D; `fused` has as many entries, and the passages' keys are its keys in order, so that `passages[i]` is P(i + 1); for each passage, `header + "\n" + text` equals its chunk's stored `embed_text` |

T7.6, T7.8 and T8.4 use these five queries, made up for the tests and the same for every document:

1. `What was total revenue for the fiscal year?`
2. `How much cash and cash equivalents did the company hold at the end of the period?`
3. `What are the main risks the company describes?`
4. `How many employees does the company have?`
5. `What did the company spend on research and development?`

## 8. MCP server (SPEC 8)

| # | Check | Pass |
|---|---|---|
| T8.1 | the tool list | exactly `search_filings`, `get_page` and `list_documents`; parameters and defaults as SPEC 8; read-only and not open-world |
| T8.2 (db, model) | a `search_filings` result, after `configure(Deps(connect=<a read-only connection to the test database>, embedder=<the tests' shared Embedder>))`, on toy rows | a `dict` with the fields of SPEC 8; the results come in the order of `fused` (SPEC 8), each result's `chunk` the key at its place there, and `rank` counts from 1; each result's `text` is its chunk's text, without the header; its `score` equals, as a float, the chunk's score in `fused` of `hybrid_search` with the same query and scope on the same database, unrounded; the citation label is the header; the URL is `citation_url` of the chunk's document and page |
| T8.3 | after `configure(Deps(connect=<fake>, embedder=<fake>))`, whose fakes record their calls: `search_filings` with an empty query, a query of spaces, k = 0 and k = 21; `get_page` with page 0 | each raises `ToolError` whose message names the problem: the query, k, or the page, which it names as `page 0` (SPEC 23, Messages); neither fake is called, because the arguments are checked before any connection (SPEC 8) |
| T8.4 (db, model, data) | `search_filings(q, doc_id=D, corpus="dev")` against `hybrid_search(conn, emb, q, Scope("dev", doc_id=D))`, for each development document D and each of the five queries below | the same chunk keys in the same order |
| T8.5 (model) | the server as a stdio subprocess: `async with Client(stdio_client(StdioServerParameters(command=sys.executable, args=["-m", "filings.mcp_server"], cwd=<repository root>), errlog=err)) as client:` then `await client.list_tools()`, with `from mcp import Client, StdioServerParameters`, `from mcp.client.stdio import stdio_client`, and `err` a temporary file open for writing. No database is needed: connections open per call | the three tools of SPEC 8; stdout carries only protocol; `err` holds the line `filings-search ready`, which `main` logs at INFO once the model has loaded, and which reaches stderr through `main`'s `logging.basicConfig` (SPEC 8, 23) |
| T8.6 (db) | a write through `default_deps().connect()`, the server's connection | rejected as read-only |
| T8.7 | the database down: `configure(Deps(connect=<a function that raises psycopg.OperationalError>, embedder=<a fake that records its calls>))`, then each of the three tools with valid arguments | each raises `ToolError` whose message contains `scripts/db.sh start`; the embedder is not called |
| T8.8 | `citation_url`; and, as a `db` test on toy rows, the citation of `get_page("EDGAR_66740_000006674025000010", 3)` after `configure(Deps(connect=<a read-only connection to the test database>, embedder=<a fake that records its calls>))`, with that document stored in corpus `edgar`, company `3M`, form `Form 10-K`, source URL `https://www.sec.gov/Archives/x.htm` and 3 pages of any text | `("financebench", "3M_2018_10K", 59, <its doc_link>)` → `https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs/3M_2018_10K.pdf#page=59`, whatever the `doc_link`; `("dev", "APPLE_2022_10K", 1, "https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs/APPLE_2022_10K.pdf")` → the same URL followed by `#page=1`; `("edgar", "D", 3, "https://www.sec.gov/Archives/x.htm")` → `"https://www.sec.gov/Archives/x.htm"`. The citation of `get_page` is exactly `{"label": "3M, Form 10-K, EDGAR_66740_000006674025000010, page 3 (page of the HTML as split here)", "url": "https://www.sec.gov/Archives/x.htm"}`, the header of SPEC 4 followed by the words of SPEC 8, and the embedder fake is not called |
| T8.9 (db) | after `configure(Deps(connect=<a read-only connection to the test database>, embedder=<a fake that records its calls>))`, with toy documents loaded: `search_filings` with an unknown `doc_id`, and with an unknown company; `list_documents` with an unknown company; `get_page` of a known document at its page count + 1 | each raises `ToolError` naming the unknown value, or the page and the page count; the embedder fake is not called |
| T8.10 (model) | after `configure(Deps(connect=<a fake that returns a fake connection>, embedder=<a function that returns the tests' shared Embedder>))`: `search_filings` with the query of T5.6 that has one token too many, `" ".join(["a"] * (511 - n))`, with n the number of tokens of `QUERY_INSTRUCTION` (SPEC 8, check 4) | raises `ToolError`, not `ValueError`, whose message contains `510`, and whose `__cause__` is the `ValueError` of `embed_query` |

## 9. Prompts (SPEC 9, 11.1)

| # | Check | Pass |
|---|---|---|
| T9.1 | `prompts/answer.txt` | equals, byte for byte, the `text` block of SPEC 9 (the test reads it from `docs/SPEC.md`), ending with one `"\n"` |
| T9.2 | `render_answer_prompt("What was revenue? {passages}", [P1, P2])` with P1 = `Passage(doc_id="ACME_2022_10K", page=3, index=0, company="Acme", form="Form 10-K", text="Revenue was $5 million.")` and P2 = `Passage(doc_id="ACME_2022_10K", page=7, index=0, company="Acme", form="Form 10-K", text="Costs {question} rose.")` | the template up to `{passages}`, then the block below, then `"\n"` |
| T9.3 | `nemotron_messages(p, False)` and `nemotron_messages(p, True)` | `[{"role": "system", "content": "/no_think"}, {"role": "user", "content": p}]`; the same with `"/think"` |
| T9.4 | `prompts/grader.txt` | equals, byte for byte, the `text` block of SPEC 11.1 (the test reads it from `docs/SPEC.md`), ending with one `"\n"` |
| T9.5 | `render_grader_prompt("Q", "A", "", "C")` | contains `"Analyst's note:\n\n\nCandidate answer:\nC\n"` |

T9.2, the rendered text from `Passages:` to the end (the placeholders inside the passage and the question stay as they are):

```text
Passages:

[P1] Acme, Form 10-K, ACME_2022_10K, page 3
Revenue was $5 million.

[P2] Acme, Form 10-K, ACME_2022_10K, page 7
Costs {question} rose.

Question: What was revenue? {passages}
```

## 10. Answer engines (SPEC 10)

| # | Check | Pass |
|---|---|---|
| T10.1 | `answer_request("claude-haiku-5-5", "medium", "P")` | exactly `{"model": "claude-haiku-5-5", "max_tokens": 16384, "thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"}, "messages": [{"role": "user", "content": "P"}]}`, so no `system`, `temperature`, `top_p`, `top_k`, `fallbacks`, `betas`, `cache_control` or `tools` |
| T10.2 | `consume_stream(events, 0.0, "claude-haiku-5-5")` on the fake raw events below; then on the same events with `cache_creation_input_tokens` 2,000 in `message.usage` and its `cache_creation` `None`, as the SDK gives a usage without the split by duration; then with that `cache_creation` `SimpleNamespace(ephemeral_5m_input_tokens=500, ephemeral_1h_input_tokens=1500)` | status `answered`; TTFA 2.5, total 3.0; visible answer `"Answer"`; usage 100 and 50; refusal category `None`. Without the split: `usage.cache_write_5m` 2,000 and `cache_write_1h` 0, and `cost_usd` 0.000285, which is (100 × $0.10 + 50 × $0.50 + 2,000 × $0.125) per million: every cache-write token at the 5-minute price (SPEC 12.6). With the split: 500 and 1,500, and `cost_usd` 0.0003975, which is (100 × $0.10 + 50 × $0.50 + 500 × $0.125 + 1,500 × $0.20) per million. Both flagged `cache`; tolerance 1e-12 |
| T10.3 | stop reason `refusal` with a `stop_details` category | status `refused` with the category; not queued for grading |
| T10.4 | stop reason `max_tokens` | flag `truncated`; queued for grading |
| T10.5 | `answer_one` with a fake client: a stream that raises a 529 `APIStatusError` after one text delta, then succeeds; a stream that raises, after one text delta, an `APIStatusError` with status 200 and `type` `"overloaded_error"` (an `error` event in the stream, SPEC 23.4), then succeeds; and a create call that raises a 400, `anthropic.BadRequestError`, as the SDK raises it for that status. Then three clients whose every attempt fails, with the default 6 attempts: each create call raises `anthropic.OverloadedError` on a 529 response, as the SDK raises it for that status; each stream raises the status-200 `overloaded_error` above after one text delta; each create call raises `anthropic.APIConnectionError` | the first two: attempts 2, and the partial text is not in the answer; the 400: attempts 1, outcome `error`, reason `"BadRequestError 400"`. The three that always fail: `error` after 6 attempts, with the reason `"OverloadedError 529"`, `"APIStatusError 529"` (the status of the event's type, SPEC 23.4) and `"APIConnectionError"` (no status): the class name, then a space and the status when there is one (SPEC 16) |
| T10.6 | `request_body(run_config(load_eval(), "nemotron-off"), "P")`, and the same for `nemotron-on`; `load_eval()` reads the committed `config/eval.toml`, which T14.4 checks | exactly the two bodies of SPEC 10.1 with `"P"` as the prompt; the `nemotron-off` body has no `top_p` |
| T10.7 | `read_stream` on handmade SSE lines | see below |
| T10.8 | `visible_answer` | `("abc</think>\n\nAnswer", True)` → `"Answer"`; `("x</think>y</think> z", True)` → `"z"`; `("no tag", True)` → `None`; `("plain answer ", False)` → `"plain answer"`; `("a</think>b", False)` → `"b"`; `("abc</think>  \n", True)` → `None`; `("   ", False)` → `None` |
| T10.9 | `final_answer` and `is_declined` | see below |
| T10.10 | `citations` | `("See [P1] and [P3][P12].", 10)` → `([1, 3], 1)`; `("[P2, P5] and [P5]", 10)` → `([2, 5], 0)`; `("[P1;P3]", 3)` → `([1, 3], 0)`; `("[p1] [P 1] [1]", 5)` → `([], 0)`; `("[P7][P7]", 5)` → `([], 2)`, a bad citation counted each time it is cited (SPEC 10.3) |
| T10.11 | imports of `filings/__init__.py`, `filings/hostrun.py`, `filings/backoff.py` and `filings/config.py` (AST) | only modules in `sys.stdlib_module_names`, apart from each other |
| T10.12 | the preflight against the fake server below | see below |
| T10.13 (gpu) | on the host with the server up: 2 development prompts per mode | `/tokenize` answers in the format of SPEC 10.1 for all 4; both modes parse; reasoning on contains `</think>`; each stream has the forms of SPEC 10.1: `data:` lines of content chunks, then one usage chunk with empty `choices`, then `data: [DONE]`; `data/runs/server.log` has a line that `re.search(r"Maximum concurrency for 32,768 tokens per request: ([0-9]+\.[0-9]+)x", line)` matches, with the number at least 8. The prompts are the first 2 lines of `data/runs/dev/prompts.jsonl`, for each mode |
| T10.14 | `consume_stream`, framed as T10.2, with text block 0 (deltas `"  The total"`, `" is 5. "`), a thinking block 1, and text block 2 (deltas `"Final answer: 5"`, `"\n"`) | visible answer `"The total is 5. Final answer: 5"`: the texts joined with `""`, then stripped |
| T10.15 | `consume_stream`, framed as T10.2, with a refusal in the middle of the stream: a `text_delta` `"Partial answer"` in a text block at 1.0, then a `message_delta` with `stop_reason` `"refusal"` and `stop_details` `SimpleNamespace(type="refusal", category="cyber", explanation=None)`; the same with `stop_details` `None`; and with a `category` of `None` | status `refused`, no visible answer (`None`), not queued for grading; the category is `"cyber"`, then `None`, then `None` |
| T10.16 | `answer_one` for `claude-haiku-5-5` with a fake client whose stream starts with a `message.model` of `"claude-sonnet-5-5"`; of `"claude-haiku-5-5-20261001"`; of `"claude-haiku-5-5-latest"`. And `run_requests` with `run_config(load_eval(), "nemotron-off")`, the fake server of T10.12, and a fake stream whose second chunk has `"model": "other"` | `error` with the reason `model_mismatch`, after 1 attempt; `answered`; `error`, `model_mismatch`. The `run_requests` row is `error`, `model_mismatch`, after 1 attempt |
| T10.17 | `consume_stream`, framed as T10.2, with a thinking block only, then `stop_reason` `"max_tokens"` | status `no_answer`, flagged `truncated`, not queued for grading |
| T10.18 | `run_config(load_eval(), name)` for the seven runs of SPEC 23.3, and for `nemotron-off-repeat` and `haiku-1-repeat` | each dict has exactly the keys of SPEC 23.1 for its engine, with the values of its table; `nemotron-off` and `haiku-1-repeat` give the two dicts that SPEC 23.1 shows; `nemotron-on` has `reasoning` true, `temperature` 0.6 and `top_p` 0.95; `run_config(load_eval(), "haiku-3")` raises `KeyError` naming it |
| T10.19 | `clock_lock` on a clock file whose header is H (below) and whose line is `2026/12/15 10:00:00.000, 210 MHz, 2040 MHz, 2040 MHz, 2040 MHz, 6251 MHz, 6251 MHz, 0x0000000000000001, Not Active`; then that line with the application graphics clock `810 MHz`; with the application memory clock `5001 MHz`; with the last value `Active`; and with `Active` under a header whose last name is `clocks_throttle_reasons.applications_clocks_setting`, as older drivers print it. Then the line that driver 620.70.06 printed at M5 (LOG, 2026-12-18, "Development runs, part b"), with its four application-clock values deprecated: `2026/12/18 06:55:47.602, 210 MHz, 2040 MHz, [Requested functionality has been deprecated], [Requested functionality has been deprecated], [Requested functionality has been deprecated], [Requested functionality has been deprecated], 0x0000000000000001, Not Active`; and that line with its last value `Active`. Then `record_clocks` with a fake `run_cmd` that returns the 810 MHz file, and with one that returns the first | `[]`; `["clocks.applications.graphics"]`; `["clocks.applications.memory"]`; `["clocks_event_reasons.applications_clocks_setting"]`; `["clocks_throttle_reasons.applications_clocks_setting"]`; then `[]`, since the deprecated values compare equal, and `["clocks_event_reasons.applications_clocks_setting"]`, the one field that can show an `-ac` setting on that driver (SPEC 10.1). `record_clocks` writes exactly the bytes `run_cmd` returned, calls it once with `["nvidia-smi", "--query-gpu=<fields>", "--format=csv"]`, and returns `["clocks.applications.graphics"]`, then `[]`; `--clocks` exits with 3, after one ERROR record of `filings.hostrun` whose message is exactly `application-clock setting found: clocks.applications.graphics`, then with 0 and no ERROR record |
| T10.20 | `passage_count` (SPEC 10.3) on the prompt `"[P1] Apple, Form 10-K, APPLE_2022_10K, page 3\nTotal 1,234\n[P2] see the note below\n\n[P2] Apple, Form 10-K, APPLE_2022_10K, page 4\nTotal 5,678"`, whose chunk line `[P2] see the note below` starts with `[P2] ` but is not a header; on the prompt of T16.2; on that prompt with its second header's `[P2]` changed to `[P3]`; and on it with the numbers of its two headers swapped | 2; 2; `ValueError` naming the `[P3]` header; `ValueError` naming the header `[P2] Apple, Form 10-K, APPLE_2022_10K, page 3` |
| T10.21 | `run_requests` with `run_config(load_eval(), "nemotron-off")`, one prompt of 5,000 tokens, the fake server of T10.12, a fake `clock` that always returns 0.0, a fake `sleep` that records its arguments and `rand` returning 0.5: first with an `open_stream` whose first stream is that of T10.12 without its `data: [DONE]` line, and whose later streams are complete; then with every stream lacking that line; then with an `open_stream` that raises `urllib.error.HTTPError` 500 each time | the first: the row is `answered` after 2 attempts, `open_stream` was called twice, the sleeps are `[0.5]`, and one WARNING record of `filings.backoff` says exactly `retry 1 of 2: network error, waiting 0.50 s`: a stream that ends before `data: [DONE]` is a failed attempt, retried as a network error (SPEC 10.1, 20). The second: `error` with the reason `"ConnectionError"`, after 3 attempts, `run["max_attempts"]`, with the sleeps `[0.5, 1.0]`. The third: `error` with the reason `"HTTPError 500"`, after 3 attempts, with the same sleeps (SPEC 16) |

T10.19, the header H of the clock file, in the form this host's driver prints (the clock captures, LOG): each name with its ` [unit]`, `clocks.sm` as `clocks.current.sm`, and the `clocks_event_reasons.*` names:

```text
timestamp, clocks.current.sm [MHz], clocks.max.sm [MHz], clocks.applications.graphics [MHz], clocks.default_applications.graphics [MHz], clocks.applications.memory [MHz], clocks.default_applications.memory [MHz], clocks_event_reasons.active, clocks_event_reasons.applications_clocks_setting
```

T10.2, the fake raw events, each a (time, event) pair. The events are `types.SimpleNamespace` objects with the SDK's attribute names (SPEC 10.2):

1. 0.4: `message_start`, with `message.id` `"msg_1"`, `message.model` `"claude-haiku-5-5"`, and `message.usage` with `input_tokens` 100 and the cache fields 0;
2. 0.5: `content_block_start`, index 0, `content_block.type` `"thinking"`;
3. 0.6: `content_block_delta`, index 0, a `thinking_delta` with empty text;
4. 1.9: `content_block_stop`, index 0;
5. 1.95: `content_block_start`, index 1, `content_block.type` `"text"`;
6. 2.0: `content_block_delta`, index 1, `text_delta` `"  "`;
7. 2.5: `content_block_delta`, index 1, `text_delta` `"Answer"`;
8. 2.6: `content_block_stop`, index 1;
9. 2.9: `message_delta`, `delta.stop_reason` `"end_turn"`, `delta.stop_details` `None`, `usage.output_tokens` 50;
10. 3.0: `message_stop`.

T10.7, `read_stream(lines, reasoning, clock=<fake>)`. The lines are `data:` lines in the forms of SPEC 10.1, each as bytes ending in `b"\n"`, without the empty lines between them; the times are their arrival times, which the fake clock returns in order, one per line:

- **Reasoning off.** Content deltas `""` at 1.0, `" "` at 1.1, `"Fi"` at 1.2 and `"nal"` at 1.3, the last with finish reason `stop`; a usage chunk with empty choices (`prompt_tokens` 900, `completion_tokens` 4) at 1.35; `data: [DONE]` at 1.4. Expected: text `" Final"`, first token 1.1 (the first non-empty content), first answer token 1.2, end 1.4 (the arrival of `[DONE]`, not of the usage chunk), finish reason `stop`, usage 900 and 4; the clock was read 6 times.
- **Reasoning on.** Deltas `"reason"` at 1.0, `"ing</th"` at 1.1, `"ink>"` at 1.2, `"\n"` at 1.3 and `"Ans"` at 1.4, the last with finish reason `stop`; `[DONE]` at 1.5. Expected: first answer token 1.4, because the closing tag is found across two deltas and only the `"Ans"` delta adds non-whitespace after it.

T10.9, `final_answer` (and `is_declined` on its result). The numbers are synthetic, as in T11.5:

| Text | `final_answer` | Declined |
|---|---|---|
| `"Some text\nFinal answer: $2,468 million"` | `"$2,468 million"` | no |
| `"**Final answer:** 31.42"` | `"31.42"` | no |
| `"final answer: Yes."` | `"Yes."` | no |
| `"Final answer: 1\nmore\nFinal answer: 2"` | `"2"` | no |
| `"No final line"` | `None` | no |
| `"> Final Answer: cannot be determined from the passages"` | `"cannot be determined from the passages"` | yes |
| ``"`Final answer:` `7.5%`"`` | `"7.5%"` | no |
| `"Total 5\r\nFinal answer:\t1,234\t"` | `"1,234"` | no |
| `"Final answer: 1\u2028Final answer: 2"` | `"2"` | no |
| `"\u3000Final answer:\u00a07\u00a0"` | `"7"` | no |

In the last three, `str.splitlines()` ends a line at `"\r\n"` and at U+2028, and the whitespace stripped is whatever Python's `\s` matches: the tab, U+3000 and the no-break space U+00A0 (SPEC 10.3).

T10.12, the preflight of SPEC 10.1, through `preflight` and through `run_requests` (SPEC 23), with `run = run_config(load_eval(), <run>)` for the run named in each row, and a fake server:

- `get_json("/v1/models")` returns `{"object": "list", "data": [{"id": "nemotron-fp8", "object": "model"}]}`.
- `post_json("/tokenize", body)` records the body and returns `{"count": c, "max_model_len": 32768, "tokens": [0] * c, "token_strs": None}`, with c given per prompt below.
- The completion opener `open_stream` records every call, and returns a complete stream in the forms of SPEC 10.1: a content chunk with model `nemotron-fp8`, content `"Final answer: 1"` and finish reason `stop`; a usage chunk with `prompt_tokens` 5000 and `completion_tokens` 5; and `data: [DONE]`.

| Run, token counts of the prompts | Result |
|---|---|
| `nemotron-off`; 5000, 30720 | passes and returns `[5000, 30720]` (30,720 + 2,048 = 32,768) |
| `nemotron-off`; 5000, 30721 | raises `PreflightError`, naming the second prompt's id |
| `nemotron-on`; 16384 | passes (16,384 + 16,384 = 32,768) |
| `nemotron-on`; 16385 | raises `PreflightError` |
| `nemotron-off`; 5000, with `"max_model_len": 4096` in the answer | raises `PreflightError` |
| `nemotron-off`; `/v1/models` lists only `other-model` | raises `PreflightError` naming `/v1/models`, before any `/tokenize` call |
| `nemotron-off`; `post_json` raises `urllib.error.HTTPError` with code 400 | raises `PreflightError`, after one attempt, with that `HTTPError` as its `__cause__` |

Every recorded `/tokenize` body is exactly `{"model": "nemotron-fp8", "messages": nemotron_messages(prompt, reasoning), "add_generation_prompt": True}`. In every case that raises, `run_requests` sends no completion request: `open_stream` records no call.

## 11. Grading (SPEC 11)

| # | Check | Pass |
|---|---|---|
| T11.1 | `grader_request("G")` | exactly `{"model": "claude-opus-5-5", "max_tokens": 4096, "thinking": {"type": "adaptive"}, "output_config": {"effort": "high", "format": {"type": "json_schema", "schema": GRADE_SCHEMA}}, "messages": [{"role": "user", "content": "G"}]}`, with `GRADE_SCHEMA` as SPEC 11.1. 4096 is the value that SPEC 11.1 set from the development runs, in the same commit as this row; it was 8192 until then |
| T11.2 | `parse_grade` | `{"label": "correct", "reason": "ok"}` parses; `{"label": "maybe", "reason": ""}`, `{"label": "correct"}`, an extra key and the text `not json` each raise `pydantic.ValidationError` |
| T11.3 | grading through the fake batch client below | see below |
| T11.4 | `grading_order` on 10 keys `("s", "r", "q0")` … `("s", "r", "q9")` | `random.Random(20261215).shuffle` of the sorted list gives the items at positions `[8, 0, 3, 6, 9, 4, 2, 7, 1, 5]`: q8, q0, q3, q6, q9, q4, q2, q7, q1, q5 |
| T11.5 | the numeric checker | parts (a) to (e) below |
| T11.6 | `cohen_kappa` on the table below; then on `[[3, 0, 0], [0, 0, 0], [0, 0, 0]]`, where both give `correct` to all three rows, and on `[[0, 3, 0], [0, 0, 0], [0, 0, 0]]`, where the grader gives `correct` and the other `incorrect` to all three | p_o = 17/20 = 0.85, p_e = 44/75, kappa = 79/124 = 0.6370967741935484 (tolerance 1e-15). The second: p_o = p_e = 1, so kappa is undefined and it raises `ValueError` (SPEC 11.2). The third: p_o = p_e = 0, kappa = 0.0 |
| T11.7 | `draw_sample` and `write_packet` on the fixture below | see below |
| T11.8 (data) | the trace selection of SPEC 18 | `financebench_id_01028`, `financebench_id_10130`, `financebench_id_00299` |
| T11.9 | `grading_groups` on the keys `("single", "nemotron-off", "q1")`, `("single", "haiku-1", "q1")`, `("single", "nemotron-off", "q2")`, `("single", "haiku-1", "q2")`, `("single", "sonnet", "q1")`, `("shared", "haiku", "q1")` | group 1: `("single", "nemotron-off", "q2")`, `("single", "haiku-1", "q2")`, `("single", "haiku-1", "q1")`, `("single", "nemotron-off", "q1")`; group 2: `("shared", "haiku", "q1")`, `("single", "sonnet", "q1")`. Each group is its sorted keys shuffled by a new `random.Random(20261215)` |
| T11.10 | `grade_all` with `batch_size=2` on four keys of group 1 (`("single", "nemotron-off", "q1")`, `("single", "haiku-1", "q1")`, `("single", "nemotron-off", "q2")`, `("single", "haiku-1", "q2")`), each with the `params` `grader_request("G")`, which is 417 bytes, so that each has the bound b = 0.041994 at the batch price (`request_bound_usd`, SPEC 15: (417 + 100) × $2 + 4,096 × $10 per million); the fake client of T11.3 with every result `succeeded` with a valid grade and usage input 1,000 and output 100; and a budget whose limit is 1.5 × the bound of one batch, 1.5 × 2b = 0.125982; then the same with a limit below the bound of one request | the second batch is created only after `retrieve` has returned `ended` for the first and its two results are settled; all four are graded, and the budget never stops. With the lower limit, `create` is never called, and all four are `ungraded`, each with the failure `budget` |
| T11.11 | `grade_live` on 10 requests whose `params` are `grader_request(p, 32768)`, with a fake client whose `messages.stream(**params)` returns an async context manager; its `get_final_message()` awaits `asyncio.sleep(0)`, then returns a message with the grader's `model`, `stop_reason` `"end_turn"`, a valid grade, and usage input 1,000 and output 100 | `messages.stream` is called once per request, with exactly its `params` (`max_tokens` 32,768); `messages.create` is never called; at most 8 streams are open at once; all 10 are graded; the ledger has one reservation and one settlement per request, under `<custom_id>#1` |
| T11.12 | `grade_all` with `batch_size=2` on the four keys of T11.10, each with the `params` `grader_request("G")`, so that the four have one bound b = 0.041994 (417 bytes; `request_bound_usd`, batch price: (417 + 100) × $2 + 4,096 × $10 per million); the fake client of T11.3 with every result `succeeded` with a valid grade and usage input 1,000 and output 100; and a budget whose limit is 1.5 × b, so that no batch of two fits (SPEC 11.1, step 3) | `create` is called four times, each with one request, in the grading order, and each time only after the previous batch has ended and its result is settled ($0.003 each); all four are graded, and no grade has the failure `budget` |
| T11.13 | the development grading (SPEC 11.1): `main(["--setting", "dev", "--budget-usd", "1"], client=<the fake of T11.3>, now=<fixed at 2026-12-20T10:00:00Z>, sleep=<a fake>, rand=lambda: 0.5)`, from a temporary git repository with one commit (`monkeypatch.chdir`) that has no `config/freeze.json` and no `results/spend.jsonl`. It holds `config/eval.toml` and `prompts/grader.txt` as SPEC gives them (23.3, 11.1); the handmade FinanceBench file of T14.9, with mode 000; `dev/documents.json` with the entry of `APPLE_2022_10K` (SPEC 21); `dev/questions.jsonl` with three synthetic items, `dev-01` to `dev-03`, on that document; and `results/answers/dev/haiku-1.jsonl`, one answer row per item in the format of SPEC 16, `answered` for `dev-01` and `dev-02` and `error` for `dev-03`. Every result is `succeeded` with a valid grade and usage input 1,000 and output 100. Then `main` again with the same arguments, as in a second development pass. Then `main(["--setting", "dev", "--repeat", "--budget-usd", "1"])` | returns 0, and raises neither `FreezeError` nor `PermissionError`. `create` is called once, with two requests, `dev__haiku-1__dev-01` then `dev__haiku-1__dev-02` (group 2), each with the `params` `grader_request(render_grader_prompt(<the item's question>, <its answer>, "", <the row's visible_answer>))`. It writes `results/grades/dev/grader.jsonl` with those two rows, sorted, each with the setting `dev`, the label of its grade, 1 attempt, no failure, 1,000 and 100 tokens and `usd` 0.003; `results/grades/dev/grader-meta.json` with the keys of SPEC 16's first table, `command` `["filings.grade", "--setting", "dev", "--budget-usd", "1"]`, `freeze_commit` and `freeze_sha256` null, `amendments` `[]`, `head` the repository's HEAD, `budget_usd` 1, `ledger_total_start` 0 (no ledger yet, SPEC 15) and `budget_stopped` false; and `results/grades/dev/batches.jsonl`, one line with the two custom ids in that order. Nothing else is written under `results/grades/`. `results/spend.jsonl` has a reservation and a settlement, under the command `filings.grade`, for each of `dev__haiku-1__dev-01#1` and `dev__haiku-1__dev-02#1`. After the second call, `grader.jsonl` still has those two rows, `batches.jsonl` has two lines, and the ledger has each of the two keys reserved and settled twice (SPEC 15). The third call exits with status 2, before the lock, and changes no file |
| T11.14 | the test set's grading, run twice (SPEC 11.1): `main(["--budget-usd", "1"], client=<the fake of T11.3>, now=…, sleep=…, rand=…)` from a temporary repository whose gate passes, as in T14.2, with `config/eval.toml` and `prompts/grader.txt` as SPEC gives them. `results/answers/single/nemotron-off.jsonl` and `haiku-1.jsonl` each have an `answered` row for two questions of its handmade FinanceBench file. Every result is `succeeded` with a valid grade and usage input 1,000 and output 100. Then `results/answers/single/haiku-1-repeat.jsonl`, with an `answered` row for the same two questions, is added, and `main` is called again with the same arguments | the first call sends the four requests of `nemotron-off` and `haiku-1` and writes `results/grades/grader.jsonl` with their four rows, sorted by (setting, run, id). The second call sends exactly the two requests of `haiku-1-repeat`, under `single__haiku-1-repeat__<id>`; `grader.jsonl` then has six rows, sorted, the four of the first call unchanged; `results/grades/grader-meta.json` is that of the second call, with `ledger_total_start` 0.012 (four settlements of $0.003, tolerance 1e-12); `results/grades/batches.jsonl` has one line for each call's batch; nothing is written under `results/grades/dev/` |
| T11.15 | `read_labels` (SPEC 11.3) on a `packet.csv` written by `csv.writer`: the header of SPEC 11.3, then the rows of items 3, 1 and 2, in that order, with any texts and notes and the labels `" Correct "`, `"incorrect"` and `"DECLINED"`; `key` maps `"1"`, `"2"` and `"3"` to `["discordant", "nemotron-off", "q1"]`, `["discordant", "haiku-1", "q1"]` and `["stratified", "sonnet", "q4"]` | `{"1": "incorrect", "2": "declined", "3": "correct"}`, also with a UTF-8 byte-order mark at the start of the file. Each of these raises `ValueError` naming item 2: its label empty, its label `"maybe"`, its row left out, its row twice. A further row for item 4 raises `ValueError` naming item 4 |
| T11.16 | `blind_summary(key, owner, grader)` (SPEC 11.3) on six items, each given as its number: (part, run, id), the grader's label, the owner's label. 1: (`discordant`, `nemotron-off`, `q1`), `correct`, `correct`; 2: (`discordant`, `haiku-1`, `q1`), `incorrect`, `correct`; 3: (`stratified`, `nemotron-off`, `q2`), `incorrect`, `incorrect`; 4: (`stratified`, `haiku-1`, `q3`), `correct`, `correct`; 5: (`stratified`, `sonnet`, `q4`), `declined`, `declined`; 6: (`stratified`, `sonnet`, `q5`), `correct`, `incorrect` | exactly the keys `runs`, `pooled` and `disagreements`. `runs` has the keys `nemotron-off`, `haiku-1` and `sonnet`, in that order, and each of them, like `pooled`, exactly `discordant`, `stratified` and `all`. Every cell has exactly `value`, `ci95`, `agree`, `n` and `kappa`, with `value` equal to `agree / n` and `ci95` to `list(wilson(agree, n))`. (agree, n, kappa) of the cells discordant, stratified and all: `nemotron-off` (1, 1, `None`), (1, 1, `None`), (2, 2, 1); `haiku-1` (0, 1, 0), (1, 1, `None`), (1, 2, 0); `sonnet` `None` (no cell), (1, 2, 1/3 = 0.3333333333333333), (1, 2, 1/3); `pooled` (1, 2, 0), (3, 4, 7/11 = 0.6363636363636364), (4, 6, 5/11 = 0.45454545454545453); kappa within 1e-15. A kappa of `None` is that of a cell where p_e = 1, written `null` (SPEC 11.2). With item 3's two labels both `correct`, `nemotron-off`'s cells are (1, 1, `None`), (1, 1, `None`) and (2, 2, `None`): both give `correct` to both its items, so p_e = 1 in its `all` cell too. `disagreements` is `[{"item": 2, "part": "discordant", "run": "haiku-1", "id": "q1", "grader": "incorrect", "owner": "correct"}, {"item": 6, "part": "stratified", "run": "sonnet", "id": "q5", "grader": "correct", "owner": "incorrect"}]`. With `grader` lacking `("sonnet", "q5")`, or giving it `ungraded`, it raises `ValueError` naming item 6 |
| T11.17 | `filings.blind.main(["packet"])`, and `filings.grade.main(["--repeat", "--budget-usd", "1"], client=<the fake of T11.3>, now=…, sleep=…, rand=…)`, each from a copy of the repository of T11.14 as its first call leaves it (`monkeypatch.chdir`), with one change at a time: `results/answers/single/haiku-1.jsonl` taken out; `results/grades/grader.jsonl` without its two rows of `haiku-1`; `haiku-1.jsonl` with six more rows, each `error`, for six other ids; that last copy with `results/answers/single/haiku-1-repeat.jsonl`, an `answered` row for each of the two questions, and a grade in `grader.jsonl` for each of them; fifth, `results/grades/grader.jsonl` taken out of the repository as T11.14's first call leaves it; sixth, the fourth copy without the grade of the repeat's second question in `grader.jsonl`; seventh, the fourth copy with six more rows in `haiku-1-repeat.jsonl`, each `error`, for the six ids of the third; and eighth, the third copy with `results/grades/grader.jsonl` without its two rows of `haiku-1`, as in the second | in the first three, both commands raise `RuntimeError`, since `haiku-1` is not final (SPEC 11.3), naming in turn `results/answers/single/haiku-1.jsonl`, `haiku-1` (its `answered` rows without a grade), and `haiku-1` and `haiku-1-repeat`, with the words `not graded in full yet` (6 rows `error`, more than 5, and no repeat yet); in the fifth, both raise `RuntimeError`, not `FileNotFoundError`, naming `results/grades/grader.jsonl`, since without it no main run is final (SPEC 11.3). In the sixth, the repeat is graded in part, so it does not stand in (SPEC 13) and `haiku-1`, which failed, is still the run in use: both raise `RuntimeError` naming `haiku-1` and `haiku-1-repeat`, with the words `not graded in full yet`, as in the third. In the seventh, the repeat is graded in full and stands in, but has 6 rows `error` of its own: both raise `RuntimeError` naming `haiku-1` and `haiku-1-repeat`, with the words `failed too` (SPEC 11.3, 13). In the eighth, `haiku-1` has two reasons at once, `answered` rows without a grade and 6 rows `error`: each command raises the `RuntimeError` that it raises in the second, with the same message, which does not name `haiku-1-repeat` and does not have the words `not graded in full yet`, since, of its two reasons, the one that SPEC 11.3 lists first is given. In these seven, the fake's `create` is never called, and no file under `private/` or `results/grades/` is written or changed. In the fourth, the repeat stands in for `haiku-1` and both main runs are final, so neither command raises `RuntimeError`: the draw is reached, and each raises the `ValueError` of a stratified pool of fewer than 2 ids (SPEC 11.3, step 2), as each does in the repository as T11.14's first call leaves it |

T11.6 table (rows: grader; columns: the other labels; order: correct, incorrect, declined): `[[40, 4, 1], [3, 9, 0], [0, 1, 2]]`.

T11.3, grading through a fake batch client. Its objects are `types.SimpleNamespace` with the SDK's attribute names:

- `messages.batches.create(requests=…)` records the requests and returns an object with an `id`;
- `messages.batches.retrieve(id)` returns `processing_status` `"in_progress"` once, then `"ended"`;
- `messages.batches.results(id)` yields entries with `custom_id` and `result`. A `result.type` of `"succeeded"` comes with `result.message`, which has `model`, `stop_reason`, `content` (one block of type `"text"`) and `usage` (`input_tokens`, `output_tokens`, `cache_read_input_tokens` 0, `cache_creation_input_tokens` 0).

Seven requests, each with the key `(setting, run, x)` for its letter x and the `params` `grader_request("Grader prompt x.")`: a, b and c of `single/nemotron-off` and d, e and f of `single/haiku-1`, in group 1, and g of `shared/haiku`, in group 2 (SPEC 11.1, step 2). Every `succeeded` result has usage input 1,000 and output 100. Group 1 goes in one batch of six, then the retry batch; g goes in group 2's batch:

| Request | First result | Retry | Expected |
|---|---|---|---|
| a | succeeded, a valid grade | none | graded, 1 attempt |
| b | `stop_reason` `refusal` | a valid grade | graded, 2 attempts |
| c | text that fails the schema | text that fails the schema | `ungraded`, 2 attempts |
| d | `stop_reason` `max_tokens` | a valid grade | graded, 2 attempts |
| e | `errored` | `expired` | `ungraded` |
| f | `model` `claude-sonnet-5-5` | a valid grade | graded, 2 attempts |
| g | succeeded, a valid grade | none | graded, 1 attempt |

Also: the retry batch holds exactly b to f, each with the same `params` as before; every `params` equals `grader_request` of its prompt (T11.1); the injected sleep is called with 60 between two polls; before each batch is created, the ledger has a reservation for each of its requests, under `<custom_id>#1` in a first batch and `<custom_id>#2` in the retry batch, of exactly `request_bound_usd("claude-opus-5-5", len(json.dumps(params).encode("utf-8")), 4096, batch=True)` (SPEC 15, tolerance 1e-12): each `params` here is 432 bytes, so each reservation is 0.042024, (432 + 100) × $2 + 4,096 × $10 per million; each attempt is settled once from its result, at 0.003 (1,000 × $2 + 100 × $10 per million, the batch price of `claude-opus-5-5`) for every `succeeded` result, f's first included although its `model` is `claude-sonnet-5-5` (SPEC 12.6), and at 0 for `errored` and `expired`; the first batch of group 2 is created only after the retry batch of group 1 has ended.

**A result missing, or of an unknown type** (SPEC 11.1, step 3). The same fake, on three requests of `single/nemotron-off`, h, i and j, each with the `params` `grader_request("Grader prompt x.")` for its letter x. The first batch's results have no entry for h, an entry whose `result.type` is `"unknown"` for i, and for j a `succeeded` result with a valid grade whose usage also has `cache_creation_input_tokens` 1,000 (and, like every usage of this fake, no `cache_creation`). Every result of the retry batch is `succeeded` with a valid grade. Expected: h and i are graded after 2 attempts, each with the failure `errored` from its first, which is settled at 0; for each of them a WARNING record of `filings.grade` says exactly `batch <id> gave no result for <custom_id>; taken as errored`, with the first batch's id; the retry batch holds exactly h and i. j is graded after 1 attempt and settled at 0.0055, which is 1,000 × $2 + 100 × $10 + 1,000 × $2.50 per million, the batch price, with its cache writes at the 5-minute price (SPEC 12.6; tolerance 1e-12).

T11.7, the blind sample of SPEC 11.3. **Fixture:** ids `q000` … `q149`; the question type of `qN` is `domain-relevant` for N < 50, `metrics-generated` for 50 ≤ N < 100 and `novel-generated` above. `grades[run][id] = (question_type, label)` for the five runs: `nemotron-off` is `correct` when N % 3 == 0 and `incorrect` otherwise; `haiku-1` is `correct` when N % 2 == 0 and `incorrect` otherwise; `nemotron-on`, `haiku-2` and `sonnet` are `correct` everywhere.

- D has 75 ids, and `draw_sample(grades)` returns 60 tuples (part, run, id).
- The 30 discordant items are, in order, `("discordant", "nemotron-off", id)` then `("discordant", "haiku-1", id)` for the ids `q020`, `q112`, `q052`, `q141`, `q135`, `q128`, `q122`, `q040`, `q064`, `q015`, `q014`, `q118`, `q134`, `q110`, `q039`.
- The stratified ids of `nemotron-off` are `q041`, `q029`, `q098`, `q072`, `q102`, `q149`; of `nemotron-on` `q042`, `q027`, `q086`, `q077`, `q108`, `q138`; of `haiku-1` `q025`, `q008`, `q060`, `q080`, `q138`, `q114`; of `haiku-2` `q034`, `q044`, `q098`, `q095`, `q136`, `q148`; of `sonnet` `q026`, `q003`, `q057`, `q056`, `q129`, `q114`, each two per type in type order.
- No (run, id) appears twice.
- **Few discordant ids.** With `haiku-1` given the labels of `nemotron-off` except at `q001`, `q002`, `q050` and `q149`, where they are swapped: D is those 4 ids, drawn in the order `q001`, `q002`, `q149`, `q050`, and the sample has 38 items.
- **A dropped run.** With `sonnet` taken out of `grades`, `draw_sample` returns the first 54 tuples of the full draw and no more.
- **Too few labelled ids.** With every `novel-generated` id of `sonnet` but `q149` labelled `ungraded`, its pool of that type has 1 id, and `draw_sample` raises `ValueError`, naming `sonnet` and `novel-generated` (SPEC 11.3, step 2).
- **Packet.** For the 60-item draw, `random.Random(20261217).shuffle(list(range(60)))` begins `13, 42, 10, 40, 22`, so packet item 1 is drawn item 13 (0-based), `("discordant", "haiku-1", "q122")`. `write_packet(sample, answers, out_dir)` gets synthetic texts: for each drawn (part, run, id), `answers[(run, id)]` is `{"question": f"Question {id}?", "answer": f"Reference {id}", "justification": f"Note {id}", "visible_answer": f"Answer {id}-{r}"}`, where r is the run's position in `nemotron-off`, `nemotron-on`, `haiku-1`, `haiku-2`, `sonnet` (0 to 4). Then:
  - the first line of `packet.csv` is exactly the header of SPEC 11.3, and `csv.reader` reads 61 rows from it; the second is `["1", "Question q122?", "Reference q122", "Note q122", "Answer q122-2", "", ""]`;
  - `key.json` has exactly the keys `"1"` to `"60"`. `key["1"]` is `["discordant", "haiku-1", "q122"]`, and for every k, `key[str(k)]` is the drawn item at position `order[k - 1]`, as a list, and row k + 1 of `packet.csv` holds k and the four texts of that item's `answers` entry;
  - no row of `packet.csv` contains a run name, `discordant`, `stratified`, `correct` or `incorrect`.

**T11.5 (a) (data).** The selection pattern of SPEC 11.2 picks exactly these 52 ids, in file order (`financebench_id_` + the number):

03029, 04672, 02987, 07966, 04735, 07507, 03856, 01319, 10420, 06655, 08135, 08286, 03882, 03069, 05718, 04254, 02608, 04417, 04660, 03838, 07661, 10285, 03473, 09724, 06272, 10130, 02981, 04209, 05915, 04103, 03471, 04854, 10136, 10499, 04412, 03031, 03718, 04171, 03849, 04700, 04458, 03282, 04302, 03531, 04080, 04980, 03620, 04481, 00283, 06247, 04784, 06741.

By question type that is 50 metrics-generated, 1 domain-relevant (`01319`) and 1 novel-generated (`00283`). By form it is 51 from 10-Ks and 1 from a 10-Q.

The values in (b), (d) and (e) are synthetic: made up in the shapes the reference answers take, and not copied from FinanceBench.

**T11.5 (b).** `parse_gold`:

| Answer | Value | d | Percent | Negative |
|---|---|---|---|---|
| `"$2468.00"` | 2468.00 | 2 | no | no |
| `"-0.04"` | −0.04 | 2 | no | yes |
| `"58.3%"` | 58.3 | 1 | yes | no |
| `"0"` | 0 | 0 | no | no |
| `"1,234"` | 1234 | 0 | no | no |
| `"(4.6)"` | −4.6 | 1 | no | yes |
| `"Yes"` | `None` | | | |

**T11.5 (c).** `question_scale`:

| Question contains | Scale |
|---|---|
| "(in USD millions)" | 10^6 |
| "in USD billions" | 10^9 |
| "in USD million" | 10^6 |
| "in usd thousands" | 10^3 |
| no such phrase | 1 |

**T11.5 (d).** The candidate number read from F: its `value`, a float equal (`==`) to the number shown; `percent`, `True` where the table says "percent", else `False`; and `scale_word`, `True` where it says "scale word", else `False` (SPEC 23.1):

| F | Candidate |
|---|---|
| `"$2,468 million"` | 2468 × 10^6, scale word |
| `"In FY2022, the ratio was 31.42."` | 31.42 |
| `"Q4 2022: 7.5%"` | 7.5, percent |
| `"9X's capex was $2,468M"` | none (`unparsed`) |
| `"(4.6)"` | −4.6 |
| `"-$582 million"` | −582 × 10^6, scale word |
| `"$6.2bn"` | 6.2 × 10^9, scale word |
| `"7.5 %"` | 7.5, percent |
| `"2022"` | none (`unparsed`) |
| `"$2022"` | 2022 |
| `"1,900"` | 1900 |
| `"**$3,141 million**"` | 3141 × 10^6, scale word |
| `"a decrease of 0.04"` | 0.04 |
| `"$-582"` | −582 |
| `"31,415"` | 31415 |
| `"3,14"` | none (`unparsed`) |
| `"5% million"` | 5, percent: the suffix `%` takes no scale word |
| `"5bn million"` | 5 × 10^9, scale word: the suffix `bn` is the scale, and the next word is not read |
| `"(2022)"` | none (`unparsed`): a bare year, since parentheses alone do not stop one |
| `"(2,022)"` | −2022 |
| `"(2022) million"` | −2022 × 10^6, scale word |
| `"($2022)"` | −2022 |
| `"$(2022)"` | none (`unparsed`): not a number, since the pattern puts `(` before `$` |

**T11.5 (e).** `check` labels. G and the tolerance are shown for reference.

| Gold | Question scale | F | G | Tolerance | Label |
|---|---|---|---|---|---|
| `$2468.00` | 10^6 | `$2,468 million` | 2.468e9 | 2.468e7 | correct |
| `$2468.00` | 10^6 | `2468` | 2.468e9 | 2.468e7 | correct |
| `$2468.00` | 10^6 | `$2.47 billion` | 2.468e9 | 2.468e7 | correct |
| `$2468.00` | 10^6 | `$2,500 million` | 2.468e9 | 2.468e7 | incorrect |
| `58.3%` | 1 | `58.3%` | 58.3 | 0.583 | correct |
| `58.3%` | 1 | `0.583` | 58.3 | 0.583 | correct |
| `58.3%` | 1 | `57%` | 58.3 | 0.583 | incorrect |
| `58.3%` | 1 | `58%` | 58.3 | 0.583 | correct |
| `-0.04` | 1 | `-0.04` | −0.04 | 0.005 | correct |
| `-0.04` | 1 | `0.04` | −0.04 | 0.005 | incorrect |
| `0` | 1 | `0.4` | 0 | 0.5 | correct |
| `0` | 1 | `0.6` | 0 | 0.5 | incorrect |
| `$6.20` | 10^9 | `$6,200 million` | 6.2e9 | 6.2e7 | correct |
| `43.21` | 10^6 | `$43.2 million` | 4.321e7 | 4.321e5 | correct |
| `$31415.00` | 10^6 | `31,415` | 3.1415e10 | 3.1415e8 | correct |
| `31.42` | 1 | `31.2` | 31.42 | 0.3142 | correct |
| `31.42` | 1 | `30.9` | 31.42 | 0.3142 | incorrect |
| `31.42` | 1 | `cannot be determined from the passages` | | | declined |
| `31.42` | 1 | `None` (no final line) | | | unparsed |
| `31.42` | 1 | `N/A` | | | unparsed |

## 12. Metrics (SPEC 12)

| # | Check | Pass |
|---|---|---|
| T12.1 | `page_recall`. Gold `[("D", 5), ("D", 9)]`, retrieved `[("D", 3), ("D", 5), ("D", 5), ("D", 7), ("D", 9)]`. Also gold `[("D", 5), ("D", 5)]` with retrieved `[("D", 5)]`, and gold `[("D", 5)]` with retrieved `[("E", 5)]` | first case: k = 1 → 0.0, k = 3 → 0.5, k = 5 → 1.0; second, k = 1 → 1.0; third, k = 1 → 0.0 |
| T12.2 | `reciprocal_rank` | first gold page at rank 2 → 0.5; first at rank 11 → 0.0; the mean of 1, 0.5 and 0 is 0.5 |
| T12.3 | `citation_correct` with passages `[("D", 3), ("D", 5)]` | gold `[("D", 5)]`: cited `[2]` → true, `[1]` → false, `[]` → false; gold `[("E", 5)]`, cited `[2]` → false |
| T12.4 | `nearest_rank(values, 50)` and `nearest_rank(values, 90)`: `p` is a percent | `[5, 1, 4, 2, 3, 10, 9, 8, 7, 6]`: p50 = 5, p90 = 9; the numbers 1 … 150: p50 = 75, p90 = 135 |
| T12.5 | costs (tolerance 1e-12) | see below |
| T12.6 | `accuracy(["correct", "incorrect", "declined", "error", "ungraded", "correct"])` | 2/6 = 0.3333333333333333 |

T12.5, costs:

| Call | Result |
|---|---|
| `claude_request_usd("claude-haiku-5-5", 5000, 1200)` | 0.0011 |
| `claude_request_usd("claude-haiku-5-5", 100000, 1000)` | 0.0105 (lower rate card) |
| `claude_request_usd("claude-haiku-5-5", 100001, 1000)` | 0.0525005 (higher rate card) |
| `claude_request_usd("claude-haiku-5-5", 150000, 1000)` | 0.0775 |
| `claude_request_usd("claude-sonnet-5-5", 5000, 2000)` | 0.03 |
| `claude_request_usd("claude-opus-5-5", 1500, 1000)` | 0.026 |
| `claude_request_usd("claude-sonnet-5-5", 1000, 500, cache_write_5m=2000, cache_read=10000)` | 0.013 |
| `claude_request_usd("claude-haiku-5-5", 1000, 500, cache_read=10000)` | 0.00045 |
| `claude_request_usd("claude-opus-5-5", 1000, 500, cache_write_1h=1000, cache_read=10000)` | 0.024 |
| `claude_request_usd("claude-haiku-5-5", 95000, 100, cache_read=6000)` | 0.04805 (higher rate card: the prompt is 101,000 tokens with the cache reads) |
| `claude_request_usd("claude-opus-5-5", 1500, 3000, batch=True)` | 0.033 |
| `per_1000(costs)`, `costs` the `claude_request_usd` of the Haiku requests (5000, 1200), (6000, 800), (4000, 2000) | 7/6 = 1.1666666666666667; the batch line, `0.5 * per_1000(costs)`, is 0.5833333333333334, which is also `per_1000` of the same requests priced with `batch=True` |
| `gpu_per_1000(1800, 150)` | 2.6826666666666665 |
| `gpu_per_1000(2700, 150)` | 4.024 |

## 13. Statistics (SPEC 13)

T13.1, `wilson` (tolerance 1e-12):

| k / n | Interval |
|---|---|
| 120 / 150 | [0.7288586692020037, 0.8561591841771504] |
| 0 / 150 | [0.0, 0.0249702443680766] |
| 150 / 150 | [0.9750297556319235, 1.0] |
| 75 / 150 | [0.42099012028854144, 0.5790098797114586] |
| 9 / 14 | [0.38764423103907397, 0.8365526824644587] |

T13.2, `mcnemar_exact` (exact):

| b, c | p |
|---|---|
| 10, 3 | 189/2048 = 0.09228515625 |
| 0, 0 | 1.0 |
| 5, 5 | 1.0 |
| 0, 6 | 1/32 = 0.03125 |
| 1, 9 | 11/512 = 0.021484375 |
| 15, 10 | 1779879/4194304 = 0.42435622215270996 |

T13.4, `verdict(bootstrap, tango)`, each an interval (L, U) in points:

| Bootstrap L, U | Tango L, U | Verdict |
|---|---|---|
| −3.3333333333333335, 10.0 | −3.38288931602496, 10.24695957241197 | passes (the data of T13.3 and T13.8) |
| −3.3, 10.0 | −3.3, 10.0 | passes |
| −12.0, −10.5 | −12.0, −10.5 | inferior |
| −10.0, 5.0 | −10.0, 5.0 | inconclusive (L is not above −10) |
| −15.0, −10.0 | −15.0, −10.0 | inconclusive (U is not below −10) |
| −9.99, 0.0 | −9.99, 0.0 | passes |
| −9.0, 5.0 | −10.0, 5.0 | inconclusive (Tango's L is not above −10) |
| −10.0, 5.0 | −9.0, 5.0 | inconclusive (the bootstrap's L is not above −10) |
| −15.0, −10.5 | −15.0, −10.0 | inconclusive (Tango's U is not below −10) |
| −15.0, −10.0 | −15.0, −10.5 | inconclusive (the bootstrap's U is not below −10) |

T13.8, `tango_interval(n10, n01, n=150)` in points (tolerance 1e-9):

| n10, n01 | Interval |
|---|---|
| 15, 10 | [−3.38288931602496, 10.24695957241197] |
| 20, 35 | [−19.59821995844900, −0.31683259632268] |
| 0, 0 | [−2.49702443680766, 2.49702443680766], which is ±100 z² / (150 + z²) |
| 10, 25 | [−17.89476096600437, −2.38257129762680] |

At each bound the score Z equals z (lower) or −z (upper) within 1e-9.

T13.9, `final_verdict`, with the verdicts of the intervals as given, and each check's (d, L, U) in points, from T13.11 (`none`: the check has no items):

| Primary | Favouring Nemotron | Failed rows (`nemotron-off`, `haiku-1`) | Agreement (d, L, U): checker; blind | Blind labels | Result |
|---|---|---|---|---|---|
| passes | passes | 5, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−9.52380952380952, −31.5748727914623, 12.9593065633277) | yes | `FinalVerdict("passes", False, ())` |
| passes | passes | 6, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−9.52380952380952, −31.5748727914623, 12.9593065633277) | yes | `FinalVerdict("no verdict", False, ())` |
| passes | passes | 0, 6 | (−12.156862745098039, −26.0326455663488, 1.63587059816530); none | no | `FinalVerdict("no verdict", False, ())`: nothing is disclosed with no verdict |
| passes | passes | 0, 0 | (−12.156862745098039, −26.0326455663488, 1.63587059816530); none | no | `FinalVerdict("passes", True, ("numeric_checker",))`: \|d\| is more than 10 points, but the interval includes 0 |
| passes | passes | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−28.5714285714286, −50.2217968009376, −4.46477505665562) | yes | `FinalVerdict("inconclusive (grader)", False, ())` |
| passes | passes | 0, 0 | (−12.156862745098039, −26.0326455663488, 1.63587059816530); (−28.5714285714286, −50.2217968009376, −4.46477505665562) | yes | `FinalVerdict("inconclusive (grader)", False, ("numeric_checker",))` |
| passes | passes | 0, 0 | (28.5714285714286, 4.46477505665562, 50.2217968009376); none | no | `FinalVerdict("inconclusive (grader)", False, ())`: never provisional |
| passes | passes | 0, 0 | (−15.0, −30.0, 0.0); (15.0, 0.0, 30.0) | yes | `FinalVerdict("passes", False, ("numeric_checker", "blind"))`: an interval that ends at 0 includes it |
| inferior | inferior | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); none | no | `FinalVerdict("inferior", True, ())` |
| inferior | inconclusive | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); none | no | `FinalVerdict("inconclusive", True, ())` |
| inferior | inconclusive | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−9.52380952380952, −31.5748727914623, 12.9593065633277) | yes | `FinalVerdict("inconclusive", False, ())` |
| inferior | passes | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−9.52380952380952, −31.5748727914623, 12.9593065633277) | yes | `FinalVerdict("inconclusive", False, ())` |
| inconclusive | passes | 0, 0 | (−8.03921568627451, −19.5135024757651, 2.03891061881234); (−9.52380952380952, −31.5748727914623, 12.9593065633277) | yes | `FinalVerdict("inconclusive", False, ())`: only the primary verdict can give passes |
| passes | passes | 6, 0 | (28.5714285714286, 4.46477505665562, 50.2217968009376); none | no | `FinalVerdict("no verdict", False, ())`: this rule comes first |

T13.11, `agreement_difference(k_a, n_a, k_b, n_b)`, the grader rule of SPEC 13 (tolerance 1e-9):

| k_a / n_a, k_b / n_b | d | L | U | The interval |
|---|---|---|---|---|
| 45 / 50, 50 / 51 | −8.03921568627451 | −19.5135024757651 | 2.03891061881234 | includes 0 |
| 40 / 50, 47 / 51 | −12.156862745098039 | −26.0326455663488 | 1.63587059816530 | includes 0, though \|d\| is more than 10 |
| 14 / 21, 20 / 21 | −28.5714285714286 | −50.2217968009376 | −4.46477505665562 | excludes 0 |
| 20 / 21, 14 / 21 | 28.5714285714286 | 4.46477505665562 | 50.2217968009376 | excludes 0 |
| 17 / 21, 19 / 21 | −9.52380952380952 | −31.5748727914623 | 12.9593065633277 | includes 0 |

d is 100 (k_a / n_a − k_b / n_b): the first two are the differences of 90 % and 98.0392… %, and of 80 % and 92.1568… %.

| # | Check | Pass |
|---|---|---|
| T13.3 | `paired_bootstrap(a, b, B=20000, seed=20261215)` with a = 115 ones then 35 zeros as `[1]*100 + [1]*15 + [0]*10 + [0]*25`, and b = `[1]*100 + [0]*15 + [1]*10 + [0]*25` (d = 3.33 points) | (−3.3333333333333335, 10.0) points, tolerance 1e-12; the first row of `rng.integers(0, 150, size=(20000, 150))` begins `52, 51, 77, 15, 128`; with `b = a` the result is (0.0, 0.0) |
| T13.5 | `impute` in the main comparison | primary: `nemotron-off` rows `error`, `no_answer`, `not_run`, `ungraded` → 0; `haiku-1` rows `error`, `not_run`, `ungraded`, `refused`, `no_answer` → 1. Rule `"favour_nemotron"`: those `nemotron-off` rows → 1 and those `haiku-1` rows → 0. Rule `"refusals_count"`: as primary, except that `haiku-1` `refused` and `no_answer` rows → 0. Graded rows → 1 if `correct`, else 0, under every rule. The counts are a dict from each kind of imputed row to its number, with only the kinds that occur: the kind is the row's status, or `"ungraded"` for an `answered` row labelled `ungraded`; graded rows are not counted, so three graded rows give `{}`. `impute([("answered", "ungraded")], "b")` gives `([1], {"ungraded": 1})`. Example: side `"a"` rows (`answered`, `correct`), (`answered`, `incorrect`), (`error`, None), (`no_answer`, None) give `[1, 0, 0, 0]` (primary) and `[1, 0, 1, 1]` (favour_nemotron), with the counts `{"error": 1, "no_answer": 1}`; side `"b"` rows (`answered`, `correct`), (`refused`, None), (`not_run`, None), (`answered`, `declined`) give `[1, 1, 1, 0]`, `[1, 0, 0, 0]` and `[1, 0, 1, 0]` (refusals_count), with the counts `{"refused": 1, "not_run": 1}` under every rule. `impute([("refused", None)], "a", rule)` raises `ValueError` under each of the three rules: `nemotron-off` rows are never `refused`, so the table has no rule for one (SPEC 13) |
| T13.6 | `flips([True, True, False, False], [True, False, True, False])` | 2 |
| T13.7 | `failed_run` on 150 rows (SPEC 13) | 5 rows that are `error`, `not_run` or `ungraded` → false; 6 → true; 5 of them plus one `refused` and one `no_answer` → false |
| T13.10 | `checker_labels(grader, checker)` with grader labels `{q1: correct, q2: incorrect, q3: correct, q4: declined}` and checker labels `{q1: incorrect, q2: unparsed, q3: correct}` | `{q1: incorrect, q2: incorrect, q3: correct, q4: declined}` |
| T13.12 | `points` of `filings.summary` (SPEC 13, Wording; 23.1) | −0.04, −0.0 and 0.04 each give `"0.0"`, never `"-0.0"`; −0.06 gives `"-0.1"`; −3.38288931602496 gives `"-3.4"`; 10.24695957241197 gives `"10.2"` |
| T13.13 | `verdict_text` of `filings.summary` (SPEC 13, Wording; 23.1) with the arguments of each case below, and `n`, `margin` and `max_failed` left at 150, 10.0 and 5 | exactly the text of the case |

T13.13, the cases. Each interval argument is a (bootstrap, Tango) pair of (L, U) in points:

- P = ((−3.3333333333333335, 10.0), (−3.38288931602496, 10.24695957241197)), T13.4's first row, which passes;
- I = ((−32.666666666666664, −15.333333333333334), (−32.71965434237537, −15.35281805379686)), J = ((−27.333333333333332, −11.333333333333334), (−27.76168740115337, −11.13632035639141)) and K = ((−22.666666666666668, −7.333333333333333), (−22.70280605089480, −6.98053345128975)): T17.6's pairings of the numeric checker under the primary imputation, of the primary imputation and of the one favouring Nemotron. I and J are `inferior`, K `inconclusive`;
- M = ((−12.0, −0.04), (−12.3, 0.04)), `inconclusive`, whose upper bounds are written `0.0` (T13.12).

Each check is (d, L, U) in points: C1 to C5 are the five rows of T13.11, in its order; C6 = (−15.0, −30.0, 0.0) and C7 = (15.0, 0.0, 30.0), whose intervals end at 0 and so include it (T13.9); C8 = (−15.0, −38.02896402439600, 9.39194868226772), T17.6's numeric check. `agreement` is (checker, blind), `None` for a check with no items. The bounds and d are written by `points`, with the ASCII `-`; the `−10` of the wording is U+2212, and the apostrophes are U+0027. `inconclusive (grader)` and `no verdict` are never provisional (SPEC 13), so they have no case with the prefix. Cases 15 and 16 give `repeats` the repeat in use, and `no verdict` adds no ending for it. Case 10 is T17.6's text, and case 14 its second copy's.

| Case | `final` | `primary_verdict`, `primary`, `favouring_nemotron` | `agreement` | `failed` | `repeats` | Text |
|---|---|---|---|---|---|---|
| 1 | `FinalVerdict("passes", False, ())` | `"passes"`, P, P | (C1, C5) | `()` | `()` | `Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), [-3.4, 10.2] points (Tango).` |
| 2 | `FinalVerdict("passes", True, ())` | `"passes"`, P, P | (C1, None) | `()` | `()` | `Provisional: grader not validated on non-numeric questions. Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), [-3.4, 10.2] points (Tango).` |
| 3 | `FinalVerdict("passes", False, ())` | `"passes"`, P, P | (C1, C5) | `()` | `("nemotron-off-repeat", "haiku-1-repeat")` | `Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), [-3.4, 10.2] points (Tango) (from the repeat run nemotron-off-repeat) (from the repeat run haiku-1-repeat).` |
| 4 | `FinalVerdict("passes", False, ("numeric_checker", "blind"))` | `"passes"`, P, P | (C6, C7) | `()` | `()` | `Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of the difference: [-3.3, 10.0] points (bootstrap), [-3.4, 10.2] points (Tango). The grader's agreement with the numeric checker differs by -15.0 points between the two configurations; its 95 % interval, [-30.0, 0.0] points, includes 0. The grader's agreement with the owner's labels differs by 15.0 points between the two configurations; its 95 % interval, [0.0, 30.0] points, includes 0.` |
| 5 | `FinalVerdict("inferior", False, ())` | `"inferior"`, I, J | (C1, C5) | `()` | `()` | `Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by more than the margin, also when every missing answer counts in Nemotron's favour. 95 % intervals of the difference: [-32.7, -15.3] points (bootstrap), [-32.7, -15.4] points (Tango); with missing answers in Nemotron's favour, [-27.3, -11.3] and [-27.8, -11.1] points.` |
| 6 | `FinalVerdict("inferior", True, ())` | `"inferior"`, I, J | (C1, None) | `()` | `("haiku-1-repeat",)` | `Provisional: grader not validated on non-numeric questions. Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by more than the margin, also when every missing answer counts in Nemotron's favour. 95 % intervals of the difference: [-32.7, -15.3] points (bootstrap), [-32.7, -15.4] points (Tango); with missing answers in Nemotron's favour, [-27.3, -11.3] and [-27.8, -11.1] points (from the repeat run haiku-1-repeat).` |
| 7 | `FinalVerdict("inconclusive", False, ())` | `"inconclusive"`, M, P | (C1, C5) | `()` | `()` | `Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference, [-12.0, 0.0] points (bootstrap) and [-12.3, 0.0] points (Tango), do not both lie above −10 or both below it.` |
| 8 | `FinalVerdict("inconclusive", True, ("numeric_checker",))` | `"inconclusive"`, M, P | (C2, None) | `()` | `("nemotron-off-repeat",)` | `Provisional: grader not validated on non-numeric questions. Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference, [-12.0, 0.0] points (bootstrap) and [-12.3, 0.0] points (Tango), do not both lie above −10 or both below it (from the repeat run nemotron-off-repeat). The grader's agreement with the numeric checker differs by -12.2 points between the two configurations; its 95 % interval, [-26.0, 1.6] points, includes 0.` |
| 9 | `FinalVerdict("inconclusive", False, ())` | `"inferior"`, J, K | (C1, C5) | `()` | `()` | `Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference lie below −10 when missing answers count against Nemotron ([-27.3, -11.3] and [-27.8, -11.1] points), but not when they count in its favour ([-22.7, -7.3] and [-22.7, -7.0] points).` |
| 10 | `FinalVerdict("inconclusive", True, ("numeric_checker",))` | `"inferior"`, J, K | (C8, None) | `()` | `("haiku-1-repeat",)` | `Provisional: grader not validated on non-numeric questions. Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference lie below −10 when missing answers count against Nemotron ([-27.3, -11.3] and [-27.8, -11.1] points), but not when they count in its favour ([-22.7, -7.3] and [-22.7, -7.0] points) (from the repeat run haiku-1-repeat). The grader's agreement with the numeric checker differs by -15.0 points between the two configurations; its 95 % interval, [-38.0, 9.4] points, includes 0.` |
| 11 | `FinalVerdict("inconclusive (grader)", False, ())` | `"passes"`, P, P | (C1, C3) | `()` | `()` | `Inconclusive (grader): the grader's agreement with the owner's labels differs by -28.6 points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens); its 95 % interval, [-50.2, -4.5] points, excludes 0.` |
| 12 | `FinalVerdict("inconclusive (grader)", False, ())` | `"passes"`, P, P | (C4, C3) | `()` | `()` | `Inconclusive (grader): the grader's agreement with the numeric checker differs by 28.6 points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens); its 95 % interval, [4.5, 50.2] points, excludes 0.` |
| 13 | `FinalVerdict("inconclusive (grader)", False, ("numeric_checker",))` | `"passes"`, P, P | (C2, C3) | `()` | `("haiku-1-repeat",)` | `Inconclusive (grader): the grader's agreement with the owner's labels differs by -28.6 points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens); its 95 % interval, [-50.2, -4.5] points, excludes 0 (from the repeat run haiku-1-repeat). The grader's agreement with the numeric checker differs by -12.2 points between the two configurations; its 95 % interval, [-26.0, 1.6] points, includes 0.` |
| 14 | `FinalVerdict("no verdict", False, ())` | `"passes"`, P, P | (C3, None) | `(("haiku-1", 6, False),)` | `()` | `No verdict: haiku-1 has 6 rows that are errors, not run or ungraded, more than the 5 allowed.` |
| 15 | `FinalVerdict("no verdict", False, ())` | `"passes"`, P, P | (C1, None) | `(("nemotron-off", 9, True),)` | `("nemotron-off-repeat",)` | `No verdict: nemotron-off has 9 rows that are errors, not run or ungraded, more than the 5 allowed, and so does its repeat.` |
| 16 | `FinalVerdict("no verdict", False, ())` | `"passes"`, P, P | (C1, C5) | `(("nemotron-off", 6, False), ("haiku-1", 7, True))` | `("haiku-1-repeat",)` | `No verdict: nemotron-off has 6 rows that are errors, not run or ungraded, more than the 5 allowed; haiku-1 has 7 rows that are errors, not run or ungraded, more than the 5 allowed, and so does its repeat.` |

## 14. Freeze (SPEC 14)

| # | Check | Pass |
|---|---|---|
| T14.1 | `load_test_questions` with no `config/freeze.json` (in a temporary copy) | raises `FreezeError` with rule `"1"` |
| T14.2 | in a temporary git repository with a freeze commit F whose `mac_files` (SPEC 14) hash the ten files: each of the ten changed by one byte in the working tree, one at a time. Then, with the gate passing, the dataset changed by one byte | the gate raises `FreezeError` with rule 2, naming the file, for each of the ten; then `load_test_questions` raises `FreezeError` with rule `dataset`, naming the dataset, before it returns any question |
| T14.3 | in a temporary git repository with a freeze commit F that tracks `filings/x.py`, `prompts/answer.txt`, `config/eval.toml`, `scripts/db.sh`, `uv.lock` and `pyproject.toml` (and the other files of `mac_files`): for each of the four frozen folders (`filings/`, `prompts/`, `config/`, `scripts/`), an unstaged change to its tracked file, the same change staged, and a new untracked file in the folder; for `uv.lock` and `pyproject.toml`, which are files, an unstaged change and a staged change. One case at a time, each on a clean copy | each raises `FreezeError` naming the changed path: with rule 2 for a change to a file that `mac_files` lists (`prompts/answer.txt`, `config/eval.toml`, `uv.lock`, `pyproject.toml`), and with rule 5 otherwise (`filings/x.py`, `scripts/db.sh` and every untracked file) |
| T14.4 | `config/eval.toml` | its tables and keys are those of SPEC 23.3, with one table under `[runs]` for each of `nemotron-off`, `nemotron-on`, `nemotron-off-2`, `haiku-1`, `haiku-2`, `haiku` and `sonnet` and no other, and every value equals SPEC: the pins of SPEC 1 in `[sources]`, the Nemotron and vLLM entries of `[vllm]` (`env`, `model_dir`, `model_repo`, `model_revision`, `model_pins`), 384, 320, 510, the header format, the query instruction, 4 threads, batch 32, depth 50, RRF 60, 10 passages, `english`, normalisation 1, every model id and request setting of SPEC 10 and 11.1, the `label` of each run, the vLLM command, concurrency 8, the prices and dates of SPEC 1, $0.8048 and 2026-12-15, margin 10, z, B = 100,000, seeds 20261215, 20261216 and 20261217 |
| T14.5 | `run_meta(["filings.summary"], GateInfo("f" * 40, "e" * 40, "d" * 64, ("A1",)), started, ended)`; then with `GateInfo(None, "e" * 40, None, ())`, as `dev_info` gives for the development set | `freeze_commit` `"f" * 40`, `head` `"e" * 40`, `freeze_sha256` `"d" * 64` and `amendments` `["A1"]`; then `null`, `"e" * 40`, `null` and `[]` |
| T14.6 | after the freeze commit F (temporary repository), a commit that changes `filings/x.py`; then one that changes `config/eval.toml` | the gate raises with rule 3, naming `filings/x.py`; it passes once `docs/amendments.json` lists the file with its new SHA-256 and the amendment id is in `docs/SPEC.md` and `LOG.md`; it raises again (rule 3) after a further commit changes the file; with the id missing from `LOG.md` it raises with rule 4. The commit to `config/eval.toml` raises with rule 2 until an amendment lists its new SHA-256, and then passes: rule 2 takes the amendment's hash |
| T14.7 | a second commit that changes `config/freeze.json` | raises with rule 1 |
| T14.8 | commits after F that change only `docs/`, `results/` or `LOG.md`; then, one at a time on a clean copy, a commit after F that deletes `docs/amendments.json`, or makes it `{}`, the text `[`, a list of one entry without the key `files`, or a list of two entries with the id `A1` | the gate passes; for each of the five amendment files, it raises with rule 2, naming `docs/amendments.json` (SPEC 14, Amendments) |
| T14.9 | `main` of each command behind the gate (SPEC 14: `retrieve`, `packet`, `run_claude`, `collect`, `grade`, `numeric`, `blind` with `["packet"]` and with `["score"]`, and `summary`), with the arguments of its row in SPEC 16, run from a temporary repository (`monkeypatch.chdir`) that has no `config/freeze.json`. Its `data/financebench/financebench_merged.jsonl` is a handmade file in the row format of SPEC 1 with mode 000, so that any attempt to open it raises `PermissionError` | each raises `FreezeError` with rule 1, never `PermissionError`: the question file is not opened |
| T14.10 | `run_setting(packet, repo, "nemotron-off", out_dir, …)` with `repo` a temporary repository and the working folder another temporary folder (`monkeypatch.chdir`), so that only `repo` locates the packet's files and `config/eval.toml`; with a packet whose `prompts_sha256`, or one of whose file hashes, differs from the files; then with matching hashes. The fakes: the server of T10.12, a `run_cmd` that returns the bytes `b"vllm==0.35.0\n"` for `uv pip freeze` and `b"550.00\n"` for the driver query, a `sampler` that writes a header line, and a `server_log` with one `Maximum concurrency` line. Then, with matching hashes, a `clock` that always returns 1000.0 and `now` fixed at 2027-01-05T10:00:00Z: `stop_at` 4600.4, then 4600.6. Then, with matching hashes, a `server_log` of four lines: `(EngineCore pid=1) INFO Available KV cache memory: 8.95 GiB`; `(EngineCore pid=1) INFO GPU KV cache size: 442,368 tokens, Maximum concurrency for 32,768 tokens per request: 13.50x`; `INFO:     Application startup complete.`; and `(APIServer pid=2) INFO Engine 000: Running: 8 reqs, Waiting: 0 reqs, GPU KV cache usage: 21.3%`. Then that log without its third line. And `verify_packet(packet, repo)` with matching hashes | stops before any request: the fake `get_json`, `post_json` and `open_stream` record no call. With matching hashes it writes `out_dir/rows.jsonl`, one line per prompt with exactly the keys of SPEC 16, and `out_dir/meta.json` with the keys of SPEC 16's two tables, whose `packet_sha256` is the SHA-256 of the packet's bytes, `head` the packet's `commit`, `vllm_version` `"0.35.0"`, `driver` `"550.00"`, `server_lines` that one line, `stop_at_utc` `null` and `command` `["filings.hostrun", "--setting", <the packet's setting>, "--run", "nemotron-off"]`. With `stop_at` 4600.4, `stop_at_utc` is `"2027-01-05T11:00:00Z"`, and with 4600.6 it is `"2027-01-05T11:00:01Z"`: `now()` plus `stop_at` − `clock()`, 3,600.4 s and 3,600.6 s, rounded to the nearest second; `command` then ends with `"--stop-at"` and that time (SPEC 16). With the log of four lines, `server_lines` is its first two lines, each without its line end: the line of `GPU KV cache usage` comes after `Application startup complete.` and is left out. Without the third line, no line says that the start-up is complete, so the three lines with `KV cache` or `Maximum concurrency` are kept, in order (SPEC 16). `verify_packet` returns `{"packet": <the packet, parsed>, "sha256": <the SHA-256 of its bytes>}` (SPEC 23.1) |
| T14.11 | `verify_host` (SPEC 23.1) on a temporary repository and a temporary `home`: three fake model files in `<home>/work/models/nemotron-nano-9b-v2-fp8`; a pins file `pins/nemotron-nano-9b-v2-fp8.sha256` listing them; a `freeze.json` whose `mac_files` has the pins file's SHA-256 and whose `pip_freeze_sha256` is that of the bytes `b"vllm==0.35.0\n"`; a fake `run_cmd` that records its argument and returns those bytes | passes, and `run_cmd` was called once, with `["uv", "pip", "freeze", "--python", "<home>/work/llm-envs/vllm-0.35.0/bin/python"]`. It raises `PacketError` naming the file after one byte of one model file changes; naming the pins file after one byte of it changes; naming the vLLM environment when `run_cmd` returns `b"vllm==0.35.1\n"` |
| T14.12 | `load_documents` on a handmade file of three rows in the row format of SPEC 1, on the documents `B_DOC`, `A_DOC` and `B_DOC` again; then the same file with the two `B_DOC` rows differing in `doc_link` | two `DocumentInfo`, `A_DOC` then `B_DOC`, each with exactly `doc_name`, `company`, `doc_type` and `doc_link` as the rows give them; then `ValueError` naming `B_DOC` |
| T14.13 | `build_freeze` on a temporary repository with the ten files of `mac_files`, a `config/eval.toml` whose `[sources]` hashes match a handmade dataset in the row format of SPEC 1, and the host record of `record_host` on the fakes of T14.11 | exactly the keys of SPEC 14, in its order, with the types there; `mac_files` holds exactly the ten paths with their SHA-256; `host.vllm.pip_freeze_sha256` is the record's. It raises `FreezeError`, naming the file (SPEC 14, Writing it): with rule `"2"` and the pins file when the record's `pins_sha256` differs; with rule `"2"` and `config/eval.toml` when the record's `vllm_version` is `"0.35.1"`; with rule `"2"` and `prompts/answer.txt` when that file of `mac_files` is missing; and with rule `"dataset"` and the dataset when the dataset is missing, when one byte of it changes, and when `[sources].question_list_sha256` is `"0" * 64` |
| T14.14 | `main(["--write", "--host-record", <the record of T14.13, saved as a file>])` of `filings.freeze`, run from the temporary repository of T14.13 (`monkeypatch.chdir`), in which `config/freeze.json` already exists (SPEC 23.1) | raises `FileExistsError` naming `config/freeze.json`, whose bytes are unchanged |

## 15. Order of runs and budget (SPEC 15)

The ledger, budget and lock are tested on temporary files; the Claude client is a fake that records its calls and returns usage.

| # | Check | Pass |
|---|---|---|
| T15.1 | `request_bound_usd` (tolerance 1e-12) | `("claude-sonnet-5-5", 20000, 16384)` → 0.20404; `("claude-opus-5-5", 6000, 8192, batch=True)` → 0.09412; `("claude-haiku-5-5", 99900, 1000)` → 0.0105 (lower rate card); `("claude-haiku-5-5", 99901, 1000)` → 0.0525005 (higher rate card) |
| T15.2 | `ledger_total` and `open_reservations` on the three ledgers below, and a `Budget` on the third (tolerance 1e-12) | see below |
| T15.3 | `Budget(limit_usd=10)` on a ledger whose total is 99.80, reserving 0.20404 | refused (the cap: 100.00404 > 100); with a total of 99.79, allowed (99.99404). With a total of 0 and `limit_usd=0.5`: two reservations of 0.20404 allowed, a third refused (0.61212 > 0.5) |
| T15.4 | `run_prompts` with `run_config(load_eval(), "haiku-1")`, `setting="single"`, 5 synthetic prompts `("q1", "P1")` … `("q5", "P5")`, a fake client whose streams all succeed as the second stream of T15.5 does (usage input 100 and output 50, ending with `end_turn`), each awaiting `asyncio.sleep(0)` before its first event as T11.11's fake does, so that no request settles before request 4 is reserved, and a budget whose limit is 3.5 bounds: each body `answer_request("claude-haiku-5-5", "medium", "P<i>", 16384)` is 172 bytes, so each bound is (172 + 100) × $0.10 + 16,384 × $0.50 per million = 0.0082192, and the limit is 0.0287672 | 3 requests sent; rows 4 and 5 `not_run`, with the reason `budget`; the meta says the budget stopped the run; the ledger has exactly 3 reservations and 3 settlements, under the keys `single/haiku-1/q1#1`, `single/haiku-1/q2#1` and `single/haiku-1/q3#1`, and no reservation for rows 4 and 5. The reservations come in that order, each of 0.0082192; the settlements in the order the requests end, which SPEC does not fix, each of 0.000035, the cost of the usage at list price (100 × $0.10 + 50 × $0.50 per million). Tolerance 1e-12 |
| T15.5 | `answer_one` for `claude-sonnet-5-5` with `max_attempts=6`, `Budget(limit_usd=1)` on an empty ledger, key `"single/sonnet/q1"` and `bound_usd=0.01`. The fake client's first stream yields a `message_start` with usage input 100 and a `message_delta` with usage output 20, then raises a 529 `APIStatusError`; its second yields input 100, a text block `"Final answer: 1"` and output 50, and ends with `end_turn`. Then a client whose six streams all fail as the first one does. Then the first client with `Budget(limit_usd=0.0101)` | two attempts, so two reservations: the result is `answered` after 2 attempts, `attempt_usage` is (100, 20) then (100, 50), and `cost_usd` is 0.0011, which is (100 × $2 + 20 × $10) + (100 × $2 + 50 × $10) per million; the ledger has exactly a reservation of 0.01 and a settlement under `single/sonnet/q1#1` (0.0004) and under `#2` (0.0007). With six failing attempts: `error` after 6, six reservations, and six settlements of 0.0004, which make 0.0024. With the low limit: attempt 1 is reserved and settled at 0.0004; the reservation of attempt 2 (0.0104 > 0.0101) is refused, so the result is `error` with reason `budget` after 1 attempt, and the budget has stopped. Tolerance 1e-12 |
| T15.6 | `api_lock` on a temporary path held by the test, entered by a child process (`python -I`) on the same path; then, from an empty temporary folder (`monkeypatch.chdir`) in which the test holds `data/api.lock` with `api_lock`, the `main` of `filings.run_claude` with `["--setting", "single", "--run", "haiku-1", "--budget-usd", "1"]` and of `filings.grade` with `["--budget-usd", "1"]` | the child exits non-zero, with `RuntimeError` in its stderr, before the body of its `with`; each `main` raises `RuntimeError` (not `FreezeError`: the lock comes before the gate), and the folder then holds nothing but `data/api.lock`: no other file, and no folder but `data/` |
| T15.7 | `run_requests` with `run_config(load_eval(), "nemotron-off")`, 4 prompts, the fake server of T10.12 (5,000 tokens each), `stop_at=10.0` and `concurrency=1`, so the order is fixed. The fake clock starts at 0 and only the fake streams move it, setting it before each line they yield; each line is bytes ending in `b"\n"`. The streams of prompts 1 and 2 are complete streams of three lines in the forms of SPEC 10.1 (a content chunk with model `nemotron-fp8`, content `"Final answer: 1"` and finish reason `stop`; a usage chunk; `data: [DONE]`), yielded at 2, 3 and 4, and at 6, 7 and 8. The stream of prompt 3 yields a content chunk at 9 and another at 11 | rows 1 and 2 `answered`; row 3 `not_run`, its stream closed after the line at 11; row 4 `not_run`, never sent; rows 3 and 4 have the reason `stop_line`; `open_stream` was called exactly 3 times, each time with the clock below 10 |
| T15.8 | `Budget(limit_usd=0.5)` on an empty ledger | `fits(0.3)` is true; after `reserve("k1", 0.3)`, `fits(0.3)` is false and `stopped` is false; after `settle("k1", 0.1)`, `fits(0.3)` is true (0.4 ≤ 0.5); after `reserve("k2", 0.45)` is refused, `fits(0.01)` is false |
| T15.9 | `ledger_total` and `open_reservations` on a ledger path that does not exist, in a folder that does not exist; then `Budget(limit_usd=1, ledger=<that path>, now=…)` and `reserve("k#1", 0.2)` (SPEC 15); then the same with `command="filings.grade"` given to `Budget` | 0 and `[]`; the reservation is allowed, and creates the file, with its folder, holding that one reserve line, whose `command` is `""` without a command given and `"filings.grade"` with it |

T15.2, the ledgers, in the line format of SPEC 15 and in this order (r: a reservation; s: a settlement):

| Ledger | `ledger_total` | `open_reservations` |
|---|---|---|
| `a#1` r 1.00, s 1.00; `b#1` r 2.50, s 2.50; `c#1` r 0.30, s 0.20; `d#1` r 0.40 | 4.10 | the reservation of `d#1` |
| one key in the two development passes: `dev/haiku-1/dev-01#1` r 0.30, s 0.10, then r 0.20, s 0.05 | 0.15 | none |
| a crash: `k#1` r 0.30 by a first command, which never settles it; then `k#1` r 0.20 and s 0.05 by a second command | 0.35: the settlement pairs with the second reservation, and the first stays counted | the first reservation of `k#1` (0.30) |

Then `Budget(limit_usd=1)` on the third ledger without its last two lines: its T0 is 0.30, and after `reserve("k#1", 0.20)` and `settle("k#1", 0.05)`, `ledger_total` is 0.35 and `open_reservations` is the first reservation of `k#1`.

## 16. Results files and commands (SPEC 16)

| # | Check | Pass |
|---|---|---|
| T16.1 | `check_prompt_hashes` on three runs of a setting, in the order `nemotron-off`, `nemotron-on`, `haiku-1` | equal hashes for every id: passes; `haiku-1` with another hash for one id: raises `ValueError` naming the id, `nemotron-off` and `haiku-1`; `haiku-1` missing an id: raises `ValueError` naming the id and `haiku-1` |
| T16.2 | `collect("dev", "nemotron-off", repo)` (the development set needs no gate) on the fixture below: first with a `packet_sha256` in `meta.json` other than that of `results/packets/dev.json`, then with the right one | raises `ValueError` naming the run, and `results/answers/dev/` stays empty; then writes `nemotron-off.jsonl`, whose lines have exactly the keys of SPEC 16's answer rows, and `nemotron-off-meta.json`, which adds `gpu_clocks`, `gpu_samples`, `wall_seconds` and `collected` to `meta.json`. `wall_seconds` is 11.5: the last `t_end`, 111.5, less the first `sent`, 100.0 (SPEC 12.6, 16). The row of `dev-01` has `final_answer` `"1,234"`, `citations` `[1]` and `bad_citations` 1, since its prompt has two passage headers (SPEC 10.3); the row of `dev-02` has `declined` true. `gpu_samples` is `{"n": 2, "idle_lines": 2, "utilization_gpu_mean": 97.5, "power_draw_mean_w": 71.4, "memory_used_max_mib": 20100, "clocks_sm_min_mhz": 1980, "clocks_sm_max_mhz": 2040, "clock_event_reasons": ["0x0000000000000000", "0x0000000000000004"]}`, the means to 1e-9: the two lines with `utilization.gpu` 0 are left out. `gpu_clocks` is `{"before": C, "after": C}`, read by the rule of SPEC 10.1, with C `{"timestamp": "2026/12/15 10:00:00.000", "clocks.sm": 210, "clocks.max.sm": 2040, "clocks.applications.graphics": 2040, "clocks.default_applications.graphics": 2040, "clocks.applications.memory": 6251, "clocks.default_applications.memory": 6251, "clocks_event_reasons.active": "0x0000000000000001", "clocks_event_reasons.applications_clocks_setting": "Not Active"}`: the clocks are ints, and the timestamp, the bitmask and the words stay strings. `collected` has exactly the keys of SPEC 16's first table, with `command` `["filings.collect", "--setting", "dev", "--run", "nemotron-off"]`, `freeze_commit` and `freeze_sha256` `null`, `amendments` `[]`, and `head` the temporary repository's HEAD |
| T16.3 | `run_meta` as in T14.5, with `started` 2027-01-05 10:00:00 UTC and `ended` 10:20:00 UTC | exactly the keys of SPEC 16's first table; `command` `["filings.summary"]`; `started_utc` `"2027-01-05T10:00:00Z"` and `ended_utc` `"2027-01-05T10:20:00Z"`; `python` equal to `platform.python_version()`; `packages` with one entry for each dependency of `[project].dependencies` in `pyproject.toml`, keyed by the name as written there before its `==`, equal to `importlib.metadata.version` of it; `machine` with exactly `system`, `release`, `machine` and `cpus`; no value contains `socket.gethostname()`, `getpass.getuser()` or `str(Path.home())` |
| T16.4 | `bash scripts/host/start.sh 2026-12-18T07:25:03Z dev/nemotron-off dev/nemotron-on` (SPEC 16, session scripts), with a temporary `HOME` that holds a copy of the repository's tracked files at `work/filings-rag-mcp`, without `config/freeze.json` and with an empty `data/runs/`, an empty model folder at `work/models/nemotron-nano-9b-v2-fp8`, and a stub server at `work/llm-envs/vllm-0.35.0/bin/vllm`. Stub commands come first on `PATH`, `uv` alone in `<HOME>/.local/bin`: `uv`, `sha256sum`, `nvidia-smi`, `flock`, `setsid`, `timeout`, `date` and `sleep`. Each appends one line to a file of the test for each call: its name, its arguments and the folder it runs in. `flock` then runs its arguments after the lock's path; `setsid` makes a new session and runs its arguments in the same process, as util-linux's does when the caller leads no process group; `timeout` runs its arguments after its options and its duration; `date` gives times 20 minutes before the stop line, reads a time in the stop line's form, and refuses one it cannot read, as GNU `date` does; `sleep` returns at once; `sha256sum` prints 16 lines that end `: OK` and exits 0; `uv` exits 0. The stub server writes its PID to a file of the test, prints the four lines of T14.10's log, and waits until it is stopped, calling the system's `sleep` by its path; on `TERM` it appends a line `TERM` to the file of the calls and ends. The test stops any stub server still up at its end. Then the same: with `config/freeze.json` in the copy; with `uv` exiting 3 for `--clocks`; with a stub server that prints `Traceback` in place of `Application startup complete.`; with its concurrency `7.50x`; with `date` 4 minutes before the stop line; with the runs `single/nemotron-off single/nemotron-on single/nemotron-off-2`, and in the copy a `data/runs/single/nemotron-off/rows.jsonl` of 150 lines in `hostrun`'s format, 3 with the status `error`, 3 `not_run` and the rest `answered`; the same with 2 `not_run`; and with the stop line `soon`, then `2026-12-18T25:00:00Z` | exits 0, with the stub server still up. The lines of the calls, but those of `date` and `sleep`, in order: `sha256sum -c <HOME>/work/filings-rag-mcp/pins/nemotron-nano-9b-v2-fp8.sha256`, run in `<HOME>/work/models/nemotron-nano-9b-v2-fp8`; `uv run --no-project --python 3.13 python -m filings.hostrun --record-host`; the same with `--clocks data/runs/clocks-before.csv`; `setsid` with `nohup`, the server's path and the rest of `[vllm].serve`; the stub server's, whose arguments are exactly those of `[vllm].serve` after its first item, each `~` as `<HOME>`; then for each run, in order, `flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 python -m filings.hostrun --setting dev --run <run> --stop-at 2026-12-18T07:25:03Z` and the `uv` line that it runs. Every line but that of `sha256sum` runs in `<HOME>/work/filings-rag-mcp`. `data/runs/server.pid` holds the PID that the stub server wrote. With `config/freeze.json`, one line `uv run --no-project --python 3.13 python -m filings.hostrun --verify-host` comes in place of those of `sha256sum` and `--record-host`. Then, in turn: exits 12, and no server is started; exits 14, and the stub server's process has ended; exits 15, likewise; exits 13, and no server is started; exits 0, with the runs `nemotron-off`, `nemotron-off-repeat` and `nemotron-on` of `single`, in that order, and no `nemotron-off-2`; exits 0, with the three runs given; exits 2 twice, and none of `uv`, `sha256sum`, `nvidia-smi`, `flock`, `setsid` and the server is called. In every case but the last two, the output has lines that start with the time the stub `date` gives, in the form `YYYY-MM-DDTHH:MM:SSZ` |
| T16.5 | With T16.4's stubs, whose `nvidia-smi` prints nothing for `--query-compute-apps`: `bash scripts/host/stop.sh`, then `bash scripts/host/stop.sh 2026-12-18T07:25:03Z`, each after T16.4's first case has been run again and has left its stub server up. Then `stop.sh` without a deadline: after T16.4's first case with a stub server that appends `TERM` but does not end; after T16.4's first case, with `data/runs/server.pid` then naming a process that has ended; and in a copy without `data/runs/server.pid` | each exits 0. Without a deadline, the lines that come during `stop.sh`, but those of `date` and `sleep`: `TERM`, from the stub server, whose process has then ended; one `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader`; then, last, `uv run --no-project --python 3.13 python -m filings.hostrun --clocks data/runs/clocks-after.csv`. With the deadline, 20 minutes away, the first lines are `timeout --kill-after=15 1200 flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 --with pytest==9.2.0 python -m pytest -q -m gpu tests/test_gpu.py`, which ends with T10.13's command, and the `flock` and `uv` lines that it runs; the rest as without. The server that does not end on `TERM` gets `KILL` after the wait, and ends. Without a live server, the lines are those without a deadline, but `TERM` |

T16.2, the fixture, in a temporary repository:

- `data/runs/dev/prompts.jsonl`: two lines, `dev-01` and `dev-02`, each with the prompt `"[P1] Apple, Form 10-K, APPLE_2022_10K, page 3\nTotal 1,234\n\n[P2] Apple, Form 10-K, APPLE_2022_10K, page 4\nTotal 5,678\n\nQuestion: What is the total?"` and its SHA-256;
- `results/packets/dev.json`: a packet of the development set (SPEC 14) with the SHA-256 of that `prompts.jsonl` and `n_prompts` 2;
- `data/runs/clocks-before.csv` and `clocks-after.csv`: each the header H of T10.19 and the first line of T10.19;
- in `data/runs/dev/nemotron-off/`: `rows.jsonl`, one `answered` row per prompt in the format of SPEC 16, with its prompt's SHA-256, `finish_reason` `stop`, `sent` 100.0 for `dev-01` and 110.0 for `dev-02`, each with its `t_end` 1.5 after its `sent`, and the completion `"Total [P1][P3].\nFinal answer: 1,234"` for `dev-01` and `"Final answer: cannot be determined from the passages"` for `dev-02`; `meta.json`, with the keys of SPEC 16's two tables; and `gpu.csv`, these five lines, with the header in the form this host's driver prints (the clock captures, LOG) and the fields of `[vllm].sample_fields` in their order:

```text
timestamp, utilization.gpu [%], memory.used [MiB], power.draw [W], clocks.current.sm [MHz], clocks_event_reasons.active
2026/12/15 10:00:00.000, 0 %, 400 MiB, 16.10 W, 210 MHz, 0x0000000000000001
2026/12/15 10:00:01.000, 95 %, 20000 MiB, 70.50 W, 2040 MHz, 0x0000000000000000
2026/12/15 10:00:02.000, 100 %, 20100 MiB, 72.30 W, 1980 MHz, 0x0000000000000004
2026/12/15 10:00:03.000, 0 %, 20100 MiB, 18.00 W, 210 MHz, 0x0000000000000001
```

## 17. README numbers (SPEC 17)

The fixture F is this `results/summary.json`. Its values are made up, for the formats only:

```json
{
  "schema": "filings-rag-mcp/summary/1",
  "questions": 150,
  "runs": [
    {
      "setting": "single",
      "run": "nemotron-off",
      "label": "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4",
      "accuracy": {"value": 0.6, "ci95": [0.52, 0.675], "correct": 90, "n": 150},
      "citation_correct": {"value": 0.7554, "n": 139},
      "latency_s": {"ttfa_p50": 0.5, "ttfa_p90": 1.25, "total_p50": 3.214, "total_p90": 7.8, "n": 150},
      "cost_per_1000_usd": {"list": 0.4213, "batch": null, "basis": "synthetic"}
    },
    {
      "setting": "single",
      "run": "haiku-1",
      "label": "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens",
      "accuracy": {"value": 0.62, "ci95": [0.5402, 0.6938], "correct": 93, "n": 150},
      "citation_correct": {"value": 0.8, "n": 140},
      "latency_s": {"ttfa_p50": 2.5, "ttfa_p90": 4.1, "total_p50": 6.02, "total_p90": 11.371, "n": 150},
      "cost_per_1000_usd": {"list": 1.2512, "batch": 0.6256, "basis": "synthetic"}
    }
  ],
  "retrieval": {"single": {"recall_at_10": 0.8734, "mrr_at_10": 0.7116, "n": 150}},
  "main_comparison": {"verdict_text": "Inconclusive: synthetic verdict text for this test."},
  "grader_checks": {
    "numeric_agreement": {"value": 0.9231, "ci95": [0.8183, 0.9697], "agree": 48, "n": 52},
    "numeric_kappa": 0.84,
    "blind_agreement": null,
    "grader_repeat_changes": null
  }
}
```

`render_results(F)` returns exactly this block, B, with no newline at its end:

```text
**Main comparison.** Inconclusive: synthetic verdict text for this test.

| Run | Configuration | Accuracy [95 % interval] | Citations correct | Total time p50 / p90 | Cost per 1,000 questions |
|---|---|---|---|---|---|
| `single/nemotron-off` | Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4 | 60.0 % [52.0, 67.5], 90 of 150 | 75.5 % of 139 | 3.21 / 7.80 s | $0.42 |
| `single/haiku-1` | Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens | 62.0 % [54.0, 69.4], 93 of 150 | 80.0 % of 140 | 6.02 / 11.37 s | $1.25 |

Retrieval, `single` setting: page recall@10 0.873, MRR@10 0.712.

The grader agrees with the numeric checker on 48 of 52 single-number answers (92.3 %). The grader was checked against the deterministic numeric checker on the 52 single-number questions only. The planned blind check of answers by a person was not done, so the grader is not validated on the other questions.

Times are taken where each engine runs: Nemotron's on the GPU host, Claude's from the Mac over the internet (SPEC 12.4). Costs: Claude's at list price, including retried attempts; Nemotron's from GPU hours (SPEC 12.6).
```

| # | Check | Pass |
|---|---|---|
| T17.1 | `render_results(F)` | exactly B |
| T17.2 | F with four figures missing: the key `ci95` taken out of `haiku-1`'s `accuracy`, `nemotron-off`'s `latency_s.total_p90` set to `null`, the key `mrr_at_10` taken out of `retrieval.single`, and the key `main_comparison` taken out | B with four changes and no other: the first line is `**Main comparison.** [X]`; `nemotron-off`'s time cell is `[X]`; `haiku-1`'s accuracy cell is `[X]`; the retrieval line ends `MRR@10 [X].` |
| T17.3 | F with `grader_checks.blind_agreement` set to `{"value": 0.85, "ci95": [0.7389, 0.919], "agree": 51, "n": 60}`; then `render_results(None)` | B with its grader paragraph replaced by `The grader agrees with the numeric checker on 48 of 52 single-number answers (92.3 %). It agrees with the owner's blind labels on 51 of 60 items (85.0 %).`; then `No results yet.` |
| T17.4 | `main(["--check", "README.md"])`, run from the repository root while `results/summary.json` does not exist | returns 0; the only line between the markers is `No results yet.` |
| T17.5 | in a temporary folder, a copy of README and F saved as `summary.json`: `main(["--write", <copy>, "--summary", <summary.json>])`, then `--check` with the same arguments; then one digit of the block changed and `--check` again; then three copies of README with broken markers (no begin line; two begin lines; the end line before the begin line), each given to `--write` and to `--check` | `--write` returns 0, puts B and a newline between the marker lines, and leaves every byte outside them as it was; `--check` returns 0; after the change it returns 1 and the file is unchanged; for each broken copy both return 2 and the file is unchanged |
| T17.6 | `filings.summary.main([])` end to end (SPEC 12, 13, 17, 23.1), run from a temporary repository whose gate passes, as in T11.14 (`monkeypatch.chdir`), with the fixture below; then from two copies of it: one whose `results/grades/numeric.jsonl` keeps only its 39 rows whose `label` and `grader_label` are both `correct`, and one in which `haiku-1-repeat` is answered but not graded yet (below) | returns 0 and writes `results/summary.json` with exactly the keys of SPEC 17 and the values below: fractions to 1e-12, the Tango bounds and the Newcombe d and bounds to 1e-9, kappa to 1e-15, and ints, strings, booleans and `null` exactly. `meta` has exactly the keys of SPEC 16's first table, with `command` `["filings.summary"]`, `freeze_commit` and `head` F, `freeze_sha256` the SHA-256 of `config/freeze.json` and `amendments` `[]`. Each copy differs only in the values that its table lists |
| T17.7 | `filings.summary.main([])` end to end, for the parts that T17.6 leaves out (SPEC 11.2 to 11.4, 12.2, 12.3, 13, 15, 17): the retrieval figures, citation correctness, the blind agreement, the grader repeat, the ledger, the flips and the shared runs. Run as T17.6, from T17.6's fixture with the files below added | returns 0 and writes `results/summary.json` with exactly the keys of SPEC 17, `meta` as in T17.6, and T17.6's values with its tolerances, except those that T17.7's tables below list |
| T17.8 | `filings.summary.main([])`, run as T17.6, from T17.6's or T17.7's fixture with the faults below (SPEC 17, Errors) | each case raises `ValueError` with the message given below, and no `results/summary.json` is written. A message given in full, that of an answer file, is matched in full, since SPEC 17 fixes it; any other must contain each part listed: a path, a `<setting>/<run>`, an id, a status or a key, and the words that SPEC 17 gives |
| T17.9 | `filings.summary.main([])`, run as T17.6, from three copies of T17.6's fixture: without `results/answers/single/nemotron-off-meta.json`; with that file holding `{}`; and with it holding `{"wall_seconds": null}` (SPEC 12.6, 17) | each returns 0 and writes `results/summary.json` with the values of T17.6, except that `cost_per_1000_usd` of `nemotron-off` is `{"list": null, "batch": null, "basis": …}`, its `basis` as in T17.6. Each logs exactly one WARNING record of `filings.summary`: `results/answers/single/nemotron-off-meta.json gives no wall_seconds: the GPU cost of the run is null`. T17.6's own run logs no WARNING record of `filings.summary` |
| T17.10 | `filings.summary.main([])` end to end with `nemotron-off-2` made (SPEC 13, 17), run as T17.6, from T17.6's fixture with the files below added; then from a copy of it in which `nemotron-off` fails at grading and its repeat stands in (below) | returns 0 and writes `results/summary.json` with exactly the keys of SPEC 17, `meta` as in T17.6, and T17.6's values with its tolerances, except those that T17.10's table below lists; it logs no WARNING record of `filings.summary`. The copy returns 0, and its `other_comparisons` is as given below; the test compares nothing else of it |

T17.6, the fixture, in a temporary repository built as T11.14's: the ten files of `mac_files`, with `config/eval.toml` as SPEC gives it, and a freeze commit F whose `config/freeze.json` pins the questions below; then the files below, outside the frozen paths. Nothing else is under `results/`: no retrieval file, no `blind-summary.json`, no `grader-repeat.jsonl` and no ledger. Question i is the one whose id is `financebench_id_9` followed by i in four digits, from `financebench_id_90001` to `financebench_id_90150`.

- `data/financebench/financebench_merged.jsonl`: 150 rows in the row format of SPEC 1, question i on line i, with `company` `"Acme"`, `question` `"What is the synthetic figure of question <i>?"`, `answer` i × 1,000 written with a thousands comma (`"1,000"` … `"150,000"`), `justification`, `question_reasoning` and `domain_question_num` `null`, `dataset_subset_label` `"sample"`, `gics_sector` `"Industrials"`, `doc_period` 2022, and one evidence item, `{"evidence_text": "The figure is <answer>.", "doc_name": <its doc_name>, "evidence_page_num": i, "evidence_text_full_page": "The figure is <answer>. Nothing else."}`. Its `doc_type` is `10k` up to question 112, `10q` from 113 to 127, `8k` from 128 to 136 and `Earnings` from 137 to 150 (112, 15, 9 and 14 questions), with the `doc_name` `ACME_2022_10K`, `ACME_2022Q3_10Q`, `ACME_2022_8K` or `ACME_2022Q4_EARNINGS`, and the `doc_link` `https://example.com/` followed by the `doc_name` in lower case and `.pdf`. Its `question_type` is `domain-relevant` when i mod 3 is 1, `metrics-generated` when it is 2 and `novel-generated` when it is 0 (50 each).
- `results/answers/single/nemotron-off.jsonl`, `haiku-1.jsonl` and `haiku-1-repeat.jsonl`: one row per question, in question order, with exactly the keys of SPEC 16's answer rows and the `prompt_sha256` of T11.14's rows, the SHA-256 of `"A synthetic prompt for <id>."`. The status and the grade of each question:
  - `nemotron-off`: `error` for 7 and 88; `no_answer` for 124; `answered` and graded `ungraded` for 133; `answered` and `declined` for 1, 26, 51, 76, 101 and 126; every other question `answered`, and `correct` when i mod 5 is 2, 3 or 4, else `incorrect`.
  - `haiku-1`, which fails (SPEC 13): `error` for 141 to 146, six rows; every other question `answered`, and `correct` when i mod 5 is not 0, else `incorrect`.
  - `haiku-1-repeat`: `error` for 20; `refused` for 70; `no_answer` for 140; `answered` and `declined` for 10, 60 and 110; `answered` and `incorrect` for 12, 33, 54, 77, 98, 119, 132 and 144; every other question `answered`, and `correct` when i mod 5 is not 0, else `incorrect`, by `haiku-1`'s rule for its `answered` rows. So questions 141, 142, 143, 145 and 146 are `answered` here, not `error`.
- `results/answers/single/nemotron-off-meta.json`: `wall_seconds` 2700.0. The summary reads no other key of it.
- `data/runs/single/nemotron-off/rows.jsonl`, a decoy: the two lines `{"id": <question 1>, "sent": 100.0, "t_end": 1000.0}` and `{"id": <question 2>, "sent": 200.0, "t_end": 1900.0}`. Their span, 1,800 s, would give 2.6826666666666665 (T12.5); the summary reads no file under `data/runs/` (SPEC 12.6, 23.1).
- `results/grades/grader.jsonl`: one row per `answered` row of the three runs, 438 rows (147 + 144 + 147), sorted by (setting, run, id), with exactly the keys of SPEC 16: `setting` `single`, the row's `run` and `id`, `custom_id` `single__<run>__<id>`, the grade above as `label`, `reason` `"A synthetic reason."`, 1 attempt, `failures` `[]`, tokens 1,000 and 100, and `usd` 0.003 (1,000 × $2 + 100 × $10 per million: Opus at the batch price). Question 133 of `nemotron-off` instead has `label` `ungraded`, `reason` `null`, 2 attempts, `failures` `["max_tokens", "max_tokens"]`, tokens 2,000 and 16,384, and `usd` 0.16784. Its 16,384 output tokens are two attempts at the grader's former `max_tokens` of 8,192 (SPEC 11.1 now sets 4,096). The summary reads no `max_tokens`, so the row is still a valid input, and it stays as it is, here and in T17.7.
- `results/grades/numeric.jsonl`: one row for each of the three runs and each question i = 2 + 7k, k from 0 to 19 (2, 9, 16, …, 135), 60 rows sorted by (setting, run, id), with exactly the keys of SPEC 16 and `setting` `single`. `grader_label` is the row's grade; `label`, the checker's, is the same, except for questions 2, 9, 23, 37 and 44 of `nemotron-off` (grader `correct`, checker `incorrect`) and 30 and 65 of `haiku-1-repeat` (grader `incorrect`, checker `correct`); `agree` is whether the two are equal; `candidate` is i × 1000.0 and `percent` false, both `null` for the declined row, question 51 of `nemotron-off`.

The values of the answer rows that the summary reads, by kind. Every row also has `bad_citations` 0, `flags` `[]` (`["truncated"]` for Claude's `no_answer` row) and the three cache counts 0; a row that is not `answered` has `citations` `[]`, `declined` false, and `visible_answer` and `final_answer` `null`. The other keys take values that SPEC 16 allows; the summary does not read them.

| Row | Values |
|---|---|
| `answered` | `citations` `[1]`, `declined` false, `final_answer` the question's answer and `visible_answer` `"Final answer: <answer>"`; when declined, `citations` `[]`, `declined` true, `final_answer` `"cannot be determined from the passages"` and `visible_answer` `"Final answer: cannot be determined from the passages"` |
| `answered`, Claude | input and output tokens 5,000 and 800, `ttfa` 2.0, `total` 6.0, `cost_usd` 0.0009 (5,000 × $0.10 + 800 × $0.50 per million) |
| `answered`, Nemotron | tokens 6,000 and 250, `ttfa` 0.5, `total` 3.0, `cost_usd` `null` |
| `no_answer`, Claude | `stop_reason` `max_tokens`, tokens 5,000 and 16,384, `ttfa` `null`, `total` 60.0, `cost_usd` 0.008692 |
| `no_answer`, Nemotron | tokens 6,000 and 250, `ttfa` `null`, `total` 3.0, `cost_usd` `null` |
| `refused` | `stop_reason` `refusal`, `refusal_category` `"cyber"`, tokens 5,000 and 20, `ttfa` `null`, `total` 1.5, `cost_usd` 0.00051 |
| `error`, Claude | `reason` `"OverloadedError 529"`, 6 attempts, tokens 0 and 0, `ttfa` and `total` `null`, `cost_usd` 0.0 |
| `error`, Nemotron | `reason` `"HTTPError 500"`, 3 attempts; tokens, `ttfa`, `total` and `cost_usd` `null` |

T17.6, the expected values. `schema` `"filings-rag-mcp/summary/1"`, `questions` 150, `retrieval` `{}`, `spend_usd` 0 (no ledger, T15.9). `runs` holds `nemotron-off`, `haiku-1` and `haiku-1-repeat`, in that order, each with `setting` `single` and the `label` of its run in `config/eval.toml`, `[runs.haiku-1]` for the repeat:

| Key | `nemotron-off` | `haiku-1` | `haiku-1-repeat` |
|---|---|---|---|
| `status_counts`: `answered`, `refused`, `no_answer`, `error`, `not_run` | 147, 0, 1, 2, 0 | 144, 0, 0, 6, 0 | 147, 1, 1, 1, 0 |
| `label_counts`: `correct`, `incorrect`, `declined`, `ungraded` | 86, 54, 6, 1 | 115, 29, 0, 0 | 112, 32, 3, 0 |
| `accuracy`: `correct` of 150 | 86 | 115 | 112 |
| `by_doc_type`: `correct` of 112, 15, 9 and 14 (`10k`, `10q`, `8k`, `Earnings`) | 65, 8, 4, 9 | 90, 12, 7, 6 | 85, 11, 6, 10 |
| `by_question_type`: `correct` of 50 each (`domain-relevant`, `metrics-generated`, `novel-generated`) | 26, 30, 30 | 39, 38, 38 | 40, 37, 35 |
| `declined_rate`, `refused_rate` | 0.04, 0.0 | 0.0, 0.0 | 0.02, 1/150 = 0.006666666666666667 |
| `no_valid_citation` | `{"value": 0.0, "n": 141}` | `{"value": 0.0, "n": 144}` | `{"value": 0.0, "n": 144}` |
| `latency_s`: TTFA p50 and p90, total p50 and p90, n | 0.5, 0.5, 3.0, 3.0, 147 | 2.0, 2.0, 6.0, 6.0, 144 | 2.0, 2.0, 6.0, 6.0, 147 |
| `tokens_mean`: input, output | 6000.0, 250.0 | 5000.0, 800.0 | 5000.0, 134004/149 = 899.3557046979865 |
| `cost_per_1000_usd`: `list`, `batch` | 4.024, `null` | 0.9, 0.45 | 70751/74500 = 0.9496778523489933, 0.47483892617449663 |

In every run, `citation_correct` and `citation_correct_among_correct` are `{"value": null, "n": null}`, since there are no retrieval rows (SPEC 17). Each accuracy cell has `value` `correct` / n and, as `ci95`, its interval in the table below; `basis`, `latency_where` and `gpu_clocks` (in the Nemotron run only) are the strings of SPEC 17 and 18. The `list` of `nemotron-off` is `gpu_per_1000(2700, 150)` of T12.5, from `wall_seconds`, not from the decoy. The Claude figures are over the requests that succeeded (SPEC 12.4 to 12.6), not the `error` rows: `haiku-1-repeat`'s mean output is (147 × 800 + 20 + 16,384) / 149 tokens, and its `list` (147 × 0.0009 + 0.00051 + 0.008692) / 149 × 1,000.

The Wilson intervals of the cells (tolerance 1e-12), each `wilson(k, n)` of T13.1 as a list:

| k / n | Interval |
|---|---|
| 86 / 150 | [0.4933252687249978, 0.6496790954343509] |
| 115 / 150 | [0.6928421847843321, 0.827173684886027] |
| 112 / 150 | [0.6715059067359274, 0.8095087727091548] |
| 65 / 112 | [0.48778518470055554, 0.6675995988065427] |
| 90 / 112 | [0.7204588948082169, 0.8665502873297101] |
| 85 / 112 | [0.6719789337053856, 0.8287053687063756] |
| 8 / 15 | [0.30116980025498397, 0.7519046463426261] |
| 12 / 15 | [0.5481455128483065, 0.9295245065301844] |
| 11 / 15 | [0.4804956594401944, 0.8910254667430763] |
| 4 / 9 | [0.1887785210976646, 0.733348706504507] |
| 7 / 9 | [0.4525889691069889, 0.9367748928821533] |
| 6 / 9 | [0.35420213558039626, 0.8794161816130891] |
| 9 / 14 | [0.38764423103907397, 0.8365526824644587] |
| 6 / 14 | [0.2138079890447412, 0.6740935542034925] |
| 10 / 14 | [0.4535091567010682, 0.8827862135542308] |
| 26 / 50 | [0.38511744890044614, 0.6520286471342195] |
| 30 / 50 | [0.46181437747589366, 0.7239161026974346] |
| 39 / 50 | [0.6475845041874633, 0.8724608402978559] |
| 38 / 50 | [0.6258731624205708, 0.8570260860300827] |
| 40 / 50 | [0.6696289406777459, 0.8875624998422389] |
| 37 / 50 | [0.6044684273515116, 0.8412847250644762] |
| 35 / 50 | [0.562496495355466, 0.8089644649911906] |
| 53 / 60 | [0.7782121197582914, 0.9423227935994397] |
| 15 / 20 | [0.531299122381256, 0.8881382985923343] |
| 20 / 20 | [0.8388748419471806, 1.0] |
| 18 / 20 | [0.6989663547715127, 0.9721335187862318] |
| 39 / 39 | [0.9103331462924286, 1.0] |
| 7 / 7 | [0.6456695649333126, 1.0] |
| 16 / 16 | [0.8063923194655636, 1.0] |

The 150 pairs of the main comparison, a `nemotron-off` and b `haiku-1-repeat` in place of `haiku-1`, under the rules of SPEC 13; the last two with the numeric checker's labels. Only the first two are in the file; the others give the sensitivity verdicts:

| Pairing | Ones of a | Ones of b | n10 | n01 | d | Bootstrap | Tango | Verdict |
|---|---|---|---|---|---|---|---|---|
| primary | 86 | 115 | 8 | 37 | −58/3 = −19.333333333333332 | [−27.333333333333332, −11.333333333333334] | [−27.76168740115337, −11.13632035639141] | inferior |
| favouring Nemotron | 90 | 112 | 8 | 30 | −44/3 = −14.666666666666666 | [−22.666666666666668, −7.333333333333333] | [−22.70280605089480, −6.98053345128975] | inconclusive |
| refusals count | 86 | 113 | 8 | 35 | −18.0 | [−26.0, −10.0] | [−26.32746677601059, −9.94261937260309] | inconclusive |
| numeric checker, primary | 81 | 117 | 8 | 44 | −24.0 | [−32.666666666666664, −15.333333333333334] | [−32.71965434237537, −15.35281805379686] | inferior |
| numeric checker, favouring Nemotron | 85 | 114 | 8 | 37 | −58/3 = −19.333333333333332 | [−27.333333333333332, −11.333333333333334] | [−27.76168740115337, −11.13632035639141] | inferior |

`main_comparison`:

| Key | Value |
|---|---|
| `a`, `b`, `a_label`, `b_label`, `margin_points` | as SPEC 18 gives them: `nemotron-off`, `haiku-1`, their two labels, 10 |
| `difference_points`, `ci95_bootstrap_points`, `ci95_tango_points` | those of the primary pairing |
| `verdict`, `provisional`, `from_repeat` | `inconclusive`, since the primary pairing gives `inferior` and the one favouring Nemotron does not; true, since there is no `blind-summary.json`; true |
| `favouring_nemotron` | the d and the two intervals of the pairing favouring Nemotron, and `verdict` `inconclusive` |
| `grader_agreement.numeric_checker` | `difference_points` −15.0 (15 of 20 on `nemotron-off` less 18 of 20 on `haiku-1-repeat`), `ci95_points` [−38.02896402439600, 9.39194868226772], `n_a` 20, `n_b` 20, `disclosed` true: \|d\| is more than 10 points and the interval includes 0 |
| `grader_agreement.blind` | every figure `null`, and `disclosed` `null` |
| `sensitivity` | `refusals_count` `inconclusive` (its bootstrap's U, −10.0, is not below −10); `numeric_checker` `inferior` (both of its pairings give `inferior`) |
| `mcnemar_p` | 270463855/17592186044416 = 1.5374090196473844e-05, from b = 8 and c = 37 of the primary pairing |
| `imputed_rows` | for each of the three rules, `a` `{"error": 2, "no_answer": 1, "ungraded": 1}` and `b` `{"error": 1, "refused": 1, "no_answer": 1}` |
| `verdict_text` | the text below |

`verdict_text` is the provisional prefix, the wording of `inconclusive` when the primary verdict is `inferior`, the repeat ending before its full stop, and the disclosed check (SPEC 13, 18). The bounds and d are written by `points`, with the ASCII `-`; the `−10` of the wording is U+2212:

`Provisional: grader not validated on non-numeric questions. Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference lie below −10 when missing answers count against Nemotron ([-27.3, -11.3] and [-27.8, -11.1] points), but not when they count in its favour ([-22.7, -7.3] and [-22.7, -7.0] points) (from the repeat run haiku-1-repeat). The grader's agreement with the numeric checker differs by -15.0 points between the two configurations; its 95 % interval, [-38.0, 9.4] points, includes 0.`

`other_comparisons`, thirteen entries in this order, each with `flips` `null` (SPEC 13, 17); the fifth, `nemotron-off-2` − `nemotron-off`, has `null` figures, since the fixture has no `nemotron-off-2` (T17.10 adds one). The subsets pair the indicators of SPEC 12.1, with no imputation: 65 against 85 of 112, 8 against 11 of 15, 4 against 6 of 9, 9 against 10 of 14, then 26 against 40, 30 against 37 and 30 against 35 of 50. Their bootstrap is that of SPEC 13 for their n (tolerance 1e-12):

| `setting` | `a` | `b` | `subset` | `difference_points` | `ci95_bootstrap_points` |
|---|---|---|---|---|---|
| `single` | `nemotron-on` | `haiku-1-repeat` | `null` | `null` | `[null, null]` |
| `single` | `sonnet` | `haiku-1-repeat` | `null` | `null` | `[null, null]` |
| `single` | `nemotron-on` | `nemotron-off` | `null` | `null` | `[null, null]` |
| `single` | `haiku-2` | `haiku-1-repeat` | `null` | `null` | `[null, null]` |
| `single` | `nemotron-off-2` | `nemotron-off` | `null` | `null` | `[null, null]` |
| `shared` | `nemotron-off` | `haiku` | `null` | `null` | `[null, null]` |
| `single` | `nemotron-off` | `haiku-1-repeat` | `10k` | −125/7 = −17.857142857142858 | [−26.785714285714285, −8.928571428571429] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `10q` | −20.0 | [−46.666666666666664, 6.666666666666667] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `8k` | −200/9 = −22.22222222222222 | [−66.66666666666667, 22.22222222222222] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `Earnings` | −50/7 = −7.142857142857143 | [−28.571428571428573, 14.285714285714286] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `domain-relevant` | −28.0 | [−40.0, −16.0] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `metrics-generated` | −14.0 | [−28.0, 0.0] |
| `single` | `nemotron-off` | `haiku-1-repeat` | `novel-generated` | −10.0 | [−26.0, 4.0] |

`grader_checks`: `numeric_agreement` has `value` 53/60 = 0.8833333333333333, the `ci95` of 53 / 60 above, `agree` 53 and `n` 60, the 60 rows of the three runs, 7 of which disagree. `numeric_agreement_by_run` has an entry for each of the three runs, in the order of `runs`, with `setting` `single`, the `ci95` of its k / n above, and `unparsed` and `ungraded` 0, since every row on the 20 questions is `answered` and graded: `nemotron-off` 15 of 20 (`value` 0.75), `haiku-1` 20 of 20 (1.0) and `haiku-1-repeat` 18 of 20 (0.9). `numeric_kappa` is 221/305 = 0.7245901639344262: p_o = 53/60 and p_e = (44 × 41 + 15 × 18 + 1 × 1) / 3,600, the grader giving 44 `correct`, 15 `incorrect` and 1 `declined`, the checker 41, 18 and 1. `blind_agreement` and `grader_repeat_changes` are `null`.

`grader`: `grades` 438, `ungraded` 1, `max_tokens_ungraded` 1, `usd` 437 × 0.003 + 0.16784 = 1.47884 and `usd_per_grade` 1.47884 / 438 = 0.0033763470319634705.

`prices`, in this order: `{"item": "claude-haiku-5-5", "price": "$0.10 / $0.50 per million input / output tokens", "date": "2026-11-03"}`, once for both Haiku runs; `{"item": "claude-opus-5-5", "price": "$4.00 / $20.00 per million input / output tokens", "date": "2026-11-03"}`; `{"item": "Message Batches API", "price": "50 % of the list price, for the grader", "date": "2026-11-03"}`; and `{"item": "g6.xlarge, us-east-1, on-demand", "price": "$0.8048 per hour", "date": "2026-12-15"}`.

The copy, whose `numeric.jsonl` keeps 39 rows (7 of `nemotron-off` and 16 of each Haiku run), changes only these values:

| Key | Value |
|---|---|
| `grader_checks.numeric_agreement` | `{"value": 1.0, "ci95": [0.9103331462924286, 1.0], "agree": 39, "n": 39}` |
| `grader_checks.numeric_agreement_by_run` | `nemotron-off` 7 of 7, `haiku-1` 16 of 16 and `haiku-1-repeat` 16 of 16, each with `value` 1.0, the `ci95` of its k / n above, and `unparsed` and `ungraded` 0 |
| `grader_checks.numeric_kappa` | `null`: both give every row `correct`, so p_e = 1 (SPEC 11.2) |
| `main_comparison.grader_agreement.numeric_checker` | `difference_points` 0.0, `ci95_points` [−35.43304350666874, 19.36076805344365], `n_a` 7, `n_b` 16, `disclosed` false |
| `main_comparison.sensitivity.numeric_checker` | `inconclusive`: the checker changes no label, so its pairings are the primary one and the one favouring Nemotron |
| `main_comparison.verdict_text` | the text above without its last sentence, so that it ends `(from the repeat run haiku-1-repeat).` |

The second copy, in which `haiku-1-repeat` is answered but not graded yet: its answer rows as above, `grader.jsonl` without its 147 rows (291 rows left), and `numeric.jsonl` with `grader_label` and `agree` `null` in its 20 rows, their `label` unchanged (SPEC 16). The repeat stands in for `haiku-1` only once it is graded in full (SPEC 13), so the runs in use are `nemotron-off` and `haiku-1`, which failed with 6 `error` rows, and the verdict is `no verdict`. Its pairs, `nemotron-off` against `haiku-1`, under the rules of SPEC 13 (tolerances as above):

| Pairing | Ones of a | Ones of b | n10 | n01 | d | Bootstrap | Tango | Verdict |
|---|---|---|---|---|---|---|---|---|
| primary | 86 | 121 | 0 | 35 | −70/3 = −23.333333333333332 | [−30.0, −16.666666666666668] | [−30.71578152156679, −17.28263151139730] | inferior |
| favouring Nemotron | 90 | 115 | 3 | 28 | −50/3 = −16.666666666666668 | [−23.333333333333332, −10.0] | [−24.00633309339030, −10.21064060449163] | inconclusive |
| refusals count | 86 | 121 | 0 | 35 | −70/3 = −23.333333333333332 | [−30.0, −16.666666666666668] | [−30.71578152156679, −17.28263151139730] | inferior |
| numeric checker, primary | 81 | 121 | 0 | 40 | −80/3 = −26.666666666666668 | [−34.0, −20.0] | [−34.26145004890831, −20.23716135493527] | inferior |
| numeric checker, favouring Nemotron | 85 | 115 | 3 | 33 | −20.0 | [−27.333333333333332, −12.666666666666666] | [−27.64179799127220, −13.14543565627338] | inferior |

The second copy changes only these values:

| Key | Value |
|---|---|
| `runs`, the entry of `haiku-1-repeat` | the four `label_counts` `null`; in `accuracy` and in each cell of `by_doc_type` and `by_question_type`, `value` `null`, `ci95` `[null, null]` and `correct` `null`, with `n` as before; `declined_rate` `null` (SPEC 17). Its other figures, `refused_rate` 1/150 included, do not need its labels and stay as above |
| `main_comparison.difference_points`, `ci95_bootstrap_points`, `ci95_tango_points` | those of the primary pairing above |
| `main_comparison.verdict`, `provisional`, `from_repeat` | `no verdict`, false and false (SPEC 13, 17) |
| `main_comparison.favouring_nemotron` | the d and the two intervals of the pairing favouring Nemotron above; `verdict` stays `inconclusive` |
| `main_comparison.grader_agreement.numeric_checker` | `difference_points` −25.0 (15 of 20 on `nemotron-off` less 20 of 20 on `haiku-1`), `ci95_points` [−46.87008776187440, −3.77654455666304], `n_a` 20, `n_b` 20, `disclosed` false: nothing is disclosed with `no verdict`, which comes before the rule on an interval that excludes 0 (SPEC 13) |
| `main_comparison.sensitivity` | unchanged: `refusals_count` `inconclusive`, since its pairing, the same as the primary one, gives `inferior` but the one favouring Nemotron does not; `numeric_checker` `inferior` |
| `main_comparison.mcnemar_p` | 1/17179869184 = 5.820766091346741e-11, from b = 0 and c = 35 of the primary pairing |
| `main_comparison.imputed_rows` | for each of the three rules, `a` as above and `b` `{"error": 6}` |
| `main_comparison.verdict_text` | `No verdict: haiku-1 has 6 rows that are errors, not run or ungraded, more than the 5 allowed.` |
| `other_comparisons` | `b` is `haiku-1` wherever it was `haiku-1-repeat`; the six without a subset keep `null` figures, and the seven subsets have the values of the table below |
| `grader_checks.numeric_agreement` | `{"value": 0.875, "ci95": [0.738878801611489, 0.945404997490546], "agree": 35, "n": 40}`, the 40 rows of `nemotron-off` and `haiku-1` |
| `grader_checks.numeric_agreement_by_run` | the entry of `haiku-1-repeat` is `{"setting": "single", "run": "haiku-1-repeat", "value": null, "ci95": [null, null], "agree": 0, "n": 0, "unparsed": 0, "ungraded": 0}`: its 20 rows are there, with no `agree`; the other two entries as above |
| `grader_checks.numeric_kappa` | 579/779 = 0.7432605905006419: p_o = 35/40 and p_e = (28 × 23 + 11 × 16 + 1 × 1) / 1,600, the grader giving 28 `correct`, 11 `incorrect` and 1 `declined`, the checker 23, 16 and 1 |
| `grader` | `grades` 291, `ungraded` 1, `max_tokens_ungraded` 1, `usd` 290 × 0.003 + 0.16784 = 1.03784 and `usd_per_grade` 1.03784 / 291 = 0.0035664604810996562 |

The subsets of the second copy pair `nemotron-off` with `haiku-1`: 65 against 90 of 112, 8 against 12 of 15, 4 against 7 of 9, 9 against 6 of 14, then 26 against 39, 30 against 38 and 30 against 38 of 50:

| `subset` | `difference_points` | `ci95_bootstrap_points` |
|---|---|---|
| `10k` | −625/28 = −22.321428571428573 | [−30.357142857142858, −15.178571428571429] |
| `10q` | −80/3 = −26.666666666666668 | [−53.333333333333336, −6.666666666666667] |
| `8k` | −100/3 = −33.333333333333336 | [−66.66666666666667, −11.11111111111111] |
| `Earnings` | 150/7 = 21.428571428571427 | [0.0, 42.857142857142854] |
| `domain-relevant` | −26.0 | [−40.0, −12.0] |
| `metrics-generated` | −16.0 | [−28.0, −4.0] |
| `novel-generated` | −16.0 | [−28.0, −4.0] |

T17.7, the fixture: T17.6's, with the files below added. Their rows take the values of T17.6's table by kind, and question i is that of T17.6.

- `results/answers/single/haiku-2.jsonl`, as `haiku-1.jsonl`: `error` for 141 to 146, and every other question `answered`, and `correct` when i mod 5 is not 0, else `incorrect`.
- `results/answers/shared/nemotron-off.jsonl` and `shared/haiku.jsonl`, whose `prompt_sha256` is the SHA-256 of `"A synthetic shared prompt for <id>."`:
  - `nemotron-off`: `error` for 23; `answered` and `incorrect` for 30, and `answered` and graded `ungraded` for 37, both with `final_answer` `"none"` and `visible_answer` `"Final answer: none"`; `answered` and graded `ungraded` for 44; every other question `answered`, and `correct` when i mod 4 is not 0, else `incorrect`.
  - `haiku`: every question `answered`, and `correct` when i mod 10 is not 0, else `incorrect`; `citations` is `[]` when i mod 25 is 0.
- `results/answers/shared/nemotron-off-meta.json`: `wall_seconds` 1800.0. There is no file under `data/runs/shared/`.
- `results/grades/grader.jsonl`: T17.6's 438 rows and one per `answered` row of the three new runs, 881 rows (438 + 144 + 149 + 150), sorted as in T17.6, with `custom_id` `<setting>__<run>__<id>`. Question 37 of `shared/nemotron-off` is `ungraded` as question 133 of `single/nemotron-off` is (2 attempts, `failures` `["max_tokens", "max_tokens"]`, tokens 2,000 and 16,384, `usd` 0.16784); its question 44 is `ungraded` with `reason` `null`, 2 attempts, `failures` `["errored", "errored"]`, tokens 0 and 0, and `usd` 0.0.
- `results/grades/numeric.jsonl`: T17.6's 60 rows and 20 for each new run, on the same questions, 120 rows sorted as in T17.6. `grader_label` is the row's grade, `null` for question 23 of `shared/nemotron-off`, which has none. `label` is the same, except that in `shared/nemotron-off` questions 23, 30 and 37 are `unparsed`, with `candidate` and `percent` `null`, 44 is `correct` and 51 `incorrect`, and that question 100 of `shared/haiku` is `correct`. `agree` is as SPEC 16 says: `null` unless both labels are `correct`, `incorrect` or `declined`.
- `results/retrieval/single.jsonl` and `shared.jsonl`, one row per question with exactly the keys of SPEC 16: `gold_pages` `[[<doc_name>, i + 1]]`; two passages, P1 and P2, each a chunk key `<doc_id>:p<page>:c0`, as `vector` `[[P1, 0.2], [P2, 0.3]]`, `fulltext` `[[P1, 0.09], [P2, 0.06]]` and `fused` `[[P1, 2/61], [P2, 2/62]]`; and the `prompt_sha256` of the setting's answer rows. In `single`, P1 lies on the gold page and P2 on page i + 2 of the same document when i mod 3 is not 0, and the two are swapped otherwise. In `shared`, P1 lies on the gold page and P2 on page i + 1 of the other document (`ACME_2022Q3_10Q` for a question on `ACME_2022_10K`, else `ACME_2022_10K`) when i is even, and the two are swapped otherwise. So a citation `[1]` is correct when i mod 3 is not 0 in `single`, and when i is even in `shared`.
- `results/retrieval/single-summary.json` and `shared-summary.json`, in the layout of SPEC 23.1 (`filings.retrieve`): `overall` is the setting's object in `retrieval` below, and so is each entry of `by_question_type` and `by_doc_type`. The figures are made up and differ from those of the rows, whose recall@10 would be 1.0: the summary copies them and computes none (SPEC 17).
- `results/grades/blind-summary.json`, as `filings.blind score` writes it: a `meta` with the keys of SPEC 16, which the summary does not read, then the keys of `blind_summary(key, owner, grader)` (SPEC 11.3, 23.1) for 48 items made up for this test, not drawn by `draw_sample`:
  - items 1 to 30, `discordant`: for questions 1, 6, 11, 12, 16, 21, 26, 31, 33, 36, 41, 46, 51, 54 and 56, in that order, the item of `nemotron-off` and then that of `haiku-1`. These are the first 15 ids of D (SPEC 11.3), with the repeat's labels for `haiku-1`;
  - items 31 to 48, `stratified`: two questions of each question type, in sorted order, for `nemotron-off` (4 and 10; 2 and 5; 3 and 9), `haiku-1` (4 and 7; 2 and 5; 3 and 9) and `haiku-2` (1 and 4; 2 and 5; 3 and 6);
  - an item's grader label is its run's grade in `grader.jsonl`, that of `haiku-1-repeat` for a `haiku-1` item (SPEC 11.3). The owner's label is the same, except at the nine items 1, 3, 5, 7, 9, 31, 32, 37 and 43, where it is `correct` if the grader's is `incorrect`, and `incorrect` otherwise. These nine are the file's `disagreements`.
- `results/grades/grader-repeat.jsonl`: one row per item, 48 rows in the layout of SPEC 16, sorted as `grader.jsonl`: `setting` `single`, `run` the item's run as `grader.jsonl` names it (`haiku-1-repeat` for a `haiku-1` item, SPEC 11.1), `custom_id` `r__single__<run>__<id>`, `label` that of the item's grade in `grader.jsonl`, and the other values of an `answered` grade row of T17.6. Three labels differ from the first grade: item 33 (`nemotron-off`, question 2) is `incorrect`, item 8 (`haiku-1-repeat`, question 12) `correct`, and item 47 (`haiku-2`, question 3) `incorrect`.
- `results/spend.jsonl`: the first ledger of T15.2, in its order, seven lines, each with `time` `"2027-01-05T00:00:00Z"` and `command` `"filings.grade"`.

The cells of `blind-summary.json`, each with `value` agree / n; `runs.haiku-2.discordant` is `null`, since `haiku-2` has no discordant item:

| Cell | `agree` / `n` | `ci95` | `kappa` |
|---|---|---|---|
| `runs.nemotron-off.discordant` | 10 / 15 | [0.4171354773851978, 0.8482367556028527] | 19/44 = 0.4318181818181818 |
| `runs.nemotron-off.stratified` | 4 / 6 | [0.29999331513839206, 0.9032285888942195] | 0.25 |
| `runs.nemotron-off.all` | 14 / 21 | [0.45373451974255247, 0.8280524739491653] | 115/262 = 0.4389312977099237 |
| `runs.haiku-1.discordant` | 15 / 15 | [0.7961166989641514, 1.0] | 1.0 |
| `runs.haiku-1.stratified` | 5 / 6 | [0.4364971778135298, 0.9699466302516934] | 4/7 = 0.5714285714285714 |
| `runs.haiku-1.all` | 20 / 21 | [0.7733063992587744, 0.9915440121901736] | 128/149 = 0.8590604026845637 |
| `runs.haiku-2.stratified` and `runs.haiku-2.all` | 5 / 6 | [0.4364971778135298, 0.9699466302516934] | 4/7 = 0.5714285714285714 |
| `pooled.discordant` | 25 / 30 | [0.6643564949358397, 0.9266345762815145] | 119/169 = 0.7041420118343196 |
| `pooled.stratified` | 14 / 18 | [0.5478541568378738, 0.9099907189139831] | 5/11 = 0.45454545454545453 |
| `pooled.all` | 39 / 48 | [0.680601328507153, 0.8980860904515235] | 251/395 = 0.6354430379746835 |

T17.7, the expected values: those of T17.6, except the ones below. `runs` holds six entries: T17.6's three, then `single/haiku-2`, `shared/nemotron-off` and `shared/haiku`, each with the `label` of its run in `config/eval.toml`. `haiku-2` has the values of T17.6's `haiku-1`, whose rows it repeats, except its citations. The shared runs:

| Key | `shared/nemotron-off` | `shared/haiku` |
|---|---|---|
| `status_counts`: `answered`, `refused`, `no_answer`, `error`, `not_run` | 149, 0, 0, 1, 0 | 150, 0, 0, 0, 0 |
| `label_counts`: `correct`, `incorrect`, `declined`, `ungraded` | 110, 37, 0, 2 | 135, 15, 0, 0 |
| `accuracy`: `correct` of 150 | 110 | 135 |
| `by_doc_type`: `correct` of 112, 15, 9 and 14 | 81, 12, 6, 11 | 101, 14, 8, 12 |
| `by_question_type`: `correct` of 50 each | 36, 37, 37 | 45, 45, 45 |
| `declined_rate`, `refused_rate` | 0.0, 0.0 | 0.0, 0.0 |
| `latency_s`: TTFA p50 and p90, total p50 and p90, n | 0.5, 0.5, 3.0, 3.0, 149 | 2.0, 2.0, 6.0, 6.0, 150 |
| `tokens_mean`: input, output | 6000.0, 250.0 | 5000.0, 800.0 |
| `cost_per_1000_usd`: `list`, `batch` | `gpu_per_1000(1800, 150)` = 1006/375 = 2.6826666666666665, from its own meta; `null` | 0.9, 0.45 |

The citations of every run (SPEC 12.3), each `{"value": k / n, "n": n}`. With the retrieval rows, `citation_correct` and `citation_correct_among_correct` are no longer `null`:

| Run | `citation_correct` | `citation_correct_among_correct` | `no_valid_citation` |
|---|---|---|---|
| `single/nemotron-off` | 93 / 141 = 0.6595744680851063 | 56 / 86 = 0.6511627906976745 | 0.0 of 141, as in T17.6 |
| `single/haiku-1` and `single/haiku-2` | 96 / 144 = 0.6666666666666666 | 77 / 115 = 0.6695652173913044 | 0.0 of 144 |
| `single/haiku-1-repeat` | 95 / 144 = 0.6597222222222222 | 77 / 112 = 0.6875 | 0.0 of 144 |
| `shared/nemotron-off` | 75 / 149 = 0.5033557046979866 | 37 / 110 = 0.33636363636363636 | 0.0 of 149 |
| `shared/haiku` | 72 / 150 = 0.48 | 60 / 135 = 0.4444444444444444 | 6 / 150 = 0.04 of 150 |

The Wilson intervals of the new cells (tolerance 1e-12), each `wilson(k, n)` of T13.1, beside those of T17.6's table:

| k / n | Interval |
|---|---|
| 110 / 150 | [0.657385499510917, 0.7976283864506474] |
| 135 / 150 | [0.8415651883318528, 0.9384586161736859] |
| 81 / 112 | [0.6340021985730062, 0.7976222000578225] |
| 101 / 112 | [0.8326536744357278, 0.9442702430997637] |
| 14 / 15 | [0.7018347012621998, 0.9881331045067314] |
| 8 / 9 | [0.565000294423344, 0.980109112361455] |
| 11 / 14 | [0.524107694133997, 0.9242861328730682] |
| 12 / 14 | [0.6005862050302965, 0.9599060787285351] |
| 36 / 50 | [0.5833487630404344, 0.8252582933408877] |
| 45 / 50 | [0.7863976856252034, 0.9565242350681096] |
| 15 / 16 | [0.7167126242970107, 0.9888806552353575] |
| 19 / 20 | [0.763868806553258, 0.9911185511992046] |
| 107 / 116 | [0.8591003375006443, 0.9586467173531092] |

The other values that change:

| Key | Value |
|---|---|
| `retrieval` | `single` and `shared`, in that order, each the `overall` of its summary file: for `single`, `recall_at_10` 0.9, `mrr_at_10` 0.7712, `recall_at` with `fused` 0.68, 0.82, 0.86 and 0.9, `vector` 0.62, 0.78, 0.84 and 0.88, and `fulltext` 0.56, 0.7, 0.74 and 0.8 (for `"1"`, `"3"`, `"5"` and `"10"`), and `n` 150; for `shared`, 0.82, 0.6371, `fused` 0.54, 0.7, 0.76 and 0.82, `vector` 0.46, 0.64, 0.72 and 0.78, `fulltext` 0.4, 0.58, 0.66 and 0.74, and `n` 150 |
| `main_comparison.grader_agreement.blind` | `difference_points` −200/7 = −28.571428571428573 (14 of 21 in `runs.nemotron-off.all` less 20 of 21 in `runs.haiku-1.all`), `ci95_points` [−50.2217968009376, −4.46477505665562] (T13.11), `n_a` 21, `n_b` 21, `disclosed` false: its interval excludes 0 |
| `main_comparison.verdict`, `provisional` | `inconclusive (grader)`, from the blind check, and false (SPEC 13); `from_repeat` stays true, and the numeric check stays disclosed |
| `main_comparison.verdict_text` | the text below |
| `other_comparisons`, the fourth entry | `haiku-2` − `haiku-1-repeat`: 115 against 112 correct, `difference_points` 2.0, `ci95_bootstrap_points` [−2.0, 6.666666666666667], and `flips` 11: questions 12, 33, 54, 77, 98, 119 and 132, `correct` in `haiku-2` and `incorrect` in the repeat, and 141, 142, 143 and 146, `error` in `haiku-2` and `correct` in the repeat |
| `other_comparisons`, the sixth entry | `shared/nemotron-off` − `shared/haiku`: 110 against 135 correct, `difference_points` −50/3 = −16.666666666666668 and `ci95_bootstrap_points` [−24.666666666666668, −9.333333333333334] |
| `grader_checks.numeric_agreement` | `{"value": 0.9224137931034483, "ci95": [0.8591003375006443, 0.9586467173531092], "agree": 107, "n": 116}`: 107/116, from the 120 rows less the four whose `agree` is `null` |
| `grader_checks.numeric_agreement_by_run` | six entries, in the order of `runs`: T17.6's three; `single/haiku-2` 20 of 20 (`value` 1.0); `shared/nemotron-off` 15 of 16 (0.9375), with `unparsed` 3 (questions 23, 30 and 37) and `ungraded` 2 (37 and 44); `shared/haiku` 19 of 20 (0.95). Each has the `ci95` of its k / n, and the others have `unparsed` and `ungraded` 0 |
| `grader_checks.numeric_kappa` | 3881/4925 = 0.7880203045685279: p_o = 107/116 and p_e = (90 × 87 + 25 × 28 + 1 × 1) / 13,456, the grader giving 90 `correct`, 25 `incorrect` and 1 `declined`, the checker 87, 28 and 1 |
| `grader_checks.blind_agreement` | `{"value": 0.8125, "ci95": [0.680601328507153, 0.8980860904515235], "agree": 39, "n": 48}`, copied from `pooled.all` |
| `grader_checks.grader_repeat_changes` | `{"changed": 3, "n": 48}` |
| `grader` | `grades` 881, `ungraded` 3, `max_tokens_ungraded` 2 (question 44's failures are `errored`), `usd` 878 × 0.003 + 2 × 0.16784 = 2.96968 and `usd_per_grade` 2.96968 / 881 = 0.003370805902383655 |
| `spend_usd` | 4.1, the total of T15.2's first ledger: 1.00, 2.50 and 0.20 settled, and 0.40 reserved and not settled |

`verdict_text` is the wording of `inconclusive (grader)` for the blind check, with the repeat ending before its full stop, and then the disclosed numeric check (SPEC 13); it is never provisional:

`Inconclusive (grader): the grader's agreement with the owner's labels differs by -28.6 points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens); its 95 % interval, [-50.2, -4.5] points, excludes 0 (from the repeat run haiku-1-repeat). The grader's agreement with the numeric checker differs by -15.0 points between the two configurations; its 95 % interval, [-38.0, 9.4] points, includes 0.`

T17.8, the faults, one change to a fixture each; question i is that of T17.6:

| Fault | Fixture and change | Message |
|---|---|---|
| a key twice in `grader.jsonl` | T17.6's, with the row of (`single`, `nemotron-off`, question 2) of `results/grades/grader.jsonl` written twice, the copy right after it | names `results/grades/grader.jsonl` and `single/nemotron-off/financebench_id_90002` |
| an answer row twice | T17.6's, with the row of question 3 of `results/answers/single/haiku-1-repeat.jsonl` written twice, the copy right after it | `results/answers/single/haiku-1-repeat.jsonl: more than one row for financebench_id_90003` |
| an answer row missing | T17.6's, with the row of question 150 taken out of `results/answers/single/haiku-1.jsonl` | `results/answers/single/haiku-1.jsonl: no row for financebench_id_90150` |
| ids not in the question list | T17.6's, with two rows added at the end of `results/answers/single/nemotron-off.jsonl`, copies of its row of question 2 with the ids `financebench_id_99999` and then `financebench_id_99998` | `results/answers/single/nemotron-off.jsonl: financebench_id_99998 is not a question of the question list`: the first in sorted order, not in file order |
| a status not of SPEC 10.3 | T17.6's, with the `status` of question 141's row of `haiku-1.jsonl` set to `"timeout"` | names `single/haiku-1`, `financebench_id_90141` and `timeout` |
| no retrieval row | T17.7's, with the row of question 5 taken out of `results/retrieval/single.jsonl` | names `single/nemotron-off`, `financebench_id_90005` and `results/retrieval/single.jsonl`, with the words `no row in` |
| another prompt hash | T17.7's, with the `prompt_sha256` of question 5's row of `results/retrieval/single.jsonl` set to 64 zeros | names the same three, with the words `prompt SHA-256` and `differs` |
| a key twice in `grader-repeat.jsonl` | T17.7's, with the row of item 35 (`nemotron-off`, question 3) of `results/grades/grader-repeat.jsonl` written twice, the copy right after it | names `results/grades/grader-repeat.jsonl` and `single/nemotron-off/financebench_id_90003` |
| a repeat grade with no first grade | T17.7's, with the `id` of the row of item 33 (`nemotron-off`, question 2) of `results/grades/grader-repeat.jsonl` set to that of question 7, which is `error` in `nemotron-off` and has no grade | names `results/grades/grader-repeat.jsonl` and `single/nemotron-off/financebench_id_90007` |

Question 5 of `nemotron-off` is `answered` and not declined, and questions 1 to 4 keep their retrieval rows, so the first run checked, `single/nemotron-off`, raises at question 5.

The order of the checks (SPEC 17), with several of the faults above at once; each step raises the fault named, and its message is matched as above:

- T17.6's, with the row of question 1 of `haiku-1.jsonl` written twice, the copy right after it, and its row of question 2 taken out: `results/answers/single/haiku-1.jsonl: more than one row for financebench_id_90001`, since the three checks of an answer file run in that order.
- T17.6's, with the key twice in `grader.jsonl`, the row of question 150 taken out of `haiku-1.jsonl`, and the `status` of question 7's row of `nemotron-off.jsonl` set to `"timeout"`: the fault of `grader.jsonl`; without it, the row missing from `haiku-1.jsonl`, though `nemotron-off` comes first in `runs`; without both, the status, naming `single/nemotron-off`, `financebench_id_90007` and `timeout`.
- T17.7's, with the retrieval row of question 5 taken out, the `status` of question 141's row of `haiku-1.jsonl` set to `"timeout"`, and the row of item 33 of `grader-repeat.jsonl` changed as above: the retrieval row of `single/nemotron-off`; without it, the status of `single/haiku-1`; without both, the row of `grader-repeat.jsonl`.
- T17.7's, with the `status` of question 141's row of `haiku-1.jsonl` set to `"timeout"`, the row of item 33 of `grader-repeat.jsonl` changed as above, and its row of item 35 written twice as above: the status of `single/haiku-1`, since step 4 comes after step 3; without it, the key twice in `grader-repeat.jsonl`, naming `single/nemotron-off/financebench_id_90003`, although the row of item 33, the 29th of the file, comes before the copy, the 31st: step 4 checks for keys twice before first grades; without the copy, the row of item 33.

T17.10, the fixture: T17.6's, with the files below added; question i is that of T17.6.

- `results/answers/single/nemotron-off-2.jsonl`: the rows of T17.6's `nemotron-off.jsonl`, except at the eight questions of the table below, whose rows take the values of T17.6's table by kind.
- `results/answers/single/nemotron-off-2-meta.json`: `wall_seconds` 3600.0, one hour. It is neither the 2700.0 of `nemotron-off`'s meta nor the 1,800 s span of T17.6's decoy, so the run's cost can come only from its own meta.
- `results/grades/grader.jsonl`: T17.6's 438 rows and one per `answered` row of `nemotron-off-2`, 585 rows (438 + 147), sorted as in T17.6, with `custom_id` `single__nemotron-off-2__<id>`. Each is written as T17.6's rows are, with the grade of the table below at its eight questions and that of `nemotron-off` elsewhere, so question 133 is `ungraded` here too.
- `results/grades/numeric.jsonl` stays as in T17.6, with no row of `nemotron-off-2`.

| Question | `nemotron-off` | `nemotron-off-2` | Flip |
|---|---|---|---|
| 1 | `answered`, `declined` | `answered`, `incorrect` | no |
| 4 | `answered`, `correct` | `answered`, `incorrect` | yes |
| 7 | `error` | `answered`, `correct` | yes |
| 10 | `answered`, `incorrect` | `answered`, `correct` | yes |
| 13 | `answered`, `correct` | `error` | yes |
| 16 | `answered`, `incorrect` | `answered`, `declined` | no |
| 26 | `answered`, `declined` | `answered`, `correct` | yes |
| 29 | `answered`, `correct` | `answered`, `declined` | yes |

All eight are `10k` questions; 1, 4, 7, 10, 13 and 16 are `domain-relevant`, and 26 and 29 `metrics-generated`. Each change has its opposite in the same two cells, so `nemotron-off-2` has every count of `nemotron-off`: 147 `answered`, 1 `no_answer` and 2 `error` rows; 86 `correct`, 54 `incorrect`, 6 `declined` and 1 `ungraded`; and the same correct counts by document type and by question type.

T17.10, the expected values: those of T17.6, except these:

| Key | Value |
|---|---|
| `runs` | four entries: `nemotron-off`, `nemotron-off-2`, `haiku-1` and `haiku-1-repeat`, in that order. `nemotron-off-2` has the `label` of `[runs.nemotron-off-2]`, which is that of `nemotron-off`, and every value of `nemotron-off` but one: in `cost_per_1000_usd`, `list` is `gpu_per_1000(3600, 150)` = 2012/375 = 5.365333333333333 (tolerance 1e-12), from its own meta, where `nemotron-off` has 4.024; `batch` is `null` and `basis` is `nemotron-off`'s |
| `other_comparisons`, the fifth entry | `nemotron-off-2` − `nemotron-off`, with `setting` `single` and `subset` `null` as in T17.6, and these figures in place of its `null` ones: 86 against 86 correct, `difference_points` 0.0, `ci95_bootstrap_points` [−3.3333333333333335, 3.3333333333333335] (tolerance 1e-12), and `flips` 6: questions 7, 10 and 26, `correct` in `nemotron-off-2` alone, and 4, 13 and 29, `correct` in `nemotron-off` alone. Questions 1 and 16 change their label but not their correct or not-correct status, so they are not flips |
| `grader` | `grades` 585, `ungraded` 2, `max_tokens_ungraded` 2, `usd` 583 × 0.003 + 2 × 0.16784 = 2.08468 and `usd_per_grade` 2.08468 / 585 = 0.0035635555555555555 |

`numeric_agreement_by_run` keeps T17.6's three entries, since `nemotron-off-2` has no row in `numeric.jsonl` (SPEC 17), and `prices` names the GPU once. Only a run's GPU cost reads its meta's `wall_seconds` (SPEC 12.6), so `nemotron-off` keeps its 4.024, from its own 2700.0, and `spend_usd` (0, the ledger total), `prices` (the GPU's price per hour, not its hours) and `grader` are T17.6's.

The copy, in which `nemotron-off-repeat` stands in for `nemotron-off`: T17.10's fixture, with two changes.

- In `grader.jsonl`, the rows of `nemotron-off` for questions 3, 8 and 18 are `ungraded` as its row of question 133 is. The run then has 6 rows `error` or `ungraded`, more than 5, so it fails at grading; only its 2 `error` rows were known when it was collected, so `nemotron-off-2` was still made (SPEC 13, 16).
- `results/answers/single/nemotron-off-repeat.jsonl`, `nemotron-off-repeat-meta.json` and 147 grade rows of `nemotron-off-repeat` (`custom_id` `single__nemotron-off-repeat__<id>`) are added: the rows, the meta and the grades of T17.6's `nemotron-off`. `grader.jsonl` has 732 rows (585 + 147).

The repeat is graded in full and did not fail (3 such rows), so it stands in. `other_comparisons` has T17.6's thirteen entries, in its order and with its figures, except that `nemotron-off-repeat` replaces `nemotron-off` as `b` of the third entry and as `a` of the seven subsets, whose figures stay those of T17.6, since the repeat has the labels of T17.6's `nemotron-off`. The fifth keeps `a` `nemotron-off-2` and `b` `nemotron-off`, with `null` figures, as in T17.6, though `nemotron-off-2` was made: the repeat ran in another server process, so the pair is not made (SPEC 13, 17).

## 18. Website export (SPEC 18)

**Written at M12** (PLAN), not at M1, in `tests/export/` (SPEC 18). These tests are written first at that stage, before the export code, once the website page is designed from real results and SPEC 18 has settled the format of the traces. They check at least:

| # | Check | Pass |
|---|---|---|
| T18.1 | the three kinds of file | validate against pydantic models of SPEC 18; `schema` is `filings-rag-mcp/site-export/1`; every unmeasured figure is `null` |
| T18.2 | the traces | exactly the three ids of T11.8; `attribution` as SPEC 18; `doc.source_url` is the question's `doc_link`; every passage's `citation_url` is `citation_url` of its document and page (T8.8), and its `on_gold_page` is right |
| T18.3 | no personal data | `title` is `null` until set; no e-mail address or home path in `site-export/` |
| T18.4 | `comparison.json` | has no passage text |
| T18.5 | the numbers: the export run on a temporary `results/` whose `summary.json` has made-up numbers, no two equal | every number (an int or float, not a bool) in `project.json` and `comparison.json` equals the value of `summary.json` that SPEC 18 maps it to: in an entry of `engines`, the same key of the entry of `runs` whose setting is `single` and whose `run` is the entry's; in `main_comparison`, `grader_checks` and `prices`, the same key; in `retrieval`, the same key of `retrieval.single`; `questions` of `comparison.json` and `dataset.questions` of `project.json`, `questions`. A number with no such value fails the test. Every number in a trace equals that of the `results/` row it comes from |

## 19. EDGAR client (SPEC 19)

| # | Check | Pass |
|---|---|---|
| T19.1 | `main(["fetch"], environ={}, opener=<a fake that records its calls>, …)`, then with `environ={"SEC_USER_AGENT": ""}` | returns 2, after an ERROR record of `filings.edgar` whose message names `SEC_USER_AGENT`; the fake opener records no call; `user_agent_from_env({})` and `user_agent_from_env({"SEC_USER_AGENT": ""})` each raise `ValueError` |
| T19.2 | `main(["fetch"], environ={"SEC_USER_AGENT": "Test Agent test@example.com"}, opener=fake, clock=…, sleep=…, now=…, rand=…, gate=GateInfo(None, "e" * 40, None, ()))`, run from a temporary folder (`monkeypatch.chdir`) that is not a git repository and has no `data/` or `results/` folder (the command makes them), with `now` fixed at 2027-02-01T12:00:00Z. The fake opener returns, for each submissions URL, the submissions fixture below with that CIK, and for each `https://www.sec.gov/Archives/` URL the HTML of T19.7 | returns 0; 6 requests, in this order for 66740, 77476 and 732712: the submissions URL (`…/CIK0000066740.json`), then `https://www.sec.gov/Archives/edgar/data/<cik>/000000000125000001/k.htm`; each request has `get_header("User-agent")` equal to the value and `get_header("Accept-encoding")` equal to `gzip, deflate`. Neither the value nor its e-mail address on its own, `test@example.com`, appears anywhere else: not in captured stdout or stderr, not in log records, and not in any file under the temporary folder, `results/edgar-demo.json` included. That file's `meta` has the keys of SPEC 16's first table, with `command` `["filings.edgar", "fetch"]`, `head` `"e" * 40` and `freeze_commit` `null`, and its `fetches` are the 6 requests in order |
| T19.3 | 5 calls of `get`, with a fake clock that starts at 0, that the fake `sleep` advances by its argument and that the fake opener advances by 0.1 s per call, and with `now` fixed at 2027-02-01T12:00:00Z, outside the window of SPEC 19 | the opener is called at 0, 0.5, 1.0, 1.5 and 2.0, and the sleeps are 0.4 each, four of them (tolerance 1e-9) |
| T19.4 | a fake opener that raises `HTTPError` 403, with `now` at 2027-02-01T12:00:00Z and `stop_file` in a folder that does not exist yet; then `get` of another URL at 12:09:59 and at 12:10:00, by the same client and by a new `EdgarClient` with the same `stop_file` | the first `get` raises `EdgarStopped` after one call of the opener, with no retry and no backoff sleep; `stop_file` holds `2027-02-01T12:00:00Z` on its first line and the URL on its second. At 12:09:59 both clients raise `EdgarStopped` without calling the opener; at 12:10:00 the opener is called |
| T19.5 | with `rand` returning 0.5, the clock of T19.3 and `now` fixed at 2027-02-01T12:00:00Z, a fake opener that raises `HTTPError` 429 with `Retry-After: 3`, then returns 200; one that raises 500, then returns 200; one that raises 404 | the 429: the sleeps are exactly `[3.0]`, the opener is called twice, and the body is returned; the 500: sleeps `[0.5]` (`retry_delay(0, 0.5)`), two calls; the 404: raises the `HTTPError` 404 after one call, with no sleep |
| T19.6 | `check_window` (instants in UTC) | 2027-01-09T23:59:59Z allowed; 2027-01-10T00:00:00Z refused (10 January in UTC, 9 January in New York); 2027-01-10T04:59:59Z refused; 2027-01-19T00:00:00Z refused (19 January in UTC, 18 January in New York); 2027-01-19T04:59:59Z refused; 2027-01-19T05:00:00Z allowed |
| T19.7 | `split_html_pages` on the fixture below, and on the three documents after it | `["Page one text.", "Page two text.\na b", "Page three."]`; a document with no page break raises `ValueError`; each of the three documents gives the list shown with it |
| T19.8 | the network guard | `socket.create_connection(("example.com", 80))` and `socket.create_connection(("192.0.2.1", 80))` (a documentation address, RFC 5737) inside a test fail with the guard's error; a connection to a listening socket on 127.0.0.1 in the same test works; the guard holds in every test, whatever its marks and the run's `-m` |
| T19.9 | `get`, with `now` fixed at 2027-02-01T12:00:00Z, through a fake opener whose response has `Content-Encoding: gzip` and the body `gzip.compress(b"<html>a</html>")`; one with `deflate` and `zlib.compress` of the same bytes; one with `br`. Then `fetch_demo(client, out_dir, results, gate=GateInfo(None, "e" * 40, None, ()))`, in a temporary folder that is not a git repository, with the gzip one as the primary document, and with neither `out_dir` nor the folder of `results` made beforehand | `Fetched.body` is `b"<html>a</html>"`, `size` 14, `sha256` the lowercase hex digest `hashlib.sha256(b"<html>a</html>").hexdigest()` of the 14 decompressed bytes, `content_encoding` as received; `br` raises `ValueError`. The file `fetch_demo` stores holds the 14 bytes, and its entry in `results/edgar-demo.json` has that size, SHA-256 and encoding |

T19.2, the submissions fixture, made up, with `<cik>` the company's CIK as a string:

```json
{"cik": "<cik>", "name": "Company <cik>", "filings": {"recent": {
  "accessionNumber": ["0000000001-25-000002", "0000000001-25-000001"], "form": ["10-Q", "10-K"],
  "primaryDocument": ["q.htm", "k.htm"], "filingDate": ["2025-04-25", "2025-02-06"]}}}
```

T19.7 fixture:

```html
<html><head><title>T</title><style>p{}</style></head><body>
<div style="display:none"><ix:header>hidden</ix:header></div>
<p>Page one text.</p>
<hr style="page-break-after: always"/>
<p>Page <b>two</b>   text.</p><table><tr><td>a</td><td>b</td></tr></table>
<div style="page-break-before:always"><p>Page three.</p></div>
<script>var x = 1;</script>
</body></html>
```

T19.7, three more documents, each a Python string, with the pages that `split_html_pages` gives (SPEC 19, Pages and Text):

- `'<p>A&nbsp;&nbsp;B&emsp;\tC</p><hr style="page-break-after: always"/><p>D</p>'` gives `["A B C", "D"]`. The two no-break spaces are one run of `\s`, and so are the em space and the tab: each run becomes one space. Collapsing ASCII whitespace alone would leave two spaces in each place, since section 3.2 turns each no-break or em space into a space.
- `'<p>A</p><div style="display:none">hidden<hr style="page-break-after: always"/></div><p>B</p>'` gives `["A", "B"]`: the break inside the hidden element counts, and the element's text is left out.
- `'<hr style="page-break-after: always"/><p>A</p><hr style="page-break-after: always"/><hr style="page-break-after: always"/><p>B</p><hr style="page-break-after: always"/>'` gives `["", "A", "", "B", ""]`: four breaks make five pages, and the empty first, middle and last pages are kept.

## 20. Backoff helper (SPEC 20)

T20.1, `retry_delay` (tolerance 1e-12):

| attempt, u | Delay |
|---|---|
| 0, 0.5 | 0.5 |
| 1, 0.5 | 1.0 |
| 3, 0.25 | 2.0 |
| 6, 0.5 | 30.0 |
| 9, 0.999 | 59.94 |

T20.2, `parse_retry_after` with now = 2026-10-21T07:27:30Z:

| Value | Result |
|---|---|
| `"120"` | 120.0 |
| `"1.5"` | 1.5 |
| `"Wed, 21 Oct 2026 07:28:00 GMT"` | 30.0 |
| `"Wed, 21 Oct 2026 07:27:00 GMT"` | 0.0 |
| `"soon"` | `None` (the computed delay is used) |

| # | Check | Pass |
|---|---|---|
| T20.3 | `is_retryable_status` | true for 408, 429, 500, 502, 503, 504, 529; false for 400, 401, 403, 404, 413, 422 |
| T20.4 | a function that always gets 503, with `max_attempts=6` and u fixed at 0.5 | called 6 times; sleeps 0.5, 1.0, 2.0, 4.0, 8.0; then raises the last error |
| T20.5 | a function that always fails with status 429 and `Retry-After: 301`, with `max_attempts=6` | called once; raises `RetryAfterError` with the message exactly `Retry-After of 301 s is above 300 s`, whose `__cause__` is the 429; no sleep |
| T20.6 | `acall_with_backoff` | T20.4 and T20.5 hold for it too |
| T20.7 | the log records of T20.4 (`caplog`); then the same with a `ConnectionError` in place of the 503 | five WARNING records of `filings.backoff`, exactly `retry 1 of 5: status 503, waiting 0.50 s`, `retry 2 of 5: status 503, waiting 1.00 s`, `retry 3 of 5: status 503, waiting 2.00 s`, `retry 4 of 5: status 503, waiting 4.00 s` and `retry 5 of 5: status 503, waiting 8.00 s`, and no record that holds a header's name or value; then the first record is `retry 1 of 5: network error, waiting 0.50 s` |
| T20.8 | `http_failure` and `claude_failure` on one exception of each row of SPEC 23.4, including `APIStatusError` at status 200 with each of the types `overloaded_error`, `api_error`, `rate_limit_error`, `timeout_error` and `invalid_request_error` | the `Failure` of that row, which for the network rows is `Failure(None, None, True)`; through `call_with_backoff` with `max_attempts=6`, the `invalid_request_error` one is called once and re-raised, and the `overloaded_error` one six times |

## 21. Development set (SPEC 21)

| # | Check | Pass |
|---|---|---|
| T21.1 | `dev/questions.jsonl` and `dev/dropped.json` | every item has the fields of SPEC 21; the `doc_id` values are the 6 documents; at most 5 per document; at least 10 items have `answer_kind` `number`; `dev/dropped.json` has exactly the key `dropped`, a list of `dev_id`s in order, none of which is in `dev/questions.jsonl`; the items' ids and the dropped ids together are exactly `dev-01` to `dev-30` |
| T21.2 (data) | the quotes | each quote's `alnum_stream` is not empty, and is found within the `alnum_stream` of its page (SPEC 21) |
| T21.3 (data) | overlap with the test set | for every development question and every FinanceBench question, the 3-word shingle containment of either in the other is below 0.5. The test prints ids and scores only (for each development question, the FinanceBench id with the highest containment, and that score), never the text of a question, and writes no file |

## H. Repository hygiene

| # | Check | Pass |
|---|---|---|
| H1 | wording in tracked files (except `docs/AGENT-WORKFLOW.md`, `CLAUDE.md`, which is addressed to coding agents, and the test's own pattern file) | none of the patterns in `tests/test_hygiene.py` match. They cover claims about how the code was produced, and are written with character classes, so the file does not contain the phrases. `git log` has no `Co-Authored-By` line |
| H2 | personal data and secrets | no home path (the pattern `/(Users\|home)/[A-Za-z0-9._-]+/`, with the bar escaped for this table, which does not match its own text here), no e-mail address other than `test@example.com`, which any file may contain, no API-key pattern; `git ls-files` lists nothing under `data/`, `models/` or `private/`, and no `.env` |
| H3 | lint | `ruff check` and `ruff format --check` are clean |
| H4 (data) | FinanceBench text in the committed files outside `results/` (`git ls-files`), with the method of `docs/checks/committed_text.py`. Every text, whether a question, an answer or a file, is first normalised: each run of whitespace (Python's `\s+`) becomes one space, the ends are stripped, and the text is put in lower case. A word is then what lies between two spaces, and a 6-word run is 6 consecutive words. A file that is not UTF-8 is skipped | no question's text, no 6-word run of a question or of a reference answer, and no whole reference answer of 8 or more characters (counted after normalising) in any file. The test prints ids and paths only. `results/` is left out by design: from M5 on it holds model answers, which can hold FinanceBench text, so the same method over every tracked file is expected to find matches there (SPEC 14, "Matches under `results/`"); this test, outside `results/`, must stay clean |
| H5 | the pins in `config/eval.toml`, which repeat SPEC 1 | every value of `[sources]`, the `model` and `revision` of `[embed]`, and the `version`, `env`, `model_dir`, `model_repo`, `model_revision` and `model_pins` of `[vllm]` appears verbatim in SPEC 1: the text of `docs/SPEC.md` from its heading `## 1. Sources and pins` to the next heading that starts with `## ` |
| H6 | imports of the website export (SPEC 14, 18): every `.py` file under the frozen paths, read with `ast` | no `import export` or `import export.<module>`, no `from export import …` or `from export.<module> import …`, and no call of `importlib.import_module` or `__import__` whose first argument is the string `"export"` or starts with `"export."`. Run on a temporary folder whose `filings/x.py` holds `from export import website`, the check reports `filings/x.py` |
| H7 | the planted patches (TESTING P) | `tests/planted/` holds exactly `P1.patch` to `P33.patch`, one for each row of P, and nothing else, counting only what git sees there, the paths that `git ls-files --cached --others --exclude-standard -- tests/planted/` lists, so that a file `.gitignore` excludes, such as Finder's `.DS_Store`, does not count: no other file, a hidden one included, and no file in a folder below. An empty folder below is not counted either, since git lists files only and cannot see it. The first line of each, up to its first `\n`, is exactly `Tests:` followed by at least one node id, each after one space, of the form `tests/<file>.py::<function>`, where `tests/<file>.py` is tracked and defines `<function>` at its top level (read with `ast`); a first line that ends in a carriage return, as in a file with `\r\n` line ends, fails. By the test names (above), every function is a test of one of the row's "Must fail" entries, and every entry has at least one function; an entry with a part, such as T11.5 (d), is matched only by the functions of that part. No `diff --git` line of the patch names a file under `tests/`, and `git apply --check` accepts the patch |
| H8 | `results/planted.txt` (TESTING P); skipped, with the reason, while the file does not exist | one line for each patch of `tests/planted/`, in the order of n: `P<n> caught with=1 after=0` and the node ids of the patch's first line, in its order, each after one space; then the last line `<m> of <m> caught`, where m is the number of patches; nothing else, and every line ends with `\n` |

## P. Planted bugs (mutation check)

`scripts/planted.sh` checks that the tests catch each planted bug below. M2 writes it and the patches; the run that counts is made at the end of M3 (PLAN). Every planted bug must be caught. A bug that is not caught means a test is too weak: the test is fixed, not the patch.

- **Patches.** Bug Pn is the patch `tests/planted/P<n>.patch`, with n written without leading zeros, and the folder holds nothing else. Its first line is `Tests:` followed by the pytest node ids of the tests that must catch it, each after one space, for example `Tests: tests/test_search.py::test_t7_1_rrf_two_lists`. A node id is a test file and a test function, without parameters, so that every case of the function runs; the functions are those of the row's "Must fail" column (H7). The rest of the file is a diff for `git apply`, which skips the first line as it skips any text before the first `diff` line.
- **Start.** The script runs from the repository root and takes no argument. Before it applies anything, it exits with status 2, writing the reason to stderr, when it is given an argument, when the tree is not clean, or when `tests/planted/` holds no patch, a file named otherwise, or a patch whose first line is not as above. The tree is clean when `git status --porcelain --untracked-files=all -- . ':(exclude)results/planted.txt'` prints nothing.
- **Each patch**, in the order of n:
  1. If `git apply --check` refuses it, its outcome is `unapplied`, and its tests are not run.
  2. Otherwise `git apply` applies it, and `uv run pytest -q <node ids>` runs its tests: `with` is pytest's exit status.
  3. `git apply -R` reverses it, and the same command runs the tests again: `after` is their status. If reversing fails, or the tree is not clean once the patch is reversed, the script writes so to stderr, naming the patch, and exits with status 1.
- **Caught.** A bug is caught when `with` is 1, a named test having failed with the patch applied, and `after` is 0, the named tests all passing once it is reversed. Any other pair is `missed`. A skipped test does not fail, so a bug whose tests are all skipped is missed; and a status other than 1, such as that of tests that cannot be collected (a broken import, or a node id that does not exist), is not a catch.
- **Restoring the tree.** A trap on `EXIT` reverses, with `git apply -R`, a patch that is applied and not yet reversed, and traps on `HUP`, `INT` and `TERM` exit with status 1, which runs it. So the tree is restored however the script ends: at its end, on an error, or when it is interrupted. Only a `SIGKILL`, which no trap sees, can leave a patch applied; the next run then finds the tree not clean and exits with status 2.
- **`results/planted.txt`**, which has no meta (SPEC 16). The script empties it, creating `results/` if needed, before the first patch. It adds each patch's line once that patch is done, and the last line once every patch is done, so a run that stops early leaves no last line. The file is UTF-8, each line ends with `\n`, and its lines are:

  ```text
  P<n> <outcome> with=<status> after=<status> <node id> [<node id> …]
  <k> of <m> caught
  ```

  `<outcome>` is `caught`, `missed` or `unapplied`; `<status>` is pytest's exit status, or `-` for a run not made (both, for `unapplied`); the node ids are those of the patch's first line, in its order, each after one space; k is the number of `caught` lines and m the number of patches. For example, for three patches of which one is caught:

  ```text
  P1 caught with=1 after=0 tests/test_search.py::test_t7_1_rrf_two_lists
  P2 missed with=0 after=0 tests/test_data.py::test_t1_3_load_questions_synthetic_row
  P3 unapplied with=- after=- tests/test_chunk.py::test_t4_1_window_bounds
  1 of 3 caught
  ```

- **Exit status.** 0 when every bug is caught; 1 when one is missed or unapplied, when the tree could not be restored, or when the script is interrupted; 2 as above.
- **The database.** P4 and P15 are caught by `db` tests (T6.1, T6.4 and T7.7), which are skipped while PostgreSQL is down. The run that counts is therefore made with the database up, at the end of PLAN M3, and H8 checks its file.

| # | Planted bug | Must fail |
|---|---|---|
| P1 | RRF ranks counted from 0 | T7.1 |
| P2 | gold page = `evidence_page_num`, without + 1 | T1.3 |
| P3 | stride 384 (no overlap) | T4.1 |
| P4 | full-text query joined with AND | T6.1 |
| P5 | the numeric checker without the bare-year rule | T11.5 (d) |
| P6 | Wilson with z = 1.96 | T13.1 |
| P7 | bootstrap that draws a and b independently | T13.3 |
| P8 | verdict with L ≥ −10 for passes | T13.4 |
| P9 | `temperature=0` added to the Claude request | T10.1 |
| P10 | 403 retried, by the helper and by the EDGAR client, whose attempt passes the 403 to the helper instead of raising `EdgarStopped` | T20.3, T19.4 |
| P11 | the EDGAR client logs its user agent | T19.2 |
| P12 | `visible_answer` takes the text after the first `</think>` | T10.8 |
| P13 | `nemotron-on` sent with temperature 0 | T10.6 |
| P14 | `citation_correct` ignores the page | T12.3 |
| P15 | chunk order by the database's default collation instead of code points | T6.4, T7.7 |
| P16 | `clean_page_text` maps U+0002 to nothing | T3.1 |
| P17 | the verdict ignores the Tango interval | T13.4 |
| P18 | the primary imputation counts a `haiku-1` refusal as not correct | T13.5 |
| P19 | the stratified draw does not leave out the ids drawn as discordant | T11.7 |
| P20 | the gate ignores untracked files | T14.3 |
| P21 | the budget reserves a request only after sending it | T15.4 |
| P22 | the DSN guard accepts port 5432 | T2.1 |
| P23 | the EDGAR window checks only the New York date | T19.6 |
| P24 | the development loader adds 1 to the pages | T1.6 |
| P25 | a refusal keeps the text streamed before it | T10.15 |
| P26 | the page link is built on `doc_link` | T8.8 |
| P27 | an `error` event in the middle of a Claude stream is never retried | T10.5, T20.8 |
| P28 | `verify_host` does not check the vLLM environment | T14.11 |
| P29 | `inferior` is reported from the primary verdict alone, without the imputation favouring Nemotron | T13.9 |
| P30 | the grader rule fires when \|d\| is more than 10 points, whatever the interval | T13.9 |
| P31 | the ledger settles only the last attempt of a request | T15.5 |
| P32 | a batch that does not fit the budget with none in flight stops grading instead of shrinking | T11.12 |
| P33 | `filings/summary.py` imports `export.website` | H6 |
