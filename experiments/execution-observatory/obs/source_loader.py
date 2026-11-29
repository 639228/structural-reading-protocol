"""Read-only, byte-preserving extraction. Never normalize a hash into a PASS."""
import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
EXPECTED = {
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

    def extract(self, section):
        key = "trigger" if section.startswith("Row") else "protocol"
        raw = self.data[key]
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
