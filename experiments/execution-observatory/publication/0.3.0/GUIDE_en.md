# Per-unit reproduction and auditing

[日本語](GUIDE_ja.md) · [Acquisition and byte checks](../../INSTALLATION.en.md) · [Accepted observations and limits](EVIDENCE.md) · [Licenses](LICENSES.md)

Verify the fixed ZIP and separate protocol against the manifests. Work in the extracted experiments/execution-observatory. For a clone use `git clone --config core.autocrlf=false REPOSITORY_URL` from the first checkout, select the published tag and verify against FILES.json. Consult the eventual release record for the version DOI, commit, tree and asset hashes. The tests use the standard library and bundled artificial inputs. No API credentials or package installation are needed. The package declaration specifies Python >=3.11. Accepted environments are listed below.

|Series|Public cases|Finite contract and environment|
|---|---:|---|
|unit1|278|236 normative, 23 input contract, 19 wiring. Uses v8.3.18 and the Index to record necessity, execution and R8 grounding separately. Windows 3.12.14 in 0.2.0 preparation|
|unit2|23|LOCAL_RECORD_1. Scoped acquisition, updated predictions, STOP and remaining work. Windows 3.12.14 and an independent Linux 3.13.5 record|
|unit3-full, unit3-repair|19 + 5|R8_FULL_RECORD_1. Direct or post-probe start and history reuse checked against the ledger and decision-time receipts. Windows 3.12.14 public preparation. K01/K02 require a separate driver and are excluded|
|unit4|68|R9_LOCAL_SEQUENCE_1. Current configuration, attention continuity or interruption, future candidates and selective dispatch from an R8 terminal. Windows CPython 3.12.16. The C3b_present exclusive-handle control is Windows-specific|
|unit5, unit5-regression|82 + 9|Q16_FINITE_1. For universal, absence and uniqueness claims, distinguish scope, availability, actual supply and inspected lines. Windows CPython 3.12.16 and Linux CPython 3.13.5. One frozen-A case is excluded from the ten historical regressions|
|unit6|191|R13_LOCAL_1. One scene up to 16 lines, 4 KiB and two targets. Each judgment covers one target, open relation and instant. Original model on Windows CPython 3.12.14. 104 existing, 52 and 25 added controls, ten selected regressions|

The total of 675 counts executions across groups and includes repeated regression IDs. The eleven Unit 4 regressions form an additional series. The excluded Unit 5 case is `tests_unit1.test_unit1.IndependentAudit.test_audit_independent_of_shared_semantic_functions`. The K driver, 27 frozen-A files, internal runs and independent review archives are outside the distribution. Excluded cases contribute neither a pass nor a skip.

## Run a series

Each line is a separate entry point. Replace python with the chosen interpreter, OUT with an **absolute path outside the source tree**, and NORM with the actual external protocol path. Quote paths containing spaces. Each output directory must be new. Select the series needed.

~~~text
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit1 --output OUT/u1
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit2 --norm NORM --output OUT/u2
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-full --norm NORM --output OUT/u3-full
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-repair --norm NORM --output OUT/u3-repair
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4 --norm NORM --output OUT/u4
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5 --norm NORM --output OUT/u5
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5-regression --norm NORM --output OUT/u5-reg
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit6 --norm NORM --output OUT/u6
~~~

Run the separately counted Unit 4 regressions with:

~~~text
python -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4-regression --norm NORM --output OUT/u4-reg
~~~

The helper loads the public IDs from UNIT1_5_IDS in order. It assigns separate OBS_UNIT1_OUTPUT through OBS_UNIT5_OUTPUT paths under the current output and sets OBS_UNIT2_NORM to the external protocol (unnecessary for unit1). Unit 4 tests generate receipts and earlier R8 evidence. Applicable Unit 5 cases generate R8/R9 terminals. Use fresh outputs. Each result.json records actual starts, finishes and outcomes against the expected sequence. Skips, failures, errors and unexecuted IDs preclude a complete reproduction.

Unit 6 uses the 191 IDs in FINAL_ORDER. Its first 166 rows match REGRESSION_ORDER. The helper checks the protocol size and SHA256, raw hashes of the 15 accepted files including the model and fixed cases, and the order manifests. R13_TEST_OUTPUT, R13_REPAIR_SEEDS and R13_R1_SEEDS use the same new runs directory. For case 29 test_beat_wait/run and case 54 test_history_end/t2 it checks absence before the producer, producer success, the resulting file fingerprint and its identity at each dependent test. A differing R13_REPAIR_CASES override is rejected. The helper does not regenerate the model on another interpreter.

## Individual product inputs and saved results

Inputs generated by the bundled tests provide examples. Replace uppercase arguments with actual material, trusted locations, independently retained expected hashes and fresh outputs. Unit 1 smoke and evaluate examples are in the installation guide.

~~~text
python -B -m obs.material_probe --request REQUEST --catalog CATALOG --catalog-sha CATALOG_SHA --norm NORM --out NEW_RUN
python -B -m obs.full_start init-history NEW_LEDGER
python -B -m obs.full_start run --case CASE --expected CASE_SHA --norm NORM --history LEDGER --out NEW_RUN
python -B -m obs.r9_start run --case CASE --expected CASE_SHA --material MATERIAL --norm NORM --authority MANAGER --branch main --seq 0 --out NEW_OUT
python -B -m obs.r9_start audit --authority MANAGER --branch main --seq 0 --out SAVED_OUT
python -B -m obs.q16_start read MANAGER ADMISSION_SHA AUTHORITY NEW_OUT
python -B -m obs.q16_start evaluate MANAGER ADMISSION_SHA AUTHORITY NEW_OUT
python -B -m obs.q16_start audit MANAGER ADMISSION_SHA AUTHORITY SAVED_OUT
python -B -m obs.r13_start SOURCE NEW_RUN
python -B -X utf8 -m obs.r13_audit SAVED_RUN NEW_REPORT.json
~~~

For Unit 2 use `obs.material_audit.audit(run_dir, catalog_sha)` on saved evidence. For Unit 3 retain material.txt beside CASE and preserve the trusted ledger and receipts. Add `--prior PRIOR_RUN` for transitions. Audit with `obs.full_audit.verify_saved(run_dir, case, case_sha, prior_dir, norm, history_dir=ledger)` using Path arguments and None for a direct run's prior_dir. A relocated run may need origin.

Unit 4 requires the original authority, branch, sequence and saved output. Unit 5 requires the manager, admission hash, custody directory and saved output. Evaluation also requires a pinned draft. Unit 6 accepts `--prior PRIOR_RUN` for a prior relation. Saved audits require the corresponding inputs, seals and model. Write the new report outside the saved run. Selective links among cause, prediction and required processing are bounded by their individual contracts.

## Historical scope

[Historical strict verification](../../STRICT_INSTALLATION.md) requires the fixed 133-path 0.1.0 table, designated parent and independently supplied materials. The 168-file development baseline and this candidate fall outside that authorized revision. The historical 499 cases remain separate. Consult the versioned [0.1.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.1.0) and [0.2.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.2.0) records.
