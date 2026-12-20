"""Read-only, byte-preserving extraction. Never normalize a hash into a PASS."""
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
from .edition import SPEC as EXPECTED, VERSION, NAMES, ARI

LEGACY = {
    "protocol": ("構造的読解プロトコル v8.3.18.txt",
                 "ea0f05e0b0a87868e92c35a2f4ce38b456fb9980b304c48cf72331a388b618cd"),
    "trigger": ("Trigger_Index_candidate_v0.1.txt",
                "78f37f241d092c93490301d73396c102f0c248df3f9c48d88302db1e99147146"),
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args):
    try:
        return subprocess.check_output(["git", "-C", str(root), *args], stderr=subprocess.DEVNULL)
    except (OSError, subprocess.CalledProcessError):
        return b""



NORM_HASHES = {
    "v8.3.18": LEGACY["protocol"][1],
    "v8.3.20": "b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07",
    "v8.3.22": "39e64fd30cd73b71af8a6f2bb203ffcc602377e6ded634b28959e1f281e35444",
    "v8.3.21": "743a88d2d0611027ee51b0250d73a6d54607ffe4d3482360447ffcd654f55a44",
}
RULE_HASH = "c33da28539b5b196232c16221a9ebea652c47b80e305cfbe3c68af7fd4da69a9"
RULE_RANGE = (3306, 3327, 101002, 102310)


def rule_section(raw, path, version, coordinates=RULE_RANGE):
    if version != "v8.3.22" or sha(raw) != NORM_HASHES[version]:
        raise ValueError("norm-version-or-digest")
    first, stop, lo, hi = coordinates
    lines = raw.splitlines(True)
    body = raw[lo:hi]
    if (tuple(coordinates) != RULE_RANGE or body != b"".join(lines[first-1:stop-1])
            or sha(body) != RULE_HASH or body.splitlines()[0].decode() != "0-19　関係的成立と射程"):
        raise ValueError("rule-range")
    return dict(section="0-19", source_key="protocol", path=str(path), version=version,
                source_sha256=sha(raw), sha256=sha(body), line_start=first, line_end=stop-1,
                byte_start=lo, byte_end=hi, text=body.decode("utf-8"))


class SourceLoader:
    def __init__(self, root=ROOT, expected=None):
        self.root = Path(root)
        self.expected = EXPECTED if expected is None else expected
        self.commit = git(self.root, "rev-parse", "HEAD").decode().strip() or "UNKNOWN"
        self.data = {}
        self.inventory = {}
        for key, (name, expected_hash) in self.expected.items():
            paths = sorted(p for p in self.root.rglob(name) if ".git" not in p.parts
                           and "experiments" not in p.relative_to(self.root).parts)
            entry = {"expected_sha256": expected_hash, "git_commit": self.commit,
                     "candidates": [str(p.resolve()) for p in paths]}
            if len(paths) != 1:
                entry.update(status="MISSING" if not paths else "AMBIGUOUS", path=None,
                             actual_sha256=None)
            else:
                path = paths[0]
                raw = path.read_bytes()
                self.data[key] = raw
                actual = sha(raw)
                blob = git(self.root, "show", f"HEAD:{path.relative_to(self.root).as_posix()}")
                entry.update(path=str(path.resolve()), actual_sha256=actual,
                             status=("EXPECTED_MISSING" if not expected_hash else
                                     "MATCH" if actual == expected_hash else "MISMATCH"),
                             git_blob_sha256=sha(blob) if blob else None,
                             crlf_count=raw.count(b"\r\n"), size_bytes=len(raw))
            self.inventory[key] = entry

    @property
    def verified(self):
        return set(self.inventory) == {"protocol", "trigger"} and all(
            x["status"] == "MATCH" for x in self.inventory.values())

    def unchanged(self):
        try:
            return all(e.get("path") and sha(Path(e["path"]).read_bytes()) == e["actual_sha256"]
                       for e in self.inventory.values())
        except OSError:
            return False

    def extract(self, section, *, version=None):
        key = "trigger" if section.startswith("Row") else "protocol"
        raw = self.data[key]
        if key == "protocol":
            digest = sha(raw)
            if version is not None and NORM_HASHES.get(version) != digest:
                raise ValueError("norm-version-or-digest")
            if section == "0-19":
                if digest in (NORM_HASHES["v8.3.18"], NORM_HASHES["v8.3.20"]):
                    raise ValueError("Source section missing: 0-19")
                entry = self.inventory[key]
                if entry.get("expected_sha256") != NORM_HASHES["v8.3.22"] and version is None:
                    raise ValueError("explicit v8.3.22 source required")
                return rule_section(raw, entry["path"], "v8.3.22")
        # The heading regex cannot distinguish sibling chapters such as R15-B and R15-C.
        # 0-19 above deliberately supplies only the common rule, not its trailing separator.
        if key=="protocol" and digest==NORM_HASHES[VERSION]:
            import json
            table=(ROOT/"runtime"/("row11-"+VERSION)/ARI).read_bytes()
            if sha(table)!=NAMES[ARI]:raise ValueError("edition-index")
            idx=json.loads(table)
            if idx["protocol"]!=digest or section not in idx["rules"]:
                raise ValueError(f"Source section missing: {section}")
            r=idx["rules"][section]
            first,stop=r["lines"]
            lo,hi=r["bytes"]
            body=raw[lo:hi]
            if sha(body)!=r["sha256"] or body!=b"".join(raw.splitlines(True)[first-1:stop-1]):
                raise ValueError("edition-section")
            return dict(section=section,source_key=key,path=self.inventory[key]["path"],
                        source_sha256=digest,sha256=r["sha256"],line_start=first,line_end=stop-1,
                        byte_start=lo,byte_end=hi,text=body.decode())
        lines = raw.splitlines(keepends=True)
        if key == "trigger":
            marker = f"===== ROW {int(section[3:]):02d} |".encode()
            starts = [i for i, line in enumerate(lines) if line.startswith(marker)]
            boundary = lambda b: b.startswith(b"===== ROW ")
        else:
            marker = (section + "　").encode()
            starts = [i for i, line in enumerate(lines) if line.startswith(marker)]
            # References are not section headings: require the first heading and next top-level heading.
            boundary = lambda b: bool(re.match(rb"(?:0-\d+|R\d+|E\d+|I\d+)\xe3\x80\x80", b))
        if not starts:
            raise ValueError(f"Source section missing: {section}")
        start = starts[0]
        end = next((i for i in range(start + 1, len(lines)) if boundary(lines[i])), len(lines))
        # 0-13 and 0-17 contain standalone internal references; end at the next numbered chapter.
        if section in ("0-13", "0-17"):
            next_marker = ("0-" + str(int(section[2:]) + 1) + "　").encode()
            end = next(i for i in range(start + 1, len(lines)) if lines[i].startswith(next_marker))
        body = b"".join(lines[start:end])
        return {"section": section, "source_key": key, "path": self.inventory[key]["path"],
                "source_sha256": sha(raw), "sha256": sha(body), "line_start": start + 1,
                "line_end": end, "byte_start": sum(map(len, lines[:start])),
                "byte_end": sum(map(len, lines[:end])), "text": body.decode("utf-8")}
