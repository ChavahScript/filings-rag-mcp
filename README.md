# filings-rag-mcp

Question answering over SEC filings with page citations, served to MCP clients, and a measured comparison of an open model on a single cloud GPU with paid Claude models.

**Status: specification.** The design, the tests and the data checks are written; the code is not. There are no results yet, so this page shows no numbers.

## What it does

- **Retrieval.**
  - Filings are split into page-aware chunks.
  - Each chunk gets a local embedding (bge-base-en-v1.5 on ONNX Runtime) and a PostgreSQL full-text entry, both stored in PostgreSQL with pgvector.
  - Search fuses the two rankings by reciprocal rank ([SPEC 3–7](docs/SPEC.md#3-parsing-and-text)).
- **MCP server.**
  - The official Python `mcp` SDK over stdio offers the search as tools for MCP clients such as Claude Desktop, Claude Code and Cursor.
  - Every result carries its citation: document, page and source link ([SPEC 8](docs/SPEC.md#8-mcp-server)).
- **Evaluation** on FinanceBench's open sample of questions about 10-K, 10-Q and 8-K filings and earnings releases ([SPEC 0, 9–13](docs/SPEC.md#0-what-this-project-measures)).
  - **Engines.** NVIDIA Nemotron Nano 9B v2 in FP8, served with vLLM on one NVIDIA L4, with reasoning off and on; Claude Haiku 5.5 and Claude Sonnet 5.5 through the Anthropic API, with adaptive thinking at effort medium. Every engine gets the same retrieved passages.
  - **Grading.** A grader model labels each answer. It is checked against a deterministic numeric checker on the single-number questions, and against blind labels by a person if those are made; until then the verdict is provisional.
  - **Reported:** accuracy with confidence intervals; citation correctness; page recall of the retrieval; latency; cost per thousand questions.
  - **Decision rule.** Fixed before any run: a paired non-inferiority test with a 10-point margin, comparing two configurations: Nemotron with reasoning off and at most 2,048 output tokens, against Claude Haiku 5.5 with adaptive thinking at effort medium and at most 16,384 output tokens. The outcome is one of: non-inferior within 10 points; "Nemotron is worse by more than 10 points"; or inconclusive ([SPEC 13](docs/SPEC.md#13-statistics-and-decision-rule)).
- **Live EDGAR path.** A small client fetches a few recent 10-Ks within the SEC's fair-access rules, for the MCP demo only ([SPEC 19](docs/SPEC.md#19-edgar-live-path-demo-not-evaluated)).

## Results

<!-- results:begin -->
No results yet.
<!-- results:end -->

## Documents

- [Specification](docs/SPEC.md): what every part must do, and the decision rule.
- [Tests](docs/TESTING.md): every check and its expected values.
- [Data](docs/DATA.md): sources, pins, licenses, download commands and the data checks.
- [Plan](docs/PLAN.md): stages, the owner's to-dos and what is not done.
- [Log](LOG.md): what was run, with commands and results.
- [Engineering workflow](docs/AGENT-WORKFLOW.md)

## Data and licenses

FinanceBench (Islam et al., *FinanceBench: A New Benchmark for Financial Question Answering*, arXiv:2311.11944, 2023) is licensed CC BY-NC 4.0. The source PDFs are public company filings; they are used locally and are not redistributed here. The details are in [DATA.md](docs/DATA.md#licenses). [NOTICE](NOTICE) gives the attribution and lists the files that hold material derived from FinanceBench.
