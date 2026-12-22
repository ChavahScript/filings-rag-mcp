# Plan

The stages run in order. Each names the SPEC sections it covers and what must hold before the next one starts. The owner's to-dos come after the stages; none counts as done until the owner has done it.

## M0. Specification: done on 2026-12-15

- **Written:** SPEC, TESTING, DATA, this plan, README, CLAUDE.md, LOG, `pyproject.toml` with `uv.lock`, `.gitignore` and `.env.example`.
- **Pinned:** the question file and the 84 PDFs (`pins/financebench.sha256`).
- **Checked:** the data checks of DATA.md (page numbering, evidence text, PDF text characters, question profile, files against the tree).
- **Not done here:** no code, no retrieval, no model run and no container.

## M1. Tests first (TESTING): done on 2026-12-15

- **First commit:** `tests/conftest.py`, with the network guard and the markers, and its own test T19.8, before any other test. Until then there is no `tests/` folder, and `uv run pytest` exits with code 1: `filterwarnings = ["error"]` turns pytest's warning that `testpaths` finds no files into an error. That is expected. CI is not enabled before this commit; its workflow is written in M2 (SPEC 22).
- The tests of TESTING are written separately, before the code is seen, from SPEC and TESTING alone.
- They go with stubs of the interface of SPEC 23 that raise `NotImplementedError`, and with `tests/test_hygiene.py`.
- TESTING 18 is not written here. Its tests are written at M12, in `tests/export/`, before the export code, and `export.website` has no stub until then.
- **Exit:** the tests are committed, and every test that needs code fails against the stubs.
- **Done:** LOG, "2026-12-15: Tests against stubs (PLAN M1)": 492 tests fail against the stubs, 487 with `NotImplementedError` and 5 with `FileNotFoundError` for files that M2 writes, and none for another reason. The tests were brought to the later fix passes at M1b (LOG), M1c and M1d.

## M2. Implementation (SPEC 2 to 23): done on 2026-12-16

- **Writes:** the modules of SPEC 23 except `export.website`, which M12 adds outside the frozen paths; `scripts/db.sh`, `prompts/answer.txt`, `prompts/grader.txt`, `config/eval.toml` (not yet frozen) and the CI workflow (SPEC 22).
- **Then:** the planted bugs of TESTING P, as patches in `tests/planted/` with `scripts/planted.sh`. Two of them, P4 and P15, are caught only by `db` tests, so the run that counts waits for the database (M3).
- **Exit:**
  - `uv run pytest -q` is green, with skips only for a missing database, model, data or GPU, and for H8 until the planted run;
  - ruff is clean;
  - the 33 patches are written, and H7 passes.
- **Done:** LOG, "2026-12-16: The eighth fix pass": at 139c57b, as M2 left it, 579 tests pass, 28 skip (the `db` and `model` tests, the 3 tests of the development questions, and H8) and 3 are deselected, and ruff is clean. H7, which finds the 33 patches, is among those that pass. The code was brought to the eighth fix pass at M2b, on 2026-12-17.

## M3. Data prep (SPEC 1 to 7, DATA): done on 2026-12-17

- **Needs:** the owner's to-do 3 (Docker Desktop running).
- **Steps:**
  1. Check that the pgvector image is the one SPEC 1 pins: its `RepoDigests` lists the digest pulled on 2026-12-15 (DATA, "PostgreSQL image"). If the image is gone from the Mac, pull it by that digest, never by the tag alone.
  2. Download and check the development PDFs and the embedding model, and write `dev/documents.json` (SPEC 21).
  3. Start the database and ingest the 84 + 6 documents.
  4. Repeat the evidence check on the clean text (188 of 189 expected).
  5. Write the counts (pages, chunks, tokens, time) into LOG.
  6. With the database up, run `scripts/planted.sh` from a clean tree, and commit `results/planted.txt`.
- **Exit:** the `db`, `model` and `data` tests of TESTING 1 to 8 pass. T2.4 among them finds PostgreSQL 17.12 and pgvector 1.0.0. `results/planted.txt` shows every planted bug caught (TESTING P, H8).
- **Done:** LOG, "2026-12-17: Data prep (PLAN M3)": the 31 `db`, `model` and `data` tests of TESTING 1 to 8 pass, T2.4 finds 17.12 and 1.0.0, and `results/planted.txt` ends "33 of 33 caught".

