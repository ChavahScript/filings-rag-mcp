# Data

The evaluation uses FinanceBench's question file and the PDFs it names, both pinned below. Retrieval uses a local embedding model, and Nemotron is already on the GPU host. The EDGAR demo fetches a few filings under its own rules ([SPEC 19](SPEC.md#19-edgar-live-path-demo-not-evaluated)).

None of these files is committed. They live in `data/` and `models/` (both git-ignored) or on the GPU host, and this page says how to fetch and check each one.

Downloaded files are untrusted input:

- Python that reads them runs from the repository root, and the checks here run with `python -I`.
- Nothing is run from inside `data/` or `models/`.

The checks of 2026-12-15 are in `docs/checks/`: the scripts, and the JSON they wrote. They read the data only; they run no retrieval and no model.

## FinanceBench questions

| | |
|---|---|
| Source | Hugging Face dataset `PatronusAI/financebench`, not gated |
| Revision | `e04404e3a97f69f79c14d42f24981a1c9c3bcd18` (last modified 2024-11-17) |
| File | `financebench_merged.jsonl`, 958,087 bytes, stored in git, not in LFS |
| SHA-256 | `7a1c81789e0fd2f1c37057a7ec0097756d726b05e7228e68e57db8e18c54fd0b` (first line of `pins/financebench.sha256`) |
| Git blob SHA-1 | `195023fa920637f0ff4f0f70afb0a77fee3a846a`, equal to the file's id in the Hugging Face tree at the revision |
| License | CC BY-NC 4.0 |
| Citation | Pranab Islam, Anand Kannappan, Douwe Kiela, Rebecca Qian, Nino Scherrer, Bertie Vidgen: *FinanceBench: A New Benchmark for Financial Question Answering*, arXiv:2311.11944, 2023 |
| Local path | `data/financebench/financebench_merged.jsonl` |

```sh
mkdir -p data/financebench
curl -sSfL -o data/financebench/financebench_merged.jsonl \
  https://huggingface.co/datasets/PatronusAI/financebench/resolve/e04404e3a97f69f79c14d42f24981a1c9c3bcd18/financebench_merged.jsonl
shasum -a 256 -c pins/financebench.sha256    # the first line is this file
```

On 2026-12-15 the file was taken from a copy downloaded earlier that day. Its git blob SHA-1 and its SHA-256 were checked as above.

**Profile.** `uv run --no-project --python 3.13 python -I docs/checks/questions_profile.py data/financebench/financebench_merged.jsonl docs/checks/questions_profile.json` writes counts and ids only, no question text:

- **Questions.** 150 rows with unique ids, from `financebench_id_03029` to `financebench_id_06741` in file order.
  - By `doc_type`: `10k` 112, `10q` 15, `8k` 9, `Earnings` 14.
  - By `question_type`: 50 each of `metrics-generated`, `domain-relevant` and `novel-generated`.
  - By `doc_period`: 2015 to 2024, mostly 2022 (61) and 2023 (35).
