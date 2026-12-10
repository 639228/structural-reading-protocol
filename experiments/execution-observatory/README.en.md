# Execution Observatory MVP 0.4.0 release candidate

[日本語](README.md) · [Installation and byte checks](INSTALLATION.en.md) · [Per-unit reproduction](publication/0.4.0/GUIDE_en.md) · [Evidence and limits](publication/0.4.0/EVIDENCE.md) · [Licenses and attribution](publication/0.4.0/LICENSES.md)

The MVP records the material available at decision time, operations started, stops and audit results offline. Units 1–6 cover necessity and grounding, limited material supply and observation, R8 causal constraints, R9 prediction, evidence for quantified claims and R13 unfinished structure.

Unit 7 determines whether a return is needed and chooses a candidate check, a direct start, or a stop. It returns to the required portion of the historical text and distinguishes historical support, knowledge at the time and present knowledge. An independent audit identifies substitution, excess retrieval and excess inspection.

Unit 8 forms a local question from the difference between the current explanation and confirmed facts (ROW 10), updates an existing question (ROW 11), and chooses a next step using the distinctions that remain (ROW 12). A known fact missing from the old question can trigger a handoff that preserves its PRE source. A separate decision occasion reassesses the need to revise. Local conflicts can remain open while explicit shared fields establish actual dependencies. The accepted scope includes a limited live connection to R4 and an independent audit.

Evidence covers the accepted finite contracts in the fixed environments. General natural-language understanding, unrestricted knowledge synchronization, general contradiction reasoning, autonomous inquiry over arbitrary novels, live LLM integration and full protocol 0-13 coverage remain unverified. There is no new measurement of gains in general intelligence.

The upstream v8.3.18 runtime, Trigger Index v0.1, stable distribution v1.0.5, separate v8.3.20 execution protocol and Python package declaration 0.1.0 retain their respective versions.

[0.3.0](publication/0.3.0/GUIDE_en.md) · [0.2.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.2.0) · [0.1.0 strict](STRICT_INSTALLATION.md) · [Research](RESEARCH.md) · [History](IMPLEMENTATION_HISTORY.md)

## Execution Observatory MVP 0.5.0 integration candidate

The package version is 0.1.0, the root distribution series is 1.0.5, and Unit 8 defaults to v8.3.20. The repository's `runtime/` directory holds protocols v8.3.18, v8.3.20 and v8.3.21 alongside the legacy Trigger v0.1. The `runtime/row11-v8.3.21/` directory supplies Trigger Index v0.2, Coverage Map v0.9, Artifact Retrieval Index v1.10 and Materialization Source Manifest v0.9.

In PowerShell, start in this README's directory. Set `$py` to the absolute path of the accepted CPython 3.14.2 executable, `$out` to a new directory outside the repository, and `$case21` and `$case20` to absolute paths of case JSON files for the respective versions.

~~~powershell
$runtime = (Resolve-Path '../../runtime').Path
$norm21 = Join-Path $runtime '構造的読解プロトコル v8.3.21.txt'
$norm20 = Join-Path $runtime '構造的読解プロトコル v8.3.20.txt'
$specs = Join-Path $runtime 'row11-v8.3.21'
& $py -B -X utf8 -m obs.inquiry_start $out
foreach ($entry in 'full','row11','field3') {
    & $py -B -X utf8 -m obs.inquiry_start $out --case $case21 --name $entry --norm $norm21 --version v8.3.21 --candidates $specs --entrance $entry
}
& $py -B -X utf8 -m obs.inquiry_start $out --case $case20 --name explicit20 --norm $norm20 --version v8.3.20
& $py -B -X utf8 -m obs.inquiry_start $out --case $case20 --name default20 --norm $norm20
~~~
