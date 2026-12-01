# Offline source installation plan

Work in the MVP directory. Select a short checkout path and an explicit Python interpreter or one available on PATH. The project declares Python 3.11 or later. No API credentials or private materials are required for the mock workflow. Replace OUT with a fresh output area outside the checkout and ASSESSMENT with a new directory outside the input run. Before U01, set OBS_UNIT1_OUTPUT to a dedicated fresh output location.

```text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
```

An existing directory with the same name as the requested run takes precedence over lookup by ID. Use the explicit run directory when needed. Preserve the runtime directory in the source layout. Full Linux and macOS strict verification, wheel installation and a minimum Git version remain unverified.

## Run Units 2 and 3 from source

Extract the entire ZIP into a fresh directory and work in experiments/execution-observatory. The source declares Python 3.11+ with no third-party runtime dependencies. An unpacked archive may record UNKNOWN for Unit 1 Git provenance. The minimum interpreter and wheel installation require separate verification.

Place the external v8.3.20 protocol outside the extraction directory. Check 234,925 bytes and SHA256 `b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07`. Separate distribution requires owner approval and a published source. Use the real filename and preserve the content bytes. The bundled runtime Trigger Index v0.1 must hash to `78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146`.

Replace PATH-TO-PROTOCOL below and compare the digest before running the offline tests. T03, F01 and F02 build examples for a limited probe, a direct full start and a transition respectively.

```powershell
$env:OBS_UNIT2_NORM = (Resolve-Path -LiteralPath 'PATH-TO-PROTOCOL').Path
(Get-FileHash -Algorithm SHA256 -LiteralPath $env:OBS_UNIT2_NORM).Hash
python -B -m unittest -v tests_unit2.test_material_probe.MaterialTests
python -B -m unittest -v tests_unit3.test_full_start.FullTests tests_unit3.test_audit_repair.RepairTests
$env:OBS_UNIT1_OUTPUT = (Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString()))
python -B -m unittest -v tests_unit1.test_unit1.Normative tests_unit1.test_unit1.Contracts tests_unit1.test_unit1.Wiring
```

Replace the placeholders below with real input files, independently retained expected hashes and fresh outputs. The tests use OBS_UNIT2_NORM. Both product commands require --norm explicitly. Omitting the argument exits with code 2. A missing file or wrong digest stops admission; a valid Unit 3 admission stop audits as UNCONFIRMED.

```text
python -B -m obs.material_probe --request REQUEST --catalog CATALOG --catalog-sha CATALOG_SHA --norm NORM --out NEW_RUN
python -B -m obs.full_start init-history NEW_LEDGER
python -B -m obs.full_start run --case CASE --expected CASE_SHA --norm NORM --history LEDGER --out NEW_RUN
```

Unit 2 uses LOCAL_RECORD_1 for dated choice and reception records with scoped input windows. Unit 3 uses R8_FULL_RECORD_1 for custody and original presentation, or exclusive choice and a time-limited waiver. Keep material.txt beside CASE. For a transition add --prior PRIOR_RUN with independently retained prior evidence. A handoff suggests work and requires a fresh decision.

Use `obs.material_audit.audit(run_dir, catalog_sha)` for Unit 2. For Unit 3 call `obs.full_audit.verify_saved(run_dir, case_path, case_sha, prior_dir, norm_path, history_dir=ledger)` with pathlib.Path arguments and None for a direct run's prior_dir. A relocated copy may need origin identifying its original run. Retain the trusted ledger, decision-time receipts and original inputs outside the checkout and release ZIP. Missing custody evidence leaves history reuse unconfirmed. Operational anchor transfer remains unverified.