## M4. Development set (SPEC 21): done on 2026-12-17

- 30 questions on the 6 development documents, written separately from those PDFs only, without the 150 test questions.
- An independent second pass checks every quote and answer, and the items it disputes are dropped.
- **Exit:** `dev/questions.jsonl` and `dev/dropped.json` (SPEC 21) are committed, and T21 passes.
- **Done:** LOG, "2026-12-17: Development set, written (PLAN M4)" and "2026-12-17: Development set, checked (PLAN M4)": 30 items written, none dropped, and T21.1 to T21.3 pass at 29d0b0a.

## M5. Development runs (SPEC 15, step 3): done on 2026-12-18

- **Needs:** the owner's to-do 1 (Claude sign-in and budget).
- **Claude:** Haiku and Sonnet live, and the grader through the Batch API (`filings.grade --setting dev`, SPEC 11.1), on the development set; two passes within $15 in all (SPEC 15).
- **The two passes** (SPEC 15, step 3). The first ran on 2026-12-17 and 2026-12-18: LOG, "Development runs", parts a, b and c. The second, after the amendments that the first led to: `haiku-1` and `sonnet` again, then the grading of every `answered` row of the four runs, the Nemotron rows of the first pass included. It ran on 2026-12-18 (LOG, "Development runs, the second pass"): no label changed in any of the four runs, and it spent $0.8196336, against the estimate of $0.8185257 (SPEC 15). Nemotron would have run again, in another GPU session of at most 45 minutes, had an amendment changed the prompts, the Nemotron request or the reading of the answers; none did.
- **Measured, then fixed by amendment before the freeze:** the prompt tokens, the engines' output tokens, and the grader's output tokens, which set its `max_tokens` and the grading budget (SPEC 11.1, 15). The plan's worst case, with the reserve for repeating both main runs, must then be at most $100; if it is not, runs are dropped in the order of SPEC 15, and if it still is not, nothing more is spent.
- **A GPU session**, as M5 ran it at both of its starts (LOG, 2026-12-18, "Development runs, part b"), and as M8 and any later session run it:
  - **The starter,** whoever starts the host, works outside this repository. They launch the host, trying again while AWS has no capacity, and stop it at the hard stop, the launch plus the session's limit, whatever is running then. Before anything of this repository runs there, they do step 0 below on the host and write two files there: `data/runs/step0-<YYYYMMDDTHHMMZ>.txt`, then `data/runs/clock-q-<YYYYMMDDTHHMMZ>.txt`. The `clock-q` file comes last, and it marks step 0 done.
  - **The session,** on the Mac, runs nothing on the host before the `clock-q` file is there. Its stop line is 12 minutes before the hard stop (SPEC 15). Before `start.sh`, it moves what earlier sessions left in the host's `data/runs/` into a new folder there, `data/runs/old-<YYYYMMDDTHHMMZ>/`, named by the UTC time of the move, with `mv`, each file or folder to the same path under it. Everything is moved but this session's `step0-…` and `clock-q-…` files, which the starter wrote for it; the run packets with their prompts, `<setting>/packet.json` and `<setting>/prompts.jsonl`, which the session copies there again anyway, the development set's `dev/packet.json` and `dev/prompts.jsonl` among them whatever the session runs (below); and the `old-…` folders, which stay on the host and are not copied to the Mac. So nothing of an earlier session is taken for this session's: `stop.sh` would read an old `server.pid`, such as the one M5 left, if `start.sh` stopped at step 1 or 2, and send `TERM`, then `KILL`, to the process group of that number if a process of the same user had it by then; and a run's folder could hold an earlier run's files if the run failed before writing its own. The development packet and prompts stay on the host, or are copied there again with the session's own, because T10.13, which `stop.sh` runs at step 5, reads its prompts from `data/runs/dev/prompts.jsonl`: without that file it skips 2 of its 3 tests, as at M8, where the move took the whole `dev/` folder, the scripts check's two runs with the packet and prompts, and T10.13 ran 1 of 3 (LOG, 2026-12-18, "Second GPU session"). The run folders under `dev/`, like any run folder of an earlier session, are moved. The session then runs steps 1 to 5, copies the session's files to the Mac (SPEC 16) and collects the runs. When it has finished with the host, for any reason, it creates `data/runs/host-done.txt` on the Mac, holding the UTC time, after copying back what it can: that releases the host, which the starter may then stop before the hard stop.
  - **The host steps** run from the committed `scripts/host/start.sh` (steps 1 to 4) and `scripts/host/stop.sh` (step 5), SPEC 16. At M5 they ran from two scripts made for the session in the git-ignored `data/runs/partb/`. From now on, nothing of a session runs from `data/` (CLAUDE.md).
