# Specification

**State on 2026-12-20: in force, as frozen.** This specification is the one frozen at F, 0ee967a, on 2026-12-18 (section 14), with no amendment: `docs/amendments.json` is empty. With it, the 150 test questions were retrieved and answered, the answers graded, the results written and reviewed (PLAN M5 to M11 and M14; [LOG](../LOG.md)). The verdict of section 13 is `inferior`, provisional until the owner's blind labels exist (section 11.3). Not done: the website export of section 18 and the EDGAR demo of section 19, which wait for the owner's to-dos 5, 6 and 2 (PLAN). Changes to this document's text since the freeze are recorded in LOG; a change to a frozen path would need an amendment (section 14).

Conventions:

- Section numbers never change. A later change is an amendment, appended to its section with its date and the reason. Section 18, the website export, is the exception: the export changes no result, so that section is changed in place without an amendment, and LOG gives the date and the reason (section 14).
- `[X]` is a number not measured yet, or a planning assumption until it is measured. `CHECK:` is a fact to confirm on the machine before the freeze (section 14). The exception is the EDGAR demo (section 19): it is not evaluated, its requests need the owner's `SEC_USER_AGENT`, and its CHECK is settled when it runs (PLAN M13).
- Pages are physical pages counted from 1: the first page of a file is page 1.
- "Chunk order" (section 4) breaks every tie in this document.

## 0. What this project measures

The question: **can an open 9B model on one cloud GPU costing $0.8048 an hour replace a paid API for answering questions about SEC filings with citations, and where does it fall short?**

The test set is FinanceBench's open sample: 150 questions about 84 filings and earnings releases of 32 US companies. Each question comes with an analyst's answer and the pages that hold the evidence (section 1).

The pipeline:

1. Each page is split into chunks.
2. Each chunk gets a local embedding and a PostgreSQL full-text entry.
3. The two rankings are fused by reciprocal rank (sections 3 to 7).
4. The top 10 passages go to every engine as the same bytes (section 9).
5. A grader model labels each answer, and the grader is checked two ways (section 11).

The same search is served to MCP clients over stdio (section 8).

Runs:

| Run | Engine | Settings | Where |
|---|---|---|---|
| `nemotron-off` | NVIDIA Nemotron Nano 9B v2, FP8, served by vLLM | reasoning off, greedy | one NVIDIA L4 (g6.xlarge), 8 requests in flight |
| `nemotron-on` | the same server | reasoning on, temperature 0.6, top_p 0.95 | the same |
| `haiku-1`, `haiku-2` | Claude Haiku 5.5 (`claude-haiku-5-5`) | adaptive thinking, effort `medium`; two identical runs, to count answers that change | Anthropic API, 8 requests in flight |
| `sonnet` | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | adaptive thinking, effort `medium` | Anthropic API, 8 requests in flight |
| `nemotron-off-2` | as `nemotron-off` | a repeat, optional (section 15) | as `nemotron-off` |

Retrieval settings:

- **`single`** (single store, main). The search sees only the question's own document. All runs use it.
- **`shared`** (shared store, secondary). One store of all 84 documents. Only `nemotron-off` and Haiku (`shared/haiku`) run on it.

Headline (section 13):

- `single/nemotron-off` against `single/haiku-1` on accuracy, paired by question, with a non-inferiority margin of 10 points.
- The cost per 1,000 questions of each.

**Primary results** come from the code and settings frozen in section 14 before any test question is retrieved. A run made again after a later amendment is reported next to them as a sensitivity result, never in their place.

Also reported:

- accuracy with 95 % intervals: overall, by document type, by question type, and for the 10-K subset (112 questions) on its own;
- citation correctness;
- page recall@k and MRR of the retrieval;
- latency and tokens.

What is not claimed:

- **Scope.** The results hold for these 150 questions. FinanceBench's full set is not public.
- **Contamination.** FinanceBench (November 2023) and the filings are public, so any model may have seen them in training. Every engine gets the passages, and an answer from memory still has to match the analyst's answer. Even so, contamination cannot be ruled out, and it may differ between engines. The development set (section 21) is new.
- **Test-set exposure.** The question profile (DATA), the scale phrases and the numeric checker (section 11.2), and the choice of the 52 single-number questions were written with the 150 test questions and their reference answers in view: their wording, units and number formats. The data checks in `docs/checks/` read them. No retrieval, engine or grader run has used a test question: none has run at all, and the gate of section 14 refuses one before the freeze. The prompts, the search settings and the engines' settings are set on the development set (section 21) only.
- **GPU cost.** It assumes the GPU is busy the whole time (section 12.6).
- **Latency.** The two are not measured head-to-head. Nemotron's latency is taken on the GPU host over the loopback address, with 8 requests in flight (section 10.1). Claude's is taken on the Mac, over the internet to the API, also with 8 in flight. Each figure describes its own setup, not which engine answers faster.
- **GPU clocks.** The L4 runs at stock clocks: every clock lock is reset before each GPU session, and nothing locks or changes the clocks during it, so the GPU boosts, and it may slow down for power or heat. The clocks and clock event reasons sampled during the runs are in the run meta (section 10.1). Nemotron's latency and cost per question rest on that.
- **Repeats.** There is one run per configuration, except Haiku (two) and the optional Nemotron repeat. vLLM at temperature 0 is not guaranteed to give the same output under batching, and a run's answers are those of one server process: the same request can be answered differently in another. At the scripts check (PLAN M5), with the prompts and input tokens of the first GPU session, `nemotron-off`, at temperature 0, gave the same completion, word for word, for 12 of the 30 development questions, and the same final answer (section 10.3) for 23; `nemotron-on`, which samples at temperature 0.6, did so for 1 and 12 (LOG, 2026-12-18, "Scripts check" and "The eleventh fix pass"). The optional repeat, `nemotron-off-2`, runs in the same server process as `nemotron-off` (section 15, step 7), and its flips against `nemotron-off` are reported as `haiku-2`'s against `haiku-1` are (section 13).
- **Configurations, not models.** The verdict compares two configurations: Claude Haiku 5.5 with adaptive thinking at effort `medium` and up to 16,384 output tokens, and Nemotron with reasoning off and up to 2,048. A Haiku run with thinking turned off, which the API accepts at this effort, would be a closer match; it is not run, to stay within the budget.
- **The grader.** The labels come from a model. It is checked against the numeric checker on the 52 single-number questions, and against a person's blind labels only if they are made; without them the verdict is provisional (section 13).

Out of scope: fine-tuning, rerankers, query rewriting, more than one search per question, and any tuning on the 150 questions.

## 1. Sources and pins

| Item | Pin | License | Local path |
|---|---|---|---|
| FinanceBench questions | Hugging Face dataset `PatronusAI/financebench`, revision `e04404e3a97f69f79c14d42f24981a1c9c3bcd18`, file `financebench_merged.jsonl`, 958,087 bytes, SHA-256 `7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b` | CC BY-NC 4.0 | `data/financebench/financebench_merged.jsonl` |
| FinanceBench PDFs | GitHub `patronus-ai/financebench`, commit `cc39aeb4afdf33909ee1412188bf89035950c2eb`, folder `pdfs/`. Only the 84 files the questions name (165,527,662 bytes); SHA-256 of each in `pins/financebench.sha256` | none stated (no license file); used locally, never committed or redistributed | `data/financebench/pdfs/` |
| Development PDFs | the same commit, 6 other files (section 21) | the same | `data/dev/pdfs/` |
| Embedding model | Hugging Face `BAAI/bge-base-en-v1.5`, revision `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a`; `onnx/model.onnx` 435,811,539 bytes, SHA-256 `9bc579acdba21c253c62a9bf866891355a63ffa3442b52c8a37d75b2ccb91848` | MIT | `models/bge-base-en-v1.5/` |
| Nemotron | Hugging Face `nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8`, revision `8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0`, 37 files, 10,302,627,942 bytes; SHA-256 of 16 of them in `pins/nemotron-nano-9b-v2-fp8.sha256` | NVIDIA Open Model License | GPU host `~/work/models/nemotron-nano-9b-v2-fp8` |
| vLLM | 0.35.0, in its own environment on the GPU host | Apache-2.0 | GPU host `~/work/llm-envs/vllm-0.35.0` |
| Claude | `claude-haiku-5-5`, `claude-sonnet-5-5`, `claude-opus-5-5` (grader) through the Messages API; Python SDK `anthropic` 2.21.0, which sends API version `2026-10-21` | Anthropic's commercial terms | none |
| PostgreSQL with pgvector | Docker image `pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061`: the multi-arch index digest that `docker pull` printed on the Mac on 2026-12-15, which `RepoDigests` holds, so that one pin serves arm64 Macs and amd64 CI. The image was created 2026-12-08T10:08:51Z and holds PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) and the pgvector extension 1.0.0 (`vector--1.0.0.sql`). `scripts/db.sh` and CI use it by this digest | PostgreSQL License | container `filings-rag-pg` |

The **question list** is the 150 `financebench_id` values in file order, joined with `"\n"`, plus a final `"\n"`. Its SHA-256 is `9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693`.

**Row format.** Each line of the question file is one JSON object with the 15 fields below; the names and types are those of the pinned file, read on 2026-12-15 (LOG). The loaders (section 23.1) read only the fields marked, and ignore the others. A row that lacks a field they read, gives it another type, or has a `question_type` or `doc_type` outside the values listed makes them raise `ValueError`, naming the row's `financebench_id` and the field.

| Field | Type | Read by |
|---|---|---|
| `financebench_id` | string | `load_questions` (`Question.id`) |
| `company` | string | `load_questions`, `load_documents` |
| `doc_name` | string | `load_questions` (`Question.doc_id`), `load_documents` |
| `question_type` | string: `metrics-generated`, `domain-relevant` or `novel-generated` | `load_questions` |
| `question_reasoning` | string or null | not read |
| `domain_question_num` | string or null | not read |
| `question` | string | `load_questions` |
| `answer` | string | `load_questions` |
| `justification` | string or null | `load_questions`, which turns null into `""` |
| `dataset_subset_label` | string | not read |
| `evidence` | list of 1 to 3 objects (below) | `load_questions` |
| `gics_sector` | string | not read |
| `doc_type` | string: `10k`, `10q`, `8k` or `Earnings` | `load_questions`, `load_documents` |
| `doc_period` | integer | not read |
| `doc_link` | string (a URL) | `load_documents` |

Each item of `evidence`:

| Field | Type | Read by |
|---|---|---|
| `evidence_text` | string | the `data` test T3.6 only |
| `doc_name` | string | `load_questions` (`gold_pages`) |
| `evidence_page_num` | integer, counted from 0 | `load_questions` (`gold_pages`, after adding 1) |
| `evidence_text_full_page` | string | not read |

A synthetic row, made up for this document (the file holds it on one line):

```json
{"financebench_id": "financebench_id_99901", "company": "Acme", "doc_name": "ACME_2022_10K",
 "question_type": "metrics-generated", "question_reasoning": null, "domain_question_num": null,
 "question": "How many widgets did Acme ship in FY2022?", "answer": "1,200", "justification": null,
 "dataset_subset_label": "sample",
 "evidence": [{"evidence_text": "Acme shipped 1,200 widgets.", "doc_name": "ACME_2022_10K",
               "evidence_page_num": 4, "evidence_text_full_page": "Acme shipped 1,200 widgets. Prices rose."}],
 "gics_sector": "Industrials", "doc_type": "10k", "doc_period": 2022,
 "doc_link": "https://example.com/acme-2022-10k.pdf"}
```

`load_questions` makes it `Question(id="financebench_id_99901", question="How many widgets did Acme ship in FY2022?", answer="1,200", justification="", doc_id="ACME_2022_10K", doc_type="10k", question_type="metrics-generated", company="Acme", gold_pages=(("ACME_2022_10K", 5),), answer_kind=None)`.

Prices:

| Item | Price | Date and source |
|---|---|---|
| `claude-haiku-5-5` | per million tokens: input $0.10, output $0.50, cache read $0.01, 5-minute cache write $0.125, 1-hour cache write $0.20, for a prompt of up to 100,000 tokens; above that $0.50, $2.50, $0.05, $0.625 and $1.00. A prompt's tokens are its input, cache-read and cache-write tokens together | Anthropic's price list as cached on 2026-11-03 in the Claude API reference used here (model table; the cache multipliers 0.1 ×, 1.25 × and 2 × of the input price from its Haiku 5.5 notes) |
| `claude-sonnet-5-5` | input $2, output $10, cache read $0.10 (0.05 ×), 5-minute cache write $2.50, 1-hour cache write $4 | the same reference (model table and Sonnet 5.5 notes) |
| `claude-opus-5-5` | input $4, output $20, cache read $0.20 (0.05 ×), 5-minute cache write $5, 1-hour cache write $8 | the same reference (model table and Opus 5.5 notes) |
| Message Batches API | 50 % of every price above | the same reference |
| g6.xlarge (1 × L4 24 GB, 4 vCPUs, 16 GB), us-east-1, Linux, on-demand | $0.8048 per hour | AWS's public on-demand price list for EC2, US East (N. Virginia), Linux, the file behind the EC2 on-demand price page: publication date 2026-12-14T21:59:58Z, read on 2026-12-15; entry `g6.xlarge`, rate code `TPKUC6XYSUQ3VFK2.JRTCKXETXF.6YS6EN2CT7`, price 0.8048000000 USD per hour (LOG, 2026-12-15) |

No cache tokens are expected: no request sets `cache_control` (section 10.2). A response that reports some is flagged and priced by this table.

The freeze (section 14) records these prices with their dates. Prices change, and results state the date.

## 2. Machines, services and ports

**The Mac** (Apple M5, 10 cores, 16 GB, shared with other work; `sysctl -n machdep.cpu.brand_string hw.ncpu hw.memsize` printed `Apple M5`, `10` and `17179869184` on 2026-12-15) does:

- parsing, chunking and embeddings;
- PostgreSQL and retrieval;
- the MCP server;
- the Claude runs, grading and statistics.

Heavy steps use at most 4 threads. One heavy step runs at a time.

**PostgreSQL 17.12 with pgvector 1.0.0** (the image of section 1) runs in this project's own Docker container, `filings-rag-pg`:

- volume `filings-rag-pgdata`, with the image of section 1;
- published only on `127.0.0.1:5435` (container port 5432);
- database `filings`, user `filings`.

Authentication is `trust`. The database holds only public filings and listens only on the loopback address, so there is no secret to keep. The default DSN is `host=127.0.0.1 port=5435 dbname=filings user=filings`, and the environment variable `FILINGS_DSN` overrides it. Nothing else on the Mac is used or changed: no other port (5432 included), container, image or volume.

**DSN guard.** Before any connection, `filings.db.check_dsn` parses the DSN with `psycopg.conninfo.conninfo_to_dict` and makes these checks, in this order. The first that fails raises `ValueError`, with a message that starts with the field's name and `": "` and then says what is wrong:

1. `host` is exactly `127.0.0.1` or `localhost`: one host, not a list and not a socket path;
2. `port` is exactly `5435`;
3. `hostaddr` is set neither in the DSN nor in the environment (`PGHOSTADDR`);
4. `service` is set neither in the DSN nor in the environment (`PGSERVICE`).

A key of the DSN or a variable of the environment counts as set when it is present, even with the empty string as its value: `PGHOSTADDR=` in the environment fails check 3, and `PGSERVICE=` fails check 4.

libpq would use `hostaddr` or `service` to pick the server. A DSN with several faults is refused for the first: `service=filings`, which has no host, is refused for `host`.

`scripts/db.sh` holds the exact commands. It is executable and runs as `scripts/db.sh <argument>` from the repository root, and it calls `docker` by that name, as `PATH` finds it. It takes one argument, `start`, `status` or `stop`; with none or another, it writes its usage to stderr, a line that begins `usage: scripts/db.sh`, writes nothing to stdout, and exits with status 2 before any docker command. Whether the container exists is told by the inspect command, `docker inspect --format '{{.State.Status}}' filings-rag-pg`: it exists when that command exits with status 0, and is absent when it fails.

- `status` runs the inspect command and prints only the state that it prints (`running`, `exited`, …), as one line, or the line `absent` when it fails, and exits with status 0. The inspect command's stderr is hidden;
- `start` runs the inspect command, with its stdout and stderr hidden, then `docker start filings-rag-pg` if the container exists, and otherwise the create command below, which creates and starts it, and nothing else. That second command prints as docker prints: its stdout and stderr are the script's;
- `stop` runs `docker stop filings-rag-pg`, which stops the container and keeps it and its volume; it too prints as docker prints.

A failing inspect command means only that the container is absent. Any other docker command that fails ends the script, which exits with that command's status; when none fails, it exits with status 0. No argument removes the container or the volume (T2.3, T2.5).

The create command:

```sh
docker run -d --name filings-rag-pg \
  -e POSTGRES_DB=filings -e POSTGRES_USER=filings -e POSTGRES_HOST_AUTH_METHOD=trust \
  -p 127.0.0.1:5435:5432 -v filings-rag-pgdata:/var/lib/postgresql/data \
  pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061
```

**The GPU host** is one g6.xlarge in us-east-1:

- It is reached only as `ssh gpu`. It is started and stopped outside this repository; nothing here starts, stops or configures it.
- The working folder is `~/work/filings-rag-mcp`, a copy made with rsync. The Mac repository is the source of truth.
- vLLM listens only on the host's `127.0.0.1:8000`, and its client runs on the host (section 10.1). No port is forwarded and there is no tunnel.
- Timed runs hold `flock /tmp/gpu-timing.lock`.

## 3. Parsing and text

### 3.1 Parser

The parser is pypdfium2 5.15.2 (PDFium).

- For a file of N pages, page n (1 ≤ n ≤ N) is `pdf[n - 1]`. Its raw text is `page.get_textpage().get_text_bounded()`.
- 39 of the 84 files are encrypted with an empty user password; they open without a password.
- A file that does not open, or a page whose text call raises, is an error: `parse_pdf` raises `RuntimeError`, naming the file and, for a page, its number, raised `from` the original exception. There is no fallback parser and no skipped page.

FinanceBench's `evidence_page_num` is 0-based, so **gold page = `evidence_page_num` + 1**. The check behind this is in [DATA.md](DATA.md#page-numbering).

The 1 is added once, by `filings.questions.load_questions`, when it reads the FinanceBench file into `Question.gold_pages`. The development set stores pages counted from 1 (section 21), and `load_dev_questions` keeps them as they are. Everything after the loaders uses `Question.gold_pages`, which is always 1-based.

### 3.2 Clean page text

`clean_page_text(raw)` applies these steps in order:

1. `"\r\n"` becomes `"\n"`; then each remaining `"\r"`, U+2028 and U+2029 becomes `"\n"`.
2. U+0002 becomes `"-"`. PDFium marks some hyphens this way: 2,277 times in the 84 files, always after a letter, as in "forward\x02looking" (DATA.md).
3. A tab, and every character of Unicode category Zs (U+00A0, U+202F, …), becomes `" "`.
4. Every character of category Co becomes `" "`. These are private-use characters, such as the Symbol-font bullet U+F0B7; there are 310 of them in the 84 files.
5. Remove every other character of category Cc except `"\n"`, and every character of categories Cf, Cs and Cn.
6. Remove spaces before each `"\n"`. Remove leading and trailing spaces and `"\n"` of the whole text.

The clean text is the page text everywhere: it is stored, chunked, embedded, indexed, shown to the engines and returned by the MCP server. A page whose clean text is empty has no chunks, but it is stored and counted.

### 3.3 Normalisation for comparing texts

These functions are used only to compare texts (the evidence checks of DATA.md and section 21, and tests), never for retrieval. They are exactly the functions of `docs/checks/evidence_pages.py`.

- `norm_text(s)`:
  1. Unicode NFKC, then `str.casefold()`.
  2. Map ‘ and ’ to `'`, “ and ” to `"`, U+2010 to U+2014 and U+2212 to `-`, and delete U+00AD.
  3. Replace every run of `\s` with one space, and strip.
- `alnum_stream(s)`: the characters of `norm_text(s)` for which `str.isalnum()` is true, joined.
- `shingles(s)`: the set of 3-word tuples of the `[^\W_]+` matches in `norm_text(s)`.
- `containment(a, b)` = |a ∩ b| / |a|, or 0 if a is empty.

## 4. Chunks

**Tokenizer.** Chunks are sized with the embedding model's `tokenizer.json` (section 1), loaded with `tokenizers` 0.23.3 (`Tokenizer.from_file`), with truncation and padding off. A page's tokens are `encode(clean_text, add_special_tokens=False)`, with their character offsets.

**Windows.** Size 384 tokens, stride 320 (an overlap of 64). For a page of T tokens:

- T = 0: no chunk;
- T ≤ 384: one chunk, tokens [0, T);
- otherwise: windows [s, min(s + 384, T)) for s = 0, 320, 640, …, ending with the first window that reaches T. That is 1 + ⌈(T − 384) / 320⌉ windows.

**Chunk text.** The slice of the clean page text from the start offset of the window's first token to the end offset of its last token. A `Chunk`'s `start` and `end` are these two character offsets, and its `n_tokens` is the number of tokens in its window, at most 384: not the tokens of `embed_text`.

**Keys and chunk order.** Chunks are numbered 0, 1, … within a page. The key is `<doc_id>:p<page>:c<index>`, for example `3M_2018_10K:p59:c0`. **Chunk order** sorts by `doc_id` in code-point order (in SQL, `COLLATE "C"`), then by page, then by index, the last two as numbers.

**Header and indexed text.** The header is `"{company}, {form}, {doc_id}, page {page}"`, for example `3M, Form 10-K, 3M_2018_10K, page 59`.

- `company` is FinanceBench's `company` field; for the development set and EDGAR, sections 21 and 19 give it.
- `form` comes from `doc_type`: `10k` gives `Form 10-K`, `10q` gives `Form 10-Q`, `8k` gives `Form 8-K`, and `Earnings` gives `Earnings release`. `form_label` raises `ValueError`, naming the value, for anything else, case and spelling included (`10K`, `earnings`, `Form 10-K`).
- An EDGAR document has no `doc_type`. Its form is `"Form "` followed by the form as filed, which the submissions JSON gives (section 19): a filed `10-K` gives `Form 10-K`, the label of a FinanceBench `10k`. It is built without `form_label`, which refuses `10-K` and `Form 10-K` (T4.4).

The text that is embedded and indexed (`embed_text`) is the header, `"\n"`, then the chunk text. With [CLS] and [SEP] it must fit the model's 512 tokens, so at most 510 tokens without them. A longer one is an error; nothing is truncated silently.

## 5. Embeddings

**Model and runtime.**

- bge-base-en-v1.5: the ONNX file `onnx/model.onnx` of the pinned revision (section 1).
- ONNX Runtime 1.32.0 with `CPUExecutionProvider` only; a session that lists any other provider is an error.
- `intra_op_num_threads = 4`, `inter_op_num_threads = 1`, `graph_optimization_level = ORT_ENABLE_ALL`.

**Inputs.**

- `input_ids`, `attention_mask` and `token_type_ids` (all zeros), as int64.
- They come from the same tokenizer with special tokens ([CLS] … [SEP]), padded to the longest sequence of the batch with pad id 0 and attention mask 0.
- CHECK: at download, the ONNX graph's input names are the three above and the output is `last_hidden_state`. Settled at M3: the inputs `input_ids`, `attention_mask` and `token_type_ids`, int64, and the one output `last_hidden_state`, float with 768 values a token (LOG, 2026-12-17, "Data prep").

**Vector.** Row 0 ([CLS]) of `last_hidden_state`, divided by its L2 norm: float32, 768 values. CHECK: `1_Pooling/config.json` sets CLS pooling. Settled at M3: it sets `pooling_mode_cls_token` to true and its three other modes to false (LOG, 2026-12-17, "Data prep").

**Passages and queries.**

- Passages are embedded as `embed_text` with no instruction, one document at a time: its chunks in chunk order, in batches of 32 from its first chunk, the last batch possibly smaller (`filings.ingest`, section 23.1). A batch is padded to its longest text, so the other texts of a batch can change a vector slightly (T5.2); with the batches fixed this way, a document stored again gets the same vectors.
- A query gets the instruction `Represent this sentence for searching relevant passages: ` in front, as the model card recommends for short queries against passages.
- A query is counted as `embed_text` is (section 4): the instruction followed by the query, encoded without special tokens, may have at most 510 tokens, which with [CLS] and [SEP] fill the model's 512. A longer one makes `embed_query` raise `ValueError`; nothing is truncated.

**Storage.** A pgvector column `vector(768)`, compared with `<=>` (cosine distance). The vectors have unit length.

## 6. Full-text search

**Index.** The column is `tsv tsvector GENERATED ALWAYS AS (to_tsvector('english', embed_text)) STORED`, with a GIN index.

**Query.**

- `q = replace(plainto_tsquery('english', :query)::text, ' & ', ' | ')::tsquery`. This joins the question's lexemes with OR; AND would almost never match a whole question.
- A word that the parser splits into parts keeps its phrase operator (`<->`).
- If the query has only stop words, the full-text list is empty.

**Rank.**

- `ts_rank(tsv, q, 1)`. Normalisation 1 divides by 1 + the log of the chunk's length, so long chunks do not win on length alone.
- Only chunks with `tsv @@ q` are ranked.
- Order: rank descending, then chunk order. Depth: 50.

## 7. Hybrid search and the two settings

**Scope.**

- `single`: the chunks of the question's document (`doc_id = doc_name`).
- `shared`: the chunks of the 84 FinanceBench documents (corpus `financebench`).
- EDGAR and development documents are never in a test scope.

**Vector list.** The chunks of the scope ordered by `embedding <=> query_vector` ascending, then chunk order; depth 50. No approximate index (`ivfflat`, `hnsw`) is created, so this is exact search.

**Full-text list.** Section 6, in the same scope.

**Fusion.** Reciprocal rank fusion with k = 60:

- score(c) = Σ 1 / (60 + rank), summed over the two lists that contain c, with ranks counted from 1;
- order: score descending, then chunk order;
- the first 10 are the passages P1 … P10, in that order. There are fewer only if the two lists together hold fewer than 10 chunks.

**Recorded for each question and setting:**

- the two lists of 50, as keys and scores;
- the fused 10, with scores;
- the SHA-256 of the rendered prompt (section 9).

## 8. MCP server

**Server.**

- `mcp` 2.3.0: `mcp = MCPServer(name="filings-search")`, with `from mcp.server import MCPServer`; transport stdio.
- Started as `uv run --directory <repository> python -m filings.mcp_server`. The module ends with `if __name__ == "__main__": raise SystemExit(main())`.
- `main()` calls `configure(default_deps())`, then calls the embedder once, so that the embedding model is loaded at start, before the first request; then it logs `filings-search ready` at INFO, which reaches stderr by the rule of section 23, and calls `mcp.run(transport="stdio")`. In mcp 2.3.0 that call runs `anyio.run(mcp.run_stdio_async)` and returns when the client closes stdin (read in the installed package, `mcp/server/mcpserver/server.py`). Start-up needs the model files, not the database.
- stdout carries only the protocol; logs go to stderr.
- The database session is read-only (`SET default_transaction_read_only = on` at connect).
- The embedding model is loaded once, at start; a tool call never loads it.

**Dependencies.** The tools reach the database and the embedder only through a `Deps` object, which `configure(deps)` sets for the module:

- `Deps(connect: Callable[[], psycopg.Connection], embedder: Callable[[], Embedder])`, a frozen dataclass.
- `default_deps(model_dir: Path = Path("models/bge-base-en-v1.5")) -> Deps`: its `connect` returns `filings.db.connect(read_only=True)`, and its `embedder` loads `Embedder(model_dir)` at its first call and returns that same object at every later call.
- Each tool call opens one connection with `deps.connect()` and closes it before it returns. Only `search_filings` calls `deps.embedder()`.
- A tool called before `configure` raises `RuntimeError`.
- Tests pass their own `Deps`: fakes that record their calls (T8.3, T8.7), a fake connection with the shared `Embedder` (T8.10), or a connection to the test database with the shared `Embedder` (T8.2, T8.4) or with a fake one (T8.8, T8.9). A database that is down is a `connect` that raises; the DSN guard of section 2 allows no other way to reach a server that is not there.

Three tools. Their type hints are the schemas. Each returns a `dict`, the object shown or listed below, with `None` for JSON's `null`; a direct call from Python, as in the tests, gives that `dict`, since `@mcp.tool` returns the function unchanged in mcp 2.3.0. All three are registered with `@mcp.tool(annotations=ToolAnnotations(read_only_hint=True, open_world_hint=False))`, `ToolAnnotations` from `mcp.types`.

**`search_filings(query: str, doc_id: str | None = None, company: str | None = None, corpus: Literal["financebench", "edgar", "dev"] = "financebench", k: int = 10)`**

The hybrid search of section 7 over the corpus. `doc_id` narrows it to one document; `company` narrows it to one company, by exact match on the company field. k is between 1 and 20. It returns, with the results in the order of the fused list of section 7, cut at k:

```json
{
  "query": "Which business segments does the company report?",
  "scope": {"corpus": "financebench", "doc_id": null, "company": "3M"},
  "results": [
    {
      "rank": 1,
      "chunk": "3M_2018_10K:p59:c0",
      "score": 0.03278688524590164,
      "doc_id": "3M_2018_10K",
      "company": "3M",
      "form": "Form 10-K",
      "page": 59,
      "text": "…",
      "citation": {"label": "3M, Form 10-K, 3M_2018_10K, page 59", "url": "https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs/3M_2018_10K.pdf#page=59"}
    }
  ]
}
```

In each result, `rank` counts from 1; `chunk` is the chunk key; `score` is the chunk's fused score (section 7), unrounded: here 2/61, first in both lists; `text` is the chunk text of section 4, without the header, which is the citation's `label`.