- **Question list.** SHA-256 `9c71ec1c9d45ac47ad626fc65c01cfe69ef995d44de380b252be72c389c17693` ([SPEC 1](SPEC.md#1-sources-and-pins)).
- **Documents.** 84 documents (64 10-Ks, 8 10-Qs, 6 8-Ks, 6 earnings releases) of 32 companies.
- **Evidence.**
  - 189 items. 115 questions have one, 31 have two, 4 have three.
  - Every item is on the question's own document.
  - `evidence_page_num` runs from 0 to 303 and is 0 six times.
  - Two questions have two items on the same page.
- **Links.** `doc_link` points to company investor-relations sites and content-delivery hosts, not to EDGAR.
- **Single-number answers.** 52 match SPEC 11.2's pattern: 50 metrics-generated, 1 domain-relevant and 1 novel-generated; 51 from 10-Ks and 1 from a 10-Q. 15 are percentages and 18 dollar amounts. The ids are in TESTING T11.5.
- **Example traces.** The three questions of SPEC 18 are `financebench_id_01028`, `financebench_id_10130` and `financebench_id_00299`.

**FinanceBench text in the committed files.** On 2026-12-15, `uv run --no-project --python 3.13 python -I docs/checks/committed_text.py data/financebench/financebench_merged.jsonl $(git ls-files)`, run over every file of this review's commits as well, found in none of them a question's text, a 6-word run of a question or of a reference answer, or a whole reference answer of 8 or more characters. It prints ids and paths only. The numeric examples in TESTING are synthetic (NOTICE). TESTING H4 repeats the check on the committed files outside `results/`. From M5 on, `results/` holds model answers, and a run of the same command over every tracked file is expected to find matches there, such as `haiku-1`'s answer to `dev-28` at M5: those rows stay, and the check that must stay clean is H4's, outside `results/` (SPEC 14, "Matches under `results/`"). What the results hold now, by the same method over the 49 tracked files under `results/` on 2026-12-20 (LOG, "2026-12-20: Review (PLAN M11)"): no question whole; 6-word runs of question wording in 251 question-and-file pairs across 10 files, the eight test answer files under `results/answers/` (15 to 32 questions each), `results/grades/grader.jsonl` (17) and `grader-repeat.jsonl` (8), of 76 distinct questions; 6-word runs of reference answers in 77 pairs across 9 files, of 27 questions; and whole reference answers of 8 or more characters in 29 pairs across 11 files, of 9 questions, among them `results/answers/dev/sonnet.jsonl`, `grader.jsonl` (9 pairs) and `grader-repeat.jsonl` (3). `results/retrieval/<setting>.jsonl` holds each question's document name and evidence page numbers, its gold pages. So no committed file holds a question whole, while the answer rows and the grader's reasons repeat phrases of the questions and quote the reference answers, and the committed answer files hold the engines' answers to every test question (NOTICE).

## FinanceBench PDFs

| | |
|---|---|
| Source | GitHub `patronus-ai/financebench`, folder `pdfs/` |
| Commit | `cc39aeb4afdf33909ee1412188bf89035950c2eb`: the head of `main` on 2026-12-15, committed 2024-12-03 ("Replace corrupted pdf") |
| In the folder | 368 PDFs, 705,172,379 bytes, plain git blobs (no LFS) |
| Used | the 84 files the questions name: 165,527,662 bytes, from 99,758 to 9,762,541 bytes each |
| SHA-256 | `pins/financebench.sha256`, lines 2 to 85 |
| License | the repository has no license file. These are public company filings and releases, used here locally. The files are never committed or redistributed; committed model answers and grader reasons can quote short passages (Licenses) |
| Local path | `data/financebench/pdfs/<doc_name>.pdf` |

```sh
SHA=cc39aeb4afdf33909ee1412188bf89035950c2eb
mkdir -p data/financebench/pdfs
for d in $(sed -n 's#^.*  data/financebench/pdfs/\(.*\)\.pdf$#\1#p' pins/financebench.sha256); do
  curl -sSf --retry 3 --retry-delay 2 -o "data/financebench/pdfs/$d.pdf" \
    "https://raw.githubusercontent.com/patronus-ai/financebench/$SHA/pdfs/$d.pdf"
done
shasum -a 256 -c pins/financebench.sha256
```

The download of 2026-12-15 fetched the 84 files one after another in 38 s, then checked them:

- **Size and blob.** `uv run --no-project --python 3.13 python -I docs/checks/pdf_files.py <tree.json> data/financebench/financebench_merged.jsonl data/financebench/pdfs`, where `<tree.json>` is the GitHub API's tree listing of the commit (`https://api.github.com/repos/patronus-ai/financebench/git/trees/<commit>?recursive=1`, not truncated). Size, git blob SHA-1 and the `%PDF-` header match the tree for 84 of 84 files.
- **SHA-256.** `pins/financebench.sha256` was written with `shasum -a 256`. Python's `hashlib` agreed on 85 of 85 files, and `shasum -a 256 -c pins/financebench.sha256` reports 85 OK.
- **Encryption.** 39 of the 84 files are encrypted with an empty user password (the list is in `docs/checks/evidence_pages.json`, `summary.encrypted_docs`). PDFium opens them as they are. pypdf needs `cryptography` for AES, and the first run of the check below failed without it (`DependencyError: cryptography>=3.1 is required for AES algorithm`); it was run again with `cryptography` 51.0.1.

## Where `doc_link` points (SPEC 8)

Each FinanceBench row has a `doc_link`, the document's source on the web. The check of 2026-12-15 read the links only; none was fetched:

```sh
uv run --no-project --python 3.13 python -I docs/checks/doc_links.py \
    data/financebench/financebench_merged.jsonl docs/checks/doc_links.json
```

- Each of the 84 documents has one `doc_link` across its questions.
- By the form of the URL: 63 have a path ending in `.pdf`; 4 are Adobe viewer pages that wrap a PDF (`www.adobe.com`, with the file in a `pdfTarget` parameter); 17 are other pages, such as investor-relations links whose path does not end in `.pdf`.
- The 21 that are not a `.pdf` path are listed in `docs/checks/doc_links.json`, with their hosts: the documents of Activision Blizzard, Adobe (4), Foot Locker (2), Johnson & Johnson (4), Kraft Heinz, Lockheed Martin (3), Microsoft (2) and PepsiCo (4).

So a `#page=` fragment on `doc_link` may lead nowhere. SPEC 8 builds page links on the pinned GitHub copy of each PDF instead, and keeps `doc_link` as the source link.

## Page numbering

**The question.** Is `evidence_page_num` 0-based or 1-based, compared with the text of the parsed pages?

**The command.** Run from the repository root; 251.5 s on the Mac, 2026-12-15T07:24:31Z:

```sh
uv run --no-project --python 3.13 --with pypdfium2==5.15.2 --with pypdf==7.4.0 \
  --with cryptography==51.0.1 python -I docs/checks/evidence_pages.py \
  data/financebench/financebench_merged.jsonl data/financebench/pdfs docs/checks/evidence_pages.json
```

**How it works.**

- Every page is parsed with two parsers: pypdfium2 5.15.2 (`get_text_bounded`, SPEC 3.1) and pypdf 7.4.0 (`extract_text`).
- For each of the 189 evidence items, FinanceBench's own text of the evidence page (`evidence_text_full_page`) is compared with the parsed pages p − 2 … p + 2, where p is `evidence_page_num` read as a 0-based index.
- The comparison uses the 3-word shingles of SPEC 3.3; the score is the share of FinanceBench's shingles found on the parsed page.
- The page with the highest score gives the offset: 0 means 0-based, −1 means 1-based.

**Results** (`docs/checks/evidence_pages.json`, `summary`):

| | pypdfium2 | pypdf |
|---|---|---|
| page counts equal between the parsers | 84 of 84 documents | |
| best page at offset 0 (0-based) | 189 of 189 | 189 of 189 |
| best page at any other offset, or tied | 0 | 0 |
| score at the 0-based page | lowest 0.3458, median 1.0 | lowest 0.3271, median 1.0 |
| score at the page a 1-based reading gives | highest 0.3986, median 0.0364 | highest 0.3986, median 0.0357 |
| items outside the document when read as 0-based | 0 | |

FinanceBench's README also calls the field zero-indexed.

**Conclusion: gold page (1-based) = `evidence_page_num` + 1** ([SPEC 3.1](SPEC.md#31-parser)).

## Evidence text on its page

**Match by letters and digits.** After the normalisation of SPEC 3.3, the evidence text (`evidence_text`) is searched for as an `alnum_stream` inside the `alnum_stream` of each pypdfium2 page. The same command as above gives:

- found on the 0-based gold page: **188 of 189**;
- found on the page the 1-based reading gives: 0 of 189;
- found only on some other page: 0;
- found nowhere in the document: 1. This is `financebench_id_01198` (`AMD_2022_10K`, gold page 43). 96 % of its 3-word shingles are on that page, so FinanceBench's quotation differs slightly from the page's text.

**Match by 3-word shingles.** The share of the evidence text's shingles found on its gold page:

| Coverage | Items |
|---|---|
| 1.0 | 147 |
| [0.9, 1.0) | 28 |
| [0.5, 0.9) | 9 |
| [0, 0.5) | 5 |

The low ones are table pages: their letters and digits match exactly, but the word boundaries differ. For 184 of 189 items, FinanceBench's text of the whole page equals pypdfium2's page after `alnum_stream`. The five that differ are `01148`, `01198`, `00917`, `00476` and `01163`.

**Corpus figures** (pypdfium2, the same JSON):

- 12,013 pages and 40,456,384 characters;
- 4 to 549 pages per document (median 128.5);
- 79 pages with fewer than 20 letters and digits, which are probably images: `WALMART_2019_10K` 29, `AMCOR_2020_10K` 10, `GENERALMILLS_2022_10K` 8, `AMERICANWATERWORKS_2021_10K` 4, `WALMART_2020_10K` 3, and others. None of them is a gold page: 188 gold pages contain their evidence, and the 189th holds 96 % of its shingles. There is no OCR;
- pypdf page errors: 0.

## Text that PDFium returns (SPEC 3.2)

The cleaning rules of SPEC 3.2 rest on this count over every page of the 84 files. 23.4 s, 2026-12-15T08:02:42Z:

```sh
uv run --no-project --python 3.13 --with pypdfium2==5.15.2 python -I \
  docs/checks/pdf_chars.py data/financebench/pdfs docs/checks/pdf_chars.json
```

- **Line ends.** 445,739 `\r\n`, 12,350 `\n` alone, no `\r` alone.
- **U+0002.** 2,277 times, every time after a letter. It stands where the PDF has a hyphen, as in "Regulation S\x02T" and "forward\x02looking".
- **Private use (Co).** 310 characters, mostly Symbol-font bullets (U+F0B7 237 times).
- **Other control characters.** 3 tabs and 2 × U+009F.
- **No format characters** (Cf) at all.
- **Spaces other than U+0020:** U+00A0 584,503 times, U+202F 9, U+2009 1.

## Development PDFs (SPEC 21)

These were downloaded at data prep ([PLAN](PLAN.md), M3) on 2026-12-17, and checked against the table below; the checks are in [LOG](../LOG.md), "2026-12-17: Data prep (PLAN M3)". They come from the same commit, and their companies are not among FinanceBench's 32. The sizes and git blob SHA-1 values come from the same tree listing, through `docs/checks/pdf_files.py`:

| File | Bytes | Git blob SHA-1 |
|---|---|---|
| `APPLE_2022_10K.pdf` | 729,516 | `e0022df5c90c68d487d386a8656464f0d994af44` |
| `MCDONALDS_2022_10K.pdf` | 1,529,243 | `cce1a9ae714086eb142bc94e3646130d84f37fe0` |
| `ORACLE_2023_10K.pdf` | 1,742,303 | `68b5c0a07040176c54e11ec21075f18074c4d469` |
| `SALESFORCE_2023_10K.pdf` | 1,386,171 | `1009b3f3a99a753dd1fefbc17fb9c0a3a7f83512` |
| `EBAY_2023Q2_10Q.pdf` | 1,346,336 | `ceda0de3595b5921098783226ce9d1fe5dde093b` |
| `INTEL_2023Q1_EARNINGS.pdf` | 538,948 | `bfd53cca40f494d9e4f08776798172c11e300d52` |

Together they are 7,272,517 bytes.

```sh
SHA=cc39aeb4afdf33909ee1412188bf89035950c2eb
mkdir -p data/dev/pdfs
for d in APPLE_2022_10K MCDONALDS_2022_10K ORACLE_2023_10K SALESFORCE_2023_10K EBAY_2023Q2_10Q INTEL_2023Q1_EARNINGS; do
  curl -sSf --retry 3 --retry-delay 2 -o "data/dev/pdfs/$d.pdf" \
    "https://raw.githubusercontent.com/patronus-ai/financebench/$SHA/pdfs/$d.pdf"
done
```

After the download:

1. Each file's size and git blob SHA-1 are compared with the table.
2. `shasum -a 256 data/dev/pdfs/*.pdf > pins/dev.sha256` is written and committed.

## Embedding model (SPEC 5)

This was downloaded at data prep on 2026-12-17, and checked against the table below; the checks are in [LOG](../LOG.md), "2026-12-17: Data prep (PLAN M3)".

| | |
|---|---|
| Source | Hugging Face `BAAI/bge-base-en-v1.5`, not gated |
| Revision | `a5beb1e3e68b9ab74eb54cfd186867f64f240e1a` (last modified 2024-02-21) |
| License | MIT |
| Local path | `models/bge-base-en-v1.5/` |

Files used, with the sizes and hashes the Hugging Face API lists for the revision:

| File | Bytes | Hash |
|---|---|---|
| `onnx/model.onnx` | 435,811,539 | LFS SHA-256 `9bc579acdba21c253c62a9bf866891355a63ffa3442b52c8a37d75b2ccb91848` |
| `tokenizer.json` | 711,396 | git blob SHA-1 `688882a79f44442ddc1f60d70334a7ff5df0fb47` |
| `config.json` | 777 | git blob SHA-1 `09a8200d8a549a3b9dba53b67156ca26810cc720` |
| `1_Pooling/config.json` | 190 | git blob SHA-1 `da5bfd57e34ca45582e4bdbaa3e6deb9efffa08d` |
| `tokenizer_config.json` | 366 | git blob SHA-1 `37fca74771bc76a8e01178ce3a6055a0995f8093` |
| `special_tokens_map.json` | 125 | git blob SHA-1 `a8b3208c2884c4efb86e49300fdd3dc877220cdf` |

```sh
REV=a5beb1e3e68b9ab74eb54cfd186867f64f240e1a
for f in onnx/model.onnx tokenizer.json config.json 1_Pooling/config.json tokenizer_config.json special_tokens_map.json; do
  mkdir -p "models/bge-base-en-v1.5/$(dirname "$f")"
  curl -sSfL --retry 3 -o "models/bge-base-en-v1.5/$f" \
    "https://huggingface.co/BAAI/bge-base-en-v1.5/resolve/$REV/$f"
done
```

After the download:

1. The SHA-256 of `onnx/model.onnx` and the git blob SHA-1 of the other files are compared with the table.
2. The SHA-256 of the six files go to `pins/bge-base-en-v1.5.sha256`, which is committed (T1.4). It is written from the repository root, so that each file is named from the root, as in `pins/financebench.sha256` and `pins/dev.sha256`:

   ```sh
   M=models/bge-base-en-v1.5
   shasum -a 256 $M/onnx/model.onnx $M/tokenizer.json $M/config.json $M/1_Pooling/config.json \
     $M/tokenizer_config.json $M/special_tokens_map.json > pins/bge-base-en-v1.5.sha256
   shasum -a 256 -c pins/bge-base-en-v1.5.sha256    # six OK
   ```

3. CHECK: the ONNX input and output names, and CLS pooling in `1_Pooling/config.json` (SPEC 5). Settled at M3 (LOG, 2026-12-17, "Data prep").

## Nemotron on the GPU host (SPEC 10.1)

The checkpoint and vLLM are already on the host; nothing is downloaded for this project.

| | |
|---|---|
| Checkpoint | Hugging Face `nvidia/NVIDIA-Nemotron-Nano-9B-v2-FP8`, revision `8bc5eece2eb5514c4bca7f2ec655b91eb554f4c0` (last modified 2026-01-08) |
| Contents | 37 files, 10,302,627,942 bytes; ModelOpt FP8 (`hf_quant_config.json`); weights in 3 shards with data and 7 shards of 40 bytes |
| License | NVIDIA Open Model License |
| Host path | `~/work/models/nemotron-nano-9b-v2-fp8`, read only |
| vLLM | 0.35.0, in a uv environment of its own at `~/work/llm-envs/vllm-0.35.0`, read only; the installed set is recorded with `uv pip freeze` in each run's meta file |

These SHA-256 values were recorded when the files were downloaded to the host on 2026-12-14. Back then, the three data shards matched the LFS hashes that the Hugging Face API lists for the revision.

| File | SHA-256 |
|---|---|
| `config.json` | `fd99da9f62cb950ebd3766c29fd27a09f2543af915ce0b55b9b18e787519fcd1` |
| `generation_config.json` | `dc3497ad1a44de1dd3956dc21b5fa527888f4e99d36f8dcebcdeb8b83f5969d9` |
| `hf_quant_config.json` | `3de0866ff58ba5f0b90dd1fc4fa4a9439886261d18fd799910c0dfc20f49eb4a` |
| `model.safetensors.index.json` | `515db11b599c937027c4a92530737fa1d7b18d53205fe8ca52ab88ce6bf84ace` |
| `model-00001-of-00010.safetensors` | `372cf29ea70cc082e6981518a576161db835800d5333590258d9f008a13965f4` |
| `model-00002-of-00010.safetensors` | `a99c4d759dd69943155847dc22aed5561e26d49647026c1ccb75044d79a3b220` |
| `model-00003-of-00010.safetensors` | `5475758e3b7ee6eb60d9f7e077864b431507a75d47042b94287f74356be2ab22` |
| `model-00004-of-00010.safetensors` … `model-00010-of-00010.safetensors` (40 bytes each) | `60d95b10b6e140a9626a7058d5038528f2ff80148dc4569b881db56052046509` |
| `tokenizer.json` | `3277c00fe5fb3963b3cb7c07b7f183722d2af4d775a4aea7cfb3684d7cccbc2f` |
| `tokenizer_config.json` (with the chat template) | `f424a7be664368d5f9d775e8f89cfb023a9a826ad4e1a8be5fb0421a32f4c679` |

The same 16 lines are in `pins/nemotron-nano-9b-v2-fp8.sha256`, in the format `sha256sum` prints, with the file names relative to the model folder. It was written from this table on 2026-12-15 and is committed.

At the first GPU session (PLAN M5), before the server starts:

```sh
export PATH="$HOME/.local/bin:$PATH"
cd ~/work/models/nemotron-nano-9b-v2-fp8 && sha256sum -c ~/work/filings-rag-mcp/pins/nemotron-nano-9b-v2-fp8.sha256
cd ~/work/filings-rag-mcp && uv run --no-project --python 3.13 python -m filings.hostrun --record-host
```

The first line puts uv on `PATH`: it is `~/.local/bin/uv`, which a non-interactive `ssh` shell does not have there, and `hostrun` calls it by name for `uv pip freeze` (SPEC 16, "uv on the GPU host"). Without it, the first `--record-host` of M5 stopped with `FileNotFoundError` for `uv` (LOG, 2026-12-18, "Development runs, part b"). The second command must report 16 files OK. The third checks the same files and records the SHA-256 of the vLLM environment's `uv pip freeze` output in `data/host/host-record.json` (SPEC 14). If anything differs, nothing runs. The freeze pins the pins file and that record in `config/freeze.json`. From then on, every GPU session starts with `uv run --no-project --python 3.13 python -m filings.hostrun --verify-host`, from `scripts/host/start.sh` (SPEC 16), with uv on `PATH` in the same way. It checks the model files and the vLLM environment against the freeze.

## PostgreSQL image (SPEC 2)

The image is `pgvector/pgvector:pg17@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061` (PostgreSQL License). It was pulled on 2026-12-15 with Docker Desktop on the Mac: `docker pull` printed this digest, the multi-arch index digest that `RepoDigests` also holds, so that one pin serves arm64 Macs and amd64 CI. The image was created 2026-12-08T10:08:51Z and holds PostgreSQL 17.12 (Debian 17.12-1.pgdg13+1) and the pgvector extension 1.0.0 (`vector--1.0.0.sql`). `scripts/db.sh` and CI use it by this digest (SPEC 1, 2 and 22). At data prep, `docker image inspect --format '{{json .RepoDigests}}' pgvector/pgvector:pg17` must list `pgvector/pgvector@sha256:5b07d56d9dff59b4dcfa6bb385f1870c9c4a2f30389bab4444e8d361e0739061`, and T2.4 checks the two versions.

## EDGAR demo filings (SPEC 19)

No filing has been fetched. The demo makes 6 requests (a submissions JSON and the latest 10-K document, for 3M, PepsiCo and Verizon), and only through `uv run --env-file .env python -m filings.edgar fetch`:

- at most 2 requests a second;
- a stop of at least 10 minutes after any 403;
- never from 2027-01-10 00:00 UTC to 2027-01-19 00:00 New York time (SPEC 19).

The URLs, sizes and SHA-256 go to `results/edgar-demo.json`. The documents stay in `data/edgar/`.

## Licenses

| What | License | How it is used |
|---|---|---|
| FinanceBench questions and answers | CC BY-NC 4.0 | non-commercial: the owner's own website, where the results may be published, is non-commercial, as the owner confirmed on 2026-12-15; attributed in README, NOTICE and the website export. No committed file holds a question whole: the results name each question by its id (SPEC 16). The committed answer rows (`results/answers/**`, the development set included) and grader reasons (`results/grades/**`) repeat phrases of the questions and quote the reference answers, and the retrieval rows (`results/retrieval/**`) hold each question's gold pages; the counts of 2026-12-20 are under "FinanceBench questions" above (NOTICE). The website export (git-ignored) shows the questions and reference answers of three traces, unchanged. The ids, document names, counts and page numbers in these docs, and in `docs/checks/`, come from the dataset (NOTICE). The numeric examples in TESTING are synthetic |
| FinanceBench PDFs | none stated | locally only. Committed model answers and grader reasons can quote short passages; the passage texts themselves are not committed; the three traces of the website export hold short quotations, if the owner decides to publish them |
| bge-base-en-v1.5 | MIT | local embeddings |
| Nemotron Nano 9B v2 FP8 | NVIDIA Open Model License | served on the GPU host |
| vLLM | Apache-2.0 | GPU host |
| PostgreSQL, pgvector | PostgreSQL License | local container |
| Python packages (`pyproject.toml`) | anthropic Apache-2.0; mcp MIT; numpy BSD-3-Clause (with bundled MIT, Zlib, 0BSD, CC0 parts); onnxruntime MIT; pandas BSD-3-Clause; pgvector MIT; psycopg and psycopg-binary LGPL-3.0-only; pydantic MIT; pypdfium2 BSD-3-Clause and Apache-2.0 (PDFium); tokenizers Apache-2.0; pytest MIT; ruff MIT; httpx2 BSD-3-Clause (the `License-Expression` of its 2.18.1 metadata) | dependencies |
| Data checks only | pypdf BSD-3-Clause; cryptography Apache-2.0 or BSD-3-Clause | `uv run --with`, not in `pyproject.toml` |

## Sizes

| Item | Where | Size |
|---|---|---|
| FinanceBench file | Mac, `data/financebench/` | 958,087 bytes |
| 84 PDFs | Mac, `data/financebench/pdfs/` | 165,527,662 bytes |
| 6 development PDFs | Mac, `data/dev/pdfs/` | 7,272,517 bytes (downloaded on 2026-12-17; LOG, "2026-12-17: Data prep (PLAN M3)") |
| Embedding model | Mac, `models/bge-base-en-v1.5/` | 436,524,393 bytes for the six files (downloaded on 2026-12-17; LOG, "2026-12-17: Data prep (PLAN M3)") |
| Database volume and image | Mac, Docker | the volume `filings-rag-pgdata` 365.9MB and the image `pgvector/pgvector:pg17` 711MB, as `docker system df -v` printed them on 2026-12-18; `docker image ls` printed the image's disk usage as 711MB and its content size as 171MB (LOG, "2026-12-18: The tenth fix pass") |
| Nemotron FP8 | GPU host | 10,302,627,942 bytes (already there) |

On 2026-12-15 the Mac had 56 GiB free (`df -h /System/Volumes/Data`).