- **Scripts check** (at most 45 minutes), after M2c and before the freeze. The committed session scripts have run only against the stubs of the tests (T16.4, T16.5), and M8, after the freeze, would be the first session to run them on the host. After the freeze, a fix to `scripts/` is an amendment, and a run that the frozen code could not finish has no primary result (SPEC 14). So one GPU session runs them first, on the development set:
  - **Before it,** on the Mac, the development packet is written again, `uv run python -m filings.packet --setting dev`, and the new `results/packets/dev.json` is committed; the first pass's stays in git. M2c changed `config/eval.toml` and `filings/hostrun.py`, two of the files that the packet pins (SPEC 14), so `hostrun` would stop at the old packet with a `PacketError`.
  - **The session** is a GPU session as above, with the starter, step 0, and the stop line 12 minutes before the hard stop. It runs `scripts/host/start.sh <stop line> dev/nemotron-off dev/nemotron-on`, then `scripts/host/stop.sh <stop line>`, started and followed as SPEC 16 says.
  - **Its files** go from the host's `data/runs/` to `data/runs/scripts-check/` on the Mac, not to the same paths as SPEC 16 says for a session, so that the files of part b stay as they are; `data/runs/host-done.txt` still releases the host. Its rows are not collected: the Nemotron rows of the first pass stay (SPEC 15). Without `config/freeze.json`, `start.sh` runs `--record-host` again. That record is copied to `data/runs/scripts-check/host-record.json` and compared with `data/host/host-record.json`: `pins_sha256`, `vllm_version` and `pip_freeze_sha256` must be equal. The freeze reads part b's record, as M6 says.
  - **It passes** when `start.sh` exits 0 after both runs, each with a `rows.jsonl` of 30 rows, and `stop.sh` exits 0, its log showing T10.13 run, the server stopped and the GPU free. LOG records it in an entry of its own: the exit statuses of both scripts and of T10.13, and each run's rows by status and wall time, beside part b's. If it fails, the code and its tests are fixed before the freeze, and the check runs again in another session of at most 45 minutes.
  - **Done** on 2026-12-18 (LOG, "Scripts check"): it passed by this rule, and its host record was equal to part b's in `pins_sha256`, `vllm_version` and `pip_freeze_sha256`.
