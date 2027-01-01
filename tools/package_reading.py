"""Rebuild EO Reading 0.2.0 from a clean checkout. CPython 3.12, stdlib."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "eo-reading" / "source"
BASE = "a0aaf5a63498025f4c84932f53a994661118a88f34cdb5075d7e0fccd769e6e9"
PINS = {
    "skill": "60c668f1d81116cf76b008ff71bb4c834d774cdd80a5c8a340046421747b1a26",
    "plugin": "be452e4230f92c7142a242ec133b99c6aebe3b1b20b09927d4b86a20cb86a749",
}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def inputs():
    kit = ROOT / "kit"
    manifest = (kit / "manifest.json").read_bytes()
    if digest(manifest) != BASE:
        raise ValueError("Expected the 1.0.1 manifest")
    payload = {"scripts/eo/manifest.json": manifest}
    for name, expected in json.loads(manifest).items():
        raw = (kit / name).read_bytes()
        if digest(raw) != expected:
            raise ValueError(name)
        payload["scripts/eo/" + name] = raw
    for name, target in (
        ("SKILL.md.in", "SKILL.md"),
        ("relay.py", "scripts/relay.py"),
        ("relay_ja.md.in", "references/relay_ja.md"),
    ):
        payload[target] = (SOURCE / name).read_bytes()
    return payload


def build(directory):
    payload = inputs()
    directory.mkdir(parents=True, exist_ok=False)
    for kind, pin in PINS.items():
        prefix = ("skills/" if kind == "plugin" else "") + "execution-observatory/"
        items = {prefix + name: data for name, data in payload.items()}
        if kind == "plugin":
            items[".codex-plugin/plugin.json"] = (SOURCE / "plugin.json").read_bytes()
        path = directory / f"eo-reading-{kind}-0.2.0.zip"
        with zipfile.ZipFile(path, "x") as out:
            for name, data in sorted(items.items()):
                info = zipfile.ZipInfo(name, (2027, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(path) as archive:
            if archive.namelist() != sorted(items) or any(
                archive.read(n) != raw for n, raw in items.items()
            ):
                raise ValueError("Archive contents differ")
        observed = digest(path.read_bytes())
        print(observed, path.name, len(items))
        if observed != pin:
            raise ValueError("ZIP bytes differ. Check the source files and zlib version.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Pass a new directory for the two ZIP files.")
    build(Path(sys.argv[1]))
