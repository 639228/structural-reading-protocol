# Reproduce the public series

[日本語](GUIDE_ja.md) · [Acquisition](../../INSTALLATION.en.md) · [EVIDENCE](EVIDENCE.md) · [LICENSES](LICENSES.md) · [Unit 7/8 IDs](replay/ACCEPTED_IDS.json)

The table identifies reproduction targets and their accepted Windows environments. Counts measured on 0.4.0 will be determined during later validation.

|Series | Windows CPython | ID count |
|---|---|---:|
| unit1 | 3.12.14 | 278 |
| unit2 | 3.12.14 | 23 |
| unit3-full | 3.12.14 | 19 |
| unit3-repair | 3.12.14 | 5 |
| unit4 | 3.12.16 | 68 |
| unit5 | 3.12.16 | 82 |
| unit5-regression | 3.12.16 | 9 |
| unit6 | 3.12.14 | 191 |
| unit4-regression | 3.12.16 | 11 |
| Unit 7 | x64 3.14.2 | 95 |
| Unit 8 B | x64 3.14.2 | 69 |

The eleven unit4-regression cases are separate from the main 675. K01/K02 and the frozen-A-dependent Unit 5 regression are excluded. Unit 6 runs the 191 FINAL_ORDER entries in order. The first 166 match REGRESSION_ORDER. Later cases consume the seeds produced by cases 29 and 54 within the same trial.

## Interpreters and paths

At the PowerShell prompts, enter the paths as plain text, including any spaces. Prepare a new empty output parent outside the checkout. Each child output must be absent. Use the actual separate protocol asset for NORM. Select each python.exe by its absolute path.

~~~powershell
$mvp = (Resolve-Path -LiteralPath (Read-Host "Absolute path to experiments/execution-observatory")).Path
$norm = (Resolve-Path -LiteralPath (Read-Host "Absolute path to the separate v8.3.20 file")).Path
$out = (Resolve-Path -LiteralPath (Read-Host "Absolute path to an empty output parent outside the checkout")).Path
$py14 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows 3.12.14 python.exe")).Path
$py16 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows 3.12.16 python.exe")).Path
$py314 = (Resolve-Path -LiteralPath (Read-Host "Absolute path to Windows x64 3.14.2 python.exe")).Path
Set-Location -LiteralPath $mvp
~~~

The 3.14.2 executable must be a 64-bit Windows AMD64 build matching the fixed models. Read back its path, build, machine and raw SHA before running.

~~~powershell
& $py314 -I -B -S -c "import platform,sys; print(sys.executable,sys.version,platform.machine(),sys.implementation.cache_tag)"
Get-FileHash -LiteralPath $py314 -Algorithm SHA256
~~~

The executable SHA-256 is `fda7026477256845afab371e354c4d512896665f1761939cb5887d0a9dec257a`. Use FILES.json to verify the bytes of obs/r4_model.json, obs/inquiry_model.json and their code. At runtime R4 checks the cache tag, executable, five source files and comparison code. Inquiry checks the executable, two source files and five function code identities. Version number alone is insufficient.

## Run each required series separately

~~~powershell
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit1 --output (Join-Path $out "unit1")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit2 --norm "$norm" --output (Join-Path $out "unit2")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-full --norm "$norm" --output (Join-Path $out "unit3-full")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit3-repair --norm "$norm" --output (Join-Path $out "unit3-repair")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4 --norm "$norm" --output (Join-Path $out "unit4")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5 --norm "$norm" --output (Join-Path $out "unit5")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit5-regression --norm "$norm" --output (Join-Path $out "unit5-regression")
& $py14 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit6 --norm "$norm" --output (Join-Path $out "unit6")
& $py16 -I -B -X utf8 publication/0.3.0/replay/REPLAY_TESTS.py unit4-regression --norm "$norm" --output (Join-Path $out "unit4-regression")
& $py314 -B -X utf8 -m tests_unit7.test_r4 (Join-Path $out "unit7") "$norm"
& $py314 -B -X utf8 -m tests_unit8.test_inquiry (Join-Path $out "unit8") "$norm"
~~~

Check each exit status and result before proceeding. On failure, retain the output and stop. Units 1–6 use the original 0.3.0 helper in place. Its result.json has a constant source_release of "0.3.0" identifying the helper’s provenance. Record the actual 0.4.0 candidate tree, entry-point digest, product load location and results together in a separate verification record. Preserve the helper and its JSON output.

For Unit 7, compare the checks in results.json with the 95 ordered IDs. For Unit 8, compare the 69 TEST_RESULTS.json cases (55 normal, 12 intentional violations, two evidence gaps) separately from the 66 findings in AUDIT_RESULTS.json. A correctly detected fault requires the expected violation finding. Missing, skipped, extra or unexecuted cases do not count as successes. The additional 178 of the developer-side 247 are outside public supply.

[Historical product, saved-audit and seed procedures](../0.3.0/GUIDE_en.md)
