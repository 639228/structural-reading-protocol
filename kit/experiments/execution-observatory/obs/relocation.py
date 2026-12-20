"""Explicit originals for one verification or a scoped set of immutable saved runs."""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
import json
from pathlib import Path

from .candidate_source import SECTION, candidate_extract
from .source_loader import EXPECTED, SourceLoader, sha


@dataclass(frozen=True)
class SourceSpec:
    root: Path | None = None
    mapping: Path | None = None


_scope = ContextVar("saved_run_sources", default=None)


@contextmanager
def saved_run_sources(runs, spec):
    token = _scope.set((frozenset(Path(p).resolve() for p in runs), spec))
    try:
        yield
    finally:
        _scope.reset(token)


def selected(directory, explicit):
    if explicit is not None:
        return explicit, "explicit"
    scoped = _scope.get()
    if scoped and directory.resolve() in scoped[0]:
        return scoped[1], "scoped"
    return None, "recorded_path"


def unique_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("SOURCE_MAP_DUPLICATE")
    return result


def resolve_originals(spec, manifest, errors, unavailable):
    """Load once. All later extractions use these buffers, never historical paths."""
    loader = object.__new__(SourceLoader)
    loader.data = {}
    loader.resolution = {}
    loader.inventory = manifest["sources"]
    try:
        if (spec.root is None) == (spec.mapping is None):
            raise ValueError("SOURCE_SELECTION_INVALID")
        if spec.mapping is not None:
            mapping = Path(spec.mapping)
            root = mapping.parent.resolve(strict=True)
            names = json.loads(mapping.read_bytes(), object_pairs_hook=unique_pairs)
        else:
            root = Path(spec.root).resolve(strict=True)
            names = {key: row[0] for key, row in EXPECTED.items()}
            nested=Path("row11-v8.3.22")/names["trigger"]
            if (root/nested).is_file():
                if (root/names["trigger"]).exists():raise ValueError("SOURCE_MAP_AMBIGUOUS")
                names["trigger"]=nested.as_posix()
        if not isinstance(names, dict) or set(names) != set(EXPECTED):
            raise ValueError("SOURCE_KEYS_INVALID")
        paths = {}
        for key, name in names.items():
            if not isinstance(name, str) or Path(name).anchor or ".." in Path(name).parts:
                raise ValueError("SOURCE_OUTSIDE_ROOT")
            path = (root / name).resolve(strict=True)
            if not path.is_relative_to(root):
                raise ValueError("SOURCE_OUTSIDE_ROOT")
            if path in paths.values():
                raise ValueError("SOURCE_MAP_AMBIGUOUS")
            paths[key] = path
        for key, path in paths.items():
            data = path.read_bytes()
            expected = EXPECTED[key][1]
            recorded = loader.inventory[key]
            loader.resolution[key] = {"method": "source-map" if spec.mapping is not None else "source-root",
                                      "path": str(path), "actual_sha256": sha(data),
                                      "expected_sha256": expected, "recorded_sha256": recorded.get("actual_sha256")}
            if sha(data) != expected:
                errors.append("SOURCE_CHANGED")
            elif (recorded.get("status") != "MATCH" or recorded.get("actual_sha256") != expected
                  or recorded.get("expected_sha256") != expected):
                errors.append("SOURCE_RECORDED_IDENTITY_MISMATCH")
            else:
                loader.data[key] = data
    except OSError:
        unavailable.append("SOURCE_ORIGINAL_UNAVAILABLE")
    except (ValueError, RuntimeError, TypeError) as exc:
        unavailable.append(str(exc) if str(exc).startswith("SOURCE_") else "SOURCE_MAPPING_INVALID")
    return loader


def check_extract(loader, extract, event_section, errors):
    key = extract["source_key"]
    if key not in EXPECTED or key != ("trigger" if str(event_section).startswith("Row") else "protocol"):
        errors.append("SOURCE_KEY_MISMATCH")
        return
    if key not in loader.data:
        return
    section = extract["section"]
    if section != event_section:
        errors.append("SOURCE_SECTION_MISMATCH")
        return
    if section not in {"Row15", "Row28", SECTION, "0-13", "0-14", "0-17", "R8"}:
        errors.append("SOURCE_SECTION_UNSUPPORTED")
        return
    expected = (candidate_extract(loader.extract("Row28")) if section == SECTION
                else loader.extract(section))
    if any(extract.get(k) != v for k, v in expected.items()):
        errors.append("SOURCE_EXTRACTION_MISMATCH")
