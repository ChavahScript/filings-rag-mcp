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

## 2026-12-15: Review and fixes

An independent review of the specification found 4 blocking findings, 15 that should be fixed and 6 minor ones. This pass fixed all 25, in the commits listed below. The decisions taken on the judgment calls are listed after the checks.

**Not run:** no retrieval, no model, no container, no GPU session, no ssh, no Anthropic API call and no SEC request. No test question has been retrieved, answered or graded.

**Test-set exposure** (SPEC 0). The question profile, the scale phrases and the numeric checker of SPEC 11.2, and the choice of the 52 single-number questions, were written with the 150 test questions and their reference answers in view. The data checks in `docs/checks/` read them. No retrieval, engine or grader run has used a test question. The numeric examples of TESTING T10.9 and T11.5 were real reference answers; they are now synthetic, in the same shapes (NOTICE).

### Sources read

- **vLLM** on GitHub at the tag v0.35.0 (commit `4cc0dd4cb95e7cbe783e2532778520cfda95b914`): `vllm/entrypoints/serve/tokenize/api_router.py`, `protocol.py` and `serving.py`, for the `/tokenize` request and answer of SPEC 10.1.
- **AWS's price list** for EC2 on demand, the file behind the EC2 on-demand price page: `https://b0.p.awsstatic.com/pricing/2.0/meteredUnitMaps/ec2/USD/current/ec2-ondemand-without-sec-sel/US%20East%20(N.%20Virginia)/Linux/index.json`, gzip-compressed JSON, read on 2026-12-15. Its `manifest.hawkFilePublicationDate` is 2026-12-14T21:59:58Z. The entry "g6 xlarge US East N. Virginia Linux" has `rateCode` `TPKUC6XYSUQ3VFK2.JRTCKXETXF.6YS6EN2CT7`, `price` 0.8048000000, 4 vCPU and 16 GiB (SPEC 1).
- **Installed packages**, read in the project's environment:
  - `mcp` 2.3.0: `MCPServer`, `run(transport="stdio")`, `@mcp.tool(annotations=…)`, `Client` and `StdioServerParameters` (SPEC 8, T8.5);
  - `anthropic` 2.21.0: the raw stream events, `RefusalStopDetails`, the Message Batches methods and result types, and how a stream's `error` event is raised (SPEC 10.2, 11.1, 23.4);
  - pytest 9.2.0: a `-m` on the command line replaces the one in `addopts`, checked with a throwaway test outside the repository (TESTING, "Harness").
- **Claude prices:** the Claude API reference used here, whose price table is dated 2026-11-03 (SPEC 1).
- **The block figures of SPEC 10.1** ("Memory") come from a start-up log of this checkpoint on the GPU host, written on 2026-12-14 under vLLM 0.35.0, with `--max-model-len 4096`, `--max-num-seqs 64` and the other flags of SPEC 10.1. Its lines: "Setting attention block size to 1344 tokens", KV-cache group sizes (4096 ×7, 1344), "424 KV cache blocks (8.7 GiB) fit within the requested 19.88 GiB", "GPU KV cache size: 157,882 tokens, Maximum concurrency for 4,096 tokens per request: 38.55x" and "Extended KV cache to 424 blocks (8.70 GiB)".
- **The Mac:** `sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize` printed `Apple M5`, `10` and `17179869184` (SPEC 2).

### Data checks

1. **Where `doc_link` points**, at 09:26:00Z:

   ```sh
   uv run --no-project --python 3.13 python -I docs/checks/doc_links.py \
     data/financebench/financebench_merged.jsonl docs/checks/doc_links.json
   ```

   Each of the 84 documents has one `doc_link`. By the form of the URL, with nothing fetched: 63 end in `.pdf`, 4 are Adobe viewer pages and 17 are other pages. So SPEC 8 links pages to the pinned GitHub copy of each PDF.
2. **FinanceBench text in the repository:**

   ```sh
   uv run --no-project --python 3.13 python -I docs/checks/committed_text.py \
     data/financebench/financebench_merged.jsonl $(git ls-files)
   ```

   - A first version, kept outside the repository, found 8 reference answers of 4 to 9 characters, all in the examples of T10.9 and T11.5. Those examples were then replaced.
   - After that it found no question text and no 6-word run of a question or of an answer anywhere. The only answers still found were numbers of 4 characters that occur by chance: a price, a figure in a test table, and version numbers in `uv.lock`.
   - The committed check, run at the end of this pass over every tracked file, found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more. It prints ids and paths only.

### Expected values

Every new expected value was computed twice, by two methods, and the two agreed in every case. These are T10.9, T11.5 (b), (d) and (e), T11.7, T11.9, the new rows of T12.5, T13.4, T13.8, T13.9, T15.1 to T15.3 and T19.6. Two examples:

- the Tango interval of T13.8 was found once by bisection in floating point, and once by regula falsi in 60-digit decimals;
- the blind draw of T11.7 came once from `random.sample`, and once from a rewrite of its algorithm on `getrandbits`.

The scripts are kept outside the repository.

### Checks

- `uv run ruff check`: "All checks passed!".
- `uv run ruff format --check`: "14 files already formatted".
- `uv lock --check`: 60 packages resolved, the lock unchanged.
- `uv run pytest -q` still stops with exit 1, because no `tests/` folder exists yet. M1's first commit adds `tests/conftest.py` (PLAN M1).

### Decisions on the judgment calls

- The grader runs through the Message Batches API; the engines run live (SPEC 11.1).
- The blind check has 60 labels: 30 from the answers on which `nemotron-off` and `haiku-1` disagree, and 30 stratified (SPEC 11.3).
- The primary verdict is the conservative one: Haiku's refusals and empty answers count as correct, and Nemotron's errors as wrong. The sensitivity verdict "refusals count" counts Haiku's refusals and empty answers as wrong (SPEC 13).
- No extra Haiku run without thinking (SPEC 0, PLAN "Not done").
- The GPU stays at stock clocks, never locked (SPEC 10.1).
- CLAUDE.md keeps its title, and is exempt from the wording rule (CLAUDE.md, TESTING H1).
- Publishing on the owner's own website counts as non-commercial use, pending the owner's confirmation (NOTICE, PLAN to-do 6). The owner confirmed on 2026-12-15 that the website is non-commercial (the sixth fix pass, below).
- `uv` runs this repository's code everywhere, the GPU host included; vLLM runs from the host's pinned environment (CLAUDE.md).
- pytest exiting with 1 is expected until M1's first commit (PLAN M1).

### Commits

In order:

1. Settle the stdio call of the MCP server and the /tokenize format of vLLM 0.35.0
2. Define the freeze commit, the gate over the frozen paths and the run packet
3. Deselect api and gpu tests by default and state when the network guard is lifted
4. Keep unfinished runs from deciding the verdict, and add a spend ledger
5. Validate the grader against both main runs, add the Tango interval, and name both configurations
6. Grade through the Message Batches API, price cache tokens per model, and redo the estimate
7. Keep the GPU at stock clocks, record them, and say the latencies are not head-to-head
8. Fix the reading of Claude answers, the development pages, the DSN guard and the EDGAR window
9. Add NOTICE, link pages to the pinned PDFs, and keep FinanceBench question and answer text out of the repository
10. State the wording rule and its exceptions, allow ssh and rsync to the GPU host only, and say what M1 commits first
11. Give the sources of the planning figures, relabel the hygiene and planted-bug sections, and settle ties and escapes in the tests
12. Complete the published interface: every name the tests call, the schema, the eval.toml layout and the retry classifiers
13. Add the log of the review and its fixes (this entry)
14. Write the home-path rule of H2 as a pattern that does not match its own text
15. Escape the bar in the H2 pattern so the table keeps its columns
16. Complete the list of commits in the log

## 2026-12-15: Second review and fixes

A second review of the specification found 21 of the 25 earlier findings resolved and 2 of the blocking ones only partly resolved. It found 8 new gaps that would leave a test writer guessing at M1 (B1 to B8), 7 other findings (N1 to N7) and 12 minor ones, and its two open questions were decided. This pass fixed all of them, in the commits listed at the end; none was waived.

**Not run:** no retrieval, no model, no container, no GPU session, no ssh, no AWS command, no Anthropic API call, no SEC request and no other network call. No test question has been retrieved, answered or graded.

### What changed

The numbers in brackets are those of the commit list below.

- **B1, with N7.** `config/freeze.json` has a defined layout (SPEC 14). Its hashes are split: the ten files of `mac_files` are checked on the Mac by the gate, and the Nemotron files and the vLLM environment on the GPU host, by `hostrun --verify-host` at the start of every session after the freeze. The new `pins/nemotron-nano-9b-v2-fp8.sha256` lists the model files, and `hostrun --record-host` records the environment for the freeze. [4]
- **B2.** The row format of the question file, and the layouts of `dev/documents.json` and `dev/questions.jsonl`, with synthetic examples only (SPEC 1, 21). [1]
- **B3.** The run dict, built by `filings.config.run_config` from `config/eval.toml`, where every run now has its own table. [2]
- **B4.** The MCP tools get their database connection and embedder from an injected `Deps`; the model loads when the server starts, and the tool errors have an order (SPEC 8). [6]
- **B5.** The files a GPU session leaves for `collect`, the answer rows, and the keys of every meta (SPEC 16). [5]
- **B6.** The EDGAR opener, the order of each request's checks, and the fetch command (SPEC 19). [7]
- **B7.** The layout of `results/summary.json` and the README block, which `filings.readme` writes between two markers. README holds the markers, with "No results yet." between them (SPEC 17). [9]
- **B8.** `run_requests` takes `concurrency`, 8 by default; T15.7 uses 1. [3]
- **Question (a), with N3.** `fails` is renamed `inferior`, worded "Nemotron is worse by more than 10 points". It is reported only if the imputation that favours Nemotron also gives it (SPEC 13). [8]
- **N2.** The grader rule uses the Newcombe interval of the difference in agreement, not a fixed 10-point gap. [8, 14]
- **Question (b), with N4.** The plan is checked by its worst case against $100, with a longer drop order, and the grading budget leaves room for one batch (SPEC 15). [10]
- **N5 and N6.** The live grading fallback streams, and the ledger settles every attempt (SPEC 11.1, 15). [11]
- **N1.** The clock fields that show a lock are named, and a lock left by earlier work on this host is cleared before the first session, outside this repository (SPEC 10.1, PLAN M5). [12]
- **The minor findings:**
  - `--setting dev` everywhere [4];
  - cache tokens in the cost formula [11];
  - the wording of PLAN's $58 [10];
  - every CHECK in PLAN M5's list [12];
  - `no verdict` is never provisional [8];
  - which labels a repeat uses [8];
  - a table for every run in `config/eval.toml` [2];
  - H4's normalisation stated in TESTING [13];
  - T8.5's ready line, now required by SPEC 8 [6];
  - T14.3's wording [4];
  - who calls `load_questions` [1];
  - the packet's exact file list [4].

### Sources read

Everything was read on this Mac; nothing was fetched.

- **The question file:** the names and types of its 15 fields and of the 4 fields of an evidence item, with their counts. The script ran under `python -I` and printed nothing else: 150 rows, 189 evidence items.
- **Installed packages:**
  - `mcp` 2.3.0: `stdio_client(server, errlog=sys.stderr)`. `Client` passes a transport such as `stdio_client(params, errlog=f)` through, which T8.5 uses to keep the server's stderr.
  - `anthropic` 2.21.0, in `_base_client.py`: `_calculate_nonstreaming_timeout` raises `ValueError` ("Streaming is required…") for a call that is not streamed when `max_tokens` × 3,600 / 128,000 seconds exceeds 600, that is, above 21,333 tokens.
  - Also in `anthropic` 2.21.0: `AsyncMessages.stream` returns a stream manager whose stream has `get_final_message()` (SPEC 11.1).
- **The Message Batches API**, the basis for question (b). The second review read Anthropic's Message Batches documentation. It lists only `stream`, `speed`, `fallbacks` and `max_tokens: 0` as not allowed in a batch request, so live grading is not expected. This pass made no network call and did not read the documentation again. One real batch request at M5 confirms it (SPEC 11.1, CHECK).

### Expected values

Every new expected value was computed twice.

- **T13.11.** The Newcombe intervals, once in floating point and once in 60-digit decimals. The two agree within 2e-14 points, and a third script read the table back from TESTING and matched it within 5e-14.
- **T13.9.** Each row follows SPEC 13's rules in order, with the triples of T13.11.
- **T15.5.** The ledger amounts, once as exact fractions and once in floating point: 0.0004, 0.0007, 0.0011, 0.0024, and the refused reservation (0.0104 > 0.0101).
- **T17.1 to T17.3.**
  - The block was rendered from the fixture by a reference renderer kept outside the repository, then checked by hand against SPEC 17's formats.
  - Every formatted figure is at least a tenth of its last digit away from a rounding boundary.
- **SPEC 15's figures for live grading,** once as exact fractions and once in floating point:
  - the plan is $107.2425 and its worst case $127.305;
  - the worst case is $97.3425 after the `shared` runs and `nemotron-off-2` are dropped, and $62.13 after all five drops;
  - one batch of 100 at 32,768 tokens reserves $32.768 for its output at the batch price.
- **SPEC 13's chance rates.** Exact sums over the binomial distributions, with 21 items a run and the same true agreement on both runs. The 10-point gap was the second review's estimate of 19 to 25 %.

  | True agreement | Gap of more than 10 points | Interval excludes 0 |
  |---|---|---|
  | 90 % | 19.1 % | 1.9 % |
  | 85 % | 27.4 % | 3.8 % |
  | 75 % | 37.1 % | 5.3 % |

- **`pins/nemotron-nano-9b-v2-fp8.sha256`** was written from DATA's table by a script, then checked against the table line by line. The table's range row for shards 4 to 10 covers seven lines.

The scripts are kept outside the repository.

### Checks

- `uv run ruff check`: "All checks passed!".
- `uv run ruff format --check`: "14 files already formatted".
- `uv lock --check`: 60 packages resolved, the lock unchanged.
- `committed_text.py` over `git ls-files`, this entry included:
  - 150 questions and 26 files read;
  - no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **Hygiene:**
  - no home path;
  - no e-mail address other than `test@example.com`;
  - no other project's name and no `Co-Authored-By` line;
  - no wording about how the files were produced, outside the two exempt files.
- **Document checks**, by scripts kept outside the repository:
  - every Markdown table row has as many cells as its header;
  - every relative link and anchor resolves;
  - every test id the documents name is defined once;
  - every JSON example in SPEC and TESTING parses, except the `GRADE_SCHEMA = …` block of SPEC 11.1, which names the schema it shows.

### Decisions

- **Verdicts.**
  - The verdict values are `passes`, `inferior`, `inconclusive`, `inconclusive (grader)` and `no verdict`.
  - `inferior`, and a sensitivity verdict of `inferior`, need the imputation that favours Nemotron as well.
  - `no verdict` and `inconclusive (grader)` are never provisional, and nothing is disclosed with `no verdict`.
- **The grader rule** is the Newcombe hybrid score interval (method 10). A check whose difference is more than 10 points while its interval includes 0 is disclosed next to the verdict.
- **Host entries.** No amendment can change a `host` entry of `freeze.json`: a host that differs is put back, or the runs that need it are not made (SPEC 14).
- **Grading budget.** Grading waits for the batches in flight before it gives up on a batch that does not fit (`Budget.fits`), so the one-batch room of N4 is enough. A batch that does not fit with none in flight stops grading: its rows and those of every later batch are `ungraded`, with the failure `budget`.
- **Spend ledger.**
  - The ledger keys are `<request key>#<attempt>`.
  - A retry that the budget refuses ends its request as `error` with reason `budget`.
  - A request's cost is the sum of its attempts.
- **Clocks.** Whoever starts the GPU host clears a lock left by earlier work on it, outside this repository, and records the fields before and after in this log. No command here changes clocks. `hostrun --clocks` exits with 3 when a lock shows.
- **`config/eval.toml`.**
  - It gains a `[sources]` table with the pins of SPEC 1.
  - `[vllm]` gains the environment and model entries, so that `freeze --write` and `hostrun --record-host` read them from one file.

### Commits

In order:

1. Define the row format of the question file and the layouts of the development files
2. Define the run dict, build it from config/eval.toml, and give every run its own table
3. Give run_requests a concurrency parameter and make the stop-line test deterministic
4. Define the layout of freeze.json, split its checks between the Mac and the GPU host, and check the vLLM environment before GPU runs
5. Define the files a GPU session leaves for collect, the answer rows, and the keys of every meta
6. Inject the MCP server's database connection and embedder, load the model at start, and order the tool errors
7. Define the EDGAR opener, the order of each request's checks, and the fetch command
8. Rename fails to inferior, require it under the imputation that favours Nemotron, and decide the grader rule by a Newcombe interval
9. Define the layout of results/summary.json and the README results block, and add the block's markers to README
10. Check the plan by its worst case against $100, extend the drop order, and size the grading budget to hold one batch
11. Stream the live grading fallback, settle every attempt in the spend ledger, and price cache tokens in the cost per request
12. Name the fields that show a GPU clock lock, clear a leftover lock before the first session, and list every CHECK at M5
13. State in TESTING how H4 normalises text before it compares
14. Give the computed chance rates of the old grader gap and of the interval rule
15. Add the log of the second review and its fixes (this entry)
16. Say how grading records a budget stop, and name the budget keys of the grading meta (this entry's list updated in the same commit)

## 2026-12-15: Clock captures and the third fix pass

Clock captures from this GPU host show that the lock rule of SPEC 10.1 cannot see the kind of lock that earlier work on this host set. This pass replaces detection with a reset before every session. It also settles the open questions of the previous entry. Nothing was waived.

**Not run:** no network, API, GPU, ssh or SEC call, and nothing on the GPU host.

### The clock captures

The source is clock captures from the same GPU host, 2026-12-07 and 2026-12-14: nvidia-smi output saved by earlier work on this host, which is not in this repository.

- **The header,** from a query with `--format=csv`: `timestamp, clocks.current.sm [MHz], clocks.current.memory [MHz], temperature.gpu, power.draw [W], utilization.gpu [%], clocks_event_reasons.active, clocks_event_reasons_counters.sw_power_cap [us], clocks_event_reasons_counters.sw_thermal_slowdown [us], clocks_event_reasons_counters.hw_thermal_slowdown [us], clocks_event_reasons_counters.hw_power_brake_slowdown [us]`.
- **A line:** `2026/12/13 22:54:25.681, 810 MHz, 6251 MHz, 45.84, 20.82 W, 0 %, 0x0000000000000001, 14135772 us, 0 us, 0 us, 0 us`.
- **What the format shows:** this driver uses the `clocks_event_reasons.*` names, prints `clocks.sm` as `clocks.current.sm [MHz]`, and writes clock values with " MHz".
- **What a lock looks like.** The lock was set as root with `nvidia-smi -lmc 6251,6251` and `nvidia-smi -lgc 810,810`.
  - Under it, `clocks_event_reasons.active` read `0x0000000000000000` when busy and `0x0000000000000001` when idle, as it does without a lock.
  - The idle clocks gave the lock away: 810 and 6251 MHz with it, and 210 and 405 MHz after `nvidia-smi -rgc` and `-rmc`.
  - Right after a lock command, the clocks still read 210 and 405 MHz for a moment, so a reading taken then misses the lock.
- **Not captured:** the application-clock fields. So nothing shows whether `-lgc` changes them.
- **The last session** on this host ended with `-rgc` and `-rmc` at 2026-12-14T07:22Z: idle at 210 and 405 MHz, `0x1`. The instance was then stopped, which also clears a lock.

### What changed

The numbers in brackets are those of the commit list below.

- **The reset.** Before every GPU session, whoever starts the host runs `nvidia-smi -rgc`, `-rmc` and `-rac` on it, all three every time, under the GPU timing lock. They record the clock line before and after each command. A refusal of `-rac` as not supported is recorded, and is not a stop (SPEC 10.1, PLAN M5 step 0, M8). [1]
- **The secondary check.** `clock_lock`, `hostrun --clocks` and T10.19 stay, as a check for application clocks (`-ac`) only. SPEC 10.1 says that they cannot see an `-lgc` or `-lmc` lock on this driver, and that the reset is what guarantees stock clocks. [1]
- **The field names** are settled as `clocks_event_reasons.*`, in `[gpu].clock_fields`, `[vllm].sample_fields` and T10.19's header. The CHECK now only confirms that the driver has not changed. [1]
- **The clocks reported** are those sampled while the runs are busy. [1]
- **H5.** The pins in `config/eval.toml` must appear verbatim in SPEC 1. SPEC 1's Nemotron row now names its pins file. [2]
- **"Including retried attempts"** now appears wherever Claude's cost per 1,000 questions is shown: SPEC 12.6, `cost_per_1000_usd` in `summary.json`, the README block, and the site export's `basis`. [3]
- **The `GRADE_SCHEMA` block** is marked as Python, with `False`, so that it is valid Python. It is also laid out as `ruff format` lays it out: ruff 0.17.7 formats the Python blocks of Markdown files, and the block's two-space indentation failed `ruff format --check` once it was marked. [4, 5]

### The open questions of the previous entry

1. **Clock reset:** replaced by the reset before every session.
2. **Host entries that no amendment can change:** accepted.
3. **`[sources]` and `[vllm]` repeating SPEC 1's pins:** accepted, and H5 keeps the two copies equal. The Nemotron pins file is accepted too.
4. **Claude's cost per 1,000 including retried attempts:** accepted, and said wherever the figure is shown.
5. **The clock file's header:** settled by the captures.
6. **The `GRADE_SCHEMA` block:** marked as Python.

### Checks

- `uv run ruff check`: "All checks passed!".
- `uv run ruff format --check`: "14 files already formatted".
- `uv lock --check --offline`: 60 packages resolved, the lock unchanged.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 26 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:**
  - every table row has its header's number of cells, and every relative link and anchor resolves;
  - T17's block B still equals the reference rendering of its fixture;
  - the 15 values that H5 checks all appear in SPEC 1;
  - the `GRADE_SCHEMA` block runs as Python.

### Commits

In order:

1. Reset the GPU clocks before every session, and keep the clock check for application clocks only
2. Add a hygiene test that keeps the pins in config/eval.toml equal to those of SPEC 1
3. Say that Claude's cost per 1,000 questions includes retried attempts, wherever it is shown
4. Mark the GRADE_SCHEMA block as Python
5. Format the GRADE_SCHEMA block as ruff format does
6. Add the log of the clock captures and the third fix pass (this entry)

## 2026-12-15: Third review and the fourth fix pass

The third review, at 1e032b1, confirmed the earlier fixes and every new expected value. It found two items that block M1, seven more and seven nits. This pass fixes all of them and settles the open questions of the previous entry. Nothing was waived.

**Not run:** no network, API, GPU, ssh or SEC call.

The numbers in brackets are those of the commit list below.

### Blocking

- **The blind packet (T11.7).** SPEC 11.3 now defines the four keys of `answers[(run, id)]`, the header line and dialect of `packet.csv`, and `key.json` as one object from item number to (part, run, id). T11.7 builds `answers` from synthetic texts and reads item 1 back from both files. [1]
- **The website export (T18).** Its tests move to M12. They are written first there, before the export code, once the page is designed from real results; TESTING and PLAN say so, and T14.9's check of `export_site` moves to T18.5. The format of the traces and the source of their passage texts are left to an amendment at M12, which also lists `filings/export_site.py`, since `filings/` is frozen. [3]
- **The public results files.** SPEC 16 now gives the line layouts of `results/retrieval/<setting>.jsonl`, `results/grades/grader.jsonl` (and `grader-repeat.jsonl`) and `results/grades/numeric.jsonl`, each with a synthetic line. `GradeResult` points at the grade rows for its failures. [2, 19]

### Non-blocking

- **A batch that does not fit.** A grading batch that does not fit the budget with none in flight now shrinks to the largest prefix of its requests that fits. Only when not one request fits are the rest `ungraded` with the failure `budget`. SPEC 15 keeps its plan check and says that this rule is what keeps the size of a reservation from refusing grades that the plan allowed. New T11.12 and planted bug P32; T11.10's low limit is now below the bound of one request. [4]
- **collect's inputs.** The n of `citations(text, n)` is the number of `[P<i>]` headers in the prompt. `collect` reads `prompts.jsonl` and checks it against the packet, and T16.2's fixture has one. [6]
- **`gpu.csv`.** It is read as the clock file is: names without their ` [unit]`, `clocks.current.sm` as `clocks.sm`, and values without their units. `gpu_samples` covers the busy lines only (`utilization.gpu` above 0), counts the idle lines apart, and calls the reasons `clock_event_reasons`. T16.2's `gpu.csv` has the header in the captured form, and M5 checks the parts the captures did not show. [7, 20]
- **The EDGAR meta.** It uses `dev_info` of the repository root, found from the package's path. T19.2 and T19.9 pass a `GateInfo`. [8]
- **T15.4.** Its fake streams await `asyncio.sleep(0)` before their first event, as T11.11's fake does. [9]
- **Repeated ledger keys.** A settlement pairs with the latest open reservation of its key. An open reservation from an earlier command stays counted, and every API command lists the open ones at its start (`open_reservations`). T15.2 gains a ledger with one key in two passes and one with a crash. [10]
- **The vLLM stream.** SPEC 10.1 shows a content chunk, the usage chunk and `data: [DONE]`. Only the tokenize files of the v0.35.0 tag and its file list were saved from the pinned source, so the stream's form is a CHECK at M5 (T10.13), against the server and the installed files. T10.12's fake server now returns such a stream, and T15.7's complete streams have three lines. [11]

### Nits

- The Nemotron pins file can never be amended, like the host entries. [12]
- The grading meta's `budget_stopped` is true when any grade has the failure `budget`. [5]
- Every run's `label` is in its table of `config/eval.toml`. [13]
- `by_doc_type` and `by_question_type` have one form in `summary.json` and `comparison.json`. [14]
- T19.3, T19.5 and T19.9 fix `now` outside the EDGAR window. [15]
- T21.1 names `dev/dropped.json`, which SPEC 21 defines. [16]
- T14.12 comes before T14.13. [17]

### The open questions of the previous entry

1. **Reading `gpu.csv`:** as above. [7]
2. **Busy lines only:** as above. [7]
3. **The key `clock_event_reasons`:** as above. [7]
4. **The full clock report.** Step 0 of M5 saves what `nvidia-smi -q -d CLOCK` prints, once per session, to `data/runs/clock-q-<YYYYMMDDTHHMMZ>.txt` on the host. LOG names the file and does not copy it. [18]
5. **The third session** starts with step 0 too. PLAN already said so (previous entry, commit 1).

### Checks

- `uv run ruff check`: "All checks passed!".
- `uv run ruff format --check`: "14 files already formatted".
- `uv lock --check --offline`: 60 packages resolved, the lock unchanged.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 26 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves.
- **The new expected values,** worked out apart from any code:
  - T11.10 and T11.12, by a simulation of the batches under the shrink rule: two batches of two, then four batches of one;
  - T15.2: 4.10, 0.15 and 0.35 under the pairing with the latest open reservation. Pairing with the earliest would give 0.25 for the crash ledger, so the row tells the two apart;
  - T16.2's `gpu_samples`, from its five lines;
  - T11.7's header line and second row, written by `csv.writer`;
  - every new JSON example parses, and the `config/eval.toml` block parses with its seven labels.

### Commits

In order:

1. Define the blind packet's answers, CSV columns and key file, and test them
2. Give the line layouts of the retrieval, grade and numeric results files
3. Move the website export tests to M12, where they are written before the export code
4. Shrink a grading batch that does not fit the budget instead of stopping, and test it
5. Set the grading meta's budget_stopped when any grade has the failure budget
6. Count a prompt's passages from its headers, and give collect the prompts file
7. Read gpu.csv as the clock file is read, count only busy lines, and rename the reasons key
8. Give the EDGAR demo's meta the repository's development GateInfo, and inject one in its tests
9. Make T15.4's fake streams yield before their first event, so the budget order is fixed
10. Pair each ledger settlement with the latest open reservation of its key, and report open ones
11. Show the vLLM stream lines the client reads, and check their form at M5
12. Say that the Nemotron pins file can never be amended, like the host entries
13. Define every run's label in its table of config/eval.toml
14. Give by_doc_type and by_question_type one form in summary.json and comparison.json
15. Fix now in T19.3, T19.5 and T19.9, so the EDGAR date window cannot fail them
16. Record the dropped development items in dev/dropped.json, and name it in T21.1
17. Put T14.12 before T14.13
18. Save nvidia-smi's full clock report once per GPU session, to a file that LOG names
19. Define a grade's failures once, in the grade rows, and point GradeResult at them
20. Check at M5 that gpu.csv's header and units are as T16.2 assumes
21. Add the log of the third review and the fourth fix pass (this entry)

## 2026-12-15: The fifth fix pass

The three questions left open by the fourth fix pass were answered. This pass applies the answers as given, and nothing else.

**Not run:** no network, API, GPU, ssh or SEC call.

The numbers in brackets are those of the commit list below.

### The website export outside the freeze

- The export moves from `filings/export_site.py` to the package `export/` (`python -m export.website`), and its tests to `tests/export/`. SPEC 14 lists both as excluded from the frozen paths. [1]
- SPEC 18 states the export's rules: it only reads `results/` and writes the site data; nothing in the frozen paths imports it; adding or changing it, or SPEC 18, needs no amendment, and LOG records each change. The export no longer calls the gate. The SPEC conventions name section 18 as the exception to the amendment rule. [1]
- T18.5 now checks that every number in `project.json` and `comparison.json` equals the matching value of `results/summary.json`, on a summary whose made-up numbers are all different, and that every number in a trace equals that of its `results/` row. [1]
- The amendment at M12 is gone from SPEC 18, TESTING 18 and PLAN M12. It was there only because the export sat under `filings/`. [1]
- `export/__init__.py` makes `export` a regular package, and `tests/export/` has no `__init__.py`. With one there, pytest 9.2.0 imports the tests' folder as `export` and fails to collect, in both of its import modes; a run in a scratch folder outside the repository showed it. [1]
- New H6 reads every `.py` file under the frozen paths with `ast`, and fails on any import of `export`. P33 plants one in `filings/summary.py`. [2]

### One reading rule for nvidia-smi's CSV

SPEC 10.1 states the rule once, and `gpu_clocks`, `clock_lock` and the reading of `gpu.csv` point to it. Names drop their ` [unit]` ending, and `clocks.current.sm` is read as `clocks.sm`. Values drop their unit and are parsed as numbers where they are numeric. The timestamp, hex bitmasks and words such as `Not Active` stay strings. T16.2 now gives the expected `gpu_clocks`. [3]

### Counting n

`passage_count(prompt)` counts only the lines in the full header form `[P<i>] <company>, <form>, <doc_id>, page <page>`. They must be numbered 1 to n in order; otherwise it raises `ValueError`. New T10.20 has a chunk line that starts with `[P2] ` but is not a header, a skipped number and a swapped pair. [4]

### Still open

The draft trace of SPEC 18 holds the question, the reference answer, the passage texts, and the document's company, form and link. No file in `results/` holds them (SPEC 16), and the export now reads only `results/`. SPEC 18 says that M12 settles where they come from, within its rules, or leaves them out.

### Checks

- `uv run ruff check`: "All checks passed!".
- `uv run ruff format --check`: "14 files already formatted".
- `uv lock --check --offline`: 60 packages resolved, the lock unchanged.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 26 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves.
- **Worked out apart from any code:**
  - H6, by a checker written from its row and run on ten one-file folders: the six forms of import are reported, and `from . import export`, `import exporter`, the string `export.website` in a call to `print` and an unrelated import are not;
  - T16.2's `gpu_clocks`, from the header H and the first line of T10.19; its `gpu_samples`, which the rule leaves as they were;
  - T10.20: 2 for both prompts, where the old rule counted 3 for the first; `ValueError` on the `[P3]` header, and on the first header of the swapped pair.

### Commits

In order:

1. Move the website export out of the frozen paths, to export/
2. Add H6: no frozen module may import the website export
3. Read the clock files and gpu.csv by one rule, stated in SPEC 10.1
4. Count n only from full passage headers, numbered 1 to n in order
5. Add the log of the fifth fix pass (this entry)

## 2026-12-15: Tests against stubs (PLAN M1)

The tests of TESTING were written separately, before the code was seen, from SPEC, TESTING, DATA and the interface of SPEC 23. They run against stubs of that interface. Section 18 waits for M12, and the planted bugs P for M2.

**Not run:** no network, API, GPU, ssh or SEC call. No container or database was started: nothing listens on 127.0.0.1:5435, so the `db` tests skip. The embedding model is not downloaded, so the `model` tests skip.

### What was written

- `tests/conftest.py`, in the first commit with its test T19.8 and nothing else: the skips of the markers, each with its reason, and the network guard. It imports only the standard library and pytest.
- `filings/`: a stub of every module of SPEC 23.1 but the website export. Dataclasses (frozen), exceptions and constants are as SPEC states them, and every function and method raises `NotImplementedError`. `filings.mcp_server` registers its three tools as SPEC 8 states; their bodies raise.
- `tests/testsupport.py` (expected errors, exit status, SPEC's blocks, one shared `Embedder`) and `tests/pgutil.py` (temporary databases on 127.0.0.1:5435 for the `db` tests).
- 232 test functions, 555 items, covering every test of TESTING 1 to 17, 19 to 21 and H. The hygiene tests are in `tests/test_hygiene.py`.

### Checks

- `uv run pytest -q` and `uv run python -I -m pytest -q`: 492 failed, 36 passed, 25 skipped, 2 deselected.
  - 487 failures are `NotImplementedError` from a stub.
  - 5 are `FileNotFoundError` for files that M2 writes: `scripts/db.sh` (T2.3), `config/eval.toml` (T14.4, H5), `prompts/answer.txt` (T9.1) and `prompts/grader.txt` (T9.4).
  - None fails for another reason.
- The 36 that pass need no code: T1.1 and T1.2 (the data), `DEFAULT_DSN` (T2.1), T8.1 (the tools as registered), T10.11 (4 files), the schema of T11.1, T11.8 (SPEC 18's trace selection applied to the data, since the export comes at M12), numpy's stream in T13.3, T19.8 (6 tests), and H1 to H4 and H6 (19 tests).
- Skipped: 13 `db` tests (no PostgreSQL at 127.0.0.1:5435), 9 `model` tests (no model files), and T21.1 to T21.3 until `dev/questions.jsonl` exists (M4), so that M2 can be green.
- Deselected: the 2 `gpu` tests of T10.13. With `-m gpu` they skip: `nvidia-smi` is not on PATH.
- `uv run ruff check .`: "All checks passed!". `uv run ruff format --check .`: "81 files already formatted".
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 93 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.

### Gaps

Where SPEC, TESTING or PLAN leaves a test open, the determined part is written, and the open part is listed here.

- **The test database** (T2.4, T6.1 to T6.4, T7.5 to T7.8, T8.2, T8.4, T8.6, T8.9) is not defined. Tests on toy rows each create and drop a temporary database on 127.0.0.1:5435, with the tables of SPEC 23.2's SQL. Tests on the development corpus read `FILINGS_DSN`, or else the default DSN, read-only, and skip unless the six documents have chunks. M3's exit names sections 1 and 3 to 8, not section 2.
- **Request bytes** (T11.3, T11.10, T11.12, T15.4): SPEC 15 does not say how a request is serialized when its bytes are counted. T11.3 checks each reservation within ±0.001 USD of the batch bound of `json.dumps(params)`; the others set their limits as multiples of a bound, so their outcomes hold for any serialization. T11.3 adds a group-2 request, and does not check the price at which a result from the wrong model (f) is settled.
- **Error types not given**, so any exception but `NotImplementedError` passes: T2.2, T3.7, T4.4 (whose inputs are chosen too), T10.12 (two rows), T11.2, T14.1, T19.1 (an empty value) and T19.7.
- **T1.4:** whether the paths in `pins/bge-base-en-v1.5.sha256` start at the repository or at the model folder. Both are accepted.
- **T2.1:** for DSNs with several faults, SPEC does not order the checks; the field TESTING names is expected. T2.3: the image digest is not in SPEC 1 yet, so only its form is checked.
- **T5.2:** read as the text and 31 longer ones in one batch of 32. **T5.6:** whether the 510 tokens count `[CLS]` and `[SEP]`; only queries over the limit either way are tested.
- **T7.6, T7.8, T8.4:** no queries are given (five made-up queries are used), nor T7.6's scope (`Scope("dev")`). **T7.8:** `Passage` has no label, so the keys must equal the first n fused keys in order.
- **T8.2:** whether a result's `text` is the chunk text or the embedded text, and whether `score` is rounded; both get a type check only. The tools' return type when called directly is not stated; a dict or JSON text of one is accepted.
- **T9.4:** whether `prompts/grader.txt` ends with a newline. Both are accepted.
- **T10.7, T15.7:** whether stream lines end with `\n` (they do in the fakes), the time of the usage chunk (1.4 s) and which delta carries `finish_reason` (the last).
- **T10.13:** the form of vLLM's "Maximum concurrency" start-up line is not given, so that check is not written. The two development prompts are the first two lines of `data/runs/dev/prompts.jsonl`.
- **T10.19, T19.1, T20.7:** stdout, stderr or a log record is not stated; each is accepted. T20.7's line format is not given: it must hold `503` and `0.5`.
- **T13.5:** the key under which an `ungraded` row is counted. Its 0 or 1 is tested under every rule, its count is not.
- **T14.9:** only `blind packet` is run; whether `blind score` must also stop at rule 1 is not stated. **T14.10:** `run_setting` has no `repo` argument; the packet sits under the temporary repository, which is also the working folder.
- **T15.6:** the command that must exit on a held lock is not named, so the test checks `api_lock` across two processes only.
- **T16.1:** which runs the error names: the test asks for the id, the run that differs and one other. **T16.3:** `packages` keys are the names as `pyproject.toml` writes them.
- **T19.2, T19.9:** `sha256` as lower-case hex; the tests create `out_dir` before `fetch_demo`. **T20.5, T20.6:** the message's content; it must not be empty. **T20.8:** a network failure's `status`; only `network` is checked.
- **T21.3:** where and in what form it writes is not given, so only the printing is tested. T21.1 to T21.3 skip until M4.
- **H1:** the pattern list is the test's own. **H2:** `test@example.com` appears in TESTING.md and this log, which are not fixtures, so it is allowed in every file.
- **`CandidateNumber.scale_word`:** its type is not stated; it is read as true or false, with `%` not a scale word, as T11.5 (d) has it.

### Commits

In order:

1. Add the test harness: marker skips and the network guard, with T19.8
2. Add stubs of the SPEC 23 interface, raising NotImplementedError
3. Add the tests' shared helpers: expected errors, exit status and SPEC blocks
4. Add the tests of section 1: pins and data
5. Add the tests of section 2: the DSN guard, the database script and the schema
6. Add the tests of section 3: text cleaning, normalisation and the parser
7. Add the tests of section 4: chunks
8. Add the tests of section 5: embeddings
9. Add the tests of sections 6 and 7: full-text, vector and hybrid search
10. Add the tests of section 8: the MCP server
11. Add the tests of section 9: the answer and grader prompts
12. Add the tests of section 10: the answer engines
13. Add the tests of section 11: grading, the numeric checker and blind labels
14. Add the tests of section 12: metrics and costs
15. Add the tests of section 13: statistics and the decision rule
16. Add the tests of section 14: the freeze, its gate and the run meta
17. Add the tests of section 15: the budget, the ledger and the stop line
18. Add the tests of section 16: collecting the runs
19. Add the tests of section 17: the README numbers
20. Add the tests of section 19: the EDGAR client
21. Add the tests of section 20: the backoff helper
22. Add the tests of section 21: the development set
23. Add the hygiene tests H1 to H6
24. Add the log of M1 and the test writer's row (this entry)

## 2026-12-15: The sixth fix pass

Where SPEC was silent, the tests of M1 accept every reading, and their log lists those places ("Gaps", above). This pass settles each of them in SPEC and TESTING, with the points about SPEC 23 raised beside them, so that the tests can be made exact and M2 has one answer for each. Where the tests' choice was sound, it is kept. Two additions came during the pass: the owner's confirmation that the website is non-commercial, and the digest of the pgvector image pulled on the Mac.

**Not run:** no API, GPU, ssh or SEC call, no container and no database. The one change to the lock was resolved offline. No figure of the spec changed: not the budgets, the cap, the sample sizes or the verdict rule.

The numbers in brackets are those of the commit list below.

### Errors

- The package's exceptions, `FreezeError`, `PacketError`, `PreflightError`, `RetryAfterError` and `EdgarStopped`, subclass `RuntimeError`, and one raised because another was caught is raised `from` it (SPEC 23). This replaces the stubs' `Exception` base. [1]
- The classes the rows expect: T2.2 `ValueError`; T3.7 `RuntimeError`, naming the file and the page; T4.4 `ValueError`, for `"10K"`, `"earnings"`, `"10-K"`, `"Form 10-K"`, `"20f"` and `""`; T4.6 `ValueError`; T10.12 `PreflightError`, naming `/v1/models` or the first prompt that fails; T11.2 `pydantic.ValidationError`, a `ValueError`, invalid JSON included; T14.1 `FreezeError` with rule `"1"`; T19.1 `ValueError` for a missing or an empty value; T19.7 `ValueError`. [1]

### Time, sleep and jitter

- One rule for SPEC 23: `clock`, `now`, `sleep` and `rand`, keyword-only, with the defaults `time.monotonic`, `filings.backoff.utc_now`, `time.sleep` (`asyncio.sleep` in `async` code) and `random.random`. A function takes those it uses or passes on, and the commands' `main` use the defaults. A function that only computes with a time takes the time. A UTC time written to a file is `YYYY-MM-DDTHH:MM:SSZ`, truncated to the second. [2]
- Unlike the tests: `grade_all` and `grade_live` take no `clock`, since they read no monotonic time; `read_stream` takes `clock` by keyword; the four arguments of `filings.edgar.main` have the real defaults, not `None`. [2]
- `run_setting(packet, repo, run_name, out_dir, …)` takes the repository, and nothing in it depends on the working folder (T14.10). [2]

### The pgvector image

- SPEC 1 and 2, DATA and PLAN pin `pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061`, the multi-arch index digest that `docker pull` printed on the Mac on 2026-12-15 and that `RepoDigests` holds. The image was created on 2026-12-08T10:08:51Z. It holds PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) and pgvector 1.0.0 (`vector--1.0.0.sql`). [3]
- T2.3 checks the exact digest, and T2.4 the two versions. PLAN M3 step 1 now checks that the image on the Mac is the pinned one, and M3's exit names TESTING 1 to 8, section 2 included. [3]
- SPEC needs of pgvector only the `vector(768)` type, the `<=>` operator and exact scans: no ivfflat or hnsw index, and no halfvec. That the client package `pgvector` 0.5.1 reads and writes the type of extension 1.0.0 is shown by the `db` tests at M3.

### Non-commercial use

The owner confirmed on 2026-12-15 that the website is non-commercial. NOTICE, DATA, SPEC 18 and PLAN's to-do 6 now say so, and it is no longer an open question. Publishing there is still to-do 6. The CC BY-NC 4.0 attribution is unchanged. [4]

### Request bytes and settling

- A request's bytes are `len(json.dumps(params).encode("utf-8"))`, with the defaults of `json.dumps`, where `params` is the body without `stream` (SPEC 15). `grader_request("Grader prompt a.")` is 432 bytes, so its bound at the batch price is $0.082984, which T11.3 checks to 1e-12. `grader_request("G")` is 417 bytes, with the bound $0.082954 (T11.10, T11.12). A Haiku body of T15.4 is 172 bytes, with the bound $0.0082192, and the limit of 3.5 bounds is $0.0287672. [5]
- An attempt is priced at the requested model's prices, whatever `model` the response gives (SPEC 12.6). T11.3 checks that the wrong-model result f settles at $0.003, and keeps the group-2 request that the tests added. [5]

### Messages

- Messages for a person go through `logging`, to the module's logger: progress at INFO, problems at WARNING or ERROR. Each `main` calls `logging.basicConfig(level=logging.INFO, format="%(message)s")`, and stdout carries only the MCP protocol (SPEC 23). T10.19, T19.1 and T20.7 read `caplog`. [6]
- The exact texts: `application-clock setting found: <fields>` (T10.19); `retry <k> of <n>: <cause>, waiting <delay> s`, the cause being `status <code>` or `network error` (T20.7); `Retry-After of <seconds> s is above 300 s` (T20.5, T20.6). A network failure is `Failure(None, None, True)` (T20.8). [6]

### The api marker

No row used it. SPEC 22 and TESTING drop it: a plain run deselects `gpu` only, and the network guard is never lifted (T19.8). The harness still has it, in files outside this pass: `pyproject.toml` (the marker and `addopts`), `tests/conftest.py` (its docstring and the guard's exception) and lines 37 and 63 of `CLAUDE.md`. [7]

### Test databases

The tests' rule is kept and written into TESTING. A toy-row test makes its own database, `filings_test_` and 12 hex digits, from the SQL of SPEC 23.2, and drops it `WITH (FORCE)` however it ends. The development-corpus tests (T7.6, T7.8, T8.4) connect read-only and skip unless the six development documents have chunks. [8]

### Search, the MCP tools and token limits

- `hybrid_search` embeds the query once, searches both lists at depth 50 and cuts `fused` at k. `Passage.text` is the chunk text, and the passage of `fused[i]` is P(i+1) (T7.8). [9]
- The tools return the `dict` of SPEC 8, also when called directly. A result's `text` is the chunk text, and its `score` the fused score, unrounded (T8.2). [9]
- `Chunk.n_tokens` counts the window's tokens. The query limit counts `QUERY_INSTRUCTION` and the query without the special tokens: up to 510, else `ValueError` (T5.6). T5.2 is read as the tests read it. [9]
- T7.6, T7.8 and T8.4 use the five queries the tests made up, now listed in TESTING, over `Scope("dev")` and over each development document. [9]

### The DSN guard and the model pins

`check_dsn` checks host, port, hostaddr, then service, and raises at the first that fails, with the field at the start of its message (T2.1). The paths in the embedding model's pins file start at the repository root (T1.4, DATA). [10]

### Streams, the host and the grader file

- Stream lines are bytes with their line ending. `read_stream` reads the clock once per line; the end is the arrival of `data: [DONE]`; `finish_reason` comes from the chunk that sets it (SPEC 10.1, T10.7, T15.7). [11]
- The concurrency CHECK reads the line `Maximum concurrency for 32,768 tokens per request: <x>x` in `data/runs/server.log`, the form of the 2026-12-14 log, and needs x ≥ 8 (T10.13). [11]
- `prompts/grader.txt` ends with one `"\n"`, as `prompts/answer.txt` does (T9.4). [11]

### Results, the lock and the run meta

- `impute` counts the imputed rows by status, with `"ungraded"` for an answered row left ungraded; graded rows are not counted (T13.5). `imputed_rows` in the summary holds these counts. [12]
- `run_claude` and `grade` take the API lock right after parsing their arguments, before the gate. `api_lock` makes its folder, and raises `RuntimeError` when the lock is held (T15.6). T14.9 runs `blind score` too. [12]
- `check_prompt_hashes` names the id and the runs at fault (T16.1). The keys of `packages` are the names as `pyproject.toml` writes them, as the tests read it (T16.3). `run_cmd` returns bytes (T14.10, T14.11). [12]

### EDGAR, costs and the rest

- `sha256` is lowercase hex; `fetch_demo` makes its folders, and the client the folder of the stop file; an unknown `Content-Encoding` raises `ValueError` (T19.2, T19.4, T19.9). [13]
- `nearest_rank` takes a percent, and the Batch API line is `0.5 * per_1000(costs)` (T12.4, T12.5). T21.3 prints, and writes no file. H2 allows `test@example.com` in any file, as the tests have it. [13]

### Types and row keys

- `GoldNumber.value` and `CandidateNumber.value` are floats, and `scale_word` a bool (T11.5 (d)). `StreamResult.models` is a tuple and `GradeResult.failures` a list, as in the stubs, and `GradeResult.usage` a `Usage` summed over the attempts. `FROZEN_PATHS` and `MAC_FILES` are tuples. `GateInfo.amendments` is a tuple of ids, written as a list. `reciprocal_rank` takes the types of `page_recall`. [14]
- `run_requests` returns rows with exactly the keys of `rows.jsonl`, and `run_prompts` rows with exactly those of the answer rows. `collect` takes `reasoning` from the run's `meta.json`. [14]

### httpx2

The tests build the SDK's errors with `httpx2`, which reached the lock only through `anthropic`. It is now a `dev` dependency, pinned at the locked 2.18.1. `uv lock --offline` changed only the project's two `dev` lists in `uv.lock`. DATA lists its license, BSD-3-Clause. [15]

### TESTING rows to update

- **Expected behaviour changed or stricter:** T1.4, T2.1, T2.2, T2.3, T2.4, T3.7, T4.4, T4.6, T5.6, T7.8, T8.2 (and every direct call of a tool, which now returns a dict), T8.5, T9.4, T10.7, T10.12, T10.13, T10.19, T11.2, T11.3, T11.5 (d), T11.10, T11.12, T13.5, T14.1, T14.9, T14.10, T15.4, T15.6, T16.1, T19.1, T19.4, T19.7, T19.8, T19.9, T20.5 (and T20.6 through it), T20.7 and T20.8.
- **Arguments only:** T11.3, T11.10, T11.11 and T11.12 give `grade_all` and `grade_live` a fake `now` instead of a `clock`; T10.7 and T10.13 give `read_stream` its `clock` by keyword; every test passes a fake `sleep` wherever a function takes one, `preflight` included (T10.12).
- **Reworded, the tests unchanged:** T5.2, T6.1, T7.6, T8.4, T12.4, T12.5, T14.11, T15.7, T16.3, T19.2, T21.3 and H2. H1 is kept as it is.

### Left open

- The texts of the draft trace of SPEC 18, from the fifth fix pass: M12 settles them.
- `filings.grade` is in SPEC 14's list of commands that take `--setting dev`, but SPEC 16 gives only its `--budget-usd`, and no section names the files of a development grading. M5 needs them.

### Checks

- `uv run ruff check .`: "All checks passed!". `uv run ruff format --check .`: "81 files already formatted".
- The 3 `python` blocks of the Markdown files, each written to its own file: `ruff format --check` passes, and `ruff check` passes but for the names a fragment leaves undefined (F821) and a top-level `await` (F704).
- `uv lock --check --offline`: 60 packages resolved.
- `uv run pytest -q`: 492 failed, 36 passed, 25 skipped, 2 deselected, as at M1. 487 failures are `NotImplementedError` and 5 `FileNotFoundError`, for the files that M2 writes.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 93 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves. No tracked file holds a home path, an e-mail address other than `test@example.com`, or wording about how the files were made, and no commit of this pass has a co-author line.
- **Worked out apart from any code:**
  - the request bytes and bounds above, with `json.dumps` in two key orders;
  - 2/61 = 0.03278688524590164, the fused score of a chunk first in both lists (SPEC 8);
  - on the Mac, a second `fcntl.flock` of a file from another open in the same process fails with `BlockingIOError`, as T15.6 assumes;
  - in the installed packages: `anthropic` 2.21.0 builds its errors from `httpx2.Request` and `httpx2.Response`; `mcp` 2.3.0's `@mcp.tool` returns the function unchanged; pydantic's `ValidationError` is a `ValueError`; `pypdfium2.PdfiumError` is a `RuntimeError`; httpx2's metadata gives `License-Expression: BSD-3-Clause`.

### Commits

In order:

1. Name the exception of every refusal the tests check
2. State one rule for time, sleep and jitter, and give run_setting its repository
3. Pin the pgvector image by the digest pulled on 2026-12-15
4. Record the owner's confirmation that the website is non-commercial
5. Count request bytes one way, and price a wrong-model result as requested
6. Send messages for a person through logging, with exact retry lines
7. Remove the api marker from SPEC and TESTING
8. Write the rule for the test databases into TESTING
9. Settle the search, the MCP results and the token limits
10. Order the DSN checks, and name the model's pinned files from the root
11. Settle the stream lines and times, the concurrency line and the grader file's ending
12. Settle the imputed-row counts, the API lock's place, the prompt-hash errors and run_cmd's bytes
13. Settle the EDGAR folders and digests, the cost and percentile arguments, and T21.3 and H2
14. State the types of the numbers, results and constants of SPEC 23.1, and the keys of the run rows
15. Declare httpx2 as a dev dependency at the locked version, for the tests' SDK errors
16. Add the log of the sixth fix pass (this entry)

## 2026-12-15: The sixth fix pass, part b

The sixth pass left the development grading open. This pass settles it, removes the `api` marker from the harness files that pass did not touch, and checks every command of SPEC 23 for its arguments, the files it reads and writes, and its exit codes. Gaps too large for this pass are listed under "Left open".

**Not run:** no API, GPU, ssh or SEC call, no container and no database. One `git fetch --dry-run` was run at the start of the pass, which may have contacted the repository's remote, against this pass's rule of no network; it printed nothing and changed nothing. No figure of the spec changed.

The numbers in brackets are those of the commit list below.

### The grade command

- `python -m filings.grade --budget-usd L [--setting dev | --repeat]`. L is a required float. `--setting` takes `dev` alone, and `--repeat` is the grader repeat of SPEC 11.4. A command line with both exits with status 2, before the lock (SPEC 11.1). [2]
- **The test set.** The command grades the `answered` rows of `single` and `shared` whose key is not yet in `results/grades/grader.jsonl`. A grade there is final, `ungraded` included, so a later run grades only new rows, such as a `<run>-repeat`. The file is written again, sorted, and `grader-meta.json` is the meta of the latest run. [2]
- **`--repeat`** draws the blind sample as `filings.blind packet` does and grades each item with the `params` of its first grade, under the `r__` custom id. An item whose run was replaced by its repeat is graded under the repeat's name. It writes `grader-repeat.jsonl` and `grader-repeat-meta.json`. [2]
- **`--setting dev`** calls no gate and reads `dev/questions.jsonl` and `dev/documents.json` through `load_dev_questions`. It grades every `answered` row of `results/answers/dev/` each time, since the second development pass replaces the first. It writes `results/grades/dev/grader.jsonl`, `grader-meta.json` (with `dev_info`) and `batches.jsonl`, and nothing else under `results/grades/`. The custom ids are `dev__<run>__<dev_id>`, all in group 2. [2]
- **Ledger and budget** are the same in every mode: the one ledger, the keys `<custom_id>#<attempt>`, and the limit min(T0 + L, 100). The development keys recur in the second pass, as SPEC 15 allows. The $15 of the development runs is one total for all their commands: each is given 15 minus the ledger total at its start. PLAN M5 now says "within $15 in all". [2]
- `grade_all` takes `batch_log`, and `filings.grade.main` takes `client`, `now`, `sleep` and `rand`, for its tests (SPEC 23). `grade_live` stays out of the command unless the CHECK of SPEC 11.1 fails and an amendment puts it in. [2]
- The $15 is below the sizing rule of SPEC 15 for the second pass's grading: a batch of 100 grades at 8,192 tokens reserves about $8 to $9. The wait and shrink rules of SPEC 11.1 let grading go on in smaller batches, so nothing changed.

### The api marker

`pyproject.toml` no longer declares it, and `addopts` is `-ra --strict-markers -m "not gpu"`. Lines 37 and 63 of `CLAUDE.md` no longer name it. `tests/conftest.py` still has its docstring line and the guard's exception for it; the test writer removes them, with T19.8, in the next pass. No test of the suite is marked `api`, so the plain run is unchanged. [1]

### Commands: arguments, files and exit codes

- **Exit codes** (SPEC 23): 0 when a command has done its work; 2 for a command line argparse refuses; 1, with the traceback, when a failed check raises. `hostrun --clocks`, `filings.readme` and `filings.edgar` keep the statuses their sections give. Every command runs from the repository root and makes the folders it writes into. [3]
- **`scripts/db.sh`** takes one argument, `start`, `status` or `stop`; anything else exits 2. `status` prints the container's state, or `absent`. [3]
- **SPEC 23.1** now gives each command's arguments and files: a new entry for `filings.retrieve`, with the layout of `results/retrieval/<setting>-summary.json`; the prompts file that `run_claude` reads; the four modes of `hostrun` and the form of `--stop-at`; the `main` of `packet`, `collect`, `numeric`, `summary`, `blind`, `readme`, `export.website` and `mcp_server`. `record_host` raises `PacketError` for a model file that differs, and `filings.freeze` raises `FileExistsError` when `config/freeze.json` exists. [4]
- **SPEC 14:** five commands take `--setting dev` (`retrieve`, `packet`, `run_claude`, `collect`, `grade`); `numeric`, `blind` and `summary` work on the test set only. The development set's files are named. [2]
- **SPEC 15:** a missing ledger has the total 0, and its first line creates it. **SPEC 16:** the files table adds the meta files, the batch logs, `blind-summary.json` and `edgar-demo.json`; the packets, the ledger, the batch logs and `planted.txt` have no meta. [4]

### TESTING rows

- **New:** T11.13, the development grading through `main`, twice, then a command line with `--setting dev` and `--repeat`; T11.14, the test set's grading run twice, the second sending only the new run's rows [2]; T14.14, `filings.freeze` with a freeze file already there; T15.9, a missing ledger [4].
- **Reworded, the tests unchanged:** the paragraph on time and sleep now names `filings.grade.main` with `grade_all` and `grade_live`. [2]
- **For the test writer, from the api marker:** `tests/conftest.py` and T19.8.

### Left open

- **`filings.ingest`** has no entry in SPEC 23.1. To settle: whether it checks each PDF against `pins/financebench.sha256` or `pins/dev.sha256` before parsing; what it does with a document already stored; whether it calls `create_schema`; which files it reads for `edgar`, and whether the accession in `EDGAR_{cik}_{accession}` keeps its dashes; the form it stores for an EDGAR document; and what `documents.sha256` hashes.
- **`filings.blind score`:** the layout of `results/grades/blind-summary.json`, and what it does with an empty or unknown label in `packet.csv`.
- **`scripts/planted.sh`** (TESTING P): its arguments, the names of the patches, how each patch names its tests, how the tree is restored, the lines of `results/planted.txt`, and its exit codes.
- The texts of the draft trace of SPEC 18: M12 settles them.

### Checks

- `uv run ruff check .`: "All checks passed!". `uv run ruff format --check .`: "81 files already formatted".
- The 3 `python` blocks of the Markdown files, each in its own file: `ruff format --check` passes, and `ruff check` passes but for F821 and F704, as before.
- `uv lock --check --offline`: 60 packages resolved. `uv.lock` is byte for byte as before the pass.
- `uv run pytest -q`: 492 failed, 36 passed, 25 skipped, 2 deselected, as before the pass: 487 `NotImplementedError` and 5 `FileNotFoundError`. The 2 deselected are the `gpu` tests, as before; no test of the suite was marked `api`.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 93 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.
- **Worked out twice:** the grading order of two and of four keys, by `random.shuffle` and by a reimplementation of it; $0.003 a grade and $0.012 for four, in fractions and in floats.

### Commits

In order:

1. Remove the api marker from the pytest settings and CLAUDE.md
2. Settle the grade command: its arguments, the development grading and the grader repeat
3. State the commands' exit codes and paths, and the arguments and statuses of scripts/db.sh
4. State each command's arguments and the files it reads and writes, with rows for a missing ledger and an existing freeze file
5. Add the log of the sixth fix pass, part b (this entry)

## 2026-12-15: The sixth fix pass, part c

Part b left three things open: the ingest command, the blind score and the planted-bug script. This pass writes them into SPEC and TESTING as they were decided after part b, and says how the development grading fits under the $15. No figure of the spec changed.

**Not run:** no API, GPU, ssh or SEC call, no container, no database, and no network, git included. Three local checks were run in a scratch folder outside the repository: that `git apply` skips a first line before the diff, and applies and reverses the rest; that an `EXIT` trap reverses an applied patch when the script is interrupted; and pytest's exit status for a failing, a skipped and a missing test.

The numbers in brackets are those of the commit list below.

### Ingest

- **SPEC 23.1** has a full entry for `filings.ingest`: `--corpus`, required; `IngestDocument`, `corpus_documents`, `check_files`, `store_document` and `main`; the inputs of each corpus, in a table; the order of the steps; what it writes; and its exit codes. [1]
- **Pins first.** Every file is checked against its pin before the database is reached or the model loaded. A file that is missing or differs raises `ValueError`, naming it, and nothing is written. The FinanceBench file is checked against its own pin before `load_documents` reads it, and SPEC 14 says so. For `edgar`, the pins are the `sha256` of the fetches in `results/edgar-demo.json`, for the submissions JSON and for each document. [1]
- **Storing.** `main` calls `create_schema`. Each document is stored in one transaction that deletes its rows and inserts them again, so a second run gives the same rows; the corpus's other documents are left as they are. `documents.sha256` is the SHA-256 of the file's bytes, which is its pin once the check has passed. Passages are embedded one document at a time, in batches of 32 from its first chunk (SPEC 5), so that a document stored again gets the same vectors. [1]
- **EDGAR.** The doc_id is `EDGAR_<cik>_<accession>`, with the accession without dashes, as in the document's URL. The form is `"Form "` and the form as filed, from the submissions JSON at the accession's index. The company is the name SPEC 19 gives the CIK: `3M`, `PepsiCo` or `Verizon`; the FinanceBench file was not opened to compare these with its `company` values. A document that is not UTF-8 raises `ValueError`. [1]
- **The form against section 4.** The two read differently. SPEC 4 called the EDGAR form "the form as filed, for example `Form 10-K`", but the form as filed is `10-K`, and `form_label`, the parser of section 4, refuses both `10-K` and `Form 10-K` (T4.4). Now SPEC 4 and 19 both say that the EDGAR form is built as `"Form "` and the form as filed, without `form_label`, which takes only the four `doc_type` values. A filed `10-K` gets the label of a FinanceBench `10k`, `Form 10-K`, and T4.4 is unchanged. [1]

### Blind score

- **Labels.** `packet.csv` is read with `csv.DictReader`, as `utf-8-sig`, in any row order. A label is stripped and lowercased, and must then be `correct`, `incorrect` or `declined`. An empty or unknown label, and a missing, repeated or unknown item, raise `ValueError` naming the item. The grader's label is taken as the draw takes it, and a main run counts as replaced when `grader.jsonl` has rows of its repeat. [3]
- **`blind-summary.json`** has exactly `meta`, `runs`, `pooled` and `disagreements`. `runs` holds the runs that have items, in the draw's order, each with `discordant`, `stratified` and `all`; `pooled` has the same three over every run. A cell has `value`, `ci95`, `agree`, `n` and `kappa`. A part without items is `null`, and so is a kappa of 0 / 0. A disagreement has `item`, `part`, `run`, `id`, `grader` and `owner`. [3]
- **Its readers.** The summary takes `blind_agreement` from `pooled.all`, and the grader rule takes `runs.nemotron-off.all` and `runs.haiku-1.all`. SPEC 23.1 adds `read_labels` and `blind_summary`. [3]

### Planted bugs

- **`scripts/planted.sh`** (TESTING P) takes no argument. It exits 2, and applies nothing, unless the tree is clean and the patches are well formed. Bug Pn is `tests/planted/P<n>.patch`, whose first line, `Tests:` and pytest node ids, names the tests that must catch it. For each patch, in order, the script runs `git apply`, the tests, `git apply -R`, and the tests again. A bug is caught when the tests exit with 1 with the patch applied and with 0 once it is reversed. Traps on `EXIT`, `HUP`, `INT` and `TERM` restore the tree however the script ends. [4]
- **`results/planted.txt`** has one line per patch, `P<n> <outcome> with=<status> after=<status> <node ids>`, then `<k> of <m> caught`. The script exits 0 when every bug is caught, and 1 otherwise. [4]
- **When it runs.** P4 and P15 are caught only by `db` tests, which are skipped until the database is up at M3. PLAN therefore moves the run that counts, with the check of `results/planted.txt`, from the end of M2 to the end of M3. M2 writes the script and the patches, and its exit allows H8's skip. [4]
- **Test names.** TESTING now states the rule that the tests already follow (`test_t7_1_…`, `test_t11_5d_…`, `test_h6_…`), so that a node id can be tied to its row. [4]

### The development budget

The $15 stays. The sizing rule of SPEC 15 asks that a command's budget cover its estimate and the bounds of the requests it may have in flight, which the shared $15 may not leave the second pass's grading. One sentence now says that the development commands may get less, and that their grading then sends smaller batches, by the shrink rule. No figure changed. [5]

### TESTING rows

- **New:** T4.7, the pins, and `main` stopping before any connection; T4.8 (db), `store_document` storing a document twice, then with fewer pages; T4.9, the EDGAR documents from handmade files; T4.10 (db, data), the stored rows of the development documents, whose `sha256` is the file's [1]; T11.15, `read_labels`; T11.16, `blind_summary` on six items [3]; H7, the planted patches; H8, `results/planted.txt` [4].
- **Changed:** the example doc_id of T4.3 loses its dashes, and what the row checks is the same [2]. The list of toy-database tests adds T4.8, and that of development-corpus tests T4.10. Section 4 is now "Chunks and ingest" [1].
- **Worked out twice:** the kappas of T11.16, 1/3, 7/11 and 5/11, in fractions from the shares of each label and from the confusion matrix, and again in floats, which agree within 1e-15; its `null` kappas both ways.

### Checks

- `uv run ruff check .`: "All checks passed!". `uv run ruff format --check .`: "81 files already formatted".
- The 3 `python` blocks of the Markdown files, each in its own file: `ruff format --check` passes, and `ruff check` passes but for F821 and F704, as before.
- `uv lock --check --offline`: 60 packages resolved. `uv.lock`, `pyproject.toml`, `tests/` and `filings/` are as before the pass.
- `uv run pytest -q`: 492 failed, 36 passed, 25 skipped, 2 deselected, as before the pass: 487 `NotImplementedError` and 5 `FileNotFoundError`.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 93 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, every relative link and anchor resolves, and the new `json` block of SPEC 11.3 parses. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Specify filings.ingest: inputs, pin check, one transaction per document, and exit codes
2. Write the EDGAR doc_id of T4.3 without dashes, as SPEC 19 now gives it
3. Specify blind score: label checks and the exact layout of blind-summary.json
4. Specify scripts/planted.sh, with rows for the patches and results/planted.txt
5. Say that the development commands may get less than the sizing rule asks
6. Add the log of the sixth fix pass, part c (this entry)

## 2026-12-15: Tests brought to the sixth fix pass (PLAN M1b)

The sixth fix pass, in its parts a to c, settled in SPEC and TESTING the places that the tests of M1 had left open. The tests and the stubs now follow those decisions, row by row. As at M1, the tests were written separately, before the code was seen, from SPEC, TESTING and DATA.

**Not run:** no network, API, GPU, ssh or SEC call. No container or database: Docker Desktop is running on the Mac and was left alone, nothing listens on 127.0.0.1:5435, so the `db` tests skip. The embedding model is not downloaded, so the `model` tests skip.

The numbers in brackets are those of the commit list below.

### The harness and the stubs

- The network guard is installed for the whole session and never lifted; the `api` lines of `tests/conftest.py` are gone. T19.8 now runs a copy of the harness on a test marked `api` and `slow` under `-m api`, `-m "api or db"` and `-m "not gpu"`, and the guard holds in each. [1]
- The stubs follow SPEC 23 as it now reads. [2]
  - `FreezeError`, `PacketError`, `PreflightError`, `RetryAfterError` and `EdgarStopped` subclass `RuntimeError`.
  - The time rule: `clock`, `now`, `sleep` and `rand` are keyword-only, with the defaults of SPEC 23. `filings.backoff.utc_now` exists, and raises `NotImplementedError` like the other code.
  - `run_setting(packet, repo, run_name, out_dir, …)`; `grade_all` takes `batch_log` and no `clock`; `filings.grade.main` takes `client`, `now`, `sleep` and `rand`; `Budget`, `answer_one`, `run_prompts`, `preflight`, `run_requests`, `collect` and `EdgarClient` take `now`; `read_stream` takes `clock` by keyword.
  - The three tools are annotated `-> dict`, which gives them no output schema in mcp 2.3.0; their registration is unchanged.
  - The types of SPEC 23.1, and the new names of `filings.ingest` and `filings.blind`.

### Rows

- **Changed:** T1.4 (the pins from the repository root) [3]; T2.1 (the checks in order, the field first in the message), T2.2 (`ValueError`), T2.3 (the pinned digest), T2.4 (PostgreSQL 17.12 and pgvector 1.0.0) [4]; T3.7 (`RuntimeError` naming the file and the page; T3's inputs are written as `\u` escapes, as TESTING writes them) [5]; T4.3 (the key without dashes), T4.4 (`ValueError`) [6]; T5.6 (510 tokens pass, 511 raise) [7]; T7.8 (the passages are the fused list cut at k, in order) [8]; T8.2 (the chunk text and the unrounded fused score) and every direct call of a tool, which returns a dict [9]; T9.4 (one final newline) [10]; T10.7, T10.12 (`PreflightError`, naming `/v1/models` or the prompt), T10.13 (the line of `data/runs/server.log`, x ≥ 8), T10.16 and T10.19 (the logged `application-clock setting found: …`) [11]; T11.2 (`pydantic.ValidationError`), T11.3 (432 bytes, $0.082984; f settles at $0.003), T11.10 to T11.12 (417 bytes, $0.082954, a fake `now`) [12]; T11.5 (b) and (d) (floats and bools) [13]; T12.4 and T12.5 as reworded [14]; T13.5 (the counts by status, `ungraded` included) [15]; T14.1 (rule `"1"`), T14.9 (`blind score` too), T14.10 (`run_setting` with its repository, from another working folder), T16.3 [16]; T15.4 (172 bytes, $0.0082192, the limit $0.0287672, the answer rows' keys), T15.6 (both `main` stop at the lock, before the gate) [17]; T16.1 (the id and the runs at fault) [18]; T19.1, T19.2, T19.4, T19.7 and T19.9 [19]; T20.5 to T20.8 (the exact messages, `Failure(None, None, True)`) [20]; H2 [21].
- **New:** T4.7 to T4.10 [6]; T10.13's line of the server log [11]; T11.13 and T11.14 [12]; T11.15 and T11.16 [13]; T13.5's own example [15]; T14.14 [16]; T15.9 [17]; H7 and H8 [21].
- Every test passes a fake `sleep` wherever a function takes one, and fakes of `now`, `clock` and `rand` where a checked value depends on them. Messages are read with `caplog`, by logger, level and text.

### Two decisions written in

- **SPEC 23.1**, at the end of the entry for `filings.freeze`: "The gated commands pass `[sources].dataset_file` of `config/eval.toml` as `dataset`." [22] T14.2 checks it, in `test_t14_2_grade_checks_the_dataset_that_eval_toml_names`: a frozen temporary repository names its dataset at a path of its own, and once one byte of that file changes, `filings.grade` stops with `FreezeError`, rule `"dataset"`, naming that path. Only `grade` is run, since SPEC 11.1 gives its order (lock, gate, `load_test_questions`) and no section orders the other commands' work after the gate.
- **PLAN**, the owner's to-dos: 1 (the sign-in with `ant auth login`, no API key, and the budget under the $100 cap) and 3 (Docker Desktop running) are done on 2026-12-15, and a new item 7 records the verdict rule, approved as written the same day. [23]

### Checks

- `uv run pytest -q`: 525 failed, 41 passed, 28 skipped, 3 deselected.
  - 515 failures are `NotImplementedError` from a stub.
  - 10 are `FileNotFoundError` for what M2 writes: `scripts/db.sh` (T2.3), `config/eval.toml` (T14.4, H5), `prompts/answer.txt` (T9.1), `prompts/grader.txt` (T9.4), and `tests/planted/` (5 tests of H7).
  - None fails for another reason.
- The 41 that pass need no code: T1.1 and T1.2, `DEFAULT_DSN`, T8.1 (the tools as registered), T10.11 (4), the schema of T11.1, T11.8, numpy's stream in T13.3, T19.8 (8), and H1 to H4, H6 and three checks of H7's own reading of TESTING P (22).
- Skipped: 15 `db` tests, 9 `model` tests, T21.1 to T21.3 until M4, and H8 until `results/planted.txt` exists (M3). Deselected: the 3 `gpu` tests; with `-m gpu` they skip, as `nvidia-smi` is not on PATH.
- `uv run ruff check .`: "All checks passed!". `uv run ruff format --check .`: "82 files already formatted".
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 94 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- A pytest output file written by mistake to `/tmp` while the tests were checked was deleted; it held test names and failure lines only.

### Still open

- **Which gated commands load the questions.** SPEC says so for `grade`, `retrieve` and `blind packet`. `collect` reads no `config/eval.toml`, so it cannot pass `[sources].dataset_file`; the others are only said to call the gate.
- **`run_cmd`'s default.** The prose of `verify_host` gives one, but the signatures of 23.1 do not; the stubs require it.
- **Small points the tests read one way:** whether `server_lines` and `vllm_pip_freeze` keep their newline (T14.10 strips it); whether `collect` adds keys to the meta (T16.2 checks a superset); where `run_meta` reads `pyproject.toml` (T11.13 and T11.14 put a copy in the repository); the form in which a message names a page or an item (T3.7, T11.15, T11.16 look for the number as a word); the ledger line's `command` (T15.9 checks its type); the order and amounts of T15.4's settlements and the reason of its `not_run` rows (not checked).
- **`scripts/db.sh`'s arguments and statuses** (SPEC 2) have no row, so no test checks them.
- **Kept stricter than the row's words, from SPEC:** T19.2 (the user agent's address appears nowhere else either), T15.6 (the folder holds only `data/api.lock`), T8.2 (the results in fused order), H7 (nothing else in `tests/planted/`).

### Commits

In order:

1. Never lift the network guard, and check T19.8 under any mark and -m
2. Bring the stubs to SPEC 23 of the sixth fix pass: RuntimeError bases, the time rule and the new names
3. Check T1.4's pins from the repository root, as SPEC now states
4. Bring section 2's tests to the ordered DSN checks, ValueError and the pinned image
5. Expect T3.7's RuntimeError naming the file and the page, and write T3's inputs as escapes
6. Add T4.7 to T4.10 for ingest, expect T4.4's ValueError, and take T4.3's key without dashes
7. Test T5.6 at the query limit of 510 tokens with the instruction
8. Check T7.8's passages against the fused list cut at k
9. Expect the MCP tools to return a dict, and T8.2's chunk text and unrounded score
10. Expect prompts/grader.txt to end with one newline (T9.4)
11. Bring section 10's tests to the stream, preflight, concurrency and clock-message rules
12. Bring the grading tests to exact bounds and a fake now, and add T11.13 and T11.14
13. Type the numeric checker's numbers, and add T11.15 and T11.16 for blind score
14. Write T12.4's percent and T12.5's batch line as the rows now state them
15. Check T13.5's counts of imputed rows, ungraded included
16. Bring section 14's tests to rule 1, blind score, run_setting's repository and dataset_file, and add T14.14
17. Bring section 15's tests to the byte count, the lock before the gate and a fake now, and add T15.9
18. Name the id and the runs at fault in T16.1, and give collect a fake now
19. Bring section 19's tests to ValueError, logged messages and the folders the code makes
20. Check the exact retry and Retry-After messages, and a network failure as Failure(None, None, True)
21. Add H7 and H8 for the planted bugs, and allow test@example.com in any file (H2)
22. Say that the gated commands pass [sources].dataset_file as the dataset
23. Mark the owner's sign-in, budget, Docker and verdict-rule decisions done on 2026-12-15
24. Add the log of M1b (this entry)

## 2026-12-15: The seventh fix pass

M1b left six points open ("Still open", above). Six rulings of 2026-12-15 settled them, and this pass writes them into SPEC and TESTING. No command does more than the rulings say, and no figure of the spec changed. `tests/`, `filings/` and the frozen paths are as M1b left them.

**Not run:** no network, API, GPU, ssh or SEC call, no container and no database. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, and ruff with no cache.

The numbers in brackets are those of the commit list below.

### The rulings

1. **Which gated commands load the questions**, decided per command from what it reads (SPEC 14, "Commands behind the gate"). `retrieve`, `grade`, `numeric`, `summary` and `blind packet` read a question or a reference answer, so they load the questions only through `load_test_questions(repo, dataset)`, with `dataset` the path that `[sources].dataset_file` of `config/eval.toml` gives. `packet`, `run_claude`, `collect` and `blind score` read none, so they call `gate(repo)` alone, for the `GateInfo` that their results record. The sentence that M1b added at the end of 23.1's `filings.freeze` entry named every gated command; it now names exactly the five. [1]
2. **`run_cmd` has no default.** It stays a required keyword argument of `record_clocks`, `verify_host`, `record_host` and `run_setting`, as the stubs have it, and `hostrun.main` passes a function that returns `subprocess.run(args, capture_output=True, check=True).stdout`. This replaces "the default is …" in the entry of `verify_host`. [2]
3. **Small points the tests read one way.** The tests' readings stand, and SPEC now states them:
   - `vllm_pip_freeze` and `server_lines` hold each line without its line end (SPEC 16). T14.10 accepts both forms for `server_lines`, and no test reads `vllm_pip_freeze` as `hostrun` writes it; this form is the simpler, and the one of T16.2's fixture. [3]
   - `collect` adds exactly `gpu_clocks`, `gpu_samples` and `collected`, and leaves the other keys of `meta.json` as they are, as T16.2 checks. `collected` is `run_meta(["filings.collect", "--setting", …, "--run", …], …)` with no further keys; T16.2 checks only that it has at least the ten keys of the meta. [3]
   - `run_meta` reads the `pyproject.toml` beside the `filings` package, `Path(filings.__file__).parent.parent`, and not that of the working folder. T16.2 runs `collect`, and so `run_meta`, from a temporary repository that has no `pyproject.toml`, so this is the only reading under which every test can pass. The copies that T11.13 and T11.14 put in their repositories are then not needed, and do no harm. [3]
   - A message names a page as `page <n>`, counted from 1, and an item of the blind packet as `item <k>` (SPEC 23, Messages). T3.7, T11.15 and T11.16 look for the number as a word of its own, which these forms give. [4]
   - A ledger line's `command` is the `command` given to `Budget`, as it is: `"filings.run_claude"` or `"filings.grade"` from those commands, and `""`, the default, otherwise (SPEC 15, 23.1). T11.13 already checks `"filings.grade"`; T15.9, whose `Budget` has no `command`, checks only that it is a string. [5]
   - In a Claude run, each attempt settles at the cost of its usage when it ends, so the settle lines of requests in flight come in the order their attempts end, which SPEC does not fix; and the rows that the budget keeps from running are `not_run` with the reason `budget` (SPEC 10.3, 15, 23.1). T15.4 checks the settlements' keys in any order, and neither their amounts nor the reason. Its row now gives the amounts, 0.000035 each, (100 × $0.10 + 50 × $0.50) per million, worked out in fractions and in floats, in its own commit. [5, 6]
4. **The dataset pins of T11.14.** T11.14's repository pins the real dataset in `[sources]` of `config/eval.toml`, and the handmade one in `freeze.json`. SPEC 14 was right as it stood: at run time `load_test_questions` compares the dataset with `freeze.json` only, and `[sources]` is compared once, by `build_freeze`. A sentence now says so, so that a test repository may pin a handmade dataset, of any number of questions, in `freeze.json` while its `config/eval.toml` holds the values of SPEC. [7]
5. **`scripts/db.sh`** gets a row, T2.5, which needs no Docker: a fake `docker` first on `PATH` logs its arguments and answers as the test tells it. SPEC 2 now pins what the row needs. The script runs as `scripts/db.sh <argument>` and finds `docker` on `PATH`. The inspect command of `status` also tells `start` whether the container exists, and its failure means only that the container is absent. `start` then runs `docker start filings-rag-pg`, or the create command and nothing else; `stop` runs `docker stop filings-rag-pg`. Any other docker command that fails ends the script with its status, and the usage case writes nothing to stdout and calls no docker. T2.5 runs in the default suite, with no `db` marker, and TESTING's note on messages adds it to the tests that read stderr. [8, 9]
6. **Stricter readings the tests kept**, confirmed. Their rows now say what the tests check: T19.2, neither the user agent nor its e-mail address on its own appears anywhere else; T15.6, the folder holds nothing but `data/api.lock`; T8.2, the results come in `fused` order (SPEC 8); H7, nothing else sits in `tests/planted/`, and a first line that ends in a carriage return fails. [10]

A pytest output file was written by mistake to `/tmp` during M1b, and deleted, as M1b's entry says. From now on, the stages write no file outside the repository.

### What the tests can be brought to

- T2.5, new.
- T14.10: `server_lines` without line ends. T16.2: `collected` with exactly the ten keys of the meta.
- T15.4: rows 4 and 5 with the reason `budget`, and each settlement of 0.000035. T15.9: `command` `""`.
- T3.7, T11.15 and T11.16: the forms `page 2`, and `item 2`, `item 4` and `item 6`.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "82 files already formatted".
- The 4 `python` blocks of the Markdown files, read through stdin: `ruff format --check` passes, and `ruff check` passes but for F821 and F704.
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 525 failed, 41 passed, 28 skipped, 3 deselected, as after M1b: 515 `NotImplementedError` from a stub and 10 `FileNotFoundError` for what M2 writes. H1 to H4, H6 and the three checks of H7's own reading pass.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at the last commit of M1b: `git diff` prints nothing for them. `uv lock --check` was not run, since uv keeps its cache outside the repository.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 94 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves. SPEC and TESTING have as many code blocks as before, so the tests that read a block by its index read the same one. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Say which gated commands load the questions and which call the gate alone
2. Give run_cmd no default: hostrun.main passes the subprocess function
3. Fix three points of the meta: line ends, collect's keys, and the pyproject.toml read
4. Say how a message names a page or an item
5. Fix the ledger's command, the order of settle lines and the reason of a budget's not_run rows
6. Give T15.4's settlement amounts, their order and the reason of its not_run rows
7. Say that at run time the dataset is compared with freeze.json only
8. Pin scripts/db.sh's calls and statuses, and add T2.5 with a fake docker
9. Name the failing calls of T2.5 plainly
10. Word T19.2, T15.6, T8.2 and H7 as strictly as their tests check
11. Add the log of the seventh fix pass (this entry)

## 2026-12-16: The eighth fix pass

M2 left sixteen points open, and M1c five. Rulings of 2026-12-16 settled them, with one decision, on Nemotron's GPU hours, and this pass writes them into SPEC and TESTING. Where SPEC was silent, it now says what the code does; three rulings change what the code must do (below). No figure of the spec changed. `tests/`, `filings/` and the frozen paths are as M2 left them, at 139c57b.

**Not run:** no network, API, GPU, ssh or SEC call, and no container. PostgreSQL was down, so the `db` tests were skipped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the check of `scripts/db.sh`'s outputs ran with a fake `docker` in a folder there, removed afterwards. The check of the 52 gold answers (ruling 4) read only the `answer` field of the dataset, as T11.5 (a) does, and printed counts.

The numbers in brackets are those of the commit list below.

### The rulings

**A. Two planted bugs whose patch differs from its row.** The patches stand, and the rows now say what they plant. [1]

1. P10: SPEC 19, step 3, has the EDGAR attempt raise `EdgarStopped` on a 403, which is never retried, so adding 403 to the helper's retried statuses alone would fail T20.3 only. The patch also makes the attempt pass the 403 to the helper.
2. P15: `doc_id` is declared `COLLATE "C"` (SPEC 23.2), so an `ORDER BY` without the clause still sorts by code point, and dropping the clause would go uncaught. The patch orders by `COLLATE "default"`, en_US.utf8 in the image.

**B. Rules SPEC was silent on, written as the code has them.**

3. A command that loads the questions calls `gate(repo)` first, then reads `[sources].dataset_file`, then calls `load_test_questions`, which runs the gate again (SPEC 14). [2]
4. A number with the suffix `%` or `bn` takes no scale word from the next word, and parentheses alone do not stop a bare year: `(2022)` is one, while `(2,022)`, `(2022) million` and `($2022)` are not (SPEC 11.2). The ruling's third example, `$(2022)`, is no number at all, since the pattern of 11.2 puts `(` before `$`; SPEC says so and gives `($2022)`. None of the 52 single-number gold answers is affected: each is one word, so no next word is read; none has a parenthesis or the suffix `bn`; and none has a value from 1900 to 2100. 15 of them end in `%`. [4]
5. `nemotron-off` rows are never `refused`, and `impute` raises `ValueError` for one (SPEC 13, 23.1). [5]
6. Cohen's kappa is undefined when p_e = 1, that is when both raters give every row one and the same label: `cohen_kappa` raises `ValueError`, and the results write `null` (SPEC 11.2, 11.3, 17, 23.1). The formula is written out as T11.6 uses it. [6]
7. A bad citation counts once for each time it is cited, and `final_answer` splits lines with `str.splitlines()` and strips whatever whitespace Python's `\s` matches (SPEC 10.3). [7]
8. A query that has more than 510 tokens with its instruction raises `ToolError`, from the `ValueError` of `embed_query`, naming the limit: check 4 of SPEC 8. It comes back as a generic tool error today, so the code changes to match. T8.10, new, checks it. [8]
9. An EDGAR citation's label is the header of section 4 followed by `" (page of the HTML as split here)"` (SPEC 8). T8.8 gets a `db` case, `get_page` on a toy EDGAR document, and joins the toy-row tests. [9]
10. `PGHOSTADDR` or `PGSERVICE` set to the empty string counts as set, as does a key of the DSN with an empty value (SPEC 2). [10]
11. A usage without a `cache_creation` breakdown is priced as 5-minute cache writes (SPEC 12.6). [11]
12. An error row's reason is the exception's class name and the HTTP status, or the class alone when there is no status (SPEC 16). The class is the one raised: the SDK raises a 529 response as `OverloadedError`, so its reason is `OverloadedError 529`, while `APIStatusError 529`, the ruling's example, is that of an `overloaded_error` event in a stream. SPEC gives both. [12]
13. A main run is final when every answered row is graded and the run did not fail, or when a fully graded repeat replaced it; until then `blind packet` and `grade --repeat` raise `RuntimeError` (SPEC 11.3). A request missing from a batch's results counts as `errored` (11.1, step 3). The stratified draw raises `ValueError` for a pool of fewer than 2 ids (11.3), and T11.7 gets that case. [13, 14]
14. `verify_packet` returns `{"packet", "sha256"}`; `run_setting` rebuilds the meta's `command` and `stop_at_utc` from the clocks; a stream that ends before `data: [DONE]` raises `ConnectionError` and is retried as a network error; `split_html_pages` takes Python's `\s` as whitespace, splits at a page break inside a hidden element, and keeps empty pages (SPEC 10.1, 16, 19, 23.1). [15]
15. The ending " (from the repeat run …)" goes before the full stop of the wording; in "differs by [d] points", d is signed, Nemotron minus Haiku; and the requests that succeeded are those whose status is `answered`, `refused` or `no_answer` (SPEC 12.4, 12.6, 13, 17). Latency is taken, as `filings.summary` takes it, over those that have both times. The code puts the ending after the full stop today, so it changes to match. [16]
16. `build_freeze` uses the rule `"dataset"` for the dataset and `"2"` for the rest, and a missing or malformed `docs/amendments.json` fails rule 2 once rule 1 holds, by the entry checks that `filings.freeze` makes (SPEC 14). [3]

**C. Nemotron's GPU hours** (SPEC 12.6, 16, 23.1). The summary read them from the git-ignored `data/runs/<setting>/<run>/rows.jsonl`, and wrote `null`, with a WARNING, when that file was missing. That broke the rule that README's numbers come only from `results/`: CI, and any machine without the GPU session's files, would get `null`. The ruling: the summary computes the hours from committed files under `results/` only.

Neither the answer rows nor the run meta hold the span of 12.6, from the first request sent to the last response ended. `ttfa` and `total` count from each row's own send, so the first send is lost. `started_utc` and `ended_utc` are whole seconds, and their span also takes in the preflight, one `/tokenize` request per prompt, and the retries of the rows that end in error. So `collect` adds one key to the collected meta, `wall_seconds`: the largest `t_end` of `rows.jsonl` less its smallest `sent`, as the summary computed it, or `null`. It is the smallest addition: one float, in the meta file next to the answer rows, with no change to the answer rows of either engine. T16.2 checks it: 11.5 on its fixture, whose rows are sent at 100.0 and 110.0 and end 1.5 later, worked out in exact fractions and in floats. [17, 18]

**D. Left over from M1c.**

17. `scripts/db.sh`'s usage begins `usage: scripts/db.sh`; `status` prints only the state line; `start` hides the inspect's output, and the docker call after it, like that of `stop`, prints as docker prints; a failing inspect's stderr is hidden (SPEC 2, T2.5). The fake `docker` of T2.5 now prints on stderr too, so that the row can check what is hidden. [20]
18. T2.5, T15.9 and T16.2 now say what their tests check: the `exited` state, and status 0 when no call fails; the ledger line's `command` when a command is given; `collected`'s `command` and gate fields. [19, 21]
19. T8.3: the message about page 0 names it as `page 0`. [22]
20. H7: an empty folder in `tests/planted/` is invisible to git, and so is not counted. [23]

The expected values added here were computed twice, by two methods, and TESTING's note on how they were made now gives their date. [24]

### What the tests can be brought to

- T8.10, new (`model`), and T8.8's `get_page` case, new (`db`).
- T11.7: the case of a short pool.
- T16.2: `wall_seconds` among the keys that `collect` adds, and its value 11.5.
- T2.5: the start of the usage, an empty stderr when `status`'s inspect fails, and the outputs of `start` and `stop`, with a fake that also prints on stderr.
- T8.3: `page 0`.

### What the code can be brought to

- `filings.mcp_server.search_filings`: check 4 of SPEC 8.
- `filings.collect`: the key `wall_seconds`. `filings.summary`: the GPU hours from it, and no read of `data/runs/`.
- `filings.summary`: the repeat ending before the full stop of the verdict's wording.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "83 files already formatted".
- The 4 `python` blocks of the Markdown files, read through stdin: `ruff format --check` passes, and `ruff check` passes but for F821 and F704.
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 579 passed, 28 skipped, 3 deselected. The skips are the 15 `db` tests, with PostgreSQL down, the 9 `model` tests, the 3 tests of the development questions, and H8.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at 139c57b: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 134 files read. It found no question text, no 6-word run of a question or of an answer, and no whole answer of 8 characters or more.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves. SPEC and TESTING have as many code blocks as before, so the tests that read a block by its index read the same one. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Word P10 and P15 as their patches plant the bugs
2. Say that a command that loads the questions calls the gate before it reads the dataset path
3. Give the rules of build_freeze's errors and of a bad amendments file
4. Say that a % or bn suffix takes no scale word and that parentheses do not stop a bare year
5. Say that nemotron-off rows are never refused, and that impute raises for one
6. Say that kappa is undefined, and written as null, when p_e is 1
7. Say how final_answer splits lines and strips whitespace, and count each bad citation
8. Add check 4 of SPEC 8: a query too long for the model is a ToolError naming the limit
9. Give the exact label of an EDGAR citation, and check it in T8.8
10. Say that an empty PGHOSTADDR or PGSERVICE counts as set for the DSN guard
11. Price cache writes without a duration breakdown as 5-minute writes
12. Say what an error row's reason holds: the exception's class and the HTTP status
13. Define a final main run, count a missing batch result as errored, and stop a draw with too few ids
14. Add T11.7's case of a stratified pool with too few labelled ids
15. Pin four points of the GPU client and the EDGAR split as the code has them
16. Place the repeat ending before the full stop, sign d, and define the requests that succeeded
17. Take Nemotron's GPU hours from a wall_seconds key that collect writes into the run's meta
18. Check T16.2's wall_seconds, 11.5, and give the fixture's send and end times
19. Word T2.5 as its tests check: the exited state, and status 0 when no call fails
20. Pin scripts/db.sh's usage line and what each argument prints
21. Word T15.9 and T16.2 as their tests check: a given command, and collected's values
22. Say that T8.3's message about page 0 names it as page 0
23. Say in H7 that an empty folder in tests/planted/ is not counted
24. Date the expected values that the eighth fix pass adds
25. Add the log of the eighth fix pass (this entry)

## 2026-12-16: The eighth fix pass, part b

The eighth fix pass wrote rules into SPEC that no row of TESTING checked. A ruling of 2026-12-16 asked for rows, or cases on existing rows, for them, and this part adds them. On the way, SPEC 13 now says what it was silent on: a d or a bound that rounds to −0.0 is written `0.0`. Ruling 3, the gate called before the dataset path is read, needs no row, since the tests of the gate coming first cover it. No expected value already in TESTING changed. `tests/`, `filings/` and the frozen paths are as at c82813d.

**Not run:** no network, API, GPU, ssh or SEC call, and no container. PostgreSQL was down, so the `db` tests were skipped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the new cases were run against the code in memory or, when they need files, in folders there, made with the tests' own helpers or by hand and removed afterwards.

The numbers in brackets are those of the commit list below. Each ruling keeps its number from the eighth fix pass.

### The rows and cases

- Ruling 4: T11.5 (d), seven rows: `5% million` is 5 percent and `5bn million` is 5 × 10^9, the next word unread; `(2022)` is a bare year, while `(2,022)`, `(2022) million` and `($2022)` are candidates, each negative; `$(2022)` is no number. [1]
- Ruling 5: T13.5: `impute` raises `ValueError` for a `refused` row of side `"a"`, under each of the three rules. [2]
- Ruling 6: T11.6: `cohen_kappa` raises when both raters give every row `correct`, so that p_e = 1, and gives 0 when one gives `correct` and the other `incorrect` to every row, so that p_e = 0. T11.16: its `None` kappas are those of cells where p_e = 1, and with item 3's labels both `correct`, the `all` cell of `nemotron-off`, of two items, is `None` too. [3]
- Ruling 7: T10.9: a line ended by CRLF with tabs around the answer, two final lines split at U+2028, and a line led by U+3000 with no-break spaces around the answer. T10.10: `[P7][P7]` with n = 5 counts 2. [4]
- Ruling 10: T2.1: `hostaddr=''` and `?service=` in a DSN, and `PGHOSTADDR` and `PGSERVICE` set to `""` in the environment, are each refused. [5]
- Ruling 11: T10.2: 2,000 cache-write tokens without `cache_creation` cost 0.000285 at the 5-minute price, and a split of 500 and 1,500 costs 0.0003975. T11.3's new case prices a grade's 1,000 such tokens at the batch price: 0.0055. [6, 7]
- Ruling 12: T10.5: the 400's reason, `BadRequestError 400`, and three clients that always fail, whose rows end as `OverloadedError 529`, `APIStatusError 529` and `APIConnectionError`. [8]
- Ruling 13: T11.3: a request with no entry in its batch's results, and one whose entry has the type `"unknown"`, are each `errored`, settled at 0, logged as a WARNING and retried. T11.17, new: `blind packet` and `grade --repeat` raise `RuntimeError` while `haiku-1` is not final, in each of the three ways that SPEC 11.3 names, and reach the draw once a graded repeat stands in for it. [7, 9]
- Ruling 14: T10.21, new: a GPU stream that ends before `data: [DONE]` is retried as a network error, and its row ends as `ConnectionError` after 3 attempts; an HTTP 500 each time ends as `HTTPError 500`. T19.7: three documents, for runs of `\s` whitespace, a break inside a hidden element, and empty pages. T14.10: the meta's `command` and `stop_at_utc` without a stop line and with two stop lines, and what `verify_packet` returns. [10, 11, 12]
- Ruling 16: T14.13: each error of `build_freeze` with its rule, `"2"` or `"dataset"`. T14.8: five commits after F that leave `docs/amendments.json` missing or malformed, each failing rule 2. [13]

**−0.0.** `filings.summary` writes each d and bound of the verdict's wording with `format(x, ".1f")`, and writes `-0.0` as `0.0`. SPEC 13 now says so, and SPEC 23.1 names the function, `points`, so that T13.12, new, can check it. The code has it today under a private name, `_points`. [14, 15]

**How the values were computed,** each twice:

- T11.5 (d): by hand from SPEC 11.2, and by a second implementation of the candidate rule written from SPEC's text alone.
- T10.9 and T10.10: by hand, and by a second implementation from SPEC 10.3's text that ends lines where Python's documentation of `str.splitlines()` says and strips by `str.isspace()`.
- T11.6 and T11.16: in exact fractions, and by hand.
- T2.1: by SPEC 2's rule, and from psycopg's `conninfo_to_dict`, which keeps both empty keys.
- T10.2 and T11.3: from the prices of SPEC 1, in exact fractions and in floats.
- T10.5: by SPEC 16's rule, and from the SDK's own choice of class for a status, `BadRequestError` for 400 and `OverloadedError` for 529.
- T10.21: the delays of SPEC 20, u × 2^k, in fractions and in floats; the reasons by SPEC 16.
- T11.17: by SPEC 11.3's definition of a final run, and by counting the rows, 6 `error` rows against the 5 allowed.
- T19.7: by hand from SPEC 19 and 3.2, and by a second splitter written apart from `filings/edgar.py`.
- T14.10: with datetimes, and in exact fractions rounded half up.
- T13.12: with `format`, and in exact decimals rounded half to even.
- T14.8 and T14.13 hold rules, not computed values, read from SPEC 14.

Every new row and case passes against the code at c82813d, but T13.12, which needs the public name.

### What the tests can be brought to

- T2.1, T10.2, T10.5, T10.9, T10.10, T11.3, T11.5 (d), T11.6, T11.16, T13.5, T14.8, T14.10, T14.13 and T19.7: the new cases. T10.21 and T11.17, new. All pass against today's code.
- T13.12, new: it fails until `filings.summary` has `points`.

### What the code can be brought to

- `filings.summary`: `points`, the public name of `_points`.

### Left open

- README's block shows no kappa, and `grader_checks.numeric_kappa` of `results/summary.json` is computed only inside `filings.summary.main`, which no row runs from end to end. The summary's other figures that the eighth fix pass pinned are in the same place: the repeat ending before the full stop, the sign of d, and the GPU hours from the meta. Their parts outside the summary are checked: `cohen_kappa` (T11.6) and `wall_seconds` (T16.2).
- With no `results/grades/grader.jsonl` at all, `blind packet` and `grade --repeat` raise `FileNotFoundError` from reading it, not the `RuntimeError` of SPEC 11.3, which does not name that case. Each case of T11.17 has the file.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "83 files already formatted".
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 579 passed, 28 skipped, 3 deselected, as before. The skips are the 15 `db` tests, with PostgreSQL down, the 9 `model` tests, the 3 tests of the development questions, and H8.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at c82813d: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 134 files read, and nothing found.
- **The documents:** every table row has its header's number of cells, and every relative link and anchor resolves. SPEC, TESTING and LOG have as many code blocks as before. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Check the candidate rules of a suffix that takes no scale word and of a bare year in parentheses
2. Check that impute raises for a refused row of nemotron-off
3. Check that kappa is undefined when p_e is 1, in cohen_kappa and in the blind summary
4. Check how final_answer splits lines and strips whitespace, and that each bad citation counts
5. Check that the DSN guard refuses an empty hostaddr or service, in the DSN or the environment
6. Check that an answer's cache writes without a duration split are priced as 5-minute writes
7. Check that a missing batch result, or one of an unknown type, counts as errored
8. Check the reason of a Claude error row: the class, and the status when there is one
9. Add T11.17: the blind packet and grade --repeat wait until both main runs are final
10. Add T10.21: a GPU stream that ends before [DONE] is retried as a network error
11. Check that the EDGAR split collapses any whitespace, counts a hidden break, and keeps empty pages
12. Check the GPU run's command and stop time, rebuilt from the clocks, and what verify_packet returns
13. Check the rules of build_freeze's errors and of a missing or malformed amendments file
14. Say that a d or bound that rounds to -0.0 is written 0.0, by a points function of filings.summary
15. Add T13.12: the wording's points, with -0.0 written 0.0
16. Date the expected values that part b of the eighth fix pass adds
17. Add the log of part b of the eighth fix pass (this entry)

## 2026-12-16: The eighth fix pass, part c

Part b left two points open. Two rulings of 2026-12-16 settle them. A row of TESTING now runs `filings.summary.main` from end to end, since every README figure comes from `results/summary.json`, and a fix there after the freeze would need an amendment. And a missing `results/grades/grader.jsonl` means that no main run is final. This part writes both into SPEC and TESTING. For the new row, SPEC 12.5, 13 and 17 now say what they were silent on, each time as `filings.summary` already does it: those are choices to confirm. No expected value already in TESTING changed. `tests/`, `filings/` and the frozen paths are as at c82813d.

**Not run:** no network, API, GPU, ssh or SEC call, and no container. PostgreSQL was down, so the `db` tests were skipped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the fixture of T17.6 was built in a folder there, as a git repository with the identity `test` and no global or system configuration, run against the code in memory, and removed afterwards.

The numbers in brackets are those of the commit list below.

### The rulings

- Ruling 1, the summary row: T17.6, new, in TESTING 17, since SPEC 17 defines `results/summary.json`. [7]
- Ruling 2, no `grader.jsonl`: SPEC 11.3 now says that while `results/grades/grader.jsonl` does not exist, no main run is final, so that `blind packet` and `grade --repeat` raise its `RuntimeError`, naming that file, and not `FileNotFoundError`. [1] T11.17 has it as a fifth case, from the repository as T11.14's first call leaves it, with nothing written under `private/` or `results/grades/`. [2]

### What SPEC now says for T17.6, to confirm

Each is what `filings.summary` does today, and T17.6 checks each.

- SPEC 12.5: the mean tokens are over the requests that succeeded (12.4) whose row gives the count, as latency and cost are. Over every row, `haiku-1-repeat`'s means would count its `error` row. [3]
- SPEC 13: McNemar is on the 150 pairs of the primary imputation. The other comparisons, the subsets included, pair the indicators of 12.1 with no imputation, and their bootstrap takes n, the number of pairs, for 150, with a generator of its own from the same seed. [4]
- SPEC 17: without `results/retrieval/<setting>.jsonl`, `citation_correct` and `citation_correct_among_correct` are `{"value": null, "n": null}`, while `no_valid_citation`, from the answer rows alone, is given; a setting without its retrieval summary is left out of `retrieval`. [5]
- SPEC 17: the subsets of `other_comparisons` come in the order of `by_doc_type`, then of `by_question_type`. `a` and `b` name the runs compared: a repeat under its own name where it stands in for its run, and a run not made under its name of SPEC 13. A comparison with a run not made, or not graded in full, has `null` figures. `numeric_agreement` and `numeric_kappa` pool every row of `numeric.jsonl` whose `agree` is not `null`. What each figure of `grader` counts, and the order and the strings of `prices`. [6]

### T17.6

The fixture is the smallest that the ruling's list needs:

- three runs of 150 handmade questions: `nemotron-off`; `haiku-1`, which fails with six `error` rows; and `haiku-1-repeat`, which stands in for it, with a `refused`, a `no_answer` and an `error` row. Every status and label of SPEC 10.3 and 11.1 occurs but `not_run`;
- the primary pairing gives `inferior` and the one favouring Nemotron `inconclusive`, so the verdict is `inconclusive`, in the wording that has all eight bounds. There is no `blind-summary.json`, so it is provisional. The numeric check's d, −15.0 points with an interval that includes 0, is disclosed with its sign, and the repeat ending comes before the full stop;
- under "refusals count" the bootstrap's U is −10.0, which is not below −10, so that pairing's verdict is `inconclusive`. Its sensitivity verdict would be `inconclusive` even if U were taken as below −10, since the pairing favouring Nemotron is not `inferior`;
- the numeric checker disagrees with the grader on 5 of `nemotron-off`'s 20 rows and on 2 of `haiku-1-repeat`'s, which makes kappa 221/305. A copy of the tree whose `numeric.jsonl` keeps its 39 rows that both label `correct` gives kappa `null` (p_e = 1) and d = 0.0, which is not disclosed;
- the meta's `wall_seconds` is 2,700 s, and a decoy `rows.jsonl` under `data/runs/` spans 1,800 s;
- the questions have SPEC 12.1's document types (112, 15, 9 and 14) and question types (50 each), so every cell and subset is filled.

Nothing in `filings.summary.main` needs the real data or runs. T17.6 leaves out, as the ruling's list does, the retrieval figures, citation correctness with retrieval rows, the blind agreement, the grader repeat, the ledger total, the flips, the `shared` runs, and the wordings of `passes`, `inferior`, `inconclusive (grader)` and `no verdict`. Each can be reached with synthetic files in the same way.

**How the values were computed,** each twice, and only then compared with the code:

- the counts: from the fixture's rules, enumerated, and from its files as written, with the labels taken from `grader.jsonl`;
- the Wilson intervals: in 80-digit decimals and in floats, within 1e-15;
- the bootstraps: by SPEC 13's numpy code with n for 150, and by draws of 12,500 rows at a time from the same generator, with integer sums and the linear quantile in exact fractions. They gave the same values;
- the Tango intervals: by bisection in 80-digit decimals and in floats, within 4e-15. The Newcombe intervals: in decimals and in floats;
- kappa, McNemar, the differences, means, rates and costs, and the grader's `usd`: in exact fractions from the fixture's rules, and in floats from its files. The GPU cost, 4.024, is also `gpu_per_1000(2700, 150)` of T12.5;
- the verdict text: from SPEC 13's wording, read out of SPEC's table and filled in by a program, and written out by hand. The two texts are the same. No bound or d lies within 1e-6 of a value where `points` would round the other way.

### Against today's code

- T17.6 fails on two values, in both trees, and matches every other value, the Tango bounds within 4e-11 (the code bisects to 1e-12):
  - `nemotron-off`'s `cost_per_1000_usd.list` is 2.6826666666666665, not 4.024. `read_results` takes the hours from `data/runs/single/nemotron-off/rows.jsonl`, the decoy, and not from the meta's `wall_seconds`, against SPEC 12.6 and 23.1. Without the decoy it writes `null`, with a WARNING.
  - `verdict_text` has the repeat ending after the full stop, `… [-22.7, -7.0] points). (from the repeat run haiku-1-repeat) The grader's …`, against SPEC 13. In the copy, the text ends with the ending and no full stop.
- T11.17's fifth case fails: both commands raise `FileNotFoundError` from reading `grader.jsonl` (`_packet` in `filings/blind.py`, and the `--repeat` branch of `main` in `filings/grade.py`). They write nothing under `private/` or `results/grades/`.

### What the code can be brought to

- `filings.summary`: the GPU hours from `wall_seconds` of `results/answers/<setting>/<run>-meta.json`, reading nothing under `data/runs/`; the repeat ending before the wording's full stop.
- `filings.blind` and `filings.grade --repeat`: a missing `grader.jsonl` raises the `RuntimeError` of SPEC 11.3, naming the file.

### Left open

- SPEC 11.2 reports the agreement with the numeric checker "per run and pooled", and counts the rows left out. `results/summary.json` holds the pooled cell only, now pinned in SPEC 17, and per run only `n_a` and `n_b` in `main_comparison`. Whether to add a cell per run, and the counts, is a ruling to make.
- `filings.summary` lets a repeat stand in for its run as soon as the repeat's answer rows exist, while SPEC 11.3 replaces a run once `grader.jsonl` has rows of its repeat. The two differ only while a repeat is answered and not yet graded: the code then writes a `null` main comparison, where SPEC's rule would give `no verdict` from the failed run. In T17.6 the repeat is graded, and they agree.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "83 files already formatted".
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 579 passed, 28 skipped, 3 deselected, as before. The skips are the 15 `db` tests, with PostgreSQL down, the 9 `model` tests, the 3 tests of the development questions, and H8.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at c82813d: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 134 files read, and nothing found.
- **The documents:** every table row has its header's number of cells, 86 tables with 732 body rows, seven of the tables new; every relative link (35) and anchor (10) resolves. SPEC, TESTING and LOG have as many code blocks as before. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Make a missing grader.jsonl a RuntimeError of the blind draw
2. Add the case of a missing grader.jsonl to T11.17
3. Say over which requests the mean tokens are taken
4. Say which pairs McNemar and the other comparisons take
5. Say what the summary writes without the retrieval files
6. Fill in SPEC 17's rules for the comparisons, grader figures and prices
7. Add T17.6, an end-to-end row for filings.summary.main
8. Date and describe the methods of the values that part c adds
9. Add the log of part c of the eighth fix pass (this entry)

## 2026-12-16: The eighth fix pass, part d

Part c left two points open, and filled gaps of SPEC to match the code. Rulings of 2026-12-16 confirm those gaps as filled and settle the rest: the agreement with the numeric checker goes into `results/summary.json` per run; a repeat stands in for its failed run only once it is final; a unit row checks the verdict text of every outcome; and a second end-to-end row covers what T17.6 leaves out. This part writes them into SPEC and TESTING. No expected value already in TESTING changed: T17.6 gains the values of the new key, and one sentence of its fixture now says which of the repeat's questions are answered, as its counts already had it. `tests/`, `filings/` and the frozen paths are as at c82813d.

**Not run:** no network, API, GPU, ssh or SEC call, and no container. PostgreSQL was down, so the `db` tests were skipped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the fixtures of T17.6, its two copies and T17.7 were built in a folder there, as git repositories with the identity `test` and no global or system configuration, run against the code in memory, and removed afterwards.

The numbers in brackets are those of the commit list below.

### The rulings

- Ruling 0: the gaps that part c filled are confirmed as written: the means of SPEC 12.5 over the requests that succeeded; McNemar on the pairs of the primary imputation; the other comparisons on the indicators of 12.1, with no imputation, n pairs and a generator each from the same seed; the order, names and `null` figures of `other_comparisons`; `grader_checks` pooling every row, the failed run's included; the `grader` and `prices` strings; and the `null` citation figures without the retrieval files. Nothing changed for it.
- Ruling 1, the agreement per run: SPEC 17 adds `numeric_agreement_by_run` to `grader_checks`, and SPEC 11.2 points to it. [1] T17.6 and its first copy have its values. [7]
- Ruling 2, when a repeat stands in: SPEC 13 says that a repeat takes the failed run's place only once every `answered` row of the repeat has a grade, which makes the run final (11.3). Until then the failed run is in use, in the main comparison and in the other comparisons, and the verdict is `no verdict`. [2] SPEC 17 says what the summary writes meanwhile. [3] T17.6 has a second copy in which the repeat is answered but not graded. [8]
- Ruling 3, the verdict text: SPEC 23.1 publishes `verdict_text`, and SPEC 13 says how `no verdict` names the failed runs [4] and that it has no repeat ending [9]. T13.13 gives the exact text of 16 calls. [10]
- Ruling 4, the second end-to-end row: SPEC 17 says that the retrieval figures are copied from the summary files [5], and T17.7 is new [11].
- A wording fix: T17.6's fixture now says that the repeat answers questions 141, 142, 143, 145 and 146, where `haiku-1` has `error` rows, since "by `haiku-1`'s rule" could be read to take those in. Its counts already had them answered. [6]

### What SPEC now says, to confirm

SPEC was silent on each of these, and each is a choice:

- SPEC 17, `numeric_agreement_by_run`: `null` while `numeric.jsonl` does not exist, else one entry for each entry of `runs` that has rows in the file, in that order, with exactly the keys `setting`, `run`, `value`, `ci95`, `agree`, `n`, `unparsed` and `ungraded`. `n` counts the rows whose `agree` is not `null`, and `value` and `ci95` are `null` and `[null, null]` when it is 0. `unparsed` counts the checker's `unparsed` rows and `ungraded` the grader's `ungraded` ones, so a row can count in both, and a row not graded yet never counts in `ungraded`. There is no kappa per run, which the ruling did not ask for. [1]
- SPEC 17, a run not graded in full: its four label counts, `declined_rate`, `citation_correct_among_correct`, and the `value`, `ci95` and `correct` of each accuracy cell are `null`, while `n` and the figures that need no label are given. Today's code already writes this. [3]
- SPEC 17, `main_comparison`: every figure is `null` while a run in use is not made or not graded in full, or while `numeric.jsonl` does not exist, as today's code writes it. With `no verdict` it holds the figures of the runs in use, the failed run's included, with `provisional` false and `disclosed` false for each check that has items. [3]
- SPEC 13, the wording of `no verdict`: [run] is the failed run, never its repeat, and [k] its own count; ", and so does its repeat" when the repeat in use failed too; two clauses joined by "; ", `nemotron-off` first, when both runs failed; and no repeat ending, whatever `repeats` holds. [4, 9]
- SPEC 23.1, `verdict_text`: plain tuples, not the code's own types, so that a test can call it, with `n`, `margin` and `max_failed` at 150, 10.0 and 5; `failed` holds (run, count, whether its repeat is in use and failed too). `final_verdict` counts the rows of the runs in use, a repeat once it stands in. [2, 4, 9]
- SPEC 17, `retrieval`: copied from `overall` of `results/retrieval/<setting>-summary.json`; the summary computes none of it. [5]

### T17.6's second copy, T13.13 and T17.7

- **The second copy** has `grader.jsonl` without the repeat's 147 rows, and `numeric.jsonl` with `grader_label` and `agree` `null` in its 20 rows. The runs in use are `nemotron-off` and `haiku-1`, which failed with six `error` rows, so the text is that of `no verdict` for `haiku-1` alone, and every figure is that of `nemotron-off` against `haiku-1`. Its numeric check excludes 0, −25.0 points in [−46.9, −3.8], and is not disclosed, since `no verdict` comes first. The repeat keeps an entry in the agreement per run, with 20 rows and `n` 0.
- **T13.13** calls `verdict_text` 16 times. Passes, inferior, inconclusive and the inconclusive wording after a primary `inferior` each come with and without the prefix and the ending; one call has two endings, in order; disclosed checks of both kinds come in order, in case 4 with intervals that end at 0; bounds of −0.04 and 0.04 are written `0.0`; `inconclusive (grader)` comes from the blind check, and from the numeric checker when both exclude 0; `no verdict` covers one failed run, a failed repeat and both runs, and adds no ending for a repeat in use. Each call's `FinalVerdict` is one that `final_verdict` returns for the same intervals and checks (T13.9). Case 10 is T17.6's text, and case 14 that of its second copy.
- **T17.7** adds to T17.6's fixture `haiku-2`, with `haiku-1`'s rows; the two shared runs; retrieval rows and summaries; a blind summary as `blind score` writes it, for 48 items made up rather than drawn; a grader repeat with three changes; and T15.2's first ledger. The retrieval figures are made up and differ from what the rows would give. A citation lies on the gold page by a rule for each setting; in `shared` the other passage lies on the same page number of another document. The blind check, 14 of 21 against 20 of 21 (T13.11's third row), excludes 0, so the verdict is `inconclusive (grader)`, with the numeric check still disclosed. `shared/nemotron-off` has an `error` row, `unparsed` and `ungraded` numeric rows, a grade that failed as `errored`, which `max_tokens_ungraded` does not count, and its own meta, 1,800 s, with no file under `data/runs/shared/`. `haiku-2` and the repeat differ on 11 questions.

**How the values were computed,** each twice, and only then compared with the code:

- the counts: from the fixtures' rules, enumerated, and from their files as written; T17.7's citation counts and flips also by hand, counting residues;
- the Wilson intervals in 80-digit decimals and in floats; the bootstraps by SPEC 13's numpy code and by draws of 12,500 rows with exact fractions; the Tango and Newcombe intervals in decimals and in floats; kappa, McNemar, the grader's `usd`, the GPU costs and the ledger total in exact fractions and in floats;
- the blind cells: from the rules of the items, and from the file as built;
- the verdict texts: filled in from SPEC 13's table by a program, and written out by hand. The two agree for the 16 cases, both copies of T17.6 and T17.7. No bound or d lies within 1e-6 of a value where `points` would round the other way.

### Against today's code

- T17.6, its first copy and T17.7 fail on the two values that part c found, the GPU cost from the decoy and the repeat ending after the full stop, and on the missing `numeric_agreement_by_run`. In T17.7 the GPU cost of `shared/nemotron-off` is also `null`, not 2.6826666666666665: the code takes the hours from `data/runs/`, not from the meta, and there is no `rows.jsonl` under `data/runs/shared/`. Every other value matches within its tolerance, T17.7's citations, retrieval figures, blind agreement and check, grader repeat, ledger total, flips, shared comparison, grader figures and prices included.
- T17.6's second copy fails, beyond the GPU cost and the missing key, on `main_comparison`, whose every figure is `null`, `verdict`, `provisional` and `from_repeat` included, and on `other_comparisons`, which name `haiku-1-repeat` where `haiku-1` is in use and give the seven subsets `null` figures. `_in_use` takes the repeat as soon as its answer rows exist. The repeat's `null` labels, the pooled agreement, kappa and the grader figures match.
- T13.13 fails first on the signature, which the code does not have. Called through the code's own types, cases 3, 6, 8, 10 and 13 fail, each with the ending after the full stop, and case 3 with no full stop at the end; the other 11 match, 15 and 16 included.
- Nothing else fails. The code also raises `ValueError` when an answer row's `prompt_sha256` differs from its retrieval row's, which SPEC does not say; T17.7 keeps the two equal.

### What the code can be brought to

- `filings.summary.grader_checks`: `numeric_agreement_by_run`, after `numeric_agreement`.
- `filings.summary._in_use`: a repeat stands in only once every `answered` row of it has a grade in `grader.jsonl`.
- `filings.summary.verdict_text`: the signature of SPEC 23.1, and the repeat ending before the full stop.
- The GPU hours from the meta's `wall_seconds`, as part c found.

### Left open

- SPEC 11.3 calls a main run "replaced" once `grader.jsonl` has rows of its repeat, and SPEC 13 now lets the repeat stand in only once it is graded in full. SPEC 11.3 uses the word only for the blind draw, which waits until both runs are final, and then the two agree; ruling 2 keeps 11.3 as it is.
- The check of the prompt hashes in `filings.summary`, which SPEC does not state: to add to SPEC 17, or to drop from the code.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "83 files already formatted".
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 579 passed, 28 skipped, 3 deselected, as before.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at c82813d: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 134 files read, and nothing found.
- **The documents:** every table row has its header's number of cells, 95 tables with 832 body rows, nine of the tables new; every relative link (35) and anchor (10) resolves. SPEC, TESTING and LOG have as many code blocks as before. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Add the agreement with the numeric checker per run to the summary
2. Let a repeat stand in for its run only once it is graded in full
3. Say what the summary writes for a run or a repeat not graded yet
4. Publish verdict_text and say how no verdict names the failed runs
5. Say that the summary copies the retrieval figures
6. Say which questions of haiku-1-repeat are answered in T17.6
7. Add the agreement per run to T17.6's expected values
8. Add a copy of T17.6 in which the repeat is not graded yet
9. Say that no verdict has no repeat ending
10. Add T13.13, the verdict texts of each outcome
11. Add T17.7, the parts of the summary that T17.6 leaves out
12. Date and describe the methods of the values that part d adds
13. Add the log of part d of the eighth fix pass (this entry)

## 2026-12-16: The eighth fix pass, part e

Part d left two points open. Rulings of 2026-12-16 confirm four of its choices and settle the rest: SPEC 17 now lists the errors that `filings.summary` raises, and SPEC 11.3 calls a main run replaced, and final, by section 13's rule, so that the blind packet is never drawn when a repeat failed too. This part writes them into SPEC and TESTING. One expected value already in TESTING changed: T11.17's third case now checks the words of its reason (below). `tests/`, `filings/` and the frozen paths are as at c82813d.

**Not run:** no network, API, GPU, ssh or SEC call, and no container. PostgreSQL was down, so the `db` tests were skipped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the files of T17.8's faults and of T11.17's cases were built in a folder there, without git or the gate, run against the code in memory, and removed afterwards.

The numbers in brackets are those of the commit list below.

### The rulings

- Confirmed as part d wrote them, with nothing changed: the counting rules of `numeric_agreement_by_run`, with no kappa per run; `main_comparison` all `null` while `results/grades/numeric.jsonl` does not exist; no repeat ending in `no verdict`, with the `failed` argument of `verdict_text` as SPEC 23.1 defines it; and the retrieval figures copied from the summary files, not computed. Part d's open point on the word "replaced" in SPEC 11.3 is settled by ruling 2.
- Ruling 1, the summary's errors: SPEC 17 lists them in the code's order, and SPEC 23.1 points to the list [1]. T17.8 has a case for each, and three cases of their order [2].
  - a. Each answer file, a repeat's included: a second row of an id, a question with no row, and an id not in the question list, the first in sorted order, checked in that order. Each message starts with the file's path.
  - b. A status not of section 10.3, naming `<setting>/<run>`, the id and the status.
  - c. The retrieval rows, now with two messages: a missing row, with the words `no row in`, and another prompt hash, with `prompt SHA-256` and `differs`. Without the file, nothing is checked and the figures stay `null`.
  - d. A row of `grader-repeat.jsonl` with no first grade, naming the file and the key.
  - e. A key twice in `grader.jsonl`, naming the file and the key. SPEC lets no key have two rows there: section 16 has one row per row that needs a grade; a retried grade keeps its one row, with its tries in `attempts` and `failures`; `grade` writes only keys not yet in the file (11.1); and the development grading writes its own file, `results/grades/dev/grader.jsonl`, which its second pass replaces. So the case is added.
- Ruling 2, one definition: SPEC 11.3 calls a main run replaced once its repeat stands in by section 13's rule, and final when the run in use, the run itself or the repeat that replaced it, is graded in full and did not fail. The draw's `RuntimeError` has four reasons: a failed run whose repeat does not stand in gets the words `not graded in full yet`, and a repeat that failed too the words `failed too`. Section 13 no longer says that grading the repeat in full makes the run final, and says that the packet is never drawn when the repeat failed too [3]. T11.17 has two new cases, and its third case checks the new words [4].

### What SPEC now says, to confirm

- SPEC 17, the order: `grader.jsonl` first, as it is read; then every answer file, in the order of `runs`; then the statuses and citations of each run, run by run; then `grader-repeat.jsonl`. A fault in a later run's answer file therefore comes before an earlier run's status, and a run's citations before the next run's statuses, as in today's code. The new check of `grader.jsonl` goes first, where the file is read. [1]
- SPEC 17, the words: the three messages of an answer file are fixed in full, as the rulings quote them, with the path relative to the repository; the others fix the parts they name and, for the retrieval rows, the words that tell the two faults apart. [1]
- SPEC 17 also places section 13's `impute` error, for a `refused` row of `nemotron-off`, between steps 3 and 4, where today's code meets it. The error is not new: T13.5 checks it, and T17.8 has no case for it. [1]
- SPEC 11.3: the repeat stands in only once its answer file exists, which section 13's rule takes for granted; the run named is `nemotron-off` when both wait, as in today's code; and the last two reasons name the repeat. The words `not graded in full yet` also cover a repeat not made, so that a failed run has one reason until its repeat stands in. [3]

### T17.8 and T11.17

- **T17.8**: eight faults, each one change to T17.6's fixture, or to T17.7's for the retrieval rows and the grader repeat, and three cases of order: the three checks of one answer file; `grader.jsonl`, an answer file and a status; a run's citations, the next run's status and the grader repeat. The ids follow from the fixtures' rules: question 5 is the first `answered` row of `single/nemotron-off`, not declined, whose retrieval row is taken out; question 7 is one of its `error` rows, with no grade; item 33 of T17.7's grader repeat is (`nemotron-off`, question 2). Each was read twice, from the rules and from the files as built, row by row.
- **T11.17**: the sixth case is the fourth copy without the grade of the repeat's second question, so the repeat does not stand in and `haiku-1`, which failed, is the run in use. The seventh is the fourth copy with six `error` rows in the repeat, for the six ids of the third case: the repeat stands in and failed too. The third case, a failed `haiku-1` with no repeat, now checks the words `not graded in full yet` where it checked only the names. Its derivation is SPEC 11.3's third reason [3]; the change shares commit [4] with the new cases, although TESTING asks for a commit of its own when an expected value changes.

### Against today's code

T17.8 was run on its fixtures' files through `read_results` and `build_summary`, without the gate, and T11.17 through `blind_draw`.

- T17.8: the key twice in `grader.jsonl` raises nothing: the last row wins, and the summary is built with 439 grades. The missing retrieval row raises the message of another hash, which names the run, the id and the file but says `differs`, not `no row in`. The second case of order fails at its first step, which raises the row missing from `haiku-1.jsonl`. Every other case and step gives the message expected; the three messages of an answer file match in full.
- T11.17: the third case fails on its words, since the message says "has no grades yet". The sixth fails: the repeat stands in as soon as `grader.jsonl` has a row of it, so the message is that of 1 `answered` row of `haiku-1-repeat` with no grade, without `not graded in full yet`. The seventh fails: the failure is checked only for the run itself, so both runs are final, no `RuntimeError` is raised, and the draw reaches the `ValueError` of a stratified pool. The fifth fails as part c found, with `FileNotFoundError`.

### What the code can be brought to (M2b)

- `filings.summary.read_results`: a `ValueError` for a key twice in `grader.jsonl`, where `by_key` is built.
- `filings.summary._citation_figures`: two messages, one for a missing retrieval row and one for another hash.
- `filings.blind.stand_ins` (lines 241–248): the repeat only once its answer rows exist and every `answered` row of it has a grade; today it is taken as soon as `grader.jsonl` has a row of it.
- `filings.blind._check_final` (lines 279–295): the failure checked for the run in use, the repeat included, with the reasons and words of SPEC 11.3; today it is checked only when the run itself is in use. `filings.grade --repeat` draws through `blind_draw` and follows, and so does `blind score`, through `stand_ins`. The docstring of `blind_draw` states the old rule too.

### Left open

- The summary does not check for a key twice in `grader-repeat.jsonl`, `numeric.jsonl` or the retrieval rows, where the last row wins. SPEC 16 has one row per key in each; the rulings asked for no check.
- SPEC 17 does not list the summary's other errors: the gate's (section 14), a line that is not JSON, a chunk key that `parse_chunk_key` refuses, and a run with no table in `config/eval.toml`.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "83 files already formatted".
- `pytest -q -p no:cacheprovider`, with `TMPDIR` under `.pytest_cache/`: 579 passed, 28 skipped, 3 deselected, as before.
- `uv.lock`, `pyproject.toml`, `tests/`, `filings/` and the frozen paths are as at c82813d: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 134 files read, and nothing found.
- **The documents:** every table row has its header's number of cells, 96 tables with 841 body rows, one of the tables new; every relative link (35) and anchor (10) resolves. SPEC, TESTING and LOG have as many code blocks as before. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Write the errors of the summary into SPEC 17
2. Add T17.8, one case for each error of the summary
3. Define a replaced run by section 13's rule, and stop the draw when the repeat failed too
4. Add T11.17's cases of a repeat graded in part and of one that failed too
5. Add the log of part e of the eighth fix pass (this entry)

## 2026-12-17: Data prep (PLAN M3)

The development PDFs and the embedding model were downloaded, checked against DATA and pinned; `dev/documents.json` was written from SPEC 21; and both corpora were ingested into the project's database. `tests/`, `filings/`, `scripts/`, `docs/`, `uv.lock` and `pyproject.toml` are as at 0a513f3.

**Not run:** no API, GPU, ssh or SEC call. The stage's commands used the network only for the twelve downloads of DATA's two blocks: six development PDFs from `raw.githubusercontent.com`, and six model files from `huggingface.co`, whose redirects `curl -L` follows. PostgreSQL ran only in `filings-rag-pg`, started with `scripts/db.sh start`. Apart from the database's volume, the stage's commands wrote files only inside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and the long commands wrote their output to the git-ignored `data/logs/`.

The numbers in brackets are those of the commit list below.

### The image

- `docker image inspect --format '{{json .RepoDigests}}' pgvector/pgvector:pg17` prints `["pgvector/pgvector@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061"]`, the digest of SPEC 1 and DATA ("PostgreSQL image"). Nothing was pulled.
- On the database it runs, `SHOW server_version` gives `17.12 (Debian 17.12-1.pgdg13+1)`, and `SELECT extversion FROM pg_extension WHERE extname = 'vector'` gives `1.0.0`.

### Downloads

1. **FinanceBench.** In `data/financebench/` since 2026-12-15, and not downloaded again: `shasum -a 256 -c pins/financebench.sha256` reports 85 OK.
2. **The development PDFs.** DATA's loop ("Development PDFs") fetched them from `raw.githubusercontent.com`, at commit `cc39aeb4afdf33909ee1412188bf89035950c2eb`, on 2026-12-17 from 05:54:03Z to 05:54:05Z.
   - 6 files, 7,272,517 bytes. Each begins with `%PDF-1.4`, except `INTEL_2023Q1_EARNINGS.pdf`, which begins with `%PDF-1.7`.
   - The size (`stat -f %z`) and the git blob SHA-1 (`git hash-object --no-filters`) match DATA's table for 6 of 6.
   - `shasum -a 256 data/dev/pdfs/*.pdf > pins/dev.sha256`, from the root [1]. `shasum -a 256 -c pins/dev.sha256`: 6 OK.
3. **The embedding model.** DATA's loop ("Embedding model") fetched it from `huggingface.co`, at revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`, from 05:55:37Z to 05:55:45Z.
   - 6 files, 436,524,393 bytes, each of the size in DATA's table.
   - The SHA-256 of `onnx/model.onnx` and the git blob SHA-1 of the other five files match the table.
   - `pins/bge-base-en-v1.5.sha256` was written with DATA's command, from the root [2]. `shasum -a 256 -c pins/bge-base-en-v1.5.sha256`: six OK.
   - **The check of SPEC 5.** An ONNX Runtime 1.32.0 session of `onnx/model.onnx` with `CPUExecutionProvider` only, opened with `uv run --offline python -I` from the root, lists the inputs `input_ids`, `attention_mask` and `token_type_ids`, int64 of shape `[batch_size, sequence_length]`, and one output, `last_hidden_state`, float of shape `[batch_size, sequence_length, 768]`. `1_Pooling/config.json` sets `pooling_mode_cls_token` to true and its three other modes to false.

### The development documents

`dev/documents.json` is written at data prep (SPEC 21). It holds the six rows of SPEC 21's table, in its order, each with exactly `doc_id`, `company`, `doc_type` and `source_url`, the URL being the PDF's GitHub URL at the pinned commit [3]. A script read it back: its first entry equals SPEC 21's JSON block, its six entries equal those made from the table's rows, and `filings.ingest.corpus_documents("dev", Path("."))` reads them with `pins/dev.sha256`.

### Ingest

Both commands ran from the root, one after the other, under `/usr/bin/time -p`, with their output in `data/logs/`. The Mac has 10 cores, 4 of them performance cores (`sysctl -n hw.ncpu hw.perflevel0.physicalcpu`), and ONNX Runtime uses 4 threads (SPEC 5).

- `uv run --offline python -m filings.ingest --corpus financebench`: from 05:57:07Z to 06:41:37Z; real 2,670.62 s, user 10,128.70 s, sys 106.50 s; exit 0.
- `uv run --offline python -m filings.ingest --corpus dev`: from 06:41:47Z to 06:45:01Z; real 193.69 s, user 734.33 s, sys 5.92 s; exit 0.

Each logged one line per document, `<doc_id>: <pages> pages, <chunks> chunks`. Summed with awk, the lines give the documents, pages and chunks below.

### Counts

Read from the database after both runs, through `filings.db.connect(read_only=True)`:

- **`financebench`:** 84 documents, 12,013 pages, 29,774 chunks and 9,501,420 tokens.
- **`dev`:** 6 documents, 670 pages, 1,621 chunks and 508,583 tokens.

The queries:

- **Documents and pages:** `SELECT corpus, count(*), sum(pages) FROM documents GROUP BY corpus ORDER BY corpus`. The `pages` rows agree: `SELECT d.corpus, count(*) FROM pages p JOIN documents d USING (doc_id) GROUP BY d.corpus ORDER BY d.corpus`.
- **Chunks and tokens:** `SELECT corpus, count(*), sum(n_tokens), min(n_tokens), max(n_tokens) FROM chunks GROUP BY corpus ORDER BY corpus`. The tokens are those of the chunks' windows (SPEC 4), so the 64 tokens that two windows share count in both. A window has from 1 to 384 tokens, in both corpora.
- **Pages with no chunk**, that is, with no token (SPEC 4): 65 in `financebench` and none in `dev`, from `SELECT d.corpus, count(*) FROM pages p JOIN documents d USING (doc_id) WHERE NOT EXISTS (SELECT 1 FROM chunks c WHERE c.doc_id = p.doc_id AND c.page = p.page) GROUP BY d.corpus ORDER BY d.corpus`.
- **Corpus:** no chunk has a corpus other than its document's. `SELECT count(*) FROM chunks c JOIN documents d USING (doc_id) WHERE c.corpus <> d.corpus` gives 0.

### The evidence check

- T3.6 passes on the text that `parse_pdf` gives for the 84 PDFs. As letters and digits, 188 of 189 evidence texts are on their gold page. The other is `financebench_id_01198` (`AMD_2022_10K`, page 43), as on 2026-12-15 (the first entry, Data, item 3).
- The same check on the stored text: for each evidence item, the row of its gold page (`SELECT text FROM pages WHERE doc_id = %s AND page = %s`), and `alnum_stream` of the evidence text inside `alnum_stream` of the page's text. 188 of 189 are found. The other is the same item, whose page row exists. The script printed counts and ids only.

### Checks

- `TMPDIR="$PWD/.pytest_cache/tmp" uv run --offline pytest -q -p no:cacheprovider -rA`, with the database up, from 06:45:27Z: 792 passed, 4 skipped, 3 deselected, in 89.40 s.
  - The skips: the 3 tests of `dev/questions.jsonl`, which M4 writes, and H8, while `results/planted.txt` does not exist.
  - The 31 tests of TESTING 1 to 8 that carry the `db`, `model` or `data` marker, as `pytest --collect-only -q -m "db or model or data"` lists them, each have a PASSED line: those of T1.1, T1.2, T1.4, T1.5 (the 150 ids), T2.4, T3.5, T3.6, T4.5, T4.8, T4.10, T5.1 to T5.6, T6.1 to T6.4, T7.5 to T7.8, T8.2, T8.4, T8.5, T8.6, T8.8 (the EDGAR page), T8.9 and T8.10. T2.4 finds the versions above, and T8.10 runs with the real model.
- `uv run --offline ruff check --no-cache .`: "All checks passed!". `uv run --offline ruff format --check --no-cache .`: "84 files already formatted".

### The planted run

- `TMPDIR="$PWD/.pytest_cache/tmp" UV_OFFLINE=1 scripts/planted.sh`, at 28d4f7c, from a clean tree with the database up (PLAN M3, step 6): from 06:50:23Z to 06:51:15Z, exit 0. Its result is the last line of `results/planted.txt` [5]: "33 of 33 caught".
- The suite after it, at 1513b23: `TMPDIR="$PWD/.pytest_cache/tmp" uv run --offline pytest -q -p no:cacheprovider -rA`, with the database up, from 06:51:23Z: 793 passed, 3 skipped, 3 deselected, in 89.61 s. The 3 skips are the tests of `dev/questions.jsonl`, and H8 passes.

### Left open

- PLAN M3 does not name `dev/documents.json` among its steps, although SPEC 21 has it written at data prep, and `filings.ingest --corpus dev` and T4.10 need it. It was written here [3].

### Commits

In order:

1. Pin the six development PDFs by SHA-256
2. Pin the six bge-base-en-v1.5 files by SHA-256
3. Add dev/documents.json with the six development documents of SPEC 21
4. Add the log of data prep (this entry)
5. Add the planted-bug results: 33 of 33 caught
6. Add the planted run to the log of data prep

The planted run ran at commit 4, 28d4f7c. Commits 5 and 6 came after it: its result, and then its section in this entry.

## 2026-12-17: Development set, written (PLAN M4)

The 30 items of SPEC 21 were written to `dev/questions.jsonl` [1], separately from the code and before the second pass's check, from the six development PDFs and SPEC 21 only. Before the check, `dev-29` was replaced [3], because H4 found a FinanceBench answer's text in it (below). `dev/dropped.json` is not written here: the check writes it. Every other tracked file is as at 533c86f.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`) from the root and wrote only inside the repository, its scratch files under the git-ignored `data/dev/m4-writer/`. The 150 FinanceBench questions were not read: nothing under `data/financebench/` was opened, listed, searched or printed. Two tests read that folder: T21.3, which prints ids and scores, and H4 of `tests/test_hygiene.py`, which prints ids and paths. H4 was run, but its source was not opened.

The numbers in brackets are those of the commit list below.

### Sources and method

- **Read:** SPEC 3.1 to 3.3 and 21, PLAN M4, `tests/test_devset.py`, and the six PDFs of `data/dev/pdfs/`, only through `filings.parse.parse_pdf`. LOG was read only for its last two entries, for the form of this one, after commit [1]. Not read: the source of `filings/`, `docs/checks/`, `docs/DATA.md`, `results/` and the rest of `tests/`.
- **The pages.** Each PDF's pages were written once, from `parse_pdf`, to `data/dev/m4-writer/pages/<doc_id>/<n>.txt`, page n counted from 1 as the parser counts it: 80, 104, 131, 152, 188 and 15 pages in the order of SPEC 21's table, 670 in all, as at data prep. The statements and sections were found in those files with grep, and the pages used were read in full.
- **Python** ran as `uv run --offline python -I -c …` from the root. `-I` leaves the root off `sys.path`, so each program put it there before importing `filings`. Nothing ran from `data/`.
- **Computed answers** use exact arithmetic and are rounded once, at the end, as their questions say. Their inputs are on their evidence pages.
- **Quotes** were copied from the page files: one for each page an item needs.

### Counts

- 30 items, `dev-01` to `dev-30`, 5 per document, grouped in the order of SPEC 21's table: `dev-01` to `dev-05` on `APPLE_2022_10K`, `dev-06` to `dev-10` on `MCDONALDS_2022_10K`, `dev-11` to `dev-15` on `ORACLE_2023_10K`, `dev-16` to `dev-20` on `SALESFORCE_2023_10K`, `dev-21` to `dev-25` on `EBAY_2023Q2_10Q` and `dev-26` to `dev-30` on `INTEL_2023Q1_EARNINGS`.
- 10 items of each question type, and all three types in every document:

| Document | metrics-generated | domain-relevant | novel-generated | `number` | `words` |
|---|---|---|---|---|---|
| `APPLE_2022_10K` | 2 | 2 | 1 | 3 | 2 |
| `MCDONALDS_2022_10K` | 2 | 1 | 2 | 4 | 1 |
| `ORACLE_2023_10K` | 1 | 2 | 2 | 3 | 2 |
| `SALESFORCE_2023_10K` | 2 | 2 | 1 | 3 | 2 |
| `EBAY_2023Q2_10Q` | 2 | 1 | 2 | 3 | 2 |
| `INTEL_2023Q1_EARNINGS` | 1 | 2 | 2 | 2 | 3 |
| Total | 10 | 10 | 10 | 18 | 12 |

- `answer_kind`: 18 `number` and 12 `words`. Each `number` question names its unit and rounding, and its answer is one number in that unit.
- Evidence: 34 entries on 28 distinct pages; 26 items list one page and 4 list two. No item lists a page twice.
- These counts, and the table, are the same after the replacement of `dev-29` [3], which keeps its document, its type, its `answer_kind` and one evidence page.

### Checks

- A script read the file back, before commit [1] and again before commit [3]: UTF-8, one object per line, a newline at the end, each object with exactly SPEC 21's keys in its order, the ids in order, the grouping and the counts above. Each quote was found on its page by `alnum_stream` (SPEC 3.3), in the text that `parse_pdf` gives.
- `uv run --offline pytest -q -s -rA tests/test_devset.py`, at 2aa8069 [1]: 1 failed, 2 passed, in 2.62 s.
  - T21.2 and T21.3 pass.
  - T21.1 fails at its line 77, where it reads `dev/dropped.json`, with `FileNotFoundError`, since the check writes that file. Every assertion before that line passes.
  - T21.3 printed 30 lines, an id and a score each. The highest score is 0.2143, for `dev-21` and `dev-26`; the next is 0.2000 (`dev-03`), and 7 items score 0.0000. No item reached 0.5, and no question was rewritten.

### H4 and the replacement of dev-29

The review before the check ran H4 (`tests/test_hygiene.py`, no FinanceBench text in committed files) at 6bc95bc. It failed on `dev/questions.jsonl`, at `financebench_id_00563`: the full text of that question's reference answer, a two-word phrase, stood inside `dev-29`'s answer and its first quote. This was a coincidence, not a paraphrase, but H4 forbids it, and tests are not weakened to pass. `dev-29` was replaced before the check [3] by a novel-generated item on another fact of the same document, with a `words` answer and one evidence page; every other line of the file is unchanged. No item was dropped, so the id stays in use. After the fix, at 4c83909:

- `uv run --offline pytest -q tests/test_hygiene.py -k h4`: 1 passed, 29 deselected.
- `uv run --offline pytest -q -s -rA tests/test_devset.py`: 1 failed, 2 passed, in 2.64 s. T21.2 and T21.3 pass, and T21.1 fails only at its line 77, where it reads `dev/dropped.json`. T21.3's highest score is still 0.2143, for `dev-21` and `dev-26`. The new `dev-29` scores 0.0714, the 29 other items score as before, and 6 items now score 0.0000.

### Not done

- No network, no database, no model and no API call, and no reading of the test questions.
- How each answer was worked out is not written here or in any tracked file: the second pass works every answer out again from the pages (SPEC 21).
- `dev/dropped.json`, which the check writes and commits with `dev/questions.jsonl`.

### Left open

- Some quoted rows, and some facts, are printed again, with the same figures, on pages other than the ones an item lists. Each item lists the pages it needs, once each.

### Commits

In order:

1. Add the 30 development questions of SPEC 21, before the check
2. Add the log of writing the development set (this entry)
3. Replace dev-29, whose answer and quote held a FinanceBench answer's text (H4)
4. Add H4's finding and the new dev-29 to the log of the development set (this entry, updated)

## 2026-12-17: Development set, checked (PLAN M4)

The 30 items of `dev/questions.jsonl`, as at 4c83909, were checked by the independent second pass of SPEC 21 ("How they are checked"): every answer was first worked out again from the pages, without the items' answers, and only then compared with the items. The check disputes no item, so none is dropped, and `dev/dropped.json` holds an empty list [1]. `dev/questions.jsonl` is unchanged: each of its 30 lines equals, byte for byte, its line at 4c83909. Every other tracked file is as at 0bb74d2.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Python and pytest ran offline (`uv run --offline`). The files written are `dev/dropped.json`, this entry, and the notes, page files and test outputs under the git-ignored `data/dev/m4-checker/`; pytest also used its git-ignored `.pytest_cache/`. The 150 FinanceBench questions were not read: nothing under `data/financebench/` was opened, listed, searched or printed. Two tests read that folder: T21.3, of whose printed lines only the development ids and the scores were read, and H4 of `tests/test_hygiene.py`, which prints ids and paths. H4 was run, but its source was not opened. The first pass's notes, under `data/dev/m4-writer/`, were not opened, listed or searched.

The numbers in brackets are those of the commit list below.

### Sources and method

- **Read:** SPEC 3.1 to 3.3 and 21, PLAN M4, `tests/test_devset.py`, `dev/questions.jsonl` (in the order below), and the six PDFs of `data/dev/pdfs/`, only through `filings.parse.parse_pdf`. Of the history, only `git log --oneline -3` and `dev/questions.jsonl` at 4c83909. LOG was read only for its list of headings and its last two entries, for the form of this one, after commit [1]. Not read: the source of `filings/`, `docs/checks/`, `docs/DATA.md`, `results/` and the rest of `tests/`.
- **The pages.** Each PDF's pages were written once, from `parse_pdf`, to `data/dev/m4-checker/pages/<doc_id>/<n>.txt`, page n counted from 1 as the parser counts it: 80, 104, 131, 152, 188 and 15 pages in the order of SPEC 21's table, 670 in all, none empty. Statements and figures were found in those files with grep, searching each whole document, and were read in the context of their pages: whole pages for the short ones, the statement or section for the others.
- **Python** ran as `uv run --offline python -I -c …` from the root, each program putting the root on `sys.path` before importing `filings`. One program, arithmetic only, ran with the shell in `data/dev/m4-checker/pages/ORACLE_2023_10K` and uv's project at the root; it read no file and imported nothing from there. No other program ran from `data/`.

### The first pass, blind to the items' answers

- The items were printed with `dev_id`, `doc_id`, `question`, `question_type` and `answer_kind` only, never with `answer` or `evidence`.
- Each answer was found in its document and computed with exact arithmetic, rounded once, as its question asks. All 30 were written to `data/dev/m4-checker/answers.jsonl`, with the pages used and every other candidate the document gives (a restated figure, another period, segment or business), before any item's answer or evidence was read.

### The comparison

Then each item's answer and evidence were printed, with the `alnum_stream` check (SPEC 3.3) of each quote on its page, in the text of `parse_pdf`. An item would have been dropped if any of these failed, or if the check was unsure of it:

1. every quote is on its page;
2. the two answers agree: numbers equal at the precision the question asks for, or else at that of the item's answer; words stating the same facts, extra detail counting against an answer only if it contradicts;
3. the evidence pages alone are enough to answer, and each holds part of what is needed;
4. the question has one correct answer in the document, and names what it needs (company, period, unit).

Results:

1. 34 of 34 quotes are on their pages. 31 are also verbatim substrings of the page text; the other 3 (`dev-03` page 27, `dev-05` page 52, `dev-23` page 48) join two lines of the page with a space.
2. 30 of 30 answers agree. Where an item's answer gives more detail than the second pass's (`dev-12`, `dev-13`, `dev-19`), the detail is on its evidence page and contradicts nothing; `dev-24`'s leaves out the $12 million change in interest and other, net, which the second pass gives, and says nothing against it.
3. Every item's evidence pages are enough. The 4 items with two pages (`dev-02`, `dev-07`, `dev-17`, `dev-30`) need both. The second pass used the same pages for 28 items; for `dev-07` it used page 48, which holds both figures, and for `dev-28` it added page 9, which repeats Mobileye's revenue.
4. Every question has one answer. Where the document gives a second candidate, the question's wording settles it:
   - `dev-04`: the table's $60,665 million and its footnote's $405 billion authorized less $344.3 billion utilized (about $60.7 billion) are one amount, rounded differently; the question asks "roughly".
   - `dev-10`: the $1,281 million charge of pages 12 and 17 is rounded to $1.3 billion on page 51; the question asks for USD millions. The non-GAAP operating income, $10,381 million, also removes the Dynamic Yield gain.
   - `dev-13`: total revenues by geography (page 45, where EMEA rose 1%) are not the cloud and license business's revenues (page 47), which the question names.
   - `dev-15`: page 45 gives Cerner's contribution to total revenues in reported currency, $5.9 billion, hence 3.8%. The sum of its contributions to the three businesses (pages 48 to 50: $3.6 billion, $140 million, $2.2 billion) would give 3.7%. The question tells the reader to use the reported contribution.
   - `dev-25`: page 43 records charges of $42 million, as its text says. Page 50's "$41 million of restructuring costs" is net of a $1 million adjustment and would give 87.8%. The question asks for the charges recorded.
   - `dev-30`: page 1's rounded $11.7 billion would give 2.6%; the question asks for the income statement's figure in millions, $11,715 million.

The notes are in `data/dev/m4-checker/comparison.jsonl`.

### The 30 items

| `dev_id` | Answer of the second pass (short) | Pages it used | Result |
|---|---|---|---|
| `dev-01` | $111,443 million | 36 | agreed |
| `dev-02` | 38.79 | 32, 34 | agreed |
| `dev-03` | A higher rate on foreign earnings, with the 2022 Treasury guidance on U.S. foreign tax credits; lower benefits from foreign-derived intangible income deductions and share-based compensation | 27 | agreed |
| `dev-04` | $60,665 million | 21 | agreed |
| `dev-05` | Japan, 47.2% | 52 | agreed |
| `dev-06` | 60.8% | 36 | agreed |
| `dev-07` | 8.2% | 48 | agreed |
| `dev-08` | Average check growth from strategic menu price increases; menu and marketing promotions; digital and delivery growth | 8 | agreed |
| `dev-09` | 89.6% | 15 | agreed |
| `dev-10` | $10,652 million | 17 | agreed |
| `dev-11` | 3.7 | 67 | agreed |
| `dev-12` | Higher net income, the fiscal 2022 litigation charges not recurring; cash-favorable working capital changes | 54 | agreed |
| `dev-13` | EMEA and Asia Pacific | 47 | agreed |
| `dev-14` | 66.0% | 82 | agreed |
| `dev-15` | 3.8% | 45 | agreed |
| `dev-16` | 73.3% | 61 | agreed |
| `dev-17` | 10.5% | 61, 64 | agreed |
| `dev-18` | Platform and Other, up 32%; Slack | 47 | agreed |
| `dev-19` | About 10% of the workforce; about $828 million | 40 | agreed |
| `dev-20` | 63.4% | 64 | agreed |
| `dev-21` | 71.7% | 5 | agreed |
| `dev-22` | 2.45 | 4 | agreed |
| `dev-23` | A higher take rate, 13.95% against 13.06%, from promoted listings, international shipping and payment services | 48 | agreed |
| `dev-24` | No: income from operations $518 million against $525 million; the loss on equity investments and warrant $214 million against $1,221 million | 5 | agreed |
| `dev-25` | 85.7% | 43 | agreed |
| `dev-26` | 35.1% | 6 | agreed |
| `dev-27` | From five to eight years; 2023 depreciation $4.1 billion lower | 3 | agreed |
| `dev-28` | Mobileye, up 16% | 2, 9 | agreed |
| `dev-29` | Notebook, down 42.8% | 9 | agreed |
| `dev-30` | 2.4% | 3, 6 | agreed |

No item is dropped, so there is no reason for a drop to give.

### Counts

- 30 kept and 0 dropped. Every document keeps its 5 items, and every type its 10:

| Document | metrics-generated | domain-relevant | novel-generated | Kept | Dropped |
|---|---|---|---|---|---|
| `APPLE_2022_10K` | 2 | 2 | 1 | 5 | 0 |
| `MCDONALDS_2022_10K` | 2 | 1 | 2 | 5 | 0 |
| `ORACLE_2023_10K` | 1 | 2 | 2 | 5 | 0 |
| `SALESFORCE_2023_10K` | 2 | 2 | 1 | 5 | 0 |
| `EBAY_2023Q2_10Q` | 2 | 1 | 2 | 5 | 0 |
| `INTEL_2023Q1_EARNINGS` | 1 | 2 | 2 | 5 | 0 |
| Total | 10 | 10 | 10 | 30 | 0 |

- Of the kept items, 18 have a `number` answer (SPEC 21 asks for at least 10) and 12 a `words` answer.

### Checks

- A script compared `dev/questions.jsonl` with the file at 4c83909: 30 lines kept, each equal to its line there, and the kept ids with `dev/dropped.json`'s list make `dev-01` to `dev-30`. Its output gave counts and booleans only.
- No test ran before the first pass was written. Each run's output went to a file under `data/dev/m4-checker/`, and its pass/fail summary was read first.
- `uv run --offline pytest -q -s -rA tests/test_devset.py`, with `dev/dropped.json` in the working tree before commit [1]: 3 passed, in 2.63 s. T21.1, T21.2 and T21.3 pass. Again at 29d0b0a [1]: 3 passed, in 2.58 s.
  - T21.3's printed lines were read for the development id and the score only: 30 lines. The highest score is 0.2143, for `dev-21` and `dev-26`; the next is 0.2000 (`dev-03`), and 6 items score 0.0000. No item reaches 0.5.
- `uv run --offline pytest -q -rA tests/test_hygiene.py -k h4` (no FinanceBench text in committed files), before commit [1] and again at it: 1 passed, 29 deselected. Again with this entry in the working tree, before commit [2]: 1 passed, 29 deselected.

### Not done

- No network, no database, no model and no API call, and no reading of the test questions.
- No item was edited and no `dev_id` reused: `dev/questions.jsonl` was not changed.
- The first pass's notes were not read (SPEC 21).

### Left open

- SPEC 21's "How they are checked" names two checks: the quotes, and the answers worked out again. This check also required evidence pages that suffice and questions with one answer, as in the comparison above. SPEC 21 does not name those two.
- SPEC 21 calls each quote "verbatim from the page", while its check matches by `alnum_stream`. The 3 quotes above that join two lines with a space pass the check, but would not pass a strictly verbatim match.
- T21.2 would pass a quote whose `alnum_stream` is empty, such as `""`, since the empty string is in every page. Here the shortest quote has 12 letters and digits.
- T21.1 does not check SPEC 21's "at least 10 have a single-number answer", so drops could take the count below 10 without a failing test. Here 18 are kept.
- `dev-15`'s answer rests on the rounding of the $5.9 billion its question says to use: from $5.85 billion to $5.95 billion, it would be 3.9% to 3.7%.

### Commits

In order:

1. Add dev/dropped.json: the check disputes no development question
2. Add the log of checking the development set (this entry)

## 2026-12-17: Development runs, part a: the Claude runs of the first pass (PLAN M5)

The development set was searched and its run packet written, and Claude Haiku (`haiku-1`) and Claude Sonnet (`sonnet`) answered its 30 questions live, as the first development pass (SPEC 15, step 3). Nothing was graded: the whole first pass is graded at once in part c, after the Nemotron runs of part b. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `docs/`, `uv.lock` and `pyproject.toml` are as at c05e122.

**Not run:** no grading, no GPU host, no ssh, no AWS and no SEC call. The network carried only the Anthropic API requests of `filings.run_claude`: 60 requests, one attempt each. The commands of retrieval and of the runs ran under `caffeinate -i`, with their output in the git-ignored `data/logs/`. PostgreSQL ran only in `filings-rag-pg`, started with `scripts/db.sh start` and stopped at the end.

The numbers in brackets are those of the commit list below.

### The plan

Written before anything was spent.

- **Runs**, all in the setting `dev`: `haiku-1` and `sonnet`, Claude, live on the Mac; `nemotron-off` and `nemotron-on`, vLLM, in the GPU session of part b.
- **The first pass, in order:** retrieval and the run packet; `haiku-1`; `sonnet`; the GPU session, `nemotron-off` then `nemotron-on`, collected on the Mac (part b); then one grading, `filings.grade --setting dev` (part c), of every `answered` row of the four runs (SPEC 11.1). That is the pass SPEC 15's table counts: 60 Claude answers and 120 grades.
- **The second pass**, after the amendments that the first pass leads to: `haiku-1` and `sonnet` again, with the same request keys (SPEC 15), then the grading again, of every `answered` row of the four runs. Nemotron is not run again: its rows of the first pass stay, and are graded again.
- **Budgets:** each command gets `--budget-usd` 15 minus the ledger total at its start, so that all of them together spend at most $15 (SPEC 15). The ledger does not exist yet, so `haiku-1` gets 15.
- **Readings where SPEC is open**, each the one that spends least:
  - one Haiku run on the development set, `haiku-1`, the run of T15.2's key `dev/haiku-1/dev-01#1`; not `haiku-2`, and no `shared` run, since `dev` has only its own scope;
  - no `nemotron-off-2`;
  - the second pass repeats the two Claude runs and the grading, not the Nemotron runs.

### Retrieval and the run packet

- `caffeinate -i uv run --offline python -m filings.retrieve --setting dev`, from 17:14:58Z to 17:15:00Z, exit 0: 30 questions, page recall@10 0.917 and MRR@10 0.705 [1]. At its end it wrote the run packet: 30 prompts, commit c05e122 [2].
- `caffeinate -i uv run --offline python -m filings.packet --setting dev`, at 17:15:05Z, exit 0, wrote the same packet again: `shasum -a 256` gives `f1341ea3c824f4b75e6bf108fd9641551f4312223864e197d147562a3dd9ba63` for `data/runs/dev/packet.json` and `results/packets/dev.json`, before and after. Its `prompts_sha256` is that of `data/runs/dev/prompts.jsonl`, `93bbbf9bc51d2e33f922c9d0f750845bcc7bbedf7db33733618240c73e32dd14`.
- The 30 prompts, read by a script: 13,273 to 20,296 bytes (mean 16,682), and 10 passages each (`passage_count`).
- `results/retrieval/dev-summary.json`: fused page recall@1, @3, @5 and @10 of 0.533, 0.85, 0.9 and 0.917; at 10, the vector list alone 0.933 and the full-text list 0.883.
- Gold pages not among the fused 10, from `results/retrieval/dev.jsonl`: `dev-02` misses page 34 of `APPLE_2022_10K` (its page 32 is at rank 2); `dev-07` page 39 of `MCDONALDS_2022_10K` (page 36 at rank 9); `dev-13` its one page, 47 of `ORACLE_2023_10K`; `dev-17` page 64 of `SALESFORCE_2023_10K` (page 61 at rank 3).

### The Claude runs

- `caffeinate -i uv run --offline python -m filings.run_claude --setting dev --run haiku-1 --budget-usd 15`: ledger total 0.0 at its start, with no ledger yet, and limit 15.0. Exit 0, 30 `answered` [3].
- `caffeinate -i uv run --offline python -m filings.run_claude --setting dev --run sonnet --budget-usd 14.974188`: 15 minus the ledger total at its start, 0.0258111, rounded down to the millionth. Limit 14.9999991. Exit 0, 30 `answered` [4].

### Measured

A script read the answer rows and metas of `results/answers/dev/` and the ledger. TTFA and total are by nearest rank over the 30 rows (SPEC 12.4); tokens are over the 30 rows (SPEC 12.5).

- **`haiku-1`**, from 17:15:30Z to 17:15:40Z by its meta, `budget_stopped` false:
  - 30 `answered`, each in 1 attempt, all with `stop_reason` `end_turn`; no flag, refusal or error;
  - input tokens: mean 6,259.4, max 7,241; output tokens, thinking included: mean 468.9, max 1,019; no cache tokens;
  - TTFA p50 1.53 s and p90 2.15 s; total p50 2.29 s, p90 3.17 s and max 4.68 s;
  - spend $0.025811: $0.000860 a request, $0.86 per 1,000 questions.
- **`sonnet`**, from 17:16:19Z to 17:16:28Z by its meta, `budget_stopped` false:
  - 30 `answered`, each in 1 attempt, all `end_turn`; no flag, refusal or error;
  - input tokens: mean 6,259.4, max 7,241, the same counts as Haiku's; output tokens: mean 224.5, max 562; no cache tokens;
  - TTFA p50 0.56 s and p90 1.07 s; total p50 1.65 s, p90 3.26 s and max 5.02 s;
  - spend $0.442902: $0.014763 a request, $14.76 per 1,000 questions.
- **The answers.** In both runs, every visible answer has one line that holds the words "final answer", and `final_answer` parses for 30 of 30. 3 are declined, the same three in both runs: `dev-02`, `dev-07` and `dev-13`, the questions whose gold pages retrieval did not all find (above). No citation is bad. Of the 27 answers not declined, 27 cite a passage on a gold page, in each run (SPEC 12.3). Sonnet's `dev-13` cites nothing.
- **The rows.** In both runs, the ids, their order and the prompt SHA-256 equal those of `prompts.jsonl`, and every row has exactly the keys of SPEC 16.
- **The ledger** `results/spend.jsonl` [5]: 120 lines, 60 reservations and 60 settlements, all of `filings.run_claude`, and no open reservation. Its total (`filings.budget.ledger_total`) is $0.4687131: $0.025811 settled for `haiku-1` and $0.442902 for `sonnet`.

### CHECKs settled

- **The form of `model` (SPEC 10.2):** the API returns the requested id itself, without a date: `claude-haiku-5-5` in 30 of 30 responses, and `claude-sonnet-5-5` in 30 of 30. No row is `model_mismatch`.
- **The full-text query text (T6.1):** `TMPDIR="$PWD/.pytest_cache/tmp" uv run --offline pytest -q -p no:cacheprovider -rA tests/test_search.py -k t6_1`, with the database up: 1 passed. On the corpus database, which reports `17.12 (Debian 17.12-1.pgdg13+1)`, `filings.search.fts_query_text` gives `'revenu' | 'growth' | '2022'` for "What was the revenue growth in 2022?", as TESTING expects.
- **The ONNX names and pooling** were settled at M3: this log, 2026-12-17, "Data prep (PLAN M3)", Downloads, item 3, "The check of SPEC 5".

The CHECKs of the GPU host and of the grader are for parts b and c.

### Left open

- **Tokens against the planning assumptions:** the prompts average 6,259.4 input tokens (max 7,241), above the 5,000 or so assumed (SPEC 10.1, 15). The answers' output tokens, thinking included, average 468.9 for Haiku and 224.5 for Sonnet, below the 1,500 to 2,500 assumed (SPEC 15). Both go into the amendment after M5 (PLAN M5), with the figures of parts b and c.
- **Retrieval misses:** both engines declined the three questions whose gold pages were not all among the fused 10 (`dev-02`, `dev-07` and `dev-13`). `dev-17` misses one of its two pages, and both engines answered it. The grading of part c tells whether those answers are right.
- **The second pass and Nemotron:** if an amendment after the first pass changes retrieval or the answer prompt, the development prompts change, and Nemotron's rows of the first pass no longer match them. The second pass would then need the Nemotron runs again, in a GPU session, or would grade them on the old prompts. The plan above does not settle this.

### Commits

In order:

1. Add the retrieval of the development set
2. Add the run packet of the development set
3. Add the haiku-1 answers of the first development pass
4. Add the sonnet answers of the first development pass
5. Add the API spend ledger, with the two Claude runs of the first development pass
6. Add the log of part a of the development runs (this entry)

## 2026-12-18: Development runs, part b: the first GPU session (PLAN M5)

The first GPU session ran PLAN M5's steps 1 to 5 on the GPU host: the host checks, the clocks, the server, `nemotron-off` and `nemotron-on` on the development set, and T10.13. Both runs were collected on the Mac. Nothing was graded: part c grades the whole first pass. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `docs/`, `uv.lock` and `pyproject.toml` are as at c05e122.

**Not run:** no Anthropic API call, no grading, no AWS command and no SEC call. From the Mac, the network carried only `ssh` and `rsync` to the host `gpu`; on the host, uv downloaded CPython 3.13.18 and pytest 9.2.0 (below). The host was started, stopped and given step 0 from outside this repository; nothing here touched its clocks, idle timer or set-up. Every timed command ran under `flock /tmp/gpu-timing.lock`. On the Mac, the only command of this repository that ran was `filings.collect`, once for each run.

**How the host steps ran:** two shell scripts, made for this session in the git-ignored `data/runs/partb/` (`steps1-4.sh` and `step5.sh`), were copied to the host with the run files and started there detached (`setsid nohup`), each with its log in that folder. They are not downloads. Each prints a UTC time before and after each command; the times below are theirs, unless a file's own time is named.

The numbers in brackets are those of the commit list below.

### The start that was lost, 2026-12-17

The host was launched at 2026-12-17T19:08:42Z, with its hard stop at 19:53:42Z, and booted at 19:08:48. Its step 0 file, `step0-20261217T1909Z.txt`, and `clock-q-20261217T1909Z.txt` came to the Mac's `data/runs/` with this session's files. Step 0's lines:

- `-rgc`: before, `2026/12/17 19:09:07.660, 2040 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `2026/12/17 19:09:07.735, 405 MHz, 6251 MHz, 0x0000000000000001`.
- `-rmc`: before, `19:09:07.765, 405 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `19:09:07.858`, the same values.
- `-rac`: before, `19:09:07.888`, the same values; exit 0, "The requested functionality has been deprecated." then "All done."; after, `19:09:07.959`, the same values.
- uv was not on `PATH`; `~/.local/bin/uv` was uv 0.13.12, and it found no Python 3.13. The home folder had 9.4G free. NVIDIA L4, driver 620.70.06, 0 of 23,034 MiB used, and no GPU process.

The sign-in of the session that drives the Mac side expired at 19:11:57Z, right after its first command and before any `ssh` call. Nothing of this repository ran on the host, and nothing came back. The host was stopped at its hard stop, at 19:53:53Z.

### Step 0 of this session

From `data/runs/step0-20261218T0652Z.txt`:

- **Launch** 2026-12-18T06:52:03Z; **hard stop** (launch + 45 min) 07:37:03Z; boot 06:52:09 (the host's clock is UTC).
- **`-rgc`:** before, `2026/12/18 06:52:35.151, 2040 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `06:52:35.217, 420 MHz, 6251 MHz, 0x0000000000000001`.
- **`-rmc`:** before, `06:52:35.244, 420 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `06:52:35.332, 405 MHz, 6251 MHz, 0x0000000000000001`.
- **`-rac`:** before, `06:52:35.360`, and after, `06:52:35.422`, both `405 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "The requested functionality has been deprecated." then "All done.". It was not refused.
- **uv:** not on `PATH` in a non-interactive `ssh` shell; `~/.local/bin/uv` is uv 0.13.12. uv found no Python 3.13.
- **The host:** 9.4G free in the home folder; NVIDIA L4, driver 620.70.06, 0 of 23,034 MiB used; no GPU process.
- **`clock-q-20261218T0652Z.txt`** holds `nvidia-smi -q -d CLOCK` at 06:52:35. It reads "Requested functionality has been deprecated" for the graphics and memory clocks under both "Applications Clocks" and "Default Applications Clocks".

### The session

- **Copy to the host,** 06:53:04Z to 06:53:07Z: the 150 tracked files at 765f8df (`git ls-files -z | rsync -a -0 --files-from=-`), then `data/runs/dev/prompts.jsonl`, `packet.json` and the two scripts (`rsync -a -R`).
- **Step 1, first try,** from 06:53:08Z. `sha256sum -c` of the pins file in the model folder: 16 OK, by 06:54:26Z (78 s). `hostrun --record-host` from 06:54:26Z: uv first fetched CPython 3.13.18 (34.0 MiB), then hostrun stopped at 06:54:34Z with `FileNotFoundError: [Errno 2] No such file or directory: 'uv'`, exit 1, and wrote nothing. It runs `uv pip freeze` for the vLLM environment by the name `uv`, which was not on `PATH`. From then on the scripts put the folder of `~/.local/bin/uv` first on `PATH`. No code changed.
- **Step 1, second try,** from 06:55:33Z: 16 OK by 06:55:40Z; `hostrun --record-host` from 06:55:40Z to 06:55:47Z, exit 0. `data/host/host-record.json` (git-ignored, for the freeze of PLAN M6): `pins_sha256` `c1712e8e65e9ff681a817908892bd79eb1b53498c001491668b8054073ef1ecd`, the hash of the pins file in the run packet; `vllm_version` 0.35.0; `pip_freeze_sha256` `d818f8e6ab9644f4c32c43af4688938dcf95dee3bb36f24c7bdb3534b6c64287`.
- **Step 2,** at 06:55:47Z: `hostrun --clocks data/runs/clocks-before.csv`, exit 0, "no application-clock setting" (The clocks, below).
- **Step 3,** from 06:55:47Z: the server, with SPEC 10.1's command as `[vllm].serve` gives it, started detached (`setsid nohup <command> > data/runs/server.log 2>&1 < /dev/null &`, its PID in `data/runs/server.pid`). Its log says "init engine (profile, create kv cache, warmup model) took 100.32 s (compilation: 18.85 s)", then "Starting vLLM server" at 06:58:07, and "Application startup complete." was seen at 06:58:12Z: about 2 min 20 s from the start. Its lines on the KV cache:
  - "Setting attention block size to 1344 tokens to ensure that attention page size is >= mamba page size."
  - "Available KV cache memory: 8.95 GiB"
  - "GPU KV cache size: 442,368 tokens, Maximum concurrency for 32,768 tokens per request: 13.50x"
  - "Extended KV cache to 432 blocks (8.86 GiB)."
- **Step 4,** with the stop line at the hard stop minus 12 minutes, `--stop-at 2026-12-18T07:25:03Z`, for both runs:
  - `nemotron-off` from 06:58:12Z to 06:59:12Z, exit 0; its preflight: "30 prompts fit, the longest 5645 tokens";
  - `nemotron-on` from 06:59:12Z to 07:01:54Z, exit 0; the longest prompt 5643 tokens;
  - `data/host/` and `data/runs/` were copied to the Mac at 07:02:07Z to 07:02:09Z, before T10.13.
- **Step 5:**
  - T10.13 from 07:02:10Z to 07:03:30Z: `flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 --with pytest==9.2.0 python -m pytest -q -m gpu tests/test_gpu.py` gave "3 passed in 79.60s", exit 0. uv installed pytest 9.2.0 and its dependencies, 5 packages, for it.
  - The server was stopped at 07:03:30Z with `kill -TERM` to its process group, which had ended by 07:03:34Z. vLLM's own shutdown force-killed its engine process (its log, 07:03:30). At 07:03:34Z, `nvidia-smi --query-compute-apps` listed no process.
  - `hostrun --clocks data/runs/clocks-after.csv` at 07:03:34Z, exit 0, "no application-clock setting".
- **The end:** a check that no process of the session was left on the host, and the last copy of `data/host/` and `data/runs/` to the Mac, from 07:03:39Z to 07:03:52Z; then `data/runs/host-done.txt`, at 07:03:58Z, released the host. The hard stop was not reached: the session ended 33 minutes before it, and the runs ended 23 minutes before their stop line.

### The clocks

- **Before** (`2026/12/18 06:55:47.602`): `clocks.current.sm` 210 MHz and `clocks.max.sm` 2040 MHz; the four application-clock fields `[Requested functionality has been deprecated]`; `clocks_event_reasons.active` `0x0000000000000001`; `clocks_event_reasons.applications_clocks_setting` `Not Active`.
- **After** (`2026/12/18 07:03:34.632`): 315 MHz and 2040 MHz; the same four fields; `0x0000000000000001`; `Not Active`.
- **While busy** (`gpu_samples` of each collected meta): `nemotron-off` has 58 busy lines and 1 idle, with SM clocks of 990 to 1,710 MHz, utilization 100% and 71.6 W on average, and at most 20,148 MiB; `nemotron-on` has 158 busy lines and 4 idle, with 870 to 2,025 MHz, 99.5% and 71.7 W, and at most 20,150 MiB. Every busy line has the reasons `0x0000000000000004`, the software power cap.

### Collected and measured

- `caffeinate -i uv run --offline python -m filings.collect --setting dev --run nemotron-off`, then with `--run nemotron-on`: exit 0 each, "30 rows (answered 30)" [1, 2]. So the packet, the prompts and every row's prompt hash agree with `results/packets/dev.json`, `prompts.jsonl` and the two Claude runs (collect's checks).
- A script read the answer rows and metas, as in part a; TTFA and total are by nearest rank over the 30 rows.
- **`nemotron-off`**, from 06:58:13Z to 06:59:12Z by its meta; `wall_seconds` 58.4; `stopped_at_line` false:
  - 30 `answered`, each in 1 attempt, all with `finish_reason` `stop`; no `error`, `not_run` or `no_answer`, and no flag; `model` `nemotron-fp8` in 30 of 30;
  - input tokens: mean 4,899.6, max 5,645; output tokens: mean 114.1, max 325;
  - TTFA p50 1.36 s and p90 5.85 s; total p50 12.45 s, p90 21.99 s and max 28.06 s;
  - 2 declined, `dev-02` and `dev-07`; `final_answer` is null for 5, `dev-03`, `dev-08`, `dev-12`, `dev-23` and `dev-27`;
  - no bad citation; of the 28 answers not declined, 17 cite a passage, and 14 a passage on a gold page.
- **`nemotron-on`**, from 06:59:12Z to 07:01:54Z by its meta; `wall_seconds` 161.3; `stopped_at_line` false:
  - 30 `answered`, each in 1 attempt, all `stop`; no `error`, `not_run` or `no_answer`, and no flag; `model` `nemotron-fp8` in 30 of 30;
  - input tokens: mean 4,897.6, max 5,643; output tokens, reasoning included: mean 554.7, max 952;
  - TTFA p50 34.29 s and p90 55.88 s; total p50 36.94 s, p90 56.36 s and max 69.03 s;
  - 3 declined, `dev-02`, `dev-07` and `dev-13`, the three that both Claude runs declined; `final_answer` is null for 2, `dev-08` and `dev-24`;
  - no bad citation; of the 27 answers not declined, 19 cite a passage, and 17 a passage on a gold page.

### CHECKs settled

- **The maximum concurrency at 32,768 tokens (SPEC 10.1):** 13.50x, at least 8, and T10.13 passed. The server committed 432 blocks, not the 424 of the 2026-12-14 log; by SPEC 10.1's accounting, 432 / 32 = 13.5.
- **The stream forms (SPEC 10.1), against the server:** T10.13 passed. `/tokenize` answered in the form of SPEC 10.1 for all 4 requests; each stream had content chunks, then one usage chunk with empty `choices`, then `data: [DONE]`; both modes parsed, and reasoning on held `</think>`. The CHECK's other half, against vLLM's source, is left open (below).
- **The clock fields (SPEC 10.1):** the header of both clock files is T10.19's H exactly, the clock values end in ` MHz`, and the names are `clocks_event_reasons.*`. The application-clock values are new (below).
- **`gpu.csv` (SPEC 10.1):** its header is that of T16.2's fixture exactly, `timestamp, utilization.gpu [%], memory.used [MiB], power.draw [W], clocks.current.sm [MHz], clocks_event_reasons.active`, with the values in ` %`, ` MiB`, ` W` and ` MHz`.

### Left open

1. **uv on the host** is not on `PATH` in a non-interactive `ssh` shell, while DATA's and TESTING's host commands, and hostrun's `uv pip freeze`, call it by name. This session put `~/.local/bin` first on `PATH`. An amendment can say so, or the host's owner can set its `PATH`.
2. **Application clocks:** driver 620.70.06 reports them as deprecated, in the clock files, in `nvidia-smi -q` and in the answer to `-rac`. SPEC 10.1's secondary check therefore compares equal strings, and cannot see an `-ac` setting by the clock values; only `clocks_event_reasons.applications_clocks_setting` is left. SPEC 10.1 and T10.19's line need an amendment.
3. **`server_lines` (SPEC 16)** keeps every line with "KV cache", and vLLM's periodic lines "… GPU KV cache usage: …" have it too. So a run's meta holds those of the runs before it: `nemotron-on`'s has 6 such lines from `nemotron-off`, besides the 6 start-up lines.
4. **Kernels compiled during a run:** from 06:59:12 to 06:59:14, at the start of `nemotron-on`, vLLM logged three Triton kernels compiled during inference (`_topp_sb_stats_kernel`, `_topp_sb_step_kernel` and `_topp_sb_mask_kernel`), for top-p sampling, which no request had used before. The first requests of `nemotron-on` carry that time. The log also says that FlashInfer is disabled, so sampling falls back, and that the default Mamba SSU config is used.
5. **The power cap:** every busy sample of both runs shows the software power cap, at about 72 W on average. This is with the clocks reset as step 0 gives it.
6. **The vLLM source half of the stream CHECK** (`protocol.py`, `serving.py` and `stream_processor.py` of the installed vLLM 0.35.0) was not read in this session.
7. **The answers' form:** Nemotron left out the final-answer line in 5 answers without reasoning and 2 with it, and cited no passage in 11 and 8 of the answers it did not decline. Neither happened in the Claude runs. Part c's grading tells how these answers score.
8. **Tokens against the planning assumptions:** Nemotron's prompts are 4,899.6 tokens on average (max 5,645), near the 5,000 or so of SPEC 10.1. Its output tokens average 114.1 (max 325) without reasoning and 554.7 (max 952) with it, far below `max_tokens` 2,048 and 16,384. They go into the amendment after M5, with the figures of parts a and c.

### Commits

In order:

1. Add the nemotron-off answers of the first development pass
2. Add the nemotron-on answers of the first development pass
3. Add the log of part b of the development runs (this entry)

## 2026-12-18: Development runs, part c: the grading of the first pass (PLAN M5)

The grader graded every `answered` row of the four runs of the first development pass, `haiku-1`, `sonnet`, `nemotron-off` and `nemotron-on`, through the Message Batches API (SPEC 11.1): 120 grades. That completes the first pass. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `docs/`, `uv.lock` and `pyproject.toml` are as at c05e122.

**Not run:** no GPU host, no `ssh`, no AWS and no SEC call, and no other run. The network carried only the Anthropic API requests of `filings.grade`: 2 batch creations, their polls and their results. PostgreSQL was not started, since grading does not use it. The command ran under `caffeinate -i`, with its output in the git-ignored `data/logs/`.

The numbers in brackets are those of the commit list below.

### The grading

- `caffeinate -i uv run --offline python -m filings.grade --setting dev --budget-usd 14.531286`: 15 minus the ledger total at its start, 0.4687131, rounded down to the millionth; no reservation was open. From 07:10:22Z to 07:12:27Z by its meta, exit 0, "graded 120 rows, 0 of them ungraded", and `budget_stopped` false [1].
- **The batches** (`results/grades/dev/batches.jsonl`): two, of 100 and 20 requests, both attempt 1. They were created at 07:10:23Z and 07:10:24Z, and found ended at 07:12:25Z and 07:12:27Z: 122 s and 123 s. A poll finds a batch ended, every 60 s (`poll_seconds`), so each took at most that.
- **Reservations:** 120, one per request at its bound at the batch price, $10.473714 in all, each settled when its batch ended (SPEC 15).

### Measured

A script read `results/grades/dev/grader.jsonl`, the answer rows and the ledger.

- **Every grade** took 1 attempt, with no failure, and none is `ungraded`. A grade is `declined` exactly when its answer row is `declined`.
- **The grader's tokens** (`usage`; output tokens include thinking) and cost, by the run graded:

| Run | Input mean | Input max | Output mean | Output max | Cost |
|---|---|---|---|---|---|
| `haiku-1` | 1,014.2 | 1,461 | 88.7 | 215 | $0.087450 |
| `sonnet` | 1,025.2 | 1,442 | 83.8 | 307 | $0.086640 |
| `nemotron-off` | 940.4 | 1,292 | 125.9 | 457 | $0.094192 |
| `nemotron-on` | 862.2 | 1,057 | 99.1 | 330 | $0.081464 |
| All 120 | 960.5 | 1,461 | 99.4 | 457 | $0.349746 |

- **The cost:** 115,258 input and 11,923 output tokens, $0.349746 at the batch price ($4 and $20 per million tokens, halved), or $0.002915 a grade.
- **The labels:**
  - `haiku-1`: 26 `correct`, 1 `incorrect` (`dev-19`) and 3 `declined` (`dev-02`, `dev-07` and `dev-13`);
  - `sonnet`: the same, 26, 1 (`dev-19`) and 3;
  - `nemotron-off`: 22 `correct`, 6 `incorrect` (`dev-05`, `dev-13`, `dev-18`, `dev-19`, `dev-24` and `dev-30`) and 2 `declined` (`dev-02` and `dev-07`);
  - `nemotron-on`: 23 `correct`, 4 `incorrect` (`dev-10`, `dev-12`, `dev-19` and `dev-30`) and 3 `declined` (`dev-02`, `dev-07` and `dev-13`).
- The Nemotron answers without a final-answer line (part b) were all graded `correct`: 5 of `nemotron-off` and 2 of `nemotron-on`.
- **The ledger** `results/spend.jsonl` [2]: 360 lines, 240 of them from this command, 120 reservations and 120 settlements, and no open reservation. Its total is $0.8184591: $0.025811 for `haiku-1`, $0.442902 for `sonnet` and $0.349746 for the grading.

### CHECK settled

- **A batch request accepts `output_config.format` (SPEC 11.1):** all 120 requests had the body of `grader_request`, with `output_config` holding `effort` `high` and `format` of type `json_schema` with `GRADE_SCHEMA`. Every one gave a grade on its first attempt, and none is `ungraded`. So grading stays on the Batch API at the batch price, and `grade_live` is not needed.

### Left open

1. **The grader's `max_tokens`:** the largest output measured is 457 tokens (`nemotron-off`), so SPEC 11.1's rule gives min(32,768, max(4,096, 1,024)) = 4,096, for the amendment before the freeze.
2. **The grading budget:** the grades average 99.4 output tokens, against the 3,000 a grade of SPEC 15's estimate, and 960.5 input tokens. The amendment after M5 sets the budget from these, with the answer tokens of parts a and b.
3. **The engines on the development set,** as graded: Haiku and Sonnet 26 of 30 `correct` each, Nemotron 22 without reasoning and 23 with it. `dev-19` is `incorrect` in all four runs, and `dev-30` in both Nemotron runs. The questions declined are among the three whose gold pages retrieval did not all find (part a).
4. **The second pass** of part a's plan waits for the amendments that this first pass leads to.

### Commits

In order:

1. Add the grades of the first development pass
2. Add the grading of the first development pass to the API spend ledger
3. Add the log of part c of the development runs (this entry)

## 2026-12-18: The ninth fix pass

The eighth fix pass left points open, and the development set (PLAN M4) left notes; PLAN, DATA, AGENT-WORKFLOW and CLAUDE.md also lagged behind data prep and the development set. Sixteen points of 2026-12-18 cover them, and this pass writes them into SPEC, TESTING, DATA, PLAN, AGENT-WORKFLOW and CLAUDE.md. On three of them (11, 15 and 16) the pass was to choose, and says below why it chose as it did. It ran on a branch of its own, from 765f8df, while parts b and c of the development runs (PLAN M5) ran on main. Where SPEC was silent, it now says what the code does; one point changes what the code must do: the summary raises for a key twice in `grader-repeat.jsonl` (point 4). T21.1 and T21.2 each gain a condition, and no expected value already in TESTING changed. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 765f8df.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`, since the development runs may have had the database up. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, long output went to `data/logs/`, and the files of the new cases of T11.17, T17.8 and T17.9 were built under `.pytest_cache/` and `data/`, run against the code, and removed afterwards. The checkout of main was only read: its development PDFs and model for `shasum -a 256 -c` and, through `parse_pdf`, for the pages of point 11, and its FinanceBench file only through `committed_text.py`, which prints counts.

The numbers in brackets are those of the commit list below.

### The points

1. **What `blind score` reads** (SPEC 11.3, 14, 23.1). `_score` reads `key.json`, `packet.csv`, `grader.jsonl` and every `results/answers/single/*.jsonl`, through `read_answer_rows`. Of those rows, `stand_ins` uses only the repeats' of the two main runs, which tell whether a repeat replaced its run. The three places that list its reads now say so, 23.1 in the words proposed for it. [1]
2. **Two reasons at once** (SPEC 11.3). The message gives the first in the order of the list. Which reasons can hold together was not plain, so SPEC now says it: the last applies only to a replaced run and the other three only to one that was not, and a run without answer rows has no row for the second or the third, so only those two can. Such a run, with `answered` rows that have no grade and more than 5 rows `error`, `not_run` or `ungraded`, gets the second, without the words `not graded in full yet`. A missing `grader.jsonl` comes before every reason. `_check_final` checks them in this order [2, 24]. No case of T11.17 had two reasons, so it gets an eighth: the third copy without `haiku-1`'s two grades, which must raise the second case's message [3, 22].
3. **A GPU cost without `wall_seconds`** (SPEC 12.6, 17). A meta file that does not exist, or one without the key, gives a null cost, as `wall_seconds: null` does, and in each case `_wall_seconds` logs a WARNING on `filings.summary`: `<path> gives no wall_seconds: the GPU cost of the run is null`. The row of `cost_per_1000_usd` points to it [4]. T17.9, new, checks the three cases on copies of T17.6's fixture, and that T17.6's own run logs no WARNING of `filings.summary` [5].
4. **A key twice in `grader-repeat.jsonl`** (SPEC 17, step 4). `grade --repeat` keeps the file's earlier rows and adds only keys not yet in it, as `grade` does for `grader.jsonl` (11.1): it writes the file whole, from its earlier rows and the new ones, sorted. So a second row of a key means that the file was changed by hand, and step 4 now raises for one, at the first row, in file order, whose key an earlier row has, naming the file and the key. It checks the whole file for that first, then for rows with no first grade, both after step 3, where step 4 was, beside the file's other check. Put where the file is read, as step 1 is, it would come between steps 2 and 3, since the summary reads `grader-repeat.jsonl` after the answer files [6]. T17.8 gets the fault, and a fourth case of order [7]. `numeric` and `retrieve` write `numeric.jsonl` and `results/retrieval/<setting>.jsonl` whole, from their inputs, one row per key, and keep no row of an earlier run, so neither file is appended to. SPEC 17 says that the summary does not check them for keys twice, and why [6].
5. **The summary's other errors** (SPEC 17, 23.1). Every `raise` of `filings/summary.py` was read, with those of the functions it calls. SPEC 17's **Other errors** now lists those outside steps 1 to 4, each by the section that defines it, in the order the code meets them: argparse's exit 2; the gate's `FreezeError`, then the `dataset` rule's; the files read before any figure, with `run_config`'s `KeyError` for a run with no table, and the `ValueError`s of `parse_chunk_key` and `ledger_total`; a line that is not JSON; a missing key or a value of another type, whose error is not fixed. SPEC 23.1 says that none of them writes anything [8]. What the code raises and SPEC does not define is under "Left open".
6. **DATA.** The two "not downloaded yet" and the two "(not yet downloaded)" now give the date of the download, 2026-12-17, and point to the checks in this log, "2026-12-17: Data prep (PLAN M3)". No figure changed. Read where they are, the downloads pass `shasum -a 256 -c` against `pins/dev.sha256` (6 OK) and `pins/bge-base-en-v1.5.sha256` (6 OK), and their sizes add up to the table's 7,272,517 and 436,524,393 bytes. The `[X]` of the database volume stays. [9]
7. **PLAN.** M1 to M4 are marked done, in M0's style, each with the entry of this log that shows its exit: M1 on 2026-12-15, M2 on 2026-12-16, M3 and M4 on 2026-12-17 [10]. M3's step 2 now names `dev/documents.json`, which SPEC 21 says data prep writes [11].
8. **AGENT-WORKFLOW.** The state line and the roles table now run to part a of M5: the fix passes, M1 to M1d, M2 and M2b, data prep, the development set and the first Claude runs. Data prep has a row of its own, the implementer's, with what it wrote; the development set's writer and checker are done, one after the other. The rest waits for M14. [12]
9. **CLAUDE.md, files.** Section 3 now states the rule that every stage has kept: on the Mac, the commands of a session write only inside the repository, except uv's package cache, the volume of `filings-rag-pg` and the session tool's own files. Long output goes to `data/logs/` and scratch files under `data/`; files are written with the editor tools, never with here-documents; and pytest runs with `TMPDIR` under `.pytest_cache/`, a folder made first, since `tempfile` falls back to `/tmp` when `TMPDIR` names none. Section 5's pytest line now does so. The GPU host's lock is outside the rule. [13]
10. **This entry.** Two corrections to part e of the eighth fix pass, whose entry stays as it is:
    - Its "Against today's code" says that every other case and step of T17.8 gave the message expected. The first step of the third case of order did not: its first fault is the missing retrieval row of question 5, so it too gave the message of another hash, with `differs`, as that fault alone did, until M2b (40882c5).
    - Its "Left open" says that the last row wins for a key twice in `grader-repeat.jsonl`, `numeric.jsonl` or the retrieval rows. That holds only for the retrieval rows. In `grader-repeat.jsonl` both rows count (below); in `numeric.jsonl` both count in the agreement figures and kappa, and the last wins in the checker's labels of the sensitivity.
11. **Facts on more than one page** (SPEC 12.2, 21). Chosen: a known limitation, not evidence that lists every page that holds the fact. SPEC 12.2 now says that a gold page is one the evidence names, so that a chunk with the fact on another page is a miss for page recall and MRR, and a citation of it is not correct (12.3). It gives the two examples, read again through `parse_pdf` (Oracle's pages 45 and 82, Intel's 1 and 3), and says that the test set's gold pages can miss such pages too, which is not measured. SPEC 21 says that an item lists the pages it needs, each once, as all 30 do. Listing every page would not mend recall: page recall counts every evidence item (12.2), so a question whose fact was found once, on one of two pages that hold it, would count as half missed. It would also leave the committed set short of SPEC 21 until it was redone, and cannot be done for the test set, whose evidence is FinanceBench's. The development set is unchanged. [15]
12. **CLAUDE.md, Python with `-I`.** Next to the rule that runs Python as `python -I`: `-I` leaves the root off `sys.path`, so `import filings` fails unless the program puts the root there first, as `import sys; sys.path.insert(0, ".")` does in an inline `-c` program run from the root; and no script is saved under `data/`. [14]
13. **How the development set is checked** (SPEC 21). The check of M4 also required evidence pages that are enough to answer, each holding part of what is needed, and a question with one correct answer in the document that names what it needs (company, period, unit), as this log's "Development set, checked" records. SPEC 21 now lists both, and drops an item that fails any check, or that the second pass is unsure of, as that check would have. [16]
14. **"Verbatim"** (SPEC 21). A quote is verbatim up to line breaks and spacing, which the `alnum_stream` check ignores: it may join two lines of the page with a space, as 3 of the 34 do (`dev-03`, `dev-05`, `dev-23`). [17]
15. **An empty quote** (SPEC 21, T21.2). Each quote's `alnum_stream` must not be empty, since the empty string is in every page [18]; T21.2 checks it [19]. Chosen: no minimum length. A longer quote is no more tied to its page, since rows and facts recur on other pages (point 11), and the check of the evidence pages (point 13) ties each quote to its answer. The shortest of the 34 has 12 letters and digits; SPEC 21's own example, "Total 1,234", has 9.
16. **Single-number answers** (SPEC 21, T21.1). Chosen: the kept items, those of `dev/questions.jsonl`, must have at least 10 `number` answers, since the development runs use them, and T21.1 checks it. 18 do. [20, 21]

TESTING's note on how its expected values were made gives the date of those that this pass added: T11.17's eighth case, T17.8's new fault and fourth case of order, and T17.9, each worked out from the rules of its fixture and from its files as written. T21.1 and T21.2 gained conditions, not values. [23]

### What SPEC now says, to confirm

- Point 4: the check for keys twice in `grader-repeat.jsonl` sits in step 4, before the check for first grades, over the whole file, and not as the file is read.
- Point 5: for a row or object without a key of section 16, or with a value of another type, SPEC 17 does not fix which Python error is raised.
- Point 11: a known limitation, written in 12.2, with no change to either set's evidence.
- Point 13: an item that the second pass is unsure of is dropped.
- Point 15: no minimum length for a quote.
- Point 16: the rule holds for the kept items. If a later check ever dropped them below 10, the set would fail T21.1, and since its ids are `dev-01` to `dev-30`, new items would need an amendment.

### Against today's code

T11.17's eighth case ran on the test's own fixture, the repository of T11.14 as its first call leaves it, with that repository's own git. T17.8's new cases and T17.9 ran through `filings.summary.main([])`, gate included, on repositories made as the tests make them. Each was built under `.pytest_cache/`, and removed afterwards.

- T11.17, eighth case: both commands raise the second case's `RuntimeError`, word for word ("2 answered rows of haiku-1 have no grade in results/grades/grader.jsonl"), which has neither `haiku-1-repeat` nor `not graded in full yet`. Nothing under `private/` or `results/grades/` changes, and the fake's `create` is not called. It passes today.
- T17.8, a key twice in `grader-repeat.jsonl`: nothing is raised, and the summary is written with `grader_repeat_changes` `{"changed": 3, "n": 49}` for T17.7's 48 rows. It fails today, until the check of point 4 is made.
- T17.8, the fourth case of order: of the file's 48 rows, item 33's is the 29th and item 35's the 30th, so the copy is the 31st, as the fixture's rules give. With all three faults, the status of `single/haiku-1`, as expected. Without the status, item 33's row (`has no first grade`), not the key twice: it fails today, as above. Without the copy too, item 33's row, as expected.
- T17.9: in each of the three copies, `main` returns 0, `cost_per_1000_usd` of `nemotron-off` is `{"list": null, "batch": null, …}` with T17.6's `basis`, every other value of the summary but `meta` equals T17.6's, and exactly one WARNING of `filings.summary` is logged, with the text of point 3. T17.6's own run logs none, and its `list` is 4.024. It passes today.
- T21.1's and T21.2's new conditions hold on the committed set: 18 items have `answer_kind` `number`, and the shortest quotes have 12, 13, 15, 16 and 16 letters and digits.

### What the tests can be brought to (M1e)

- T11.17: the eighth case.
- T17.8: the fault of a key twice in `grader-repeat.jsonl`, and the fourth case of order.
- T17.9, new.
- T21.1: at least 10 items with `answer_kind` `number`. T21.2: each quote's `alnum_stream` not empty.

### What the code can be brought to (M2c)

- `filings.summary.grader_checks`: before the loop that looks up first grades, a pass over the whole of `grader-repeat.jsonl`'s rows that raises `ValueError` at the first row whose key an earlier row has, naming `results/grades/grader-repeat.jsonl` and the key as `<setting>/<run>/<id>`, as `read_results` does for `grader.jsonl`. Nothing else changes.

### Left open

Where the code and SPEC differ, or SPEC is silent. Nothing here was decided.

- `verdict_text` raises `ValueError` in two cases that SPEC 23.1 does not list: no verdict that needs the failed runs, and `inconclusive (grader)` without a check that excludes 0. `main` cannot reach either.
- `run_config` raises `ValueError` for an engine it does not know, which SPEC 23.1 does not list.
- `impute` raises `ValueError` for an `answered` row whose label is not one of the four, where SPEC 23.1 names only a `refused` row of side a. In a run outside the main comparison, a row with such a label counts as not correct, without an error.
- `citation_correct` raises for a citation number beyond the passages, and `cohen_kappa` for a label outside its list. Neither can be reached from files that their commands wrote.
- A line that is not JSON raises without naming its file. SPEC 17 now says so.
- `numeric` raises `ValueError`, `<setting>/<run>: <id> has two answer rows`, which SPEC does not give.
- The summary logs two WARNINGs that SPEC does not give: `<setting>/<run> is not graded yet: its labels are null`, and one when `numeric.jsonl` does not exist. SPEC 17 gives the `null` figures of both cases.
- Step 1's message has the words `more than one row for`, which SPEC 17 does not require.
- SPEC 21 does not say how the second pass judges that two answers agree, or that it works each answer out before it reads the item's. The check of M4 did both.
- Haiku's answer to `dev-28`, committed under `results/`, holds the whole text of a test question's reference answer, two words (Checks, below). Whether such a row may stay, since H4 does not read `results/`, is not settled here.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "84 files already formatted".
- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 760 passed, 20 skipped and 19 deselected, as at 765f8df. The skips are the 10 tests that need the embedding model and the 10 that need the data, neither of which the branch has.
- `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 765f8df: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, this entry included: 150 questions and 150 files read. It found no question text and no 6-word run of a question or of an answer. It found one whole answer of 8 characters or more, that of `financebench_id_00563`, in `results/answers/dev/haiku-1.jsonl`, which part a of M5 committed (dd7c0ba): a program that printed ids only placed it in the visible answer of `dev-28`, in no other development answer and not in `dev/questions.jsonl`. It is the two-word phrase, 11 characters, that H4 found in the first `dev-29` (this log, "Development set, written"). H4 leaves `results/` out, so no test fails, and this pass changed nothing under `results/`.
- **The documents:** every table row has its header's number of cells, 102 tables with 908 body rows, 3 more rows than at 765f8df; every relative link (37) and anchor (10) resolves. Every Markdown file has as many code blocks as at 765f8df. No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Say that blind score also reads the answer rows of the single runs
2. Say which reason the draw gives when a run has two at once
3. Add T11.17's eighth case: a failed run with rows still to grade
4. Say that a missing meta or wall_seconds gives a null GPU cost, with a WARNING
5. Add T17.9: a Nemotron meta without wall_seconds gives a null cost and a WARNING
6. Raise for a key twice in grader-repeat.jsonl, at step 4 of the summary's checks
7. Add T17.8's cases of a key twice in grader-repeat.jsonl and of its order
8. List the summary's other errors in SPEC 17
9. Date the downloads of the development PDFs and the model in DATA
10. Mark M1 to M4 done, each with the LOG entry that shows its exit
11. Name dev/documents.json in M3's steps
12. Bring AGENT-WORKFLOW's state and roles up to M5 part a
13. Write down the rule that commands on the Mac write only inside the repository
14. Say how Python run with -I imports filings, and save no script under data/
15. State the facts printed on more than one page as a known limitation of page recall
16. Name the two checks of the development set that SPEC 21 left out
17. Say that a development quote is verbatim up to line breaks and spacing
18. Require a development quote with letters or digits (SPEC 21)
19. Make T21.2 fail on a quote with an empty alnum_stream
20. Require at least 10 single-number answers among the kept development items
21. Check in T21.1 that at least 10 kept items have a number answer
22. Say plainly which reason T11.17's eighth case gives
23. Date the expected values that the ninth fix pass added (TESTING)
24. Give the whole reason why only two of the draw's reasons can hold together (SPEC 11.3)
25. Add the log of the ninth fix pass (this entry)

## 2026-12-18: The ninth fix pass, part b

The development runs of M5 ("Development runs", parts a, b and c, above) measured what SPEC had left as `[X]` or as planning assumptions, settled most of its CHECKs, and showed how a GPU session runs. Eighteen points of 2026-12-18 on them, three of them left by the ninth fix pass, are written here into SPEC, TESTING, DATA, PLAN and CLAUDE.md. On five of them (7, 9, 10, 12 and 15) the pass was to choose, and says below why it chose as it did. It ran on the branch of the ninth fix pass, once that branch had been rebased onto main at 71ee70b; LOG.md was the one conflict, resolved with main's entries first and the ninth fix pass's after them. Three points change what the code must do: the grader's `max_tokens` (point 3), the server lines that a run's meta keeps (point 9), and two scripts for the GPU host (point 15). TESTING gains T16.4 and T16.5 and cases of T10.19 and T14.10, and the values of T11.1, T11.3, T11.10 and T11.12 change with `max_tokens`. No point forces Nemotron to run again in the second development pass (point 6). `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 71ee70b.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, ruff with no cache, and long output went to `data/logs/`. No script was saved under `data/`. The checkout of main was only read: some of the files that part b copied back to its `data/runs/` (the server's log, the two clock files, the step 0 files, `host-done.txt`, and the two scripts in `data/runs/partb/`), and its FinanceBench file only through `committed_text.py`, which prints ids and paths.

The numbers in brackets are those of the commit list below.

### The points

1. **The planning assumptions** (SPEC 10.1, 15). SPEC 15 now has a table of the tokens that the development runs measured, per engine and mode, each with its entry of this log: the Claude prompts 6,259.4 tokens on average, at most 7,241; output tokens 468.9 on average (at most 1,019) for `haiku-1` and 224.5 (562) for `sonnet`; Nemotron's prompts 4,899.6 (5,645) without reasoning and 4,897.6 (5,643) with it, and its output tokens 114.1 (325) and 554.7 (952), reasoning included; and a grade, 960.5 (1,461) in and 99.4 (457) out. They replace the assumptions, which SPEC still names, and SPEC says that the test prompts and grades can differ. In SPEC 10.1, the "about 5,000 tokens [X]" of the prompts is now the measured figure: 5,645 + 16,384 = 22,029 of the 32,768 tokens of `--max-model-len`. [3]
2. **Memory** (SPEC 10.1), from the start-up log of M5: a block size of 1,344 tokens, KV-cache groups of 32,768 seven times and 1,344 once, 8.95 GiB for the KV cache, 432 blocks (8.86 GiB), 442,368 tokens, and a maximum concurrency of 13.50x at 32,768 tokens. The block arithmetic now uses 432, not 424: a request of 32,768 tokens takes 7 + ⌈32,768 / 1,344⌉ = 32 blocks, 432 / 32 = 13.5 is the concurrency the log reports, and 8 requests take 256 of the 432. The log of 2026-12-14, 424 blocks at its own flags, stays as a second fit of the same accounting. The CHECK on the concurrency is marked settled. [4]
3. **The grader's `max_tokens`** (SPEC 11.1, 23.1, 23.3). By the rule fixed before M5, min(32,768, max(4,096, the smallest multiple of 1,024 that is at least twice the largest output)): the largest of the 120 grades is 457 tokens, twice that is 914, the multiple is 1,024, and the floor gives 4,096. It was 8,192. [1] TESTING's values that used 8,192 now use 4,096: T11.1's body; T11.3's bound, 0.042024 at 432 bytes; the b of T11.10 and T11.12, 0.041994 at 417 bytes, and T11.10's limit, 1.5 × 2b = 0.125982; and SPEC 15's example. Each case still holds at the new b: in T11.10 one batch of two fits and two in flight do not, and in T11.12 no batch of two fits and each single request does. [2, 22] T15.1's `("claude-opus-5-5", 6000, 8192, batch=True)` stays: it tests `request_bound_usd`, not the grader's setting. So does question 133 of T17.6's fixture, whose 16,384 output tokens are two attempts at the former 8,192; the summary reads no `max_tokens`, and T17.6 now says so. [2]
4. **The budgets and the plan** (SPEC 15, 16, PLAN). At the mean tokens, live for the answers and at the batch price for the grades: a Haiku answer $0.00086039, a Sonnet answer $0.0147638, a grade $0.002915. The table: spent, the ledger total, $0.8184591, with no open reservation; the second development pass $0.8185257; Haiku's three runs $0.3871755; Sonnet $2.21457; the 1,260 grades $3.6729; in all $7.9116303. With the reserve for repeating both main runs, $1.0035585 (150 Haiku answers and 300 grades), the worst case is $8.9151888, far under $100, so no run is dropped. The grading budget is max(1.25 × $3.6729, $3.6729 + $4.9206) = $8.5935, rounded up to $9, where $4.9206 bounds one batch of 100 grades at `max_tokens` 4,096, each of 4,023 bytes, the largest development grade request. Haiku keeps $1 and Sonnet $8, each its estimate plus the bounds of 8 requests in flight ($0.08 and $1.64). The development runs keep $15 for both passes, of which $0.82 is spent and about $0.82 is the second pass; the rest covers the bounds in flight, such as the $5.56 of the second pass's 120 grade requests. `grade`'s line in SPEC 16 now has `--budget-usd 9`, and the owner's to-do 1 the worst case. [5]
5. **GPU time** (SPEC 15, PLAN M8). At concurrency 8, `nemotron-off` took 58.4 s for 30 questions, 1.95 s a question, and `nemotron-on` 161.3 s, 5.38 s. For 150 questions that is 292.0 s and 806.5 s a run, and step 7's four runs, three without reasoning and one with it, take 3 × 292.0 + 806.5 = 1,682.5 s, about 28 minutes; the server's start adds about 2 minutes 20 seconds, 06:55:47 to 06:58:07 at M5. About 30 minutes in all, where 1 to 1.5 hours had been planned, so it fits the former stop line, 2 hours after the server's start, with about 90 minutes to spare. M8's session is shortened to at most 1 hour 30 minutes from the host's launch to its hard stop, with the stop line 12 minutes before the hard stop, as at M5. With the server up 6 minutes after the launch, as at M5, the runs have about 72 minutes for their 28. [6]
6. **The second development pass** (SPEC 15, PLAN M5). It repeats `haiku-1` and `sonnet`, with the same request keys, then grades again every `answered` row of the four runs, the Nemotron rows of the first pass included. Nemotron runs again only if an amendment changes the prompts (retrieval or `prompts/answer.txt`), the Nemotron request (10.1) or the reading of the answers (10.1, 10.3), in another GPU session of at most 45 minutes, before the second pass's grading. [7] No point of this pass changes any of the three. The grader's `max_tokens` changes the grading, which the second pass repeats anyway. The server lines (point 9) and the session scripts (point 15) change what is recorded and how the host is driven, not the request or the reading. Points 10 and 13 send no extra request and change no prompt. So none forces that session.
7. **uv on the GPU host** (SPEC 16, DATA, TESTING, CLAUDE.md 4). Chosen: every host command runs after `export PATH="$HOME/.local/bin:$PATH"`, as the session of M5 did; no code looks for uv anywhere else. The host commands call uv by name themselves (`uv run`), not only `hostrun`'s `uv pip freeze`, so a change in `hostrun` alone would not have been enough, and the `PATH` line covers both. DATA's host commands start with it, TESTING's GPU command has it, SPEC 16 says why, CLAUDE.md section 4 says to run it, and the session scripts run it themselves (point 15). [8]
8. **Application clocks** (SPEC 10.1, T10.19). Driver 620.70.06 prints `[Requested functionality has been deprecated]` for the four application-clock values, so the two comparisons see equal strings whatever is set, and only `clocks_event_reasons.applications_clocks_setting` can show an `-ac` setting. SPEC says so, keeps the comparisons for a driver that prints the values, and marks the CHECK on the fields' form settled. T10.19 gains M5's line, which gives `[]`, and the same line with `Active`, which gives that field. [9]
9. **`server_lines`** (SPEC 16, 23.1, T14.10). Chosen: the start-up lines only. Of the lines of `data/runs/server.log` before the first that contains `Application startup complete.`, or of all its lines if none does, those with `KV cache` or `Maximum concurrency`. vLLM writes its periodic `GPU KV cache usage` lines only once it is up, so they drop out, as do those of earlier runs of the same server, and the lines that size the cache and the concurrency stay. A log without a completed start-up keeps every such line, so nothing that could belong to the start-up is lost. T14.10 gets a four-line log, with and without its third line. [13]
10. **Kernels compiled during a run** (SPEC 10.1, 12.4, PLAN M10). Chosen: a known effect, with no warm-up. It is one compile of three top-p kernels, about 2 s, once per server process, in its first run with `top_p`, `single/nemotron-on` at M8, against a TTFA p50 of 34.29 s in that run at M5. A warm-up would send each mode a request that no packet holds, and add code and tests, to remove a small effect that happens once. SPEC 10.1 records it, SPEC 12.4 keeps it in the times, and README states it, without a figure, outside the results block. [11]
11. **The power cap** (SPEC 10.1). Every busy sample of both runs shows `0x0000000000000004`, at 71.6 W and 71.7 W on average, with SM clocks from 870 to 2,025 MHz. It is written where SPEC 10.1 describes the stock clocks, as a condition of that policy; the runs do not change. [10]
12. **The stream CHECK** (SPEC 10.1). Chosen: settled on T10.13 against the pinned environment. T10.13 passed at M5 on vLLM 0.35.0, whose `uv pip freeze` output has the SHA-256 `d818f8e6ab9644f4c32c43af4688938dcf95dee3bb36f24c7bdb3534b6c64287`. The freeze records that hash and `--verify-host` checks it at every later session, so M8's server is the one whose streams T10.13 read. Reading vLLM's source on the host at the start of M8 would come after the freeze, when the client could change only by an amendment. One form was not seen: no completion of M5 ended with `finish_reason` `length`. [12]
13. **The answers' form** (SPEC 11.2). An answer without a final-answer line has F `None`, so the numeric checker gives `unparsed`. The agreement leaves such a row out and counts it in `unparsed` (SPEC 17), never as a disagreement, and the sensitivity "numeric checker" keeps the grader's label for it. SPEC 11.2 now says so [14]. As recommended, no prompt change: the grader reads the visible answer, and graded all 7 such answers `correct`. Answers that cite no passage count against citation correctness, and in the share with no valid citation, which SPEC 12.3 already reports.
14. **Step 0's first reset** (PLAN M5). The sentence that expected the first reset to change nothing now gives what M5 saw: right after boot, 2,040 MHz before `-rgc` and 405 to 420 MHz after it, and `-rac`'s answer. The fields cannot tell a boost right after boot from a lock, which is why the reset runs every time. [15]
15. **The GPU session, as run** (SPEC 16, PLAN M5 and M8, CLAUDE.md 4, T16.4, T16.5). PLAN M5 now writes the session down as M5 ran it. The starter launches the host, trying again while AWS has no capacity, and stops it at the hard stop, the launch plus the session's limit. Step 0 writes `data/runs/step0-<UTC>.txt` on the host, then `clock-q-<UTC>.txt`, last, as the mark that step 0 is done. The session runs nothing on the host before that file is there, and creates `data/runs/host-done.txt` on the Mac when it has finished with the host, for any reason, which releases the host. SPEC 16's table of the session's files gains them. Chosen for the scripts: committed code, as recommended. `scripts/host/start.sh` does steps 1 to 4 and `scripts/host/stop.sh` step 5; SPEC 16 specifies them, and T16.4 and T16.5 test them with stub commands. They are under `scripts/`, so the freeze covers them. M8 runs them, and nothing of a session runs from `data/` again. `start.sh` runs `cd` first, as M5's scripts did, then starts the server as a command of its own and writes `$!` to `server.pid` in the next, so that the file holds vLLM's PID; SPEC 16 says why the one-line form after a `cd` would not, and T16.4 checks that `server.pid` holds the stub server's own PID. Beyond M5's steps, `start.sh` does SPEC 13's repeat of a failed `single/nemotron-off` in the same session: more than 5 lines of its `rows.jsonl` with the status `error` or `not_run`, and `single/nemotron-off-repeat` runs next, in place of `single/nemotron-off-2`. The exit statuses are those of M5's scripts: 2 for the arguments, and 10 to 16 for the steps. [16]
16. **The raises and warnings that SPEC did not give** (SPEC 17, 23.1). Written as the code has them, with no code change [17]: `verdict_text`'s two `ValueError`s; `run_config`'s unknown engine; the three rows that `impute` and `failed_run` cannot place; `citation_correct`'s number outside the passages; `cohen_kappa`'s label outside its list; `numeric`'s two answer rows of one id; the summary's two WARNINGs; and step 1's words `more than one row for`. Each raise now says why no file that the commands write reaches it, and none does. `final_verdict` gives `no verdict` and `inconclusive (grader)` only in the cases that `verdict_text` needs, from the same counts and checks. No command writes `config/eval.toml`. Grade rows hold only the four labels, step 3 checks the statuses first, and the summary labels only `answered` rows. Section 10.3 keeps only the prompt's passages in `citations`. `filings.blind score` and the summary pass `cohen_kappa` only its labels. `run_claude` and `collect` write each answer file whole, one row per prompt. The two WARNINGs differ: ordinary use reaches them, in a summary written before the grading or before the numeric check, states whose `null` figures SPEC 17 already gave. They are not faults, so they are written down too, under **Warnings**.
17. **How the second pass judges agreement** (SPEC 21), as M4's check ran: it saw only each item's `dev_id`, `doc_id`, question and kinds, and wrote down its own answer to every item, with its pages, before it read any item's answer. Then it judged agreement: numbers equal at the precision that the question asks for, or else at that of the item's answer; words stating the same facts, with detail that one answer lacks counting against the other only if it contradicts. [18]
18. **Matches under `results/`** (SPEC 14, TESTING H4, DATA). By the ruling of 2026-12-18, `results/answers/dev/haiku-1.jsonl` stays as it is: it is model output, and H4 leaves `results/` out by design, since from the test runs on correct answers will match FinanceBench's reference answers as a matter of course. SPEC 14, H4's row and DATA now say that `committed_text.py` over every tracked file is expected to find matches under `results/` from M5 on, and that the check that must stay clean is H4's, outside `results/`. [19] The entries of this log that ran it over every tracked file and found nothing were right at their commits: the row came with part a of M5 (dd7c0ba).

Beyond the points, the CHECKs that M3 and M5 settled are marked where SPEC, DATA and TESTING state them, each with its entry of this log: the ONNX names and CLS pooling at M3, the form of `model` and T6.1's query text at part a, and the batch's `output_config.format` at part c. `grade_live` stays, and no command calls it. Only the EDGAR CIKs are left, for M13. [20] TESTING's note on how its expected values were made gives the date of those that this part added or changed, each computed by exact fractions and by floating point where it has a figure. [21]

### What SPEC now says, to confirm

- Point 3: `max_tokens` 4,096, about 9 times the largest grade of M5.
- Point 4: grading $9, Haiku $1, Sonnet $8, and the development runs' $15 kept; the worst case $8.92, and no run dropped.
- Point 5: M8 at most 1 hour 30 minutes from launch to hard stop, its stop line 12 minutes before the hard stop.
- Point 6: the second pass, and Nemotron again only for the three kinds of change.
- Point 7: `PATH`, not code.
- Point 9: the start-up lines, cut at `Application startup complete.`.
- Point 10: a known effect, no warm-up.
- Point 12: the stream CHECK settled on T10.13 and the pinned environment, with vLLM's source not read.
- Point 13: no prompt change.
- Point 15: the scripts in `scripts/host/`, frozen with `scripts/`; `start.sh` also does SPEC 13's repeat in the same session, and `stop.sh` runs T10.13 only when it is given a deadline.
- Point 16: the two WARNINGs written down, although ordinary use reaches them.

### Against today's code

- With SPEC 23.3's `max_tokens = 4096`, three tests fail: T14.4, since `config/eval.toml` still has 8192, and T11.13 and T11.14, whose repository is made from SPEC 23.3, so that `main` sends 4,096 where their expected bodies, from `grader_request`'s default, still have 8,192. Each fails on that one value.
- T11.1, T11.3, T11.10 and T11.12 still pass, since their tests and the code both hold 8,192. Once the tests take 4,096 (M1e), they fail until the code does (M2c).
- T10.19's new lines, through `clock_lock`: `[]`, and `["clocks_event_reasons.applications_clocks_setting"]` with `Active`. Both pass today.
- T14.10's four-line log, through `_server_lines`: 3 lines, the periodic one included, so the first case fails today; without the third line, the 3 lines expected.
- T16.4 and T16.5 have no scripts to run yet.
- `grader_request("G")` is 417 bytes and `grader_request("Grader prompt a.")` 432, as TESTING has them.

### What the tests can be brought to (M1e)

With those of the ninth fix pass (above):

- T11.1: `max_tokens` 4096.
- T11.3: the bound of `batch_bound` at 4,096, and 0.042024 in its "Also".
- T11.10 and T11.12: b 0.041994, and T11.10's limit 0.125982.
- T11.13 and T11.14: the docstring of `grader_params`, at 4,096; their bodies follow `grader_request`'s default.
- T14.4: `[grader].max_tokens` 4096.
- T10.19: M5's line, and the same with `Active`.
- T14.10: the four-line log, with and without its third line.
- T16.4 and T16.5, new.

### What the code can be brought to (M2c)

With point 4 of the ninth fix pass (above):

- `config/eval.toml`: `[grader].max_tokens = 4096`, with SPEC 23.3's comment.
- `filings/claude.py`: `grader_request`'s default `max_tokens` 4096.
- `filings/hostrun.py`, `_server_lines`: only the lines before the first that contains `Application startup complete.`, or all of them if none does.
- `scripts/host/start.sh` and `scripts/host/stop.sh`, new, as SPEC 16 gives them.

### Left open

- A change only to the reading of the answers (10.1, 10.3) could be applied by collecting the kept `rows.jsonl` again, without a GPU session; SPEC 15 runs Nemotron again for it all the same.
- The session scripts first meet the host at M8, after the freeze. T16.4 and T16.5 stub util-linux's `setsid`, GNU `date`, `flock`, `timeout`, `nvidia-smi` and uv, so a fault that only the host shows would need an amendment then. Running them on the host before the freeze would need a GPU session that the plan does not have.
- The run packet's seven files do not include `scripts/host/`. The freeze covers them, but no run's meta records which scripts drove it.
- Test grade requests also carry FinanceBench's notes, so they can be longer than the development ones; $9 holds the estimate and one batch up to a mean of about 6,055 bytes a request.
- `finish_reason` `length` was not seen at M5.
- DATA's database volume is still `[X]`.
- `docs/checks/committed_text.py` is unchanged: its docstring, that H4 runs the same check outside `results/`, still holds.
- AGENT-WORKFLOW's state line and its Runs row still stop at part a of M5.

### Checks

- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "84 files already formatted".
- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 3 failed, 757 passed, 20 skipped and 19 deselected. The three are T14.4, T11.13 and T11.14 (above). After the rebase, before this part, 760 passed.
- `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 71ee70b: `git diff` prints nothing for them.
- **`committed_text.py`** over `git ls-files`, before this entry: 150 questions and 157 files read. No question text and no 6-word run of a question or of an answer; one whole answer, that of `financebench_id_00563`, in `results/answers/dev/haiku-1.jsonl` only, as the ninth fix pass found.
- **The documents:** every table row has its header's number of cells, 104 tables with 925 body rows; every relative link (37) and anchor (10) resolves. Every Markdown file has as many code blocks as at 71ee70b. Of this part's changes to them, two are in SPEC, the `max_tokens` of 11.1's request and of 23.3's TOML, and one in DATA, the `PATH` line of the host commands. No tracked file holds a home path or an e-mail address, and no commit of this pass has a co-author line.

### Commits

In order:

1. Set the grader's max_tokens to 4,096 from the development runs (SPEC 11.1)
2. Give T11.3's and T11.12's bounds at the grader's max_tokens of 4,096
3. Replace the planned token counts with those the development runs measured (SPEC 10.1, 15)
4. Give the server's memory from the start-up log of M5 (SPEC 10.1)
5. Set the budgets and the plan's worst case from the tokens of M5 (SPEC 15)
6. Time step 7 from the development runs, and shorten the second GPU session (SPEC 15)
7. Define the second development pass, and when Nemotron runs again (SPEC 15, PLAN M5)
8. Put ~/.local/bin first on PATH for every host command (SPEC 16, DATA, TESTING, CLAUDE.md)
9. Say that driver 620.70.06 leaves only the event reason to show an -ac setting (SPEC 10.1, T10.19)
10. Record the software power cap as a condition of the stock clocks (SPEC 10.1)
11. Keep the top-p kernel compile as a known effect on nemotron-on's first requests (SPEC 10.1, 12.4)
12. Settle the stream CHECK on T10.13 and the pinned environment (SPEC 10.1)
13. Keep only the server's start-up lines in a run's server_lines (SPEC 16, T14.10)
14. Say what an answer without a final-answer line does in the numeric check (SPEC 11.2)
15. Correct step 0's expectation of the first reset (PLAN M5)
16. Run the host side of a GPU session from committed scripts, and write down its protocol (SPEC 16, PLAN M5, M8, CLAUDE.md)
17. Write into SPEC the raises and warnings that the code has and SPEC did not give (SPEC 17, 23.1)
18. Describe how the second pass judges that two answers agree, as M4 ran it (SPEC 21)
19. Say that the committed-text check finds matches under results/ from M5 on, and that H4's must stay clean (SPEC 14, TESTING H4, DATA)
20. Mark the CHECKs that M3 and M5 settled (SPEC 5, 10.2, 11.1, 23.1, DATA, TESTING T6.1, PLAN M5)
21. Date the expected values that the ninth fix pass, part b, added or changed (TESTING)
22. Give T11.10's bound at the grader's max_tokens of 4,096
23. Add the log of the ninth fix pass, part b (this entry)

## 2026-12-18: Code brought to the ninth fix pass (PLAN M2c)

The ninth fix pass changed what the code must do in four places: the summary's check of `grader-repeat.jsonl` (its point 4), and, in its part b, the grader's `max_tokens` (point 3), the server lines of a run's meta (point 9) and two scripts for the GPU host (point 15). M1e brought the tests to them (c0f37e3..ff590e2), and at ff590e2 `pytest -m "not db and not gpu"` gave 26 failed, 791 passed and 19 deselected. This stage brings the code, the configuration and the scripts to those points, as the two entries' "What the code can be brought to (M2c)" list them, and the 26 pass. No test, document or prompt changed.

**Not run:** no network, API, GPU, ssh or SEC call, and no model. Every command ran offline (`uv run --offline`). The container `filings-rag-pg` was started with `scripts/db.sh start` for one run of the whole suite, and stopped with `scripts/db.sh stop` after it. Nothing was written outside the repository: pytest ran with `TMPDIR` under `.pytest_cache/`, ruff with no cache, and long output went to `data/logs/`. The scripts ran only on the tests' temporary hosts, under T16.4's stubs.

The numbers in brackets are those of the commit list below.

### The changes

1. **The grader's `max_tokens`** (SPEC 11.1, 23.1, 23.3). `config/eval.toml` has `[grader].max_tokens = 4096`, with SPEC 23.3's comment, and `grader_request` in `filings/claude.py` defaults to 4096. T14.4, T11.1, T11.3, both tests of T11.10, T11.12, T11.13 and T11.14 pass. [1]
2. **`server_lines`** (SPEC 16, 23.1). `_server_lines` in `filings/hostrun.py` cuts the log at the first line that contains `Application startup complete.` (the constant `STARTUP_COMPLETE`), or keeps all of it if none does, then keeps the lines with `KV cache` or `Maximum concurrency`. T14.10's four-line case passes, and its other cases still do. [2]
3. **A key twice in `grader-repeat.jsonl`** (SPEC 17, step 4). `filings.summary.grader_checks` first goes over all the file's rows and raises `ValueError` at the first whose key an earlier row has: `results/grades/grader-repeat.jsonl: more than one row for <setting>/<run>/<id>`, in the words of step 1's message for `grader.jsonl`. The check for first grades follows, unchanged. T17.8's new fault and its fourth case of order pass. [3]
4. **`scripts/host/start.sh`** (SPEC 16, T16.4), mode 755 like the other scripts. [4]
   - First `export PATH="$HOME/.local/bin:$PATH"`, then `cd "$HOME/work/filings-rag-mcp" || exit`, each a command of its own.
   - The arguments, before any step (2): the stop line must have SPEC's form, and `date -u -d` must read it; each run must be `single`, `shared` or `dev`, a slash, and a name with a table `[runs.<name>]` in `config/eval.toml`, or the `-repeat` of one (below).
   - Step 1: with `config/freeze.json`, `hostrun --verify-host` (11). Without it, `sha256sum -c` of the pins file, in a subshell that changes to the model folder, which must exit 0 with 16 lines that end `: OK` (10), then `hostrun --record-host` (11). Step 2: `hostrun --clocks data/runs/clocks-before.csv` (12).
   - Step 3: 13 if the stop line is less than 300 seconds away. The server's command is the array `SERVE`, `[vllm].serve` with `$HOME` for each `~`. `setsid nohup "${SERVE[@]}" > data/runs/server.log 2>&1 < /dev/null &` is a command of its own, and `echo $! > data/runs/server.pid` the next. Then `server.log` is read every 5 seconds until it has `Application startup complete.`, and the script gives up with 14 on `Traceback`, on the server's process ended (`kill -0`), or on the stop line less than 60 seconds away. The concurrency is matched with bash's `=~` and SPEC's pattern. Its number is digits, a point and digits, so it is at least 8 exactly when its whole part is, and no floating-point comparison is needed (15 if no line has one). On 14 and 15, `stop_server`, the same function as in `stop.sh`, stops the server's process group before the exit.
   - Step 4: the runs in order, each through `flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 python -m filings.hostrun --setting … --run … --stop-at …`. A run is not started once the time is at or past the stop line, and the log says so. Any status but 0 stops the script with 16, the server left up. After `single/nemotron-off`, `grep -c -F` counts the lines of its `rows.jsonl` with `"status": "error"` or `"status": "not_run"`; above 5, `single/nemotron-off-repeat` is put next and `single/nemotron-off-2` taken out of the runs left.
5. **`scripts/host/stop.sh`** (SPEC 16, T16.5), mode 755. [5]
   - The same first two commands. At most one argument, a deadline in the stop line's form that `date` reads, else 2.
   - T10.13 with TESTING's command, as `timeout --kill-after=15 <s> flock /tmp/gpu-timing.lock uv run … tests/test_gpu.py`, only with a deadline more than 60 seconds away and `server.pid` naming a live process; else the log says why not.
   - Then, if `server.pid` names a live process: `kill -TERM -- -<pid>`, up to 90 checks a second apart for its group to end, then `kill -KILL -- -<pid>` and up to 30 more. Then `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader`, up to 60 times a second apart, until it prints nothing, and `hostrun --clocks data/runs/clocks-after.csv`. It exits 0, with every status in its log.
6. **Both scripts.** Every line that says a step starts or ends, and every command's exit status, comes after `date -u +%Y-%m-%dT%H:%M:%SZ`. `date` is called only in SPEC's three forms, every command but the server by name, and this repository's code only through `uv run --no-project --python 3.13 python -m filings.hostrun …`, beside T10.13's command. Each wait with a length is bounded by its number of checks, with `sleep 1` between them. Nothing of bash 4 or later is used: no associative arrays, `mapfile`, `${var,,}` or `wait -n`, and only indexed arrays, which bash 3.2 has.

### What the tests ask that SPEC does not say

Nothing. Each check of T16.4 and T16.5 is in SPEC 16, and no test stopped the work.

### Choices where SPEC is silent

No test reaches these. Each is written as the scripts do it, for SPEC to confirm or change.

- **The runs that `start.sh` accepts.** SPEC 16 says "a run of `config/eval.toml`". The script also accepts the `<run>-repeat` of one, as `run_config` does (SPEC 23.1), since a run that fails only at its grading is repeated later (PLAN M9), maybe in a session of its own. It accepts a Claude run too, as SPEC words it; `hostrun` then refuses it, and the script stops at step 4 with 16, after the server has started.
- **A failed `cd`** exits with `cd`'s status, 1. SPEC gives no status for it.
- **`server.log` emptied first.** `start.sh` runs `: > data/runs/server.log` just before the server's line, so that no line of an earlier server can be read in the moment before the server's own redirection empties the file.
- **The repeat's edges.** A `rows.jsonl` missing after `single/nemotron-off` exits 0 counts as no line, and the log says so. A `single/nemotron-off-repeat` already among the runs left runs once, next.
- **A damaged `server.pid`.** `stop.sh` reads its first line, and acts on it only if it is a whole number above 1, so that `kill -- -0` or `kill -- -1` can never reach the script's own group or every process of the user.
- **"Prints nothing"** is read on nvidia-smi's standard output. Its standard error goes to the log, and its exit status is logged.
- **The start-up wait has no count.** SPEC gives it no length: it ends on the log, on the server's process or on the stop line. With a clock that does not move, as under the stubs, only the first two can end it.

### Left open

- **A `server.pid` left on the host by an earlier session.** `start.sh` writes `server.pid` only at step 3. Part b of M5 left `data/runs/server.pid` on the host, and its copy on the Mac, with a PID from before the host was stopped. If M8's `start.sh` stops at step 1 or 2 while that file is still there, `stop.sh` reads it. Were that number a live process of the same user by then, `stop.sh` would run T10.13 against no server (with a deadline) and send `TERM`, then `KILL`, to the process group of that number. SPEC does not say whether `data/runs/` on the host is emptied before a session.
- **The development packet.** `results/packets/dev.json` pins `config/eval.toml` and `filings/hostrun.py` at their hashes of c05e122. Both changed here, so `hostrun --setting dev` would now stop with `PacketError` on that packet, and a Nemotron run of the development set needs its packet written again, as an amendment that calls for one (SPEC 15) would anyway. `collect` and the Claude runs do not check those hashes.
- As the ninth fix pass, part b, says, the scripts meet the host's bash 5, GNU `date`, util-linux `setsid` and `flock`, and coreutils `timeout` and `nohup` only at M8.

### Checks

- Before this stage, `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 26 failed, 791 passed and 19 deselected, the 26 being those named above. After it: 817 passed and 19 deselected.
- With the database up (`scripts/db.sh start`), `pytest -q -p no:cacheprovider`, which deselects `gpu` by default: 833 passed and 3 deselected. `scripts/db.sh stop` then left `filings-rag-pg` exited.
- `tests/test_host_scripts.py` alone: 18 passed, T16.4's two checks of its own stubs included.
- Eight bad argument lists, run by hand on one of T16.4's temporary hosts (for `start.sh`: no run, a run without a slash, an unknown setting, an unknown run, a name that cannot be a run's; for `stop.sh`: two arguments, `soon`, and hour 25): each exits 2, and no stub but `date` is called.
- `bash -n` under `/bin/bash` 3.2.57, and `shellcheck`, on both scripts: nothing found.
- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "85 files already formatted".
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this stage has a co-author line (H1, H2).

### Commits

In order:

1. Set the grader's max_tokens to 4096, in config/eval.toml and as grader_request's default (SPEC 11.1, 23.1)
2. Keep only the server's start-up lines in a run's server_lines (SPEC 16)
3. Raise for a key twice in grader-repeat.jsonl before the check for first grades (SPEC 17)
4. Add scripts/host/start.sh, steps 1 to 4 of a GPU session (SPEC 16, T16.4)
5. Add scripts/host/stop.sh, step 5 of a GPU session (SPEC 16, T16.5)
6. Add the log of M2c (this entry)

## 2026-12-18: The tenth fix pass

M2c committed the two session scripts, `scripts/host/start.sh` and `stop.sh` (SPEC 16, T16.4, T16.5), which have run only against the stubs of the tests. M8 would be the first session to run them on the host, after the freeze, when a fix to `scripts/` is an amendment and a run that the frozen code could not finish has no primary result (SPEC 14). This pass adds a scripts check to PLAN M5, a GPU session that runs them on the development set before the freeze. It also adds a session step for the files that earlier sessions leave on the host, which M2c's entry left open; settles in SPEC 16 the choices that M2c made where SPEC was silent; brings AGENT-WORKFLOW to the end of the first development pass; and fills DATA's sizes of the database volume and image. No code, test, configuration or result changed, nor TESTING: `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 3ad3f48.

**Not run:** no network, API, GPU, ssh or SEC call, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. Docker ran only commands that read: `docker version`, `docker system df -v`, `docker image ls` and `docker image ls --digests`, each filtered to this project's container, volume and image. The container `filings-rag-pg` had exited before them, and was neither started nor stopped. Nothing was written outside the repository: pytest ran with its temporary folders under the git-ignored `.pytest_cache/`, and long output went to `data/logs/`. The pass worked on main, with no other branch.

The numbers in brackets are those of the commit list below.

### The changes

1. **The scripts check** (PLAN M5; SPEC 15, step 3; SPEC 16). [1, 2] PLAN M5 has a bullet for it after "A GPU session":
   - After M2c and before the freeze, one GPU session of at most 45 minutes, with the starter, step 0 and the stop line of any session, runs `scripts/host/start.sh <stop line> dev/nemotron-off dev/nemotron-on`, then `scripts/host/stop.sh <stop line>`, started and followed as SPEC 16 says. At $0.8048 an hour (SPEC 1), 45 minutes cost at most $0.6036.
   - Before it, the development packet is written again, `uv run python -m filings.packet --setting dev`, and committed; the first pass's stays in git. M2c changed `config/eval.toml` and `filings/hostrun.py`, two of the six files that the development packet pins, so `hostrun` would stop at the old packet with `PacketError`.
   - Its files go from the host's `data/runs/` to `data/runs/scripts-check/` on the Mac, so that part b's stay as they are, and its rows are not collected: the Nemotron rows of the first pass stay. `data/runs/host-done.txt` keeps its path, since it releases the host; the time that part b wrote there is in part b's entry. With no `config/freeze.json` yet, `start.sh` runs `--record-host` again. That record goes to `data/runs/scripts-check/host-record.json`, and its `pins_sha256`, `vllm_version` and `pip_freeze_sha256` must equal those of part b's `data/host/host-record.json`, which the freeze reads (M6).
   - It passes when `start.sh` exits 0 after both runs, each with a `rows.jsonl` of 30 rows, and `stop.sh` exits 0, its log showing T10.13 run, the server stopped and the GPU free. LOG records it in an entry of its own, with both scripts' and T10.13's exit statuses, and each run's rows by status and wall time beside part b's. If it fails, the code and its tests are fixed before the freeze, and the check runs again in another session of at most 45 minutes.
   - SPEC 15, step 3, names the check in a bullet of its own, with its rows not collected, and SPEC 16 gives its folder as the exception to the files of a GPU session being "copied to the same paths on the Mac". PLAN's note on when the host is started now counts the sessions of M5: the first, the scripts check, and Nemotron again if an amendment needs it.
2. **No earlier session's files on the host** (PLAN M5, "A GPU session"; SPEC 16). [3] M2c's entry left it open: part b left `data/runs/server.pid` on the host, and if `start.sh` stopped at step 1 or 2, `stop.sh` would read that PID and send `TERM`, then `KILL`, to the process group of that number, were a process of the same user to have it by then. A run's folder left by an earlier session could likewise hold an earlier run's files if a run failed before writing its own. The fix is a step of the session, not code. Before `start.sh`, the session moves everything that earlier sessions left in the host's `data/runs/` into a new `data/runs/old-<YYYYMMDDTHHMMZ>/` there, with `mv`, each to the same path under it. It leaves this session's `step0-…` and `clock-q-…` files, which the starter wrote for it; the run packets with their prompts, `<setting>/packet.json` and `<setting>/prompts.jsonl`, which it copies there again anyway; and the `old-…` folders of earlier sessions, so that none is nested in another. The `old-…` folders stay on the host and are not copied to the Mac. PLAN says it in "The session,", which M8 and every later session follow, and SPEC 16 in a sentence after the files of a GPU session. The scripts and their tests are unchanged: T16.4 already starts from an empty `data/runs/`.
3. **M2c's choices, settled in SPEC 16** ("Session scripts"), each as the scripts do it; none was found wrong. [4]
   - A failed `cd` ends a script with `cd`'s own status, 1, before its arguments are checked.
   - `start.sh` takes a run of `config/eval.toml` or the `<run>-repeat` of one, as `run_config` does, so that the third session of SPEC 13 can run `single/nemotron-off-repeat`. It checks the table `[runs.<name>]` only, not the engine: a Claude run passes, `hostrun` refuses it, and the script exits 16 at that run, after the server has started.
   - `start.sh` empties `data/runs/server.log` just before the server, so that no line of an earlier server is read before the server's own redirection has emptied the file.
   - The wait for the server's start-up has no length, and so no number of checks: the start-up line, a `Traceback`, the end of the server's process, or the stop line less than 60 seconds away ends it; under T16.4's stubs, whose clock does not move, only the first three can.
   - After `single/nemotron-off`, a `rows.jsonl` that is not there counts as no failed row, and the log says so; `hostrun` writes one whenever it exits 0. A `single/nemotron-off-repeat` already among the runs left runs once, next.
   - `stop.sh` takes `server.pid` to name a live process only when its first line is a whole number above 1, in digits with no leading 0, and `kill -0` finds that process, so that `kill -- -0` or `kill -- -1` is never sent.
   - "Prints nothing", in the wait for the GPU to be free, is an empty standard output of nvidia-smi; its standard error and exit status are in the log.

   TESTING needed no change: T16.4 and T16.5 reach none of these choices, and none of their words differs from them.
4. **AGENT-WORKFLOW** [5]: the state line, now of 2026-12-18, and the rows of the specification, the test writer, the implementer and the runs, brought to the first pass of the development runs (part a on 2026-12-17, parts b and c on 2026-12-18), the ninth fix pass, M1e (c0f37e3..ff590e2, all of 2026-12-18), M2c and this pass. Next come the second pass and the scripts check, then the freeze.
5. **DATA, "Sizes"** [6]: the database volume and image, `[X]` until now. `docker system df -v` printed the volume `filings-rag-pgdata` at 365.9MB, and the image `pgvector/pgvector:pg17`, id 5b07d56d9dff, at 711MB, of which 109.5MB shared and 601.5MB unique. `docker image ls` printed its disk usage as 711MB and its content size as 171MB, and `docker image ls --digests` the digest that SPEC 1 pins.

### Left open

- SPEC 16's table of commands still gives `--record-host` as "GPU host, first session only", and SPEC 14's host record is that of the first GPU session. The scripts check runs it again before the freeze, through `start.sh`, as Nemotron again would; its record goes to `data/runs/scripts-check/`. This pass changed SPEC only where its brief said, so those words stay.
- PLAN does not say what follows if the scripts check's host record differs from part b's. The freeze reads part b's, so `--verify-host` would then fail at M8.
- CLAUDE.md's "A session" (section 4) has neither the step of change 2 nor the scripts check's folder; CLAUDE.md was outside this pass's paths.
- Two of M2c's choices could be stricter, and were settled as the code does them: `start.sh` could refuse a run whose engine is not `vllm` at its argument check, before the server starts, and it could count a missing `rows.jsonl` as a failure, which would repeat the run in the same session. No run list of PLAN gives a Claude run, and `hostrun` never exits 0 without `rows.jsonl`.
- When nvidia-smi fails with nothing on its standard output, `stop.sh`'s log line still reads "nvidia-smi lists no compute process", with the failing status at its end.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 817 passed and 19 deselected, as M2c left it. `tests/test_hygiene.py` again once this entry was written: 30 passed.
- **The documents:** every table row has its header's number of cells, 104 tables with 925 body rows, and every relative link (37) and anchor (10) resolves, as at 3ad3f48. Every Markdown file has as many code blocks as at 3ad3f48.
- `git diff 3ad3f48 --stat` names only `docs/AGENT-WORKFLOW.md`, `docs/DATA.md`, `docs/PLAN.md`, `docs/SPEC.md` and `LOG.md`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over every tracked file, 160 read: only the whole answer of `financebench_id_00563`, in `results/answers/dev/haiku-1.jsonl`, as the ninth fix pass found.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Add the scripts check to PLAN M5: the session scripts on the development set before the freeze
2. Name the scripts check in SPEC 15, step 3, and its files' folder in SPEC 16
3. Move what earlier sessions left in the host's data/runs/ before start.sh (PLAN M5, SPEC 16)
4. Settle in SPEC 16 the choices M2c made where the session scripts' text was silent
5. Bring AGENT-WORKFLOW's state and roles to the end of the first development pass
6. Fill the database volume and image sizes in DATA
7. Add the log of the tenth fix pass (this entry)

## 2026-12-18: Development runs, the second pass (PLAN M5)

Claude Haiku (`haiku-1`) and Claude Sonnet (`sonnet`) answered the 30 questions of the development set again, with the prompts and the request keys of the first pass, and the grader graded every `answered` row of the four runs again, the Nemotron rows of the first pass included, at the grader's `max_tokens` of 4,096 (M2c). This is the second development pass (SPEC 15, step 3; PLAN M5). Nemotron did not run again: no amendment since the first pass changed the prompts, the Nemotron request or the reading of the answers (the ninth fix pass, part b, point 6). `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `docs/`, `uv.lock` and `pyproject.toml` are as at d181c9f.

**Not run:** no GPU host, no `ssh`, no AWS and no SEC call, and no database: the prompts were read from `data/runs/dev/prompts.jsonl`. The network carried only the Anthropic API requests of `filings.run_claude`, 60 requests with one attempt each, and of `filings.grade`, 2 batch creations, their polls and their results. Each command ran under `caffeinate -i`, as `uv run --offline`, which syncs no package, with its output in the git-ignored `data/logs/`.

The numbers in brackets are those of the commit list below.

### Before anything was sent

- **The prompts are the first pass's.** For each of the 30 prompts of `data/runs/dev/prompts.jsonl`, the SHA-256 of its UTF-8 bytes equals its own `prompt_sha256` and that of its row in the committed `results/answers/dev/haiku-1.jsonl` and `sonnet.jsonl`: 30 of 30 in each, with the ids in the same order. The file's SHA-256 is still the `prompts_sha256` of `results/packets/dev.json`.
- **`config/eval.toml`:** `[grader].max_tokens` is 4096.
- **The ledger:** 360 lines and no open reservation; `filings.budget.ledger_total` gives 0.8184591000000002, part c's total of $0.8184591.

### The commands

Each `--budget-usd` is 15 minus the ledger total at the command's start, by `ledger_total`, rounded down to the millionth, as in parts a and c (SPEC 15). None found an open reservation. Each ran as `caffeinate -i uv run --offline python -m filings.<module> … --budget-usd <B>`.

| Command | Ledger total at its start | `--budget-usd` | Limit | UTC, by its meta | Result |
|---|---|---|---|---|---|
| `filings.run_claude --setting dev --run haiku-1` | 0.8184591 | 14.181540 | 14.9999991 | 09:43:57 to 09:44:09 | exit 0, 30 `answered` [1] |
| `filings.run_claude --setting dev --run sonnet` | 0.8442587 | 14.155741 | 14.9999997 | 09:44:17 to 09:44:26 | exit 0, 30 `answered` [2] |
| `filings.grade --setting dev` | 1.2877207 | 13.712279 | 14.9999997 | 09:44:37 to 09:47:42 | exit 0, "graded 120 rows, 0 of them ungraded" [3] |

The limits of the two runs are those of their first log line, min(T0 + L, 100); the grading's is the same sum. `budget_stopped` is false in the three metas.

### The Claude runs

A script read the answer rows and metas of both passes, the first pass's from git, and the ledger. TTFA and total are by nearest rank over the 30 rows (SPEC 12.4), through `filings.metrics.nearest_rank`; tokens are over the 30 rows.

| Run | Pass | Input mean | Input max | Output mean | Output max | TTFA p50 | TTFA p90 | Total p50 | Total p90 | Total max | Spend |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `haiku-1` | first | 6,259.4 | 7,241 | 468.9 | 1,019 | 1.53 s | 2.15 s | 2.29 s | 3.17 s | 4.68 s | $0.0258111 |
| `haiku-1` | second | 6,259.4 | 7,241 | 468.1 | 936 | 1.70 s | 2.43 s | 2.35 s | 3.74 s | 4.89 s | $0.0257996 |
| `sonnet` | first | 6,259.4 | 7,241 | 224.5 | 562 | 0.56 s | 1.07 s | 1.65 s | 3.26 s | 5.02 s | $0.4429020 |
| `sonnet` | second | 6,259.4 | 7,241 | 226.3 | 590 | 0.69 s | 1.16 s | 1.73 s | 3.30 s | 4.79 s | $0.4434620 |

- **The rows of the second pass.** In each run: 30 rows with unique ids, in the order of `prompts.jsonl` and with its prompt SHA-256, each with the keys of the first pass's rows; 30 `answered`, each in 1 attempt, all with `stop_reason` `end_turn`, and `model` `claude-haiku-5-5` or `claude-sonnet-5-5` in 30 of 30; no flag, refusal, error or cache token. The input tokens add up to 187,781 in each run and pass. Output tokens include thinking.
- **The answers.** `final_answer` parses for 30 of 30 in each run. The same three are declined in both runs, as in the first pass: `dev-02`, `dev-07` and `dev-13`. No citation is bad. The text of every visible answer differs from the first pass's, and the final answer differs in 11 of 30 in each run: for `haiku-1`, `dev-03`, `dev-04`, `dev-08`, `dev-11`, `dev-12`, `dev-19`, `dev-20`, `dev-23`, `dev-24`, `dev-27` and `dev-28`; for `sonnet`, `dev-03`, `dev-04`, `dev-05`, `dev-08`, `dev-12`, `dev-19`, `dev-20`, `dev-23`, `dev-24`, `dev-27` and `dev-28`. No label changed (below).
- **Citations.** Sonnet's answers to `dev-04`, `dev-06` and `dev-29`, none of them declined, cite no passage, and its declined `dev-13` now cites one; in the first pass, only that `dev-13` cited nothing. Every Haiku answer cites at least one passage, in both passes.

### The grading

- **The batches** (`results/grades/dev/batches.jsonl`): two more lines, of 100 and 20 requests, both attempt 1. They were created at 09:44:38Z and found ended at 09:47:40Z and 09:47:41Z: 182 s and 183 s, polled every 60 s (`poll_seconds`). The first pass's two lines stay as they were.
- **Reservations:** 120, one per request at its bound at the batch price: $5.559788 in all at `max_tokens` 4,096, against part c's $10.473714 at 8,192. Each was settled when its batch ended.
- **The rows:** 120, one per `answered` row of the four runs, with unique keys (setting, run, id), sorted, and the custom ids `dev__<run>__<id>`. Every grade took 1 attempt, with no failure, so `max_tokens` is among the failures of no row, and none is `ungraded`. A grade is `declined` exactly when its answer row is `declined`.
- **The Nemotron answers** of the first pass are unchanged: `git diff --stat` on `results/answers/dev/nemotron-off.jsonl`, `nemotron-on.jsonl` and their two metas prints nothing.
- **The grader's tokens** (`usage`; output tokens include thinking) and cost, by the run graded:

| Run | Input mean | Input max | Output mean | Output max | Cost |
|---|---|---|---|---|---|
| `haiku-1` | 1,019.1 | 1,462 | 84.1 | 246 | $0.086384 |
| `sonnet` | 1,027.0 | 1,466 | 86.8 | 328 | $0.087672 |
| `nemotron-off` | 940.4 | 1,292 | 120.3 | 432 | $0.092502 |
| `nemotron-on` | 862.2 | 1,057 | 106.9 | 422 | $0.083814 |
| All 120 | 962.2 | 1,466 | 99.5 | 432 | $0.350372 |

- **Against `max_tokens`:** the largest output, 432 tokens, is about a tenth of 4,096. In all: 115,461 input and 11,945 output tokens, $0.350372 at the batch price, or $0.0029198 a grade.
- **The labels**, by run, are those of the first pass (`git show 0dc3b3f:results/grades/dev/grader.jsonl`), row for row: both files have the same 120 keys, and no label changed in any run.

| Run | Pass | `correct` | `incorrect` | `declined` | `ungraded` |
|---|---|---|---|---|---|
| `haiku-1` | first, second | 26, 26 | 1, 1 (`dev-19`) | 3, 3 (`dev-02`, `dev-07`, `dev-13`) | 0, 0 |
| `sonnet` | first, second | 26, 26 | 1, 1 (`dev-19`) | 3, 3 (`dev-02`, `dev-07`, `dev-13`) | 0, 0 |
| `nemotron-off` | first, second | 22, 22 | 6, 6 (`dev-05`, `dev-13`, `dev-18`, `dev-19`, `dev-24`, `dev-30`) | 2, 2 (`dev-02`, `dev-07`) | 0, 0 |
| `nemotron-on` | first, second | 23, 23 | 4, 4 (`dev-10`, `dev-12`, `dev-19`, `dev-30`) | 3, 3 (`dev-02`, `dev-07`, `dev-13`) | 0, 0 |

### The ledger

`results/spend.jsonl` [4]: 720 lines, 360 of them from this pass: 60 reservations and 60 settlements of `filings.run_claude`, and 120 and 120 of `filings.grade`, under the same keys as in the first pass, such as `dev/haiku-1/dev-01#1` and `dev__haiku-1__dev-01#1` (SPEC 11.1, 15). No reservation is open. The pass spent $0.8196336: $0.0257996 for `haiku-1`, $0.443462 for `sonnet` and $0.350372 for the grading, against SPEC 15's estimate of $0.8185257. The total is $1.6380927 (`ledger_total` gives 1.6380927000000012), all of it development spend, which leaves $13.3619073 of the $15 for both passes.

### What went differently from the first pass

- Nothing failed, and no command ran twice. Each command had a smaller budget than in the first pass, since the $15 is shared (SPEC 15), and none came near it.
- The grading's batches took 182 s and 183 s, against 122 s and 123 s, and reserved about half as much, with `max_tokens` 4,096 in place of 8,192.
- The text of every Claude answer changed, and the final answer of 11 in each run, but no label did.
- Sonnet left three answers that are not declined without a citation (above).
- **The committed-text check** over every tracked file, 160 read, finds the whole answer of `financebench_id_00563` in `results/answers/dev/sonnet.jsonl` now, in the visible answer of `dev-28`, as a program that printed ids only placed it, and no longer in `haiku-1.jsonl`, whose answer to `dev-28` no longer has it. It is under `results/`, where the ruling of 2026-12-18 expects such matches (the ninth fix pass, part b, point 18). H4's check, outside `results/`, finds nothing.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`, after the commits of the results: 817 passed and 19 deselected.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- No commit of this pass has a co-author line, and `git status` is clean but for git-ignored files.

### Commits

In order:

1. Add the haiku-1 answers of the second development pass
2. Add the sonnet answers of the second development pass
3. Add the grades of the second development pass
4. Add the second development pass to the API spend ledger
5. Add the log of the second development pass (this entry)

## 2026-12-18: Scripts check (PLAN M5)

The committed session scripts, `scripts/host/start.sh` and `scripts/host/stop.sh` (SPEC 16), ran on the GPU host for the first time, in a GPU session of at most 45 minutes on the development set, before the freeze (PLAN M5, "Scripts check"). `start.sh` did steps 1 to 4 with the runs `dev/nemotron-off` and `dev/nemotron-on`, and `stop.sh` did step 5. The check passed by PLAN's rule (Checks, below). The runs were not collected: their rows are not results, and the Nemotron rows of the first pass stay (SPEC 15). `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `docs/`, `uv.lock` and `pyproject.toml` are as at d181c9f; the tracked files at 8a00172 went to the host.

**Not run:** no Anthropic API call, no grading, no AWS command and no SEC call. From the Mac, the network carried only `ssh` and `rsync` to the host `gpu`, with no tunnel and no port forwarding. The host is started, given step 0 and stopped from outside this repository; nothing here touched its clocks, idle timer or set-up. The timed commands ran under `flock /tmp/gpu-timing.lock`, as the scripts run them. On the Mac, the commands of this repository that ran were `filings.packet` [1] and the tests (Checks); the files that came back were read by scripts that print no question or answer text.

**How the host steps ran:** each script was started from `~/work/filings-rag-mcp` on the host, detached as SPEC 16 says, by one `ssh gpu` command, `cd ~/work/filings-rag-mcp || exit 1; setsid nohup bash scripts/host/start.sh 2026-12-18T10:28:10Z dev/nemotron-off dev/nemotron-on > data/runs/start.log 2>&1 < /dev/null & exit 0`, and the same for `stop.sh 2026-12-18T10:28:10Z` with `stop.log`. Each `ssh` returned within a second. The log was read over `ssh` about every 30 seconds until its last line, "start.sh exits N" or "stop.sh exits N", was there and the script's process was gone. The times below are the scripts' own, unless a file's own time is named.

The numbers in brackets are those of the commit list below.

### Before the session

- `caffeinate -i uv run --offline python -m filings.packet --setting dev`, exit 0: "wrote data/runs/dev/packet.json and results/packets/dev.json: 30 prompts, commit 613a4db339fe778d9ae2ba863df7e2d5f3e22a66" [1]. M2c changed two of the files that the packet pins, so `hostrun` would have stopped at the first pass's packet (PLAN M5).
- **Against the first pass's packet** (`git show HEAD:results/packets/dev.json`, at 613a4db): the same keys; the same `prompts_sha256`, `93bbbf9bc51d2e33f922c9d0f750845bcc7bbedf7db33733618240c73e32dd14`, `n_prompts` 30, `setting`, amendments and freeze fields. Only `commit` (c05e122 to 613a4db) and the hashes of `config/eval.toml` and `filings/hostrun.py`, the two files that M2c changed, differ. The new packet's SHA-256 is `2a8d24c82f546dd2161c51d7330b26d250745494970b60f03b139814ba0101db`, and `data/runs/dev/packet.json` is the same file.

### Step 0 of this session

From `data/runs/scripts-check/step0-20261218T0955Z.txt`:

- **Launch** 2026-12-18T09:55:10Z; **hard stop** (launch + 45 min) 10:40:10Z; boot 09:55:16 (the host's clock is UTC).
- **`-rgc`:** before, `2026/12/18 09:55:32.503, 2040 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `09:55:32.574, 420 MHz, 6251 MHz, 0x0000000000000001`.
- **`-rmc`:** before, `09:55:32.601, 420 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `09:55:32.682`, the same values.
- **`-rac`:** before, `09:55:32.709`, and after, `09:55:32.769`, both `420 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "The requested functionality has been deprecated." then "All done.".
- **uv:** not on `PATH` in a non-interactive `ssh` shell; `~/.local/bin/uv` is uv 0.13.12. It found Python 3.13 in its own folder, where it fetched CPython 3.13.18 at part b.
- **The host:** 9.2G free in the home folder; NVIDIA L4, driver 620.70.06, 0 of 23,034 MiB used; no GPU process.
- **`clock-q-20261218T0955Z.txt`** holds `nvidia-smi -q -d CLOCK` at 09:55:33. As at part b, it reads "Requested functionality has been deprecated" for the graphics and memory clocks under both "Applications Clocks" and "Default Applications Clocks".

### The session

- **Waiting for step 0:** `ssh gpu ls ~/work/filings-rag-mcp/data/runs/` about once a minute from 09:53:38Z. The first two tries, before the launch, found no host (exit 255); the third, at 09:56:08Z, found `clock-q-20261218T0955Z.txt`. The stop line, 12 minutes before the hard stop, is 2026-12-18T10:28:10Z.
- **What earlier sessions left,** moved at 09:56:37Z (PLAN M5, SPEC 16): `mkdir data/runs/old-20261218T0956Z data/runs/old-20261218T0956Z/dev`, then one `mv` for each, to the same path under that folder, each with exit 0: the step0 and clock-q files of 2026-12-17T1909Z and 2026-12-18T0652Z, `clocks-before.csv`, `clocks-after.csv`, `server.log`, part b's `server.pid`, the folder `partb/` (part b's two scripts, their logs and two check files, 7 files), `dev/nemotron-off/` and `dev/nemotron-on/`. Left in `data/runs/`: this session's step0 and clock-q files, `dev/packet.json` and `dev/prompts.jsonl`. The `old-…` folder stays on the host.
- **Copy to the host,** 09:56:47Z to 09:56:53Z: the 160 tracked files at 8a00172 (`git ls-files -z | rsync -a -0 --files-from=- ./ gpu:work/filings-rag-mcp/`, without `--delete`), then `data/runs/dev/packet.json` and `prompts.jsonl` (`rsync -a -R`). By `sha256sum` on the host and `shasum -a 256` on the Mac, these are the same on both: `scripts/host/start.sh` `2adf4bb512dd292b914cbdd9f66757a98ae545b70d8680ba000988979cdfe890`, `scripts/host/stop.sh` `8d8703ab795d188c5904ad5bc06827a3d600741337c5f71c0105ce060ded1dcd`, `packet.json` and `results/packets/dev.json` `2a8d24c8…`, and `prompts.jsonl` `93bbbf9b…`, the packet's `prompts_sha256`. The host had no `config/freeze.json`, no process of a session and no GPU process.
- **`start.sh`,** started at 09:57:14Z; its log runs from 09:57:15Z to 10:03:24Z:
  - **Step 1,** 09:57:15Z to 09:58:39Z: `sha256sum -c` of the pins file in the model folder, exit 0 with 16 lines that end `: OK`, one for each file of the pins, by 09:58:32Z (77 s; 78 s at part b's first try); then `hostrun --record-host`, 09:58:32Z to 09:58:39Z, exit 0, "wrote data/host/host-record.json".
  - **Step 2,** at 09:58:39Z: `hostrun --clocks data/runs/clocks-before.csv`, exit 0, "no application-clock setting".
  - **Step 3,** 09:58:39Z to 09:59:34Z: the server's PID 2900, in `server.pid`. "Application startup complete." was in `server.log` at the 12th check, at 09:59:34Z: 55 s from the start, against 06:55:47Z to 06:58:12Z at part b. vLLM loaded the compiled graph that part b had saved in its cache on the host, `~/.cache/vllm/torch_compile_cache/`: "torch.compile took 0.33 s in total", then "init engine (profile, create kv cache, warmup model) took 10.18 s (compilation: 0.33 s)", against 18.85 s and 100.32 s at part b; "Starting vLLM server on http://127.0.0.1:8000" at 09:59:29. The step's last line: "the server is up, with a maximum concurrency of 14.06x". Its start-up lines on the KV cache:
    - "Available KV cache memory: 9.67 GiB" (part b: 8.95 GiB)
    - "GPU KV cache size: 460,800 tokens, Maximum concurrency for 32,768 tokens per request: 14.06x" (part b: 442,368 tokens, 13.50x)
    - "Extended KV cache to 450 blocks (9.23 GiB)." (part b: 432 blocks, 8.86 GiB)
  - **Step 4,** with `--stop-at 2026-12-18T10:28:10Z`:
    - `dev/nemotron-off` from 09:59:34Z to 10:00:32Z, exit 0: "preflight: 30 prompts fit, the longest 5645 tokens", then "30 rows: 30 answered, 0 error, 0 not_run";
    - `dev/nemotron-on` from 10:00:32Z to 10:03:24Z, exit 0: the longest prompt 5643 tokens; 30 answered, 0 error, 0 not_run.
  - "step 4 ends: no run is left, and the server is up for stop.sh", then "start.sh exits 0", at 10:03:24Z.
- **`stop.sh`,** started at 10:03:47Z, once the start log's last line had been read; its log runs from 10:03:48Z to 10:05:11Z:
  - T10.13 from 10:03:48Z, "1462 s before the deadline", to 10:05:07Z: "3 passed in 79.05s (0:01:19)", exit 0 (part b: "3 passed in 79.60s"). The log has no line of uv installing pytest; part b's had "Installed 5 packages".
  - "the server, PID 2900, is stopped": "kill -TERM -- -2900: exit status 0" at 10:05:07Z, and "the server's process group 2900 has ended" at 10:05:11Z, so no `KILL`. vLLM's own shutdown force-killed its engine process (its log, 10:05:07), as at part b.
  - "nvidia-smi lists no compute process, at check 1: exit status 0", at 10:05:11Z.
  - `hostrun --clocks data/runs/clocks-after.csv`, exit 0, "no application-clock setting".
  - "step 5 ends", then "stop.sh exits 0", at 10:05:11Z.
- **The end:** at 10:05:48Z, `ps` listed no process of the session on the host, `nvidia-smi` no compute process and 0 MiB used, and the host's `data/runs/` held only this session's files besides the `old-…` folder. From 10:05:54Z to 10:06:04Z, `rsync` copied to the Mac's `data/runs/scripts-check/`: `start.log`, `stop.log`, `server.log`, `server.pid`, both clock files, this session's step0 and clock-q files, `dev/nemotron-off/` and `dev/nemotron-on/` (`rows.jsonl`, `meta.json` and `gpu.csv` each), and the host's `data/host/host-record.json` as `host-record.json`. Each of the 15 files has the SHA-256 that `sha256sum` gave for it on the host. Then `data/runs/host-done.txt`, holding 10:06:14Z, released the host. The hard stop was not reached: the session ended 34 minutes before it, and the runs ended 25 minutes before their stop line.
- Nothing else changed on the Mac: `data/runs/dev/` and `data/host/` are as part b left them, but for the packet of [1].

### The clocks

- **Before** (`2026/12/18 09:58:39.886`): `clocks.current.sm` 210 MHz and `clocks.max.sm` 2040 MHz; the four application-clock fields `[Requested functionality has been deprecated]`; `clocks_event_reasons.active` `0x0000000000000001`; `clocks_event_reasons.applications_clocks_setting` `Not Active`.
- **After** (`2026/12/18 10:05:11.785`): 315 MHz and 2040 MHz; the same four fields; `0x0000000000000001`; `Not Active`.
- Both are part b's, value for value; only the times differ.

### The runs, beside part b's

A script read the rows and metas in `data/runs/scripts-check/dev/` and part b's in `data/runs/dev/` the same way: the wall time by `filings.collect.wall_seconds`, TTFA and total by nearest rank over the 30 rows (`filings.metrics.nearest_rank`), and tokens over the 30 rows. For part b's rows it gives the figures of part b's entry.

| Run | Session | Rows | `answered` | Wall | Input mean | Input max | Output mean | Output max | TTFA p50 | TTFA p90 | Total p50 | Total p90 | Total max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `nemotron-off` | part b | 30 | 30 | 58.4 s | 4,899.6 | 5,645 | 114.1 | 325 | 1.36 s | 5.85 s | 12.45 s | 21.99 s | 28.06 s |
| `nemotron-off` | this check | 30 | 30 | 55.8 s | 4,899.6 | 5,645 | 108.8 | 280 | 1.47 s | 5.81 s | 12.34 s | 19.38 s | 30.84 s |
| `nemotron-on` | part b | 30 | 30 | 161.3 s | 4,897.6 | 5,643 | 554.7 | 952 | 34.29 s | 55.88 s | 36.94 s | 56.36 s | 69.03 s |
| `nemotron-on` | this check | 30 | 30 | 171.2 s | 4,897.6 | 5,643 | 611.4 | 1,299 | 32.60 s | 62.83 s | 35.60 s | 64.85 s | 81.35 s |

- **The rows,** in each run: 30, with unique ids, in the order of `prompts.jsonl` and with its prompt SHA-256; 30 `answered`, with `reason` null, each in 1 attempt, all with `finish_reason` `stop`, and `models` `nemotron-fp8` in 30 of 30; no `error` and no `not_run`. Against part b's rows, the input tokens are equal in 30 of 30. The completion is the same in 12 of 30 for `nemotron-off`, at temperature 0, and in 1 of 30 for `nemotron-on`.
- **The metas:** `packet_sha256` `2a8d24c8…`, the new packet's; `head` 613a4db, the packet's commit; `stop_at_utc` 2026-12-18T10:28:10Z, and `command` ends with `--stop-at 2026-12-18T10:28:10Z`; `stopped_at_line` false; `vllm_version` 0.35.0 and `vllm_pip_freeze_sha256` `d818f8e6…`, as at part b; `freeze_commit` and `freeze_sha256` null; no amendment. `nemotron-off` ran from 09:59:35Z to 10:00:32Z, and `nemotron-on` from 10:00:32Z to 10:03:24Z.
- **`server_lines`,** as M2c keeps them (SPEC 16): 6 in each meta, the same start-up lines, from "Using LBNHC KV cache layout." to "Extended KV cache to 450 blocks (9.23 GiB)."; no "GPU KV cache usage" line. At part b, `nemotron-on`'s meta had 12, 6 of them from the serving of `nemotron-off`.
- **`gpu.csv`:** 57 samples for `nemotron-off` and 172 for `nemotron-on` (part b: 59 and 162).

### The host record

Without `config/freeze.json`, step 1 ran `--record-host` again. `data/runs/scripts-check/host-record.json` and part b's `data/host/host-record.json` have the same four keys, and equal `pins_sha256` (`c1712e8e65e9ff681a817908892bd79eb1b53498c001491668b8054073ef1ecd`), `vllm_version` (0.35.0) and `pip_freeze_sha256` (`d818f8e6ab9644f4c32c43af4688938dcf95dee3bb36f24c7bdb3534b6c64287`). Only `recorded_utc` differs: 09:58:39Z against 06:55:47Z. The freeze reads part b's record (PLAN M6); the host's own copy is now this session's.

### Checks

- **PLAN's rule:** `start.sh` exited 0 after both runs, each with a `rows.jsonl` of 30 rows; `stop.sh` exited 0, and its log shows T10.13 run (exit 0), the server stopped (its process group ended after `TERM`) and the GPU free (no compute process). The scripts check passed.
- **The exit statuses:** step 1, `sha256sum -c` 0 with 16 `: OK` lines, and `--record-host` 0; step 2, `--clocks` 0; step 3, the server up, with none of 13, 14 and 15; step 4, `nemotron-off` 0 and `nemotron-on` 0; `start.sh` 0. Step 5: T10.13 0, `kill -TERM` 0, the `nvidia-smi` check 0, `--clocks` 0, and `stop.sh` 0.
- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`, after [1]: 817 passed and 19 deselected.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- No commit of this session has a co-author line, and `git status` is clean but for git-ignored files.

### What went differently from part b

- The host steps ran from the committed scripts, not from scripts made for the session, and nothing of the session ran from `data/`. Nothing failed, and no step ran twice.
- What earlier sessions left in the host's `data/runs/` was moved into `data/runs/old-20261218T0956Z/` first, the session step that the tenth fix pass added.
- The server was up in 55 s: vLLM loaded part b's compiled graph from its cache on the host. Its profile then found 0.4 GiB of peak activation, against 1.13 GiB at part b, so the KV cache had 9.67 GiB, not 8.95 GiB: 450 blocks and 14.06x, not 432 and 13.50x.
- The three Triton kernels for top-p sampling were compiled during inference again, at the start of `nemotron-on` (10:00:32 to 10:00:33, the server's log); the compile cache does not hold them.
- `server_lines` holds the start-up lines only (M2c).
- The output tokens differ (the table), and `nemotron-on` took 171.2 s, against 161.3 s.

### Left open

1. **The KV cache depends on vLLM's compile cache on the host.** A server that compiles its graph (part b) gets 432 blocks (13.50x); one that loads it from the cache in the host's home folder (this session) gets 450 (14.06x). Both pass T10.13's rule of at least 8. A session's `server_lines` record which it was.
2. **Greedy runs differ between server starts.** `nemotron-off`, at temperature 0, gave part b's completion for 12 of the 30 prompts, with the same input tokens for all 30.
3. **Output tokens against `max_tokens`:** the largest, 280 for `nemotron-off` and 1,299 for `nemotron-on`, are far below 2,048 and 16,384.

### Commits

In order:

1. Write the development run packet again for the scripts check
2. Add the log of the scripts check (this entry)

## 2026-12-18: The eleventh fix pass

The second development pass and the scripts check ran on 2026-12-18 ("Development runs, the second pass" and "Scripts check", above), and with them the development runs of PLAN M5 are done. This pass writes their results into PLAN, SPEC and AGENT-WORKFLOW; settles two points that the tenth fix pass left open, the wording of the host record and the session step in CLAUDE.md; records two facts that the scripts check found, the server's start with the host's caches and answers that differ between server starts, counted here again from the rows; and adds a step before the freeze: main pushed, with the owner's approval, and CI passing on it. No rule changed. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 321214d, and so are TESTING, DATA and README.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. The files of the two GPU sessions in the git-ignored `data/runs/` were only read: the server logs with `grep` and `sed`, and the rows with `uv run --offline python -I -c`, which printed counts and ids, never an answer's text. No script was saved. Nothing was written outside the repository: pytest's temporary folders were under the git-ignored `.pytest_cache/`, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The changes

1. **PLAN M5, done** [1]. Its heading says "done on 2026-12-18", and a "Done" bullet names the LOG entries of parts a, b and c, of the second pass and of the scripts check, and the fix passes that wrote what they caused. "The two passes" says that the second ran on 2026-12-18, changed no label in any of the four runs, and spent $0.8196336 against the estimate of $0.8185257, and that Nemotron did not run again, since no amendment changed the prompts, the Nemotron request or the reading of the answers. "Scripts check" has a "Done" line: it passed by its rule, with the host record equal to part b's. PLAN's note on when the GPU host is started says that both M5 sessions are done.
2. **SPEC 15, "Budgets"** [2]: the second pass spent $0.8196336, where it was estimated at $0.82, for a ledger total of $1.6380927 (the second pass's entry). The estimate table keeps its estimates.
3. **The host record** (SPEC 14 and SPEC 16's table of commands) [3]: before the freeze, each GPU session without `config/freeze.json` runs `--record-host` at its step 1; at M5, the first GPU session and the scripts check, where SPEC said "first session only". The freeze reads the first session's record, `data/host/host-record.json`; the scripts check's, in `data/runs/scripts-check/`, was equal to it in `pins_sha256`, `vllm_version` and `pip_freeze_sha256`. This was the first point that the tenth fix pass left open.
4. **The server's start with the host's caches** (SPEC 10.1: a bullet after "Memory", the CHECK, and "Kernels compiled during a run") [4]. Each figure is a line of `data/runs/server.log` (part b) or of `data/runs/scripts-check/server.log`:

   | Line of the server's log | Part b | Scripts check |
   |---|---|---|
   | the compiled graph | "Using cache directory" and "saved AOT compiled function to", under `~/.cache/vllm/torch_compile_cache/` | "Directly load AOT compilation from path", the same path |
   | "torch.compile took …" | 18.85 s in total | 0.33 s in total |
   | "Initial profiling/warmup run took …", after "Warming up Mamba2 SSD Triton kernels..." | 61.30 s | 1.14 s |
   | "… for peak activation" | 1.13 GiB | 0.4 GiB |
   | "Available KV cache memory" | 8.95 GiB | 9.67 GiB |
   | "GPU KV cache size" and maximum concurrency | 442,368 tokens, 13.50x | 460,800 tokens, 14.06x |
   | "Extended KV cache to …" | 432 blocks (8.86 GiB) | 450 blocks (9.23 GiB) |
   | "init engine (profile, create kv cache, warmup model) took …" | 100.32 s (compilation: 18.85 s) | 10.18 s (compilation: 0.33 s) |
   | "Triton kernel JIT compilation during inference" for the three top-p kernels | 06:59:12, 06:59:13 and 06:59:14 | 10:00:32, 10:00:33 and 10:00:33 |

   450 blocks hold 450 / 32 = 14.0625 requests of 32,768 tokens, SPEC 10.1's accounting. No log line names a cache for the Mamba2 kernels; SPEC infers one from the warm-up's 1.14 s, and says so. The rule of at least 8 is unchanged, and M8's server starts with those caches unless the host's home folder loses them. The top-p kernels were flagged again with the graph loaded from the cache, so "once per server process" holds either way, and README's statement of them (PLAN M10, SPEC 12.4) is kept.
5. **Answers between server starts** (SPEC 0, "What is not claimed", "Repeats") [5]. Counted from the two sessions' `rows.jsonl`, `data/runs/dev/<run>/` (part b) and `data/runs/scripts-check/dev/<run>/`, id by id, by `uv run --offline python -I -c` with `sys.path.insert(0, ".")`, which compared the `completion` that SPEC 16's rows hold, and the visible and final answers of `filings.answer.visible_answer` and `final_answer` (SPEC 10.1, 10.3):

   | Run | Prompt SHA-256 and `prompt_tokens` equal | Same completion | Same visible answer | Same final answer | Same `completion_tokens` |
   |---|---|---|---|---|---|
   | `nemotron-off`, temperature 0 | 30 of 30 | 12 of 30 | 12 | 23 | 15 |
   | `nemotron-on`, temperature 0.6 | 30 of 30 | 1 of 30 | 8 | 12 | 2 |

   The same completions are those of `dev-04` to `dev-11`, `dev-22`, `dev-27`, `dev-29` and `dev-30` for `nemotron-off`, and of `dev-11` for `nemotron-on`: the counts of the scripts check's entry. Every row of both sessions is `answered`. SPEC 0 now says, as a fact and with no rule changed, that a run's answers are those of one server process and that the same request can be answered differently in another, with these counts; README states SPEC 0's list (PLAN M10), so it will say so too. SPEC does not say what the optional `nemotron-off-2` is for; SPEC 0 now notes that it runs in the same server process as `nemotron-off` (SPEC 15, step 7).
6. **CLAUDE.md, "A session"** [6]: one line, the session step of the tenth fix pass: before `start.sh`, what earlier sessions left in the host's `data/runs/` goes into `data/runs/old-<YYYYMMDDTHHMMZ>/` there (PLAN M5). Nothing else in CLAUDE.md changed. This was the second point that the tenth fix pass left open.
7. **PLAN M6, before the freeze** [7]: main is pushed, with the owner's approval, and CI passes on that commit (SPEC 22), on its `ubuntu-24.04` runner (`.github/workflows/ci.yml`), so that a failure on Linux is fixed before the paths are frozen. The tests of the session scripts have so far run only under the Mac's bash 3.2, and the scripts themselves on the host at the scripts check.
8. **AGENT-WORKFLOW** [8]: the state line, development runs done, and next the freeze, after the push and CI of change 7. The rows of the specification and of the runs, which the state line would otherwise contradict, now count this pass, and the second pass and the scripts check.

### Left open

- SPEC 15's GPU paragraph still adds about 2 minutes 20 seconds for the server's start at M8, from part b. With the caches, the scripts check's server took 50 s from step 3's start, 09:58:39Z, to "Starting vLLM server", 09:59:29, so the estimate of the second session's length is on the safe side.
- SPEC 13 compares `haiku-2` with `haiku-1`, flips included, but no comparison uses `nemotron-off-2`, and SPEC does not say what it measures. Run in the same server process, it could show differences within one process only.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 817 passed and 19 deselected. `tests/test_hygiene.py` again once this entry was written: 30 passed.
- **The documents:** every table row has its header's number of cells, 109 tables with 945 body rows before this entry, and every relative link (37) and anchor (10) resolves, as at 321214d. Every Markdown file has as many code blocks as at 321214d.
- `git diff 321214d --stat` names only `CLAUDE.md`, `docs/AGENT-WORKFLOW.md`, `docs/PLAN.md`, `docs/SPEC.md` and `LOG.md`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over every tracked file, 160 read: only the whole answer of `financebench_id_00563`, in `results/answers/dev/sonnet.jsonl`, as the second pass's entry found.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Mark PLAN M5 done: the second pass and the scripts check, both of 2026-12-18
2. Give the second development pass's spend in SPEC 15's budgets
3. Run --record-host at each GPU session without config/freeze.json (SPEC 14, 16)
4. Record the server's start with the host's caches, from the scripts check (SPEC 10.1)
5. Say in SPEC 0 that a run's answers are those of one server process
6. Add the session step for earlier sessions' files to CLAUDE.md's GPU session
7. Push main and pass CI before the freeze (PLAN M6)
8. Bring AGENT-WORKFLOW's state to the end of the development runs
9. Add the log of the eleventh fix pass (this entry)

## 2026-12-18: The twelfth fix pass

The eleventh fix pass left open that no comparison uses `nemotron-off-2` (its "Left open", above). The ruling of 2026-12-18 on that point: `nemotron-off-2` gets a comparison with `nemotron-off`, with its flips, as `haiku-2` has with `haiku-1`. Its reason, as given: SPEC already runs, grades and budgets the run (150 of SPEC 15's 1,260 grades) and lists it in the summary's `runs`, but compared it with nothing, so it measured nothing; the scripts check has shown that Nemotron's answers vary, and the reader of the main comparison needs both engines' run-to-run flips. `nemotron-off-2` runs in the same server process as `nemotron-off`, so its flips measure differences within one server process, under batching, not between server starts, as SPEC 0 already says. It adds no API spend. This pass writes the ruling into SPEC and TESTING, settles how the pair meets a repeat of `nemotron-off`, and takes out of PLAN M6 a bash version that no command here showed. No figure of the spec changed. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at 7d9166b, and so are DATA, README, AGENT-WORKFLOW and CLAUDE.md. The test writer, then the implementer, bring the tests and the code to it before the freeze.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. No file under `data/runs/` was read. T17.10's expected values were computed by `uv run --offline python -I -c` from the fixture's rules, without importing `filings`; `filings/summary.py` was read, and not changed, to see how it builds the list. No script was saved. Nothing was written outside the repository: pytest's temporary folders were under the git-ignored `.pytest_cache/`, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The changes

1. **SPEC 13, "Other comparisons"** [1]. A bullet after `haiku-2` − `haiku-1`: `nemotron-off-2` − `nemotron-off`, with its flips, as for Haiku, only when `nemotron-off-2` was made. A paragraph after the one on the bootstrap says what its flips count, the changes within one server process and not those between server starts (SPEC 0), and when it is left out: when `nemotron-off-2` was not made, that is when it was dropped for a repeat of `nemotron-off` in the same session (SPEC 13; `start.sh` leaves it out, SPEC 16), not started before the stop line, or dropped under SPEC 15; and once `nemotron-off-repeat` stands in for `nemotron-off` (change 2).
2. **A repeat of `nemotron-off`** [1]. A repeat in the second session leaves `nemotron-off-2` out, so there is no pair. The rules allow one other case: `nemotron-off` fails only at grading (more than 5 rows `error`, `not_run` or `ungraded`, with at most 5 `error` or `not_run` when it was collected), after `nemotron-off-2` was made, and its repeat runs in a third GPU session (SPEC 13). Until the repeat stands in, the failed run is the run in use, and the pair uses it, as every other comparison does ("When the repeat stands in"). Once it stands in, the pair is left out, where "Which labels" would otherwise pair `nemotron-off-2` with `nemotron-off-repeat`. Why: the repeat comes from another server process, so the flips of that pair would add the differences between server starts to those within one process, and would no longer be what SPEC 0 and the ruling say they are. Keeping the failed `nemotron-off` instead would pair a run that the main comparison no longer uses, whose failed rows, all not correct (SPEC 12.1), would count as flips wherever `nemotron-off-2` is correct. Haiku is unchanged: `haiku-2` − `haiku-1-repeat` still takes the place of `haiku-2` − `haiku-1` once the repeat stands in, since `haiku-1`, `haiku-2` and the repeat are each a separate set of API requests, and a repeat is to `haiku-2` what `haiku-1` was.
3. **A `nemotron-off-2` stopped by the stop line** [1]. Its unfinished rows are `not_run` (SPEC 15, "GPU"), and it was made, so it is compared, with those rows not correct, as every other comparison counts them (SPEC 13: no imputation); its `status_counts` in `runs` show how many there are. No rule of its own was added: it would add a case to the code and the tests for a run that SPEC 15's times make unlikely to stop, about 28 minutes of runs in about 72 before the stop line.
4. **SPEC 17, `summary.json`** [2]. The table of `summary.json` is in SPEC 17, "README numbers". `other_comparisons`' `flips` is an int for `haiku-2` − `haiku-1` and for `nemotron-off-2` − `nemotron-off`, else `null`. The list keeps SPEC 13's order, so the new pair comes right after Haiku's. Every other comparison stays in the list when one of its runs is not made, with `null` figures; this pair alone is left out of the list when SPEC 13 leaves it out, as the ruling has it: it is there only when `runs` has `single/nemotron-off-2` and no repeat stands in for `nemotron-off`. `nemotron-off-2` is the one run that SPEC calls optional (SPEC 0, 15), so a summary without the pair has nothing missing. Section 17's README block shows no other comparison, SPEC 23.1 has no function for them besides `flips(x, y)`, which takes any two lists, and the example of `summary.json` shows only the first entry, so none of them changed.
5. **SPEC 0, "Repeats"** [3]: one clause, that `nemotron-off-2`'s flips against `nemotron-off` are reported as `haiku-2`'s against `haiku-1` are (SPEC 13).
6. **TESTING** [4]. No fixture had `nemotron-off-2` rows. T17.10 is a new case: T17.6's fixture with `nemotron-off-2` added, whose rows and grades are `nemotron-off`'s except at eight questions, which a table lists: six flips, 7, 10 and 26 `correct` in `nemotron-off-2` alone and 4, 13 and 29 in `nemotron-off` alone, among them an `error` row and a `declined` one each way; and two label changes that are not flips, 1 and 16. Each change has its opposite in the same document type and question type, so the run has every count of `nemotron-off`, and the case changes only `runs`, `other_comparisons` and `grader`: thirteen entries, the new one fifth, with 86 against 86 correct, `difference_points` 0.0, `ci95_bootstrap_points` [−3.3333333333333335, 3.3333333333333335] and `flips` 6; and 585 grades, 2 `ungraded`, `usd` 2.08468. A copy of it, in which `nemotron-off` fails at grading (questions 3, 8 and 18 also `ungraded`, 6 rows) and `nemotron-off-repeat`, with T17.6's rows and grades of `nemotron-off`, stands in, checks `other_comparisons` alone: T17.6's twelve entries, with the repeat's name in place of `nemotron-off`, and none for `nemotron-off-2`. The case without the run is T17.6, which now says that its twelve entries have no such pair; T17.7, whose fixture has no `nemotron-off-2` either, keeps its "fourth" and "fifth" entries. "How the expected values were made" counts this pass's values.
7. **PLAN M6** [5]: "with bash 5" is gone. No command here showed the bash version of CI's `ubuntu-24.04` runner, so the line names the runner alone. The Mac's bash 3.2, in the next sentence, is what `bash --version` printed here: 3.2.57.

### How T17.10's values were made

Each twice, by two methods (TESTING, "How the expected values were made"), and none from `filings`:

- the counts and the flips from the fixture's rules by a program, and by hand from the table;
- `difference_points` as an exact fraction, 0, and in floating point, 0.0;
- the bootstrap by two implementations of SPEC 13's rule, written apart: one as SPEC 13's code has it, the other counting each flip question's draws in each resample and taking the two quantiles by hand. Before use, both gave T17.7's figures for `haiku-2` − `haiku-1-repeat`: [−2.0, 6.666666666666667], a difference of 2.0 and 11 flips. For the new pair both gave [−3.3333333333333335, 3.3333333333333335], −10/3 and 10/3;
- `usd` and `usd_per_grade` as exact fractions, 52117/25000 and 4009/1125000, and in floating point.

### Left open

- AGENT-WORKFLOW was not changed: its state line still names the freeze (M6) as the next step, and its Specification row ends at the eleventh fix pass. The tests and the code of T17.10 now come first; the state line can say so once they are done.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 817 passed and 19 deselected, before this entry. `tests/test_hygiene.py` again once this entry was written: 30 passed.
- **The documents:** every table row has its header's number of cells, 113 tables with 969 body rows (111 with 956 at 7d9166b; the new ones are T17.10's row and its two tables), and every relative link (37) and anchor (10) resolves. Every Markdown file has as many code blocks as at 7d9166b.
- `git diff 7d9166b --stat` names only `docs/PLAN.md`, `docs/SPEC.md`, `docs/TESTING.md` and `LOG.md`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over every tracked file, 160 read: only the whole answer of `financebench_id_00563`, in `results/answers/dev/sonnet.jsonl`, as the second pass's entry found.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this pass has a co-author line.

### Commits

In order:

1. Compare nemotron-off-2 with nemotron-off, with its flips (SPEC 13)
2. Give nemotron-off-2's flips in summary.json's other comparisons (SPEC 17)
3. Say in SPEC 0 that nemotron-off-2's flips are reported as haiku-2's
4. Test the comparison of nemotron-off-2 with nemotron-off (TESTING T17.10)
5. Drop the bash version from PLAN M6's CI runner
6. Add the log of the twelfth fix pass (this entry)

## 2026-12-18: The twelfth fix pass, part b

The twelfth fix pass left `nemotron-off-2` − `nemotron-off` out of `summary.json`'s `other_comparisons` whenever SPEC 13 does not make it, and asked whether that was meant (its change 4, above). The ruling of 2026-12-18: SPEC's existing convention, not a new one. The pair is always in the list, right after `haiku-2` − `haiku-1`, so that the list has the same thirteen entries in every case and a reader, such as README's export or the website, can rely on the positions. When SPEC 13 does not make the comparison (`nemotron-off-2` not made, or `nemotron-off-repeat` standing in), its figures are `null`, `flips` included, and its `a` and `b` are the names of SPEC 13, `nemotron-off-2` and `nemotron-off`, even where a repeat stands in for `nemotron-off` elsewhere in the list. The twelfth fix pass's other choices stay: the pair uses the failed `nemotron-off` until a repeat stands in, and a `nemotron-off-2` stopped part-way is compared as made, as the other comparisons treat `not_run` rows. This part writes the ruling into SPEC and TESTING, and brings AGENT-WORKFLOW to the state after it, which settles what the twelfth fix pass left open. No figure changed. `tests/`, `filings/`, `scripts/`, `config/`, `prompts/`, `dev/`, `results/`, `pins/`, `uv.lock` and `pyproject.toml` are as at c5a1b00, and so are PLAN, DATA, README and CLAUDE.md.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. No file under `data/runs/` was read, and no figure was computed again (below). No script was saved. Nothing was written outside the repository: pytest's temporary folders were under the git-ignored `.pytest_cache/`, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The changes

1. **SPEC 13** [1]. The bullet says that the pair is not made in the cases below. The paragraph says "is not made, and its figures are `null`" where it said "is left out", for the same cases and with the same reasons, and ends: in every case the pair keeps its place in SPEC 17's list, and its names.
2. **SPEC 17, `other_comparisons`** [1]. The exception of the twelfth fix pass is gone. The list always holds all thirteen comparisons, so that each keeps its place, with `nemotron-off-2` − `nemotron-off` right after `haiku-2` − `haiku-1`. That pair always names `nemotron-off-2` and `nemotron-off`, even when a repeat stands in for `nemotron-off` elsewhere in the list, since SPEC 13 does not make it then, and its figures are `null` whenever SPEC 13 does not make it, as a comparison's are when one of its runs is not made or not graded in full.
3. **TESTING** [2]. The pair is the fifth entry of every list, and the entries after the fourth move by one:
   - T17.6: thirteen entries. Its table has a fifth row, `single`, `nemotron-off-2`, `nemotron-off`, with `null` figures, since its fixture has no `nemotron-off-2`. Its second copy keeps `null` figures in the six entries without a subset, where it said five.
   - T17.7: `shared/nemotron-off` − `shared/haiku` is the sixth entry, where it was the fifth. Its fourth, `haiku-2` − `haiku-1-repeat`, keeps its place, and its fifth is T17.6's, with `null` figures.
   - T17.10: the row "thirteen entries: T17.6's first four, then the new one, then T17.6's other eight" is gone, since T17.6 has the same thirteen; the row of the fifth entry says that its figures take the place of T17.6's `null` ones.
   - T17.10's copy: T17.6's thirteen entries, the fifth with `a` `nemotron-off-2`, `b` `nemotron-off` and `null` figures, though `nemotron-off-2` was made, where it said twelve entries and none with `a` `nemotron-off-2`.
   - "How the expected values were made" counts this part's changes.
4. **AGENT-WORKFLOW** [3]. The state line says that the twelfth fix pass, in two parts, added the comparison (TESTING T17.10), and that next come its tests and its code (M1f and M2d), then the push of main, with the owner's approval, and CI passing on that commit, then the freeze (M6). The Specification row counts the twelfth fix pass.

### What was checked again

No figure changed, so none was computed again: the seven subsets of T17.6 and of its second copy, T17.7's fourth and sixth entries, and T17.10's fifth keep their values. What changed is where the entries are and which have `null` figures. The thirteen entries of each list, for T17.6, its second copy, T17.7, T17.10 and T17.10's copy, with their names and whether their figures are `null`, were listed again by `uv run --offline python -I -c` from the rules of SPEC 13 and 17, without `filings`, and agree with TESTING as now written: the pair fifth in each, with figures in T17.10 alone; `nemotron-off-repeat` as `b` of the third entry and `a` of the subsets in T17.10's copy; `haiku-1` as `b` in the second copy of T17.6.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 817 passed and 19 deselected, before this entry. `tests/test_hygiene.py` again once this entry was written: 30 passed.
- **The documents:** every table row has its header's number of cells, 113 tables with 969 body rows, as at c5a1b00 (T17.6's table has one row more and T17.10's one fewer), and every relative link (37) and anchor (10) resolves. Every Markdown file has as many code blocks as at c5a1b00.
- `git diff c5a1b00 --stat` names only `docs/AGENT-WORKFLOW.md`, `docs/SPEC.md`, `docs/TESTING.md` and `LOG.md`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over every tracked file, 160 read: only the whole answer of `financebench_id_00563`, in `results/answers/dev/sonnet.jsonl`, as the second pass's entry found.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Keep nemotron-off-2 - nemotron-off in the list with null figures (SPEC 13, 17)
2. Give T17.6 to T17.10 the thirteen entries of other_comparisons
3. Put the tests and code of T17.10 before the push and the freeze in AGENT-WORKFLOW
4. Add the log of the twelfth fix pass, part b (this entry)

## 2026-12-18: The twelfth fix pass, part c

The test writer's M1f brought the tests to part b: T17.6, T17.7, T17.9 and T17.10 as written (main at dd5b6da), with 9 tests failing until the implementer's M2d, all on the missing fifth entry of `other_comparisons`. It noted a limit of T17.10. Both metas held `wall_seconds` 2700.0, and `nemotron-off-2`'s rows are `nemotron-off`'s outside the eight questions of its table, with the same mix and 86 against 86 correct, so its whole entry in `runs` equalled `nemotron-off`'s but for its name: a summary that took `nemotron-off-2`'s cost from `nemotron-off`'s meta would still have passed. `runs` has listed `single/nemotron-off-2` since before the twelfth fix pass, but no fixture had the run until T17.10, so that code had never met values that differ. The ruling of 2026-12-18: give `nemotron-off-2`'s meta a `wall_seconds` of its own, easy to check by hand, and change nothing else in the fixture. No rule and no figure of SPEC changed. Only TESTING and LOG changed; `tests/` is as M1f left it, and the test writer brings T17.10 to this part.

**Not run:** no network, API, GPU, ssh or SEC call, no container, no database and no model. Every command ran offline (`uv run --offline`), and pytest with `-m "not db and not gpu"`. No file under `data/runs/` was read. The new figure was computed by `uv run --offline python -I -c` from SPEC 12.6's rule, without importing `filings`. No script was saved. Nothing was written outside the repository: pytest's temporary folders were under the git-ignored `.pytest_cache/`, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The change

1. **TESTING T17.10** [1]. `results/answers/single/nemotron-off-2-meta.json` holds `wall_seconds` 3600.0, one hour, in place of 2700.0. The ruling gave 1800.0 as an example; 3600.0 was taken instead, since T17.6's decoy, `data/runs/single/nemotron-off/rows.jsonl`, which T17.10's fixture keeps, spans 1,800 s: with 1800.0, a summary that read that decoy for `nemotron-off-2` would get the right figure, 2.6826666666666665, and pass. One hour is as easy to check by hand: $0.8048 for the run's 150 questions. The `runs` row of the expected values gives `nemotron-off-2` every value of `nemotron-off` but `list` in `cost_per_1000_usd`, and a sentence after the table says what does not change. "How the expected values were made" counts this part. T17.10's copy is T17.10's fixture with two changes, so its `nemotron-off-2` meta holds 3600.0 too; it compares only `other_comparisons`, which reads no meta, and its repeat's meta is T17.6's `nemotron-off` meta, 2700.0, so its text did not change.

### The new value and how it was computed

`cost_per_1000_usd.list` of `nemotron-off-2` is `gpu_per_1000(3600, 150)`, the rule of SPEC 12.6: `wall_seconds` ÷ 3,600 × $0.8048 ÷ 150 × 1,000. As an exact fraction it is 2012/375, and in floating point 5.365333333333333, by three orders of the operations, each within 1e-12 of the fraction; TESTING gives it with T17.6's tolerance, 1e-12. The same computation first gave T12.5's figures, 2.6826666666666665 for 1,800 s and 4.024 for 2,700 s.

### Values checked that do not change

Only a run's GPU cost reads its meta's `wall_seconds` (SPEC 12.6, 17), and the meta's other keys are not read (T17.6). So these stay as part b left them:

- `nemotron-off`'s cost, 4.024, from its own meta, 2700.0.
- The rest of `nemotron-off-2`'s entry: `batch` `null` and `basis` in its cost, and its counts, cells, rates, `no_valid_citation`, `latency_s` and `tokens_mean`, which come from its rows; `latency_where` and `gpu_clocks`, fixed strings of SPEC 18.
- `spend_usd`, 0: the ledger total, and T17.10 has no ledger.
- `prices`: the GPU's item, once, with its price per hour, `"$0.8048 per hour"`, and not its hours.
- `grader`, `main_comparison`, `numeric_agreement_by_run` and `other_comparisons`, the fifth entry's 86 against 86, 0.0, [−3.3333333333333335, 3.3333333333333335] and 6 flips included.
- No WARNING record: the meta gives `wall_seconds`.

### Checks

- `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 9 failed, 824 passed and 19 deselected. The nine are the tests that M1f left failing until M2d, all on the fifth entry: T17.6's three, T17.7's, T17.9's three, T17.10's and its copy's. This part changed no test: T17.10's tests still write 2700.0 into `nemotron-off-2`'s meta until the test writer brings them to it. `tests/test_hygiene.py` again once this entry was written: 30 passed.
- **The documents:** every table row has its header's number of cells, 113 tables with 969 body rows, as at dd5b6da, and every relative link (37) and anchor (10) resolves. Every Markdown file has as many code blocks as at dd5b6da.
- `git diff dd5b6da --stat` names only `docs/TESTING.md` and `LOG.md`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over every tracked file, 160 read: only the whole answer of `financebench_id_00563`, in `results/answers/dev/sonnet.jsonl`, as the second pass's entry found.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this part has a co-author line.

### Commits

In order:

1. Give nemotron-off-2 a wall time of its own in T17.10
2. Add the log of the twelfth fix pass, part c (this entry)

## 2026-12-18: Code brought to the twelfth fix pass (PLAN M2d)

The twelfth fix pass, with its parts b and c, added `nemotron-off-2` − `nemotron-off`, with its flips, to SPEC 13's other comparisons, and made it the fifth of the thirteen entries of `summary.json`'s `other_comparisons` in every case (SPEC 17). The test writer's M1f and its part b brought the tests to it (8c107da, dd5b6da, 074fe17), and at 074fe17 `pytest -m "not db and not gpu"` gave 9 failed, 824 passed and 19 deselected: each of the nine failed because the code wrote twelve entries where thirteen are expected. This stage brings the code to the pass, and the nine pass. No test, document, prompt or CI file changed.

**Not run:** no network, API, GPU, ssh or SEC call, and no model. Every command ran offline (`uv run --offline`). The container `filings-rag-pg` was started with `scripts/db.sh start` for one run of the whole suite, and stopped with `scripts/db.sh stop` after it. Nothing was written outside the repository: pytest ran with `TMPDIR` under `.pytest_cache/`, ruff with no cache, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The change

1. **`nemotron-off-2` − `nemotron-off`** (SPEC 13, 17), in `filings/summary.py` [1]:
   - `OTHER_COMPARISONS` has the pair fifth, right after `haiku-2` − `haiku-1`, so that with the seven subsets the list has thirteen entries.
   - `FLIPS_PAIRS`, in place of `FLIPS_PAIR`, holds the two pairs whose flips are counted, Haiku's and this one. `_comparison` counts them for a pair in it without a subset, as it did for Haiku.
   - `_compared_runs` gives the two runs of an entry: each one's run in use, through `_in_use`, as before, but for this pair, `SAME_PROCESS_PAIR`. That pair takes `nemotron-off-2` and `nemotron-off` as made, a failed `nemotron-off` included, until a repeat stands in. Once `nemotron-off-repeat` stands in, that is once `_in_use` gives the repeat, it gives no run, so the entry keeps the names `nemotron-off-2` and `nemotron-off`, with `null` figures, `flips` included. Through `_in_use` alone, `nemotron-off-2` would have been paired with the repeat, as the spec agent's note said; T17.10's copy checks it.
   - A pair with a run not made, or not graded in full, has `null` figures, as `_comparison` already gave them. So the entry is `null` in T17.6, T17.7 and T17.9, whose fixtures have no `nemotron-off-2`.

   T17.6's three tests of `other_comparisons`, T17.7's, T17.9's three, T17.10's and its copy's pass.

### What the tests ask that SPEC does not say

Nothing. Each value that the nine tests check is in SPEC 13 and 17: the fifth place, the two names in every case, the flips, the failed `nemotron-off` used until its repeat stands in, and the `null` figures when `nemotron-off-2` is not made or the repeat stands in. No test stopped the work.

### Choices where SPEC is silent

- **No repeat of `nemotron-off-2`.** SPEC 13 repeats only the two runs of the main comparison. `_compared_runs` takes `nemotron-off-2` as made, never through `_in_use`, so a `nemotron-off-2-repeat.jsonl`, which `read_results` would read as it reads a `-repeat` file for any run of SPEC 17's list, would not take its place in the pair. No test reaches this.

### Checks

- Before this stage, at 074fe17, `pytest -q -p no:cacheprovider -m "not db and not gpu"`, with `TMPDIR` under `.pytest_cache/`: 9 failed, 824 passed and 19 deselected, the nine being those named above. After it: 833 passed and 19 deselected. `tests/test_summary.py` alone: 129 passed.
- With the database up (`scripts/db.sh start`), `pytest -q -p no:cacheprovider`, which deselects `gpu` by default: 849 passed and 3 deselected. `scripts/db.sh stop` then left `filings-rag-pg` exited.
- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "85 files already formatted".
- `uv run --offline python -m filings.readme --check README.md`: exit 0, "README.md: the numbers block matches results/summary.json". There is no `results/summary.json` yet, so the block is the one rendered without a summary.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 143 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- No tracked file holds a home path or an e-mail address other than `test@example.com`, and no commit of this stage has a co-author line (H1, H2).

### Commits

In order:

1. Compare nemotron-off-2 with nemotron-off, fifth of the other comparisons, with its flips
2. Add the log of M2d (this entry)

## 2026-12-18: The freeze (PLAN M6)

Main was pushed at 8baa7e9, with the owner's approval, and CI's run 50406771242, on `ubuntu-24.04`, passed on that commit, as PLAN M6 asks before the freeze. The freeze commit F adds `config/freeze.json` and `docs/amendments.json`, an empty list (SPEC 14). From F on, a change to a frozen path, `filings/`, `prompts/`, `config/`, `scripts/`, `uv.lock` or `pyproject.toml`, needs an amendment, and the gate checks it.

**Not run:** no network, API, GPU, ssh or SEC call, and no model. Every command ran offline (`uv run --offline`). The container `filings-rag-pg` was started with `scripts/db.sh start` for the suite, and left up for the retrieval of PLAN M7 (next entry). Nothing was written outside the repository: pytest ran with `TMPDIR` under `.pytest_cache/`, ruff with no cache, and long output went to `data/logs/`.

The numbers in brackets are those of the commit list below.

### The host record

`filings.freeze --write` read part b's record, `data/host/host-record.json` (git-ignored; recorded at 2026-12-18T06:55:47Z, SHA-256 `16c8b7b5458d60e851111afdbf46f2581dc977c3054591883971727186852fcc`). Read again just before the freeze, its `pins_sha256` (`c1712e8e65e9ff681a817908892bd79eb1b53498c001491668b8054073ef1ecd`, the SHA-256 of `pins/nemotron-nano-9b-v2-fp8.sha256`), `vllm_version` (0.35.0) and `pip_freeze_sha256` (`d818f8e6ab9644f4c32c43af4688938dcf95dee3bb36f24c7bdb3534b6c64287`) equal those of the scripts check's record, `data/runs/scripts-check/host-record.json`, recorded at 09:58:39Z (LOG, "Scripts check").

### The freeze

- `uv run --offline python -m filings.freeze --write --host-record data/host/host-record.json`, at 23:06:07Z, exit 0: "wrote config/freeze.json; commit it with docs/amendments.json, an empty list, as the freeze commit (SPEC 14)".
- **`config/freeze.json`**, SHA-256 `1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2`: `frozen_utc` 2026-12-18T23:06:07Z. The dataset is FinanceBench at revision e04404e3a97f69f79c14d42f24981a1c9c3bcd18, with `sha256` `7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b` and `question_list_sha256` `9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693`, both equal to `[sources]`, as `build_freeze` checks. The PDFs are at commit cc39aeb4afdf33909ee1412188bf89035950c2eb, and the embedding model at revision a5beb1e3e68b9ab74eb54cfd186867f64f240e1a. `mac_files` holds the ten files of SPEC 14; among them `config/eval.toml` is `7510826108db64b34324e3dd2e30dd5f59ba3de575ee01683742054d21481b54`, its hash since M2c. `host` holds Nemotron at revision 8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0 in `~/work/models/nemotron-nano-9b-v2-fp8`, with its pins file, and vLLM 0.35.0 in `~/work/llm-envs/vllm-0.35.0`, with the record's `pip_freeze_sha256`.
- **`docs/amendments.json`**: `[]` and a line end, as the tests' repositories write it.
- **F** [1]: `0ee967ada4d1391aa79b6ca58abc2e71c88670fa`. Its parent is 8baa7e9, and it adds exactly `config/freeze.json` and `docs/amendments.json`. `git log --format=%H -- config/freeze.json` gives F alone.

### Checks at F

- **The gate:** `filings.freeze.gate` on the repository, at HEAD F, returned `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- With the database up (`scripts/db.sh start`), `pytest -q -p no:cacheprovider`, which deselects `gpu` by default, with `TMPDIR` under `.pytest_cache/`: 849 passed and 3 deselected, in 189.49 s. The Mac's load average was about 30 then, from other work; at M2d the same suite took 74.86 s.
- `ruff check --no-cache .`: "All checks passed!". `ruff format --check --no-cache .`: "85 files already formatted".
- `uv run --offline python -m filings.readme --check README.md`: exit 0, "README.md: the numbers block matches results/summary.json", the block rendered without a summary.
- No commit of this stage has a co-author line, and `git status` is clean but for git-ignored files.

### Commits

In order:

1. Freeze: add config/freeze.json and an empty docs/amendments.json (SPEC 14)
2. Add the log of the freeze (this entry)

## 2026-12-18: Test runs, step 1: the retrieval (PLAN M7)

The 150 test questions were searched in both settings, `single` and `shared`, with the frozen code (SPEC 15, step 5; PLAN M7, step 1): F, 0ee967a, with no amendment. Each command wrote its retrieval rows, meta and summary under `results/retrieval/` and its prompts under `data/runs/<setting>/`, and at its end the run packet (SPEC 14). No Claude run, grading or GPU step was made.

**Not run:** no network, API, GPU, ssh or SEC call. The embedding model ran on the Mac, from `models/`. The container `filings-rag-pg`, up since the freeze's checks, served both commands, and `scripts/db.sh stop` at 23:43:40Z left it exited. Each command ran as `caffeinate -i /usr/bin/time -p uv run --offline python -m filings.retrieve --setting <setting>`, with its output in `data/logs/`. The prompts, which hold the questions' text, are only in the git-ignored `data/runs/`; nothing printed or committed holds a question's text.

The numbers in brackets are those of the commit list below.

### The commands

| Setting | UTC, by its meta | `time -p`: real, user, sys | Printed |
|---|---|---|---|
| `single` | 23:10:46 to 23:10:57 | 11.32 s, 18.22 s, 1.31 s | "single: 150 questions, page recall@10 0.613, MRR@10 0.367" |
| `shared` | 23:11:03 to 23:43:07 | 1926.22 s, 101.03 s, 47.73 s | "shared: 150 questions, page recall@10 0.436, MRR@10 0.248" |

Each also printed its progress every 25 questions, and at its end "wrote data/runs/<setting>/packet.json and results/packets/<setting>.json: 150 prompts, commit 714d62689d0104838ef0a1089126a40732ee9e39". `retrieve` returns 0 right after that line, and neither log has an error. Both metas have `head` 714d626, the commit of the freeze's LOG entry, `freeze_commit` F, F's `freeze_sha256` and no amendment.

### What they wrote

- **`results/retrieval/single.jsonl` and `shared.jsonl`** [1, 2]: 150 rows each, with unique ids, in the same order. Each row has `id`, `gold_pages`, `vector`, `fulltext`, `fused` and `prompt_sha256`. In `shared`, every row has 50 vector entries, 50 full-text entries and 10 fused. In `single`, 136 rows have 50 vector entries, 134 have 50 full-text entries and 148 have 10 fused. The other two have fewer fused passages, both on 8-K documents: `financebench_id_00822` 7, with 7 vector and 4 full-text entries, and `financebench_id_01482` 6, with 6 and 6.
- **`results/retrieval/<setting>-meta.json` and `<setting>-summary.json`** [1, 2], for both settings.
- **`data/runs/single/prompts.jsonl` and `data/runs/shared/prompts.jsonl`**, git-ignored: 150 lines each.
- **The packets** [1, 2]: `results/packets/single.json` (SHA-256 `adb76b6809f5164cd685ffdaf983dacd7af9ec1221dc1689512143bc31ee8319`) and `shared.json` (`26b283e7f51394469a8f40e65411fb3310e26bcfb3d663bba83089e42ee45fae`), each the same file as `data/runs/<setting>/packet.json`. Both have `commit` 714d62689d0104838ef0a1089126a40732ee9e39, the HEAD when they were written, and `freeze_commit` F. They also share `freeze_sha256` `1efd1589…`, `amendments` `[]`, `n_prompts` 150 and the same seven `files`, `config/freeze.json` among them. They differ only in `setting` and `prompts_sha256`, the SHA-256 of their `prompts.jsonl`: `f57e35fc174eadb6a887a900839711fd8a61808edfc3f6f16860e0c6e5e86861` for `single` and `fc6bae77aa61907a6521655dc023e3bb79cd2b301bfa02b23c4b3048b0d590d1` for `shared`.

### The retrieval figures

From each summary, to three decimals: the page recall and the MRR at 10 of the fused list, and the recall at 10 of each list alone.

| Setting | Recall@10 | MRR@10 | Vector recall@10 | Full-text recall@10 | n |
|---|---|---|---|---|---|
| `single` | 0.613 | 0.367 | 0.693 | 0.417 | 150 |
| `shared` | 0.436 | 0.248 | 0.510 | 0.226 | 150 |

By document type and question type, recall@10 and MRR@10 of the fused list:

| Subset | n | `single` | `shared` |
|---|---|---|---|
| `10k` | 112 | 0.500, 0.284 | 0.360, 0.186 |
| `10q` | 15 | 0.867, 0.493 | 0.533, 0.365 |
| `8k` | 9 | 1.000, 0.775 | 0.889, 0.553 |
| `Earnings` | 14 | 1.000, 0.635 | 0.643, 0.414 |
| `domain-relevant` | 50 | 0.400, 0.232 | 0.277, 0.171 |
| `metrics-generated` | 50 | 0.610, 0.307 | 0.400, 0.173 |
| `novel-generated` | 50 | 0.830, 0.562 | 0.630, 0.398 |

### What went unexpectedly

- **`shared` took 1,926 s, against 11 s for `single`.** The Mac was under heavy load from other work then: `uptime` gave load averages of about 360 to 640 during the run (13.59 at 23:09Z, just before `single`), and `sysctl vm.swapusage` 21334.94M used of 22528.00M. Midway, `ps` showed the `retrieve` process with 2,512 KB resident, and the database's one session idle in a transaction, waiting on the client.
- **`shared`'s log has five lines of macOS's**, "python(<pid>) MallocStackLogging: can't turn off malloc stack logging because it was not enabled.", for five processes with PIDs 25092 to 25096, just before the packet's line. `single`'s log has none.

### Checks

- `filings.freeze.gate` on the repository at 1eabfd0, after the commits of the results: `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='1eabfd080245e0844b44e9a5cfd87a4bdd312967', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read, the freeze's two files among them. No question text, no 6-word run of a question or of an answer, and no whole answer.
- No commit of this step has a co-author line, and `git status` is clean but for git-ignored files.

### Commits

In order:

1. Add the retrieval and the run packet of the single setting
2. Add the retrieval and the run packet of the shared setting
3. Add the log of the retrieval (this entry)

## 2026-12-18: Second GPU session (PLAN M8)

The second GPU session (PLAN M8; SPEC 15, step 7) ran the four Nemotron runs of the test set on the host, from the committed session scripts of SPEC 16: `start.sh` did steps 1 to 4 with `single/nemotron-off`, `single/nemotron-on`, `shared/nemotron-off` and `single/nemotron-off-2`, and `stop.sh` did step 5. Both scripts exited 0. Each run wrote its 150 rows before the stop line, and each was collected [1]. T10.13 ran one of its three tests: the other two were skipped, because the host had no development prompts (What went unexpectedly, below). The tracked files at 310c0ac went to the host; the frozen paths are as at F, 0ee967a, with no amendment.

**Why this session came before M7's Claude runs:** SPEC 15 lists the Claude runs on the Mac (step 6) before the second GPU session (step 7). On 2026-12-18 this session was moved ahead of M7's step 2, the Claude runs. Other programs had the Mac under heavy load when the move was decided (a load average of about 490 on its 10 cores, the CPU 0% idle and the swap nearly full), which would distort the latencies of the Claude runs, measured on the Mac. The GPU runs time themselves on the host, and they need only the packets of M7's step 1; no result depends on the order of steps 6 and 7. During the session, at 00:04:00Z, `sysctl vm.loadavg` on the Mac gave 61.86, 175.64 and 303.94 (1, 5 and 15 minutes), and `sysctl vm.swapusage` 22415.38M used of 23552.00M.

**Not run:** no Anthropic API call, no grading, no AWS command and no SEC call. From the Mac, the network carried only `ssh` and `rsync` to the host `gpu`, with no tunnel and no port forwarding. The host is started, given step 0 and stopped from outside this repository; nothing here touched its clocks, idle timer or set-up. The timed commands ran under `flock /tmp/gpu-timing.lock`, as the scripts run them. On the Mac, the commands of this repository that ran were `filings.collect`, once for each run [1], and the checks below; the files that came back were read by programs that print no question or answer text.

**How the host steps ran:** as at the scripts check. Each script was started from `~/work/filings-rag-mcp` on the host, detached as SPEC 16 says, by one `ssh gpu` command, `cd ~/work/filings-rag-mcp || exit 1; setsid nohup bash scripts/host/start.sh 2026-12-19T01:06:36Z single/nemotron-off single/nemotron-on shared/nemotron-off single/nemotron-off-2 > data/runs/start.log 2>&1 < /dev/null & exit 0`, and the same for `stop.sh 2026-12-19T01:06:36Z` with `stop.log`. Each `ssh` returned within 2 seconds. The log was read over `ssh` about every 30 seconds until its last line, "start.sh exits N" or "stop.sh exits N", was there and the script's process was gone. The times below are the scripts' own, unless a file's own time is named.

The numbers in brackets are those of the commit list below.

### Step 0 of this session

From `data/runs/step0-20261218T2350Z.txt`:

- **Launch** 2026-12-18T23:48:36Z; **hard stop** (launch + 1 h 30 min, PLAN M8) 2026-12-19T01:18:36Z; boot 23:48:42 (the host's clock is UTC).
- **`-rgc`:** before, `2026/12/18 23:50:16.027, 2040 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `23:50:16.103, 420 MHz, 6251 MHz, 0x0000000000000001`.
- **`-rmc`:** before, `23:50:16.131, 420 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "All done."; after, `23:50:16.223`, the same values.
- **`-rac`:** before, `23:50:16.252`, and after, `23:50:16.314`, both `420 MHz, 6251 MHz, 0x0000000000000001`; exit 0, "The requested functionality has been deprecated." then "All done.".
- **uv:** not on `PATH` in a non-interactive `ssh` shell; `~/.local/bin/uv` is uv 0.13.12, and it found Python 3.13 in its own folder.
- **The host:** 9.2G free in the home folder; NVIDIA L4, driver 620.70.06, 0 of 23,034 MiB used; no GPU process.
- **`clock-q-20261218T2350Z.txt`** holds `nvidia-smi -q -d CLOCK` at 23:50:16. As at part b and the scripts check, it reads "Requested functionality has been deprecated" for the graphics and memory clocks under both "Applications Clocks" and "Default Applications Clocks".

### The session

- **Waiting for step 0:** `ssh gpu ls ~/work/filings-rag-mcp/data/runs/` about once a minute from 23:48:52Z. The first try found no host (exit 255); the second, at 23:50:10Z, no new `clock-q` file; the third, at 23:51:11Z, found `clock-q-20261218T2350Z.txt`. The stop line, 12 minutes before the hard stop, is 2026-12-19T01:06:36Z.
- **What earlier sessions left on the Mac,** moved at 23:49:19Z, before anything was copied back: `mkdir data/runs/old-20261218T2349Z`, then one `mv` each, with exit 0, of part b's `server.log`, `server.pid`, `clocks-before.csv` and `clocks-after.csv` and of the step0 and clock-q files of 2026-12-17T1909Z and 2026-12-18T0652Z, 8 files. `dev/`, `partb/`, `scripts-check/`, `single/` and `shared/` stayed where they were.
- **What earlier sessions left on the host,** moved at 23:51:47Z (PLAN, "A GPU session"): `mkdir data/runs/old-20261218T2351Z`, then one `mv` each, to the same path under that folder, each with exit 0: the scripts check's `start.log`, `stop.log`, `server.log`, `server.pid`, `clocks-before.csv` and `clocks-after.csv`, its step0 and clock-q files of 2026-12-18T0955Z, and the folder `dev/`, with the development packet and prompts and the scripts check's two runs (LOG, "Scripts check"). Left in `data/runs/`: this session's step0 and clock-q files and the two `old-…` folders, which stay on the host.
- **Copy to the host,** 23:52:04Z to 23:52:17Z: the 170 tracked files at 310c0ac, `config/freeze.json` and `docs/amendments.json` among them (`git ls-files -z | rsync -a -0 --files-from=- ./ gpu:work/filings-rag-mcp/`, without `--delete`), then `data/runs/single/packet.json`, `data/runs/single/prompts.jsonl`, `data/runs/shared/packet.json` and `data/runs/shared/prompts.jsonl` (`rsync -a -R`). By `sha256sum` on the host and `shasum -a 256` on the Mac, 13 files are the same on both: `scripts/host/start.sh` `2adf4bb512dd292b914cbdd9f66757a98ae545b70d8680ba000988979cdfe890`, `scripts/host/stop.sh` `8d8703ab795d188c5904ad5bc06827a3d600741337c5f71c0105ce060ded1dcd`, `config/freeze.json` `1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2`, `config/eval.toml` `75108261…`, `filings/__init__.py`, `filings/backoff.py`, `filings/config.py`, `filings/hostrun.py`, `pins/nemotron-nano-9b-v2-fp8.sha256` `c1712e8e…`, the two packets, `adb76b68…` (`single`) and `26b283e7…` (`shared`), and the two prompts files, `f57e35fc…` and `fc6bae77…`, the packets' `prompts_sha256`. At 23:53:56Z the host had no process of a session, no GPU process and 0 MiB used, with 9.2G free.
- **`start.sh`,** started at 23:54:13Z, PID 2851; its log runs from 23:54:15Z to 00:30:50Z:
  - **Step 1,** 23:54:15Z to 23:55:33Z (78 s): `hostrun --verify-host`, exit 0, "host checks passed: pins/nemotron-nano-9b-v2-fp8.sha256, the model files and the vLLM environment". It wrote no host record: at the end of the session the host's `data/host/host-record.json` still had the scripts check's time, 09:58:39.
  - **Step 2,** at 23:55:33Z: `hostrun --clocks data/runs/clocks-before.csv`, exit 0, "no application-clock setting".
  - **Step 3,** 23:55:33Z to 23:56:28Z: the server's PID 3054, in `server.pid`. "Application startup complete." was in `server.log` at the 12th check, at 23:56:28Z: 55 s from the start, as at the scripts check, and 7 minutes 52 seconds after the launch. vLLM loaded the compiled graph from its cache on the host again ("Directly load AOT compilation from path ~/.cache/vllm/torch_compile_cache/…"): "torch.compile took 0.32 s in total", then "init engine (profile, create kv cache, warmup model) took 10.31 s (compilation: 0.32 s)" (the scripts check: 0.33 s and 10.18 s); "Starting vLLM server on http://127.0.0.1:8000" at 23:56:23. The step's last line: "the server is up, with a maximum concurrency of 14.06x". Its start-up lines on the KV cache are the scripts check's:
    - "Available KV cache memory: 9.67 GiB"
    - "GPU KV cache size: 460,800 tokens, Maximum concurrency for 32,768 tokens per request: 14.06x"
    - "Extended KV cache to 450 blocks (9.23 GiB)."
  - **Step 4,** each run with `--stop-at 2026-12-19T01:06:36Z`:
    - `single/nemotron-off` from 23:56:28Z to 00:00:09Z, exit 0: "preflight: 150 prompts fit, the longest 5772 tokens", then "150 rows: 150 answered, 0 error, 0 not_run". Then the script's check of SPEC 13's rule, "data/runs/single/nemotron-off/rows.jsonl: 0 lines with the status error or not_run": no `nemotron-off-repeat`, and `single/nemotron-off-2` stayed in the list.
    - `single/nemotron-on` from 00:00:09Z to 00:22:57Z, exit 0: the longest prompt 5770 tokens; 150 answered, 0 error, 0 not_run.
    - `shared/nemotron-off` from 00:22:57Z to 00:26:50Z, exit 0: the longest prompt 5821 tokens; 150 answered, 0 error, 0 not_run.
    - `single/nemotron-off-2` from 00:26:50Z to 00:30:50Z, exit 0: the longest prompt 5772 tokens; 150 answered, 0 error, 0 not_run.
  - "step 4 ends: no run is left, and the server is up for stop.sh", then "start.sh exits 0", at 00:30:50Z.
  - Of the 69 reads of the log, one, at 00:13:03Z, could not connect (`ssh` exit 255, "Operation timed out"); the next, at 00:13:49Z, read it. Twice during `single/nemotron-on` the last line of `server.log` was read too: at 00:16:53, by the server's clock, it had "Running: 3 reqs, Waiting: 0 reqs", and at 00:20:23 "Running: 1 reqs, Waiting: 0 reqs".
- **`stop.sh`,** started at 00:31:24Z, once the start log's last line had been read, PID 7269; its log runs from 00:31:25Z to 00:31:30Z:
  - T10.13 from 00:31:25Z, "2111 s before the deadline", to 00:31:25Z: "1 passed, 2 skipped in 0.06s", exit 0, after "SKIPPED [2] tests/test_gpu.py:65: data/runs/dev/prompts.jsonl is missing: copy data/runs/dev/ to the host". `pytest --collect-only -m gpu tests/test_gpu.py` on the Mac lists `test_t10_13_tokenize_and_stream_forms[nemotron-off]`, `[nemotron-on]` and `test_t10_13_server_log_concurrency`, in that order, and the log's progress line is "ss.": the two tests of `/tokenize` and the streams were skipped, and the test of the server's log passed.
  - "the server, PID 3054, is stopped": "kill -TERM -- -3054: exit status 0" at 00:31:25Z, and "the server's process group 3054 has ended" at 00:31:29Z, so no `KILL`. vLLM's own shutdown force-killed its engine process (its log, 00:31:25), as at part b and the scripts check.
  - "nvidia-smi lists no compute process, at check 1: exit status 0", at 00:31:29Z.
  - `hostrun --clocks data/runs/clocks-after.csv`, exit 0, "no application-clock setting", at 00:31:30Z.
  - "step 5 ends", then "stop.sh exits 0", at 00:31:30Z.
- **The end:** at 00:33:26Z, `ps` listed no process of the session on the host, and `nvidia-smi` no compute process and 0 MiB used; 9.2G free. From 00:33:35Z to 00:33:36Z, `rsync` copied the session's 20 files to the same paths on the Mac (SPEC 16): `start.log`, `stop.log`, `server.log`, `server.pid`, both clock files, this session's step0 and clock-q files, and `rows.jsonl`, `meta.json` and `gpu.csv` of each of the four runs. Each has the SHA-256 that `sha256sum` gave for it on the host. Then `data/runs/host-done.txt`, holding 00:33:43Z, released the host. The hard stop was not reached: the session ended 44 minutes 53 seconds before it, and the runs ended 35 minutes 46 seconds before their stop line.
- **Collected** [1], from 00:33:54Z to 00:33:58Z, by `caffeinate -i uv run --offline python -m filings.collect --setting <setting> --run <run>` in the order of the runs, each with exit 0:
  - "collected single/nemotron-off: 150 rows (answered 150)"
  - "collected single/nemotron-on: 150 rows (answered 149, no_answer 1)"
  - "collected shared/nemotron-off: 150 rows (answered 150)"
  - "collected single/nemotron-off-2: 150 rows (answered 150)"

  `collect` calls the gate first (SPEC 14), and makes SPEC 16's checks before it writes: `prompts.jsonl` has the packet's `prompts_sha256`, the run's `packet_sha256` is the packet's SHA-256, and every run of the setting, those collected before it included, has one row for each question, with the same prompt SHA-256. Each collected meta adds `gpu_clocks`, `gpu_samples`, `wall_seconds` and `collected`, the last with `head` 310c0ac and `freeze_commit` F.

### The clocks

- **Before** (`2026/12/18 23:55:33.451`): `clocks.current.sm` 210 MHz and `clocks.max.sm` 2040 MHz; the four application-clock fields `[Requested functionality has been deprecated]`; `clocks_event_reasons.active` `0x0000000000000001`; `clocks_event_reasons.applications_clocks_setting` `Not Active`.
- **After** (`2026/12/19 00:31:29.985`): 270 MHz and 2040 MHz; the same four fields; `0x0000000000000001`; `Not Active`.
- Both are the scripts check's, value for value, but for the current SM clock after (270 MHz, against 315 MHz) and the times.

### The runs, beside part b's

A program read the rows and metas in `data/runs/single/` and `data/runs/shared/`, and part b's in `data/runs/dev/`, the same way as at the scripts check: the wall time by `filings.collect.wall_seconds`, TTFA and total by nearest rank (`filings.metrics.nearest_rank`), and tokens over the rows. For part b's rows it gives the figures of part b's entry. "Per question" is the wall time over the run's rows; SPEC 15's estimate, from part b's figures, is 292.0 s a run without reasoning and 806.5 s with it.

| Run | Rows | Wall | Per question | Input mean | Input max | Output mean | Output max | TTFA p50 | TTFA p90 | Total p50 | Total p90 | Total max |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| part b, `dev/nemotron-off` | 30 | 58.4 s | 1.95 s | 4,899.6 | 5,645 | 114.1 | 325 | 1.36 s | 5.85 s | 12.45 s | 21.99 s | 28.06 s |
| `single/nemotron-off` | 150 | 218.2 s | 1.45 s | 4,684.8 | 5,772 | 67.7 | 349 | 1.43 s | 2.57 s | 6.80 s | 24.76 s | 53.91 s |
| `single/nemotron-off-2` | 150 | 237.9 s | 1.59 s | 4,684.8 | 5,772 | 67.8 | 360 | 1.65 s | 3.23 s | 6.98 s | 27.98 s | 58.17 s |
| `shared/nemotron-off` | 150 | 230.2 s | 1.53 s | 4,662.8 | 5,821 | 62.2 | 347 | 1.49 s | 3.17 s | 5.38 s | 28.76 s | 66.04 s |
| part b, `dev/nemotron-on` | 30 | 161.3 s | 5.38 s | 4,897.6 | 5,643 | 554.7 | 952 | 34.29 s | 55.88 s | 36.94 s | 56.36 s | 69.03 s |
| `single/nemotron-on` | 150 | 1,366.8 s | 9.11 s | 4,682.8 | 5,770 | 872.1 | 16,384 | 36.39 s | 81.16 s | 38.79 s | 83.57 s | 852.37 s |

`single/nemotron-on`'s TTFA is over 149 rows: the row that ran to `max_tokens` has no `t_first_answer`.

- **The rows,** in each run: 150, with unique ids, in the order of `prompts.jsonl`, and each with the prompt SHA-256 that `prompts.jsonl` gives for its id; 150 `answered`, each in 1 attempt, with `reason` null and `models` `nemotron-fp8`; no `error`, no `not_run`, and no row stopped by the stop line. `finish_reason` is `stop` in every row of the three runs without reasoning, and in 149 of `single/nemotron-on`'s. The other, `financebench_id_01484`, ran to `max_tokens`, 16,384 completion tokens, with no `</think>`: `collect` made it `no_answer`, with the flag `truncated` (SPEC 10.1). It was sent 514.4 s after the run's first request and took 852.37 s, to the run's end; by `wall_seconds`, the other 149 rows took 1,036.3 s.
- **The metas:** `packet_sha256` the SHA-256 of `results/packets/<setting>.json` and of `data/runs/<setting>/packet.json`, `adb76b68…` for `single` and `26b283e7…` for `shared`; `head` 714d626, the packets' commit; `freeze_commit` F and `freeze_sha256` `1efd1589…`; no amendment; `stop_at_utc` 2026-12-19T01:06:36Z, and `command` ends with `--stop-at 2026-12-19T01:06:36Z`; `stopped_at_line` false; `vllm_version` 0.35.0, `vllm_pip_freeze_sha256` `d818f8e6…`, driver 620.70.06 and Python 3.13.18, as at the scripts check. `run_config`: temperature 0.0 and `max_tokens` 2048 for `nemotron-off` and `nemotron-off-2`, 0.6 with `top_p` 0.95 and `max_tokens` 16384 for `nemotron-on`; concurrency 8, seed 0 and `max_model_len` 32768 for all.
- **`server_lines`:** 6 in each meta, the start-up lines from "Using LBNHC KV cache layout." to "Extended KV cache to 450 blocks (9.23 GiB).", as at the scripts check.
- **`gpu.csv`:** 220 lines under the header for `single/nemotron-off`, 1,368 for `single/nemotron-on`, 232 for `shared/nemotron-off` and 240 for `single/nemotron-off-2`. In the collected `gpu_samples`, 218, 1,366, 230 and 238 busy lines and 2 idle in each; utilization 99.995% on average for `single/nemotron-off` and 100.0% for the others; power 71.8 W, 72.0 W, 71.9 W and 71.9 W on average; memory at most 20,530 MiB for `single/nemotron-off` and 20,532 MiB for the others; the event reason `0x0000000000000004` only, as in part b's two runs.
- **`server.log`:** 1,547 lines, with 600 `POST /v1/chat/completions` and 600 `POST /tokenize`, each `200 OK`, and no other request; no `Traceback` and no `ERROR`. Its 8 `WARNING` lines: one padding layer in the KV cache, FlashInfer's top-p and top-k sampling unavailable, the default Mamba SSU config, the three Triton kernels of top-p sampling compiled during inference at the start of `single/nemotron-on` (00:00:10 to 00:00:11, as at the scripts check), and two of the shutdown's force-killing of the engine process (00:31:25).
- **One server process:** `single/nemotron-off-2` against `single/nemotron-off`, the same requests at temperature 0, gave the same completion for 94 of the 150 questions and the same number of completion tokens for 99, with the same input tokens for all 150.

### Checks

- **PLAN M8:** `start.sh` exited 0 after the four runs, each with a `rows.jsonl` of 150 rows; `stop.sh` exited 0, and its log shows T10.13 run (exit 0, with 2 of its 3 tests skipped), the server stopped (its process group ended after `TERM`) and the GPU free (no compute process). Each run was collected, and `collect` found the prompt hashes identical across the setting's runs and `prompts.jsonl`.
- **The exit statuses:** step 1, `--verify-host` 0; step 2, `--clocks` 0; step 3, the server up, with none of 13, 14 and 15; step 4, the four runs 0; `start.sh` 0. Step 5: T10.13 0, `kill -TERM` 0, the `nvidia-smi` check 0, `--clocks` 0, and `stop.sh` 0. Each `collect` 0.
- `filings.freeze.gate` on the repository at 3bcbb6e, after [1]: `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='3bcbb6e4a86034099d193d9943cbb386f5411427', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- `pytest -q -p no:cacheprovider tests/test_hygiene.py`, with `TMPDIR` under `.pytest_cache/`, this entry included: 30 passed.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over the 8 files of [1], which H4 does not cover: no question text; 6-word runs of a question in 124 pairs of question and file, 6-word runs of an answer in 30, and the whole answer of `financebench_id_00563` in each of the four answer files.
- No commit of this session has a co-author line, and `git status` is clean but for git-ignored files.

### What went unexpectedly

- **T10.13 ran one of its three tests.** TESTING runs T10.13 on the host "with the server up: 2 development prompts per mode", read from `data/runs/dev/prompts.jsonl`. The move of what earlier sessions left on the host took its whole `dev/` folder, the development packet and prompts with it, into `data/runs/old-20261218T2351Z/`, and only the `single` and `shared` packets and prompts were copied to the host. So the tests of `/tokenize` and of the streams' forms were skipped; `pytest` exited 0, and so did `stop.sh`. PLAN's session step leaves "the run packets with their prompts" in place. The runs do not use the development prompts: each run's preflight read `/tokenize` for its 150 prompts, and `hostrun` read the 150 streams of each run into `answered` rows. Nothing was run again, since the server had stopped.
- **One request of `single/nemotron-on` ran to `max_tokens`.** `financebench_id_01484` took 852.37 s and set the run's wall time, 1,366.8 s, 9.11 s a question, against SPEC 15's 806.5 s and 1,036.3 s for the other 149 rows. Step 4 took 34 minutes 22 seconds, against SPEC 15's estimate of about 28 minutes (1,682.5 s); the four wall times add up to 2,053.1 s.

### What went differently from earlier sessions

- With `config/freeze.json` there, step 1 ran `hostrun --verify-host`, 78 s, in place of `sha256sum -c` and `--record-host`.
- The runs without reasoning took 1.45 to 1.59 s a question, against part b's 1.95 s, with fewer output tokens: means of 62.2 to 67.8, against 114.1.

### Left open

1. **T10.13 in full needs `data/runs/dev/prompts.jsonl` on the host,** at `stop.sh`. Nothing was changed here.
2. **`max_tokens` with reasoning on:** one row of 150, `financebench_id_01484`, reached 16,384 completion tokens with no `</think>` and is `no_answer`, with the flag `truncated`. It stays as collected.
3. **Greedy runs differ within one server process:** `nemotron-off-2` gave `nemotron-off`'s completion for 94 of the 150 questions at temperature 0, with the same input tokens for all 150. At grading, its flips against `nemotron-off` count what changes within one process (SPEC 13).

### Commits

In order:

1. Collect the four Nemotron runs of the second GPU session
2. Add the log of the second GPU session (this entry)

## 2026-12-18: Test runs on the Mac (PLAN M7)

The four Claude runs of SPEC 15's step 6 (PLAN M7, step 2) ran on the 150 test questions, one at a time, with the frozen code: F, 0ee967a, with no amendment. Each wrote its answer rows and meta under `results/answers/<setting>/` and its lines in the ledger, `results/spend.jsonl` [1]. All 600 rows are `answered`, no run was stopped by its budget, and the four spent $2.7525583. Nothing was graded. The second GPU session ran before these runs (LOG, "Second GPU session (PLAN M8)").

**Not run:** no grading, no GPU, `ssh`, AWS or SEC call, and no database. The network carried only the runs' own requests to the Anthropic API: 150 in each log, each `200 OK`. Each run ran as `caffeinate -i /usr/bin/time -p uv run --offline python -m filings.run_claude --setting <setting> --run <run> --budget-usd <L>`, with its output in `data/logs/`. The logs name only ids, statuses and amounts.

**The Mac's load.** The runs time the first answer token on the Mac (`time.monotonic`), and other programs had it under heavy load for most of 2026-12-18 (load averages of 120 to 540 on its 10 cores, with the swap nearly full, by the readings of that day). The runs started once it was quiet: at 02:09:56Z, `sysctl -n vm.loadavg` gave `{ 6.62 14.66 53.47 }`, and the last line of `memory_pressure -Q` was "System-wide memory free percentage: 29%". Both were read again just before and just after each run. While each ran, a background loop wrote `sysctl -n vm.loadavg` with the UTC time about every 30 seconds to `data/logs/load-<setting>-<run>.txt`, and it was stopped when the run ended. Before the second, third and fourth runs the 1-minute load was 8.40, 7.13 and 11.04, under 12, so no run waited.

The numbers in brackets are those of the commit list below.

### The load, by run

Load averages over 1, 5 and 15 minutes; "memory free" is the last line of `memory_pressure -Q`.

| Run | Before | Samples | Highest 1-minute sample | After |
|---|---|---|---|---|
| `single/haiku-1` | 02:10:03Z: 7.41, 14.56, 52.98; memory free 27% | 3 | 7.49, at 02:10:33Z | 02:11:06Z: 7.46, 13.26, 49.87; memory free 28% |
| `single/sonnet` | 02:11:35Z: 8.40, 12.92, 48.48; memory free 30% | 2 | 9.77, at 02:12:05Z | 02:12:31Z: 8.57, 12.28, 46.02; memory free 27% |
| `single/haiku-2` | 02:12:56Z: 7.13, 11.64, 44.81; memory free 27% | 3 | 9.88, at 02:13:56Z | 02:13:58Z: 10.04, 11.27, 42.21; memory free 27% |
| `shared/haiku` | 02:14:22Z: 11.04, 11.48, 41.57; memory free 26% | 3 | 70.65, at 02:15:22Z | 02:15:30Z: 85.84, 30.99, 46.36; memory free 30% |

Each loop's first sample is the reading just before its run.

### The commands

| Run | Ledger total at its start | `--budget-usd` | Limit | UTC, by its meta | `time -p` real | Result |
|---|---|---|---|---|---|---|
| `single/haiku-1` | 1.6380927 | 1 | 2.6380927 | 02:10:06 to 02:11:05 | 62.36 s | exit 0, 150 `answered` |
| `single/sonnet` | 1.7780233 | 8 | 9.7780233 | 02:11:39 to 02:12:31 | 55.80 s | exit 0, 150 `answered` |
| `single/haiku-2` | 4.1049353 | 1 | 5.1049353 | 02:12:58 to 02:13:58 | 62.19 s | exit 0, 150 `answered` |
| `shared/haiku` | 4.2454759 | 1 | 5.2454759 | 02:14:23 to 02:15:30 | 68.83 s | exit 0, 150 `answered` |

The ledger totals and limits, min(T0 + L, 100), are those of each run's first log line, to seven decimals. No run found an open reservation, and no log has a budget stop or a warning. `budget_stopped` is false in the four metas.

### The runs

A program read the answer rows, the metas and the ledger. TTFA and total are by nearest rank over the 150 rows (SPEC 12.4), through `filings.metrics.nearest_rank`; tokens are over the 150 rows, and output tokens include thinking. The spend is the sum of the rows' `cost_usd`, which equals the sum of the run's settle lines in the ledger.

| Run | Input mean | Input max | Output mean | Output max | TTFA p50 | TTFA p90 | TTFA max | Total p50 | Total p90 | Total max | Spend |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `single/haiku-1` | 6,229.4 | 7,292 | 619.9 | 1,650 | 1.74 s | 3.09 s | 5.57 s | 2.70 s | 4.77 s | 7.16 s | $0.1399306 |
| `single/sonnet` | 6,229.4 | 7,292 | 305.4 | 924 | 0.65 s | 1.09 s | 1.95 s | 2.29 s | 4.38 s | 6.14 s | $2.3269120 |
| `single/haiku-2` | 6,229.4 | 7,292 | 628.0 | 1,892 | 1.74 s | 3.34 s | 5.89 s | 2.81 s | 4.95 s | 8.95 s | $0.1405406 |
| `shared/haiku` | 6,265.0 | 7,701 | 682.7 | 2,234 | 1.90 s | 3.59 s | 8.21 s | 3.00 s | 5.39 s | 10.14 s | $0.1451751 |

- **The rows,** in each run: 150, with unique ids, in the order of `prompts.jsonl` and with its prompt SHA-256; 150 `answered`, each in 1 attempt, with `reason` null, `stop_reason` `end_turn` and the run's model, `claude-haiku-5-5` or `claude-sonnet-5-5`; no flag, refusal, `error`, `not_run` or cache token. The input tokens add up to 934,411 in each of the three `single` runs, and to 939,751 in `shared/haiku`.
- **The answers:** `final_answer` parses for 150 of 150 in each run, and no citation is bad. Declined: 49 in `single/haiku-1`, 45 in `single/sonnet`, 50 in `single/haiku-2` and 61 in `shared/haiku` (the development runs: 3 of 30 in each). Answers that cite no passage: 1, 5, 2 and 3.
- **The metas:** `head` a4189a3, `freeze_commit` F, `freeze_sha256` `1efd1589…` and no amendment; `budget_usd` 1.0, 8.0, 1.0 and 1.0, and `ledger_total_start` as in the table above; `run_config` with effort medium, `max_tokens` 16384, concurrency 8 and `max_attempts` 6.
- **The ledger** [1]: 1,200 more lines, 300 for each run, 150 reservations and 150 settlements, all of `filings.run_claude`, for 1,920 in all. After each run it had no open reservation, and its total (`filings.budget.ledger_total`) was $1.7780233, $4.1049353, $4.2454759 and $4.3906510. The four runs spent $2.7525583, the total's rise from $1.6380927.
- **SPEC 13:** no run has an `error` or `not_run` row, so none failed by the part of the rule that is known before grading, and `haiku-1` was not repeated.

### What went unexpectedly

- **The load rose during `shared/haiku`.** Its 1-minute load was 11.04 at its start, 19.62 at 02:14:52Z, 70.65 at 02:15:22Z and 85.84 at its end, at 02:15:30Z; it was 118.03 at 02:15:40Z and 93.35 at 02:16:55Z. The requests are started in prompt order, with at most 8 in flight, so the last rows were sent last. The last 30 rows of `shared/haiku`, 121 to 150, have a TTFA p50 of 1.80 s and a maximum of 5.15 s, against 2.11 s and 8.21 s for its first 75 rows. In `single/haiku-1`, under a 1-minute load of at most 7.49, the same figures are 1.68 s and 3.68 s, and 1.75 s and 5.57 s.

### Checks

- `filings.freeze.gate` on the repository at 7645658, after [1]: `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='7645658c8eddf713256d33e0b004e05ce0585767', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- `pytest -q -p no:cacheprovider tests/test_hygiene.py`, with `TMPDIR` under `.pytest_cache/`, this entry included: 30 passed.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read. No question text, no 6-word run of a question or of an answer, and no whole answer. Over the 9 files of [1], which H4 does not cover: no question text; 6-word runs of a question in 102 pairs of question and file, 6-word runs of an answer in 32, and the whole answer in 12, of five questions.
- No commit of this step has a co-author line, and `git status` is clean but for git-ignored files.

### Commits

In order:

1. Add the four Claude runs on the test questions and their ledger lines
2. Add the log of the Claude test runs (this entry)

## 2026-12-19: Grading (PLAN M9)

The grader (SPEC 11.1) graded the 1,199 `answered` rows of the eight test runs, with the frozen code: F, 0ee967a, with no amendment. No row is `ungraded`, and neither run of the main comparison failed (SPEC 13). The numeric checker (SPEC 11.2) gave the grader's label on all 416 rows of the 52 single-number questions. The grader repeat (SPEC 11.4) was killed just after it sent its first batch and was run again the next day: 0 of the 60 labels of the blind sample changed. The first try's 42 reservations stay open in the ledger, as SPEC 15 has it. The blind packet for the owner's labels (SPEC 11.3) is in `private/blind/`, which git ignores. The grade files and the ledger lines are in [1].

**Not run:** no answer run, no GPU, `ssh`, AWS or SEC call, and no database. The network carried only the grading commands' own requests to the Anthropic API, each `200 OK` in their logs. The commands ran from the repository root, with their output in `data/logs/`. The programs that read the results print ids, counts and amounts, and no question or answer text; `key.json` was read only to count its items.

The numbers in brackets are those of the commit list below. Times are UTC, on 2026-12-19 unless 2026-12-20 is named.

### The commands

| Command | Ran as | UTC | `time -p` real | Result |
|---|---|---|---|---|
| `filings.grade --budget-usd 9` | `caffeinate -i /usr/bin/time -p uv run --offline python -m …` | 02:23:35 to 02:50:42, by its meta | 1,641.18 s | exit 0, "graded 1199 rows, 0 of them ungraded; wrote results/grades/grader" |
| `filings.numeric` | `caffeinate -i uv run --offline python -m …` | 02:52:33 to 02:52:34, by its meta | not timed | exit 0, "wrote results/grades/numeric.jsonl: 416 rows" |
| `filings.grade --repeat --budget-usd 9`, first try | as the first | from 02:53:10, by the shell | none | killed at about 02:53 (below) |
| `filings.grade --repeat --budget-usd 9`, again | as the first, under `nohup` | 2026-12-20, 02:11:22 to 02:15:26, by its meta | 245.74 s | exit 0, "graded 60 rows, 0 of them ungraded; wrote results/grades/grader-repeat" |
| `filings.blind packet` | `uv run --offline python -m …` | 2026-12-20, 02:16:01, by the shell | not timed | exit 0, "wrote the blind packet of 60 items to private/blind" |

`nohup` was added for the second try of the repeat, so that the end of the shell that started it would not hang it up; the command itself is unchanged. The ledger total at the start of `filings.grade --budget-usd 9` was $4.3906510, and its limit, min(T0 + L, 100), $13.3906510. Before the first try of the repeat the total was $8.1455770, with no open reservation; the second try started at $10.1031710, with a limit of $19.1031710.

### The grading

Group 1, the 300 rows of `single/nemotron-off` and `single/haiku-1`, went in batches 1 to 3, which hold only those two runs; group 2, the other 899 rows, in batches 4 to 12 (SPEC 11.1, step 2). The log has "batch <id> created: N requests, attempt 1" and "batch <id> ended" for each. No grade failed, so no retry batch was made. The times are those of the batch log, `results/grades/batches.jsonl`: just after `create` returned, and just after a status read gave `ended`.

| # | Batch | Requests | Created | Ended |
|---|---|---|---|---|
| 1 | `msgbatch_015tLuk4HiLhzRL7fvSZigwD` | 100 | 02:23:40Z | 02:25:47Z |
| 2 | `msgbatch_012XbngxMN4AzYfUNXQ187Hz` | 100 | 02:25:50Z | 02:27:53Z |
| 3 | `msgbatch_01G4g3afQQTUKJnozTFaErqn` | 100 | 02:27:56Z | 02:29:58Z |
| 4 | `msgbatch_01LU65E1sxAqCeDVLw43RC8z` | 100 | 02:30:04Z | 02:32:07Z |
| 5 | `msgbatch_01Lr33AhpAjVPTDjxPgtxoGM` | 100 | 02:32:09Z | 02:34:11Z |
| 6 | `msgbatch_013TiK3CKihQmRoG4559X3tZ` | 100 | 02:34:13Z | 02:36:14Z |
| 7 | `msgbatch_01NtMXrmVs36KVq3rMGigH7v` | 100 | 02:36:16Z | 02:39:23Z |
| 8 | `msgbatch_012oPvMciWspmsrMHtdpGFZS` | 100 | 02:39:24Z | 02:41:25Z |
| 9 | `msgbatch_01NtLbAPwPU5AXYN9ramsUHP` | 100 | 02:41:26Z | 02:43:27Z |
| 10 | `msgbatch_01B5F3X8SFKdTzEDqHk8dwZw` | 100 | 02:43:29Z | 02:46:34Z |
| 11 | `msgbatch_01V4KqKLscX3TCfkpxB6K4M9` | 100 | 02:46:36Z | 02:48:39Z |
| 12 | `msgbatch_01TPS7M31oE2Z9pJUDvVp4RD` | 99 | 02:48:40Z | 02:50:41Z |

Each batch of 100 reserved $4.6598560 to $4.6853300 by the bounds of its requests, and batch 12 $4.6173820. Two such batches do not fit in the $9, and by the times each batch was created after the one before had ended (SPEC 11.1, step 3). The batches settled at $0.2894560 to $0.3299880 each. The log has 12 `POST` of a batch, 50 status reads and 12 reads of results.

**The labels,** from `results/grades/grader.jsonl`; output tokens are `usage.output_tokens`, thinking included:

| Run | Graded | correct | incorrect | declined | ungraded | Output mean | Output max |
|---|---|---|---|---|---|---|---|
| `single/nemotron-off` | 150 | 60 | 16 | 74 | 0 | 90.1 | 583 |
| `single/haiku-1` | 150 | 89 | 12 | 49 | 0 | 118.5 | 710 |
| `single/nemotron-on` | 149 | 78 | 24 | 47 | 0 | 118.0 | 619 |
| `single/haiku-2` | 150 | 87 | 13 | 50 | 0 | 120.3 | 644 |
| `single/sonnet` | 150 | 94 | 13 | 43 | 0 | 117.3 | 571 |
| `single/nemotron-off-2` | 150 | 57 | 14 | 79 | 0 | 90.0 | 644 |
| `shared/nemotron-off` | 150 | 40 | 22 | 88 | 0 | 87.1 | 640 |
| `shared/haiku` | 150 | 75 | 16 | 59 | 0 | 120.6 | 770 |
| All | 1,199 | 580 | 130 | 489 | 0 | 107.7 | 770 |

- **Attempts:** every grade came at its first attempt, with no failure: no result `errored`, `canceled` or `expired`, no `refusal` or `max_tokens` stop, no other model and no text that failed the schema. So no row is `ungraded`, and none ended at `max_tokens`. `single/nemotron-on` has 149 grades: its other row is `no_answer` (LOG, 2026-12-18, "Second GPU session (PLAN M8)"), which is not graded (SPEC 11.1).
- **Tokens:** output tokens at most 770, against `max_tokens` 4,096; input tokens a mean of 1,027.2 and at most 1,792. In all, 1,231,603 input and 129,172 output tokens. The 120 development grades had 960.5 and 1,461 input, and 99.4 and 457 output (SPEC 15).
- **`declined`:** the grader's label is `declined` exactly where the row's `declined` flag (SPEC 10.3) is set, in 1,195 of the 1,199 rows. The other 4 have the flag and another label: 2 rows of `single/sonnet`, one `correct` and one `incorrect`, and 2 of `shared/haiku`, both `correct`. So `declined` is 43 by the grader and 45 by the flag in `single/sonnet`, and 59 and 61 in `shared/haiku` (LOG, 2026-12-18, "Test runs on the Mac (PLAN M7)").
- **Spend:** $3.7549260, the sum of the rows' `usd`. The ledger total (`filings.budget.ledger_total`) rose by as much, from $4.3906510 to $8.1455770. The ledger had 2,398 more lines, 1,199 reservations and 1,199 settlements of `filings.grade`, 4,318 in all, and no open reservation after the command.
- **The meta,** `results/grades/grader-meta.json`: `budget_usd` 9.0, `ledger_total_start` 4.390650999999997 and `budget_stopped` false; `head` 42c2dec, `freeze_commit` F, `freeze_sha256` `1efd1589…` and no amendment.
- **SPEC 13:** `single/nemotron-off` and `single/haiku-1` each have 150 rows, all `answered`, with 0 `error`, 0 `not_run` and 0 `ungraded`: 0 rows against the 5 allowed. Neither failed, so neither is repeated.

### The numeric checker

Its log has "52 of 150 questions have a single-number answer", then a line for each run, such as "single/nemotron-off: 52 rows checked, 24 correct", and "wrote results/grades/numeric.jsonl: 416 rows". `numeric-meta.json` has `head` 42c2dec and `freeze_commit` F. A program read `numeric.jsonl`:

| Run | Rows | correct | incorrect | declined | unparsed | The grader's label |
|---|---|---|---|---|---|---|
| `single/nemotron-off` | 52 | 24 | 2 | 26 | 0 | 52 of 52 |
| `single/haiku-1` | 52 | 32 | 2 | 18 | 0 | 52 of 52 |
| `single/nemotron-on` | 52 | 32 | 5 | 15 | 0 | 52 of 52 |
| `single/haiku-2` | 52 | 32 | 2 | 18 | 0 | 52 of 52 |
| `single/sonnet` | 52 | 32 | 2 | 18 | 0 | 52 of 52 |
| `single/nemotron-off-2` | 52 | 22 | 2 | 28 | 0 | 52 of 52 |
| `shared/nemotron-off` | 52 | 9 | 8 | 35 | 0 | 52 of 52 |
| `shared/haiku` | 52 | 25 | 3 | 24 | 0 | 52 of 52 |
| All | 416 | 208 | 26 | 182 | 0 | 416 of 416 |

So the checker and the grader agree on every row, with no row left out and no disagreement. The agreement's interval and kappa are `filings.summary`'s (SPEC 11.2, 17); nothing here computed them.

### The grader repeat

**The first try.** It started at 02:53:10Z, by the shell. At 02:53:16Z it reserved the 42 requests of the repeat's group 1 (SPEC 11.1, step 2), 21 of `single/nemotron-off` and 21 of `single/haiku-1`, under keys `r__…#1`, for $1.9575940 by their bounds. Its log has "batch msgbatch_01BFKeBBMxVtSyFSUv7rbsCF created: 42 requests, attempt 1" and one status read, the log's last write, at 02:53:17Z. The shell that ran the command then ended, at about 02:53Z, and the command's process was killed with it, before its next status read, 60 s later: its `time -p` lines and end line were never written, nothing was added to the batch log, and no `grader-repeat` file was written. The 18 requests of group 2 were never sent.

**On the API side,** by a read-only look at the batch afterwards, not a command of this repository: it ended at 02:55:09Z with 42 succeeded and 0 errored, and at the batch price their usage costs $0.1340940, with output tokens a mean of 118.0 and at most 597. Nothing in the repository reads these results: they are not used.

**Run again** on 2026-12-20, as SPEC 15 has it for "a command run again after a crash". At its start it logged the 42 open reservations as 42 warnings, one each, with key, command, time and amount. It then reserved the 60 items of the blind sample, the 42 of group 1 under the same keys and with the same bounds as the first try, and sent them in two batches, each at attempt 1, with no retry batch:

| Batch | Requests | Group | Created | Ended | Reserved | Settled |
|---|---|---|---|---|---|---|
| `msgbatch_01UcHejwbYZzYgQzZXPvoUcg` | 42 | 1 | 2026-12-20, 02:11:23Z | 02:13:24Z | $1.9575940 | $0.1340040 |
| `msgbatch_01Q7mDgsTBhbwPyoJiAj7v9S` | 18 | 2 | 2026-12-20, 02:13:25Z | 02:15:25Z | $0.8390980 | $0.0560960 |

- **The items:** `results/grades/grader-repeat.jsonl` has 60 rows, all of the `single` setting, each in 1 attempt with no failure, and each key is in `grader.jsonl`. **0 of the 60 labels changed** against the first pass.
- **Tokens:** output tokens a mean of 115.4 and at most 568; input tokens a mean of 1,007.3 and at most 1,697. None ended at `max_tokens`.
- **Spend:** $0.1901000, the sum of the rows' `usd` and of the run's settle lines. The ledger had 120 more lines, 60 reservations and 60 settlements, 4,480 in all.
- **The meta,** `results/grades/grader-repeat-meta.json`: `budget_usd` 9.0, `ledger_total_start` 10.103171000000009 and `budget_stopped` false; `head` 42c2dec, `freeze_commit` F and no amendment. The log has 2 `POST` of a batch, 8 status reads and 2 reads of results.

**The 42 reservations that stay open.** A settle line pairs with the newest reservation of its key that is not yet settled (SPEC 15), so the second try's settlements closed its own reservations. `filings.budget.open_reservations` lists exactly the first try's 42 reserve lines of 02:53:16Z, the ledger's lines 4,319 to 4,360, line for line; they sum to $1.9575940. SPEC 15: "A reservation left unsettled, for example by a crash, stays counted, since its request may have been billed", and these requests were. The ledger total is $10.2932710 with them, the figure that `filings.summary` will read as `spend_usd`, and $8.3356770 without them. With them it is above SPEC 15's planning worst case, $8.9151888, and without them below it. Every later start of `filings.run_claude` or `filings.grade` logs the 42 as warnings, as SPEC 15 says each command does at its start; that is expected.

### The blind packet

`filings.blind packet` wrote `private/blind/packet.csv` and `private/blind/key.json`, both git-ignored. The packet has 60 items, by its log and by the count of `key.json`'s items; `packet.csv` has its header and 60 rows. 30 are discordant: D, the ids that are `correct` in exactly one of `single/nemotron-off` and `single/haiku-1` in `grader.jsonl`, has 35 ids, so m = min(15, 35) = 15 and 2m = 30 (SPEC 11.3). The other 30 are stratified. This entry names no item, and no item's run or part.

### Checks

- `filings.freeze.gate` on the repository at 12a91e0, after [1]: `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='12a91e00fe6232fdbc0d068ca5b856d7e4b6bb18', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- `git check-ignore -v private/blind/packet.csv private/blind/key.json` names both, by `.gitignore:5:private/`.
- `pytest -q -p no:cacheprovider tests/test_hygiene.py`, with `TMPDIR` under `.pytest_cache/`, this entry included: 30 passed.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- **The same check over the 7 grade files of [1]**, which H4 does not cover: 150 questions and 7 files read. No question text. 6-word runs of a question in 25 pairs of question and file, 17 in `grader.jsonl` and 8 in `grader-repeat.jsonl`; 6-word runs of an answer in 15, all in `grader.jsonl`; and the whole answer in 12, 9 in `grader.jsonl` and 3 in `grader-repeat.jsonl`. The rows' only free text is the grader's `reason`, which quotes the question and the reference answer.
- No e-mail address, home path or user name in the 8 files of [1], by `grep`.
- No commit of this step has a co-author line, and `git status` is clean but for git-ignored files.

### What went unexpectedly

- **The repeat's first try was killed,** with its batch sent (above). Its 42 reservations stay open, and count $1.9575940 in the ledger total for requests whose usage cost $0.1340940.
- **A command ran the Mac's own Python.** At 02:52:55Z one command that counted the ids of D also ran `python3 -c 'from filings import budget'`, its output thrown away: Python 3.15.3, outside uv. It imported the package, sent no request, and wrote only six `.pyc` files of Python 3.15 in `filings/__pycache__/`, which git ignores.

### Left open

1. **The 42 open reservations** stay in the ledger, which counts their $1.9575940, and every later start of `filings.run_claude` or `filings.grade` warns about them.
2. **The owner's blind labels** (SPEC 11.3, the owner's to-do 4), on `private/blind/packet.csv`, for `filings.blind score`.

### Commits

In order:

1. Add the grades of the test answers, the numeric check, the grader repeat and their ledger lines
2. Add the log of the grading (this entry)

## 2026-12-19: Results (PLAN M10)

`filings.summary` wrote `results/summary.json` from the results files, with the frozen code: F, 0ee967a, with no amendment. The verdict of the main comparison is `inferior`, and it is provisional, since the owner's blind labels do not exist yet (SPEC 13). `filings.readme` wrote README's results block, and README's text outside the block now says what is not claimed, what the grader check rests on, how 4 answers whose decline differs are counted, the effect of vLLM's top-p kernels on `single/nemotron-on`, and what the spend figure counts [1]. A program recomputed the summary's figures from the results files: 529 checks, with no mismatch. The suite with the database did not run, because Docker Desktop was not running (What went unexpectedly).

**Not run:** no API, GPU, `ssh`, AWS or SEC call, no network, and no database. Each command of this repository ran as `uv run --offline …` from the repository root, with its output in `data/logs/`; besides them, `docker info` and `docker ps` ran once each, to see whether Docker was running. The programs that read the results print ids, counts and figures, and no question or answer text; the one that read the dataset file, for the document and question types, ran as `python -I`.

The numbers in brackets are those of the commit list below. Times are UTC, on 2026-12-20.

### The commands

- `uv run --offline python -m filings.summary`, 02:25:58 to 02:26:00 by its meta: exit 0, "wrote results/summary.json: 8 runs, main comparison inferior", with no warning. The meta has `head` ee70e35, `freeze_commit` F, `freeze_sha256` `1efd1589…` and no amendment.
- `uv run --offline python -m filings.readme --write README.md`: exit 0, "README.md: wrote the numbers block from results/summary.json".
- `uv run --offline python -m filings.readme --check README.md`: exit 0, "README.md: the numbers block matches results/summary.json", once after the block was written and again after the text outside it was changed. `--check` takes the README's path, as CI runs it (SPEC 17, 22).

### The main comparison

From `main_comparison` in `results/summary.json`: `single/nemotron-off`, a, against `single/haiku-1`, b, over the 150 pairs.

- **Accuracies:** 40.0 % [32.5, 48.0], 60 of 150, against 59.3 % [51.3, 66.9], 89 of 150, with Wilson intervals.
- **The difference:** -19.333333333333332 points; the bootstrap interval [-26.666666666666668, -12.666666666666666] and the Tango interval [-26.919727699051688, -12.555360233497142]; the margin, 10 points. 3 questions are correct in a only and 32 in b only, and the exact McNemar p is 4.176981747150421e-07.
- **Imputed rows:** none, under each of the three rules, so the figures favouring Nemotron are the same, with the verdict `inferior` too.
- **Sensitivity verdicts:** "refusals count" `inferior`, "numeric checker" `inferior`.
- **The grader rule:** the numeric checker's agreement differs by 0.0 points between a and b, on 52 rows each, and its Newcombe interval, [-6.879223612386243, 6.879223612386243], includes 0, so nothing is disclosed. The blind check has no figures.
- **The verdict:** `inferior`, with `provisional` true and `from_repeat` false. Its wording, as the code writes it (SPEC 13):

  > Provisional: grader not validated on non-numeric questions. Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by more than the margin, also when every missing answer counts in Nemotron's favour. 95 % intervals of the difference: [-26.7, -12.7] points (bootstrap), [-26.9, -12.6] points (Tango); with missing answers in Nemotron's favour, [-26.7, -12.7] and [-26.9, -12.6] points.

### The runs

From `runs`, formatted by a program as README formats them, the costs to four decimals. "Declined" is `declined_rate`, from the grader's labels; tokens are means per request; the cost is per 1,000 questions.

| Run | Accuracy | Declined | Citations correct | No valid citation | Citations correct, among correct | Input mean | Output mean | Cost per 1,000, list | Batch |
|---|---|---|---|---|---|---|---|---|---|
| `single/nemotron-off` | 40.0 % [32.5, 48.0], 60 of 150 | 49.3 % | 50.0 % of 76 | 26.3 % | 46.7 % of 60 | 4,684.8 | 67.7 | $0.3252 | - |
| `single/nemotron-on` | 52.0 % [44.1, 59.8], 78 of 150 | 31.3 % | 36.3 % of 102 | 40.2 % | 41.0 % of 78 | 4,682.8 | 872.1 | $2.0370 | - |
| `single/nemotron-off-2` | 38.0 % [30.6, 46.0], 57 of 150 | 52.7 % | 50.7 % of 71 | 25.4 % | 47.4 % of 57 | 4,684.8 | 67.8 | $0.3545 | - |
| `single/haiku-1` | 59.3 % [51.3, 66.9], 89 of 150 | 32.7 % | 80.2 % of 101 | 0.0 % | 85.4 % of 89 | 6,229.4 | 619.9 | $0.9329 | $0.4664 |
| `single/haiku-2` | 58.0 % [50.0, 65.6], 87 of 150 | 33.3 % | 80.0 % of 100 | 0.0 % | 86.2 % of 87 | 6,229.4 | 628.0 | $0.9369 | $0.4685 |
| `single/sonnet` | 62.7 % [54.7, 70.0], 94 of 150 | 28.7 % | 77.1 % of 105 | 1.9 % | 80.6 % of 93 | 6,229.4 | 305.4 | $15.5127 | $7.7564 |
| `shared/nemotron-off` | 26.7 % [20.2, 34.3], 40 of 150 | 58.7 % | 32.3 % of 62 | 22.6 % | 35.0 % of 40 | 4,662.8 | 62.2 | $0.3431 | - |
| `shared/haiku` | 50.0 % [42.1, 57.9], 75 of 150 | 39.3 % | 67.4 % of 89 | 0.0 % | 74.0 % of 73 | 6,265.0 | 682.7 | $0.9678 | $0.4839 |

Every run has 150 `answered` rows but `single/nemotron-on`, which has 149 and 1 `no_answer`; no row is `refused`, `error`, `not_run` or `ungraded`, and `refused_rate` is 0 in each. The label counts are those of "Grading (PLAN M9)".

**Latency** (`latency_s`), by nearest rank over the requests that succeeded:

| Run | TTFA p50 | TTFA p90 | Total p50 | Total p90 | n |
|---|---|---|---|---|---|
| `single/nemotron-off` | 1.43 s | 2.57 s | 6.80 s | 24.76 s | 150 |
| `single/nemotron-on` | 36.39 s | 81.16 s | 38.79 s | 83.57 s | 149 |
| `single/nemotron-off-2` | 1.65 s | 3.23 s | 6.98 s | 27.98 s | 150 |
| `single/haiku-1` | 1.74 s | 3.09 s | 2.70 s | 4.77 s | 150 |
| `single/haiku-2` | 1.74 s | 3.34 s | 2.81 s | 4.95 s | 150 |
| `single/sonnet` | 0.65 s | 1.09 s | 2.29 s | 4.38 s | 150 |
| `shared/nemotron-off` | 1.49 s | 3.17 s | 5.38 s | 28.76 s | 150 |
| `shared/haiku` | 1.90 s | 3.59 s | 3.00 s | 5.39 s | 150 |

The Mac runs' medians: TTFA 1.74 s, 1.74 s, 0.65 s and 1.90 s, and total 2.70 s, 2.81 s, 2.29 s and 3.00 s, for `single/haiku-1`, `single/haiku-2`, `single/sonnet` and `shared/haiku`. The GPU runs' wall time per question, `wall_seconds` of their metas over 150, from which their cost comes: 1.4548 s for `single/nemotron-off`, 9.1120 s for `single/nemotron-on`, 1.5858 s for `single/nemotron-off-2` and 1.5347 s for `shared/nemotron-off`. `latency_where` is "on the GPU host over the loopback address, 8 requests in flight" for Nemotron and "from the Mac over the internet to the API, 8 requests in flight" for Claude.

**By document type and question type** (`by_doc_type`, `by_question_type`): correct answers and accuracy, with n in the header.

| Run | 10k (112) | 10q (15) | 8k (9) | Earnings (14) | domain-relevant (50) | metrics-generated (50) | novel-generated (50) |
|---|---|---|---|---|---|---|---|
| `single/nemotron-off` | 42, 37.5 % | 5, 33.3 % | 9, 100.0 % | 4, 28.6 % | 15, 30.0 % | 24, 48.0 % | 21, 42.0 % |
| `single/nemotron-on` | 57, 50.9 % | 6, 40.0 % | 8, 88.9 % | 7, 50.0 % | 21, 42.0 % | 31, 62.0 % | 26, 52.0 % |
| `single/nemotron-off-2` | 41, 36.6 % | 4, 26.7 % | 8, 88.9 % | 4, 28.6 % | 14, 28.0 % | 22, 44.0 % | 21, 42.0 % |
| `single/haiku-1` | 63, 56.2 % | 8, 53.3 % | 9, 100.0 % | 9, 64.3 % | 26, 52.0 % | 31, 62.0 % | 32, 64.0 % |
| `single/haiku-2` | 63, 56.2 % | 7, 46.7 % | 9, 100.0 % | 8, 57.1 % | 26, 52.0 % | 31, 62.0 % | 30, 60.0 % |
| `single/sonnet` | 66, 58.9 % | 8, 53.3 % | 9, 100.0 % | 11, 78.6 % | 30, 60.0 % | 31, 62.0 % | 33, 66.0 % |
| `shared/nemotron-off` | 26, 23.2 % | 3, 20.0 % | 6, 66.7 % | 5, 35.7 % | 15, 30.0 % | 9, 18.0 % | 16, 32.0 % |
| `shared/haiku` | 52, 46.4 % | 7, 46.7 % | 7, 77.8 % | 9, 64.3 % | 21, 42.0 % | 24, 48.0 % | 30, 60.0 % |

### The other comparisons

The thirteen entries of `other_comparisons`, in their order, in points, with the fifth the pair of SPEC 13 for `nemotron-off-2`:

| # | Setting | a − b | Subset | Difference | Bootstrap 95 % interval | Flips |
|---|---|---|---|---|---|---|
| 1 | `single` | `nemotron-on` − `haiku-1` | all | -7.3333 | [-13.3333, -1.3333] | - |
| 2 | `single` | `sonnet` − `haiku-1` | all | 3.3333 | [-1.3333, 8.0000] | - |
| 3 | `single` | `nemotron-on` − `nemotron-off` | all | 12.0000 | [5.3333, 18.6667] | - |
| 4 | `single` | `haiku-2` − `haiku-1` | all | -1.3333 | [-4.0000, 1.3333] | 4 |
| 5 | `single` | `nemotron-off-2` − `nemotron-off` | all | -2.0000 | [-6.0000, 2.0000] | 9 |
| 6 | `shared` | `nemotron-off` − `haiku` | all | -23.3333 | [-31.3333, -16.0000] | - |
| 7 | `single` | `nemotron-off` − `haiku-1` | 10k | -18.7500 | [-26.7857, -10.7143] | - |
| 8 | `single` | `nemotron-off` − `haiku-1` | 10q | -20.0000 | [-46.6667, 6.6667] | - |
| 9 | `single` | `nemotron-off` − `haiku-1` | 8k | 0.0000 | [0.0000, 0.0000] | - |
| 10 | `single` | `nemotron-off` − `haiku-1` | Earnings | -35.7143 | [-64.2857, -14.2857] | - |
| 11 | `single` | `nemotron-off` − `haiku-1` | domain-relevant | -22.0000 | [-34.0000, -10.0000] | - |
| 12 | `single` | `nemotron-off` − `haiku-1` | metrics-generated | -14.0000 | [-24.0000, -6.0000] | - |
| 13 | `single` | `nemotron-off` − `haiku-1` | novel-generated | -22.0000 | [-36.0000, -8.0000] | - |

### Retrieval, grader and spend

- **Retrieval** (`retrieval`, equal to `overall` of `results/retrieval/<setting>-summary.json`): `single`, page recall@10 0.6133 and MRR@10 0.3670; `shared`, 0.4356 and 0.2475. Page recall at 1, 3, 5 and 10: `single` fused 0.2367, 0.3767, 0.4744, 0.6133; vector 0.2622, 0.4644, 0.5511, 0.6933; full text 0.19, 0.2822, 0.3367, 0.4167. `shared` fused 0.1433, 0.2767, 0.3133, 0.4356; vector 0.1756, 0.3089, 0.3989, 0.51; full text 0.1, 0.1333, 0.1633, 0.2256. In both settings the vector list alone has a higher page recall than the fused list at each k.
- **`grader_checks`:** `numeric_agreement` 416 of 416, value 1.0, Wilson interval [0.9908502156230959, 0.9999999999999999]; `numeric_kappa` 1.0; `numeric_agreement_by_run`, 52 of 52 in each of the eight runs, [0.9312077638761376, 1.0], with 0 `unparsed` and 0 `ungraded`. `blind_agreement` is null, so the verdict is provisional and README's block has SPEC 11.3's sentence on the missing blind check. `grader_repeat_changes`: 0 changed of 60.
- **`grader`:** 1,199 grades, 0 `ungraded`, 0 `max_tokens_ungraded`; `usd` 3.754926 and `usd_per_grade` 0.0031317147623019185, at the batch price.
- **`spend_usd`:** 10.29327100000001, the ledger total (`filings.budget.ledger_total`, SPEC 15). It counts the bounds of the 42 reservations left open on 2026-12-19, $1.9575940; the settled amount, without them, is $8.3356770 (LOG, "Grading (PLAN M9)").
- **`prices`:** `claude-haiku-5-5` "$0.10 / $0.50 per million input / output tokens", `claude-sonnet-5-5` "$2.00 / $10.00 …" and `claude-opus-5-5` "$4.00 / $20.00 …", each of 2026-11-03; "Message Batches API", "50 % of the list price, for the grader", 2026-11-03; "g6.xlarge, us-east-1, on-demand", "$0.8048 per hour", 2026-12-15.

### The check of the figures

A program read the results files and recomputed with its own code, for each run: the accuracy and its Wilson interval, the seven cells by document and question type, the statuses, label counts and rates, the three citation figures (from the answer rows and `results/retrieval/<setting>.jsonl`, passage i being the i-th of the `fused` list), TTFA and total p50 and p90 by nearest rank with n, the mean tokens, and the cost per 1,000 (for Nemotron from the meta's `wall_seconds`). It also recomputed the main comparison's difference, its bootstrap interval (SPEC 13's generator and call), its Tango interval (by bisection to 1e-12), the McNemar p and the Newcombe interval of the numeric check; for each of the 13 other comparisons the difference, the bootstrap interval with a generator of its own, and the flips; the numeric agreement, its interval, kappa and the agreement by run; the repeat's changes; the grader's figures; and `spend_usd` against `ledger_total`. 529 checks, 0 mismatches.

### README

[1] changes README outside the block that `filings.readme` writes, which is left as the code wrote it:

- **The status line,** which said that the code was not written and that there were no results, now says that the code was frozen before any test question was retrieved, that every test run has been made and graded, that the verdict is provisional until a person's blind labels exist, and that the website export and the live EDGAR demo are not done.
- **A new section, "Reading the results",** after the block: the two settings, then three parts.
  - "The grader check" (SPEC 11.3, 13): the numeric checker, 416 of 416 on the 52 single-number questions and the same on both main runs; the grader repeat, 0 of 60 changed, which shows consistency, not correctness; and the blind labels, which do not exist yet, so the grader is not validated on the other questions and the verdict is provisional.
  - "What is not claimed" (SPEC 0): scope, contamination, test-set exposure, configurations, latency, GPU cost and clocks, repeats, with the flips 4 and 9, and the grader.
  - "Notes on the figures": what "Citations correct" counts; the 4 answers whose decline differs; `single/nemotron-on`'s first requests, which carry vLLM's compiling of its top-p kernels, kept in its times and given without a figure (SPEC 12.4), and its one `no_answer`; and the spend, the ledger total of $10.2932710 with the $1.9575940 of 42 open reservations, and the settled $8.3356770.
- **The 4 answers** (`single/sonnet` 2, `shared/haiku` 2) have a final-answer line that the `declined` flag of SPEC 10.3 catches, and the grader labelled 3 of them `correct` and 1 `incorrect`. SPEC 12.1 and 17 count accuracy, the label counts and `declined_rate` by the grader's labels, and SPEC 12.3 counts citation correctness over the `answered` rows whose final answer is not declined, by that flag. The code does both: `run_entry` counts `correct` from the grader's labels, and `_citation_figures` keeps the `answered` rows whose `declined` is false and takes those labelled `correct` among them for the rate among correct answers. So `single/sonnet` has 94 correct, its flagged answer graded `correct` among them, and its citation figures count 105 rows, 93 among correct; `shared/haiku` has 75, 89 and 73. None of the 4 is on one of the 52 single-number questions, and none is in a run of the main comparison.
- **Every number in the new text** is in a committed results file: `summary.json` (150, 52, 416, the 60 and 0 of the repeat, the 8 requests in flight, $0.8048, 16,384 and 2,048, the flips 4 and 9, the one `no_answer`, the 1,199 grades and $3.754926, and $10.2932710), the answer rows with `grader.jsonl` (the 4 answers, by run and label), and the ledger ($1.9575940 of 42 open reservations, and $8.3356770).

### Checks

- `filings.readme --check README.md`: exit 0, as above.
- As CI runs them: `uv run --offline ruff check`, "All checks passed!", and `uv run --offline ruff format --check`, "85 files already formatted", both exit 0.
- `pytest -q -p no:cacheprovider tests/test_hygiene.py`, with `TMPDIR` under `.pytest_cache/`, this entry included: 30 passed.
- **The suite with the database** did not run (below). The suite without it, `pytest -q -p no:cacheprovider -rs` with `TMPDIR` under `.pytest_cache/`, from 02:34:01Z to 02:36:06Z: 832 passed, 17 skipped and 3 deselected, in 124.46 s, exit 0. The skips: 16 "PostgreSQL is not reachable at 127.0.0.1:5435 (start it with scripts/db.sh start)", at `tests/conftest.py:191`, and 1 "results/summary.json exists; T17.4 holds only while it does not", at `tests/test_readme.py:80`.
- `filings.freeze.gate` on the repository at 11bd4d7, after [1]: `GateInfo(freeze_commit='0ee967ada4d1391aa79b6ca58abc2e71c88670fa', head='11bd4d70f06c8ac25fb232c84e070527b1cbfe0f', freeze_sha256='1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2', amendments=())`.
- **H4's check**, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read. No question text, no 6-word run of a question or of an answer, and no whole answer.
- **The same check over `results/summary.json`,** which H4 does not cover: 150 questions and 1 file read; no question text, no 6-word run of a question or of an answer, and no whole answer.
- No e-mail address, home path or user name in the files of [1], by `grep`: its only `@` are those of "recall@10" and "MRR@10".
- No commit of this step has a co-author line, and `git status` is clean but for git-ignored files.

### What went unexpectedly

- **Docker Desktop was not running.** `docker info` gave "Cannot connect to the Docker daemon at unix://~/.docker/run/docker.sock. Is the docker daemon running?", and `scripts/db.sh status` printed "absent". The owner starts Docker Desktop (CLAUDE.md), so it was not started here, and the suite with the database was not run; the suite without it skipped the 16 tests that need it.
- **README's status line was out of date:** it still said that the code was not written and that there were no results. It was replaced (above).

### Left open

1. **The suite with the database,** once Docker Desktop runs: `scripts/db.sh start`, the suite with `TMPDIR` under `.pytest_cache/`, then `scripts/db.sh stop`.
2. **The owner's blind labels** (SPEC 11.3, the owner's to-do 4): until they exist, the verdict is provisional.
3. **The website export and the EDGAR demo** (PLAN M12, M13), not run here.

### Commits

In order:

1. Add the results summary and write the results into README
2. Add the log of the results (this entry)

## 2026-12-20: Review (PLAN M11)

An independent review of the finished measurement, by a reviewer who wrote none of it: it fixes nothing and reports. Checked: the freeze (SPEC 14, 16); every figure of README's results block and of `results/summary.json`, recomputed from the raw results files by a program of this review, written from SPEC 11.2, 12, 13 and 17 and not from `filings/`; the lint, the suite and the planted bugs of TESTING; a reading of 48 graded answers of the `single` runs against SPEC 11.1's rubric; and the wording of README, LOG and the docs, the H rules and NOTICE. In one sentence: every figure reproduces (623 checks, 0 mismatches; the bootstrap intervals exactly), every planted bug that could be tried was caught (31 of 33; the 2 others need the database), 46 of the 48 sampled labels are agreed with, and the findings below are of wording and of license coverage, none a wrong figure or a wrong claim.

**Not run:** no API, GPU, `ssh`, AWS or SEC call, no network, and no database: Docker Desktop was not running (`docker info`, exit 1, "Cannot connect to the Docker daemon"; `scripts/db.sh status` printed "absent"), and nothing started it, nor any container. Each command of this repository ran as `uv run --offline …` from the repository root. The review's own programs and every output are under `private/review-m11/` (git-ignored, not committed). The programs read the results and the dataset file with `python -I` and print ids, counts and figures, no question or answer text; the one file that holds question and answer text, `sample.md`, written for the sample reading, stays there. Nothing under `private/blind/` was opened. No frozen path was changed, except by the planted patches, each restored and verified before the next.

Times are UTC, on 2026-12-20. This entry is the only commit of the step.

### Freeze integrity (SPEC 14, 16)

F is `0ee967ada4d1391aa79b6ca58abc2e71c88670fa`; HEAD, bbbe771, descends from it (`git merge-base --is-ancestor`, exit 0).

- `git diff 0ee967a..HEAD --stat -- filings prompts config scripts uv.lock pyproject.toml`: empty. `git status --porcelain` on the same paths: empty. `git log -- config/freeze.json`: F only.
- `docs/amendments.json`: `[]`.
- `shasum -a 256 config/freeze.json`: `1efd1589e9b8a47d4545d6a2a2833765d80466e72988037682bab948291274c2`, as every meta gives it. The ten `mac_files` hashes of `config/freeze.json` equal `shasum -a 256` of the files; the dataset's hash, `7a1c8178…`, equals the file's, and `question_list_sha256`, `9c71ec1c…`, equals the hash recomputed from the 150 ids, joined with `"\n"` and ending in `"\n"`.
- Every meta of a test-set results file (the answers' `*-meta.json` under `single/` and `shared/`, the retrieval's, the grades', and `meta` of `results/summary.json`) has `freeze_commit` F, `amendments` `[]` and `freeze_sha256` `1efd1589…`; their `head`s are 714d626 (the retrieval and the GPU runs), a4189a3 (the Claude runs), 42c2dec (the grades) and ee70e35 (the summary). The `dev` metas have `freeze_commit` null, as SPEC 16 has it.
- The run packets under `results/packets/`: their `files` hashes equal the blobs at F, at HEAD and in the working tree; their `prompts_sha256` equal `shasum -a 256` of `data/runs/single/prompts.jsonl` and `data/runs/shared/prompts.jsonl` (`f57e35fc…` and `fc6bae77…`). In both settings each of the 150 rows' `prompt_sha256` is the SHA-256 of its prompt, and the retrieval row and every answer file of the setting carry the same hash for the same id, in the same order, with no duplicate id: 0 mismatches.

### The recomputation

`private/review-m11/recompute.py` reads `results/answers/**`, `results/grades/**` (`grader.jsonl`, `grader-repeat.jsonl`, `numeric.jsonl`), `results/retrieval/**`, `results/spend.jsonl`, `results/packets/**`, `results/summary.json` and the dataset file named in `config/eval.toml`, and recomputes with code of its own: Wilson intervals with z = 1.959963984540054; percentiles by nearest rank; the paired bootstrap with `numpy.random.Generator(PCG64(20261215))`, `rng.integers(0, n, size=(100_000, n))` and the linear quantiles at 0.025 and 0.975, as SPEC 13 fixes them; the Tango interval by bisection to 1e-12; the exact McNemar test; the three imputation rules and the verdict rule; the Newcombe interval and Cohen's kappa; a numeric checker of its own from SPEC 11.2; the Claude prices of `prices` in `results/summary.json`, the Message Batches price at half of them, and $0.8048 an hour for the GPU; and the ledger pairing of SPEC 15, a settle paired with the latest unsettled reservation of its key. It writes `private/review-m11/recompute-table.md`: 623 rows of figure, project value, review value and match. A match is equality to within 1e-9 (1e-12 for a row's cost), except the main comparison's bootstrap interval, compared at tolerance 0: SPEC 13 fixes the generator, the seed, the draw and the quantile method, so the interval is reproduced exactly, not within a Monte Carlo tolerance; the 13 other bootstrap intervals, each from a fresh generator with the same seed, are exact too. **623 of 623 match, 0 mismatches.** Where a review value differs in the last floating-point digit (a Wilson bound of `single/nemotron-off-2`, 0.30623727246445903 against the summary's 0.3062372724644591; the Newcombe bounds at 1e-14) the difference is in the rounding of the last digit, far below 1e-9.

The table. The project's values are given as README or the "Results (PLAN M10)" entry print them (proportions in percent, costs to four decimals) or as `results/summary.json` stores them; the review's values are given to six decimals, or in full for the main comparison. The match column compares the unrounded values. "Citations" are citation correctness, the rate of no valid citation, and the rate among correct answers, with their denominators; "latency" is TTFA p50 / p90, total p50 / p90, and n; "cost" is per 1,000 questions at list price, the batch price in brackets.

| Figure | README or summary | Review | Match |
|---|---|---|---|
| `single/nemotron-off`: accuracy, Wilson interval; declined | 40.0 % [32.5, 48.0], 60 of 150; 49.3 % | 0.400000 [0.325043, 0.479951], 60 of 150; 0.493333 | yes |
| `single/nemotron-off`: citations | 50.0 % of 76; 26.3 %; 46.7 % of 60 | 0.500000 of 76; 0.263158; 0.466667 of 60 | yes |
| `single/nemotron-off`: latency | 1.43 / 2.57 s; 6.80 / 24.76 s; 150 | 1.425189 / 2.572476; 6.800277 / 24.764268; 150 | yes |
| `single/nemotron-off`: tokens in / out; cost | 4,684.8 / 67.7; $0.3252 | 4,684.76 / 67.693333; 0.325231 | yes |
| `single/nemotron-on`: accuracy, Wilson interval; declined | 52.0 % [44.1, 59.8], 78 of 150; 31.3 % | 0.520000 [0.440552, 0.598449], 78 of 150; 0.313333 | yes |
| `single/nemotron-on`: citations | 36.3 % of 102; 40.2 %; 41.0 % of 78 | 0.362745 of 102; 0.401961; 0.410256 of 78 | yes |
| `single/nemotron-on`: latency | 36.39 / 81.16 s; 38.79 / 83.57 s; 149 | 36.385776 / 81.164778; 38.786885 / 83.569940; 149 | yes |
| `single/nemotron-on`: tokens in / out; cost | 4,682.8 / 872.1; $2.0370 | 4,682.76 / 872.053333; 2.037039 | yes |
| `single/nemotron-off-2`: accuracy, Wilson interval; declined | 38.0 % [30.6, 46.0], 57 of 150; 52.7 % | 0.380000 [0.306237, 0.459756], 57 of 150; 0.526667 | yes |
| `single/nemotron-off-2`: citations | 50.7 % of 71; 25.4 %; 47.4 % of 57 | 0.507042 of 71; 0.253521; 0.473684 of 57 | yes |
| `single/nemotron-off-2`: latency | 1.65 / 3.23 s; 6.98 / 27.98 s; 150 | 1.645255 / 3.234849; 6.980459 / 27.979312; 150 | yes |
| `single/nemotron-off-2`: tokens in / out; cost | 4,684.8 / 67.8; $0.3545 | 4,684.76 / 67.833333; 0.354523 | yes |
| `single/haiku-1`: accuracy, Wilson interval; declined | 59.3 % [51.3, 66.9], 89 of 150; 32.7 % | 0.593333 [0.513347, 0.668659], 89 of 150; 0.326667 | yes |
| `single/haiku-1`: citations | 80.2 % of 101; 0.0 %; 85.4 % of 89 | 0.801980 of 101; 0.000000; 0.853933 of 89 | yes |
| `single/haiku-1`: latency | 1.74 / 3.09 s; 2.70 / 4.77 s; 150 | 1.738471 / 3.085835; 2.704853 / 4.773665; 150 | yes |
| `single/haiku-1`: tokens in / out; cost | 6,229.4 / 619.9; $0.9329 ($0.4664) | 6,229.406667 / 619.86; 0.932871 (0.466435) | yes |
| `single/haiku-2`: accuracy, Wilson interval; declined | 58.0 % [50.0, 65.6], 87 of 150; 33.3 % | 0.580000 [0.499985, 0.656020], 87 of 150; 0.333333 | yes |
| `single/haiku-2`: citations | 80.0 % of 100; 0.0 %; 86.2 % of 87 | 0.800000 of 100; 0.000000; 0.862069 of 87 | yes |
| `single/haiku-2`: latency | 1.74 / 3.34 s; 2.81 / 4.95 s; 150 | 1.736619 / 3.337257; 2.810049 / 4.950088; 150 | yes |
| `single/haiku-2`: tokens in / out; cost | 6,229.4 / 628.0; $0.9369 ($0.4685) | 6,229.406667 / 627.993333; 0.936937 (0.468469) | yes |
| `single/sonnet`: accuracy, Wilson interval; declined | 62.7 % [54.7, 70.0], 94 of 150; 28.7 % | 0.626667 [0.547006, 0.700002], 94 of 150; 0.286667 | yes |
| `single/sonnet`: citations | 77.1 % of 105; 1.9 %; 80.6 % of 93 | 0.771429 of 105; 0.019048; 0.806452 of 93 | yes |
| `single/sonnet`: latency | 0.65 / 1.09 s; 2.29 / 4.38 s; 150 | 0.647454 / 1.090691; 2.293746 / 4.380746; 150 | yes |
| `single/sonnet`: tokens in / out; cost | 6,229.4 / 305.4; $15.5127 ($7.7564) | 6,229.406667 / 305.393333; 15.512747 (7.756373) | yes |
| `shared/nemotron-off`: accuracy, Wilson interval; declined | 26.7 % [20.2, 34.3], 40 of 150; 58.7 % | 0.266667 [0.202372, 0.342615], 40 of 150; 0.586667 | yes |
| `shared/nemotron-off`: citations | 32.3 % of 62; 22.6 %; 35.0 % of 40 | 0.322581 of 62; 0.225806; 0.350000 of 40 | yes |
| `shared/nemotron-off`: latency | 1.49 / 3.17 s; 5.38 / 28.76 s; 150 | 1.488707 / 3.172464; 5.376175 / 28.762714; 150 | yes |
| `shared/nemotron-off`: tokens in / out; cost | 4,662.8 / 62.2; $0.3431 | 4,662.84 / 62.22; 0.343089 | yes |
| `shared/haiku`: accuracy, Wilson interval; declined | 50.0 % [42.1, 57.9], 75 of 150; 39.3 % | 0.500000 [0.420990, 0.579010], 75 of 150; 0.393333 | yes |
| `shared/haiku`: citations | 67.4 % of 89; 0.0 %; 74.0 % of 73 | 0.674157 of 89; 0.000000; 0.739726 of 73 | yes |
| `shared/haiku`: latency | 1.90 / 3.59 s; 3.00 / 5.39 s; 150 | 1.896310 / 3.588635; 3.004809 / 5.388654; 150 | yes |
| `shared/haiku`: tokens in / out; cost | 6,265.0 / 682.7; $0.9678 ($0.4839) | 6,265.006667 / 682.666667; 0.967834 (0.483917) | yes |
| Every run: statuses, label counts, `refused_rate`, `failed` | 150 `answered` but `single/nemotron-on`, 149 and 1 `no_answer`; the label counts of "Grading (PLAN M9)"; 0; 0 | the same | yes |
| Every run: `by_doc_type` and `by_question_type`, 56 cells with `ci95` | the table of "Results (PLAN M10)" | the same 56 counts, rates and intervals | yes |
| GPU runs: `wall_seconds`, the basis of the cost | 218.2216, 1366.8004, 237.8759, 230.2037 s | the last `t_end` less the first `sent` of each run's `data/runs/…/rows.jsonl`: equal | yes |
| Main: accuracies of a, `single/nemotron-off`, and b, `single/haiku-1` | 0.4 [0.3250432073625253, 0.4799508415110901]; 0.5933333333333334 [0.5133466505133206, 0.6686589038713051] | 0.4 [0.3250432073625253, 0.4799508415110901]; 0.5933333333333334 [0.5133466505133206, 0.6686589038713051] | yes |
| Main: `difference_points` | -19.333333333333332 | -19.333333333333332 | yes |
| Main: `ci95_bootstrap_points` | [-26.666666666666668, -12.666666666666666] | [-26.666666666666668, -12.666666666666666], at tolerance 0 | yes, exactly |
| Main: `ci95_tango_points` | [-26.919727699051688, -12.555360233497142] | [-26.919727699051688, -12.555360233497142] | yes |
| Main: discordant pairs, `mcnemar_p` | 3 correct in a only, 32 in b only; 4.176981747150421e-07 | 3, 32; 4.176981747150421e-07 | yes |
| Main: imputed rows, primary; favouring Nemotron; refusals count | none; none; none | none; none; none | yes |
| Main: favouring Nemotron, difference, intervals, verdict | as the primary; `inferior` | as the primary; `inferior` | yes |
| Main: sensitivity verdicts, refusals count; numeric checker | `inferior`; `inferior` | `inferior`; `inferior` | yes |
| Main: grader rule, Newcombe, n, disclosed | 0.0 points [-6.879223612386243, 6.879223612386243]; 52, 52; false | 0.0 [-6.879223612386232, 6.879223612386232]; 52, 52; false | yes |
| Main: blind agreement | null throughout | null, no labels | yes |
| Main: verdict, `provisional`, `from_repeat` | `inferior`, true, false | `inferior`, true, false | yes |
| Main: `verdict_text` | README's first paragraph | the same, rendered from SPEC 13's wording with the review's bounds | yes |
| Other 1: `single`, `nemotron-on` - `haiku-1`, all | -7.3333 [-13.3333, -1.3333] | -7.3333 [-13.3333, -1.3333], exact | yes |
| Other 2: `single`, `sonnet` - `haiku-1`, all | 3.3333 [-1.3333, 8.0000] | 3.3333 [-1.3333, 8.0000], exact | yes |
| Other 3: `single`, `nemotron-on` - `nemotron-off`, all | 12.0000 [5.3333, 18.6667] | 12.0000 [5.3333, 18.6667], exact | yes |
| Other 4: `single`, `haiku-2` - `haiku-1`, all; flips | -1.3333 [-4.0000, 1.3333]; 4 | -1.3333 [-4.0000, 1.3333], exact; 4 | yes |
| Other 5: `single`, `nemotron-off-2` - `nemotron-off`, all; flips | -2.0000 [-6.0000, 2.0000]; 9 | -2.0000 [-6.0000, 2.0000], exact; 9 | yes |
| Other 6: `shared`, `nemotron-off` - `haiku`, all | -23.3333 [-31.3333, -16.0000] | -23.3333 [-31.3333, -16.0000], exact | yes |
| Other 7: `single`, `nemotron-off` - `haiku-1`, 10k | -18.7500 [-26.7857, -10.7143] | -18.7500 [-26.7857, -10.7143], exact | yes |
| Other 8: the same, 10q | -20.0000 [-46.6667, 6.6667] | -20.0000 [-46.6667, 6.6667], exact | yes |
| Other 9: the same, 8k | 0.0000 [0.0000, 0.0000] | 0.0000 [0.0000, 0.0000], exact | yes |
| Other 10: the same, Earnings | -35.7143 [-64.2857, -14.2857] | -35.7143 [-64.2857, -14.2857], exact | yes |
| Other 11: the same, domain-relevant | -22.0000 [-34.0000, -10.0000] | -22.0000 [-34.0000, -10.0000], exact | yes |
| Other 12: the same, metrics-generated | -14.0000 [-24.0000, -6.0000] | -14.0000 [-24.0000, -6.0000], exact | yes |
| Other 13: the same, novel-generated | -22.0000 [-36.0000, -8.0000] | -22.0000 [-36.0000, -8.0000], exact | yes |
| Retrieval `single`: fused recall@1, 3, 5, 10; MRR@10 | 0.2367, 0.3767, 0.4744, 0.6133; 0.3670 | 0.236667, 0.376667, 0.474444, 0.613333; 0.366995 | yes |
| Retrieval `single`: vector recall@1, 3, 5, 10 | 0.2622, 0.4644, 0.5511, 0.6933 | 0.262222, 0.464444, 0.551111, 0.693333 | yes |
| Retrieval `single`: full-text recall@1, 3, 5, 10 | 0.19, 0.2822, 0.3367, 0.4167 | 0.190000, 0.282222, 0.336667, 0.416667 | yes |
| Retrieval `shared`: fused recall@1, 3, 5, 10; MRR@10 | 0.1433, 0.2767, 0.3133, 0.4356; 0.2475 | 0.143333, 0.276667, 0.313333, 0.435556; 0.247511 | yes |
| Retrieval `shared`: vector recall@1, 3, 5, 10 | 0.1756, 0.3089, 0.3989, 0.51 | 0.175556, 0.308889, 0.398889, 0.510000 | yes |
| Retrieval `shared`: full-text recall@1, 3, 5, 10 | 0.1, 0.1333, 0.1633, 0.2256 | 0.100000, 0.133333, 0.163333, 0.225556 | yes |
| Retrieval, both settings: recall@10, MRR@10 and n by document type and by question type | `results/retrieval/<setting>-summary.json`, 14 cells | the same 14 triples; `overall` equals `retrieval` of the summary | yes |
| Retrieval rows: `gold_pages` against the dataset's evidence | - | 0 mismatches in 300 rows | yes |
| Numeric checker: single-number questions; rows | 52; 416 | 52, the same ids; 416 | yes |
| `numeric_agreement`, Wilson interval; `numeric_kappa` | 416 of 416, 1.0, [0.9908502156230959, 0.9999999999999999]; 1.0 | 416 of 416 [0.990850, 1.000000]; 1.0 | yes |
| `numeric_agreement_by_run` | 52 of 52 in each run, [0.9312077638761376, 1.0] | 52 of 52 in each, [0.931208, 1.000000] | yes |
| The review's own checker against `numeric.jsonl` | - | the same label on 416 of 416 rows, the same candidate value on every row that has one | yes |
| `grader_repeat_changes` | 60 rows, 0 changed | 60, 0 | yes |
| `grader`: grades, `ungraded`, `max_tokens_ungraded`, `usd`, `usd_per_grade` | 1,199; 0; 0; 3.754926; 0.0031317147623019185 | 1,199; 0; 0; 3.754926 (the tokens at the batch price, and the ledger's settles of the grades' ids); 0.003132 | yes |
| Grader tokens, "Grading (PLAN M9)" | input 1,231,603, output 129,172, output max 770; every grade at attempt 1 | the same | yes |
| Grader repeat spend, "Grading (PLAN M9)" | $0.1901000 | 0.1901 | yes |
| `spend_usd` | 10.29327100000001 | 10.293271, settled plus open | yes |
| Ledger: settled amount; open reservations | $8.3356770; 42, $1.9575940 | 8.335677; 42 (lines 4319 to 4360 of 4,480, all `r__` keys of `filings.grade` at 2026-12-19T02:53:16Z, 21 of `nemotron-off` and 21 of `haiku-1`), 1.957594 | yes |
| Claude runs: the sum of `cost_usd`, against the LOG and the ledger's settles | $0.1399306, $0.1405406, $2.3269120, $0.1451751 for `haiku-1`, `haiku-2`, `sonnet`, `shared/haiku` | the same, each row's cost equal to its settle | yes |
| `prices` | the five entries, with their dates | the same values and dates | yes |
| README's results block | as `filings.readme` wrote it | the review's rendering of `results/summary.json` by SPEC 17: identical | yes |

Beyond the summary, the figures of the entries from 2026-12-18 on were checked against the copies under `data/runs/`, the results files and `data/logs/`, and all of them hold: in "Second GPU session (PLAN M8)" the token and time maxima of the four GPU runs, the one `length` stop of `single/nemotron-on` (`financebench_id_01484`, sent 514.4 s after the first request, 852.37 s, 16,384 tokens, no end of reasoning) and the wall time of the other 149, and `nemotron-off-2` against `nemotron-off` (the same completion on 94 questions, the same completion tokens on 99, the same input tokens on 150); in "Test runs on the Mac (PLAN M7)" the token and time maxima, the declined flags (49, 45, 50 and 61 for `haiku-1`, `sonnet`, `haiku-2` and `shared/haiku`), the answers without a citation (1, 5, 2 and 3, in the same order), the input-token sums, and `end_turn` on every row; in "Grading (PLAN M9)" the label tables of the eight runs, the grader's token means and maxima, the 14 batches of `data/logs/m9-grade.log` (100 × 11, 99, 42 and 18 requests; their reserved and settled amounts), the repeat's 60 rows by run and the 42 open-reservation lines of `data/logs/m9-repeat-2.log`; and in "Results (PLAN M10)" the 4 answers whose decline differs from the grader's label (`single/sonnet` 2, `shared/haiku` 2; 3 `correct`, 1 `incorrect`; none on a single-number question or in a main-comparison run), and the vector and fused recalls. The answer rows' tokens and times equal the host rows' for the GPU runs.

Two figures that the summary does not hold, computed by the review from `results/retrieval/<setting>.jsonl` with SPEC 12's definitions: MRR@10 of the vector list alone is 0.4298 in `single` and 0.3029 in `shared` (the fused list's 0.3670 and 0.2475; the full-text list's 0.2639 and 0.1359), and at k = 10 the fused list finds fewer gold pages than the vector list on 20 questions and more on 6 in `single`, and on 20 and 8 in `shared`.

### Lint and the suite

- `uv run --offline ruff check .`: "All checks passed!", exit 0. `uv run --offline ruff format --check .`: "85 files already formatted", exit 0.
- `mkdir -p .pytest_cache/tmp`, then `TMPDIR="$PWD/.pytest_cache/tmp" uv run --offline python -m pytest -q -p no:cacheprovider`, as CI runs it, from 02:45:45 to 02:47:46, output in `private/review-m11/pytest-full.txt`: **832 passed, 17 skipped, 3 deselected in 119.32 s, exit 0.** The skips: 16 "PostgreSQL is not reachable at 127.0.0.1:5435 (start it with scripts/db.sh start)", at `tests/conftest.py:191`, because Docker was down; 1 "results/summary.json exists; T17.4 holds only while it does not", at `tests/test_readme.py:80`. The 3 deselected are the `gpu` tests, by `pyproject.toml`'s `-m "not gpu"`. The counts equal those of "Results (PLAN M10)".
- `tests/test_hygiene.py` alone, the same way: 30 passed.

### Planted bugs (TESTING P)

`private/review-m11/planted-check.sh`, from 02:53:49 to 02:54:38, took the patches `tests/planted/P1.patch` to `P33.patch` one at a time: `git apply` the patch, run the tests named on its first line (`Tests: …`) with `pytest -q -p no:cacheprovider` and `TMPDIR` as above, record whether they fail, restore the files with `git checkout -- <files>`, check that `git status --short` and `git diff --stat` are empty, and run the same tests again. Log per patch in `private/review-m11/planted-logs/`, the summary in `planted-results.txt`.

- **Caught, 31 of 31 run:** P1 to P3, P5 to P14 and P16 to P33. With each patch applied its named tests fail (from "1 failed" for P1, P2, P9, P11, P13, P21, P24, P28, P32 and P33 to "6 failed, 4 passed" for P3 and "6 failed, 5 passed" for P27), and after `git checkout` they pass, with the tree clean before the next patch.
- **Skipped, 2:** P4 (`tests/test_search.py::test_t6_1_query_text`) and P15 (`test_t6_4_ties_in_chunk_order_collate_c`, `test_t7_7_equal_vectors_in_chunk_order`), whose tests need the database. `results/planted.txt`, 33 of 33 caught at M3, stands unverified for these two.
- After the last patch: `git status --short` and `git diff --stat` empty, and the frozen-path diff against F still empty.

### The sample reading

This is a reviewer's reading, not the project's blind check of SPEC 11.3: the reviewer saw the run and the grader's label and reason of each answer, the sample is not the blind sample, and nothing under `private/blind/` was opened. `private/review-m11/draw_sample.py`, with seed 20261220 (not 20261216), drew 48 graded answers of the six `single` runs from `results/grades/grader.jsonl`, 16 per grader label, spread over the runs: for each label, the runs in a shuffled order and then in turn, one answer drawn by `rng.choice` from the run's pool of that label, sorted by id, until 16. Per label and run (`nemotron-off`, `nemotron-on`, `nemotron-off-2`, `haiku-1`, `haiku-2`, `sonnet`): `correct` 2, 3, 3, 3, 2, 3; `incorrect` 3, 2, 2, 3, 3, 3; `declined` 2, 3, 2, 3, 3, 3. The 48 answers are to 40 distinct questions: the draw is by label and run, so `financebench_id_00566` and `00585` are in it three times and `00215`, `00460`, `00651` and `03531` twice. For each item `sample.md` holds the question, the analyst's answer and note from the dataset file named in `config/eval.toml`, the engine's visible answer (reasoning removed) with its `declined` flag and final-answer line, and the grader's label and reason; each was judged by SPEC 11.1's rubric.

**Agreed with: 46 of 48.** `correct` 16 of 16, `declined` 16 of 16, `incorrect` 14 of 16. The two disagreed with, both borderline:

1. Item 4, `financebench_id_00517`, `single/nemotron-off-2`, graded `incorrect`. A yes-or-no question that asks whether any item of a kind exists; the reference says yes and lists three. The answer says yes and names one of the three, with its correct figure. The grader applied rule 3's clause on leaving out a part the question asks for; by rule 4, the yes matches and the reason given contradicts nothing, so the review would label it `correct`. The rubric does not say which rule governs a yes-or-no question whose reference adds a list, so both readings are defensible.
2. Item 41, `financebench_id_00460`, `single/sonnet`, graded `incorrect`. A yes-or-no question on whether a count changed between two periods; the reference says yes and gives the two counts. The answer says yes and gives the change for three stated scopes, each true to the filing's passages, among them the reference's own two counts with the same change. The grader read them as two or more different final answers (rule 6); the review reads them as one answer with extra true details, which rule 3 allows, and would label it `correct`.

Had both been `correct`, `single/nemotron-off-2` would have 58 correct answers and `single/sonnet` 95; neither run is in the main comparison, whose figures and verdict do not change. Three observations on the agreed labels, which are properties of the rubric and the reference answers and not grader errors: three of the 16 `incorrect` items are one question, `financebench_id_00585`, answered by three engines with the filing's stated figures, whose sign convention differs from the reference's, so rule 2 (a wrong sign) decides; item 11, `financebench_id_05718`, fails rule 2's test of 1 % or rounding only because the reference is rounded more coarsely than the answer; and item 22, `financebench_id_00283`, is judged against a reference whose derivation the review finds debatable. The rubric judges against the reference, so those labels stand.

### Wording, hygiene and NOTICE

- **Numbers without a source.** Every number in README outside the generated block traces to `results/summary.json`, to the answer rows with `grader.jsonl`, or to the ledger, as "Results (PLAN M10)" lists them; the figures of the LOG entries from 2026-12-18 on trace to the results files and to the copies under `data/runs/` and `data/logs/`, as above. One figure has no committed source: the "529 checks, 0 mismatches" of "Results (PLAN M10)" is the result of a program that is not in the repository (Not checked).
- **Claims the results do not support:** none found in README, in the LOG from 2026-12-18 on, or in the docs. The sentence of SPEC 14 ("Matches under `results/`") on `haiku-1`'s answer to `dev-28` holds as dated, at M5: today the only whole reference answer in a `dev` file is in `results/answers/dev/sonnet.jsonl` (`financebench_id_00563`), since `dev/haiku-1.jsonl` was replaced by the second development pass. A note, not a finding.
- **What the results support and README omits:** findings 1, 3 and 4 below.
- **H rules.** `tests/test_hygiene.py`: 30 passed. H4, `docs/checks/committed_text.py` with the dataset file over `git ls-files` outside `results/`: 150 questions and 145 files read; no question text, no 6-word run of a question or of an answer, and no whole answer. The same check over the 49 tracked files under `results/`, which H4 leaves out by design (SPEC 14): no question's whole text; 6-word runs of question wording in 251 (question, file) pairs across 10 files (the eight test answer files, 15 to 32 each; `grader.jsonl` 17; `grader-repeat.jsonl` 8), 76 distinct questions; 6-word runs of reference answers in 77 pairs across 9 files, 27 questions; and whole reference answers of 8 characters or more in 29 pairs across 11 files, 9 questions, among the files `results/answers/dev/sonnet.jsonl`, `grader.jsonl` (9) and `grader-repeat.jsonl` (3). `git log` has no co-author line. The repository's git identity is set; it is not printed here.
- **NOTICE.** Its `results/` bullet names model answers and grader reasons, "which can quote the reference answers", and says that no committed file holds the text of a question. The check above shows the committed files that hold FinanceBench-derived material are wider than the bullet: finding 2.

### Findings

1. **Missing claim.** In both settings the vector ranking alone has a higher page recall than the fused ranking at every k: at k = 10, 0.693 against 0.613 in `single` and 0.510 against 0.436 in `shared`; its MRR@10 is 0.430 against 0.367 and 0.303 against 0.248; fusion loses gold pages on 20 questions and gains them on 6 (`single`) and 8 (`shared`). `results/summary.json` (`retrieval.recall_at`) and the "Results (PLAN M10)" entry hold it, README does not: a reader of the retrieval lines and of the accuracies should know that the passages every engine got came from a ranking that one of its own components beats on this set. Proposed fix: one sentence in README's "Notes on the figures", outside the generated block, with the figures from `results/summary.json` (no amendment needed, since no frozen path changes).
2. **License.** NOTICE's `results/` bullet does not cover every committed file that holds FinanceBench-derived material: `results/retrieval/single.jsonl` and `shared.jsonl` hold the gold pages, each question's document name and evidence page numbers, the same material as `docs/checks/evidence_pages.json`, which NOTICE names; the answer rows and the grader reasons repeat 6-word runs of question wording (251 pairs in 10 files), so "no committed file holds the text of a question" holds only of a question whole; and the whole reference answers are not only in the test answers and `grader.jsonl` but in `results/answers/dev/sonnet.jsonl` and `results/grades/grader-repeat.jsonl` too. The same nuance is in `docs/DATA.md` (the Licenses row, "No committed file holds the questions", and the paragraph "No question text in the repository", dated 2026-12-15, before any results existed) and SPEC 16 ("No question text is committed either"). Proposed fix: name `results/answers/**` (dev included), `results/grades/**` and `results/retrieval/**` in the bullet, with what each holds, and reword the sentence in NOTICE, DATA.md and SPEC 16 to say that no committed file holds a question whole, while model answers and grader reasons repeat phrases of the questions and can quote the reference answers.
3. **Missing claim (minor).** README's grader check gives 416 of 416 agreements without their composition: 182 of them are answers that both the grader and the checker call declined, so the agreement on a stated number is on 234 answers (208 correct and 26 incorrect by the checker), with kappa 1.0. From `results/grades/numeric.jsonl`. Proposed fix: add the three counts to the "numeric checker" bullet of "Reading the results".
4. **Missing claim (minor).** README's GPU-cost bullet says the GPU "may slow down for power or heat"; the run metas show that it did, throughout: every busy sample of the four test runs (`gpu_samples` of `results/answers/{single,shared}/nemotron-*-meta.json`) carries the one clock event reason `0x0000000000000004`, which SPEC 10.1 names the software power cap, at a mean draw of 71.8 to 72.0 W, with the SM clock between 765 and 1,815 MHz. SPEC 10.1 records the same for the development runs; README does not. Proposed fix: one sentence in that bullet, since the cost per 1,000 questions is the cost at those clocks.
5. **Test.** P4 and P15 could not be run and the 16 database tests were skipped, because Docker Desktop was not running; `results/planted.txt` is unverified for those two patches. Proposed fix: with Docker Desktop running, `scripts/db.sh start`, the suite as CI runs it, then P4 and P15 by TESTING P, then `scripts/db.sh stop`; already left open by "Results (PLAN M10)".

No wrong figure, no wrong claim, and no hygiene finding.

### Not checked, and why

- **Everything that needs the database:** P4, P15 and the 16 skipped tests (Docker Desktop down; not started here).
- **The "529 checks, 0 mismatches" of "Results (PLAN M10)":** that program is not in the repository, so it could not be run again; the review's own 623 checks stand in its place.
- **What happened on the GPU host:** only its copies under `data/runs/` (`rows.jsonl`, `prompts.jsonl`, the metas' `gpu_samples`) were read; the host's console and `nvidia-smi` captures (`step0-…`, `clock-q-…`, the clock files) and the vLLM server logs were not re-read, and the model, image and PDF hashes of the pins files were not recomputed against the host's files.
- **The prices:** the Claude prices of 2026-11-03 and the g6.xlarge rate of 2026-12-15 were taken as `results/summary.json` gives them; the costs are checked as arithmetic from them, not against the vendors (no network). Likewise the dataset's revision and the PDFs' commit.
- **The blind labels** (SPEC 11.3) do not exist; the sample reading above is not a substitute for them, and the verdict stays provisional.

### Checks

- `tests/test_hygiene.py` with this entry in place, `pytest -q -p no:cacheprovider` with `TMPDIR` under `.pytest_cache/`: 30 passed.
- H4's check, `committed_text.py` over `git ls-files` outside `results/`, this entry included: 150 questions and 145 files read; no question text, no 6-word run of a question or of an answer, and no whole answer.
- `git status --short` before the commit: `LOG.md` only. `git diff 0ee967a..HEAD --stat -- filings prompts config scripts uv.lock pyproject.toml`: empty.
- No e-mail address, home path or person's name in this entry; its `@` are those of "recall@10" and "MRR@10".

### Commits

1. Add the log of the review (this entry)

## 2026-12-20: Documentation after the review (PLAN M11, M14)

The documentation pass after the review: it made the changes that the review's five findings call for (LOG, "2026-12-20: Review (PLAN M11)"), finished three documentation items that earlier entries left open (the GPU session step, the owner's to-do 6 and PLAN's milestone status), and finished `docs/AGENT-WORKFLOW.md` (PLAN M14). It changed no code, no result and no frozen path: `filings/`, `prompts/`, `config/`, `scripts/`, `uv.lock` and `pyproject.toml` are as at F, 0ee967a, with no amendment, and nothing under `results/` changed. Every figure written here and in the changed documents comes from a committed file or a LOG entry, named where it is used, and the figures the review gave were read again from the committed files before they were written (below).

**Not run:** no network, API, GPU, `ssh`, AWS or SEC call, no database and no Docker command; Docker Desktop was neither checked nor started. Each command of this repository ran as `uv run --offline …` from the repository root. The programs that read the results were inline `python -I -c` programs, which wrote no file and printed ids, counts and figures, no question or answer text. Nothing was written outside the repository, and nothing under `data/` or `results/`; pytest ran with `TMPDIR` under `.pytest_cache/`, where its output also went.

The numbers in brackets are those of the commit list below. Times are UTC, on 2026-12-20; the pass began at 03:14.

### The figures read again

- **Finding 1, the vector ranking.** `results/summary.json`, `retrieval.<setting>.recall_at`: in `single`, fused 0.2367, 0.3767, 0.4744 and 0.6133 at k = 1, 3, 5 and 10, and vector 0.2622, 0.4644, 0.5511 and 0.6933; in `shared`, fused 0.1433, 0.2767, 0.3133 and 0.4356, and vector 0.1756, 0.3089, 0.3989 and 0.5100 (`overall` of `results/retrieval/<setting>-summary.json` holds the same). So the vector list's page recall is above the fused list's at every k in both settings. The summary holds no MRR of the vector list; the review computed it itself. An inline program of this pass read `results/retrieval/single.jsonl` and `shared.jsonl` and computed, by SPEC 12.2, MRR@10 and page recall@10 of each list over its first 10 chunks: in `single`, fused 0.3670 and 0.6133, vector 0.4298 and 0.6933, full text 0.2639 and 0.4167; in `shared`, fused 0.2475 and 0.4356, vector 0.3029 and 0.5100, full text 0.1359 and 0.2256; and at k = 10 the fused list finds fewer gold pages than the vector list on 20 questions and more on 6 in `single`, and on 20 and 8 in `shared`. Every figure equals the review's. README gives the MRR figures as computed from `results/retrieval/<setting>.jsonl` and names the review's entry for them.
- **Finding 3, the 416 agreements.** `results/grades/numeric.jsonl`, 416 rows, by the checker's label and the grader's: `correct` and `correct` 208, `incorrect` and `incorrect` 26, `declined` and `declined` 182, with `agree` true in all 416. As the review gave them.
- **Finding 4, the power cap.** `gpu_samples` of the four committed metas, `results/answers/single/nemotron-off-meta.json`, `nemotron-on-meta.json` and `nemotron-off-2-meta.json` and `results/answers/shared/nemotron-off-meta.json`: `clock_event_reasons` `["0x0000000000000004"]` in each, the one value among the busy samples; `power_draw_mean_w` 71.818, 72.021, 71.916 and 71.886; `clocks_sm_min_mhz` 870, 765, 810 and 810; `clocks_sm_max_mhz` 1,815, 1,530, 1,515 and 1,440; `n` 218, 1,366, 238 and 230 busy lines, with 2 idle each. So the review's "71.8 to 72.0 W" and "765 to 1,815 MHz" hold over the four runs, and README states them from the metas.
- **Finding 5, CI.** `.github/workflows/ci.yml` runs `uv run pytest -q` with a `pgvector/pgvector:pg17` service container, by the digest of SPEC 1, on `127.0.0.1:5435` (SPEC 22), so the 16 `db` tests run in CI. The planted check does not: `scripts/planted.sh` runs on the Mac, with the database up (TESTING P).

### The findings, and what changed

[1], 6e87bd0, in README, NOTICE, DATA and SPEC 16:

1. **Finding 1.** README, "Notes on the figures", a new "Retrieval" note, outside the generated block: in both settings the vector ranking alone has a higher page recall than the fused ranking at every cutoff, with the figures at 10 from `results/summary.json` and the MRR@10 figures from `results/retrieval/<setting>.jsonl`, so the passages every engine got came from a ranking that one of its own two parts beats on these questions; and the fusion (SPEC 7) was fixed before the freeze and has not been changed since (SPEC 14).
2. **Finding 2.** NOTICE's `results/` bullet became four: `results/answers/**`, the development set's included, the engines' answers, one row per question and run, which can repeat phrases of the question and quote the reference answer; `results/grades/**`, the grader's labels and reasons, which quote the question and the reference answer, with the repeat and the numeric rows; `results/retrieval/**`, each question's document name and evidence page numbers, with the chunk keys and scores; and the sentence that no committed file holds a question whole, with the review's counts and their date. DATA's paragraph "No question text in the repository" is now "FinanceBench text in the committed files": it keeps the measurement of 2026-12-15 as what was true then and adds what the results held on 2026-12-20, by file, with the counts; its Licenses row says the same in short. SPEC 16's "No question text is committed either" became "No committed file holds a question whole", with the measurement of 2026-12-15, the counts of 2026-12-20 and what the retrieval rows hold. The counts are the review's: 6-word runs of question wording in 251 question-and-file pairs across 10 files, 6-word runs of reference answers in 77 pairs across 9 files, and whole reference answers of 8 or more characters in 29 pairs across 11 files, over the 49 tracked files under `results/`.
3. **Finding 3.** README, "The numeric checker": one clause with the composition of the 416 agreements, 182 declined by both, 208 correct and 26 incorrect, from `results/grades/numeric.jsonl`.
4. **Finding 4.** README, "GPU cost": one sentence from the metas: in each of the four test runs every busy sample carries the one clock event reason `0x0000000000000004`, the software power cap (SPEC 10.1), at a mean draw of 71.8 to 72.0 W and with the SM clock between 765 and 1,815 MHz, so the cost per 1,000 questions is the cost at those clocks.
5. **Finding 5.** Nothing in README. The 16 database tests and the planted patches P4 and P15 stay unverified in the review and in this pass, which did not start Docker Desktop either; the 16 tests run in CI (SPEC 22), the planted check does not. Recorded here and in AGENT-WORKFLOW, sections 2 and 3 [3].

README's "Documents" list now describes the link to the engineering workflow, as it describes the other documents.

### The deferred items

[2], 7f9fffe, in CLAUDE.md, PLAN and SPEC 16:

6. **The GPU session step.** CLAUDE.md (section 4, "A session"), PLAN M5 ("The session") and M8, and SPEC 16 (the paragraph before the keys of `rows.jsonl`) tell the session to move what earlier sessions left in the host's `data/runs/` into `old-<UTC>/`. At M8 that move took the whole `dev/` folder, the development packet and prompts with it, so T10.13, which `stop.sh` runs and which reads `data/runs/dev/prompts.jsonl`, ran 1 of its 3 tests (LOG, "2026-12-18: Second GPU session (PLAN M8)", "What went unexpectedly"). The three places now keep `dev/packet.json` and `dev/prompts.jsonl` on the host, or copy them there again with the session's packets and prompts before `stop.sh`, whatever the session runs, and say why; the run folders under `dev/` are still moved. The scripts are frozen and unchanged: this is the session's procedure, not the scripts' behaviour.
7. **The owner's to-do 6.** PLAN's publishing decision now states what the committed files hold: the engines' answers to every test question, a row for each of the 150 in each of the eight runs, one of `single/nemotron-on` without an answer, and to the 30 development questions, under `results/answers/`; the grader's reasons, which quote the questions and the reference answers; the retrieval rows' document names and evidence page numbers; and the counts of 2026-12-20, as in finding 2. The decision stays the owner's.
8. **PLAN's milestones.** M6 to M11 are marked done, with their dates, LOG entries and commits, in M5's style: the freeze (0ee967a, 2026-12-18); the retrieval (f20645a, 1eabfd0) and the Claude runs (7645658), which ran after the second GPU session because of the Mac's load; the second GPU session (3bcbb6e), with the `no_answer` row and the partial T10.13; the grading (12a91e0), with the killed first try of the grader repeat, its second try and the 42 reservations that stay open; the results (11bd4d7); the review (0f7c858). M12 and M13 are marked not started, waiting for the owner's to-dos; M14 is marked done by this pass. The note on the GPU host says that M8's session is done and that no third session was needed.

### AGENT-WORKFLOW (PLAN M14)

[3] rewrites `docs/AGENT-WORKFLOW.md`, the one tracked file that may say how the project was produced (TESTING H1). The state line, which said "development runs done", now gives the state on 2026-12-20. The roles table's "What happened" column is filled for the test writer's M1f, the implementer's M2d, the runs (the freeze; the retrieval; the second GPU session before the Claude runs, and why; the Claude runs; the grading, with the grader repeat's crash and SPEC 15's rule for a command run again after it; the results) and the review, with a row for this pass. The rules table's "[to be recorded]" cells are filled from LOG. Section 3, "Review: what was found and fixed", gives the review's checks and figures (623 of 623, the bootstrap intervals exactly, 31 of the 31 planted bugs run caught and 2 not run, 832 passed, 17 skipped and 3 deselected, 46 of 48 labels agreed with and the two borderline cases), the five findings and what [1] and [2] did about each. Section 4, "How to reproduce any number", is the procedure: the meta, the gate, `filings.summary` and `filings.readme --check`, the review's method of recomputing from the raw files, the command table of SPEC 16, and the LOG entry of each step. It names no person; the owner is the only one referred to.

### Checks

- `uv run --offline python -m filings.readme --check README.md`: exit 0, "README.md: the numbers block matches results/summary.json", after each group of changes and with this entry in place, four times. The results block was not edited.
- `mkdir -p .pytest_cache/tmp`, then `TMPDIR="$PWD/.pytest_cache/tmp" uv run --offline python -m pytest -q -p no:cacheprovider tests/test_hygiene.py`, H4 among them, since the dataset file is on the Mac: 30 passed each of the four times, in 4.2 to 4.3 s. H1's wording patterns matched nothing in README, NOTICE, DATA, SPEC, PLAN or this file.
- `git diff 0ee967a..HEAD --stat -- filings prompts config scripts uv.lock pyproject.toml`: empty before and after each commit; `git status --porcelain` on the same paths: empty.
- No e-mail address, home path or person's name in the changed files; their `@` are those of "recall@10" and "MRR@10".
- No commit of this pass has a co-author line or any other trailer, and `git status` after the last commit is clean but for git-ignored files.

### Left open

1. **The database tests and P4, P15** (the review's finding 5): with Docker Desktop running, `scripts/db.sh start`, the suite as CI runs it, P4 and P15 by TESTING P, then `scripts/db.sh stop`.
2. **T10.13 in full** needs a GPU session with `data/runs/dev/prompts.jsonl` on the host; none is planned.
3. **The owner's to-dos** 2, 4, 5 and 6 (PLAN): the blind labels, which make the verdict final; the display name and the publishing decision, before M12; `.env`, before M13.
4. **SPEC's state line** was dated 2026-12-15 and described that date ("No code exists yet"); this entry first left it as it was. Updated on 2026-12-20, after [4], to the state on that day [5]: the specification in force as frozen at 0ee967a with no amendment, the runs, grading, results and review done (PLAN M5 to M11 and M14), the website export and the EDGAR demo waiting for the owner's to-dos 5, 6 and 2, and the verdict provisional until the blind labels (SPEC 11.3). TESTING and DATA carry no dated state line, so they are unchanged. After the change, `filings.readme --check README.md` exited 0 and `tests/test_hygiene.py` gave 30 passed, as above, and the frozen-path diff stayed empty.

### Commits

In order:

1. Name the results files that hold FinanceBench text, and add the review's three notes to README
2. Keep the development prompts on the host for T10.13, and bring PLAN's milestones and the publishing to-do up to date
3. Finish docs/AGENT-WORKFLOW.md (PLAN M14)
4. Add the log of the documentation pass (this entry)
5. Update SPEC's state line to 2026-12-20
6. Note the update of SPEC's state line in the log (this change)

## 2026-12-22: Publication (the owner's to-do 6)

The owner decided on 2026-12-22 that the work is finished and is published. Recorded in PLAN (to-do 6, done), NOTICE ("Use") and README ("Data and licenses"): the repository becomes public; the committed answers, grades and retrieval files stay as they are, under NOTICE; the passage quotations of the three traces may be published on the website with NOTICE's attribution when M12 runs (M12 still waits for to-do 5, the display name); the code is under the MIT license, in a new `LICENSE` (holder "the filings-rag-mcp authors", in the form the other repositories use) and as `license = "MIT"` in `pyproject.toml`. The history is not rewritten: before 55b7e4f it holds two bare numeric reference answers, which NOTICE's terms cover.

Order of the publication: these two commits and the 20 commits of 2026-12-18 and 2026-12-19 are pushed; when the CI run on `main` is green, the visibility is changed with `gh repo edit --visibility public` and private vulnerability reporting is turned on. The change of visibility is logged in the entry that follows.

**Not run:** no network, API, GPU, `ssh`, AWS or SEC call, no database and no Docker command; Docker Desktop is not running, so the `db` tests were skipped with their reason. Each command ran as `uv run --offline …` from the repository root, with `TMPDIR` inside `.pytest_cache/tmp`.

Ran: `uv lock --check --offline` -> `Resolved 60 packages`; `uv run --offline ruff check .` -> `All checks passed!`; `uv run --offline pytest tests/test_hygiene.py tests/test_freeze.py -q` -> `95 passed`; `uv run --offline pytest -q` -> `832 passed, 17 skipped, 3 deselected in 123.04s (0:02:03)` (the output is in `data/logs/pytest-2026-12-22-publication.txt`, git-ignored).

## 2026-12-23: Visibility changed to public

The CI run on `main` at 0831454 (run 51138059412, the 22 commits of the push of 2026-12-22, the `db` tests included through the service container) finished with success. Then `gh repo edit ChavahScript/filings-rag-mcp --visibility public --accept-visibility-change-consequences` and `gh api -X PUT repos/ChavahScript/filings-rag-mcp/private-vulnerability-reporting` (204). The repository is public since 2026-12-23 (UTC; the evening of 2026-12-22 in New York), as the entry above planned.

**Not run:** nothing else; no test, network, API, GPU or database command.
