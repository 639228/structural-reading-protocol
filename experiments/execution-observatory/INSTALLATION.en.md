# Acquire and verify the 0.4.0 candidate

[日本語](INSTALLATION.md) · [Version guide](publication/0.4.0/GUIDE_en.md)

For candidate inspection, use the supplied five provisional assets. After publication, download the five assets from the dedicated release into one directory. [Execution Observatory MVP 0.4.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.4.0)

The fixed source ZIP is the primary reproduction archive. GitHub’s automatically generated Source code download is a separate acquisition route.

- execution-observatory-v0.4.0-source.zip
- structural-reading-protocol-v8.3.20.txt
- FILES.json
- ASSET-LICENSES.txt
- SHA256SUMS.txt

Verify the provenance of SHA256SUMS against the independent distribution record. Run this Python from the download directory. After verification, extract the ZIP into a new short path. Keep the protocol outside the extracted tree.

~~~python
from pathlib import Path, PurePosixPath, PureWindowsPath
import hashlib, json, zipfile

def sha(data):
    return hashlib.sha256(data).hexdigest()

source = "execution-observatory-v0.4.0-source.zip"
norm = "structural-reading-protocol-v8.3.20.txt"
wanted = {source, norm, "FILES.json", "ASSET-LICENSES.txt"}
rows = [s.split("  ", 1) for s in Path("SHA256SUMS.txt").read_text("utf8").splitlines()]
if len(rows) != 4 or {name for _, name in rows} != wanted:
    raise ValueError("asset set")
for expected, name in rows:
    if sha(Path(name).read_bytes()) != expected:
        raise ValueError(name)
raw = Path(norm).read_bytes()
if len(raw) != 234925 or sha(raw) != "b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07":
    raise ValueError(norm)
files = json.loads(Path("FILES.json").read_bytes())["files"]
with zipfile.ZipFile(source) as archive:
    names = archive.namelist()
    if (len(files) != 196 or len(names) != len(files) or set(names) != set(files)
            or len({s.casefold() for s in names}) != len(names) or archive.testzip()):
        raise ValueError("ZIP membership or CRC")
    for item in archive.infolist():
        name = item.filename
        if (PureWindowsPath(name).drive or PurePosixPath(name).is_absolute()
                or chr(92) in name or any(p in ("", ".", "..") for p in name.split("/"))):
            raise ValueError(name)
        data = archive.read(item)
        row = files[name]
        header = b"blob " + str(len(data)).encode("ascii") + bytes([0])
        if (len(data) != row["bytes"] or sha(data) != row["sha256"]
                or hashlib.sha1(header + data).hexdigest() != row["git_blob"]
                or format(item.external_attr >> 16, "o") != row["mode"]):
            raise ValueError(name)
print(len(files), "files verified")
~~~

For a clone after tag publication, suppress newline conversion before the first checkout.

~~~powershell
git clone --config core.autocrlf=false https://github.com/639228/structural-reading-protocol.git
git -C structural-reading-protocol switch --detach execution-observatory-v0.4.0
git -C structural-reading-protocol rev-parse HEAD "HEAD^{tree}"
~~~

Check external attributes and filters, compare the commit and tree with the release record, and compare working file sizes and hashes with FILES.json. Existing .gitattributes rules do not individually protect every added path. Windows newline conversion can break both the raw hashes in FILES.json and the code fingerprints pinned by the Unit 7 and 8 models. Byte identity under arbitrary clone settings is outside the guarantee.

Run from the extracted MVP using the standard library. Unit 1 uses the bundled v8.3.18 and Index. Supply the separate protocol to the other public groups. Historical smoke examples and version-specific instructions remain available. [0.3.0 INSTALLATION.en.md](https://github.com/639228/structural-reading-protocol/blob/execution-observatory-v0.3.0/experiments/execution-observatory/INSTALLATION.en.md) · [0.3.0](publication/0.3.0/GUIDE_en.md) · [0.4.0 LICENSES](publication/0.4.0/LICENSES.md)
