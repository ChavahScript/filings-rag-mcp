# Log

What was run, with the command and the result. Entries are in date order, and times are UTC. A number here stands next to its command, or points to the section of [DATA.md](docs/DATA.md) that gives the command.

## 2026-12-15: Specification (PLAN M0)

**Written:**

- [SPEC](docs/SPEC.md), [TESTING](docs/TESTING.md), [DATA](docs/DATA.md) and [PLAN](docs/PLAN.md);
- README, CLAUDE.md, this log and the skeleton of [AGENT-WORKFLOW](docs/AGENT-WORKFLOW.md);
- `pyproject.toml` with `uv.lock`, `.python-version`, `.gitignore` and `.env.example`;
- `pins/financebench.sha256` and the data checks in `docs/checks/`.

**Not run:** no retrieval, no model, no container, no GPU session, no Anthropic API call and no SEC request. No FinanceBench question was retrieved or answered, and no code exists yet.

### Lookups

These were read over the network to fix the pins and the calls of SPEC. Only the values quoted in SPEC 1 and DATA went into the repository.

- **Hugging Face API:**
  - the dataset `PatronusAI/financebench`: revision, files, sizes and blob ids;
  - `BAAI/bge-base-en-v1.5`: revision, file sizes and hashes;
  - the model card and `tokenizer_config.json` of `nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8` at the pinned revision, for the sampling settings and the chat template of SPEC 10.1.
- **GitHub API:** the head commit of `patronus-ai/financebench`, its recursive tree (not truncated), and its README, which calls `evidence_page_num` zero-indexed.
- **PyPI JSON:** version, Python requirement, macOS arm64 wheels and license of every package in `pyproject.toml`, and of pypdf and cryptography; the `mcp` package description, for the server API of SPEC 8.
- **The `anthropic` SDK documentation**, for the requests of SPEC 10.2 and 11.1.

### Data

The full commands are in DATA.md. Each check script also gives its command in its first lines.

1. **Question file.** It was taken from a copy downloaded earlier the same day.
   - `shasum -a 256 -c pins/financebench.sha256` passes for it (first line).
   - Its git blob SHA-1 equals the file's id in the Hugging Face tree.
2. **The 84 PDFs.** The loop in DATA ("FinanceBench PDFs") fetched them one after another in 38 s, 165,527,662 bytes in all.
   - `uv run --no-project --python 3.13 python -I docs/checks/pdf_files.py <tree.json> data/financebench/financebench_merged.jsonl data/financebench/pdfs`: size, git blob SHA-1 and the `%PDF-` header match the tree for 84 of 84 files.
   - `shasum -a 256 -c pins/financebench.sha256`: 85 OK (the question file and the 84 PDFs).
3. **Page numbering and evidence text.**
   - **First run: failed.** `docs/checks/evidence_pages.py` stopped with `DependencyError: cryptography>=3.1 is required for AES algorithm`. pypdf needs `cryptography` for AES, and 39 of the 84 files are encrypted with an empty user password.
   - **Second run**, at 07:24:31Z, took 251.5 s and wrote `docs/checks/evidence_pages.json`:

     ```sh
     uv run --no-project --python 3.13 --with pypdfium2==5.15.2 --with pypdf==7.4.0 \
       --with cryptography==51.0.1 python -I docs/checks/evidence_pages.py \
       data/financebench/financebench_merged.jsonl data/financebench/pdfs docs/checks/evidence_pages.json
     ```

   - **Page numbering.** For 189 of 189 evidence items, the best-matching page is the 0-based one, with both parsers and no ties. So gold page = `evidence_page_num` + 1 (SPEC 3.1).
   - **Evidence text.** As letters and digits, it is found on its 0-based page for 188 of 189 items. The other one, `financebench_id_01198`, has 96 % of its 3-word shingles there.
   - **Shingle coverage:** 147 items at 1.0, 28 in [0.9, 1.0), 9 in [0.5, 0.9) and 5 below 0.5.
4. **Question profile.** Run at 08:02:15Z:

   ```sh
   uv run --no-project --python 3.13 python -I docs/checks/questions_profile.py \
     data/financebench/financebench_merged.jsonl docs/checks/questions_profile.json
   ```

   It found 150 questions about 84 documents of 32 companies, 189 evidence items and 52 single-number answers. The SHA-256 of the question list is `9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693`.
