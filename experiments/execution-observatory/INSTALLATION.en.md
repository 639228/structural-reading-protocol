# Offline source installation plan

Work in the MVP directory. Select a short checkout path and an explicit Python interpreter or one available on PATH. The project declares Python 3.11 or later. No API credentials or private materials are required for the mock workflow. Replace OUT with a fresh output area outside the checkout and ASSESSMENT with a new directory outside the input run. Before U01, set OBS_UNIT1_OUTPUT to a dedicated fresh output location.

```text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
```

An existing directory with the same name as the requested run takes precedence over lookup by ID. Use the explicit run directory when needed. Preserve the runtime directory in the source layout. Full Linux and macOS strict verification, wheel installation and a minimum Git version remain unverified.
