# Engineering workflow

The specification, the code, the tests and the documents of this repository are written by AI coding agents (Claude Code sessions). Each works in a separate session with its own brief, under written rules ([CLAUDE.md](../CLAUDE.md)). The owner chose the project and its scope, set the rules and decides what is merged. Commit messages carry no co-author line, by the owner's decision of 2026-12-02. This document is the record of how agents were used.

The problem this workflow addresses: an agent can produce a pipeline, its tests and a convincing comparison that are all wrong in the same way. So:

- the decision rule and every expected value are fixed before any code or run;
- the test questions stay untouched until a freeze commit;
- the tests are written by a different session than the code;
- planted bugs check that the tests can fail;
- the grader model is checked against a deterministic checker, and a blind check by a person is left as a to-do;
- a separate review session recomputes every number;
- every number rests on a command.

**State on 2026-12-18: development runs done.** The specification, the tests, the code, the data and the development set are done (PLAN M0 to M4), and so are the development runs (M5): the first pass, its Claude answers on 2026-12-17 (part a), then its GPU session (part b) and its grading (part c) on 2026-12-18; then, on 2026-12-18, the second pass and the scripts check. The amendments they led to are in the documents (the ninth, tenth and eleventh fix passes), with the tests and the code brought to them (M1e and M2c). The twelfth fix pass, in two parts, added a comparison of `nemotron-off-2` with `nemotron-off` (TESTING T17.10). Next come its tests and its code (M1f and M2d), then the push of main, with the owner's approval, and CI passing on that commit, then the freeze (M6). This document is a skeleton until the project ends ([PLAN](PLAN.md), M14). Run log: [LOG.md](../LOG.md).

## 1. Roles

| Role | Reads | Writes | What happened |
|---|---|---|---|
| Specification | the brief, the data, the documentation of the SDKs and models used | `docs/`, `docs/checks/`, `pins/`, README, CLAUDE.md, LOG, `pyproject.toml`, `uv.lock` | done on 2026-12-15, with no code and no model run. Then three reviews and eight fix passes to 2026-12-16, the sixth in three parts and the eighth in five, on the points that the reviews, the tests and the code left open. On 2026-12-18, the ninth, in two parts, on what the eighth, the development set and the first pass of the development runs left, the tenth, on the session scripts and their check, the eleventh, on the results of the second pass and the scripts check, and the twelfth, in two parts, on the comparison of `nemotron-off-2` with `nemotron-off`. Commits in LOG |
| Test writer | SPEC, TESTING, the interface of SPEC 23; not the code | `tests/`, stubs | done on 2026-12-15 (M1), with no code: 232 test functions for TESTING 1 to 17, 19 to 21 and H, against stubs that raise `NotImplementedError`. The sections were split among seven sub-agents of the test writer, each with the same rules, and the test writer checked and committed their files. Gaps and commits in LOG. The tests were then brought to the fix passes, each time before the code: M1b and M1c on 2026-12-15, M1d on 2026-12-16, and M1e, to the ninth, on 2026-12-18. M1c, M1d and M1e have no LOG entry of their own |
| Implementer | SPEC, TESTING, the tests | `filings/`, `scripts/`, `prompts/`, `config/`, CI | done on 2026-12-16 (M2): the code, then the 33 planted bugs. Brought to the eighth fix pass on 2026-12-17 (M2b). M2 and M2b have no LOG entry of their own; the eighth fix pass records the state M2 left. Then data prep (below). Brought to the ninth fix pass on 2026-12-18 (M2c, LOG), with the two scripts of a GPU session |
| Data prep (the implementer) | DATA, PLAN M3, SPEC 1, 5 and 21 | `data/dev/pdfs/`, `models/bge-base-en-v1.5/` and `data/logs/`, all git-ignored; `pins/dev.sha256` and `pins/bge-base-en-v1.5.sha256`; `dev/documents.json`; `results/planted.txt`; LOG | done on 2026-12-17 (M3): the downloads checked against DATA and pinned, both corpora ingested, the evidence check repeated (188 of 189), and the planted run, 33 of 33 caught |
| Development-set writer | the 6 development PDFs and SPEC 21; not the 150 test questions | `dev/questions.jsonl` | done on 2026-12-17 (M4) by a fresh agent: 30 items, 18 with a number answer. `dev-29` was replaced before the check, after H4 found a FinanceBench answer's text in it |
| Development-set checker | the PDFs and the items; not the writer's notes | the list of dropped items | done on 2026-12-17 (M4) by a second fresh agent, after the writer: each answer worked out again without the items' answers, then compared. None dropped |
| Runs | SPEC 14 to 16 | `results/`, LOG | the first pass of M5: part a on 2026-12-17, the retrieval and run packet of the development set and the `haiku-1` and `sonnet` answers; part b on 2026-12-18, the first GPU session, with `nemotron-off` and `nemotron-on`; and part c on 2026-12-18, the grading of the four runs, 120 grades. Then, on 2026-12-18, the second pass and the scripts check. Next M6 to M9; the GPU host only through `ssh gpu` |
| Reviewer | everything | review fixes, LOG, this file | planned (M11) |

## 2. Rules that make a result mean something

| Rule | How it works here | What happened |
|---|---|---|
| Specification first | SPEC fixes the parser, chunks, search, prompts, engines, grading, metrics and the decision rule before any code exists | held so far |
| Data checked, not assumed | the page numbering and the evidence text were measured on the PDFs before SPEC fixed them | held: the gold page is the 0-based number + 1 (DATA) |
| Freeze before the test set | every command that reads a test question or answer goes through a gate that stays shut until `config/freeze.json` is committed; after that, a change to the code, prompts or settings needs a logged amendment, and its reruns are sensitivity results (SPEC 14) | [to be recorded] |
| Tests independent of the code | expected values come from SPEC and TESTING; tests are written in a separate session, before the code | [to be recorded] |
| Expected values computed twice | every value in TESTING by two methods, with scripts kept outside the repository | done for TESTING on 2026-12-15 and 2026-12-16 |
| Held-out development set | written from 6 other documents without the test questions, and checked by a second pass (SPEC 21) | [to be recorded] |
| Mutation checks | the planted bugs of TESTING P must each be caught | [to be recorded] |
| Same input for every engine | one prompt file per setting; prompt hashes compared across runs (SPEC 16) | [to be recorded] |
| Grader checked | a deterministic numeric checker (SPEC 11.2); blind labels by the owner (SPEC 11.3), unclaimed until done; a grader repeat (SPEC 11.4) | [to be recorded] |
| Numbers from commands | README's table is generated from `results/` and checked in CI; unmeasured is `[X]` | [to be recorded] |
| Failed runs kept | failures are results, kept and reported | so far: the first run of the data check failed without `cryptography`, and is recorded in DATA |

## 3. Review: what was found and fixed

[To be written after M11.]

## 4. How to reproduce any number

Each results file names the command that wrote it, the commit and the freeze in its `meta` (SPEC 16). DATA gives the commands that fetch and check the data. SPEC 10.1 gives the GPU server command. CI has no GPU, no models and no API key: it lints, runs the tests that need none of them, and checks README's table against `results/`.