- **First GPU session** (at most 45 minutes):
  0. Before anything of this repository runs on the host, whoever starts the host (outside this repository) resets the GPU clocks. This is done every time, whether a lock shows or not, because the clock fields cannot show a locked range (SPEC 10.1). On the host, under the GPU timing lock, they run these three commands in this order, and write the clock line before and after each, with each command's exit status and answer, to the `step0` file, which LOG copies:

     ```sh
     flock /tmp/gpu-timing.lock sudo -n nvidia-smi -rgc
     flock /tmp/gpu-timing.lock sudo -n nvidia-smi -rmc
     flock /tmp/gpu-timing.lock sudo -n nvidia-smi -rac
     ```

     The clock line is what `nvidia-smi --query-gpu=timestamp,clocks.current.sm,clocks.current.memory,clocks_event_reasons.active --format=csv,noheader` prints. Each command answers "All done." when nothing is locked, so running it is harmless. On this host's driver, `-rac` answers "The requested functionality has been deprecated." and then "All done.", with exit 0; if it is ever refused, the refusal is recorded and the session goes on. A reset can change the clock line with nothing locked: in both sessions of M5, the line right after boot read an SM clock of 2,040 MHz before `-rgc` and 405 to 420 MHz after it, with the same event reasons (LOG, 2026-12-18, "Development runs, part b"). The fields cannot tell a boost right after boot from a lock, which is why the reset runs every time. No command of this repository resets clocks.

     After the three commands, and last, they save what `nvidia-smi -q -d CLOCK` prints, once per session, to `~/work/filings-rag-mcp/data/runs/clock-q-<YYYYMMDDTHHMMZ>.txt` on the host, named by the UTC time of the save (the folder is made if it is missing); this file marks step 0 done. It shows every clock field, the application clocks included, which the clock captures never showed. The output is long, so LOG names the file and does not copy it. The file is copied to the Mac with the session's other files (SPEC 16), where `data/` is git-ignored.
  1. The hash check of DATA ("Nemotron on the GPU host"), then `hostrun --record-host`, which records the vLLM environment for the freeze (SPEC 14). The record is copied to the Mac.
  2. The GPU clocks recorded (SPEC 10.1). If `hostrun --clocks` finds an application-clock setting, the session stops and reports it.
  3. The server with SPEC 10.1's flags, and its maximum-concurrency line.
  4. Both Nemotron modes on the development set, which re-time step 7 of SPEC 15.
  5. T10.13, and the clocks recorded again after the server stops.
- **Every `CHECK:` in SPEC is settled:**
  - the full-text query text (T6.1);
  - the ONNX names and pooling;
  - the maximum concurrency at 32,768 tokens in the server's start-up log (SPEC 10.1);
  - the form of vLLM's stream lines (SPEC 10.1);
  - that the host's driver still prints the clock fields as in the clock captures, and `gpu.csv` as in T16.2's fixture (SPEC 10.1);
  - that a batch request accepts the grader's `output_config.format` (SPEC 11.1);
  - the form of the `model` field in responses (SPEC 10.2);
  - the EDGAR CIKs, which are settled at M13 (SPEC conventions).
- **Settled:** every one of them but the EDGAR CIKs, the ONNX names and pooling at M3 and the rest at M5, the stream lines on T10.13 and the pinned environment (SPEC 10.1). Each CHECK in SPEC, and T6.1's in TESTING, names its LOG entry.
- **Exit:** every change these runs cause is an amendment to SPEC, made before the freeze.
- **Done:** LOG, "Development runs", parts a, b and c (2026-12-17 and 2026-12-18), "Development runs, the second pass" and "Scripts check" (2026-12-18). The changes they caused are in the documents, by the ninth fix pass, in two parts, and the tenth and eleventh; M1e and M2c brought the tests and the code to the ninth.

## M6. Freeze (SPEC 14): done on 2026-12-18

- **Before it:** main is pushed, with the owner's approval, and CI passes on that commit (SPEC 22), so that a failure on Linux, on CI's `ubuntu-24.04` runner (`.github/workflows/ci.yml`), is fixed before the paths are frozen. The tests of the session scripts (T16.4, T16.5) have so far run only under the Mac's bash 3.2, while the scripts themselves ran on the host at the scripts check (M5).
- `uv run python -m filings.freeze --write --host-record data/host/host-record.json` writes `config/freeze.json` (SPEC 14). One commit adds it and `docs/amendments.json` (an empty list). The LOG entry records its hash as the freeze commit.
- From here on, a change to a frozen path needs an amendment (SPEC 14), and the gate checks it.
- **Done:** LOG, "2026-12-18: The freeze (PLAN M6)": main was pushed at 8baa7e9, with the owner's approval, and CI passed on it; F is 0ee967a, which adds exactly `config/freeze.json` and `docs/amendments.json`; at F, with the database up, 849 tests passed and 3 were deselected, ruff was clean and `filings.readme --check` exited 0. The frozen paths are unchanged since: `git diff 0ee967a..HEAD --stat` on them was empty at the review (M11) and after it.

## M7. Test runs on the Mac (SPEC 15, steps 5 and 6): done on 2026-12-18