**`get_page(doc_id: str, page: int)`** returns `doc_id`, `company`, `form`, `page`, `pages` (the document's page count), the page's clean `text`, and `citation`.

**`list_documents(corpus: Literal["financebench", "edgar", "dev"] = "financebench", company: str | None = None)`** returns `documents`: `doc_id`, `company`, `form`, `pages` and `source_url` for each, sorted by `doc_id` in code-point order.

**Citations.** `citation_url(corpus, doc_id, page, source_url)` gives the link. For a FinanceBench or development document it is the PDF at the pinned commit on GitHub, followed by the page:

```text
https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs/<doc_id>.pdf#page=<page>
```

- `source_url` is FinanceBench's `doc_link` for a FinanceBench document, and the GitHub URL above without the fragment for a development document (section 21).
- The page link is not built on `doc_link`: 21 of the 84 `doc_link` values do not point straight at a PDF file, and 4 of those are Adobe viewer pages (DATA, "Where `doc_link` points"), so a `#page=` fragment on them may lead nowhere.
- A PDF viewer may ignore the fragment; the label names the page either way.
- An EDGAR document's URL is the filing document's URL without a fragment. Its label is the header of section 4 followed by `" (page of the HTML as split here)"`, with its leading space, for example `3M, Form 10-K, EDGAR_66740_000006674025000010, page 3 (page of the HTML as split here)` (section 19).

**Errors** come back as tool errors whose message says what to fix. A tool raises `ToolError(message)`, from `mcp.server.mcpserver.exceptions`; in mcp 2.3.0 the server returns it to the client as a tool result with `isError` set and the message as its text. The checks run in this order, and the first that fails raises:

1. **The arguments**, before any connection: an empty query (empty after stripping), k outside 1 to 20, a page below 1.
2. **The connection:** if `deps.connect()` raises `psycopg.Error`, the message says that the database at 127.0.0.1:5435 is not reachable, and to "start it with `scripts/db.sh start`".
3. **The scope**, before the embedder is called: a `doc_id` or company that no document of the corpus has (for `list_documents` too), and a page above the document's page count.
4. **The query's length**, in `search_filings`: a query that has more than 510 tokens together with the instruction of section 5, for which `embed_query` raises `ValueError`, raises `ToolError` `from` that error, with a message that names the limit, 510 tokens, and says to shorten the query.

The evaluation calls the same search function in-process (`filings.search.hybrid_search`), not through MCP. T8.4 checks that the two give the same chunks.

## 9. The answer prompt

Every engine gets one user message with the same bytes. The template is `prompts/answer.txt` (UTF-8, `"\n"` line ends, a final `"\n"`). It contains `{passages}` once and `{question}` once.

The template is filled by splitting it at the two placeholders and joining the parts with the values. Text inside a passage or the question is therefore never substituted.

The file is exactly this block:

```text
Answer a question about a company's filing, using only the numbered passages below.

Rules:
- Use only facts stated in the passages. Do not use outside knowledge.
- Cite each passage you use by its number in square brackets, for example [P2] or [P1][P4].
- If the question needs a calculation, show it briefly, with the numbers taken from the passages.
- Give amounts in the unit the question asks for. If it names none, use the unit of the passages and say which it is.
- If the passages do not contain what is needed, do not guess.
- End with one line that starts with "Final answer:" and gives only the answer. If the passages are not enough, that line is exactly: Final answer: cannot be determined from the passages

Passages:

{passages}

Question: {question}
```

**The passages block.** For i = 1 … n, `[P{i}] {header}\n{chunk text}`, joined with `"\n\n"`. The header is the chunk's header from section 4. For example:

```text
[P1] 3M, Form 10-K, 3M_2018_10K, page 59
<chunk text>

[P2] 3M, Form 10-K, 3M_2018_10K, page 60
<chunk text>
```

**System message.**

- Nemotron: exactly `/no_think` (reasoning off) or `/think` (reasoning on), and nothing else (section 10.1).
- Claude: no system prompt.

## 10. Answer engines

### 10.1 Nemotron on the L4

The server runs on the GPU host, from the existing environment and model folder, which are only read:

```sh
~/work/llm-envs/vllm-0.35.0/bin/vllm serve ~/work/models/nemotron-nano-9b-v2-fp8 \
  --served-model-name nemotron-fp8 --dtype bfloat16 \
  --max-model-len 32768 --max-num-seqs 8 --max-num-batched-tokens 2048 \
  --gpu-memory-utilization 0.90 --mamba-ssm-cache-dtype float32 \
  --disable-prefix-caching --generation-config vllm --seed 0 \
  --host 127.0.0.1 --port 8000
```

There is no `--trust-remote-code` (vLLM 0.35.0 implements the architecture) and no reasoning parser: the client splits the reasoning itself.

Why these values:

- **`--max-model-len 32768`** covers the longest prompt plus 16,384 output tokens with reasoning on. The development runs measured the prompts at 4,899.6 tokens on average without reasoning and 4,897.6 with it, at most 5,645 (LOG, 2026-12-18, "Development runs, part b"), where about 5,000 had been assumed: 5,645 + 16,384 = 22,029 leaves 10,739 to spare. The test prompts come from other documents, and the preflight below checks every prompt.
- **`--max-num-seqs 8`** is the fixed concurrency.
- **The other flags** keep the configuration this checkpoint was already served with on this host: FP8 weights with bf16 activations, a float32 Mamba state, no prefix caching, and sampling settings taken only from the request.
- **Memory**, from the start-up log of this command at M5, under vLLM 0.35.0 on this host (LOG, 2026-12-18, "Development runs, part b"): an attention block size of 1,344 tokens; KV-cache group sizes of 32,768 seven times and 1,344 once; 8.95 GiB of memory available for the KV cache; 432 blocks (8.86 GiB) at `--gpu-memory-utilization 0.90`, a KV cache of 442,368 tokens; and a maximum concurrency of 13.50 at 32,768 tokens per request. A request takes one block in each of the 7 groups, plus one block per 1,344 tokens. So a request of 32,768 tokens takes 7 + ⌈32,768 / 1,344⌉ = 7 + 25 = 32 blocks, the 432 blocks hold 432 / 32 = 13.5 of them, the concurrency that the log reports, and 8 requests take 256 of the 432. The same accounting fits the start-up log of 2026-12-14 (LOG, 2026-12-15), whose flags differed in `--max-model-len 4096` and `--max-num-seqs 64`: 424 blocks, and a maximum concurrency of 38.55 at 4,096 tokens per request, 424 / (7 + ⌈4,096 / 1,344⌉) = 424 / 11.
- **With the host's caches**, the server starts faster and has more memory for the KV cache. At M5's first session the server compiled its graph and saved it in vLLM's compile cache in the host's home folder, `~/.cache/vllm/torch_compile_cache/`. At the scripts check (LOG, 2026-12-18, "Scripts check") it loaded the graph from there: "torch.compile took 0.33 s in total", against 18.85 s. Its first profiling and warm-up run, which warms up the Mamba2 SSD Triton kernels, took 1.14 s against 61.30 s, so those kernels too came from a cache on the host, which the log does not name; and "init engine (profile, create kv cache, warmup model)" took 10.18 s against 100.32 s. Its memory profile found 0.4 GiB of peak activation, against 1.13 GiB, so 9.67 GiB was available for the KV cache: 450 blocks (9.23 GiB), a KV cache of 460,800 tokens, and a maximum concurrency of 14.06 at 32,768 tokens per request, 450 / 32 by the accounting above; 8 requests take 256 of the 450. M8's server starts with those caches, unless the host's home folder loses them. Either way the rule of the CHECK below holds, and a run's `server_lines` give the KV cache and the concurrency of its server (section 16).
- CHECK: the start-up log reports a maximum concurrency of at least 8 at 32,768 tokens: `data/runs/server.log` has a line that contains `Maximum concurrency for 32,768 tokens per request: <x>x`, the form of the 2026-12-14 log (LOG, 2026-12-15), with x ≥ 8 (T10.13). If it does not, no run starts, and this section is amended before any test question. Settled at M5: 13.50x, and T10.13 passed (LOG, 2026-12-18, "Development runs, part b"). At the scripts check, with the caches above: 14.06x, and T10.13 passed again (LOG, 2026-12-18, "Scripts check").

**Requests.** `POST http://127.0.0.1:8000/v1/chat/completions`. With reasoning off:

```json
{
  "model": "nemotron-fp8",
  "messages": [{"role": "system", "content": "/no_think"}, {"role": "user", "content": "<prompt>"}],
  "temperature": 0, "max_tokens": 2048, "seed": 0,
  "stream": true, "stream_options": {"include_usage": true}
}
```

With reasoning on, the system message is `/think`, with `"temperature": 0.6, "top_p": 0.95, "max_tokens": 16384, "seed": 0`. NVIDIA's model card recommends greedy decoding without reasoning, and temperature 0.6, top_p 0.95 and at least 1,024 new tokens with it.

**The stream.** The answer comes as server-sent events in the OpenAI-compatible form: each event is one line `data: <JSON>` followed by an empty line, and the last is `data: [DONE]`. One line of each kind, with made-up values:

```text
data: {"id":"chatcmpl-1","object":"chat.completion.chunk","created":1765800000,"model":"nemotron-fp8","choices":[{"index":0,"delta":{"content":"Fi"},"logprobs":null,"finish_reason":null}]}

data: {"id":"chatcmpl-1","object":"chat.completion.chunk","created":1765800000,"model":"nemotron-fp8","choices":[],"usage":{"prompt_tokens":900,"total_tokens":904,"completion_tokens":4}}

data: [DONE]
```

- **A content chunk.** The client reads `model`, `choices[0].delta.content` (a string, which may be empty) and `choices[0].finish_reason`, which is `null` except in the chunk that ends the completion, where it is `stop` or `length`.
- **The usage chunk** comes after the last content chunk, because the request sets `stream_options.include_usage`. Its `choices` is empty, and its `usage` gives `prompt_tokens` and `completion_tokens`.
- **`data: [DONE]`** ends the stream. The client skips the empty lines, and ignores the keys it does not read. A stream whose lines end before `data: [DONE]` is a failed attempt: the attempt raises `ConnectionError`, which section 20 retries as a network error, and a request whose last attempt ends so is `error`, with the reason `ConnectionError` (section 16).
- **Lines and times.** `open_stream` gives the response's lines as bytes, each with its line ending (`b"\n"`, or `b"\r\n"`), which `read_stream` strips. `read_stream` calls `clock()` once for each line, empty lines included, as it receives the line. The first token is the arrival of the first content chunk whose content is not empty; the first answer token is that of section 12.4; the end is the arrival of `data: [DONE]`. `finish_reason` comes from the content chunk whose `finish_reason` is not null.
- CHECK: these forms. They follow vLLM's OpenAI-compatible protocol, but they were not read in the pinned source. Settled at M5 against the server's streams, on T10.13, which passed on the installed vLLM 0.35.0, whose `uv pip freeze` output has the SHA-256 `d818f8e6ab9644f4c32c43af4688938dcf95dee3bb36f24c7bdb3534b6c64287` (LOG, 2026-12-18, "Development runs, part b"). The freeze records that hash, and `--verify-host` checks it at every later session (section 14), so the server of M8 is the one whose streams T10.13 read. Its source (`vllm/entrypoints/openai/chat_completion/protocol.py`, `serving.py` and `stream_processor.py`) is not read: at M8 that would come after the freeze, when the client could change only by an amendment. One form was not seen: no completion of M5 ended with `finish_reason` `length`, since none reached its `max_tokens`. `length` is the protocol's value; a truncation given another value would only leave its row without the flag `truncated`.

**Chat template.** The checkpoint's own (`tokenizer_config.json`, SHA-256 `f424a7be664368d5f9d775e8f89cfb023a9a826ad4e1a8be5fb0421a32f4c679`):

- A system message of `/think` or `/no_think` sets the mode and is removed from the text.
- The generation prompt ends with `<think></think>` (off) or `<think>\n` (on).
- With reasoning on, the completion is therefore the reasoning, `</think>`, then the answer. With it off, the completion is the answer only.

**Visible answer.** The text after the last `</think>`, stripped.

- If there is no `</think>` and reasoning is off, it is the whole completion, stripped.
- If there is no `</think>` and reasoning is on, there is no answer: the row is `no_answer`, counts as not correct, and is not graded.
- A visible answer that is empty after stripping also makes the row `no_answer`.
- `finish_reason` `length` flags the row `truncated`; it is still graded if it has a visible answer.
- The `model` of every streamed chunk must be `nemotron-fp8`. Otherwise the row is `error`, with the reason `model_mismatch`, and it is not retried.

**Client.** `filings/hostrun.py` imports only the standard library, `filings.backoff` and `filings.config` (section 23). It runs on the GPU host from `~/work/filings-rag-mcp`; the repository and `data/runs/<setting>/` (`prompts.jsonl` and `packet.json`) are copied there with rsync.

- It first checks the run packet (section 14) and stops before any request if a hash differs.
- It runs under `flock /tmp/gpu-timing.lock`, keeps 8 requests in flight, and submits in file order.
- **Before the run (preflight):**
  - `GET http://127.0.0.1:8000/v1/models` must list `nemotron-fp8` in `data[].id`.
  - `POST http://127.0.0.1:8000/tokenize` (at the server root, not under `/v1`), once per prompt, with the run's two chat messages:

    ```json
    {"model": "nemotron-fp8", "messages": [{"role": "system", "content": "/no_think"}, {"role": "user", "content": "<prompt>"}], "add_generation_prompt": true}
    ```

    (`/think` for reasoning on). In vLLM 0.35.0 a body with `messages` is a `TokenizeChatRequest`. It renders the prompt the chat route would build from the same messages and template; `add_special_tokens` is false by default, and `continue_final_message` must stay false. The answer is a `TokenizeResponse`, `{"count": <int>, "max_model_len": <int>, "tokens": [<int>, …], "token_strs": null}`, where `count` is the length of `tokens` and `max_model_len` is the server's. A failure is an error JSON with the error's HTTP status. Source: the v0.35.0 tag (commit `4cc0dd4cb95e7cbe783e2532778520cfda95b914`), `vllm/entrypoints/serve/tokenize/api_router.py`, `protocol.py` and `serving.py`.
  - Nothing runs unless every answer has status 200, `max_model_len` is 32,768, and `count` + the run's `max_tokens` ≤ 32,768 for every prompt. T10.13 confirms the format on the host.
  - Each of these requests goes through section 20 (`call_with_backoff`, `classify=http_failure`, the run's `max_attempts`). A failed check raises `PreflightError`: naming `/v1/models` and the models listed when `nemotron-fp8` is not among them, before any `/tokenize` request; otherwise naming the first prompt that fails. When a request fails after its last attempt, or with a status that is not retried, `PreflightError` is raised `from` its `HTTPError`.
- **During the run**, `nvidia-smi --query-gpu=timestamp,utilization.gpu,memory.used,power.draw,clocks.sm,clocks_event_reasons.active --format=csv -lms 1000` writes to a file. It starts before the first request and stops after the last.
- **Retries:** section 20, at most 3 attempts.
- **Stop line:** `--stop-at <UTC time>` (section 15). From that time no request is sent and the requests in flight are cancelled; their rows and the rows never sent are `not_run`, and the run is kept. The client checks the time before it sends each request and after each line it reads (section 23.1, `run_requests`).
- **Recorded per request**, as the keys of `rows.jsonl` (section 16): the send time; the first token (the first streamed chunk with non-empty content); the first answer token (section 12.4); the end, the arrival of `data: [DONE]` (monotonic seconds); the completion; `finish_reason`; `prompt_tokens` and `completion_tokens` from the final usage chunk; and the attempts.
- The server start-up lines that give the KV-cache size and the maximum concurrency, the driver version, and `uv pip freeze` of the vLLM environment go into the run's `meta.json` (section 16).
- The server is stopped when the session's runs end.
- **Kernels compiled during a run**, a known effect. vLLM compiles some kernels the first time a request needs them. At M5 it compiled its three Triton kernels for top-p sampling (`_topp_sb_stats_kernel`, `_topp_sb_step_kernel` and `_topp_sb_mask_kernel`) from 06:59:12 to 06:59:14, during the first requests of `nemotron-on`, the first run that samples with `top_p`, and logged each as a latency spike (LOG, 2026-12-18, "Development runs, part b"). Those requests carry that time, about 2 s, where the run's TTFA p50 was 34.29 s. It happens once per server process, in its first run with `top_p`, whether or not the server's graph came from the cache (above): at the scripts check the same three kernels were flagged again in the first requests of `nemotron-on`, at 10:00:32 and 10:00:33 (LOG, 2026-12-18, "Scripts check"). At M8 that run is `single/nemotron-on`. No warm-up request is sent: the effect is kept, and reported with the times (section 12.4).

**GPU clocks.** Stock clocks, at the first GPU session (PLAN M5) and every later one:

- **Reset before each session.** Before anything of this repository runs on the host, whoever starts the host resets every clock lock, outside this repository, with `nvidia-smi -rgc`, `-rmc` and `-rac`: all three, every time, as PLAN M5's step 0 gives them. This reset is what guarantees stock clocks. A locked range of graphics or memory clocks (`nvidia-smi -lgc` or `-lmc`) does not show in the clock event reasons on this host's driver: under such a lock they read as they do without one (clock captures from this host, LOG).
- Nothing in this repository locks, sets or resets the GPU's clocks or power limit, or reconfigures the host.
- Before the server starts and after it stops, the session records `nvidia-smi --query-gpu=<[gpu].clock_fields> --format=csv` with `hostrun --clocks data/runs/clocks-before.csv` and `--clocks data/runs/clocks-after.csv`; `collect` puts both into the meta of each of the session's runs (section 16). The fields are `timestamp`, `clocks.sm`, `clocks.max.sm`, `clocks.applications.graphics`, `clocks.default_applications.graphics`, `clocks.applications.memory`, `clocks.default_applications.memory`, `clocks_event_reasons.active` and `clocks_event_reasons.applications_clocks_setting`.
- **Reading these files.** The clock files and `gpu.csv` (section 16) are read by one rule, wherever they are read: by `clock_lock`, and by `collect` for `gpu_clocks` and `gpu_samples`. The first line is the header, and each line is split at `", "`. Each name drops its ` [<unit>]` ending, if it has one, and `clocks.current.sm`, the name nvidia-smi prints for `clocks.sm`, is read as `clocks.sm`. A value under a name that had a unit drops its final ` <unit>` (` MHz`, ` MiB`, ` W` or ` %`). A value that then matches `[0-9]+(\.[0-9]+)?` is parsed as a number: an int without a point, a float with one. Every other value stays a string, as printed: the timestamp, a hex bitmask such as `0x0000000000000001`, and words such as `Active` or `Not Active`.
- **A secondary check, for application clocks** (`nvidia-smi -ac`): such a setting is active if, in that file, `clocks.applications.graphics` differs from `clocks.default_applications.graphics`, `clocks.applications.memory` differs from `clocks.default_applications.memory`, or `clocks_event_reasons.applications_clocks_setting` is `Active`. `hostrun --clocks` writes the file; if one is, it logs the ERROR `application-clock setting found: ` followed by those fields joined with `", "`, and exits with status 3 (`clock_lock`, section 23.1). A session that finds one stops before the server starts, and reports it. This check cannot see an `-lgc` or `-lmc` lock on this driver; only the reset rules those out. Nor can its first two comparisons see an `-ac` setting on this host's driver, 620.70.06, which has deprecated application clocks: the clock files print `[Requested functionality has been deprecated]` for all four application-clock values, `nvidia-smi -q -d CLOCK` says the same of them, and `-rac` answers "The requested functionality has been deprecated." before "All done." (LOG, 2026-12-18, "Development runs, part b"). The values then compare as equal strings, whatever is set. Only `clocks_event_reasons.applications_clocks_setting` can show such a setting there; it read `Not Active` before and after the runs of M5. The comparisons stay, for a driver that prints the values.
- **The clocks reported** are those sampled while the runs are busy: `clocks.sm` and `clocks_event_reasons.active` on the lines of `gpu.csv` whose `utilization.gpu` is above 0 (above, and `gpu_samples` in section 16).
- **The power cap.** At M5, every busy line of both runs had the event reasons `0x0000000000000004`, the software power cap, while the GPU drew 71.6 W and 71.7 W on average and its SM clock moved between 870 and 2,025 MHz (LOG, 2026-12-18, "Development runs, part b"). Under this load, at stock clocks, the power cap sets the clock. That is a condition of the stock clock policy, not a fault: the runs do not change for it, and the clocks and their reasons are reported as sampled.
- CHECK: that the host's driver still prints these fields as in the clock captures (LOG): the `clocks_event_reasons.*` names, each name with its ` [unit]`, and clock values with ` MHz` (T10.19). The first `hostrun --clocks` at M5 shows it. Likewise for `gpu.csv`: its header and units as in the fixture of T16.2, whose `memory.used [MiB]` and ` MiB` were not in the captures. The first development run at M5 shows it. Settled at M5 (LOG, 2026-12-18, "Development runs, part b"): both clock files have T10.19's header H exactly, with the clock values in ` MHz`, and `gpu.csv` has T16.2's header and units. Only the application-clock values were new: the deprecation text above.

### 10.2 Claude

**Client.** SDK `anthropic` 2.21.0, as `AsyncAnthropic(max_retries=0)`. Retries are the project's own (section 20), at most 6 attempts per request. The SDK finds the credentials itself: an `ant auth login` profile or `ANTHROPIC_API_KEY`. The code never reads, prints or stores them.

**Request**, streamed as raw events. The body is `answer_request(model, "medium", prompt)`:

```python
body = {
    "model": "claude-haiku-5-5",  # "claude-sonnet-5-5" for sonnet
    "max_tokens": 16384,
    "thinking": {"type": "adaptive"},
    "output_config": {"effort": "medium"},
    "messages": [{"role": "user", "content": prompt}],
}
sent = clock()
stream = await client.messages.create(**body, stream=True)
events = [(clock(), event) async for event in stream]
result = consume_stream(events, sent, body["model"])
```

Left out:

- a system prompt;
- `temperature`, `top_p` and `top_k`, which these models reject;
- assistant prefill, which returns a 400;
- `cache_control`, betas and tools;
- the server-side `fallbacks` parameter, which would let another model answer under this model's name.

8 requests are in flight. `haiku-2` starts after `haiku-1` ends.

**Events.** `consume_stream` reads the raw events by their `type`, and ignores any other type:

- `message_start`: `message.id`, `message.model`, and `message.usage` (`input_tokens`, `cache_creation_input_tokens`, `cache_read_input_tokens`, and `cache_creation.ephemeral_5m_input_tokens` and `ephemeral_1h_input_tokens` when present);
- `content_block_start`: `index` and `content_block.type` (`thinking`, `redacted_thinking` or `text`);
- `content_block_delta`: `index` and `delta`; only a `delta.type` of `text_delta`, in a block of type `text`, adds `delta.text` to the visible answer;
- `message_delta`: `delta.stop_reason`, `delta.stop_details` (`None`, or an object with `category`, which may be `None`), and `usage.output_tokens`, the total so far;
- `message_stop`: the end.

**Times.** The send time; the first answer token, which is the arrival of the first `text_delta` after which the visible text so far holds a non-whitespace character (thinking blocks come first and their text is not displayed); and the end, the arrival of `message_stop`.

**Visible answer.** The `delta.text` values of the `text` blocks, in order, joined with `""` and then stripped.

**Recorded:** response id, model, `stop_reason`, the refusal category, usage (input, output, cache creation by duration, cache read), the visible answer, and the attempts. Thinking tokens are billed as output and included in `usage.output_tokens`.

**Outcomes**, in this order:

1. `stop_reason == "refusal"`, at the start or in the middle of the stream: the row is `refused` and keeps no visible answer; any text already streamed is thrown away. The category is `stop_details.category`, or `None` when `stop_details` or its category is absent. The row is not sent to the grader.
2. A `message.model` that is neither the requested id nor that id followed by a date, `-YYYYMMDD`: the row is `error`, with the reason `model_mismatch`, and it is not retried. CHECK: which of the two forms the API returns (PLAN M5). Settled at M5: the requested id itself, without a date, in 30 of 30 responses of each model, so no row is `model_mismatch` (LOG, 2026-12-17, "Development runs, part a"). The dated form still passes.
3. An empty visible answer: the row is `no_answer`, flagged `truncated` if `stop_reason` is `max_tokens` (the tokens ran out while thinking).
4. `stop_reason == "max_tokens"` with a visible answer: the row is `answered`, flagged `truncated`, and graded as it is.
5. An error after the last attempt: the row is `error`.
6. Nonzero cache tokens: the row is flagged `cache` and priced as in section 1.

### 10.3 Reading an answer (all engines)

**`final_answer(text)`** looks at every line, the lines being those that `text.splitlines()` gives. It strips whitespace (Python's `\s`, so a tab or a no-break space too) and the characters `*`, `_`, `#`, `>` and backtick from the start of the line, then checks whether the line starts with `final answer:` (case ignored). For the last line that does, it returns the rest of that line with whitespace, `*`, `_` and backticks stripped from both ends. If no line does, it returns `None`.

**`citations(text, n)`:**

- n is the number of passages in the answer's prompt, `passage_count(prompt)`. It counts only the passage headers of section 9: the lines of the prompt (split at `"\n"`) that are whole in the form `[P<i>] <company>, <form>, <doc_id>, page <page>`, that is, that match `\[P([0-9]+)\] .+, .+, \S+, page [0-9]+` with `re.fullmatch`. A line that starts with `[P2] ` but is not in this form, such as a line of a chunk's text, is not counted. The headers must be numbered 1, 2, … n in order: the k-th must start with `[P<k>] `. Otherwise `passage_count` raises `ValueError`, naming the first header out of order. Neither `rows.jsonl` nor the run packet holds n: `run_claude` counts it in each prompt it sends, and `collect` in the prompts of `prompts.jsonl` (section 16).
- Every bracket group whose content is one or more `P<number>` separated by `,` or `;` (spaces allowed) cites those numbers. Examples: `[P2]`, `[P1, P4]`, `[P1;P3]`.
- Numbers outside 1 … n are left out and counted as bad citations, once for each time they are cited: `[P7][P7]` with n = 5 counts 2.
- The result is the sorted set, with the bad count.

**Declined.** `final_answer` is declined when its `norm_text` contains `cannot be determined`.

**Row status.** Every row of a run (one question) has one status:

- `answered`: a visible answer came back; it is graded;
- `refused`: the engine refused (Claude's `stop_reason` `refusal`, section 10.2);
- `no_answer`: the response held no visible answer (section 10.1);
- `error`: the request failed after its last attempt (section 20), or the budget refused the reservation of its next attempt (reason `budget`, section 15);
- `not_run`: the request was never sent, or was cancelled before it ended, because a budget or the GPU stop line stopped the run (section 15). Its reason names which: `budget` or `stop_line`.

A graded row then has a label: `correct`, `incorrect` or `declined`, or `ungraded` when grading failed (section 11.1). The flags `truncated` and `cache` come on top of the status.

## 11. Grading

### 11.1 Grader

The grader is `claude-opus-5-5` at effort `high`. It is the measuring instrument, and Opus 5.5's default effort is `medium`. Thinking is adaptive (this model cannot turn it off).

The grader runs through the Message Batches API, at half price. The engines run live, because their latency is measured. Each request of a batch has as its `params` the body that a live, non-streamed `messages.create` call would take:

```python
client.messages.batches.create(
    requests=[
        {
            "custom_id": "single__nemotron-off__financebench_id_03029",
            "params": {
                "model": "claude-opus-5-5",
                "max_tokens": 4096,
                "thinking": {"type": "adaptive"},
                "output_config": {
                    "effort": "high",
                    "format": {"type": "json_schema", "schema": GRADE_SCHEMA},
                },
                "messages": [{"role": "user", "content": grader_prompt}],
            },
        },
        # one entry per answer to grade
    ]
)
```

The `custom_id` is `<setting>__<run>__<id>`, with the prefix `r__` for the grader repeat (11.4): letters, digits, `_` and `-` only, at most 64 characters.

**`max_tokens`** is 4,096, set by the rule fixed before the development runs (PLAN M5) from the grader's output tokens (`usage.output_tokens`, thinking included) on the development answers: min(32,768, max(4,096, the smallest multiple of 1,024 that is at least twice the largest output measured)). The largest of the 120 development grades is 457 tokens, a grade of a `nemotron-off` answer (LOG, 2026-12-18, "Development runs, part c"). Twice that is 914, and the smallest multiple of 1,024 that is at least 914 is 1,024, so the floor decides: min(32,768, max(4,096, 1,024)) = 4,096. It was 8,192 until that measurement. The grading budget of section 15 comes from the same measurement.

CHECK: a batch request accepts `output_config.format`; the development grading at M5 shows it. Settled at M5: all 120 requests of the development grading had this body, and each gave a grade at its first attempt (LOG, 2026-12-18, "Development runs, part c"). So the grader stays on the Batch API, and the live way below is not used. Had the CHECK failed, the grader would have run live with the same body (`grade_live`, section 23.1), and the estimate of section 15 would have been redone before the freeze. A live grade is streamed, `async with client.messages.stream(**params) as stream: message = await stream.get_final_message()`, because anthropic 2.21.0 refuses a call that is not streamed when its `max_tokens` is above about 21,333 (`_calculate_nonstreaming_timeout` in its `_base_client.py` allows 10 minutes and expects an hour per 128,000 tokens), and the amendment allows up to 32,768. Live grades run at most 8 at a time, in the order of step 2, each through `acall_with_backoff` (section 20). Each attempt is reserved and settled as section 15 says, and the message is judged as in step 4, with one more try for a failed grade after the group's first pass.

```python
GRADE_SCHEMA = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "enum": ["correct", "incorrect", "declined"]},
        "reason": {"type": "string"},
    },
    "required": ["label", "reason"],
    "additionalProperties": False,
}
```

The text block is validated against this schema with pydantic: `parse_grade` raises `pydantic.ValidationError`, a subclass of `ValueError`, for a text that fails it, a text that is not JSON included. No system prompt, no sampling parameters, no `fallbacks`.

**Inputs:** the question, FinanceBench's answer, FinanceBench's justification (which may be empty), and the engine's visible answer, with any reasoning removed. The grader does not get the passages or the engine's name.

**Prompt.** `prompts/grader.txt` (UTF-8, `"\n"` line ends, one final `"\n"`, as `prompts/answer.txt`) is exactly this block, with `{question}`, `{gold_answer}`, `{justification}` and `{candidate}` filled in by splitting at the placeholders, as in section 9:

```text
You are grading an answer to a question about a company's financial filing.

You get the question, a reference answer written by a financial analyst, the analyst's note on how the reference answer was reached (it may be empty), and a candidate answer. Decide whether the candidate's final answer is correct.

Rules:
1. Judge the candidate's final answer against the reference answer. The reasoning, citations and style do not count, except to make clear what the final answer means.
2. Numbers: a number is correct if it is within 1% of the reference number, or equal to it after rounding to the reference's decimal places. Convert units before comparing: $1.2 billion equals $1,200 million, and 0.25 equals 25%. A wrong sign, unit, period or company makes it incorrect.
3. Words: an answer in words is correct if it states the facts of the reference answer and contradicts none of them. Extra details that are true are allowed. Leaving out a part that the question asks for makes it incorrect.
4. Yes or no: the yes or no must match the reference, and any reason given must not contradict it.
5. If the candidate says that the answer cannot be determined, or gives no answer, the label is "declined".
6. If the candidate gives two or more different final answers, it is incorrect.

Question:
{question}

Reference answer:
{gold_answer}

Analyst's note:
{justification}

Candidate answer:
{candidate}

Give the label "correct", "incorrect" or "declined", and a reason of one or two sentences.
```

**Procedure.**

1. Every `answered` row of every run needs a grade. Rows that are `refused`, `no_answer`, `error` or `not_run` are not graded.
2. **Order.** Group 1 holds the rows of the two runs of the main comparison, `single/nemotron-off` and `single/haiku-1`; group 2 holds every other row. The keys of each group, (setting, run, `financebench_id`), are sorted and then shuffled with a new `random.Random(20261215)`. Group 1 is graded first, with its two runs mixed together; group 2 starts after group 1, with its retry batch, has ended.
3. **Batches.** Each group is sent in batches of at most 100 requests, in its shuffled order: each batch takes the next requests not yet sent. Several batches may be in flight. Each of a batch's requests is reserved before the batch is created (section 15). If the sum of their bounds does not fit the budget (`Budget.fits`) while other batches are in flight, grading waits until one of them has ended and been settled, then tries again. If it does not fit with none in flight, the batch shrinks to the largest prefix of its requests whose bounds fit, and the requests it leaves out come first in the next batch. Only if not even one request fits does grading stop there: that request and every later one are not sent, their rows are `ungraded` with the failure `budget`, and the grading meta's `budget_stopped` is true (section 16). The same holds for the retry batch of step 4, which can be split in the same way. Each is polled every 60 s with `client.messages.batches.retrieve(batch_id)` until its `processing_status` is `ended`. Then `client.messages.batches.results(batch_id)` gives one entry per request, whose `result.type` is `succeeded` (with `result.message`), `errored`, `canceled` or `expired`. A request that has no entry there, or an entry of another type, counts as `errored`, with no usage, so that its reservation is settled at $0, and a WARNING names the batch and the request. The batch log, `results/grades/batches.jsonl` (for the development set `results/grades/dev/batches.jsonl`, below), gets one line per batch once it has ended, `{"batch_id": str, "custom_ids": [str, …], "created_utc": str, "ended_utc": str}`, the custom ids in the order sent and the times from `now()` just after `create` returned and just after `retrieve` gave `ended`.
4. **Failed grades.** A grade fails if its result is `errored`, `canceled` or `expired`, or if the message's `stop_reason` is `refusal` or `max_tokens`, its `model` is not the grader's (section 10.2), or its text fails the schema. When a group's batches have ended, its failed grades go once more, with the same requests, into a retry batch. A grade that fails again is `ungraded`. A `max_tokens` stop therefore gets one retry with the same `max_tokens` and is then `ungraded`; the number of such rows is reported.

The grader's tokens and cost are recorded and reported apart from the engines'.

**The command.** `python -m filings.grade --budget-usd L [--setting dev | --repeat]`:

- `--budget-usd` is a float and required (section 15). `--setting` takes only `dev`, and `--repeat` is a flag; the two exclude each other, and a command line with both exits with status 2 (argparse), before the lock is taken.
- `main` takes the API lock, then, without `--setting dev`, calls the gate and loads the questions with `load_test_questions` (section 14). It reads `[grader]` of `config/eval.toml`, `prompts/grader.txt` and the answer rows of section 16. Each request's `params` is `grader_request(render_grader_prompt(question, answer, justification, visible_answer), [grader].max_tokens)`, from the question, its reference answer and note, and the row's visible answer. It grades through `grade_all`, with `[grader].batch_size` and `poll_seconds`, and the client `Anthropic(max_retries=0)`. `grade_live` takes its place only through the amendment that the CHECK above calls for.
- **The test set** (no flag). The rows to grade are the `answered` rows of every `results/answers/single/<run>.jsonl` and `results/answers/shared/<run>.jsonl` whose key (setting, run, id) is not yet in `results/grades/grader.jsonl`. A grade in that file, `ungraded` included, is final, so a later run of the command grades only rows that are new, such as those of a `<run>-repeat` (section 13). It writes `grader.jsonl` again, with its earlier rows and the new ones in one sorted file (section 16), and `results/grades/grader-meta.json`, the meta of this run of the command.
- **`--repeat`**, the grader repeat of 11.4. The items are the blind sample, drawn from `grader.jsonl` as `filings.blind packet` draws it (11.3). Each is graded with the `params` of its first grade, under `custom_id(…, repeat=True)`; its key is that of the answer graded, so an item whose run is replaced by its repeat (section 13) has the repeat's name, as in `grader.jsonl`. The items not yet in `results/grades/grader-repeat.jsonl` are graded, and that file is written again in the same way, with `grader-repeat-meta.json`.
- **`--setting dev`**, the development set (section 21). There is no gate. The questions come from `load_dev_questions(Path("dev/questions.jsonl"), Path("dev/documents.json"))` and the rows from every `results/answers/dev/<run>.jsonl`. Every `answered` row is graded each time, because the second development pass replaces the first. It writes `results/grades/dev/grader.jsonl` (the same layout, with the setting `dev`), `grader-meta.json`, whose gate is `dev_info` (section 23.1), and the batch log `batches.jsonl` in that folder, and nothing else under `results/grades/`. The custom ids are `dev__<run>__<dev_id>`, all in group 2 of step 2, since group 1 holds only `single` runs.
- **Ledger and budget** are those of section 15 in every mode: the one ledger `results/spend.jsonl`, the keys `<custom_id>#<attempt>` (so `dev__…` on the development set and `r__…` for the repeat), and the limit min(T0 + L, 100). The development keys recur in the second pass, as section 15 allows.

### 11.2 Numeric checker

The checker is deterministic and uses no model. It applies to the 52 questions whose FinanceBench answer, stripped, matches `^\(?[-−]?\$?\d[\d,]*(?:\.\d+)?%?\)?$` (the list is in TESTING T11.5).

**Gold.**

- The sign is negative if the answer starts with `-` or `−`, or is in parentheses.
- `%` makes it a percent.
- The value is the digits without commas; d is the number of digits after the decimal point.
- **Question scale S:** `\bin\s+USD\s+(thousands?|millions?|billions?)\b` (case ignored) gives 10^3, 10^6 or 10^9; no match gives 1. Percent golds use S = 1.
- G = sign × value × S.

**Candidate.** F = `final_answer` of the visible answer.

- `None` gives `unparsed`. A declined F (section 10.3) gives `declined`.
- So an answer without a final-answer line, whose F is `None`, is `unparsed`. The agreement below leaves it out and counts it among the rows left out (`unparsed` in section 17), so it is never a disagreement, and the sensitivity "numeric checker" keeps the grader's label for it (section 13). The grader reads the visible answer, not F, and grades such an answer as it is written. At M5, Nemotron left out the line in 7 answers, 5 without reasoning and 2 with it, and the grader graded all 7 `correct` (LOG, 2026-12-18, "Development runs", parts b and c).
- Otherwise F is split at whitespace into words. From both ends of each word, the characters `"`, `'`, `*`, `_`, `“`, `”`, `‘` and `’` are stripped, and from its end also `.`, `,`, `;`, `:`, `!` and `?`, until none is left.
- A word is a number if it fully matches `\(?(?P<s1>[-−])?\$?(?P<s2>[-−])?(?P<num>\d{1,3}(?:,\d{3})+|\d+)(?P<frac>\.\d+)?(?P<suf>%|bn)?\)?` (case ignored), with the parentheses either both present or both absent. So `Q4`, `FY2022`, `9X's` and `$2,468M` are not numbers.
- A number is negative if `s1` or `s2` matched, or if it is in parentheses.
- The next word, stripped the same way and lowercased, is its scale word if it is one of `%`, `percent`, `thousand(s)`, `million(s)`, `billion(s)`, `bn` and `trillion(s)`. A number with the suffix `%` or `bn` takes no scale word: its suffix is its scale, and the next word is not read, so `5% million` is 5 percent and `5bn million` is 5 × 10^9.
- A number is a bare year, and is skipped, if it is an integer from 1900 to 2100 with no comma, sign, `$`, suffix or scale word. Parentheses alone do not stop it: `(2022)` is a bare year, while `(2,022)`, `(2022) million` and `($2022)` are not. `$(2022)` is not a number at all, since the pattern puts `(` before `$`. The first number that is not a bare year is the candidate number. If there is none, the label is `unparsed`.
- **Value.** v = sign × num.frac × the multiplier of the scale (thousand 10^3, million 10^6, billion and bn 10^9, trillion 10^12; `%` and `percent` make it a percent).

**Values tried:**

- With a scale word (thousand to trillion), or as a percent: v.
- Otherwise: both v and v × S, since the answer may follow the question's unit as the prompt asks, or give the full amount.
- When exactly one of gold and candidate is a percent, 100 · x and x / 100 are also tried for each value x above.

**Rule.** The answer is `correct` if any value x tried has |x − G| ≤ max(0.5 × 10^(−d) × S, 0.01 × |G|). Otherwise it is `incorrect`. The tolerance is the grader's rule 2: equal after rounding to the gold's decimals, or within 1 %.

**Agreement reported**, per run and pooled (`grader_checks` of section 17): the checker's label against the grader's label, on rows where both gave correct, incorrect or declined. The rows left out (checker `unparsed`, grader `ungraded`) are counted. Agreement is a percent with a Wilson interval, and Cohen's kappa over the three labels: kappa = (p_o − p_e) / (1 − p_e), with p_o the share of rows where the two labels agree and p_e the sum, over the labels, of the product of the two raters' shares of that label. Kappa is undefined when p_e = 1, which happens when both raters give every row one and the same label: `cohen_kappa` then raises `ValueError`, and the results write `null`. Every disagreement is listed in the results.

### 11.3 Blind labels by the owner

This is a to-do. The labels are not a precondition of the verdict: without them the verdict is published as provisional (section 13).

**Sample.** `draw_sample` draws 2m + 30 answers of the `single` setting with one generator, `rng = random.Random(20261216)`. An id "has a grader label" in a run when the grader gave it `correct`, `incorrect` or `declined` there.

1. **Discordant pairs.** D is the sorted list of ids that have a grader label in both `nemotron-off` and `haiku-1`, and are `correct` in exactly one of the two. `rng.sample(D, m)` draws m = min(15, len(D)) ids. Both answers of each drawn id are items, `nemotron-off` first: 2m items, 30 when D holds at least 15 ids.
2. **Stratified.** Then, for each run in the order `nemotron-off`, `nemotron-on`, `haiku-1`, `haiku-2`, `sonnet` (a run dropped under section 15 has no grades and is skipped), and each question type in sorted order (`domain-relevant`, `metrics-generated`, `novel-generated`): `rng.sample(pool, 2)`, where pool is the sorted ids of that type that have a grader label in that run and were not drawn for that run in step 1. 30 items. A pool of fewer than 2 ids makes `draw_sample` raise `ValueError`, naming the run and the type.

Each item is a tuple (part, run, id), with part `"discordant"` or `"stratified"`, in the order drawn. Ids sort as strings. When a main run has been replaced by its repeat (section 13), the repeat's answers and labels stand in for it under the run's name, and the draw waits until both main runs are final. A main run is **replaced** when its repeat, `<run>-repeat`, which is made only for a failed run, stands in for it by the rule of section 13: once `results/answers/single/<run>-repeat.jsonl` exists and every `answered` row of it has a grade in `grader.jsonl`. Until then the run in use is the run itself.

A main run is **final** when the run in use, the run itself or the repeat that replaced it, has a grade in `grader.jsonl` for every `answered` row of its answer file and did not fail (section 13: more than 5 rows `error`, `not_run` or `ungraded`). Until both main runs are final, `filings.blind packet` and `filings.grade --repeat`, which draws the same sample (11.4), raise `RuntimeError`, naming the run they wait for (`nemotron-off` when both wait) and why:

- its answer rows are missing: the message names `results/answers/single/<run>.jsonl`;
- some of its `answered` rows have no grade;
- it failed, and its repeat is not graded in full yet or not made: the message names the repeat and has the words `not graded in full yet`;
- it was replaced, and its repeat failed too: the message names the repeat and has the words `failed too`. Section 13 then reports no verdict, and the owner is never asked to label a packet for a comparison that has none.

When a run has several of these reasons at once, the message gives the first of them in the order of this list. The last applies only to a run that was replaced, and the other three only to one that was not, and a run without answer rows has no row for the second or the third, so only the second and the third can hold together: a run with `answered` rows that have no grade, and more than 5 rows `error`, `not_run` or `ungraded` already, gets the second, and its message does not have the words `not graded in full yet`.

While `results/grades/grader.jsonl` does not exist, no main run is final: both commands then raise this `RuntimeError`, naming that file, before any of the reasons above, and not `FileNotFoundError`.

**Packet.** `python -m filings.blind packet` calls `write_packet(sample, answers, Path("private/blind"))` (section 23.1), which writes `packet.csv` and `key.json` there (git-ignored). For each item's run and id, `answers[(run, id)]` is a dict with exactly four keys, all strings: `question`, `answer` (the reference answer), `justification` (the analyst's note, `""` when there is none) and `visible_answer` (the candidate's visible answer).

- **Item numbers.** `order = list(range(2m + 30))`, shuffled with `random.Random(20261217).shuffle`. Item k, from 1 to 2m + 30, is the drawn item at position `order[k - 1]`.
- **`packet.csv`** is UTF-8, written by `csv.writer` with its default dialect: commas, `"` quotes only where a field needs them, and `\r\n` line ends. Its first line is exactly `item,question,reference_answer,analyst_note,candidate_answer,label,note`. Then comes one row per item, in item order: k, the item's `question`, `answer`, `justification` and `visible_answer`, and two empty fields for the owner's label and note.
- **`key.json`** is one JSON object that maps each item number, as a string, to the item's (part, run, id) as a list, in item order: `{"1": ["discordant", "haiku-1", "q122"], "2": […], …}`.

The packet shows no run or engine name, no part and no grader label. Only the scoring command reads `key.json`.

**Score.** `python -m filings.blind score` reads `private/blind/key.json`, the owner's `private/blind/packet.csv`, `results/grades/grader.jsonl` and the answer rows of the `single` runs, every `results/answers/single/<run>.jsonl`, and writes `results/grades/blind-summary.json` (section 23.1: `read_labels` and `blind_summary`). Of the answer rows it uses only those of the main runs' repeats, which tell whether a repeat replaced its run (above).

- **The owner's labels.** `packet.csv` is read with `csv.DictReader`, decoded as `utf-8-sig`, so that a byte-order mark that a spreadsheet adds is skipped. Its rows may come in any order. Each item number of `key.json` must have exactly one row, and each row's `item` must be one of them: a missing, repeated or unknown item number raises `ValueError`, naming it. A label is read stripped of surrounding whitespace and in lower case, and must then be `correct`, `incorrect` or `declined`; an empty label, or any other, raises `ValueError`, naming the item. The `note` column and the texts are not read.
- **The grader's labels.** An item's grader label is the `label` of its run and id in the `single` setting of `grader.jsonl`, taken as the draw takes it: from the repeat's rows when the run is replaced. An item whose grader label is missing, or is not `correct`, `incorrect` or `declined`, raises `ValueError`, naming the item.
- **A cell** of agreement, over a set of items, has exactly the keys `value` (agree / n, a fraction), `ci95` (`wilson(agree, n)` of section 13, as a list), `agree`, the number of items whose two labels are equal, and `n`, the number of items, both ints; and `kappa`, `cohen_kappa(<the grader's labels>, <the owner's labels>, ["correct", "incorrect", "declined"])`, or `null` when every label of both lists is one and the same label, where p_e = 1 and kappa is undefined (section 11.2).

`blind-summary.json` has exactly these keys. Its layout, with every figure `null`:

```json
{
  "meta": {"command": ["filings.blind", "score"], "…": "…"},
  "runs": {
    "nemotron-off": {
      "discordant": {"value": null, "ci95": [null, null], "agree": null, "n": null, "kappa": null},
      "stratified": {"…": "…"},
      "all": {"…": "…"}
    },
    "nemotron-on": {"discordant": null, "stratified": {"…": "…"}, "all": {"…": "…"}}
  },
  "pooled": {"discordant": {"…": "…"}, "stratified": {"…": "…"}, "all": {"…": "…"}},
  "disagreements": [
    {"item": 7, "part": "stratified", "run": "sonnet", "id": "financebench_id_99901", "grader": "correct", "owner": "incorrect"}
  ]
}
```

- `meta` is that of section 16 for the `score` command.
- `runs` holds the runs that have items, in the order of the draw: `nemotron-off`, `nemotron-on`, `haiku-1`, `haiku-2`, `sonnet`. Each has exactly the keys `discordant`, `stratified` and `all`: the cell of its items of that part, `null` for a part without items (`nemotron-on` has no discordant item), and the cell of all its items.
- `pooled` has the same three keys, over the items of all the runs.
- `disagreements` lists each item whose two labels differ, in item order, with exactly the keys shown; `item` is an int. The file holds no question, answer or note.

**Where it is read.** `filings.summary` takes `grader_checks.blind_agreement` (section 17) from `pooled.all`: its `value`, `ci95`, `agree` and `n`. The blind check of the grader rule (section 13) takes k_a and n_a from `runs.nemotron-off.all` and k_b and n_b from `runs.haiku-1.all`. While the file does not exist, the owner's labels do not exist for sections 13 and 17: `blind_agreement` is `null`, and `final_verdict` gets `blind_labels` false.

If the labels are never made, README says: "The grader was checked against the deterministic numeric checker on the 52 single-number questions only. The planned blind check of answers by a person was not done, so the grader is not validated on the other questions." No blind figure then appears anywhere, and the verdict is marked provisional (section 13).

### 11.4 Grader repeat

The answers of the blind sample (11.3) are graded a second time after the first pass, with the same requests, by `python -m filings.grade --repeat --budget-usd L` (11.1), once the sample can be drawn. The number of labels that change is reported, out of the sample's size. The first pass's labels are used everywhere else.

## 12. Metrics

### 12.1 Accuracy

Per run, accuracy is correct / 150. Everything else counts as not correct: the labels incorrect, declined and `ungraded`, and the rows that are `refused`, `no_answer`, `error` or `not_run`. Section 13 sets other rules for the main comparison's verdict only.

It is reported overall; per document type (`10k` 112, `10q` 15, `8k` 9, `Earnings` 14); per question type (50 each); and for the 10-K subset on its own. The declined and refused rates are reported separately, and so are the numbers of `no_answer`, `error`, `not_run` and `ungraded` rows.

### 12.2 Retrieval

Retrieval is reported per setting; the engines do not change it.

- **Gold pages** of a question: `Question.gold_pages`, one (document, page) per evidence item, duplicates kept (section 3.1). For FinanceBench that is (`doc_name`, `evidence_page_num` + 1); two questions have two items on one page.
- **Retrieved pages** of a ranked chunk list: (`doc_id`, page) of each chunk, in rank order.
- **Page recall@k** of a question: the number of evidence items whose page is among the first k retrieved chunks, divided by the number of evidence items. It is reported as the mean over the 150 questions, for k = 1, 3, 5 and 10, for the fused list and for the vector and full-text lists alone.
- **MRR@10:** the mean over questions of 1 / (rank of the first of the first 10 chunks that lies on a gold page), or 0 if none does.

**Known limitation: facts on more than one page.** A gold page is a page that the evidence names, not every page that holds the fact. Filings print some figures more than once, so a chunk that holds the fact on a page the evidence does not name counts as a miss, and page recall and MRR can count as missed a fact that was found. Citation correctness (12.3) counts a citation of such a passage as not correct in the same way. The development set shows it: some of its quoted rows and facts are printed again, with the same figures, on pages that their items do not list, such as the $5.9 billion that Cerner contributed to Oracle's revenues, on pages 45 and 82 of `ORACLE_2023_10K`, and Intel's revenue outlook of $11.5 to 12.5 billion, on pages 1 and 3 of `INTEL_2023Q1_EARNINGS`. The test set's gold pages come from FinanceBench's evidence in the same way, and the same can happen there; it is not measured. Neither set's evidence is extended to such pages (section 21).

### 12.3 Citation correctness

An answer's citation is correct if at least one cited passage lies on a gold page (same document and page).

The rate is reported per run over the `answered` rows whose final answer is not declined, with that denominator stated. Also reported: the share of those answers with no valid citation, and the rate among correct answers.

### 12.4 Latency

Per request, two times in seconds: from send to the first answer token (TTFA), and from send to the end (total).

The first answer token:

- **Claude:** as in section 10.2.
- **Nemotron, reasoning off:** the first streamed content with non-whitespace text.
- **Nemotron, reasoning on:** the first streamed chunk after which the completion so far contains `</think>` followed by non-whitespace text.

Reported: p50 and p90 by nearest rank (the value at position ⌈p · n / 100⌉ of the sorted list, counted from 1), over the requests that succeeded and have both times, with n. A request **succeeded** when its row's status is `answered`, `refused` or `no_answer` (section 10.3): it was sent and did not end in error.

With 8 requests in flight, the times include waiting inside the server (vLLM) or at the API (Claude). Nemotron's times are taken on the GPU host over the loopback address, Claude's on the Mac over the internet (section 0): they are reported side by side, with where each was taken, and not compared by any test.

The first requests of the first run with `top_p` in a server process, `single/nemotron-on` at M8, also carry the time vLLM takes to compile its top-p kernels, about 2 s at M5 (section 10.1). That is a known effect, kept in the times. README states it, without a figure, in its text outside the results block (section 17, PLAN M10).

### 12.5 Tokens

The mean input and output tokens per request, each over the requests that succeeded (section 12.4) whose row gives that count:

- **Claude:** `usage.input_tokens` and `usage.output_tokens`, thinking included.
- **Nemotron:** `prompt_tokens` and `completion_tokens`, reasoning included.

### 12.6 Cost per 1,000 questions

**Claude.**

- An attempt costs `claude_request_usd` of the usage it reported: its input, output, cache-read and cache-write tokens, each at its price in section 1 (no cache tokens are expected). The cache writes are split by duration as `usage.cache_creation` gives them, `ephemeral_5m_input_tokens` and `ephemeral_1h_input_tokens`; a usage without that breakdown has all its `cache_creation_input_tokens` priced as 5-minute writes. The prices are those of the model the request named, whatever `model` the response gives: an attempt that fails as `model_mismatch` is settled at the requested model's price, the batch price for a batch grade.
- The Haiku rate card is chosen per attempt by its prompt tokens, which are its input, cache-read and cache-write tokens together: up to 100,000 gives the lower prices.
- A request costs the sum of its attempts (section 15). That is its row's `cost_usd`.
- Cost per 1,000 = the mean request cost over the requests that succeeded (section 12.4) × 1,000, at list price, retried attempts included.
- A Batch API line = the same × 0.5. It is computed, not run.

**Nemotron.** The wall-clock hours of the run, from the first request sent to the last response ended, × $0.8048 ÷ the number of questions × 1,000.

- The hours are `wall_seconds` ÷ 3,600, from the run's `results/answers/<setting>/<run>-meta.json`, where `collect` writes them (section 16). The summary takes them from that committed file, never from the files of the GPU session under `data/runs/`, so the figure is the same on any machine that has `results/`. A `wall_seconds` of `null` gives a cost of `null`, and so do a meta file that does not exist and one without the key `wall_seconds`. In each of the three cases the summary logs a WARNING on the logger `filings.summary`, `<path> gives no wall_seconds: the GPU cost of the run is null`, where `<path>` is the meta's path from the repository root, such as `results/answers/single/nemotron-off-meta.json`.

- This assumes the GPU is busy the whole time at 8 requests in flight.
- The GPU runs at stock clocks, which are not locked (section 10.1); the throughput, and so the cost, is that of those clocks during the run.
- It leaves out server start-up, idle time, storage and data transfer.

**Grader.** Reported separately, in total and per graded answer, at the batch price it was paid.

## 13. Statistics and decision rule

**Interval of an accuracy.** Wilson 95 %, z = 1.959963984540054.

**Main comparison.** `single/nemotron-off` minus `single/haiku-1`, paired by question. With a_i and b_i in {0, 1} the correct indicators, the difference in points is d = 100 × (mean(a) − mean(b)).

**Its 95 % intervals.** Two intervals, both on the 150 pairs after imputation (below):

- **Bootstrap.** The paired bootstrap percentile interval [L_b, U_b]:

  ```python
  rng = numpy.random.Generator(numpy.random.PCG64(20261215))
  idx = rng.integers(0, 150, size=(100_000, 150))  # one call, int64
  d_j = 100 * (a[idx].sum(axis=1) - b[idx].sum(axis=1)) / 150
  L, U = numpy.quantile(d_j, [0.025, 0.975], method="linear")
  ```

- **Tango.** The score interval [L_t, U_t] for a paired difference of proportions (Tango, Statistics in Medicine 17, 1998). With n = 150, n10 the questions where only Nemotron is correct and n01 those where only Haiku is, and Δ the difference as a fraction:
  - Z(Δ) = (n10 − n01 − nΔ) / √(n · (2q + Δ(1 − Δ))),
  - where q = (√(k₁² − 4·k₂·k₀) − k₁) / (2·k₂) is the restricted maximum-likelihood estimate of P(only Haiku correct), with k₂ = 2n, k₁ = −(n10 + n01) + Δ(2n − n10 + n01) and k₀ = −n01 · Δ(1 − Δ).
  - The interval is every Δ with |Z(Δ)| ≤ z. Z falls as Δ rises, so L_t solves Z = z on [−1, Δ̂] and U_t solves Z = −z on [Δ̂, 1], where Δ̂ = (n10 − n01) / n; a bound with no solution is −1 or 1. Both are found by bisection to 1e-12 and reported in points.
  - When n10 = n01 = 0 the interval is ±z² / (n + z²).

**Exact McNemar**, for information only (the verdict uses the intervals), on the 150 pairs of the primary imputation (below): with b = Nemotron right and Haiku wrong, and c = the reverse, p = min(1, 2 × Σ_{i=0}^{min(b, c)} C(b + c, i) / 2^(b + c)), and p = 1 when b + c = 0.

**Imputation for the verdict.** In the main comparison only, a row with no usable grade is filled in by one of three rules. The primary rule fills it in against Nemotron. The rule favouring Nemotron fills it in the other way; `inferior` is reported only if it holds under both (below). "Refusals count" gives a sensitivity verdict:

| Row | Primary | Favouring Nemotron | Sensitivity "refusals count" |
|---|---|---|---|
| `haiku-1`: `error`, `not_run` or `ungraded` | correct | not correct | correct |
| `haiku-1`: `refused` | correct | not correct | not correct |
| `haiku-1`: `no_answer` (no visible text, as when the output tokens run out while thinking) | correct | not correct | not correct |
| `nemotron-off`: `error`, `no_answer`, `not_run` or `ungraded` | not correct | correct | not correct |

`nemotron-off` rows are never `refused`, since only Claude refuses (section 10.3), so the table has no rule for one: `impute` raises `ValueError` for a `refused` row of `nemotron-off`.

The number of rows imputed in each way is reported next to each verdict. The primary rule makes "passes" hard to reach, but it also lowers U, which makes "inferior" easier to reach; and the 5-row limit below does not cap Haiku's `refused` and `no_answer` rows. That is why `inferior` also needs the rule favouring Nemotron.

**Failed main run.** A run of the main comparison fails if more than 5 of its 150 rows are `error`, `not_run` or `ungraded` once its grading, with the grading retry, has ended.

- No verdict is reported from a failed run.
- The failed run is repeated once, in full, as `nemotron-off-repeat` or `haiku-1-repeat`: the same packet (section 14), settings and grading. The main comparison then uses the repeat in place of the failed run, and the verdict says that it comes from a repeat. The failed run is kept and reported next to it.
- **When the repeat stands in.** The repeat takes the failed run's place only once every `answered` row of the repeat has a grade in `grader.jsonl`. Until then the failed run is the run in use, in the main comparison and in the other comparisons, so the verdict is `no verdict` (below), worded with the failed run alone. Once the repeat stands in, the run is final (section 11.3) only if the repeat did not fail; if it failed too, the verdict is `no verdict` as well, and the blind packet is not drawn.
- If the repeat fails too, no verdict is reported.
- **`haiku-1`** is repeated on the Mac at once, within the budget (section 15).
- **`nemotron-off`**: a failure that is known when the run is collected (more than 5 rows `error` or `not_run`) is repeated in the same GPU session if the stop line leaves time, before any run not yet started, and `nemotron-off-2` is then dropped. Otherwise, and for a failure found only at grading, the repeat needs a third GPU session of at most 1 hour (PLAN): `hostrun --verify-host`, the same server command and the same packet.
- **Which labels.** Once a repeat stands in for its run, everything that this section and section 11.3 say of that run uses the repeat's labels: the verdict, the grader rule below, the other comparisons, and the blind draw. The blind packet is drawn only when the two runs of the main comparison are final (section 11.3): for a failed run, only once its repeat stands in, and never when the repeat failed too.

**Verdict of the intervals**, with a margin of 10 points:

| Verdict | Condition |
|---|---|
| passes | L_b > −10 and L_t > −10 |
| inferior | U_b < −10 and U_t < −10 |
| inconclusive | otherwise |

"Inferior" means that Nemotron is worse by more than the margin. It is not "failed to show non-inferiority", which is "inconclusive".

**The grader rule.** For each of two checks, the grader's agreement on `nemotron-off` and on `haiku-1` is compared:

- **the numeric checker** (section 11.2): the rows of the 52 questions where both gave a label;
- **the owner's blind labels** (section 11.3): all items of each run.

With k_a agreements in n_a items on `nemotron-off` and k_b in n_b on `haiku-1`, p_a = k_a / n_a, p_b = k_b / n_b, d = p_a − p_b, and (l_a, u_a) and (l_b, u_b) the Wilson intervals of p_a and p_b (z above), the Newcombe 95 % interval of d (hybrid score, method 10; Newcombe, Statistics in Medicine 17, 1998) is:

- L = d − √((p_a − l_a)² + (u_b − p_b)²);
- U = d + √((u_a − p_a)² + (p_b − l_b)²).

d, L and U are reported in points (× 100) for each check that has items on both runs. The interval **excludes 0** when L > 0 or U < 0. With about 21 blind items a run and the same true agreement on both runs, a fixed gap of more than 10 points would be crossed by chance 19 to 27 % of the time, for agreements of 90 to 85 %; the interval excludes 0 by chance 2 to 4 % of the time there (both computed exactly over the binomial distributions, LOG).

**The verdict reported** is decided in this order:

1. **No verdict** if a run of the main comparison failed and its repeat did not settle it (above).
2. **Inconclusive (grader)** if the interval of either check excludes 0.
3. Otherwise, from the verdicts of the intervals under the primary imputation and under the imputation favouring Nemotron:
   - **passes** if the primary one is `passes`;
   - **inferior** if both are `inferior`;
   - **inconclusive** otherwise.

A check whose |d| is more than 10 points while its interval includes 0 does not change the verdict; it is disclosed next to it, with its interval (wording below). Nothing is disclosed with `no verdict`.

If the owner's blind labels do not exist, a verdict of `passes`, `inferior` or `inconclusive` is **provisional**: it is reported with "Provisional: grader not validated on non-numeric questions." in front. `No verdict` and `inconclusive (grader)` are never marked provisional, since neither rests on the grader being right.

**Wording**, with every bound, and every d, given to one decimal by `filings.summary.points` (23.1): as `format(x, ".1f")` writes it, except that a value it writes as `-0.0`, such as −0.04 points, is written `0.0`. Each names both configurations. On the website and in README, the plain wording of `inferior` is "Nemotron is worse by more than 10 points", which is how its text begins:

| Verdict | Wording |
|---|---|
| passes | "Non-inferior within 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is at most 10 points less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens). 95 % intervals of the difference: [L_b, U_b] points (bootstrap), [L_t, U_t] points (Tango)." |
| inferior | "Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by more than the margin, also when every missing answer counts in Nemotron's favour. 95 % intervals of the difference: [L_b, U_b] points (bootstrap), [L_t, U_t] points (Tango); with missing answers in Nemotron's favour, [L_b′, U_b′] and [L_t′, U_t′] points." |
| inconclusive | "Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference, [L_b, U_b] points (bootstrap) and [L_t, U_t] points (Tango), do not both lie above −10 or both below it." |
| inconclusive, when the primary verdict is `inferior` | "Inconclusive: for Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 against Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) on these 150 questions, the 95 % intervals of the difference lie below −10 when missing answers count against Nemotron ([L_b, U_b] and [L_t, U_t] points), but not when they count in its favour ([L_b′, U_b′] and [L_t′, U_t′] points)." |
| inconclusive (grader) | "Inconclusive (grader): the grader's agreement with [the numeric checker or the owner's labels: the check whose interval excludes 0, the numeric checker if both do] differs by [d] points between Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) and Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens); its 95 % interval, [L, U] points, excludes 0." |
| no verdict | "No verdict: [run] has [k] rows that are errors, not run or ungraded, more than the 5 allowed[, and so does its repeat]." |

A verdict from a repeat run has " (from the repeat run [run]-repeat)" just before the full stop that ends its wording, once for each repeat used, `nemotron-off-repeat` first: "… [L_t, U_t] points (Tango) (from the repeat run haiku-1-repeat)." `No verdict` never has it: its wording names the failed run, and says when the repeat failed too. A disclosed check adds, after the verdict: " The grader's agreement with [the numeric checker or the owner's labels] differs by [d] points between the two configurations; its 95 % interval, [L, U] points, includes 0."

In "differs by [d] points", here and in the wording of `inconclusive (grader)`, [d] is the d of the grader rule, in points and signed: the grader's agreement with the check on `nemotron-off` minus that on `haiku-1`, so it is negative when the grader agrees with the check less often on Nemotron's answers than on Haiku's.

In `no verdict`, [run] is the failed run, `nemotron-off` or `haiku-1`, never its repeat, and [k] is its own number of such rows; ", and so does its repeat" is there when its repeat is in use and failed too. When both runs failed, the text has a clause for each, `nemotron-off` first, joined by "; ": "No verdict: nemotron-off has 6 rows that are errors, not run or ungraded, more than the 5 allowed; haiku-1 has 7 rows that are errors, not run or ungraded, more than the 5 allowed, and so does its repeat."

**Sensitivity verdicts**, by the same intervals and table, are reported next to the verdict and never in its place. Each is `inferior` only if the same labels under the imputation favouring Nemotron also give `inferior`, and `inconclusive` otherwise:

- **"refusals count"**: the imputation's sensitivity column;
- **"numeric checker"**: on the 52 single-number questions, the checker's label replaces the grader's wherever the checker gave `correct`, `incorrect` or `declined` (an `unparsed` row keeps the grader's label), with the primary imputation.

**Other comparisons** get an interval by the same bootstrap and no verdict:

- `nemotron-on` − `haiku-1`, `sonnet` − `haiku-1`, `nemotron-on` − `nemotron-off`;
- `haiku-2` − `haiku-1`, with the number of questions whose correct or not-correct status differs (flips);
- `nemotron-off-2` − `nemotron-off`, with its flips, as for Haiku; it is not made in the cases below;
- `shared/nemotron-off` − `shared/haiku`;
- the main comparison within each document type and question type. These are descriptive, and their intervals are wide.

They pair the correct indicators of section 12.1, with no imputation. Each takes the bootstrap above with n, its number of pairs, in place of 150 (`rng.integers(0, n, size=(100_000, n))`, and the sums divided by n), and with a generator of its own, made from the same seed.

**`nemotron-off-2` − `nemotron-off`** pairs two runs of the same requests in one server process (section 15, step 7), so its flips count what changes within one process, not between server starts (section 0, "Repeats"). It is not made, and its figures are `null` (section 17), when `nemotron-off-2` was not made: when it was dropped for a repeat of `nemotron-off` in the same session (above), not started before the stop line, or dropped under section 15. Nor is it made once `nemotron-off-repeat` stands in for `nemotron-off`. When `nemotron-off-2` was made, that repeat can only come from a third GPU session, after a failure found only at grading (above), so from another server process: its flips against `nemotron-off-2` would add the differences between server starts. Until the repeat stands in, the pair uses the failed `nemotron-off`, the run in use, as the other comparisons do. In every case it keeps its place in section 17's list, and its names, `nemotron-off-2` and `nemotron-off`.

Cost and latency are reported with their definitions, and no test is run on them.

## 14. Freeze

**The freeze commit.** Before any retrieval or answer run touches a FinanceBench question, one commit adds `config/freeze.json` and `docs/amendments.json` (an empty list). That commit is the freeze commit F. It is the only commit in `git log --format=%H -- config/freeze.json`: the file is never changed afterwards. LOG records F.

**`config/freeze.json`** is written by `python -m filings.freeze --write --host-record data/host/host-record.json` (PLAN M6), with `json.dumps(obj, indent=2)` in the order below and a final `"\n"`, and is never changed afterwards. It is one JSON object with exactly these keys. Every SHA-256 is 64 lowercase hex characters, of a file's bytes:

| Key | Type | Value |
|---|---|---|
| `schema` | string | `"filings-rag-mcp/freeze/1"` |
| `frozen_utc` | string | the time of the freeze, `YYYY-MM-DDTHH:MM:SSZ` |
| `dataset` | object | `repo`, `revision`, `file` (its path from the repository root), `sha256` and `question_list_sha256`, as section 1 gives them |
| `pdfs` | object | `repo` and `commit` of the FinanceBench PDFs |
| `embedding` | object | `repo` and `revision` of the embedding model |
| `mac_files` | object | path → SHA-256, for exactly these ten files (`filings.freeze.MAC_FILES`): `config/eval.toml`, `dev/questions.jsonl`, `pins/bge-base-en-v1.5.sha256`, `pins/dev.sha256`, `pins/financebench.sha256`, `pins/nemotron-nano-9b-v2-fp8.sha256`, `prompts/answer.txt`, `prompts/grader.txt`, `pyproject.toml` and `uv.lock` |
| `host` | object | what only the GPU host can check. `model`: `repo`, `revision`, `dir` (the model folder; `~` is the host's home) and `pins` (the pins file that lists the SHA-256 of each model file, DATA "Nemotron on the GPU host"). `vllm`: `version`, `env` (the environment's folder) and `pip_freeze_sha256`, the SHA-256 of the bytes that `uv pip freeze --python <env>/bin/python` prints, as recorded at the first GPU session (PLAN M5) |

The pins files list every file of the PDFs, the embedding model and Nemotron, so their hashes pin those files. The vLLM serve command of section 10.1, the GPU clock policy (`stock`: every clock lock is reset before each session, and nothing changes the clocks during it) and every other setting are in `config/eval.toml`, which `mac_files` pins. An example, with made-up hashes:

```json
{
  "schema": "filings-rag-mcp/freeze/1",
  "frozen_utc": "2027-01-04T15:00:00Z",
  "dataset": {
    "repo": "PatronusAI/financebench",
    "revision": "e04404e3a97f69f79c14d42f24981a1c9c3bcd18",
    "file": "data/financebench/financebench_merged.jsonl",
    "sha256": "1111111111111111111111111111111111111111111111111111111111111111",
    "question_list_sha256": "2222222222222222222222222222222222222222222222222222222222222222"
  },
  "pdfs": {
    "repo": "patronus-ai/financebench",
    "commit": "cc39aeb4afdf33909ee1412188bf89035950c2eb"
  },
  "embedding": {
    "repo": "BAAI/bge-base-en-v1.5",
    "revision": "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
  },
  "mac_files": {
    "config/eval.toml": "3333333333333333333333333333333333333333333333333333333333333333",
    "dev/questions.jsonl": "4444444444444444444444444444444444444444444444444444444444444444",
    "pins/bge-base-en-v1.5.sha256": "5555555555555555555555555555555555555555555555555555555555555555",
    "pins/dev.sha256": "6666666666666666666666666666666666666666666666666666666666666666",
    "pins/financebench.sha256": "7777777777777777777777777777777777777777777777777777777777777777",
    "pins/nemotron-nano-9b-v2-fp8.sha256": "8888888888888888888888888888888888888888888888888888888888888888",
    "prompts/answer.txt": "9999999999999999999999999999999999999999999999999999999999999999",
    "prompts/grader.txt": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
    "pyproject.toml": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
    "uv.lock": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc"
  },
  "host": {
    "model": {
      "repo": "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8",
      "revision": "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0",
      "dir": "~/work/models/nemotron-nano-9b-v2-fp8",
      "pins": "pins/nemotron-nano-9b-v2-fp8.sha256"
    },
    "vllm": {
      "version": "0.35.0",
      "env": "~/work/llm-envs/vllm-0.35.0",
      "pip_freeze_sha256": "dddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddddd"
    }
  }
}
```

**Writing it.** `filings.freeze.build_freeze(repo, dataset, host_record, frozen_utc)` builds it from `config/eval.toml` (23.3), the files and the host record of the first GPU session (`data/host/host-record.json`, below):

- `dataset`: `repo`, `revision` and `file` from `[sources]`; `sha256` and `question_list_sha256` computed from the file, which must equal `[sources]`'s;
- `pdfs` from `[sources]`, and `embedding` from `[embed]` (`model`, `revision`);
- `mac_files`: the ten files hashed;
- `host.model` from `[vllm]` (`model_repo`, `model_revision`, `model_dir`, `model_pins`); `host.vllm.version` and `env` from `[vllm]`, and `pip_freeze_sha256` from the record.

It raises `FreezeError`, naming the file, if one of the ten files or the dataset is missing, if a computed dataset hash differs from `[sources]`, if the record's `pins_sha256` differs from the SHA-256 of the pins file in the repository, or if the record's `vllm_version` differs from `[vllm].version` (T14.13). Its `rule` is `"dataset"` for the dataset, missing or with a hash that differs, as in `load_test_questions`, and `"2"`, that of the files checked on the Mac, for the rest: a missing file of the ten, and a record that differs from the pins file or from `[vllm].version`.

`config/eval.toml` holds every setting of sections 3 to 15, with the values this document gives:

- the pins of the question file and the PDFs (section 1), and the repository, revision, folder and pins file of Nemotron and the folder of the vLLM environment on the GPU host;
- the parser and its version;
- chunk size and stride, and the header format;
- the embedding model, query instruction, threads and batch size;
- depth 50, RRF k = 60 and 10 passages;
- the full-text configuration (`english`) and rank normalisation (1);
- the vLLM command and, for each run, the model id, request settings, max tokens and concurrency;
- the grader's model, effort and max tokens;
- prices with their dates, and the GPU price with its date;
- the margin, z, B and every seed (11.1, 11.3, 13, 18).

T14.4 checks that its values equal this document's.

**Frozen paths:** `filings/`, `prompts/`, `config/`, `scripts/`, `uv.lock` and `pyproject.toml`. Excluded: the website export, `export/`, and its tests, `tests/export/` (section 18). The export only reads `results/` and writes the site data; nothing in the frozen paths imports it (TESTING H6); adding or changing it needs no amendment.

**The gate.** `filings.freeze.gate(repo)` raises `FreezeError` unless all of these hold. It checks them in order and raises at the first that fails. `FreezeError` has the attributes `rule` (`"1"` to `"5"`, or `"dataset"` below), `path` (the file concerned, or `None`), and a message that says how to fix it.

1. `config/freeze.json` exists and has the keys and types above; F is an ancestor of HEAD; F is the only commit that touches the file.
2. **The hashes checked on the Mac.** Each file of `mac_files` hashes in the working tree as `mac_files` says. For a file that an amendment lists, the SHA-256 of the latest amendment that lists it is used instead (`null`: the file must not exist).
3. Every path in `git diff --name-only F HEAD -- <frozen paths>` is listed in an amendment, with the SHA-256 the file has now (`null` for a deleted file).
4. Each amendment's id appears in `docs/SPEC.md`, in the text of the amendment, and in `LOG.md`.
5. `git status --porcelain -- <frozen paths>` prints nothing: no staged, changed or untracked file there.

It returns what results record: F, HEAD, the SHA-256 of `freeze.json`, and the ids of the amendments in force.

**Checked on the Mac, after the gate.** The dataset is not in the repository. `load_test_questions` hashes it after the gate passes and before it returns any question, then hashes the question list of its 150 ids; if either differs from `dataset`, it raises `FreezeError` with the rule `"dataset"`. At run time it compares the dataset with `freeze.json` only: `[sources]` of `config/eval.toml` is compared with the file once, by `build_freeze` when the freeze is written, so a test repository may pin a handmade dataset, of any number of questions, in `freeze.json` while its `config/eval.toml` holds this document's values (T11.14).

**Checked on the GPU host.** The gate checks only that `host` has its keys and types: the model files and the vLLM environment exist only on the host. `python -m filings.hostrun --verify-host` checks them at the start of each GPU session after the freeze, before the server starts, and if it fails, nothing runs. It raises `PacketError`, naming the file or the vLLM environment, unless:

1. the pins file of `host.model.pins` hashes as `mac_files` says;
2. every file that the pins file lists, in `host.model.dir`, hashes as listed;
3. the SHA-256 of what `uv pip freeze --python <host.vllm.env>/bin/python` prints equals `host.vllm.pip_freeze_sha256`.

No amendment can change a `host` entry, since `freeze.json` never changes: a host that differs is put back as it was, or the runs that need it are not made, and README says so. Nor can an amendment change the pins file `pins/nemotron-nano-9b-v2-fp8.sha256`. An amendment that lists it passes gate rule 2 on the Mac, but host check 1 compares the pins file with `mac_files`, which never changes, so `--verify-host` would fail at every later session. The pins file is therefore never amended.

**The host record.** Before the freeze, each GPU session without `config/freeze.json` runs `python -m filings.hostrun --record-host` at its step 1 (PLAN M5; `start.sh`, section 16): at M5, the first GPU session and the scripts check. It checks the model files against the pins file (check 2 above), and writes `data/host/host-record.json`: `{"recorded_utc": "<UTC>", "pins_sha256": "<SHA-256 of the pins file>", "vllm_version": "<the version on the vllm== line of the uv pip freeze output>", "pip_freeze_sha256": "<SHA-256 of that output>"}`. The first session's record is copied to the same path on the Mac with rsync, and `filings.freeze --write` reads it. The scripts check's went to `data/runs/scripts-check/host-record.json` (section 16), and was equal to it in `pins_sha256`, `vllm_version` and `pip_freeze_sha256` (LOG, 2026-12-18, "Scripts check").

**Amendments** are listed in `docs/amendments.json`, oldest first. Each entry is `{"id": "A1", "date": "<YYYY-MM-DD>", "sections": ["10.1"], "reason": "<one sentence>", "files": {"<path>": "<SHA-256 or null>"}}`: exactly these five keys, an `id` that is a string, not empty after stripping and used by no other entry, a string `date` and `reason`, a list of strings in `sections`, and in `files` an object whose values are each `null` or 64 lowercase hex characters. The gate first reads the file at rule 2, once rule 1 holds: a missing `docs/amendments.json`, or one that is not a JSON list of such entries, fails rule 2, naming it. The text of an amendment is appended to the section it changes (conventions, above), and LOG gets an entry.

**Commands behind the gate.** The commands below call the gate first, before they open any other file (`run_claude` and `grade` take the API lock of section 15 just before). A command that reads a FinanceBench question or reference answer loads the questions only through `filings.freeze.load_test_questions(repo, dataset)`, which calls `gate(repo)` before it opens the dataset, with `dataset` the path that `[sources].dataset_file` of `config/eval.toml` gives, from the repository root. Such a command calls `gate(repo)` first all the same, then reads `[sources].dataset_file`, then calls `load_test_questions`, which runs the gate a second time. A command that needs no question calls `gate(repo)` alone, for the `GateInfo` that its results record (section 16). By what each one reads:

- `filings.retrieve` loads the questions: it searches with each question's text in its document, and scores the pages it finds against the question's gold pages, by question and document type;
- `filings.packet` calls `gate(repo)` alone: it hashes `prompts.jsonl` and the packet's files, and takes `commit`, `freeze_commit`, `freeze_sha256` and `amendments` from the gate;
- `filings.run_claude` calls `gate(repo)` alone: it sends the prompts of `prompts.jsonl`, which `retrieve` wrote, and reads no question file;
- `filings.collect` calls `gate(repo)` alone, for its `collected` meta: it reads the packet, `prompts.jsonl` and the files of a GPU session (section 16);
- `filings.grade` loads the questions: the grader's prompt takes the question, its reference answer and its note, and `--repeat` draws the blind sample by question type (11.1, 11.3);
- `filings.numeric` loads the questions: the reference answer picks the 52 questions and gives the gold, and the question gives the scale (section 11.2);
- `filings.blind packet` loads the questions: the draw takes their types, and the packet their texts, reference answers and notes (section 11.3). `filings.blind score` calls `gate(repo)` alone: it reads `key.json`, `packet.csv`, `grader.jsonl` and the answer rows of the `single` runs;
- `filings.summary` loads the questions: `by_doc_type`, `by_question_type` and the subsets of section 13 take each question's document and question type.

`filings.hostrun` reads no question file: it checks its run packet (below). Nor does the website export, which reads only `results/` (section 18) and does not call the gate. Five of these commands take `--setting dev`: `retrieve`, `packet`, `run_claude`, `collect` and `grade`. With it they read only the development set (section 21) and do not need the gate. `numeric`, `blind` and `summary` take no `--setting`, and work on the test set only. `dev` is the third value of `--setting`, next to `single` and `shared` (`grade` takes `dev` alone, 11.1): the 30 questions of `dev/questions.jsonl`, each searched in its own document (the `single` scope) in corpus `dev`. Its files are named by the setting, as section 16 names them: `data/runs/dev/`, `results/retrieval/dev.jsonl`, `results/packets/dev.json`, `results/answers/dev/`, and `results/grades/dev/` (11.1).

Only these read the FinanceBench file outside the gate:

- `filings.ingest`, which checks the file's SHA-256 against its pin and then takes the document fields alone (`doc_name`, `company`, `doc_type`, `doc_link`) through `filings.questions.load_documents`;
- the `data` tests of TESTING 1, 3, 11, 21 and H, which check the data itself; T21.3 and H4 read the question text only to compare it with other text, and print ids and scores only;
- the data checks in `docs/checks/`, which were run before the code was written (section 0).

**Matches under `results/`.** H4 leaves `results/` out by design. From M5 on it holds model output, the answer rows above all, and an answer can hold FinanceBench text: from the test runs on, a correct answer matches its reference answer as a matter of course, and at M5 `haiku-1`'s answer to `dev-28`, in `results/answers/dev/haiku-1.jsonl`, already holds the whole of a test question's two-word reference answer (LOG, 2026-12-18, "The ninth fix pass"). Such rows stay as they are. So `docs/checks/committed_text.py` run over every tracked file is expected to find matches under `results/` from M5 on; the check that must stay clean is H4's, over the tracked files outside `results/`.

**The run packet.** `python -m filings.packet --setting <setting>` writes `data/runs/<setting>/packet.json` next to `prompts.jsonl`, and a copy to `results/packets/<setting>.json`. `filings.retrieve` runs it at its end. A packet has exactly these keys, and its `files` exactly these seven paths, which are every file that `hostrun` imports or reads on the host apart from `prompts.jsonl`:

```json
{
  "setting": "single",
  "commit": "<HEAD when written>",
  "freeze_commit": "<F>",
  "freeze_sha256": "<SHA-256 of config/freeze.json>",
  "amendments": [],
  "prompts_sha256": "<SHA-256 of prompts.jsonl>",
  "n_prompts": 150,
  "files": {
    "config/eval.toml": "<SHA-256>",
    "config/freeze.json": "<SHA-256>",
    "filings/__init__.py": "<SHA-256>",
    "filings/backoff.py": "<SHA-256>",
    "filings/config.py": "<SHA-256>",
    "filings/hostrun.py": "<SHA-256>",
    "pins/nemotron-nano-9b-v2-fp8.sha256": "<SHA-256>"
  }
}
```

- `filings.hostrun` stops before any request unless `prompts.jsonl` and every file listed hash as the packet says.
- Its meta records the packet's SHA-256, and the packet's `commit` as the commit that ran.
- The packet of the development set (`--setting dev`, before the freeze) has `null` in `freeze_commit` and `freeze_sha256`, an empty `amendments`, and the same `files` without `config/freeze.json`, which does not exist yet: six paths.

**Primary results and amendments.**

- The primary results are those of the frozen code: F with no amendment.
- A bug found after the freeze may still be fixed, as an amendment. The runs it affects are then made again in full with the amended code. Those reruns are reported next to the primary results as **sensitivity results**, and never replace them.
- A run that the frozen code could not finish has no primary result, and README says so.

The development runs (section 21) are the only runs before the freeze.

## 15. Order of runs, budget and stop lines

1. **Data prep, on the Mac:**
   - download and check the development PDFs and the embedding model ([DATA.md](DATA.md));
   - parse, chunk, embed and load the 84 + 6 documents;
   - repeat the evidence check on the clean text (expected: 188 of 189 found, as in DATA.md);
   - record the counts.
2. **Development set** (section 21).
3. **Development runs**, in two passes (PLAN M5). They check the answer reading, citations, times and costs.
   - **The first pass:** all engines on the development set, `haiku-1` and `sonnet` on the Mac and `nemotron-off` and `nemotron-on` in a first GPU session of at most 45 minutes; then one grading of every `answered` row of the four runs. What it measures leads to the amendments made before the freeze.
   - **The second pass**, after those amendments: `haiku-1` and `sonnet` again, with the same request keys, then the grading again of every `answered` row of the four runs (section 11.1). The Nemotron rows of the first pass stay, and are graded again.
   - **Nemotron again** only if an amendment changes the prompts (retrieval or `prompts/answer.txt`), the Nemotron request (section 10.1) or the reading of the answers (sections 10.1 and 10.3). Both modes then run again, in another GPU session of at most 45 minutes, before the grading of the second pass.
   - **The scripts check**, before the freeze: one GPU session of at most 45 minutes runs the session scripts of section 16 on the development set (PLAN M5), and its rows are not collected.
4. **Freeze commit** (section 14).
5. **Retrieval** of the 150 questions in both settings, which writes the prompts.
6. **Claude, on the Mac:** `single/haiku-1`, `single/sonnet`, `single/haiku-2`, then `shared/haiku`.
7. **Second GPU session.** `hostrun --verify-host` first (section 14); then the server, started once, and the runs `single/nemotron-off`, `single/nemotron-on`, `shared/nemotron-off`, then the optional `single/nemotron-off-2`.
8. **Grading** (11.1, 11.2, 11.4), then results, the README table, the website export and the blind packet.
9. **Review.**

**API budget.** Spend is counted from each response's usage at list price, or at the batch price for a batch request (section 1).

- **Ledger.** `results/spend.jsonl` (committed) records every API request of the project, attempt by attempt, from the first development run on. Until then it does not exist: a missing ledger has the total 0 and no open reservation, and the first line written creates it, with its folder. It has one line when an attempt is reserved and one when it is settled: `{"time": "<UTC>", "command": "<module>", "key": "<request key>#<attempt>", "kind": "reserve" or "settle", "usd": <amount>}`. Its `command` is the string given to `Budget` as `command` (23.1), as it is: `"filings.run_claude"` or `"filings.grade"` from those commands, and `""`, the default, when none is given. The request key is `<setting>/<run>/<id>` for an answer (`dev/<run>/<dev_id>` on the development set) and the `custom_id` for a grade (section 11.1). Attempts count from 1; for a batch grade, the retry batch is attempt 2. Every attempt, a retry included, is reserved before it is sent and settled once. A key can recur: the two development passes use the same keys, and so does a command run again after a crash. A settle line therefore pairs with the latest reservation of its key that is not yet settled. The ledger total is the sum of the settled amounts, plus the reserved amounts not yet settled. A reservation left unsettled, for example by a crash, stays counted, since its request may have been billed. At its start, every command that calls the API logs, as a WARNING, each reservation that is not settled, with its key, command, time and amount (`open_reservations`, section 23.1).
- **Cap.** The whole project may spend at most $100, unless the owner approves more. Every command that calls the API takes `--budget-usd L`. It reads the ledger total T0 at its start, and its limit is min(T0 + L, 100).
- **Bound of a request**, reserved before each of its attempts is sent: (request bytes + 100) × the input price + `max_tokens` × the output price. A token is at least one byte, so the bytes bound the input tokens. Haiku's higher rate card is used when the bytes + 100 exceed 100,000; a batch request uses the batch price. The request bytes are `len(json.dumps(params).encode("utf-8"))`, with the default settings of `json.dumps` (`ensure_ascii=True`, the separators `", "` and `": "`; the length does not depend on the order of the keys). `params` is the body the request sends, without `stream`: `answer_request(…)` for an answer (section 10.2), and for a grade the batch request's `params` (section 11.1), which is also a live grade's body. For example, `grader_request("Grader prompt a.")` is 432 bytes, so its bound at the batch price is (432 + 100) × $2 + 4,096 × $10 per million = $0.042024 (T11.3).
- **Budget stop.** If a reservation would take the total over the limit, that request is not sent and nor is any later one. Every row not sent is `not_run`, with the reason `budget`, and the run's meta says that the budget stopped it. A batch reserves its requests' bounds before it is created. Grading first waits for the batches in flight to settle, then shrinks a batch that still does not fit (section 11.1); a grade never sent is `ungraded`.
- **Settling.** When an attempt ends, its cost from the usage it reported (section 12.6) replaces its reservation. This holds for every attempt, not only the last: a stream that fails settles at the usage it reported before failing (the last `message_start` and `message_delta` usage), and a batch result at its message's usage. An attempt that reported no usage, such as a batch result `errored`, `canceled` or `expired`, or a stream that failed before its `message_start`, settles at 0. If the budget refuses the reservation of a retry, the request ends there, as `error` with reason `budget` (a grade: `ungraded`), and the budget stop above applies to every later request.
- **One at a time.** Each command that calls the API (`filings.run_claude` and `filings.grade`) holds an exclusive lock on `data/api.lock` (`filings.budget.api_lock`, with `fcntl.flock`) for its whole run. Its `main` takes the lock right after it parses its arguments: before the gate, before it reads the ledger or any other file, and before it makes a client. While another process holds the lock, `api_lock` raises `RuntimeError`, which `main` lets propagate, so that a second such command exits with an error before any request.

The planning estimate below is not a result. It is at the tokens that the development runs measured (PLAN M5), over the 30 development questions; the output tokens include thinking and reasoning:

| Engine or grader | Prompt tokens: mean, max | Output tokens: mean, max | LOG |
|---|---|---|---|
| Claude Haiku, `haiku-1` | 6,259.4, 7,241 | 468.9, 1,019 | 2026-12-17, "Development runs, part a" |
| Claude Sonnet, `sonnet` | 6,259.4, 7,241 | 224.5, 562 | the same |
| Nemotron, reasoning off | 4,899.6, 5,645 | 114.1, 325 | 2026-12-18, "Development runs, part b" |
| Nemotron, reasoning on | 4,897.6, 5,643 | 554.7, 952 | the same |
| Grader, a grade of one of the four runs (120) | 960.5, 1,461 | 99.4, 457 | 2026-12-18, "Development runs, part c" |

They replace the assumptions made before those runs: prompts of about 5,000 tokens, 1,500 to 2,500 output tokens per answer, and per grade about 1,500 input tokens and 1,000 to 4,000 output tokens. The Claude prompts are about a quarter longer than assumed, and every output is far shorter. The test prompts are built in the same way from other documents, and a test grade also carries FinanceBench's note, so their tokens can differ from these. Engines are priced live, the grader at the batch price, which M5 confirmed (section 11.1). At the mean tokens, a Haiku answer costs 6,259.4 × $0.10 + 468.9 × $0.50 per million = $0.00086039, a Sonnet answer 6,259.4 × $2 + 224.5 × $10 per million = $0.0147638, and a grade 960.5 × $2 + 99.4 × $10 per million = $0.002915. Nemotron costs no API money. Every answer is counted as `answered`, so that each has a grade:

| Item | Count | Estimate |
|---|---|---|
| Spent: the first development pass, the ledger total (LOG, 2026-12-18, "Development runs, part c") | 60 Claude answers and 120 grades | $0.8184591 |
| Development runs, the second pass | 30 Haiku and 30 Sonnet answers, 120 grades | 30 × $0.00086039 + 30 × $0.0147638 + 120 × $0.002915 = $0.8185257 |
| Haiku: `haiku-1`, `haiku-2`, `shared/haiku` | 3 × 150 answers | 450 × $0.00086039 = $0.3871755 |
| Sonnet | 150 answers | 150 × $0.0147638 = $2.21457 |
| Grader | 1,260 grades: 750 `single`, 300 `shared`, 150 `nemotron-off-2` and the 60 of the grader repeat | 1,260 × $0.002915 = $3.6729 |
| Total | | $7.9116303, about $7.91 |
| Reserve: both main runs repeated and graded (section 13) | 150 more Haiku answers, 300 more grades | 150 × $0.00086039 + 300 × $0.002915 = $1.0035585 |
| Worst case | | $8.9151888, about $8.92 |

**Budgets.** The `--budget-usd` of each command is at least the top of its estimate plus the bounds of the requests it may have in flight. A Haiku run takes $1: its estimate is $0.13, and 8 requests in flight are bounded by 8 × $0.0102793 = $0.08, at the largest bound of a development request. Sonnet takes $8: $2.21, and 8 × $0.205588 = $1.64. Grading takes $9, set below, and so does the grader repeat. The development runs take $15 for both passes: the first spent $0.8184591 and the second $0.8196336, for a ledger total of $1.6380927 (LOG, 2026-12-18, "Development runs, the second pass"), and the rest was room for the bounds in flight, such as the $5.56 that the second pass's 120 grade requests reserved at `max_tokens` 4,096 while both its batches were in flight. The $15 is one total for every command of the development runs, both passes together: each is given as `--budget-usd` 15 minus the ledger total at its start, which then holds only development spend, so that its limit is $15 of spend in all. Since the development commands share the $15, each may get less than the first sentence asks, and the development grading then sends smaller batches, by the shrink rule of section 11.1.

After the development runs measure the tokens (PLAN M5), an amendment before the freeze sets two things, at the measured mean tokens and at the grader's price that M5 showed (the batch price, or the live price if the CHECK of section 11.1 fails):

- **The grading budget:** max(1.25 × the grading estimate, the grading estimate + the bound of one batch of 100 grades at the amended `max_tokens`), rounded up to whole dollars. The second term is there because one batch can reserve more than the quarter of the estimate that the first leaves free. If grading runs live, the second term is the bounds of 8 requests. At M5 the grading estimate is $3.6729 (the table), and a batch of 100 grades at `max_tokens` 4,096, each of 4,023 bytes, the largest development grade request, is bounded by 100 × ((4,023 + 100) × $2 + 4,096 × $10) per million = $4.9206, of which $4.096 is for the output tokens. So the budget is max(1.25 × $3.6729, $3.6729 + $4.9206) = max($4.5911, $8.5935), rounded up: $9. Test grade requests also carry FinanceBench's note, so they can be longer: each 1,000 bytes more per request adds $0.20 to a batch's bound, and up to a mean of about 6,055 bytes a request the estimate and one batch still fit in $9. A batch that does not fit then waits, or is cut by the shrink rule of section 11.1.
- **The plan, by its worst case:** the ledger total so far, plus the estimate of everything still to run, plus the reserve for repeating both main runs (150 Haiku answers and 300 grades, section 13). If that exceeds $100, runs are dropped from the plan, each with its answers and grades, in this order until it fits: the `shared` runs, `nemotron-off-2`, `haiku-2`, `nemotron-on`, `sonnet`. The two main runs, the reserve for repeating them and the grader repeat (section 11.4) are never dropped. If the worst case still exceeds $100 with all five dropped, nothing more is spent: the project stops before the freeze, and LOG records why. A dropped run is not made, and the blind draw skips it (section 11.3). At M5 the worst case is $8.9151888 (the table), so no run is dropped.

The plan check adds up estimates only. A batch, though, reserves the bounds of its requests: at `max_tokens` 4,096, a batch of 100 grades of the sizes measured reserves $4.63 to $4.92 (at the mean and the largest development request, 2,580.5 and 4,023 bytes), and settles at about $0.29. Under the worst case of the table, one batch on top of all that is settled stays far below $100. What keeps the size of a reservation from refusing grades that the plan allowed is the grading budget's second term, and the shrink rule of section 11.1: a batch that does not fit with none in flight is cut to the largest prefix of its requests that fits.

The estimate above is at the batch price. M5 showed that a batch request accepts the grader's body (section 11.1; LOG, 2026-12-18, "Development runs, part c"), so grading stays on the Batch API, and `grade_live` is not used.

**GPU.** Step 7's time comes from the development runs (LOG, 2026-12-18, "Development runs, part b"), at concurrency 8: `nemotron-off` took 58.4 s for its 30 questions, 1.95 s a question, and `nemotron-on` 161.3 s, 5.38 s a question. For 150 questions that is 292.0 s a run without reasoning and 806.5 s with it. The four runs of step 7, three without reasoning (`single/nemotron-off`, `shared/nemotron-off` and `nemotron-off-2`) and one with it, take 3 × 292.0 + 806.5 = 1,682.5 s, about 28 minutes, and the server's start adds about 2 minutes 20 seconds (from its command to `Starting vLLM server` at M5): about 30 minutes in all, in place of the planning estimate of 1 to 1.5 hours. That fits the stop line of 2 hours after the server starts, which this section set before, with about 90 minutes to spare. So the second session is shorter (PLAN M8): at most 1 hour 30 minutes from the host's launch to its hard stop, with the stop line 12 minutes before the hard stop, as at M5, which leaves the time to stop the server, record the clocks and copy the files back. At M5 the server was up 6 minutes after the launch, so the runs have about 72 minutes for their 28. Every `hostrun` of the session gets the stop line as `--stop-at`. If the estimate exceeds the time from the server's start to the stop line, runs are dropped in the order below before the session starts, not during it. At the line, the run in progress stops, and its unfinished rows are `not_run`. Runs not yet started are dropped in this order: `nemotron-off-2`, `shared/nemotron-off`, `nemotron-on`. A repeat of a failed `nemotron-off` (section 13) runs before all of them, and adds about 5 minutes (292 s).

Failed and stopped runs are kept and reported.

## 16. Results files and commands

**Meta.** Every results file has a `meta` object: under the key `meta` in a JSON file, and in the `<name>-meta.json` next to a JSON Lines file. Four kinds have none: the run packets, whose keys section 14 fixes; the two logs that commands append to, the ledger `results/spend.jsonl` and the batch log `batches.jsonl` (section 11.1); and the text file `results/planted.txt` (TESTING P). `filings.meta.run_meta` builds it on the Mac, and `filings.hostrun` builds the same keys on the GPU host:

| Key | Type | Value |
|---|---|---|
| `command` | list of strings | the module and its arguments, for example `["filings.run_claude", "--setting", "single", "--run", "haiku-1", "--budget-usd", "1"]` |
| `freeze_commit` | string or null | F, as the gate returned it; `null` for the development set |
| `head` | string | HEAD, as the gate returned it (for the development set, `git rev-parse HEAD`); for a GPU run, the packet's `commit` |
| `freeze_sha256` | string or null | the SHA-256 of `config/freeze.json`; `null` for the development set |
| `amendments` | list of strings | the ids of the amendments in force |
| `started_utc`, `ended_utc` | string | `YYYY-MM-DDTHH:MM:SSZ` |
| `python` | string | `platform.python_version()` |
| `packages` | object | name → `importlib.metadata.version(name)` for each dependency in `[project].dependencies` of `pyproject.toml`, the name as written there before its `==` (for example `psycopg-binary`), not normalised; `{}` on the GPU host, where `hostrun` uses the standard library only. The file read is the `pyproject.toml` beside the `filings` package that runs, `Path(filings.__file__).parent.parent / "pyproject.toml"`, whatever the working folder: when a command runs, that is the repository root (section 23) |
| `machine` | object | exactly `system`, `release` and `machine` from `platform`, and `cpus` from `os.cpu_count()`. Never a host name, a user name or a path |

A Claude run's meta adds `setting`, `run`, `run_config` (the run dict, 23.1), `budget_usd` (its `--budget-usd`), `ledger_total_start` and `budget_stopped` (bool). The grade command's meta (`results/grades/grader-meta.json`, and `grader-repeat-meta.json` and `results/grades/dev/grader-meta.json` in the other two modes of 11.1) adds `budget_usd` and `ledger_total_start` in the same way, and `budget_stopped`, which is true when any grade of that run of the command has the failure `budget` (section 11.1). Grading can stop through `Budget.fits`, which leaves `Budget.stopped` false (T15.8), so the meta does not read `Budget.stopped`. A GPU run's `meta.json` adds:

| Key | Type | Value |
|---|---|---|
| `setting`, `run` | string | as given to `hostrun` |
| `run_config` | object | the run dict (23.1) |
| `packet_sha256` | string | the SHA-256 of the packet's bytes |
| `stop_at_utc` | string or null | `--stop-at` |
| `stopped_at_line` | bool | true if the stop line stopped the run |
| `driver` | string | what `nvidia-smi --query-gpu=driver_version --format=csv,noheader` prints, stripped |
| `vllm_version` | string | the version on the `vllm==` line of `vllm_pip_freeze` |
| `vllm_pip_freeze` | list of strings | the lines that `uv pip freeze --python <[vllm].env>/bin/python` prints, each without its line end, as `str.splitlines()` gives them |
| `vllm_pip_freeze_sha256` | string | the SHA-256 of that output's bytes |
| `server_command` | list of strings | `[vllm].serve` |
| `server_lines` | list of strings | the server's start-up lines on its KV cache: of the lines of `data/runs/server.log` before the first that contains `Application startup complete.`, or of all its lines if none does, those that contain `KV cache` or `Maximum concurrency`, each without its line end. The lines that vLLM logs every 10 s while it serves, `… GPU KV cache usage: …`, come after that line and are left out, so a run's meta does not hold those of the runs before it (LOG, 2026-12-18, "Development runs, part b") |

`run_setting` is given the stop line only as a value of `clock`, so it rebuilds the meta's `command` and `stop_at_utc` from the clocks. `stop_at_utc` is `now() + (stop_at − clock())`, by one reading of each clock, rounded to the nearest second (the inverse of `main`'s conversion, 23.1), and `null` without a stop line. `command` is `["filings.hostrun", "--setting", <setting>, "--run", <run>]`, followed by `"--stop-at"` and `stop_at_utc` when there is a stop line.

`collect` writes that meta to `results/answers/<setting>/<run>-meta.json` and adds four keys: `gpu_clocks`, `{"before": {…}, "after": {…}}`, each mapping the names of the session's clock file to its values, read by the rule of section 10.1; `gpu_samples`, from `gpu.csv` (below); `wall_seconds`, the span of section 12.6 in clock seconds, a float: the largest `t_end` of the lines of `rows.jsonl` less their smallest `sent`, each taken over the lines where it is not `null` (a line's `sent` is when its last attempt was sent), or `null` when no line has a `sent` or none has a `t_end`; and `collected`, the `run_meta` of the collect command, `run_meta(["filings.collect", "--setting", <setting>, "--run", <run>], gate, started, ended)` with no further keys, so exactly the keys of the first table. It adds no other key and leaves the others as `meta.json` has them.

**Reading `gpu.csv`.** It is read by the rule of section 10.1, as the clock files are. A line is busy when its `utilization.gpu` is above 0. `gpu_samples` is computed over the busy lines only:

- `n`, their number, and `idle_lines`, the number of the other lines;
- `utilization_gpu_mean` and `power_draw_mean_w`, means; `memory_used_max_mib`; `clocks_sm_min_mhz` and `clocks_sm_max_mhz`;
- `clock_event_reasons`: every distinct value of `clocks_event_reasons.active`, in the order first seen.

With no busy line, every figure but `n` and `idle_lines` is `null`, and the list is empty.

**Files of a GPU session**, on the host under `~/work/filings-rag-mcp/data/runs/`. They are copied to the same paths on the Mac with rsync, and collected before the next session starts; those of the scripts check go to `data/runs/scripts-check/` instead, and its runs are not collected (PLAN M5):

| Path | Written by | Format |
|---|---|---|
| `step0-<YYYYMMDDTHHMMZ>.txt`, then `clock-q-<YYYYMMDDTHHMMZ>.txt` | whoever starts the host, outside this repository, at step 0 of PLAN M5; the `clock-q` file comes last and marks step 0 done | text |
| `start.log`, `stop.log` | `scripts/host/start.sh` and `stop.sh` (below), through their redirections | text, with a UTC time on each line that a step starts or ends |
| `server.log` | the server, started as `<[vllm].serve> > data/runs/server.log 2>&1` | text |
| `server.pid` | `start.sh`, as it starts the server | the server's PID and a line end |
| `clocks-before.csv`, `clocks-after.csv` | `hostrun --clocks <path>`, before the server starts and after it stops (section 10.1) | the CSV that nvidia-smi prints for the clock query: a header line, then one line for the L4, read by the rule of section 10.1 |
| `<setting>/<run>/rows.jsonl` | `hostrun --setting <setting> --run <run>` | one object per prompt, in packet order (below) |
| `<setting>/<run>/meta.json` | the same | the meta above |
| `<setting>/<run>/gpu.csv` | the same, through `nvidia-smi --query-gpu=<[vllm].sample_fields> --format=csv -lms 1000` | nvidia-smi's CSV: a header line, then one line a second, read by the rule of section 10.1 |

One more file is written on the Mac only: `data/runs/host-done.txt`, holding a UTC time, which the session creates when it has finished with the host, for any reason, and which releases the host (PLAN M5).

Before `start.sh`, the session moves everything that earlier sessions left in the host's `data/runs/`, but this session's `step0-…` and `clock-q-…` files, the `<setting>/packet.json` and `<setting>/prompts.jsonl` that it copies there again, and the `old-…` folders, into a new `data/runs/old-<YYYYMMDDTHHMMZ>/` there, with `mv`; the `old-…` folders stay on the host and are not copied to the Mac (PLAN M5). `dev/packet.json` and `dev/prompts.jsonl` are among the files kept or copied there again, whatever the session runs: T10.13, which `stop.sh` runs (below), reads its prompts from `data/runs/dev/prompts.jsonl`, and without that file 2 of its 3 tests are skipped, as at M8, where the move took the whole `dev/` folder (LOG, 2026-12-18, "Second GPU session (PLAN M8)").

Each line of `rows.jsonl` has exactly these keys: `id` and `prompt_sha256` (strings, from `prompts.jsonl`); `status` (`answered`, `error` or `not_run`); `reason` (`null`, `model_mismatch`, `stop_line`, or the error's class name and HTTP status as for the answer rows below, such as `"HTTPError 500"`); `attempts` (int, 0 if never sent); `sent`, `t_first_token`, `t_first_answer` and `t_end` (clock seconds as floats, or `null`); `completion` (the whole text, reasoning included, or `null`); `finish_reason` (string or `null`); `prompt_tokens` and `completion_tokens` (int or `null`); `models` (list of strings, 23.1).

**`prompts.jsonl`** (`data/runs/<setting>/`, written by `retrieve`) has one object per question, in the order of the question list, with exactly `id`, `prompt_sha256` (of the prompt's UTF-8 bytes) and `prompt`.

**Answer rows.** Each line of `results/answers/<setting>/<run>.jsonl`, for both engines and in packet order, has exactly these keys: `id`; `prompt_sha256`; `status` (section 10.3); `reason`; `attempts`; `visible_answer` and `final_answer` (string or `null`); `citations` (list of int) and `bad_citations` (int); `declined` (bool); `flags` (a list of `truncated` and `cache`); `stop_reason` (Claude's `stop_reason` or vLLM's `finish_reason`); `refusal_category`; `model` (Claude's `message.model`, or the one model name of the chunks); `response_id` (Claude's, else `null`); `input_tokens` and `output_tokens` (Claude's usage, or `prompt_tokens` and `completion_tokens`); `cache_write_5m`, `cache_write_1h` and `cache_read` (0 for vLLM); `ttfa` and `total` (seconds after sending, or `null`); `cost_usd` (Claude: the sum of its attempts' settled amounts at list price, section 15; `null` for vLLM).

An answer row's `reason` is `null`, `model_mismatch`, `budget` or `stop_line` (sections 10.1 to 10.3 and 15), or, for a request that failed after its last attempt, the exception's class name, `type(exc).__name__`, then a space and the HTTP status, or the class name alone when there is no status. The class is the one raised: the SDK raises a 529 response as `OverloadedError`, its subclass of `APIStatusError`, so the reason is `"OverloadedError 529"`, while an `overloaded_error` event in a stream gives `"APIStatusError 529"` (section 23.4). On the GPU host it is `"HTTPError 500"`, for example, or `"ConnectionError"`.

**Retrieval rows.** Each line of `results/retrieval/<setting>.jsonl`, one per question in the order of the question list (for `dev`, of `dev/questions.jsonl`), has exactly these keys:

- `id`;
- `gold_pages`: the question's gold pages (section 12.2), as a list of `[doc_id, page]`, duplicates kept;
- `vector`: the vector list of section 7, as a list of `[chunk key, cosine distance]` in rank order, at most 50;
- `fulltext`: the full-text list, as a list of `[chunk key, ts_rank]` in rank order, at most 50;
- `fused`: the fused list, as a list of `[chunk key, RRF score]` in rank order, at most 10: the passages P1 … Pn of the prompt;
- `prompt_sha256`, as in `prompts.jsonl`.

A synthetic line, for the synthetic row of section 1 in a document of three chunks, with a made-up hash (the file holds it on one line):

```json
{"id": "financebench_id_99901", "gold_pages": [["ACME_2022_10K", 5]],
 "vector": [["ACME_2022_10K:p5:c0", 0.1834], ["ACME_2022_10K:p6:c0", 0.2109], ["ACME_2022_10K:p5:c1", 0.295]],
 "fulltext": [["ACME_2022_10K:p5:c0", 0.0911], ["ACME_2022_10K:p5:c1", 0.0607]],
 "fused": [["ACME_2022_10K:p5:c0", 0.03278688524590164], ["ACME_2022_10K:p5:c1", 0.03200204813108039],
           ["ACME_2022_10K:p6:c0", 0.016129032258064516]],
 "prompt_sha256": "eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee"}
```

**Grade rows.** Each line of `results/grades/grader.jsonl`, one per row that needs a grade (section 11.1, step 1), sorted by (setting, run, id), has exactly these keys:

- `setting`, `run`, `id`, and `custom_id` (section 11.1);
- `label`: `correct`, `incorrect`, `declined` or `ungraded`;
- `reason`: the grader's reason, or `null` when the row is `ungraded`;
- `attempts` (int): the attempts sent, as the ledger counts them (section 15); 0 when the budget kept the grade from being sent;
- `failures` (list of strings): why each failed try failed, in order. A grade has at most two tries, the first and the retry (section 11.1, step 4): `errored`, `canceled` or `expired` for a batch result of that type, and `errored` also for a live call that still raised after its last attempt; `refusal` or `max_tokens` for that `stop_reason`; `model_mismatch`; `schema` for a text that fails the schema; and `budget`, last, when the budget kept a try from being sent;
- `input_tokens` and `output_tokens` (ints): summed over its attempts, from their usage;
- `usd` (float): the sum of its attempts' settled amounts (section 15), at the price paid.

`grader-repeat.jsonl` has the same layout, with one line per item of the blind sample and the `r__` custom ids (section 11.4). A synthetic line, at the batch price (1,500 × $2 + 900 × $10 per million):

```json
{"setting": "single", "run": "nemotron-off", "id": "financebench_id_99901",
 "custom_id": "single__nemotron-off__financebench_id_99901", "label": "correct",
 "reason": "The candidate's final answer, 1,200 widgets, equals the reference.", "attempts": 1, "failures": [],
 "input_tokens": 1500, "output_tokens": 900, "usd": 0.012}
```

**Numeric rows.** Each line of `results/grades/numeric.jsonl`, one per row of every run on the 52 single-number questions (section 11.2), sorted by (setting, run, id), has exactly these keys:

- `setting`, `run` and `id`;
- `label`: the checker's, `correct`, `incorrect`, `declined` or `unparsed`;
- `candidate`: the candidate number's value (signed, with its scale word's multiplier), or `null` when there is none;
- `percent`: whether the candidate is a percent, or `null` when there is none;
- `grader_label`: the grader's label of the same row, or `null` when the row was not graded;
- `agree`: whether the two labels are equal, when both are `correct`, `incorrect` or `declined`; `null` otherwise.

A synthetic line:

```json
{"setting": "single", "run": "haiku-1", "id": "financebench_id_99901", "label": "correct",
 "candidate": 1200.0, "percent": false, "grader_label": "correct", "agree": true}
```

Commands, run from the repository root:

| Step | Command |
|---|---|
| ingest | `uv run python -m filings.ingest --corpus financebench` (also `dev`, `edgar`) |
| retrieval | `uv run python -m filings.retrieve --setting single` (also `shared`, and `dev` for the development set) |
| run packet | `uv run python -m filings.packet --setting single` (run by `retrieve` at its end) |
| host record (GPU host, each session without `config/freeze.json`: M5's first session and its scripts check) | `uv run --no-project --python 3.13 python -m filings.hostrun --record-host` |
| freeze (PLAN M6) | `uv run python -m filings.freeze --write --host-record data/host/host-record.json` |
| host check (GPU host, every session after the freeze) | `uv run --no-project --python 3.13 python -m filings.hostrun --verify-host` |
| Claude run | `uv run python -m filings.run_claude --setting single --run haiku-1 --budget-usd 1` (`--run sonnet --budget-usd 8`; also `--setting shared --run haiku`, and `--setting dev`) |
| GPU clocks (GPU host) | `uv run --no-project --python 3.13 python -m filings.hostrun --clocks data/runs/clocks-before.csv` before the server starts (`clocks-after.csv` after it stops) |
| Nemotron run (GPU host) | `flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 python -m filings.hostrun --setting single --run nemotron-off --stop-at <UTC time>` |
| collect a host run | `uv run python -m filings.collect --setting single --run nemotron-off` (also `shared` and `dev`) |
| grade | `uv run python -m filings.grade --budget-usd 9` (the amount set at M5, section 15); `--repeat` for the grader repeat (11.4); `--setting dev` for the development set (11.1) |
| numeric check | `uv run python -m filings.numeric` |
| summary | `uv run python -m filings.summary` |
| README table | `uv run python -m filings.readme --write README.md` (`--check` in CI) |
| website export | `uv run python -m export.website --out site-export` |
| blind labels | `uv run python -m filings.blind packet`, later `score` |
| EDGAR demo | `uv run --env-file .env python -m filings.edgar fetch` |

**uv on the GPU host.** uv is `~/.local/bin/uv` there, and a non-interactive `ssh` shell does not have `~/.local/bin` on `PATH` (LOG, 2026-12-18, "Development runs, part b"). Every host command above therefore runs in a shell that has first run `export PATH="$HOME/.local/bin:$PATH"`, as the session scripts do (below). Then `uv run` is found, and so is the `uv` that `hostrun` calls by that name for `uv pip freeze`, at `--record-host`, `--verify-host` and every run (sections 14 and 16). No code looks for uv anywhere else.

**Session scripts.** The host's side of a GPU session runs from two committed bash scripts, `scripts/host/start.sh` and `scripts/host/stop.sh`, written and tested like the rest of the code (T16.4, T16.5). They are under `scripts/`, so the freeze covers them (section 14), and they reach the host with the rsync copy of the repository (section 2). M8 runs them, and so does any later session; no step of a session runs from a script under `data/` (CLAUDE.md). At M5 the same steps ran from two scripts made for that session in the git-ignored `data/runs/partb/` (LOG, 2026-12-18, "Development runs, part b"), which these replace. The session starts each from `~/work/filings-rag-mcp` on the host, detached, as `setsid nohup bash scripts/host/start.sh <arguments> > data/runs/start.log 2>&1 < /dev/null &`, and `stop.sh` likewise with `stop.log`, and follows the log over `ssh`; the script's own PID is not needed. Each script:

- runs first, each as a command of its own, `export PATH="$HOME/.local/bin:$PATH"` and `cd "$HOME/work/filings-rag-mcp" || exit`, so that a failed `cd` ends it with `cd`'s own status, 1, before its arguments are checked;
- exits 2, before any step, if its arguments are not as below;
- reads times with GNU `date`: `date -u +%s` for the time now, `date -u -d <time> +%s` for a time given, and `date -u +%Y-%m-%dT%H:%M:%SZ` for the time that starts each line of its log that says a step starts or ends, with each command's exit status;
- waits with `sleep` between checks, and bounds each wait below that has a length by its number of checks, so that no such wait depends on the clock moving;
- calls every command but the server by name, through `PATH`, and runs this repository's code only as `uv run --no-project --python 3.13 python -m filings.hostrun …`;
- runs under the host's bash, and under bash 3.2, the Mac's, for the tests: it uses nothing of bash 4 or later.

**`start.sh <stop-at> <setting>/<run> …`** does steps 1 to 4 of PLAN M5 and M8. `<stop-at>` is the stop line, in the form `YYYY-MM-DDTHH:MM:SSZ` that `hostrun --stop-at` takes, and `date` must read it. Each run that follows is a setting of `hostrun` (`single`, `shared` or `dev`), a slash, and a run of `config/eval.toml` or the `<run>-repeat` of one, as `run_config` takes it (section 23.1), so that the third session of section 13 can run `single/nemotron-off-repeat`; at least one is given. The script checks only that `config/eval.toml` has a table `[runs.<name>]`, `<name>` being the run without a final `-repeat`, and not the run's engine: a Claude run passes, `hostrun` refuses it, and the script exits 16 at that run, after the server has started. The script stops at the first step that fails, with that step's exit status:

1. The host check. With `config/freeze.json`, `hostrun --verify-host` (11 if it fails). Without it, as DATA gives them: `sha256sum -c ~/work/filings-rag-mcp/pins/nemotron-nano-9b-v2-fp8.sha256`, run in the model folder `~/work/models/nemotron-nano-9b-v2-fp8`, which must exit 0 and print 16 lines that end `: OK` (10 if not); then `hostrun --record-host` (11).
2. `hostrun --clocks data/runs/clocks-before.csv` (12 for any status but 0; its 3 is an application-clock setting).
3. The server, if the stop line is at least 5 minutes away (13 if not). Its command is `[vllm].serve`, each `~` as the host's home; the script holds it, and T16.4 checks that the two are the same. Just before the server, the script empties the server's log with `: > data/runs/server.log`, so that no line of an earlier server can be read before the server's own redirection has emptied the file. The script starts the server with `setsid nohup <command> > data/runs/server.log 2>&1 < /dev/null &`, a command of its own, and then, as the next command, `echo $! > data/runs/server.pid`. The `&` ends that simple command, so `$!` is the PID of `setsid`, which leads no process group there, so it makes a new session without forking and runs `nohup`, which runs vLLM in the same process. So `server.pid` holds vLLM's PID, which is also the id of its process group. In the one-line form `cd … && setsid nohup … & echo $! > …`, the `&` would put the whole list in the background, and `$!` would be the PID of the shell that runs the list, not vLLM's: hence the `cd` on its own, first. The script then reads `server.log` every 5 seconds until a line contains `Application startup complete.`, and gives up (14) if a line contains `Traceback`, if the server's process has ended, or if the stop line is less than 60 seconds away. This wait has no length, and so no number of checks: only those four end it, and with a clock that does not move, as under T16.4's stubs, only the first three. Then the log must have a line in which `Maximum concurrency for 32,768 tokens per request: ([0-9]+\.[0-9]+)x` finds a number of at least 8, T10.13's rule (15 if not). On 14 and 15 it stops the server's process group as `stop.sh` does (`TERM`, the wait, then `KILL` if needed), then exits; `stop.sh` still runs after it.
4. The runs, in the order given, each as `flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 python -m filings.hostrun --setting <setting> --run <run> --stop-at <stop-at>`. A run is not started once the stop line has passed, and the log says so. A run that exits with a status other than 0 stops the script (16), with the server left up for `stop.sh`. After `single/nemotron-off`, the script counts the lines of its `rows.jsonl` that contain `"status": "error"` or `"status": "not_run"`, as `hostrun` writes them; a `rows.jsonl` that is not there counts as none, and the log says so (`hostrun` writes one whenever it exits 0). More than 5 is a failure known when the run is collected (section 13), so `single/nemotron-off-repeat` runs next, once, before any run not yet started, even if it is also among them, and `single/nemotron-off-2` is left out.

It exits 0 when no run is left, with the server up.

**`stop.sh [<deadline>]`** does step 5. `<deadline>`, in the same form as the stop line, is when T10.13 must have ended. With a deadline more than 60 seconds away and `server.pid` naming a live process (below), it first runs T10.13 with TESTING's command, as `timeout --kill-after=15 <s> flock /tmp/gpu-timing.lock uv run --no-project --python 3.13 --with pytest==9.2.0 python -m pytest -q -m gpu tests/test_gpu.py`, s being the whole seconds left to the deadline. Then, if `server.pid` names a live process, it stops the server: `kill -TERM -- -<pid>`; a wait of up to 90 seconds, one check a second, for that process group to end; and if it has not, `kill -KILL -- -<pid>` and a wait of up to 30 seconds more. `server.pid` names a live process only when its first line is a whole number above 1, in digits with no leading 0, and `kill -0` finds that process: so a damaged file never leads to `kill -- -0` or `kill -- -1`, which would reach the script's own process group or every process of the user. It then waits up to 60 seconds, one check a second, until `nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader` prints nothing, that is, until its standard output is empty (its standard error goes to the log, and the log gives its exit status), and runs `hostrun --clocks data/runs/clocks-after.csv`. It exits 0 once it has done all this, whatever T10.13 and the clocks gave: their statuses are in its log, for the session to report.

Files:

| Path | Content | Committed |
|---|---|---|
| `results/retrieval/<setting>.jsonl`, with `<setting>-meta.json` | the retrieval rows above, one per question: id, gold pages, vector and full-text lists (50 each), fused 10 with scores, prompt SHA-256 | yes |
| `results/retrieval/<setting>-summary.json` | recall@k and MRR, overall and by question and document type (23.1, `filings.retrieve`) | yes |
| `results/packets/<setting>.json` | the run packet of section 14 (hashes only) | yes |
| `results/answers/<setting>/<run>.jsonl` | the answer rows above, one per question | yes |
| `results/answers/<setting>/<run>-meta.json` | the meta above; for Nemotron with the server command, start-up lines, package freeze, clocks and GPU samples summary | yes |
| `results/grades/grader.jsonl`, `grader-repeat.jsonl`, `numeric.jsonl`, with `grader-meta.json`, `grader-repeat-meta.json` and `numeric-meta.json` | the grade rows and numeric rows above: labels and reasons | yes |
| `results/grades/batches.jsonl` | the batch log of section 11.1, step 3 | yes |
| `results/grades/dev/`: `grader.jsonl`, `grader-meta.json`, `batches.jsonl` | the grading of the development set (section 11.1) | yes |
| `results/grades/blind-summary.json` | the agreement of the owner's blind labels with the grader (section 11.3) | yes |
| `results/summary.json` | every reported figure, with its n (section 17) | yes |
| `results/spend.jsonl` | the API spend ledger of section 15 | yes |
| `results/planted.txt` | the planted-bug check (TESTING P) | yes |
| `results/edgar-demo.json` | the EDGAR demo's fetches (section 19) | yes |
| `site-export/` | the website export of section 18, which holds the questions and reference answers of the three traces | no (git-ignored) |
| `data/runs/`: `<setting>/prompts.jsonl`, `<setting>/packet.json` and the files of a GPU session above; `data/host/host-record.json` | inputs, raw completions with reasoning, GPU samples, server logs | no (git-ignored) |

The passage texts are not committed, because the PDFs' repository states no license. No committed file holds a question whole: the results files name each question by its id, and the prompts, which hold the questions' text, stay in the git-ignored `data/runs/`. Model answers and grader reasons are committed; they repeat phrases of the questions and can quote the filings and the reference answers, and the retrieval rows hold each question's gold pages, its document name and evidence page numbers. On 2026-12-15 no committed file held a 6-word run of a question or of a reference answer (DATA); over the 49 tracked files under `results/` on 2026-12-20, the same check found 6-word runs of question wording in 251 question-and-file pairs across 10 files, 6-word runs of reference answers in 77 pairs across 9 files, and whole reference answers of 8 or more characters in 29 pairs across 11 files, `results/answers/dev/sonnet.jsonl`, `results/grades/grader.jsonl` and `grader-repeat.jsonl` among them (LOG, 2026-12-20, "Review (PLAN M11)"). NOTICE covers all of it. The prompt SHA-256 lets anyone with the pinned files rebuild the prompts and compare. `filings.collect` reads the setting's packet in `results/packets/`, its `data/runs/<setting>/prompts.jsonl`, and the files of the GPU session. It raises, naming the question or the run, unless:

- `prompts.jsonl` hashes as the packet's `prompts_sha256`;
- every run of a setting has a row for each question of `prompts.jsonl`, with the same prompt SHA-256 for each question;
- a GPU run's `meta.json` has as `packet_sha256` the SHA-256 of the setting's packet in `results/packets/`.

A repeat of a failed run (section 13) is named `<run>-repeat`, for example `--run haiku-1-repeat`.

## 17. README numbers

**`results/summary.json`**, written by `python -m filings.summary` (behind the gate, section 14), holds every reported figure with its n. README and the website export (section 18) take their figures from it and from nothing else. A figure not measured is `null`. Its layout, with every figure `null`:

```json
{
  "schema": "filings-rag-mcp/summary/1",
  "meta": {"command": ["filings.summary"], "…": "…"},
  "questions": 150,
  "runs": [
    {
      "setting": "single",
      "run": "nemotron-off",
      "label": "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4",
      "status_counts": {"answered": null, "refused": null, "no_answer": null, "error": null, "not_run": null},
      "label_counts": {"correct": null, "incorrect": null, "declined": null, "ungraded": null},
      "accuracy": {"value": null, "ci95": [null, null], "correct": null, "n": 150},
      "by_doc_type": {"10k": {"value": null, "ci95": [null, null], "correct": null, "n": 112}, "10q": {"…": "…"}, "8k": {"…": "…"}, "Earnings": {"…": "…"}},
      "by_question_type": {"domain-relevant": {"value": null, "ci95": [null, null], "correct": null, "n": 50}, "metrics-generated": {"…": "…"}, "novel-generated": {"…": "…"}},
      "declined_rate": null,
      "refused_rate": null,
      "citation_correct": {"value": null, "n": null},
      "no_valid_citation": {"value": null, "n": null},
      "citation_correct_among_correct": {"value": null, "n": null},
      "latency_s": {"ttfa_p50": null, "ttfa_p90": null, "total_p50": null, "total_p90": null, "n": null},
      "tokens_mean": {"input": null, "output": null},
      "cost_per_1000_usd": {"list": null, "batch": null, "basis": "…"},
      "latency_where": "on the GPU host over the loopback address, 8 requests in flight",
      "gpu_clocks": "…"
    }
  ],
  "retrieval": {
    "single": {"recall_at_10": null, "mrr_at_10": null, "recall_at": {"fused": {"1": null, "3": null, "5": null, "10": null}, "vector": {"…": "…"}, "fulltext": {"…": "…"}}, "n": 150},
    "shared": {"…": "…"}
  },
  "main_comparison": {"…": "the object of comparison.json"},
  "other_comparisons": [
    {"setting": "single", "a": "nemotron-on", "b": "haiku-1", "subset": null, "difference_points": null, "ci95_bootstrap_points": [null, null], "flips": null}
  ],
  "grader_checks": {
    "numeric_agreement": null,
    "numeric_agreement_by_run": [{"setting": "single", "run": "nemotron-off", "value": null, "ci95": [null, null], "agree": null, "n": null, "unparsed": null, "ungraded": null}],
    "numeric_kappa": null, "blind_agreement": null, "grader_repeat_changes": null
  },
  "grader": {"grades": null, "ungraded": null, "max_tokens_ungraded": null, "usd": null, "usd_per_grade": null},
  "spend_usd": null,
  "prices": [{"item": "claude-haiku-5-5", "price": "…", "date": "2026-11-03"}]
}
```

| Key | Type | Value |
|---|---|---|
| `schema` | string | `"filings-rag-mcp/summary/1"` |
| `meta` | object | the meta of section 16 for the `summary` command |
| `questions` | int | 150 |
| `runs` | list of objects | one per run made, in this order: `single/nemotron-off`, `single/nemotron-on`, `single/nemotron-off-2`, `single/haiku-1`, `single/haiku-2`, `single/sonnet`, `shared/nemotron-off`, `shared/haiku`. A repeat (section 13) comes right after its run. A run not made is left out; a failed or stopped run is kept |
| `setting`, `run` | string | as in `results/answers/<setting>/<run>.jsonl` |
| `label` | string | the run's `label` in `config/eval.toml` (section 23.3); a repeat has the label of its run |
| `status_counts` | object | each status of section 10.3 → its number of rows |
| `label_counts` | object | `correct`, `incorrect`, `declined` and `ungraded` → number of rows. While the run is not graded in full, that is while an `answered` row has no grade in `grader.jsonl`, these four are `null`, and so are the figures that need its labels: `value`, `ci95` and `correct` of each accuracy cell (`n` stays), `declined_rate`, and `citation_correct_among_correct`, `{"value": null, "n": null}` |
| `accuracy`, and each value of `by_doc_type` (`10k`, `10q`, `8k`, `Earnings`) and of `by_question_type` | object | `value`, which is `correct` / `n` as a fraction; `ci95`, its Wilson interval (section 13) as fractions; `correct` and `n`, ints (section 12.1) |
| `declined_rate`, `refused_rate` | float | the rows labelled `declined`, and the `refused` rows, as fractions of the run's 150 rows |
| `citation_correct`, `no_valid_citation`, `citation_correct_among_correct` | object | `value`, a fraction, and `n`, its denominator (section 12.3). While `results/retrieval/<setting>.jsonl`, which gives the passages' pages, does not exist, `citation_correct` and `citation_correct_among_correct` are `{"value": null, "n": null}`; `no_valid_citation` needs only the answer rows |
| `latency_s` | object | `ttfa_p50`, `ttfa_p90`, `total_p50` and `total_p90` in seconds, and `n` (section 12.4) |
| `tokens_mean` | object | `input` and `output` (section 12.5) |
| `cost_per_1000_usd` | object | `list`; `batch`, `null` for Nemotron; `basis`, a string (section 12.6). For Claude both figures include retried attempts, and `basis` is "list price, from the usage of every attempt, including retried attempts". For Nemotron, `list` is `null`, with a WARNING, when the run's meta gives no `wall_seconds` (section 12.6) |
| `latency_where`, `gpu_clocks` | string | as in `comparison.json`; `gpu_clocks` in the Nemotron entries only |
| `retrieval` | object | `single` and `shared`, each with `recall_at_10` and `mrr_at_10` of the fused list; `recall_at`, in which `fused`, `vector` and `fulltext` each map `"1"`, `"3"`, `"5"` and `"10"` to the mean page recall; and `n` (section 12.2). They are copied from `overall` of `results/retrieval/<setting>-summary.json` (section 23.1, `filings.retrieve`); the summary computes none of them. A setting without that file is left out |
| `main_comparison` | object | the object of `comparison.json` (section 18), for the runs in use: `nemotron-off` and `haiku-1`, or a failed run's repeat once it stands in for it (section 13). `from_repeat` is whether a repeat is in use. Every figure is `null`, as in the layout of section 18, while a run in use is not made or not graded in full, or while `results/grades/numeric.jsonl` does not exist, since the grader rule needs it. With `no verdict`, it holds the figures of the runs in use, the failed run's included; `provisional` is false, and `disclosed` is false for each check that has items, since nothing is disclosed |
| `other_comparisons` | list of objects | the comparisons of section 13, in its order, each with `setting`, `a`, `b`, `subset` (`null`, or the document or question type), `difference_points`, `ci95_bootstrap_points`, and `flips` (an int for `haiku-2` − `haiku-1` and for `nemotron-off-2` − `nemotron-off`, else `null`). The list always holds all thirteen, so that each keeps its place; `nemotron-off-2` − `nemotron-off` comes right after `haiku-2` − `haiku-1`. The subsets come in the order of `by_doc_type`, then of `by_question_type`. `a` and `b` name the runs compared: where a repeat stands in for its run (section 13), the repeat's name, such as `haiku-1-repeat`; a run not made keeps its name of section 13. `nemotron-off-2` − `nemotron-off` always names those two runs, even when a repeat stands in for `nemotron-off` elsewhere in the list, since section 13 does not make it then. A comparison with a run that is not made, or not graded in full, has `null` figures, and so does `nemotron-off-2` − `nemotron-off` whenever section 13 does not make it |
| `grader_checks` | object | `numeric_agreement` and `blind_agreement`, each `null` or an object with `value` (a fraction), `ci95` (Wilson), `agree` and `n`; `blind_agreement` is `null` while the owner's labels do not exist. `numeric_kappa`, a float, or `null` when no row has both labels or when kappa is undefined (section 11.2). `grader_repeat_changes`, `null` or an object with `changed` and `n` (section 11.4). `numeric_agreement` and `numeric_kappa` pool every row of `numeric.jsonl` whose `agree` is not `null`: every setting and run, a failed run and its repeat included. `numeric_agreement_by_run`, right after `numeric_agreement`, gives the same agreement per run (section 11.2): `null` while `numeric.jsonl` does not exist, else a list with one object for each entry of `runs` that has rows in `numeric.jsonl`, in the order of `runs`, with exactly the keys `setting`, `run`, `value`, `ci95`, `agree`, `n`, `unparsed` and `ungraded`. `n` counts the run's rows whose `agree` is not `null`, and `agree` those of them whose `agree` is true; `value` is `agree` / `n` and `ci95` its Wilson interval, `null` and `[null, null]` when `n` is 0. `unparsed` and `ungraded` count the rows left out: those whose `label` is `unparsed`, and those whose `grader_label` is `ungraded`. A row can count in both, and a row not graded, whose `grader_label` is `null`, never counts in `ungraded` |
| `grader` | object | `grades`, the rows of `grader.jsonl`; `ungraded`, those labelled `ungraded`; and `max_tokens_ungraded`, those of them with `max_tokens` among their `failures` (section 11.1, step 4), all ints. `usd`, the sum of the rows' `usd`, and `usd_per_grade`, `usd` ÷ `grades`, at the batch price paid (section 12.6) |
| `spend_usd` | float | the ledger total (section 15) when the summary was written |
| `prices` | list of objects | `item`, `price` and `date` of each price used, as in `comparison.json`, in this order: the model of each Claude run, once, in the order of `runs`; then, when `grader.jsonl` has rows, the grader's model and the Batch API; then, when there is a Nemotron run, the GPU. A model's `price` is `"$<input> / $<output> per million input / output tokens"`, with the `input` and `output` of its table in `[prices]` (section 23.3) to two decimals, such as `"$0.10 / $0.50 per million input / output tokens"`; the Batch API's item is `"Message Batches API"` and its price `"50 % of the list price, for the grader"`; the date of these is `[prices].date`. The GPU's item is `"g6.xlarge, us-east-1, on-demand"`, its price `"$0.8048 per hour"` and its date `[gpu].price_date`, `"2026-12-15"` |

**Errors.** `filings.summary` raises `ValueError`, and leaves `results/summary.json` as it was, when the results files do not fit together: a loud failure is better than a wrong published figure. It checks in this order and raises at the first fault it finds:

1. **`results/grades/grader.jsonl`**, as it is read. A key (setting, run, id) with more than one row raises, naming the file and the key, written `<setting>/<run>/<id>`, with the words `more than one row for`, as in `results/grades/grader.jsonl: more than one row for single/haiku-1/financebench_id_99901`. Section 16 has one row per key, and `grade` writes only keys that are not yet in the file (section 11.1), so a second row means that the file was changed by hand.
2. **The answer rows.** Each `results/answers/<setting>/<run>.jsonl` that the summary reads, a repeat's included, in the order of `runs`. Each message starts with the file's path relative to the repository and a colon, as in `results/answers/single/haiku-1.jsonl: no row for financebench_id_99901`, and ends with one of these, checked in this order:
   - `more than one row for <id>`, at the first row, in file order, whose id an earlier row has;
   - `no row for <id>`, for the first question of the question list, in its order, that has no row;
   - `<id> is not a question of the question list`, for the first such id in sorted order.
3. **Each run**, in the order of `runs`: its statuses, then its citations.
   - A row whose `status` is not one of section 10.3's raises, naming `<setting>/<run>`, the id and the status.
   - Where `results/retrieval/<setting>.jsonl` exists, each `answered` row whose `declined` is false needs a row of its id there with the same `prompt_sha256`, so that the pages of section 12.3 are those of the passages that the answer was given. The rows are checked in question order. A missing row raises with the words `no row in`, naming `<setting>/<run>`, the id and the file. A row with another `prompt_sha256` raises with the words `prompt SHA-256` and `differs`, naming the same three: the answer row's hash differs from the file's. Where the file does not exist, nothing is checked, and `citation_correct` and `citation_correct_among_correct` are `null` (above).
4. **`results/grades/grader-repeat.jsonl`**, with two checks in this order. A key (setting, run, id) with more than one row raises, at the first row, in file order, whose key an earlier row has, naming the file and the key, written `<setting>/<run>/<id>`, as in step 1: `grade --repeat` also keeps the file's earlier rows and adds only keys that are not yet in it (section 11.1). Then a row whose key has no row in `grader.jsonl` raises, naming the file and the key. Both checks come here, after step 3, and not as the file is read.

So every answer file is checked before any status, and the citations of a run before the statuses of the next. The `ValueError` of section 13's `impute`, for a `refused` row of `nemotron-off`, comes between steps 3 and 4, where the main comparison is computed, and only when its figures are not `null`.

The summary does not check `results/grades/numeric.jsonl` or `results/retrieval/<setting>.jsonl` for a key with more than one row. `numeric` and `retrieve` write those files whole each time they run, from their inputs, one row per key (sections 11.2 and 16), and keep no row of an earlier run, so the rows of two runs of the command never mix there. `grade` keeps the earlier rows of `grader.jsonl` and `grader-repeat.jsonl` when it runs again (section 11.1), which is why steps 1 and 4 check those two.

**Other errors.** The summary also stops at errors that the four steps do not list, each where the code meets it. Each leaves `results/summary.json` as it was, since the file is written last.

- An argument, which `main` does not take (section 23.1), makes argparse exit with status 2, before the gate.
- The gate's `FreezeError` (section 14) comes before any other file is opened; then the `FreezeError` of the `dataset` rule, which `load_test_questions` checks before it returns a question (section 14).
- Every results file is read before any figure is computed, in this order: `grader.jsonl`, with step 1; each answer file, with step 2, and right after it the run's table in `config/eval.toml`, through `run_config`, which raises `KeyError` for a run with no table (section 23.1), then, for a Nemotron run, its meta (section 12.6); for `single`, then `shared`, `results/retrieval/<setting>-summary.json` and `<setting>.jsonl`, whose chunk keys go through `parse_chunk_key` (section 23.1), which raises `ValueError`, naming the string, for one that is not a key of section 4; `numeric.jsonl`; `blind-summary.json`; `grader-repeat.jsonl`; and the ledger, whose lines `ledger_total` reads (section 15), raising `ValueError`, naming the ledger and the entry's number, for a line that is neither a reservation nor a settlement. So these errors come before step 3, and a run's `KeyError` before the checks of the next answer file.
- A JSON file, or a line of a JSON Lines file, that is not JSON raises `json.JSONDecodeError`, a `ValueError`, as the file is read, without naming the file. Empty lines of a JSON Lines file are skipped.
- A row or object without a key that section 16 gives it, or with a value of another type, raises the error that Python raises where the summary first reads it, such as `KeyError` or `TypeError`. This section does not fix which.
- It never meets some raises of the functions it calls, which its own checks and the files that the commands write rule out: those of `verdict_text`, of `impute` and `failed_run` for a row they cannot place, of `citation_correct` for a number outside the passages, and of `cohen_kappa` for a label outside its list. Section 23.1 gives each, and why.

**Warnings.** Besides that of section 12.6 for a run without `wall_seconds`, the summary logs two WARNINGs on the logger `filings.summary`, and goes on. As the answer files are read, `<setting>/<run> is not graded yet: its labels are null`, for each run with an `answered` row that has no row in `grader.jsonl`. And, when both runs of the main comparison in use are graded in full but `results/grades/numeric.jsonl` does not exist, `results/grades/numeric.jsonl does not exist: no verdict is written before the numeric check of the grader rule (SPEC 13); run python -m filings.numeric`. A summary written before the grading, or before the numeric check, meets them: its figures for those runs, or of the main comparison, are `null` (above).

**The README block.** `python -m filings.readme --write README.md` writes the lines between the line `<!-- results:begin -->` and the line `<!-- results:end -->`. Nothing outside the markers changes. CI runs `--check README.md`. No measured figure gets into README any other way.

- **No summary.** While `results/summary.json` does not exist, the block is the one line `No results yet.`
- **With a summary**, the block is these paragraphs, in this order, separated by one blank line:
  1. `**Main comparison.** ` followed by `main_comparison.verdict_text`.
  2. The table. Its header is `| Run | Configuration | Accuracy [95 % interval] | Citations correct | Total time p50 / p90 | Cost per 1,000 questions |`, then `|---|---|---|---|---|---|`, then one row per entry of `runs`, in order, with the cells `` `<setting>/<run>` ``, `label`, accuracy, citations, time and cost.
  3. One line for each of `single` and `shared` that `retrieval` holds, in that order: ``Retrieval, `<setting>` setting: page recall@10 <recall_at_10>, MRR@10 <mrr_at_10>.`` This paragraph is left out if `retrieval` holds neither.
  4. The grader: `The grader agrees with the numeric checker on <agree> of <n> single-number answers (<value>).` If `grader_checks.blind_agreement` is `null`, the sentence of section 11.3 follows ("The grader was checked against the deterministic numeric checker on the 52 single-number questions only. The planned blind check of answers by a person was not done, so the grader is not validated on the other questions."); otherwise ` It agrees with the owner's blind labels on <agree> of <n> items (<value>).`
  5. The line "Times are taken where each engine runs: Nemotron's on the GPU host, Claude's from the Mac over the internet (SPEC 12.4). Costs: Claude's at list price, including retried attempts; Nemotron's from GPU hours (SPEC 12.6)."
- **Formats.** A fraction x is written `format(100 * x, ".1f") + " %"`, and an interval of fractions as `"[" + format(100 * lo, ".1f") + ", " + format(100 * hi, ".1f") + "]"`.
  - Accuracy: the value, a space, the interval `ci95`, then `, <correct> of <n>`, for example `60.0 % [52.0, 67.5], 90 of 150`.
  - Citations: the value of `citation_correct`, then ` of <n>`.
  - Time: `format(total_p50, ".2f") + " / " + format(total_p90, ".2f") + " s"`.
  - Cost: `"$" + format(list, ".2f")`, from `cost_per_1000_usd`.
  - Retrieval figures: `format(x, ".3f")`.
- **`[X]`.** Each table cell, each retrieval figure, the verdict text, and each grader figure (from `<agree>` to the closing parenthesis) is written `[X]` on its own when any value it needs is `null` or missing. The rest of the block does not change (T17.2).
- **Markers and exit codes.** README must have exactly one line that is `<!-- results:begin -->` and, after it, exactly one line that is `<!-- results:end -->`. The file is everything up to and including the begin line, the block, a newline, and everything from the end line on. `--write` and `--check` read `--summary <path>` (default `results/summary.json`). `--check` returns 0 when the lines between the markers equal the block and 1 when they differ, and then logs both as an ERROR (section 23). If the markers are wrong, both return 2 and change nothing.

## 18. Website export

`python -m export.website --out site-export` writes three kinds of JSON file for the owner's website to render later. Each has `"schema": "filings-rag-mcp/site-export/1"`. Every figure not measured is `null`. Nothing in them names a person.

Every figure comes from `results/summary.json` (section 17). In `comparison.json`, `engines` holds the entries of `runs` whose setting is `single`, with the keys shown below; `main_comparison`, `grader_checks` and `prices` are copied unchanged; `retrieval` is `recall_at_10` and `mrr_at_10` of `retrieval.single`. Without `results/summary.json`, `engines` is empty and every other figure is `null`.

**Outside the freeze.** The export is the package `export/`, with its tests in `tests/export/`; both are outside the frozen paths (section 14). Its rules:

- it only reads `results/` (and HEAD from git, for `commit` in `project.json`), and writes the site data, under `--out`;
- nothing in the frozen paths imports it (TESTING H6);
- adding or changing it, or this section, needs no amendment: it changes no result. Every number in `project.json` and `comparison.json` equals the matching value of `results/summary.json`, and every number in a trace that of its `results/` row (T18.5). LOG records each change, with its date and reason.

**Written at M12** (PLAN). The format of the traces is settled then, in this section, once the website page is designed from real results; the tests (TESTING 18) are written next, before the export code. The trace below is a draft. It holds texts that no file in `results/` holds: the question, the reference answer, the passage texts, and the document's company, form and link (section 16). M12 settles where they come from, within the rules above, or leaves them out. A trace for a question with no results is not defined yet.

**`site-export/project.json`:**

```json
{
  "schema": "filings-rag-mcp/site-export/1",
  "title": null,
  "summary": "Question answering over SEC filings with page citations, served over MCP, and a measured comparison of an open 9B model on one L4 GPU with Claude.",
  "status": "specification",
  "generated_utc": "2026-12-15T00:00:00Z",
  "commit": "<git commit>",
  "dataset": {
    "name": "FinanceBench, open sample",
    "questions": 150,
    "license": "CC BY-NC 4.0",
    "license_url": "https://creativecommons.org/licenses/by-nc/4.0/",
    "citation": "Islam, Kannappan, Kiela, Qian, Scherrer and Vidgen, FinanceBench: A New Benchmark for Financial Question Answering, arXiv:2311.11944, 2023",
    "url": "https://huggingface.co/datasets/PatronusAI/financebench",
    "changes": "Questions and reference answers are shown unchanged; the passages, model answers and grades come from this project."
  },
  "links": {"repository": null, "engineering_workflow": "docs/AGENT-WORKFLOW.md"}
}
```

`title` stays `null` until the owner chooses the display name ([PLAN](PLAN.md)).

**`site-export/comparison.json`:**

```json
{
  "schema": "filings-rag-mcp/site-export/1",
  "setting": "single",
  "questions": 150,
  "engines": [
    {
      "run": "nemotron-off",
      "label": "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4",
      "accuracy": {"value": null, "ci95": [null, null], "correct": null, "n": 150},
      "by_doc_type": {"10k": {"value": null, "ci95": [null, null], "correct": null, "n": 112}, "10q": {"…": "…"}, "8k": {"…": "…"}, "Earnings": {"…": "…"}},
      "by_question_type": {"domain-relevant": {"value": null, "ci95": [null, null], "correct": null, "n": 50}, "metrics-generated": {"…": "…"}, "novel-generated": {"…": "…"}},
      "declined_rate": null,
      "citation_correct": {"value": null, "n": null},
      "latency_s": {"ttfa_p50": null, "ttfa_p90": null, "total_p50": null, "total_p90": null, "n": null},
      "tokens_mean": {"input": null, "output": null},
      "cost_per_1000_usd": {"list": null, "batch": null, "basis": "GPU wall-clock hours × $0.8048 per hour (AWS price list, read 2026-12-15), GPU assumed busy the whole time, at stock clocks"},
      "latency_where": "on the GPU host over the loopback address, 8 requests in flight",
      "gpu_clocks": "stock: every clock lock reset before the session; the SM clocks and clock event reasons sampled during the runs are in the run meta"
    }
  ],
  "main_comparison": {
    "a": "nemotron-off", "b": "haiku-1",
    "a_label": "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens",
    "b_label": "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens",
    "difference_points": null, "ci95_bootstrap_points": [null, null], "ci95_tango_points": [null, null],
    "margin_points": 10, "verdict": null, "provisional": null, "from_repeat": null, "verdict_text": null,
    "favouring_nemotron": {"difference_points": null, "ci95_bootstrap_points": [null, null], "ci95_tango_points": [null, null], "verdict": null},
    "grader_agreement": {
      "numeric_checker": {"difference_points": null, "ci95_points": [null, null], "n_a": null, "n_b": null, "disclosed": null},
      "blind": {"difference_points": null, "ci95_points": [null, null], "n_a": null, "n_b": null, "disclosed": null}
    },
    "sensitivity": {"refusals_count": null, "numeric_checker": null},
    "mcnemar_p": null,
    "imputed_rows": {"primary": {"a": null, "b": null}, "favouring_nemotron": {"a": null, "b": null}, "refusals_count": {"a": null, "b": null}}
  },
  "retrieval": {"recall_at_10": null, "mrr_at_10": null},
  "grader_checks": {"numeric_agreement": null, "numeric_agreement_by_run": null, "numeric_kappa": null, "blind_agreement": null, "grader_repeat_changes": null},
  "prices": [{"item": "claude-haiku-5-5", "price": "$0.10 / $0.50 per million input / output tokens", "date": "2026-11-03"}],
  "notes": []
}
```

In `main_comparison`, `verdict` is one of `passes`, `inferior`, `inconclusive`, `inconclusive (grader)` and `no verdict`; `verdict_text` is the whole text reported, from section 13: the provisional prefix if any, the wording with the repeat ending if any before its full stop, and the sentence of each disclosed check. An `inferior` verdict's wording begins "Nemotron is worse by more than 10 points: …". `favouring_nemotron` holds the difference, intervals and verdict of the intervals under the imputation favouring Nemotron; `grader_agreement` holds d and its Newcombe interval for each check, with `disclosed` true when it is disclosed next to the verdict. `imputed_rows` holds, for each rule and side, the counts that `impute` returns (section 23.1), for example `{"error": 2, "not_run": 1}`.

There is one entry in `engines` per run of the `single` setting. `batch` is `null` for Nemotron. For the Claude runs, `latency_where` is "from the Mac over the internet to the API, 8 requests in flight", and `cost_per_1000_usd.basis` is the Claude basis of section 17, which says that the figures include retried attempts. `gpu_clocks` is only in the Nemotron entries.

**`site-export/traces/<financebench_id>.json`**, for three questions fixed before any run: `financebench_id_01028` (domain-relevant), `financebench_id_10130` (metrics-generated, two evidence items) and `financebench_id_00299` (novel-generated). They are chosen with `rng = random.Random(20261215)`: for each question type in sorted order, the id at index ⌊rng.random() × count⌋ of that type's ids in file order. Each file, as drafted (M12 settles it):

```json
{
  "schema": "filings-rag-mcp/site-export/1",
  "financebench_id": "financebench_id_10130",
  "attribution": "Question and reference answer from FinanceBench (Islam et al., 2023), CC BY-NC 4.0, shown unchanged",
  "question": "…",
  "doc": {"doc_id": "CORNING_2020_10K", "company": "Corning", "form": "Form 10-K", "source_url": "…"},
  "gold": {"answer": "…", "evidence_pages": [70, 72]},
  "retrieval": {
    "setting": "single",
    "passages": [{"label": "P1", "chunk": "CORNING_2020_10K:p70:c0", "page": 70, "text": "…", "citation_url": "…#page=70", "on_gold_page": true}]
  },
  "answers": [
    {
      "run": "nemotron-off",
      "visible_answer": "…",
      "final_answer": "…",
      "citations": [1, 3],
      "citation_correct": true,
      "grade": {"label": "correct", "reason": "…"},
      "numeric_check": "correct",
      "ttfa_s": null,
      "total_s": null
    }
  ]
}
```

The passage texts in these three files are short quotations from public filings, with links to the source. Whether they are published is part of the owner's publishing decision.

`site-export/` is git-ignored. The export carries FinanceBench's attribution and license: `dataset` in `project.json`, and `attribution` in each trace, as NOTICE does. Publishing it on the owner's own website is non-commercial use under CC BY-NC 4.0: the owner confirmed on 2026-12-15 that the website is non-commercial (LOG). Whether anything is published is the owner's to-do 6 (PLAN).

## 19. EDGAR live path (demo, not evaluated)

**Client.** `filings/edgar.py` uses standard-library HTTP (`urllib.request`), and every request goes through section 20.

**User-Agent.**

- It is the environment variable `SEC_USER_AGENT`, which is set only by `uv run --env-file .env …`. The owner writes `.env`.
- If it is missing or empty, the client stops with an error before any request.
- The value is never printed, logged or written to a file.
- Headers: `User-Agent` and `Accept-Encoding: gzip, deflate`.

**Rate.** At most 2 requests per second: at least 0.5 s between the starts of two requests (monotonic clock), across the process. Before each attempt, retries included, the client sleeps until 0.5 s of `clock()` have passed since the previous start; one client serves the whole process.

**On a 403:**

- The request is not retried. The client writes `data/edgar/STOP-403` with the UTC time and the URL, creating its folder if it is missing, and stops.
- While the marker is less than 10 minutes old, every request raises without touching the network.
- Nothing routes around a 403: no other user agent, host or proxy, and no change of request pattern.

**The opener.** `EdgarClient` sends every request through an injected `opener`, `urllib.request.urlopen` by default, so that the tests never touch the network:

- It is called as `opener(request, timeout=30.0)`, where `request` is a `urllib.request.Request` for the URL with the two headers above. (`Request` stores header names capitalised: `request.get_header("User-agent")`.)
- It returns a response with `.status` (an int from 200 to 299), `.headers.get(name)` and `.read() -> bytes`. The client calls `.close()` once it has read the body.
- Any other status raises `urllib.error.HTTPError`, with `.code` and `.headers`, as `urlopen` does; a network failure raises `urllib.error.URLError`, `ConnectionError` or `TimeoutError`.

`EdgarClient.get(url)` does, in this order:

1. `check_window(now())`: inside the window of this section it raises `ValueError`, and nothing is sent.
2. If `stop_file` exists and the UTC time on its first line is less than 10 minutes before `now()`, it raises `EdgarStopped` (a `RuntimeError`), and nothing is sent. Every client reads the marker, in this process or a later one.
3. `call_with_backoff(attempt, max_attempts=5, classify=http_failure, sleep=sleep, rand=rand, now=now)` (section 20). Each attempt waits for the rate, then calls the opener. On an `HTTPError` with code 403, the attempt writes `stop_file` (the UTC time on the first line, the URL on the second) and raises `EdgarStopped`, which `http_failure` classifies as `status=None`: it is never retried. 429, 5xx and network errors are retried; 400, 401 and 404 re-raise their `HTTPError` at once.
4. It decodes the body (Storage, below), and returns `Fetched`.

**The command.** `python -m filings.edgar fetch` runs `main` (section 23.1). Its keyword arguments are `environ` (`None`: `os.environ`), `opener` (`urllib.request.urlopen`), the `clock`, `now`, `sleep` and `rand` of section 23, which it gives to the client, and `gate` (`None`: the `GateInfo` of the meta, Storage, below); the tests pass fakes (T19.2).

- It reads the user agent with `user_agent_from_env(environ)`, which raises `ValueError` when the variable is missing or empty. Then `main` logs an ERROR naming `SEC_USER_AGENT` and returns 2, before any request.
- It makes one `EdgarClient` with `stop_file=Path("data/edgar/STOP-403")` and calls `fetch_demo(client, Path("data/edgar"), Path("results/edgar-demo.json"), gate=gate)`.
- It returns 0 when the 6 documents are stored, and 1 after `EdgarStopped` or any other error, which it logs as an ERROR without the user agent.

`fetch_demo(client, out_dir, results, *, gate=None)` takes the three companies below in order. For each, it gets the submissions JSON and stores it as `out_dir/CIK{cik:010d}.json`. In it, `filings.recent` holds the parallel lists `form`, `accessionNumber` and `primaryDocument`, newest first; the latest 10-K is the first index whose `form` is `10-K`. It gets that primary document and stores it as `out_dir/{cik}/{accession without dashes}/{primaryDocument}`. Last, it writes `results` (Storage, below).

**Other statuses:**

- 429 and 5xx are retried by section 20, honouring `Retry-After`.
- 400, 401 and 404 are never retried.

**Date window.** The client sends no request while the UTC date or the America/New_York date falls between 2027-01-10 and 2027-01-18, both included. That is from 2027-01-10 00:00 UTC to 2027-01-19 00:00 in New York (05:00 UTC).

**Requests.**

- `https://data.sec.gov/submissions/CIK{cik:010d}.json`;
- then the primary document of the latest 10-K, `https://www.sec.gov/Archives/edgar/data/{cik}/{accession without dashes}/{primaryDocument}`.

The demo covers three companies with older filings in FinanceBench, so a newer filing sits next to the evaluated ones: 3M (CIK 66740), PepsiCo (CIK 77476) and Verizon (CIK 732712). That is 2 requests each, 6 in all. CHECK: the names and CIKs against the submissions JSON when it is fetched.

**Storage.** A response with `Content-Encoding: gzip` or `deflate` is decompressed as soon as it is read (with `gzip.decompress` or `zlib.decompress`), because `urllib` does not do it; any other encoding is an error (`decode_body` raises `ValueError`, naming it), and no `Content-Encoding` header means the body as received. The decompressed body is what is stored in `data/edgar/` (git-ignored), measured and hashed. `results/edgar-demo.json` records each URL, the fetch time, the `Content-Encoding` received, and the size and SHA-256 of the decompressed body, but never the user agent: `{"meta": <section 16>, "fetches": [{"url": str, "fetched_utc": str, "content_encoding": str or null, "size": int, "sha256": str}, …]}`, in request order. `sha256` is the SHA-256 of the decompressed body as 64 lowercase hex digits, `hashlib.sha256(body).hexdigest()`, here and in `Fetched`. `fetch_demo` creates `out_dir`, the folders under it and the folder of `results` as it needs them (`mkdir(parents=True, exist_ok=True)`).

The meta is `run_meta(["filings.edgar", "fetch"], gate, started, ended)` (section 16), with the times from the client's `now`. The demo reads no FinanceBench question, so it calls no gate. When `gate` is `None`, it is `filings.freeze.dev_info(root)`, where `root` is the repository root found from the package's path, `Path(filings.__file__).resolve().parent.parent`, and not the working folder. The tests run in a temporary folder that is not a git repository, and pass a `GateInfo` (T19.2, T19.9).

**Pages.** The primary document (HTML or inline XBRL) is split at CSS page breaks:

- A start tag whose `style`, lowercased with whitespace removed, contains `page-break-before:always` or `break-before:page` starts a new page before the tag.
- A style with `page-break-after:always` or `break-after:page` starts one after the element ends, at once for a void element such as `<hr>`.
- A break counts wherever its tag is, inside a hidden element too (below): it starts a new page though that element's text is left out.
- Every page is kept, an empty one too: a break before any text gives an empty page 1, two breaks with no text between them an empty page, and a break after the last text an empty last page. An empty page is stored and counted (section 3.2).

**Text.**

- All text outside `head`, `script`, `style`, `ix:header`, and elements whose style contains `display:none`.
- Each run of whitespace in a text node, as Python's `\s` matches it (a no-break space too), becomes one space.
- The end of `p`, `div`, `br`, `tr`, `li`, `h1` to `h6` and `table` adds `"\n"`; the end of `td` and `th` adds `" "`.
- Then section 3.2 applies.

A document with no page break is an error (`split_html_pages` raises `ValueError`), because its page numbers would mean nothing. Pages are numbered from 1 in document order. They are the split's numbers, not the printed page numbers, and the citation label says so.

**Corpus.** `edgar`, stored by `python -m filings.ingest --corpus edgar` from the files that `results/edgar-demo.json` lists (section 23.1):

- The doc_id is `EDGAR_{cik}_{accession}`, with the CIK and the accession as in the document's URL: no leading zeros and no dashes, for example `EDGAR_66740_000006674025000010`.
- The form is `"Form "` followed by the form that the submissions JSON gives the accession: `Form 10-K` (section 4).
- The company is the name given above for the CIK: `3M`, `PepsiCo` or `Verizon`.
- The source URL is the document's URL.

**Tests** use hand-made HTML and JSON fixtures. A guard makes any socket connection in a test fail (T19.8).

## 20. Backoff helper

`filings/backoff.py` imports only the standard library.

**Delay.** `retry_delay(attempt, u, base=1.0, cap=60.0) = u × min(cap, base × 2**attempt)`. This is full jitter. `attempt` is 0 for the first retry, and u comes from `random.random()`, which can be injected.

**`Retry-After`.** When a response carries the header (429 and 503 in practice), its value replaces the computed delay. The value is either non-negative seconds (integer or decimal) or an HTTP-date, which gives the seconds until that time (at least 0). Above 300 s, the helper gives up at once: it raises `RetryAfterError` with the message `Retry-After of <seconds> s is above 300 s`, the seconds written with `format(seconds, "g")` (`Retry-After of 301 s is above 300 s`), `from` the attempt's exception. A value it cannot read is ignored.

**Retried:**

- HTTP 408, 429, 500, 502, 503, 504 and 529;
- network errors: connection refused or reset, timeouts, failed name lookups;
- for Claude, also the SDK's `APIConnectionError` and `APITimeoutError`, and an `APIStatusError` with one of the statuses above, raised before or during the stream. An `error` event in the middle of a stream arrives with the stream's status, 200, so its status is taken from its type (section 23.4). A stream that fails is restarted from the beginning, and its partial output is thrown away.

**Never retried:** every other status, including 400, 401, 403, 404, 413 and 422.

**Attempts in total**, the first included: Claude 6, EDGAR 5, vLLM on the loopback 3.

**Other rules.**

- Sleep, random and clock are parameters, so tests do not wait.
- There is a synchronous and an `async` form.
- Each retry is logged, before its wait, as a WARNING of the logger `filings.backoff`, exactly `retry <k> of <n>: <cause>, waiting <delay> s`: k counts the retries from 1, n is `max_attempts` − 1, the cause is `status <status>`, or `network error` for a network failure, and the delay has two decimals. For example: `retry 1 of 5: status 503, waiting 0.50 s`. The line never holds a header or a credential.

## 21. Development set

**Documents.** 6 files from the same PDF commit, of companies that are not among FinanceBench's 32. Sizes and git blobs are in DATA.md. `dev/documents.json`, written at data prep, gives the fields that FinanceBench's rows give for its own documents:

| `doc_id` | `company` | `doc_type` |
|---|---|---|
| `APPLE_2022_10K` | Apple | `10k` |
| `MCDONALDS_2022_10K` | McDonald's | `10k` |
| `ORACLE_2023_10K` | Oracle | `10k` |
| `SALESFORCE_2023_10K` | Salesforce | `10k` |
| `EBAY_2023Q2_10Q` | eBay | `10q` |
| `INTEL_2023Q1_EARNINGS` | Intel | `Earnings` |

The source URL of each is its PDF's GitHub URL at the pinned commit (section 8).

**`dev/documents.json`** is a JSON array with one object per document, in the order of the table, each with exactly the keys `doc_id`, `company`, `doc_type` and `source_url`, all strings. Its first entry:

```json
{"doc_id": "APPLE_2022_10K", "company": "Apple", "doc_type": "10k",
 "source_url": "https://github.com/patronus-ai/financebench/blob/cc39aeb4afdf33909ee1412188bf89035950c2eb/pdfs/APPLE_2022_10K.pdf"}
```

**Questions.** 30, 5 per document:

- 10 in the spirit of each FinanceBench question type:
  - metrics-generated: a figure or ratio from the statements;
  - domain-relevant: a question an analyst would ask about the business;
  - novel-generated: one that needs reading and a step of reasoning.
- At least 10 have a single-number answer (`answer_kind` `number`), and so do at least 10 of the items that the check keeps (below), those of `dev/questions.jsonl`.

**How they are written.** Separately from the code, from those 6 PDFs and this section only, without reading the 150 FinanceBench questions, so that no development question paraphrases a test question. Each item has:

- `dev_id` (`dev-01` … `dev-30`), `doc_id`, `question`, `answer`;
- `evidence`, a list of {`page` (counted from 1, as the parser counts them; never shifted), `quote` (verbatim from the page up to line breaks and spacing, which the check below ignores: a quote may join two lines of the page with a space)};
- `question_type`, and `answer_kind` (`number` or `words`).

An item lists the pages that it needs, each once. A fact that the document prints again on another page does not add that page: page recall and citation correctness count only the pages listed (section 12.2, known limitation).

**`dev/questions.jsonl`** holds one JSON object per line, in `dev_id` order, each with exactly these keys: `dev_id` (string), `doc_id` (string, one of the 6), `question` and `answer` (strings), `evidence` (a list of at least one object with exactly `page`, an integer of at least 1, and `quote`, a string), `question_type` (one of the three types of section 1) and `answer_kind` (`number` or `words`). A synthetic line:

```json
{"dev_id": "dev-01", "doc_id": "APPLE_2022_10K", "question": "What total does the example table give for 2022, in USD millions?",
 "answer": "$1,234", "evidence": [{"page": 3, "quote": "Total 1,234"}], "question_type": "metrics-generated", "answer_kind": "number"}
```

`load_dev_questions` joins each item with its document's entry in `dev/documents.json`: `Question.company` and `doc_type` come from there, `justification` is `""`, and `gold_pages` is `(doc_id, page)` for each evidence item in list order, the pages as they are. An item that lacks a key, has another type, or names a `doc_id` missing from `dev/documents.json` makes it raise `ValueError`, naming the item's `dev_id`.

**How they are checked.** An independent second pass reads the PDF pages and the items, not the first pass's notes:

- every quote's `alnum_stream` (section 3.3) must not be empty, since the empty string is in every page, and must be found within the `alnum_stream` of its page;
- every answer is worked out again, from the pages, before the item's answer and evidence are read: the second pass first sees only each item's `dev_id`, `doc_id`, `question`, `question_type` and `answer_kind`, and writes down its own answer to every item, with the pages it used, before it reads any item's answer. It then judges whether the two answers agree. Numbers agree when they are equal at the precision that the question asks for, or else at that of the item's answer. Words agree when they state the same facts; detail that one answer has and the other lacks counts against it only if it contradicts the other. This is how the check of M4 ran (LOG, 2026-12-17, "Development set, checked");
- the evidence pages alone must be enough to answer the question, and each of them must hold part of what is needed;
- the question must have one correct answer in the document, and name what it needs (company, period, unit).

An item is dropped if it fails one of these checks, the two passes disagreeing on its answer among them, or if the second pass is unsure of it. It is not edited until it passes, and its `dev_id` is not reused. The dropped items are recorded in `dev/dropped.json`, committed with `dev/questions.jsonl`: `{"dropped": ["dev-07", …]}`, the `dev_id` of each dropped item in order (an empty list if none is dropped). The number dropped is the length of that list.

**Use.**

- `dev/questions.jsonl` is committed.
- Development runs use corpus `dev`, with the same code and settings. They are the only runs before the freeze.
- A setting changed because of a development result is an amendment to this document, made before the freeze.

## 22. CI

GitHub Actions runs on push and pull request:

- `uv sync --locked`;
- `uv run ruff check` and `uv run ruff format --check`;
- `uv run pytest -q`, with a pgvector service container (the image of section 1, by digest) on `127.0.0.1:5435` for the `db` tests;
- `uv run python -m filings.readme --check README.md`.

CI has no API credentials, no models, no PDFs and no GPU. No test calls the Anthropic API: the Claude client is always a fake (TESTING). The tests that need the others are skipped, with the reason, and never passed.

**Test markers:**

| Marker | What the test needs |
|---|---|
| `db` | PostgreSQL at 127.0.0.1:5435 |
| `model` | the embedding model files |
| `data` | the FinanceBench file and PDFs, or the development PDFs |
| `gpu` | the GPU host; runs only there, with `-m gpu` |

A plain `uv run pytest -q` deselects `gpu` (`addopts` in `pyproject.toml`, `-m "not gpu"`), runs every other test whose needs are present, and skips the rest, with the reason. There is no `api` marker. TESTING gives the command for the `gpu` tests and the rules of the network guard.

## 23. Published interface

The package `filings/` sits at the repository root and runs as `python -m filings.<module>` from the root. The tests call the names below; anything not listed is internal. Dataclasses are frozen. Every command module of section 16 has `main(argv: list[str] | None = None) -> int`, which `python -m` runs.

`filings/__init__.py`, `filings/hostrun.py`, `filings/backoff.py` and `filings/config.py` import only the standard library and each other (T10.11), so that they run on the GPU host without the project's environment.

**Errors.** The package's own exceptions all subclass `RuntimeError`: `FreezeError` (`filings.freeze`), `PacketError` and `PreflightError` (`filings.hostrun`), `RetryAfterError` (`filings.backoff`) and `EdgarStopped` (`filings.edgar`). An exception raised because another was caught is raised `from` it, so that the original is its `__cause__`. Where a check of this document raises, it names the class; a row of TESTING that names a class expects that class or a subclass of it.

**Time, sleep and jitter.** Four callables are injected wherever the code reads a time, waits or draws jitter, so that tests never wait and never depend on the date:

| Name | What it gives | Default |
|---|---|---|
| `clock` | monotonic seconds: send and arrival times, the EDGAR rate, the stop line | `time.monotonic` |
| `now` | the current time, a timezone-aware `datetime` in UTC | `filings.backoff.utc_now`, which returns `datetime.now(UTC)` |
| `sleep` | a wait of the given seconds | `time.sleep`; in an `async` function, `asyncio.sleep`, awaited |
| `rand` | u in [0, 1), the jitter of section 20 | `random.random` |

- A function takes, as keyword-only arguments with these names, exactly those that it uses itself or passes on, and passes them to every function it calls that takes them. The signatures below name them without their defaults, which are always those of the table.
- The commands' `main` functions use the defaults. Two also take them, for their tests: `filings.edgar.main` the four (T19.2), and `filings.grade.main` `now`, `sleep` and `rand`, with a `client` (T11.13).
- A function that only computes with a time takes the time itself, not a callable: `parse_retry_after(value, now)`, `check_window(now)`, `run_meta(…, started, ended)` and `build_freeze(…, frozen_utc)`.
- Every UTC time written to a file is `now()` in the form `YYYY-MM-DDTHH:MM:SSZ`, truncated to the second.

**Messages.** Messages for a person (progress, warnings and errors) go through `logging`, to the logger `logging.getLogger(__name__)` of the module that writes them: progress at INFO, problems at WARNING or ERROR. Each command's `main` first calls `logging.basicConfig(level=logging.INFO, format="%(message)s")`, which sends them to stderr and does nothing when the root logger already has handlers, as under pytest. stdout carries only machine-readable output: the MCP protocol of `filings.mcp_server`. The other commands write nothing to stdout. No message holds a credential, the user agent of section 19 or a request's headers. A message, logged or an exception's, names a page as `page <n>`, with n counted from 1 as in section 3.1, and an item of the blind packet as `item <k>`, with k its number in `key.json` (section 11.3): the number in decimal, as a word of its own.

**Exit codes.** `python -m` exits with the status that `main` returns: 0 when the command has done its work. A command line that argparse refuses exits with status 2 before anything else is done; argparse writes its usage and `--help` texts itself. A failed check raises its exception, which `main` lets propagate, so the command exits with status 1 and the traceback on stderr. Three commands give other statuses, as their sections say: `hostrun --clocks` 3 (section 10.1), `filings.readme` 1 and 2 (section 17), and `filings.edgar` 1 and 2 (section 19), which logs its errors instead of raising them.

**Paths.** Every command runs from the repository root, and the paths of this document are relative to it (section 16). A command creates the folders of the files it writes as it needs them (`mkdir(parents=True, exist_ok=True)`).

### 23.1 Modules

**`filings.config`** (standard library only, with `tomllib`):

- `load_eval(path: Path = Path("config/eval.toml")) -> dict`, the parsed file (23.3).
- `run_config(eval_cfg: dict, run_name: str) -> dict` builds the **run dict** that `request_body`, `preflight`, `run_requests`, `run_setting` and `run_prompts` take, from the table `[runs.<run_name>]` and its engine's table. A name ending in `-repeat` (section 13) takes the table of the name without the suffix, and `name` keeps the suffix. An unknown name raises `KeyError`, naming it. A table whose `engine` is neither `"vllm"` nor `"claude"` raises `ValueError`, `run '<name>': unknown engine '<engine>' in config/eval.toml`; no command writes that file, and T14.4 holds it to section 23.3, where every run has one of the two. The table's `label` is left out. A run dict has exactly these keys:

  | Key | Type | vLLM run (`engine = "vllm"`) | Claude run (`engine = "claude"`) |
  |---|---|---|---|
  | `name` | str | the name given | the name given |
  | `engine` | str | `"vllm"` | `"claude"` |
  | `model` | str | `[vllm].served_model`, that is `"nemotron-fp8"` | the run's `model` |
  | `max_tokens` | int | the run's | the run's |
  | `concurrency` | int | `[vllm].concurrency` | `[claude].concurrency` |
  | `max_attempts` | int | `[vllm].max_attempts` | `[claude].max_attempts` |
  | `system` | str | the run's: `"/no_think"` or `"/think"` | absent |
  | `reasoning` | bool | true if `system` is `"/think"` | absent |
  | `temperature` | float | the run's, as a float | absent |
  | `top_p` | float or None | the run's, or `None` if its table has none | absent |
  | `seed` | int | the run's | absent |
  | `max_model_len` | int | `[vllm].max_model_len` | absent |
  | `base_url` | str | `[vllm].base_url` | absent |
  | `effort` | str | absent | the run's |

  With the values of 23.3, `run_config(cfg, "nemotron-off")` is `{"name": "nemotron-off", "engine": "vllm", "model": "nemotron-fp8", "max_tokens": 2048, "concurrency": 8, "max_attempts": 3, "system": "/no_think", "reasoning": False, "temperature": 0.0, "top_p": None, "seed": 0, "max_model_len": 32768, "base_url": "http://127.0.0.1:8000"}`, and `run_config(cfg, "haiku-1-repeat")` is `{"name": "haiku-1-repeat", "engine": "claude", "model": "claude-haiku-5-5", "max_tokens": 16384, "concurrency": 8, "max_attempts": 6, "effort": "medium"}` (T10.18).
- The commands pass the run dict's `concurrency` and `max_attempts` to the functions that take them.

**`filings.textnorm`:** `clean_page_text(raw: str) -> str`; `norm_text(s: str) -> str`; `alnum_stream(s: str) -> str`; `shingles(s: str) -> set[tuple[str, ...]]` (3 words); `containment(part: set, whole: set) -> float`.

**`filings.parse`:** `parse_pdf(path: Path) -> list[str]`, the clean text of each page; item i is page i + 1. It raises `RuntimeError` for a file that does not open or a page whose text call raises (section 3.1).

**`filings.questions`:**

- `Question`: `id` (the `financebench_id`, or the `dev_id` of section 21), `question`, `answer`, `justification` (`""` in the development set), `doc_id`, `doc_type`, `question_type`, `company`, `gold_pages: tuple[tuple[str, int], ...]` (one per evidence item, counted from 1, duplicates kept; section 3.1) and `answer_kind` (`"number"` or `"words"` in the development set, `None` for FinanceBench).
- `load_questions(path: Path) -> list[Question]` reads a file in the row format of section 1, in file order, and adds 1 to each `evidence_page_num`. In the code, only `filings.freeze.load_test_questions` calls it on the FinanceBench file (section 14); the tests call it on that file (the `data` tests) and on handmade files in the same format (T1.3).
- `load_dev_questions(path: Path, documents: Path) -> list[Question]` reads `dev/questions.jsonl` with `dev/documents.json` (section 21), and keeps the pages as they are.
- `DocumentInfo`: `doc_name`, `company`, `doc_type`, `doc_link`. `load_documents(path: Path) -> list[DocumentInfo]` reads only these four fields of the FinanceBench file: one entry per document, sorted by `doc_name` in code-point order. Two rows of one document that differ in one of the four fields make it raise `ValueError`, naming the document.

**`filings.chunk`:**

- `window_bounds(n_tokens: int, size: int = 384, stride: int = 320) -> list[tuple[int, int]]`.
- `Chunk`: `doc_id`, `page`, `index`, `text`, `start` and `end` (character offsets in the clean page text), `n_tokens` (the tokens of its window, section 4), and the property `key`. `chunk_page(doc_id: str, page: int, text: str, tokenizer, size: int = 384, stride: int = 320) -> list[Chunk]`.
- `chunk_key(doc_id: str, page: int, index: int) -> str`; `parse_chunk_key(key: str) -> tuple[str, int, int]`; `chunk_order(key: str) -> tuple[str, int, int]`.
- `form_label(doc_type: str) -> str`, which raises `ValueError` for a value other than the four of section 4; `header(company: str, form: str, doc_id: str, page: int) -> str`.
- `embed_text(header: str, text: str, tokenizer, limit: int = 510) -> str` returns `header + "\n" + text`, and raises `ValueError` if that has more than `limit` tokens without special tokens (section 4).
- A tokenizer is any object whose `encode(text, add_special_tokens=False)` returns an object with `.ids` and `.offsets`. T4.2 and T4.6 use fakes.

**`filings.embed`:** `QUERY_INSTRUCTION`; `load_tokenizer(model_dir: Path) -> tokenizers.Tokenizer`, with truncation and padding off; `Embedder(model_dir: Path, threads: int = 4, batch: int = 32)`, with:

- `.session`, the `onnxruntime.InferenceSession`, whose `get_providers()` and `get_session_options()` T5.4 reads;
- `.tokenizer`;
- `.embed_passages(texts: list[str]) -> numpy.ndarray` (n × 768, float32);
- `.embed_query(text: str) -> numpy.ndarray` (768,), which raises `ValueError` when `QUERY_INSTRUCTION + text` has more than 510 tokens without special tokens (section 5).

**`filings.db`:**

- `DEFAULT_DSN = "host=127.0.0.1 port=5435 dbname=filings user=filings"`.
- `check_dsn(dsn: str, environ: Mapping[str, str] | None = None) -> None`, the guard of section 2. It raises `ValueError` at the first check that fails, in the order of section 2, with a message that starts with the field's name and `": "`; `environ` defaults to `os.environ`.
- `connect(dsn: str | None = None, read_only: bool = False) -> psycopg.Connection` takes `FILINGS_DSN`, or else `DEFAULT_DSN`, when `dsn` is `None`. It calls `check_dsn` before `psycopg.connect`, which T2.2 replaces with a fake. With `read_only`, the session is read-only (T8.6).
- `create_schema(conn) -> None` runs the statements of 23.2.

**`filings.ingest`** parses, chunks, embeds and stores the documents of one corpus (sections 3 to 5 and 23.2). It reads the FinanceBench file only through `load_documents`, after checking it against its pin, and calls no gate (section 14).

- `IngestDocument`: `doc_id`, `corpus`, `company`, `form`, `source_url`, `path` (the file, a `Path` from the repository root) and `sha256`, the SHA-256 that the file must have: its pin.
- `corpus_documents(corpus: str, repo: Path) -> list[IngestDocument]` lists the documents of `financebench`, `dev` or `edgar`, sorted by `doc_id` in code-point order, from these files under `repo`. It reads no PDF or HTML document.

  | Corpus | Documents | `doc_id` | `path` | `sha256` | `company` | `form` | `source_url` |
  |---|---|---|---|---|---|---|---|
  | `financebench` | `load_documents(Path("data/financebench/financebench_merged.jsonl"))`, the file of `[sources].dataset_file` (23.3) | `doc_name` | `data/financebench/pdfs/<doc_name>.pdf` | its line in `pins/financebench.sha256` | `company` | `form_label(doc_type)` | `doc_link` |
  | `dev` | `dev/documents.json` (section 21) | `doc_id` | `data/dev/pdfs/<doc_id>.pdf` | its line in `pins/dev.sha256` | `company` | `form_label(doc_type)` | `source_url` |
  | `edgar` | the document fetches of `results/edgar-demo.json` (below) | `EDGAR_<cik>_<accession>` | `data/edgar/<cik>/<accession>/<name>` | the fetch's `sha256` | `3M`, `PepsiCo` or `Verizon`, by the CIK (section 19) | `"Form "` and the form as filed (below) | the fetch's `url` |

  - **Pins.** A pins file holds the lines that `shasum -a 256` prints: the SHA-256 in 64 lowercase hex digits, two spaces, and the path from the repository root (DATA). A document whose file has no line raises `ValueError`, naming the file. The FinanceBench file is checked first, against its own line, the first of `pins/financebench.sha256`; if it differs, `ValueError` names it before `load_documents` reads it.
  - **EDGAR.** A document fetch is one whose `url` starts with `https://www.sec.gov/Archives/edgar/data/`. The rest of its URL is `<cik>/<accession>/<name>`, the CIK without leading zeros and the accession without dashes, as `fetch_demo` builds it (section 19), so a doc_id is, for example, `EDGAR_66740_000006674025000010`. The form comes from the submissions JSON `data/edgar/CIK<the CIK in 10 digits>.json`, which is first checked against the `sha256` of its own fetch, `https://data.sec.gov/submissions/CIK<the CIK in 10 digits>.json`. In its `filings.recent`, at the index whose `accessionNumber` without dashes is the accession, `form` is the form as filed: `10-K` gives `Form 10-K` (section 4). A CIK other than the three of section 19, or an accession that `accessionNumber` lacks, raises `ValueError` naming the doc_id; a submissions JSON with no fetch, or whose SHA-256 differs from its fetch's, raises `ValueError` naming the file.
- `check_files(docs: list[IngestDocument], repo: Path) -> None` reads each document's file in the order of `docs`, and raises `ValueError`, naming the file, at the first that is missing or whose SHA-256 (`hashlib.sha256` of its bytes) is not its `sha256`.
- `store_document(conn, doc: IngestDocument, pages: list[str], embedder) -> int` stores one document whose clean page texts are `pages` (item i is page i + 1), and returns its number of chunks. `embedder` is an `Embedder`, or a fake with `.tokenizer` and `.embed_passages` (T4.8).
  - The chunks, page by page, are `chunk_page(doc.doc_id, page, text, embedder.tokenizer)`, and each chunk's text to embed is `embed_text(header(doc.company, doc.form, doc.doc_id, page), chunk.text, embedder.tokenizer)`. Their vectors come from one call of `embedder.embed_passages` on those texts in chunk order, and from no call when the document has no chunk (section 5).
  - Then, in one transaction that it commits before it returns, it deletes the document's rows from `chunks`, `pages` and `documents`, in that order, and inserts its `documents` row (`pages` is `len(pages)`, `sha256` is `doc.sha256`), a `pages` row for each page, an empty one included (section 3.2), and a `chunks` row for each chunk (section 23.2). Each embedding is the float32 row that `embed_passages` returned, unrounded, through pgvector's adapter `pgvector.psycopg.register_vector`, which it calls on `conn`.
  - So a document stored again has its rows replaced, the same inputs give the same rows, and no other document's rows change.
- `main(argv: list[str] | None = None) -> int` takes `--corpus`, required: `financebench`, `dev` or `edgar`. With the working folder as `repo`, it does, in this order:
  1. `corpus_documents`, then `check_files`, before it reaches the database or loads the model: a file that is missing or differs from its pin raises `ValueError`, and nothing is written.
  2. One connection, `connect()`, then `create_schema(conn)` (section 23.2); one `Embedder(Path("models/bge-base-en-v1.5"))`.
  3. For each document, in `doc_id` order: its pages, which are `parse_pdf(repo / doc.path)` for a PDF, and for `edgar` the file decoded as UTF-8 (strict: a file that is not UTF-8 raises `ValueError`, naming it) and split by `split_html_pages` (section 19); then `store_document`, and the INFO line `<doc_id>: <pages> pages, <chunks> chunks`.

  It writes nothing but the rows of its documents and its log lines; the corpus's other documents stay as they are. It returns 0 when every document is stored. By the exit rule above, a command line that argparse refuses exits with status 2, and an error with status 1 and its traceback: the documents stored before the error stay, and running the command again stores the same rows.

**`filings.search`:**

- `Scope(corpus: str, doc_id: str | None = None, company: str | None = None)`.
- `Passage`: `doc_id`, `page`, `index`, `company`, `form`, `text` (the chunk text of section 4, without the header), and the properties `key`, `chunk_key(doc_id, page, index)`, and `header`, `header(company, form, doc_id, page)`.
- `rrf_fuse(lists: list[list[str]], rrf_k: int = 60, top: int = 10) -> list[tuple[str, float]]`.
- `fts_query_text(conn, query: str) -> str`, the tsquery of section 6 as PostgreSQL prints it (T6.1).
- `vector_search(conn, qvec, scope: Scope, depth: int = 50) -> list[tuple[str, float]]`; `fts_search(conn, query: str, scope: Scope, depth: int = 50) -> list[tuple[str, float]]`.
- `hybrid_search(conn, embedder, query: str, scope: Scope, k: int = 10) -> SearchResult` calls `embedder.embed_query(query)` once, then `vector_search` and `fts_search` at depth 50. `SearchResult` has the fields `vector` and `fts`, those two lists; `fused`, `rrf_fuse([the keys of vector, the keys of fts], 60, top=k)`, so at most k entries; and `passages: list[Passage]`, the passage of each key of `fused`, in the same order. The label is the position, not a field: `passages[i]` is P(i + 1).

**`filings.prompt`:** `render_passages(passages: list[Passage]) -> str`; `render_answer_prompt(question: str, passages: list[Passage]) -> str`; `render_grader_prompt(question: str, gold_answer: str, justification: str, candidate: str) -> str`; `nemotron_messages(prompt: str, reasoning: bool) -> list[dict]`.

**`filings.answer`:** `visible_answer(completion: str, reasoning: bool) -> str | None`; `final_answer(text: str) -> str | None`; `passage_count(prompt: str) -> int`, the n of section 10.3, which raises `ValueError` when the headers are not numbered 1 … n in order; `citations(text: str, n_passages: int) -> tuple[list[int], int]`; `is_declined(final: str | None) -> bool`.

**`filings.claude`:**

- `answer_request(model: str, effort: str, prompt: str, max_tokens: int = 16384) -> dict` and `grader_request(grader_prompt: str, max_tokens: int = 4096) -> dict`: the bodies of sections 10.2 and 11.1. `GRADE_SCHEMA`.
- `Usage`: `input_tokens`, `output_tokens`, `cache_write_5m`, `cache_write_1h`, `cache_read`.
- `ClaudeResult`: `status` (`answered`, `refused`, `no_answer`, `error` or `not_run`); `reason` (`None`, `model_mismatch`, `budget`, or the error's class name and HTTP status, section 16); `visible_answer: str | None`; `stop_reason`; `refusal_category`; `response_id`; `model`; `usage: Usage`, the last attempt's; `attempt_usage: list[Usage]`, one per attempt sent, in order; `cost_usd: float`, the sum of their costs (section 12.6); `sent`, `t_first_answer` and `t_end` (clock seconds); `ttfa` and `total` (seconds after `sent`, `None` if not reached); `truncated: bool`; `cache: bool`; `attempts: int`.
- `consume_stream(events: list[tuple[float, object]], sent: float, model: str) -> ClaudeResult` applies section 10.2 to one finished stream, with `attempts` 1. Each event comes with its arrival time. An event is any object with the attributes that section 10.2 reads (`type`, `message`, `index`, `content_block`, `delta`, `usage`): one of the SDK's raw stream events, or a `types.SimpleNamespace` with the same names (T10.2).
- `async answer_one(client, body: dict, *, clock, now, sleep, rand, max_attempts: int = 6, budget: Budget | None = None, key: str = "", bound_usd: float = 0.0) -> ClaudeResult` awaits `client.messages.create(**body, stream=True)`, collects the events and calls `consume_stream`, all through `acall_with_backoff` with `classify=claude_failure` (23.4). The events of a failed attempt are thrown away, but not its usage. With a `budget`, attempt n is reserved at `bound_usd` under `f"{key}#{n}"` before it is sent, and settled when it ends (section 15). If attempt 1 is refused, the result is `not_run`, with reason `budget`, and nothing is sent; if a later one is, the result is `error` with reason `budget`. After the last attempt the result is `error`. `client` is `AsyncAnthropic(max_retries=0)`, or a fake whose `messages.create` returns an async iterable of events.
- `claude_failure(exc: BaseException) -> Failure`, the classifier of 23.4.

**`filings.run_claude`:** `async run_prompts(prompts: list[tuple[str, str]], run: dict, client, budget: Budget, *, setting: str, clock, now, sleep, rand, concurrency: int = 8) -> tuple[list[dict], dict]` takes a Claude run dict (`filings.config`). It returns one row per (id, prompt), in order, each a dict with exactly the keys of the answer rows of section 16 (`prompt_sha256` the SHA-256 of the prompt's UTF-8 bytes), which `main` writes as they are, and the flags for the run's meta (`budget_stopped`). Each body is `answer_request(run["model"], run["effort"], prompt, run["max_tokens"])`, sent by `answer_one` with `max_attempts=run["max_attempts"]`, the `budget`, the key `<setting>/<run["name"]>/<id>` and the bound of section 15 for the body's bytes. The requests are started in prompt order, with at most `concurrency` in flight, so their first attempts are reserved in that order. Each attempt is reserved before it is sent and settled when it ends, at the cost of the usage it reported (T15.5). So the settle lines of requests in flight come in the order in which their attempts end, which need not be the order of their reservations. A request whose first attempt the budget refuses, and every later one, is `not_run`, with reason `budget` (T15.4). `main` takes `--setting` (`single`, `shared` or `dev`), `--run` (a Claude run of 23.3, or its `-repeat`) and `--budget-usd` (a float), all required. It reads the prompts from `data/runs/<setting>/prompts.jsonl`, in file order, and writes `results/answers/<setting>/<run>.jsonl` and `<run>-meta.json` (section 16).

**`filings.hostrun`** (standard library, `filings.backoff` and `filings.config` only):

- `request_body(run: dict, prompt: str) -> dict`: the bodies of section 10.1, from a vLLM run dict: `model`, the messages `[{"role": "system", "content": run["system"]}, {"role": "user", "content": prompt}]`, `temperature`, `top_p` only when it is not `None`, `max_tokens`, `seed`, `"stream": true` and `"stream_options": {"include_usage": true}`.
- `StreamResult`: `text`, `finish_reason`, `prompt_tokens`, `completion_tokens`, `t_first_token`, `t_first_answer`, `t_end`, and `models: tuple[str, ...]` (the distinct `model` values of the chunks, in order, which the rows write as a list). `read_stream(lines: Iterable[bytes], reasoning: bool, *, clock) -> StreamResult` reads the SSE lines of one completion and calls `clock()` once as each line arrives (T10.7).
- `preflight(prompts: list[tuple[str, str]], run: dict, *, get_json, post_json, now, sleep, rand) -> list[int]` makes the checks of section 10.1 and returns each prompt's token count. It raises `PreflightError` as section 10.1 says: naming `/v1/models` before any `/tokenize` request when the model is not served, and otherwise the first prompt that fails, `from` the `HTTPError` of a request that failed.
- `run_requests(prompts: list[tuple[str, str]], run: dict, *, get_json, post_json, open_stream, clock, now, sleep, rand, stop_at: float | None = None, concurrency: int = 8) -> list[dict]` calls `preflight`, then sends the completions in prompt order with at most `concurrency` in flight (`run_setting` passes `run["concurrency"]`, which is 8), each through `call_with_backoff` with `classify=http_failure` and at most `run["max_attempts"]` attempts (3). It returns one row per prompt, in order: a dict with exactly the keys of a line of `rows.jsonl` (section 16), which `run_setting` writes as it is, with `prompt_sha256` the SHA-256 of the prompt's UTF-8 bytes; that is the record of section 10.1, a `status` (`answered`, `error` or `not_run`) and a `reason`. `filings.collect` makes an `answered` row whose visible answer is empty `no_answer` (section 10.1).
- **The stop line in `run_requests`.** `stop_at` is a value of `clock`; `main` converts `--stop-at` (UTC) with one reading of each clock. `run_requests` compares `clock()` with `stop_at` before it sends each request and after each line it reads. Once `clock()` ≥ `stop_at`, it sends nothing more and closes the streams in flight; their rows, and the rows never sent, are `not_run` with the reason `stop_line` (T15.7).
- The injected I/O: `get_json(path: str) -> dict` and `post_json(path: str, body: dict) -> dict` call `http://127.0.0.1:8000` and raise `urllib.error.HTTPError` for any status but 200; `open_stream(body: dict) -> Iterable[bytes]` gives the lines of a streamed `POST /v1/chat/completions`. `clock`, `now`, `sleep` (here `time.sleep`: `hostrun` is not `async`) and `rand` follow the rule above.
- `clock_lock(csv_text: str) -> list[str]` reads a clock file of section 10.1 (a header line, then one line) by the rule given there, and returns the fields of the secondary check of section 10.1 that show an application-clock setting, in its order: `clocks.applications.graphics`, `clocks.applications.memory`, and the event-reason field under the name the header gives it (`clocks_event_reasons.applications_clocks_setting` on this host's driver, `clocks_throttle_reasons.applications_clocks_setting` on older ones). It cannot see an `-lgc` or `-lmc` lock (section 10.1). `record_clocks(path: Path, *, run_cmd, fields: str) -> list[str]` writes `run_cmd(["nvidia-smi", f"--query-gpu={fields}", "--format=csv"])` to `path` and returns its `clock_lock`; `--clocks <path>` calls it with `[gpu].clock_fields` and, if the list is not empty, logs the ERROR of section 10.1 and exits with status 3 (T10.19).
- `verify_packet(packet: Path, repo: Path) -> dict` raises `PacketError`, naming the file, unless `prompts.jsonl` and every file the packet lists hash as it says. It returns `{"packet": <the packet, parsed>, "sha256": <the SHA-256 of its bytes>}`.
- `verify_host(freeze: Path, repo: Path, *, home: Path, run_cmd) -> None` makes the three host checks of section 14 and raises `PacketError`, naming the file or the vLLM environment (T14.11). `home` replaces `~` in `host.model.dir` and `host.vllm.env`. `run_cmd(args: list[str]) -> bytes` returns the standard output of a command. It has no default: it is a required keyword argument of `record_clocks`, `verify_host`, `record_host` and `run_setting`, and `hostrun.main` passes a function that returns `subprocess.run(args, capture_output=True, check=True).stdout`. Here it is called once, with `["uv", "pip", "freeze", "--python", "<env>/bin/python"]`.
- `record_host(repo: Path, *, home: Path, run_cmd, now) -> dict` makes host check 2 with the pins file and the model folder that `[vllm]` of `repo/config/eval.toml` names (`model_pins`, `model_dir`), runs `uv pip freeze` for `[vllm].env` through `run_cmd`, and returns the host record of section 14, whose `recorded_utc` is `now()`; `--record-host` writes it to `data/host/host-record.json`. A model file that differs from the pins file makes it raise `PacketError`, naming the file, as `verify_host` does.
- `run_setting(packet: Path, repo: Path, run_name: str, out_dir: Path, *, get_json, post_json, open_stream, run_cmd, sampler, server_log: Path, clock, now, sleep, rand, stop_at: float | None = None) -> dict` calls `verify_packet(packet, repo)` before anything else, then `run_requests` with `run_config(load_eval(repo / "config/eval.toml"), run_name)`. `repo` is the repository on the host, in the same place as in `verify_packet`, `verify_host` and `record_host`: nothing in `run_setting` depends on the working folder, and `main` passes the working folder, from which every command runs (section 16). It writes `out_dir/rows.jsonl` and `out_dir/meta.json` in the formats of section 16, and returns the meta (T14.10). `run_cmd` is that of `verify_host`, here for the driver query and `uv pip freeze`; `sampler(path: Path) -> Callable[[], None]` starts the nvidia-smi samples into `path` (`out_dir/gpu.csv`) and returns the function that stops them; `server_log` is `data/runs/server.log`, read for `server_lines` before the first request (section 16); `now` gives the meta's `started_utc` and `ended_utc`.
- `main(argv)` takes exactly one of `--record-host`, `--verify-host`, `--clocks <path>`, and `--setting <setting> --run <run>`, with `--stop-at <UTC time>` optional, in the form `YYYY-MM-DDTHH:MM:SSZ`; without it there is no stop line, and the meta's `stop_at_utc` is `null`. `home` is `Path.home()`, and `repo` the working folder. `--record-host` writes `data/host/host-record.json`; `--verify-host` checks `config/freeze.json` and writes nothing; `--setting` calls `run_setting` with the packet `data/runs/<setting>/packet.json` and `out_dir` `data/runs/<setting>/<run>/`.

**`filings.grade`:**

- `Grade`: `label`, `reason`. `parse_grade(text: str) -> Grade` validates against `GRADE_SCHEMA`.
- `custom_id(setting: str, run: str, qid: str, repeat: bool = False) -> str`, as section 11.1.
- `grading_order(keys: list[tuple[str, str, str]], seed: int = 20261215) -> list[tuple[str, str, str]]`: the keys sorted, then shuffled by `random.Random(seed)`.
- `grading_groups(keys: list[tuple[str, str, str]], seed: int = 20261215) -> list[list[tuple[str, str, str]]]`: group 1 (`single/nemotron-off` and `single/haiku-1`) and group 2 (the rest), each put in `grading_order` with its own `random.Random(seed)` (T11.9).
- `GradeResult`: `key: tuple[str, str, str]`, `label` (`correct`, `incorrect`, `declined` or `ungraded`), `reason: str | None`, `attempts: int`, `failures: list[str]` (as in the grade rows of section 16: why each failed try failed, then `budget` if the budget kept a try from being sent), and `usage`, a `filings.claude.Usage` summed over the attempts, from their usage (0 for an attempt that reported none), which gives the grade row's `input_tokens` and `output_tokens`.
- `grade_all(client, requests: dict[tuple[str, str, str], dict], budget: Budget, *, now, sleep, rand, repeat: bool = False, batch_size: int = 100, poll_seconds: float = 60.0, batch_log: Path = Path("results/grades/batches.jsonl")) -> dict[tuple[str, str, str], GradeResult]` runs steps 2 to 4 of section 11.1. It reads no monotonic clock: it waits with `sleep(poll_seconds)` between polls, and `now` gives the times it appends to `batch_log`, which the development set's grading sets to `results/grades/dev/batches.jsonl`. `requests` maps each key to its `params`. It calls `client.messages.batches.create`, `.retrieve` and `.results`, each through `call_with_backoff` with `classify=claude_failure` and at most 6 attempts. `client` is `Anthropic(max_retries=0)`, or a fake with those three methods (T11.3). Each request of a batch is reserved at its bound at the batch price under `<custom_id>#1`, or `#2` in the retry batch, before the batch is created, and settled from its result (section 15).
- `async grade_live(client, requests: dict[tuple[str, str, str], dict], budget: Budget, *, now, sleep, rand, repeat: bool = False, concurrency: int = 8) -> dict[tuple[str, str, str], GradeResult]`, the live way of section 11.1, for the case that its CHECK failed; it held at M5, so no command calls it: the order, failure rules and retry of `grade_all`, with each grade sent as `async with client.messages.stream(**params) as stream: message = await stream.get_final_message()` through `acall_with_backoff` with `classify=claude_failure` and at most 6 attempts, at most `concurrency` at a time. Each attempt is reserved at its bound at the live price under `<custom_id>#<n>`, counted across both passes, and settled (section 15). It never calls `messages.create`. `client` is `AsyncAnthropic(max_retries=0)`, or a fake whose `messages.stream(**params)` returns an async context manager with `get_final_message()` (T11.11).
- `main(argv: list[str] | None = None, *, client=None, now, sleep, rand) -> int`, the command of section 11.1: `--budget-usd`, and `--setting dev` or `--repeat`. It passes `now`, `sleep` and `rand` on to `Budget` and `grade_all`. `client` `None` is `Anthropic(max_retries=0)`, made after the lock and, on the test set, the gate (section 15); the tests pass the fake of T11.3 (T11.13, T11.14).

**`filings.numeric`:**

- `is_number_answer(answer: str) -> bool`: the pattern of section 11.2 that picks the 52 questions.
- `GoldNumber`: `value: float` (signed, before the scale), `decimals: int`, `percent: bool`, `negative: bool`. `parse_gold(answer: str) -> GoldNumber | None`.
- `question_scale(question: str) -> int`.
- `CandidateNumber`: `value: float` (signed, with the scale word's multiplier), `percent: bool`, and `scale_word: bool`, true when a scale of thousand to trillion applies: the next word `thousand(s)`, `million(s)`, `billion(s)`, `bn` or `trillion(s)`, or the suffix `bn`. `%` and `percent`, as suffix or next word, set `percent` and leave `scale_word` false. `candidate_number(final: str) -> CandidateNumber | None`.
- `check(final: str | None, gold: GoldNumber, scale: int) -> str`: `correct`, `incorrect`, `declined` or `unparsed`.
- `main(argv)` takes no argument. Behind the gate, it reads the answer rows of every run of `single` and `shared` and `results/grades/grader.jsonl`, and writes `results/grades/numeric.jsonl` and `numeric-meta.json` (section 16). An answer file with two rows of one id raises `ValueError`, `<setting>/<run>: <id> has two answer rows`. `run_claude` and `collect` write an answer file whole, one row per prompt (section 16), so only a file changed by hand has two.

**`filings.metrics`:** `page_recall(retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int) -> float`; `reciprocal_rank(retrieved: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]], k: int = 10) -> float`; `citation_correct(cited: list[int], passage_pages: Sequence[tuple[str, int]], gold: Sequence[tuple[str, int]]) -> bool`, which raises `ValueError`, `cited passage <number> is not one of <len(passage_pages)>`, for a cited number outside 1 to `len(passage_pages)`: an answer row never holds one, since section 10.3 keeps only the numbers of the prompt's passages in `citations`, and step 3 of section 17 checks that the passages are those of the answer's prompt; `accuracy(labels: list[str]) -> float`; `nearest_rank(values: Sequence[float], p: float) -> float`, where `p` is a percent, 0 < p ≤ 100 (50 for p50), as in section 12.4.

**`filings.stats`:**

- `Z95 = 1.959963984540054`; `wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]`; `mcnemar_exact(b: int, c: int) -> float`.
- `paired_bootstrap(a: Sequence[int], b: Sequence[int], B: int = 100_000, seed: int = 20261215) -> tuple[float, float]` and `tango_interval(n10: int, n01: int, n: int, z: float = Z95) -> tuple[float, float]`, both in points of a − b.
- `verdict(bootstrap: tuple[float, float], tango: tuple[float, float], margin: float = 10.0) -> str`: `passes`, `inferior` or `inconclusive`.
- `impute(rows: Sequence[tuple[str, str | None]], side: str, rule: str = "primary") -> tuple[list[int], dict[str, int]]`. Each row is (status, label); `side` is `"a"` (`nemotron-off`) or `"b"` (`haiku-1`); `rule` is `"primary"`, `"favour_nemotron"` or `"refusals_count"` (section 13). It returns the 0 or 1 of each row, and a dict from each kind of imputed row to the number of such rows, with only the kinds that occur. The kind is the row's status (`error`, `no_answer`, `not_run` or `refused`), or `"ungraded"` for an `answered` row labelled `ungraded`; a graded row (`correct`, `incorrect` or `declined`) is not imputed and not counted. A `refused` row on side `"a"` raises `ValueError` (section 13). So do three rows that the summary never passes: an `answered` row whose label is none of `correct`, `incorrect`, `declined` and `ungraded`, `an answered row has the label '<label>'`, since grade rows hold only those four (section 11.1); a row whose status is not one of section 10.3's, `unknown row status '<status>'`, since step 3 of section 17 raises at such a row first; and a row of another status with a label, `a <status> row has the label '<label>', but it is not graded`, since the summary gives a label only to an `answered` row. In each, `'<label>'` and `'<status>'` are the value's Python `repr`.
- `failed_run(rows: Sequence[tuple[str, str | None]], max_failed: int = 5) -> bool`, which raises for those three rows as `impute` does.
- `agreement_difference(agree_a: int, n_a: int, agree_b: int, n_b: int, z: float = Z95) -> tuple[float, float, float]`: d, L and U of the grader rule (section 13), in points (T13.11).
- `checker_labels(grader: dict[str, str], checker: dict[str, str]) -> dict[str, str]`.
- `FinalVerdict`: `verdict` (`passes`, `inferior`, `inconclusive`, `inconclusive (grader)` or `no verdict`), `provisional: bool`, and `disclose: tuple[str, ...]`, the checks (`"numeric_checker"`, `"blind"`, in that order) whose |d| is more than 10 points while their interval includes 0, empty when the verdict is `no verdict`. `final_verdict(primary: str, favouring_nemotron: str, failed: tuple[int, int], agreement: tuple[tuple[float, float, float] | None, tuple[float, float, float] | None], blind_labels: bool, max_failed: int = 5, disclose_points: float = 10.0) -> FinalVerdict` applies section 13 in its order (T13.9): `primary` and `favouring_nemotron` are the verdicts of the intervals under the two imputations; `failed` the counts of `error`, `not_run` and `ungraded` rows of the `nemotron-off` and `haiku-1` runs in use (a repeat once it stands in, section 13); `agreement` the (d, L, U) of the checker and of the blind labels, `None` for a check with no items.
- `cohen_kappa(x: list[str], y: list[str], labels: list[str]) -> float`, which raises `ValueError` when kappa is undefined, p_e = 1 (section 11.2), and also for two lists of different lengths and for a label not in `labels`, `the label '<label>' is not one of <labels, joined by ", ">`. Its callers pass neither: `filings.blind score` checks every label of both raters first (section 11.3), and the summary pools only rows where both labels are `correct`, `incorrect` or `declined` (section 11.2); `flips(x: list[bool], y: list[bool]) -> int`.

**`filings.cost`:** `claude_request_usd(model: str, input_tokens: int, output_tokens: int, cache_write_5m: int = 0, cache_write_1h: int = 0, cache_read: int = 0, batch: bool = False) -> float`, at the prices of section 1, with Haiku's higher rate card when the input and cache tokens together exceed 100,000; `per_1000(costs: list[float]) -> float`, the mean of `costs` × 1,000 (section 12.6), with no batch argument: the Batch API line is `0.5 * per_1000(costs)` of the same list-price costs; `gpu_per_1000(wall_seconds: float, n_questions: int, usd_per_hour: float = 0.8048) -> float`.

**`filings.budget`** (section 15):

- `request_bound_usd(model: str, request_bytes: int, max_tokens: int, batch: bool = False) -> float`.
- `ledger_total(path: Path) -> float`; `open_reservations(path: Path) -> list[dict]`, the reserve lines that no settle line pairs with, in ledger order (section 15).
- `Budget(limit_usd: float, ledger: Path = Path("results/spend.jsonl"), command: str = "", cap_usd: float = 100.0, *, now)`, whose ledger lines take their `time` from `now()` and their `command` from `command`, as it is (section 15), with `.reserve(key: str, usd: float) -> bool`, `.settle(key: str, usd: float) -> None`, which settles the latest reservation of `key` not yet settled, `.fits(usd: float) -> bool` and `.stopped: bool`. `reserve` returns `False`, and does so from then on, once a reservation would take the total past min(T0 + `limit_usd`, `cap_usd`). `fits` says whether a reservation of `usd` would fit now, changes nothing, and is `False` once the budget has stopped (T15.8).
- `api_lock(path: Path = Path("data/api.lock"))`, a context manager that creates the file's folder if it is missing, opens the file (creating it, never deleting it) and takes `fcntl.flock(fd, LOCK_EX | LOCK_NB)`. When the lock is held, by another process or by another open of the file in this one, it raises `RuntimeError`, naming the path.

**`filings.freeze`:** `FROZEN_PATHS`, the tuple `("filings/", "prompts/", "config/", "scripts/", "uv.lock", "pyproject.toml")` of section 14, a folder written with its final `/`; `MAC_FILES`, the tuple of the ten paths of `mac_files`, in the order of section 14; `FreezeError(rule: str, path: str | None, message: str)`, with those three attributes; `question_list_sha256(ids: list[str]) -> str`; `GateInfo` (`freeze_commit: str | None`, `head: str`, `freeze_sha256: str | None`, and `amendments: tuple[str, ...]`, the amendments' ids, oldest first, which the meta writes as a list); `gate(repo: Path) -> GateInfo` (section 14); `verify_freeze(path: Path) -> dict`, the content of `freeze.json` once rules 1 and 2 hold; `dev_info(repo: Path) -> GateInfo`, for the development set; `load_test_questions(repo: Path, dataset: Path) -> tuple[list[Question], GateInfo]`, which calls `gate` before it opens `dataset`, then checks the dataset's two hashes (rule `"dataset"`); `build_freeze(repo: Path, dataset: Path, host_record: dict, frozen_utc: str) -> dict` (section 14, T14.13); `main(argv)`, whose `--write` and `--host-record <path>`, both required, write `config/freeze.json` from `build_freeze` with the working folder, the dataset at `[sources].dataset_file`, the record, and `now()` in the UTC form. If `config/freeze.json` exists, it raises `FileExistsError`, naming it, and writes nothing. On the test set, the five commands that load the questions, `retrieve`, `grade`, `numeric`, `summary` and `blind packet`, pass `[sources].dataset_file` of `config/eval.toml` as `dataset`; the other gated commands, `packet`, `run_claude`, `collect` and `blind score`, call `gate(repo)` alone (section 14).

**`filings.retrieve`:** `main(argv: list[str] | None = None) -> int` takes `--setting`, required: `single`, `shared` or `dev`. It loads the questions, behind the gate or with `load_dev_questions` for `dev` (section 14). With one connection, `connect()`, and one `Embedder(Path("models/bge-base-en-v1.5"))`, it calls `hybrid_search(conn, embedder, question.question, scope)` for each question, in the order of its question list, with the scope of section 7: `Scope("financebench", doc_id=question.doc_id)` for `single`, `Scope("financebench")` for `shared` and `Scope("dev", doc_id=question.doc_id)` for `dev`. It writes `data/runs/<setting>/prompts.jsonl`, each prompt `render_answer_prompt(question.question, result.passages)`; `results/retrieval/<setting>.jsonl` and `<setting>-meta.json` (section 16); and `results/retrieval/<setting>-summary.json`. Then it calls `write_packet(setting, repo)` with the working folder. The summary is `{"meta": …, "setting": …, "overall": R, "by_question_type": {…}, "by_doc_type": {…}}`, where each R, and each value of the two maps, is an object with the keys of an entry of `retrieval` in `results/summary.json` (section 17), `recall_at_10`, `mrr_at_10`, `recall_at` and `n`, over the setting's questions or those of one type; the maps hold the types that the questions have, in sorted order.

**`filings.packet`:** `write_packet(setting: str, repo: Path) -> dict` writes `data/runs/<setting>/packet.json` and `results/packets/<setting>.json` (section 14), and returns the packet. `main` takes `--setting` (`single`, `shared` or `dev`), required, and calls it with the working folder as `repo`.

**`filings.meta`:** `run_meta(command: list[str], gate: GateInfo, started: datetime, ended: datetime, **extra) -> dict`, the `meta` object of section 16, with `extra` added as further keys. It reads the `pyproject.toml` beside the package, not that of the working folder (section 16, `packages`). `started` and `ended` are timezone-aware, and are written in UTC by the rule above. For the development set, `gate` is `filings.freeze.dev_info(repo)`: `GateInfo(None, <HEAD>, None, ())`.

**`filings.collect`:** `check_prompt_hashes(runs: dict[str, dict[str, str]]) -> None`, where `runs` maps each run to its question ids and their prompt SHA-256; it takes the ids of all the runs together, in sorted order, and raises `ValueError` at the first fault: for an id that a run lacks, naming the id and the first run, in the order of `runs`, that lacks it; for an id whose hash differs between runs, naming the id, the first run and the first run whose hash differs from the first run's (T16.1). `collect(setting: str, run: str, repo: Path, *, now) -> None` reads `repo/results/packets/<setting>.json`, `repo/data/runs/<setting>/prompts.jsonl` and the files of a GPU session (section 16) under `repo/data/runs/`, makes its checks, and only then writes `repo/results/answers/<setting>/<run>.jsonl` and `<run>-meta.json`. Whether reasoning was on, which the visible answer needs (section 10.3), is the `reasoning` of the `run_config` in the run's `meta.json`; `collect` does not read `config/eval.toml`. `main` takes `--setting` and `--run`, both required, and calls `collect` with the working folder as `repo`.

**`filings.summary`:** `main(argv: list[str] | None = None) -> int` takes no argument, calls the gate, then writes `results/summary.json` (section 17) from the results files of section 16 and the questions (section 14). It reads no file of a GPU session under `data/runs/`: the GPU hours come from the run's meta (section 12.6). It raises `ValueError`, and writes nothing, at the first of the faults that section 17 lists under **Errors**; nor does it write anything at the other errors listed there. `points(x: float) -> str` writes a d or a bound in points as the wording of section 13 has it: `format(x, ".1f")`, with `"-0.0"` written `"0.0"` (T13.12). `verdict_text(final: FinalVerdict, primary_verdict: str, primary: tuple[tuple[float, float], tuple[float, float]], favouring_nemotron: tuple[tuple[float, float], tuple[float, float]], agreement: tuple[tuple[float, float, float] | None, tuple[float, float, float] | None], failed: Sequence[tuple[str, int, bool]] = (), repeats: Sequence[str] = (), n: int = 150, margin: float = 10.0, max_failed: int = 5) -> str` writes `main_comparison.verdict_text` from the wording of section 13 (T13.13): the provisional prefix when `final.provisional`; the wording of `final.verdict`, or, for `inconclusive` with a `primary_verdict` of `inferior`, that of the row for it; the repeat ending of each name of `repeats`, in its order, before the wording's full stop, except in `no verdict`, which has none (section 13); and the sentence of each check of `final.disclose`, in its order. `primary` and `favouring_nemotron` are the (bootstrap, Tango) intervals under the two imputations, each (L, U) in points; `agreement` is as `final_verdict` takes it; `failed` holds, for `no verdict`, each failed run as (its name, its number of `error`, `not_run` and `ungraded` rows, whether its repeat is in use and failed too), `nemotron-off` first. Every bound and d is written by `points`, and the margin by `format(margin, "g")`. It raises `ValueError` for `no verdict` with no failed run, `verdict_text: no verdict needs the failed runs`, and for `inconclusive (grader)` when neither check's interval excludes 0, `verdict_text: inconclusive (grader) needs a check that excludes 0`. The summary never meets either: it takes the verdict from `final_verdict`, which gives these two only in the opposite cases, and passes it the same counts, `max_failed` and checks.

**`filings.readme`:** `BEGIN = "<!-- results:begin -->"` and `END = "<!-- results:end -->"`; `render_results(summary: dict | None) -> str`, the block of section 17 without a final newline (`None`: no summary); `replace_block(text: str, block: str) -> str`, which raises `ValueError` unless the markers are as section 17 requires; `main(argv: list[str] | None = None) -> int`, with exactly one of `--write <path>` and `--check <path>`, and `--summary <path>` (default `results/summary.json`), which returns 0, 1 or 2 (section 17). It does not call the gate: it reads only README and `results/summary.json`.

**`export.website`** (outside the frozen paths, section 18): `main(argv: list[str] | None = None) -> int`, with `--out <dir>`, required, reads only `results/` and writes the files of section 18. `export/__init__.py` makes `export` a package at the repository root, next to `filings/`; `tests/export/` has no `__init__.py`, so that `import export` finds the package and not the tests' folder. It is written at M12, after its tests (section 18, PLAN).

**`filings.blind`:** `draw_sample(grades: dict[str, dict[str, tuple[str, str]]], seed: int = 20261216) -> list[tuple[str, str, str]]`, where `grades[run][id]` is (question type, label) and each item is (part, run, id), as section 11.3; `write_packet(sample: list[tuple[str, str, str]], answers: dict[tuple[str, str], dict], out_dir: Path, seed: int = 20261217) -> None` writes `out_dir/packet.csv` and `out_dir/key.json` in the formats of section 11.3, where `answers[(run, id)]` has the four keys given there. `read_labels(path: Path, key: dict[str, list[str]]) -> dict[str, str]` reads the owner's labels from the `packet.csv` at `path`, for the items of `key` (the content of `key.json`), and returns each item number, as a string, with its label, stripped and in lower case; `blind_summary(key: dict[str, list[str]], owner: dict[str, str], grader: dict[tuple[str, str], str]) -> dict` returns the content of `blind-summary.json` without `meta`, where `owner` is what `read_labels` returns and `grader[(run, id)]` is the grader's label of an item's run and id. Both raise `ValueError` as section 11.3 says, naming the item. `main` takes one argument, `packet` or `score`, and calls the gate for both. `packet` reads `results/grades/grader.jsonl`, the answer rows of the `single` runs and the questions, and writes `private/blind/packet.csv` and `key.json`; `score` reads those two files, `grader.jsonl` and the answer rows of the `single` runs, of which only the repeats' rows of the two main runs are used: they tell whether a repeat replaced its run (section 11.3). It writes `results/grades/blind-summary.json`: the `meta` of section 16, `run_meta(["filings.blind", "score"], gate, started, ended)`, then the keys of `blind_summary` (section 11.3).

**`filings.backoff`** (standard library only): `utc_now() -> datetime`, the default `now`; `Failure`; `RetryAfterError`; `retry_delay(attempt: int, u: float, base: float = 1.0, cap: float = 60.0) -> float`; `parse_retry_after(value: str, now: datetime) -> float | None`; `is_retryable_status(status: int) -> bool`; `http_failure(exc: BaseException) -> Failure`; `call_with_backoff(fn, *, max_attempts: int, classify, now, sleep, rand)`; `async acall_with_backoff(fn, *, max_attempts: int, classify, now, sleep, rand)`, whose `sleep` defaults to `asyncio.sleep`. All as 23.4.

**`filings.edgar`:** `user_agent_from_env(environ: Mapping[str, str] | None = None) -> str`, which raises `ValueError` if the variable is missing or empty; `check_window(now: datetime) -> None`, which raises `ValueError` inside the window of section 19; `decode_body(body: bytes, content_encoding: str | None) -> bytes`, which raises `ValueError` for an encoding other than `gzip` and `deflate` (section 19); `Fetched` (`url`, `body`, `size`, `sha256`, `content_encoding`, `fetched_utc`); `EdgarStopped`; `EdgarClient(user_agent: str, *, stop_file: Path, opener=urllib.request.urlopen, clock, now, sleep, rand)`, with `.get(url: str) -> Fetched` (section 19) and `.now`, the callable `now` it was given; `fetch_demo(client: EdgarClient, out_dir: Path, results: Path, *, gate: GateInfo | None = None) -> list[Fetched]`; `main(argv: list[str] | None = None, *, environ: Mapping[str, str] | None = None, opener=urllib.request.urlopen, clock, now, sleep, rand, gate: GateInfo | None = None) -> int`, where `environ` `None` is `os.environ` and `gate` `None` is the `GateInfo` of section 19; `split_html_pages(html: str) -> list[str]`, which raises `ValueError` for a document with no page break.

**`filings.mcp_server`:** the `MCPServer` instance `mcp`; the tools `search_filings`, `get_page` and `list_documents` of section 8, as module-level functions that return the `dict` of section 8, that the tests also call directly, and that raise `ToolError` for the errors of section 8; `Deps`, `configure(deps: Deps) -> None` and `default_deps(model_dir: Path = Path("models/bge-base-en-v1.5")) -> Deps` (section 8); `main(argv: list[str] | None = None) -> int`, which takes no argument and returns 0 when `mcp.run` returns (section 8); `citation_url(corpus: str, doc_id: str, page: int, source_url: str) -> str`.

### 23.2 Database schema

`create_schema` runs these statements in one transaction. There is no approximate vector index (section 7). Chunk order in SQL is `ORDER BY doc_id COLLATE "C", page, idx`.

```sql
CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS documents (
    doc_id      text COLLATE "C" PRIMARY KEY,
    corpus      text NOT NULL CHECK (corpus IN ('financebench', 'dev', 'edgar')),
    company     text NOT NULL,
    form        text NOT NULL,
    source_url  text NOT NULL,
    pages       integer NOT NULL CHECK (pages >= 1),
    sha256      text NOT NULL
);

CREATE TABLE IF NOT EXISTS pages (
    doc_id  text COLLATE "C" NOT NULL REFERENCES documents (doc_id),
    page    integer NOT NULL CHECK (page >= 1),
    text    text NOT NULL,
    PRIMARY KEY (doc_id, page)
);

CREATE TABLE IF NOT EXISTS chunks (
    key         text COLLATE "C" PRIMARY KEY,
    doc_id      text COLLATE "C" NOT NULL,
    page        integer NOT NULL,
    idx         integer NOT NULL CHECK (idx >= 0),
    corpus      text NOT NULL,
    company     text NOT NULL,
    start_char  integer NOT NULL,
    end_char    integer NOT NULL,
    n_tokens    integer NOT NULL CHECK (n_tokens BETWEEN 1 AND 384),
    embed_text  text NOT NULL,
    embedding   vector(768) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('english', embed_text)) STORED,
    UNIQUE (doc_id, page, idx),
    FOREIGN KEY (doc_id, page) REFERENCES pages (doc_id, page)
);

CREATE INDEX IF NOT EXISTS chunks_tsv ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_scope ON chunks (corpus, doc_id, page, idx);
```

### 23.3 `config/eval.toml`

The keys, with the values of this document. Prices are in USD per million tokens. Every run has its own table under `[runs]`: `nemotron-off-2` has the keys and values of `nemotron-off`, and `haiku-2` and `haiku` (the `shared` setting's Haiku run) those of `haiku-1`. The `shared` setting's Nemotron run is `nemotron-off`, with its table. A repeat of a failed main run, `<run>-repeat` (section 13), has no table: `run_config` gives it the table of `<run>` (23.1). Each run's `label` names its configuration in the results (sections 17 and 18); it is not part of the run dict.

```toml
[sources]  # section 1
dataset_repo = "PatronusAI/financebench"
dataset_revision = "e04404e3a97f69f79c14d42f24981a1c9c3bcd18"
dataset_file = "data/financebench/financebench_merged.jsonl"
dataset_sha256 = "7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b"
question_list_sha256 = "9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693"
pdfs_repo = "patronus-ai/financebench"
pdfs_commit = "cc39aeb4afdf33909ee1412188bf89035950c2eb"

[parse]
parser = "pypdfium2"
version = "5.15.2"

[chunk]
size = 384
stride = 320
max_embed_tokens = 510
header = "{company}, {form}, {doc_id}, page {page}"

[embed]
model = "BAAI/bge-base-en-v1.5"
revision = "a5beb1e3e68b9ab74eb54cfd186867f64f240e1a"
onnx_file = "onnx/model.onnx"
query_instruction = "Represent this sentence for searching relevant passages: "
intra_op_threads = 4
inter_op_threads = 1
batch = 32

[search]
depth = 50
rrf_k = 60
passages = 10
fts_config = "english"
rank_normalization = 1

[vllm]
version = "0.35.0"
env = "~/work/llm-envs/vllm-0.35.0"
model_dir = "~/work/models/nemotron-nano-9b-v2-fp8"
model_repo = "nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8"
model_revision = "8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0"
model_pins = "pins/nemotron-nano-9b-v2-fp8.sha256"
serve = [  # the command of section 10.1, one argument per item; "~" is the host's home
  "~/work/llm-envs/vllm-0.35.0/bin/vllm", "serve", "~/work/models/nemotron-nano-9b-v2-fp8",
  "--served-model-name", "nemotron-fp8", "--dtype", "bfloat16",
  "--max-model-len", "32768", "--max-num-seqs", "8", "--max-num-batched-tokens", "2048",
  "--gpu-memory-utilization", "0.90", "--mamba-ssm-cache-dtype", "float32",
  "--disable-prefix-caching", "--generation-config", "vllm", "--seed", "0",
  "--host", "127.0.0.1", "--port", "8000",
]
base_url = "http://127.0.0.1:8000"
served_model = "nemotron-fp8"
max_model_len = 32768
concurrency = 8
max_attempts = 3
sample_fields = "timestamp,utilization.gpu,memory.used,power.draw,clocks.sm,clocks_event_reasons.active"

[claude]
concurrency = 8
max_attempts = 6

[runs.nemotron-off]
engine = "vllm"
label = "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4"
system = "/no_think"
temperature = 0
max_tokens = 2048
seed = 0

[runs.nemotron-on]
engine = "vllm"
label = "Nemotron Nano 9B v2 FP8, reasoning on, at most 16,384 output tokens, one L4"
system = "/think"
temperature = 0.6
top_p = 0.95
max_tokens = 16384
seed = 0

[runs.nemotron-off-2]  # the optional repeat of nemotron-off (section 15)
engine = "vllm"
label = "Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4"
system = "/no_think"
temperature = 0
max_tokens = 2048
seed = 0

[runs.haiku-1]
engine = "claude"
label = "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
model = "claude-haiku-5-5"
effort = "medium"
max_tokens = 16384

[runs.haiku-2]  # the second, identical Haiku run
engine = "claude"
label = "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
model = "claude-haiku-5-5"
effort = "medium"
max_tokens = 16384

[runs.haiku]  # the shared setting's Haiku run
engine = "claude"
label = "Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
model = "claude-haiku-5-5"
effort = "medium"
max_tokens = 16384

[runs.sonnet]
engine = "claude"
label = "Claude Sonnet 5.5, adaptive thinking at effort medium, at most 16,384 output tokens"
model = "claude-sonnet-5-5"
effort = "medium"
max_tokens = 16384

[grader]
model = "claude-opus-5-5"
effort = "high"
max_tokens = 4096  # section 11.1, set from the development runs
batch_size = 100
poll_seconds = 60

[prices]
date = "2026-11-03"
batch_factor = 0.5

[prices.claude-haiku-5-5]
input = 0.10
output = 0.50
cache_read = 0.01
cache_write_5m = 0.125
cache_write_1h = 0.20
long_prompt_above = 100000
long_input = 0.50
long_output = 2.50
long_cache_read = 0.05
long_cache_write_5m = 0.625
long_cache_write_1h = 1.00

[prices.claude-sonnet-5-5]
input = 2.00
output = 10.00
cache_read = 0.10
cache_write_5m = 2.50
cache_write_1h = 4.00

[prices.claude-opus-5-5]
input = 4.00
output = 20.00
cache_read = 0.20
cache_write_5m = 5.00
cache_write_1h = 8.00

[gpu]
instance = "g6.xlarge"
region = "us-east-1"
usd_per_hour = 0.8048
price_date = "2026-12-15"
clock_policy = "stock"
clock_fields = "timestamp,clocks.sm,clocks.max.sm,clocks.applications.graphics,clocks.default_applications.graphics,clocks.applications.memory,clocks.default_applications.memory,clocks_event_reasons.active,clocks_event_reasons.applications_clocks_setting"

[stats]
margin_points = 10
z = 1.959963984540054
bootstrap_b = 100000
max_failed_rows = 5
disclose_agreement_difference_points = 10

[seeds]
grading_order = 20261215
bootstrap = 20261215
traces = 20261215
blind_draw = 20261216
blind_packet = 20261217

[budget]
cap_usd = 100
ledger = "results/spend.jsonl"
lock = "data/api.lock"
```

### 23.4 Errors and retries

`Failure(status: int | None, retry_after: str | None = None, network: bool = False)` describes one failed attempt. `call_with_backoff` calls `fn()`. When it raises, the helper calls `classify(exc)`, and:

- retries if `network` is true or `is_retryable_status(status)`; any other failure re-raises the exception at once;
- waits `parse_retry_after(retry_after, now())` when that gives a number, or else `retry_delay(attempt, rand())`. A `Retry-After` above 300 s raises `RetryAfterError` at once, `from` the attempt's exception (T20.5);
- re-raises the last exception after `max_attempts` attempts (T20.4).

`now`, `sleep` and `rand` follow the rule at the start of section 23. The `async` form awaits `fn()` and `sleep`, whose default there is `asyncio.sleep`.

The classifiers:

| Exception | `Failure` |
|---|---|
| `urllib.error.HTTPError` (`http_failure`) | `status` = its code; `retry_after` = its `Retry-After` header |
| `urllib.error.URLError`, `ConnectionError`, `TimeoutError` (`http_failure`) | `status=None`, `retry_after=None`, `network=True` |
| `anthropic.APIConnectionError`, which includes `APITimeoutError` (`claude_failure`) | `status=None`, `retry_after=None`, `network=True` |
| `anthropic.APIStatusError` with a status other than 200 (`claude_failure`) | `status` = its `status_code`; `retry_after` = the response's `retry-after` header |
| `anthropic.APIStatusError` with status 200 (`claude_failure`) | an `error` event in the middle of a stream, which the SDK raises with the stream's status. `status` comes from its `type`: `overloaded_error` 529, `api_error` 500, `rate_limit_error` 429, `timeout_error` 504. Any other type gives `status=None`, which is not retried |
| anything else | `status=None`: not retried |

In anthropic 2.21.0 the SDK sets `type` from the error body's `error.type`, and raises a stream's `error` event as `APIStatusError` with the response of the stream (`_streaming.py`, `_error_classes.py` and `_exceptions.py`).
