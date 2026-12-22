# filings-rag-mcp

Question answering over SEC filings with page citations, served to MCP clients, and a measured comparison of an open model on a single cloud GPU with paid Claude models.

**Status: results, provisional.** The code and settings were frozen before any test question was retrieved. Every test run has been made and graded, and the figures under [Results](#results) come from `results/summary.json`. The verdict is provisional until a person's blind labels of a sample of the answers exist ([The grader check](#the-grader-check)). Not done yet: the website export and the live EDGAR demo.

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
**Main comparison.** Provisional: grader not validated on non-numeric questions. Nemotron is worse by more than 10 points: on these 150 questions, Nemotron Nano 9B v2 (FP8, reasoning off, at most 2,048 output tokens) on one L4 is less accurate than Claude Haiku 5.5 (adaptive thinking at effort medium, at most 16,384 output tokens) by more than the margin, also when every missing answer counts in Nemotron's favour. 95 % intervals of the difference: [-26.7, -12.7] points (bootstrap), [-26.9, -12.6] points (Tango); with missing answers in Nemotron's favour, [-26.7, -12.7] and [-26.9, -12.6] points.

| Run | Configuration | Accuracy [95 % interval] | Citations correct | Total time p50 / p90 | Cost per 1,000 questions |
|---|---|---|---|---|---|
| `single/nemotron-off` | Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4 | 40.0 % [32.5, 48.0], 60 of 150 | 50.0 % of 76 | 6.80 / 24.76 s | $0.33 |
| `single/nemotron-on` | Nemotron Nano 9B v2 FP8, reasoning on, at most 16,384 output tokens, one L4 | 52.0 % [44.1, 59.8], 78 of 150 | 36.3 % of 102 | 38.79 / 83.57 s | $2.04 |
| `single/nemotron-off-2` | Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4 | 38.0 % [30.6, 46.0], 57 of 150 | 50.7 % of 71 | 6.98 / 27.98 s | $0.35 |
| `single/haiku-1` | Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens | 59.3 % [51.3, 66.9], 89 of 150 | 80.2 % of 101 | 2.70 / 4.77 s | $0.93 |
| `single/haiku-2` | Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens | 58.0 % [50.0, 65.6], 87 of 150 | 80.0 % of 100 | 2.81 / 4.95 s | $0.94 |
| `single/sonnet` | Claude Sonnet 5.5, adaptive thinking at effort medium, at most 16,384 output tokens | 62.7 % [54.7, 70.0], 94 of 150 | 77.1 % of 105 | 2.29 / 4.38 s | $15.51 |
| `shared/nemotron-off` | Nemotron Nano 9B v2 FP8, reasoning off, at most 2,048 output tokens, one L4 | 26.7 % [20.2, 34.3], 40 of 150 | 32.3 % of 62 | 5.38 / 28.76 s | $0.34 |
| `shared/haiku` | Claude Haiku 5.5, adaptive thinking at effort medium, at most 16,384 output tokens | 50.0 % [42.1, 57.9], 75 of 150 | 67.4 % of 89 | 3.00 / 5.39 s | $0.97 |

Retrieval, `single` setting: page recall@10 0.613, MRR@10 0.367.
Retrieval, `shared` setting: page recall@10 0.436, MRR@10 0.248.

The grader agrees with the numeric checker on 416 of 416 single-number answers (100.0 %). The grader was checked against the deterministic numeric checker on the 52 single-number questions only. The planned blind check of answers by a person was not done, so the grader is not validated on the other questions.

Times are taken where each engine runs: Nemotron's on the GPU host, Claude's from the Mac over the internet (SPEC 12.4). Costs: Claude's at list price, including retried attempts; Nemotron's from GPU hours (SPEC 12.6).
<!-- results:end -->

## Reading the results

`single` is the main setting: the search sees only the question's own document. In `shared`, one store holds all the documents. Both settings ask the same 150 questions ([SPEC 0](docs/SPEC.md#0-what-this-project-measures), [7](docs/SPEC.md#7-hybrid-search-and-the-two-settings)).

### The grader check

The labels come from a grader model, `claude-opus-5-5`, run through the Message Batches API. It reads the question, the analyst's answer and note, and the engine's visible answer, and labels the answer correct, incorrect or declined ([SPEC 11.1](docs/SPEC.md#111-grader)). What the check of the grader rests on:

- **The numeric checker** ([SPEC 11.2](docs/SPEC.md#112-numeric-checker)). A deterministic checker labels the answers to the 52 questions whose analyst's answer is a single number. It agrees with the grader on 416 of 416 such answers, 52 of 52 in each of the eight runs: 182 of the 416 are answers that both call declined, 208 are correct and 26 incorrect by both (`results/grades/numeric.jsonl`). So the grader's agreement is the same on both runs of the main comparison, and the grader rule of [SPEC 13](docs/SPEC.md#13-statistics-and-decision-rule) leaves the verdict as it is. The answers to the other questions have no such check.
- **The grader repeat** ([SPEC 11.4](docs/SPEC.md#114-grader-repeat)). The 60 answers of the blind sample were graded a second time with the same requests, and 0 labels changed. That shows the grader is consistent on them, not that it is right.
- **Blind labels by a person** ([SPEC 11.3](docs/SPEC.md#113-blind-labels-by-the-owner)). The project's owner is to label the same 60 answers without seeing the run or the grader's label. Those labels do not exist yet. Until they do, the grader is not validated on the questions that are not single-number ones, and the verdict is provisional, as its first sentence says ([SPEC 13](docs/SPEC.md#13-statistics-and-decision-rule)).

### What is not claimed

As [SPEC 0](docs/SPEC.md#0-what-this-project-measures) sets out:

- **Scope.** The results hold for these 150 questions, FinanceBench's open sample. Its full set is not public.
- **Contamination.** FinanceBench and the filings are public, so any of these models may have seen them in training. Every engine gets the passages, and an answer from memory still has to match the analyst's answer. Even so, contamination cannot be ruled out, and it may differ between engines.
- **Test-set exposure.** The question profile, the numeric checker with its scale phrases, and the choice of the single-number questions were written with the test questions and their reference answers in view. The prompts, the search settings and the engines' settings were set on a separate development set only, and no retrieval, engine or grader run used a test question before the freeze.
- **Configurations, not models.** The verdict compares two configurations: Claude Haiku 5.5 with adaptive thinking at effort medium and at most 16,384 output tokens, and Nemotron with reasoning off and at most 2,048. A Haiku run with thinking turned off would be a closer match; it was not run.
- **Latency.** The engines are not timed head-to-head. Nemotron's times are taken on the GPU host over the loopback address, Claude's from the Mac over the internet to the API, each with 8 requests in flight. Each figure describes its own setup, not which engine answers faster.
- **GPU cost.** Nemotron's cost per 1,000 questions assumes that the GPU, at $0.8048 an hour, is busy the whole time, and leaves out start-up, idle time, storage and data transfer. The GPU runs at stock clocks, which nothing locks, so it boosts and may slow down for power or heat. It did: in each of the four test runs, every busy sample of the GPU carries the one clock event reason `0x0000000000000004`, the software power cap ([SPEC 10.1](docs/SPEC.md#101-nemotron-on-the-l4)), at a mean draw of 71.8 to 72.0 W and with the SM clock between 765 and 1,815 MHz (`gpu_samples` in `results/answers/<setting>/<run>-meta.json`), so the cost per 1,000 questions is the cost at those clocks.
- **Repeats.** There is one run per configuration, except Haiku, run twice, and one repeat of Nemotron without reasoning, in the same server process as the first. vLLM at temperature 0 is not guaranteed to give the same output under batching, and a run's answers are those of one server process: the same request can be answered differently in another. Between the two Haiku runs, 4 questions changed between correct and not correct; between the two Nemotron runs, 9 (`other_comparisons` in `results/summary.json`).
- **The grader.** The labels come from a model, checked as above.

### Notes on the figures

- **Citations correct** counts the answers that cite at least one passage on a page that the evidence names, among the answered rows not declined by their own text; the table gives that denominator ([SPEC 12.3](docs/SPEC.md#123-citation-correctness)).
- **Declined answers.** An answer is declined by its own text when its final-answer line says that the answer cannot be determined ([SPEC 10.3](docs/SPEC.md#103-reading-an-answer-all-engines)); the grader labels each answer as it reads it, declined included. The two differ for 4 answers, 2 of `single/sonnet` and 2 of `shared/haiku`: their final-answer lines say so, and the grader labelled 3 of them correct and 1 incorrect. Accuracy and the label counts follow the grader's labels ([SPEC 12.1](docs/SPEC.md#121-accuracy), [17](docs/SPEC.md#17-readme-numbers)), so these 4 count as the grader labelled them. Citation correctness counts only the answers not declined by their own text ([SPEC 12.3](docs/SPEC.md#123-citation-correctness)), so it leaves these 4 out, also from the rate among correct answers.
- **Retrieval.** In both settings the vector ranking alone has a higher page recall than the fused ranking at every cutoff, 1, 3, 5 and 10: at 10, 0.693 against 0.613 in `single` and 0.510 against 0.436 in `shared` (`retrieval.<setting>.recall_at` in `results/summary.json`), and its MRR@10 is 0.430 against 0.367 and 0.303 against 0.248 (from `results/retrieval/<setting>.jsonl`; [LOG](LOG.md), 2026-12-20, "Review"), so the passages that every engine got came from a ranking that one of its own two parts beats on these questions. The fusion ([SPEC 7](docs/SPEC.md#7-hybrid-search-and-the-two-settings)) was fixed before the freeze and has not been changed since ([SPEC 14](docs/SPEC.md#14-freeze)).
- **`single/nemotron-on`** was the first run with top-p sampling in its server process, so its first requests also carry the time that vLLM took to compile its top-p sampling kernels. That time is kept in its times ([SPEC 12.4](docs/SPEC.md#124-latency)). One of its answers ran to the limit of 16,384 output tokens while still reasoning, so it has no answer and counts as not correct.
- **Spend.** The project's API spend, `spend_usd` in `results/summary.json`, is the total of the spend ledger `results/spend.jsonl`: $10.2932710 ([SPEC 15](docs/SPEC.md#15-order-of-runs-budget-and-stop-lines)). The ledger counts a reservation that was never settled at its reserved amount, since its request may have been billed. So the total includes $1.9575940 of 42 reservations left open when the grader repeat was interrupted on 2026-12-19 and run again; the settled amount is $8.3356770. Of that, grading the 1,199 answers took $3.754926, at the batch price (`grader` in `results/summary.json`).

## Documents

- [Specification](docs/SPEC.md): what every part must do, and the decision rule.
- [Tests](docs/TESTING.md): every check and its expected values.
- [Data](docs/DATA.md): sources, pins, licenses, download commands and the data checks.
- [Plan](docs/PLAN.md): stages, the owner's to-dos and what is not done.
- [Log](LOG.md): what was run, with commands and results.
- [Engineering workflow](docs/AGENT-WORKFLOW.md): roles, what happened, the review's findings and how to reproduce any number.

## Data and licenses

FinanceBench (Islam et al., *FinanceBench: A New Benchmark for Financial Question Answering*, arXiv:2311.11944, 2023) is licensed CC BY-NC 4.0. The source PDFs are public company filings; they are used locally and are not redistributed here. The details are in [DATA.md](docs/DATA.md#licenses). [NOTICE](NOTICE) gives the attribution and lists the files that hold material derived from FinanceBench.

The code of this repository is under the MIT license ([LICENSE](LICENSE)). The material derived from FinanceBench that NOTICE lists stays under CC BY-NC 4.0.