1. Retrieval in both settings, which writes the prompts.
2. Claude: `haiku-1`, `sonnet`, `haiku-2`, then `shared/haiku`, within the approved budget.

- **Done:** step 1, LOG, "2026-12-18: Test runs, step 1: the retrieval (PLAN M7)": both settings, at f20645a and 1eabfd0, 150 rows each, with their packets; page recall@10 0.613 in `single` and 0.436 in `shared`. Step 2, LOG, "2026-12-18: Test runs on the Mac (PLAN M7)": the four Claude runs at 7645658, 600 rows, all `answered`, $2.7525583 spent. Step 2 ran after the second GPU session (M8), which was moved ahead of it on 2026-12-18 because other programs had the Mac under heavy load, which would have distorted the latencies measured on it; no result depends on the order of the two (LOG, "Second GPU session").

## M8. Second GPU session (SPEC 15, step 7): done on 2026-12-18

- As M5's GPU session: the starter's step 0 first, then the host steps from the committed scripts (SPEC 16). The development packet and prompts, `data/runs/dev/packet.json` and `data/runs/dev/prompts.jsonl`, stay on the host or are copied there again with the `single` and `shared` ones, since `stop.sh` runs T10.13 on them (M5, "A GPU session"). At M8 they had been moved into `old-…` with the rest of `dev/`, and T10.13 ran 1 of its 3 tests.
- `scripts/host/start.sh <stop line> single/nemotron-off single/nemotron-on shared/nemotron-off single/nemotron-off-2`: `hostrun --verify-host`, which checks the model files and the vLLM environment against `config/freeze.json` (SPEC 14); the GPU clocks recorded, as at M5, and if `hostrun --clocks` finds an application-clock setting, the script stops (12) and the session reports it; the server; then the runs, `nemotron-off-2` being the optional one. If more than 5 rows of `nemotron-off` are `error` or `not_run`, `nemotron-off-repeat` runs next and `nemotron-off-2` is left out (SPEC 13).
- `scripts/host/stop.sh <stop line>`: T10.13, if the stop line leaves time, then the server stopped and the clocks recorded again.
- The session has at most 1 hour 30 minutes from the host's launch to its hard stop, and the stop line is 12 minutes before the hard stop (SPEC 15). By the times of M5, the four runs take about 28 minutes, and about 30 with the server's start.
- Each run is collected and checked for identical prompt hashes.
- **Done:** LOG, "2026-12-18: Second GPU session (PLAN M8)": `start.sh` and `stop.sh` exited 0; the four runs, each with 150 rows `answered`, were collected at 3bcbb6e, with identical prompt hashes; no `nemotron-off-repeat` was needed. One row of `single/nemotron-on` ran to 16,384 output tokens while still reasoning and is `no_answer`. T10.13 ran 1 of its 3 tests, the other 2 skipped for the missing development prompts (above). The session ended 44 minutes 53 seconds before the hard stop.

## M9. Grading (SPEC 11): done on 2026-12-19

1. The grader on every answer: first the two runs of the main comparison, then the rest (SPEC 11.1). Then the numeric checker, and the grader repeat on the 60.
2. If a run of the main comparison failed (more than 5 rows `error`, `not_run` or `ungraded`), it is repeated once as `<run>-repeat` and graded (SPEC 13).
3. The blind packet goes to `private/`, for the owner's to-do 4.

- **Done:** LOG, "2026-12-19: Grading (PLAN M9)": 1,199 grades at 12a91e0, none `ungraded`, each at its first attempt; the numeric checker agrees with the grader on 416 of 416 rows; neither main run failed, so none was repeated. The grader repeat's first try was killed just after it sent its first batch, of 42 requests, on 2026-12-19; it ran again on 2026-12-20, and 0 of the 60 labels changed. The first try's 42 reservations, $1.9575940, stay open in the ledger and count in `spend_usd`, as SPEC 15 has it. The blind packet is in `private/blind/`, for the owner's to-do 4.

## M10. Results (SPEC 12, 13, 16, 17): done on 2026-12-19

