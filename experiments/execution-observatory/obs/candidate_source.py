"""Byte-preserving field selection from a SourceLoader Row28 extraction.

Only structural headings live here; detection rules remain in the original.
This module does not identify candidates or decide whether an operation starts.
"""
from .source_loader import sha

CONTRACT = "ROW28_CANDIDATE_V2"
SECTION = "Row28.fields1-2"


def candidate_extract(row):
    if row["section"] != "Row28" or row["source_key"] != "trigger":
        raise ValueError("Candidate source must be Row28")
    raw = row["text"].encode("utf-8")
    if sha(raw) != row["sha256"] or row["byte_end"] - row["byte_start"] != len(raw):
        raise ValueError("Invalid parent extraction")
    lines = raw.splitlines(keepends=True)
    indices = []
    for heading in ("1. 観察可能な発火徴候", "2. 候補操作", "3. 識別対象"):
        hits = [i for i, line in enumerate(lines) if line.rstrip(b"\r\n") == heading.encode()]
        if len(hits) != 1:
            raise ValueError("Missing or ambiguous candidate field boundary")
        indices.append(hits[0])
    start, middle, end = indices
    if not start < middle < end:
        raise ValueError("Candidate field order mismatch")
    body = b"".join(lines[start:end])
    return {**row, "section": SECTION, "fields": [1, 2],
            "parent_section": "Row28", "parent_sha256": row["sha256"],
            "sha256": sha(body), "text": body.decode("utf-8"),
            "line_start": row["line_start"] + start, "line_end": row["line_start"] + end - 1,
            "byte_start": row["byte_start"] + sum(map(len, lines[:start])),
            "byte_end": row["byte_start"] + sum(map(len, lines[:end]))}