5. **PDFium characters.** Run at 08:02:42Z, 23.4 s:

   ```sh
   uv run --no-project --python 3.13 --with pypdfium2==5.15.2 python -I \
     docs/checks/pdf_chars.py data/financebench/pdfs docs/checks/pdf_chars.json
   ```

   These counts are what SPEC 3.2 rests on:
   - 445,739 `\r\n`;
   - 2,277 × U+0002, always after a letter, where the PDF has a hyphen;
   - 310 private-use characters;
   - 584,503 no-break spaces.
6. **Free disk.** `df -h /System/Volumes/Data`: 56 GiB.

### Lint, and the checks run again

- **The first `uv run ruff check`** reported 9 × E501 (line too long) and 4 × B023 (a loop variable inside a lambda) in `docs/checks/`.
  - They were fixed with `uv run ruff format docs/checks/`, and by binding the loop variables of the two lambdas in `evidence_pages.py` as default arguments.
  - ruff 0.17.7 also formats the Python code blocks of Markdown files. `uv run ruff format docs/SPEC.md` changed the spacing before two comments.
- **Both PDF checks were run again**, to show that these changes alter no result:
  - `pdf_files.py` printed the same output.
  - `evidence_pages.py` ran again at 08:10:54Z, taking 290.9 s, and wrote to a file outside the repository. Its `summary`, `docs` and `items` equal those of `docs/checks/evidence_pages.json`. Only `meta` differs: the time, the duration and the output path. The committed file is the one from 07:24:31Z.
- **Now:** `uv run ruff check` gives "All checks passed!", and `uv run ruff format --check` gives "12 files already formatted": the 4 check scripts and the 8 Markdown files.

### Environment

- uv 0.13.8, and CPython 3.13.18 managed by uv.
- `uv lock` resolved 60 packages, and `uv sync --locked` installed them on macOS arm64.
- **No tests exist yet** (PLAN M1), so `uv run pytest -q` stops at start-up with exit 1.
  - The cause is `PytestConfigWarning: No files were found in testpaths`, which `filterwarnings = ["error"]` in `pyproject.toml` turns into an error.
  - The `tests/` folder of M1 removes the cause.

### Expected values

Every expected value in TESTING was computed twice, by two methods, and the two agreed in every case. TESTING ("How the expected values were made") lists the methods. One example: the bootstrap interval of T13.3 came once from numpy's vectorised computation, and once from a plain loop over the same index rows, with exact fractions and its own quantile code. The scripts are kept outside the repository.

### Choices made in this stage

The reasons are in the SPEC sections named.

- **Gold page** = `evidence_page_num` + 1, as measured above (3.1).
- **Text cleaning** follows the character count above (3.2).
- **Retrieval** (6 and 7):
  - exact vector search, with no approximate index;
  - a full-text query that joins the question's words with OR;
  - RRF with k = 60, at depth 50, giving 10 passages.
- **The shared setting** runs only `nemotron-off` and Haiku (0, 15).
- **vLLM** (10.1):
  - `--max-model-len 32768`, which covers the prompt plus 16,384 tokens with reasoning on;
  - `--max-num-seqs 8`, the fixed concurrency.
- **The Nemotron client runs on the GPU host**, next to the server, because nothing may be tunnelled or forwarded. Latency is therefore measured in two places (0, 10.1).
- **Claude engines** (10.2):
  - effort `medium`, no system prompt, no sampling settings and no prefill;
  - no fallback model, so every answer comes from the model named.
- **The grader** is Claude Opus 5.5 at effort `high`, with a JSON schema for its output (11.1).
- **The numeric checker** reads numbers word by word, with scale words and percentages (11.2).
- **The decision rule** (13):
  - a paired bootstrap percentile interval, with B = 100,000 and seed 20261215;
  - exact McNemar for information only;
  - errors count against Nemotron and in favour of Haiku.
- **An optional repeat**, `nemotron-off-2`, runs only if the GPU session has time (15).
- **The database** uses `trust` authentication on 127.0.0.1:5435, so `.env` holds only `SEC_USER_AGENT` (2).
- **Budget and stop lines** (15):
  - the API estimate is about $50, with a cap of $100;
  - the GPU stop line is 2 hours, with a fixed order for dropping runs.

### Commits

In order:

1. Add repository settings and pinned environment
2. Pin the FinanceBench question file and PDFs
3. Add the data checks of the FinanceBench file and PDFs
4. Add the specification
5. Add the test list with expected values
6. Add data sources, pins and check results
7. Add the plan and the workflow skeleton
8. Add README and CLAUDE.md
9. Add the log of the specification stage (this file)