- **Written:** `results/summary.json`, the README table and the verdict, and the LOG entries.
- README states what is not claimed (SPEC 0) and what the grader check rests on (SPEC 11.3), and, in its text outside the results block, the known effect on the first requests of `nemotron-on`: vLLM compiles its top-p kernels during them (SPEC 12.4).
- **Done:** LOG, "2026-12-19: Results (PLAN M10)": `results/summary.json`, README's results block and the text around it, at 11bd4d7. The verdict is `inferior`, provisional until the owner's blind labels exist. 529 figures were recomputed from the results files, with no mismatch.

## M11. Review: done on 2026-12-20

A review done separately from the implementation:

- reruns the tests and the planted bugs;
- recomputes every figure in README and `summary.json` from the raw results;
- reads a sample of answers and grades for grading errors;
- checks the wording and the hygiene rules.

What it finds, and what is fixed, goes into LOG and AGENT-WORKFLOW.

**Done:** LOG, "2026-12-20: Review (PLAN M11)", at 0f7c858: 623 figures recomputed with 0 mismatches, the bootstrap intervals exactly; 31 of the 31 planted bugs that could be run caught, P4 and P15 not run and the 16 database tests skipped, since Docker Desktop was not running; 832 passed, 17 skipped and 3 deselected; 46 of 48 sampled labels agreed with. Five findings, of wording and of license coverage, and no wrong figure or wrong claim. What was fixed: LOG, "2026-12-20: Documentation after the review (PLAN M11, M14)", and AGENT-WORKFLOW, section 3.

## M12. Website export (SPEC 18)

- **Needs:** the owner's to-dos 5 and 6.
- **Not started:** it waits for those to-dos.
- **Steps:**
  1. The website page is designed from the real results.
  2. SPEC 18 is changed to settle the format of the traces, and where their texts come from or that they are left out, since no file in `results/` holds them (SPEC 16, 18). The change needs no amendment (SPEC 14); LOG records it.
  3. The tests of TESTING 18 are written in `tests/export/` from SPEC and TESTING, before the export code, and committed failing.
  4. `export/website.py` is written until they pass. The export is outside the frozen paths and needs no amendment; it changes no run, so the primary results stay those of F (SPEC 14, 18).
- **Writes:** `site-export/` with `project.json`, `comparison.json` and the three traces.

## M13. EDGAR and MCP demo (SPEC 8, 19)

- **Needs:** the owner's to-do 2, and a time outside 2027-01-10 00:00 UTC to 2027-01-19 00:00 New York time (SPEC 19).
- **Not started:** it waits for that to-do and that time.
- **Steps:**
  1. Make the 6 requests.
  2. Ingest them as corpus `edgar`.
  3. Run a short demo through an MCP client; the commands for adding the server go into README.

## M14. Engineering workflow: done on 2026-12-20

`docs/AGENT-WORKFLOW.md` is finished: roles, rules, what happened, the review's findings, and how to reproduce any number. Done in the documentation pass after the review, which also made the changes the review called for (LOG, "2026-12-20: Documentation after the review (PLAN M11, M14)").

## The owner's to-dos

1. **Claude API sign-in and budget** (before M5). Done on 2026-12-15.
   - Sign in from your own terminal with `ant auth login` (a Claude Console account), or set `ANTHROPIC_API_KEY` in the shell. Nothing here reads either. Done on 2026-12-15: you signed in with `ant auth login`, and no API key is used.
   - Approve the API budget. The planning estimate is $25 to $73, about $58 with 2,500 output tokens an answer and 3,000 a grade, and about $86 in the worst case with both main runs repeated and 4,000 output tokens a grade (SPEC 15). The cap is $100, kept by the spend ledger. If the worst case measured at M5 exceeds $100, runs are dropped before the freeze in the order SPEC 15 gives. Done on 2026-12-15: you approved the Claude budget under the $100 cap, as planned. At the tokens that M5 measured, the worst case is $8.92, so no run is dropped (SPEC 15).
