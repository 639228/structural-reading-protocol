# Source installation for the 0.3.0 candidate

[日本語](INSTALLATION.md) · [Per-unit guide](publication/0.3.0/GUIDE_en.md)

After publication, obtain the fixed source ZIP, separate protocol, FILES.json, ASSET-LICENSES.txt and SHA256SUMS.txt from the [dedicated release](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.3.0). Keep the five files together. For candidate review, use the supplied five candidate assets. The release record will bind the final tag target, tree, asset digests and version DOI. GitHub's automatic Source code download is a separate archive.

Run the following Python in the downloads directory. Establish the provenance of the checksum list independently from the release record first. After verification, extract the ZIP into a fresh, short path. Keep the protocol outside the extracted tree.

~~~python
from pathlib import Path
import hashlib, json, zipfile

root = Path(".")
source = "execution-observatory-v0.3.0-source.zip"
norm = "structural-reading-protocol-v8.3.20.txt"
wanted = {source, norm, "FILES.json", "ASSET-LICENSES.txt"}
rows = [line.split("  ", 1) for line in (root / "SHA256SUMS.txt").read_text("utf8").splitlines()]
def sha(data):
    return hashlib.sha256(data).hexdigest()
if len(rows) != len(wanted) or {name for _, name in rows} != wanted:
    raise ValueError("asset set")
for expected, name in rows:
    if sha((root / name).read_bytes()) != expected:
        raise ValueError(name)
files = json.loads((root / "FILES.json").read_bytes())["files"]
with zipfile.ZipFile(root / source) as archive:
    names = archive.namelist()
    if len(names) != len(files) or set(names) != set(files) or archive.testzip():
        raise ValueError("ZIP membership or CRC")
    for name, row in files.items():
        data = archive.read(name)
        if len(data) != row["bytes"] or sha(data) != row["sha256"]:
            raise ValueError(name)
print(len(files), "files verified")
~~~

For a clone, once the tag is public, run:

~~~text
git clone --config core.autocrlf=false https://github.com/639228/structural-reading-protocol.git
git -C structural-reading-protocol switch --detach execution-observatory-v0.3.0
git -C structural-reading-protocol rev-parse HEAD "HEAD^{tree}"
~~~

This suppresses automatic newline conversion at the first checkout. External attributes and filters can affect working bytes. Compare the printed commit and tree with the release record and compare working sizes and SHA256 values with FILES.json. The nine earlier additions and the 26 new files have no individual newline rule. Preserve the original model and protocol bytes.

Work in the extracted `experiments/execution-observatory`. Run from source using the standard library. Unit 1 uses the bundled runtime. The external v8.3.20 protocol for the other public test series is 234,925 bytes with SHA256 `b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07`. The [0.2.0 protocol asset](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v0.2.0/structural-reading-protocol-v8.3.20.txt) has the same digest. Choose a new output directory outside the source tree for each series.

For the existing lightweight workflow, use a dedicated OUT and a new ASSESSMENT outside the input run. Set OBS_UNIT1_OUTPUT to a fresh, dedicated path before U01.

~~~text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
~~~

A same-named directory takes precedence over a run ID. Use an explicit run path when necessary. ZIP-based Git provenance may read UNKNOWN. See the [version guide](publication/0.3.0/GUIDE_en.md) for interpreters, test order and audit arguments, and the [license guide](publication/0.3.0/LICENSES.md) for attribution.
