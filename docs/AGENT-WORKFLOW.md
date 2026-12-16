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

**State on 2026-12-15: specification only.** This document is a skeleton until the project ends ([PLAN](PLAN.md), M14). Run log: [LOG.md](../LOG.md).

## 1. Roles

| Role | Reads | Writes | What happened |
|---|---|---|---|
| Specification | the brief, the data, the documentation of the SDKs and models used | `docs/`, `docs/checks/`, `pins/`, README, CLAUDE.md, LOG, `pyproject.toml`, `uv.lock` | done on 2026-12-15, with no code and no model run. Commits in LOG |
| Test writer | SPEC, TESTING, the interface of SPEC 23; not the code | `tests/`, stubs | done on 2026-12-15 (M1), with no code: 232 test functions for TESTING 1 to 17, 19 to 21 and H, against stubs that raise `NotImplementedError`. The sections were split among seven sub-agents of the test writer, each with the same rules, and the test writer checked and committed their files. Gaps and commits in LOG |
| Implementer | SPEC, TESTING, the tests | `filings/`, `scripts/`, `prompts/`, `config/`, CI | planned (M2) |
| Development-set writer | the 6 development PDFs and SPEC 21; not the 150 test questions | `dev/questions.jsonl` | planned (M4) |
| Development-set checker | the PDFs and the items; not the writer's notes | the list of dropped items | planned (M4) |
| Runs | SPEC 14 to 16 | `results/`, LOG | planned (M5 to M9); the GPU host only through `ssh gpu` |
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