2. **`.env` for the EDGAR demo** (before M13). Copy `.env.example` to `.env` and fill `SEC_USER_AGENT` with your name and a contact e-mail address, as the SEC asks. `.env` is git-ignored and is read only through `uv run --env-file .env`.
3. **Start Docker Desktop** (before M3). It is not started for you. Done on 2026-12-15: Docker Desktop is running.
4. **Blind labels** (after M9). Fill the `label` column (correct, incorrect or declined) of the 60 rows in `private/blind/packet.csv` without opening `private/blind/key.json`, then say so. If this is not done, README says the grader was checked against the numeric checker only (SPEC 11.3).
5. **Display name** (before M12): the title the website shows for this project (`title` in `site-export/project.json`).
6. **Publishing decision** (before anything leaves the Mac). Done on 2026-12-22.
   - whether the repository becomes public;
   - whether answer texts and the passage quotations of the three traces are published;
   - the license of the code.

   FinanceBench is CC BY-NC 4.0, and the PDFs state no license (DATA, NOTICE). You confirmed on 2026-12-15 that your website is non-commercial, so publishing there is non-commercial use (SPEC 18).

   What the committed files hold, for this decision (NOTICE; DATA, "FinanceBench questions"; LOG, "2026-12-20: Review (PLAN M11)"): the answer files under `results/answers/` hold the engines' answers to every test question, a row for each of the 150 in each of the eight runs (one row of `single/nemotron-on` has no answer), and to the 30 development questions; the grader's reasons in `results/grades/grader.jsonl` and `grader-repeat.jsonl` quote the questions and the reference answers; `results/retrieval/single.jsonl` and `shared.jsonl` hold each question's document name and evidence page numbers. Counted on 2026-12-20 over the 49 tracked files under `results/`: no question whole; 6-word runs of question wording in 251 question-and-file pairs across 10 files, of 76 questions; 6-word runs of reference answers in 77 pairs across 9 files, of 27 questions; whole reference answers of 8 or more characters in 29 pairs across 11 files, of 9 questions. The passage texts are not committed (SPEC 16), and the prompts, which hold the questions' text, are in the git-ignored `data/runs/` only.

   Done on 2026-12-22: the repository becomes public (github.com/ChavahScript/filings-rag-mcp); the committed answers, grades and retrieval files stay as they are, under NOTICE; the passage quotations of the three traces may be published on the website with NOTICE's attribution (M12 still waits for to-do 5); the code is under the MIT license (LICENSE, pyproject.toml). The history is not rewritten: before 55b7e4f it holds two bare numeric reference answers, which NOTICE's terms cover.

7. **The verdict rule** (SPEC 13). Done on 2026-12-15: you approved the verdict rule as written, the "inferior" rule included.

Outside this repository, the GPU host was started for M5 (at most 45 minutes each time: the first GPU session and the scripts check, both done; Nemotron did not run again) and for M8 (at most 1 hour 30 minutes, SPEC 15; done on 2026-12-18, the session ending 44 minutes 53 seconds before the hard stop), and stopped after each. A third session of at most 1 hour was needed only if `nemotron-off` failed in a way the M8 session could not repeat (SPEC 13); it did not fail, so there was none. Every session starts with step 0 of M5.

## Not done

These are cuts and limits, decided before any run:

- **Open sample only.** FinanceBench's open sample of 150 questions; the full set is not public.
- **One search per question.** No reranker, no query rewriting, no multi-step search (SPEC 0).
- **Opus is only the grader.** Claude Opus 5.5 is not an answering engine, because it would grade itself.
- **Engines run live.** Their latency is measured, so they do not use the Batch API; its price for them is computed, not run. Only the grader runs through it.
- **Latency from two places.** It is measured from the Mac (Claude) and on the GPU host (Nemotron), not from one network location (SPEC 0).
- **Few repeats.** One run per configuration, except Haiku; the Nemotron repeat is optional. A failed main run is repeated once (SPEC 13).
- **No Haiku run without thinking.** It would match Nemotron's reasoning-off run more closely, and is left out to stay within the budget (SPEC 0).
- **No OCR.** 79 pages that look like images have no text (DATA). None of them is a gold page.
- **The grader check.** Until the blind labels exist, the check of the grader rests on the numeric checker alone, which covers the 52 single-number questions.
