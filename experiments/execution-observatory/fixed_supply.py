"""Scoped Git object supply for the reviewed Execution Observatory history.

The owner passes a separate manifest digest. The caller runs trusted consumers
as subprocesses with the returned environment and closes them before exit.
"""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import zlib

M = "f041049d804e8f26f93be5f5991a957df0be48e9"
V = "e0c4225a73b153dfff383d59b6a14517e2cbf670"
PRIVATE = ('db33fb366e2598b9dd6cf28317980384beb26b44', '1913291d0197929a0b9657a066ef7358f7d69fde', '465f7fc5b270904ee69b9aa7df92cde0c24dea0e', 'e0c4225a73b153dfff383d59b6a14517e2cbf670', '2096a4ec3617e07809740977d13ce4845cf40d1d', 'd3f04a383e382034969c04cde9e8a0b1e0880e54', 'f43f80ee1023b816c97cee33945e3513e3744253')
OBJECTS_SHA = "2831c0b083234a6e453bc6a0d6bae201567810540a1630534d6ca7b61044701e"
ROLES_SHA = "619d64b9a7b79db4d87380c091a3beafce62b1417d0b3d6c32f77b9c6c21a3d4"
M_STORE_SHA = "42ac2eb3be75edd552ef584a9d8baee6e8e43cf30255982a4b36d3856205a9dc"
V_MAP_SHA = "be67bd68cadd5b74982eaa782751d03512d78be5d61bb95aae527bd967f4f12f"


class SupplyError(ValueError):
    """A material-supply diagnostic, independent of the run's Integrity verdict."""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return sha(json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode())


def unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SupplyError("DUPLICATE_KEY")
        result[key] = value
    return result


def pinned_sources():
    data = Path(__file__).with_name("fixed_v_sources.json").read_bytes()
    if sha(data) != V_MAP_SHA:
        raise SupplyError("V_EXPECTATIONS_CHANGED")
    return json.loads(data, object_pairs_hook=unique)


def plain(path):
    """Check every component before resolving it, including Windows reparse points."""
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise SupplyError("INVALID_LOCATION")
    for component in (*reversed(path.parents), path):
        info = component.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise SupplyError("LINK_BOUNDARY")
    return path


def files(root, directories=None):
    root = plain(root)
    result = {}
    def walk(directory):
        seen = set()
        for path in directory.iterdir():
            key = path.relative_to(root).as_posix()
            if path.name.casefold() in seen:
                raise SupplyError("CASE_ALIAS")
            seen.add(path.name.casefold())
            plain(path)
            if path.is_dir():
                if directories is not None and key not in directories:
                    raise SupplyError("UNEXPECTED_DIRECTORY")
                walk(path)
            elif path.is_file():
                result[key] = sha(path.read_bytes())
            else:
                raise SupplyError("UNEXPECTED_MEMBER")
    walk(root)
    return result


def clean_env():
    result = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "GCM_"))}
    result.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS="1",
                  GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_TERMINAL_PROMPT="0",
                  GIT_OPTIONAL_LOCKS="0", GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="core.longpaths",
                  GIT_CONFIG_VALUE_0="true", GIT_CONFIG_KEY_1="core.autocrlf", GIT_CONFIG_VALUE_1="false")
    return result


def git(repo, env, *args, check=True):
    return subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args],
                          env=env, capture_output=True, check=check)


def public_store(repo, env):
    dot = plain(repo / ".git")
    if not dot.is_dir():
        raise SupplyError("PUBLIC_GIT_DIRECTORY")
    plain(dot / "config")
    config = git(repo, env, "config", "--no-includes", "--file", str(dot/"config"), "--null", "--list").stdout
    allowed = {b"core.repositoryformatversion": {b"0"}, b"core.bare": {b"false"},
               b"core.filemode": {b"false", b"true"}, b"core.logallrefupdates": {b"true", b"false"},
               b"core.ignorecase": {b"true", b"false"}, b"core.symlinks": {b"true", b"false"},
               b"core.longpaths": {b"true"}, b"core.autocrlf": {b"false"}}
    for line in config.split(b"\0"):
        if line:
            key, _, value = line.partition(b"\n")
            if value.lower() not in allowed.get(key.lower(), set()):
                raise SupplyError("UNREVIEWED_GIT_CONFIG")
    for rel in ("info/grafts", "commondir", "shallow", "objects/info/alternates",
                "objects/info/http-alternates", "packed-refs", "config.worktree"):
        if os.path.lexists(dot / rel):
            raise SupplyError("EXTERNAL_GIT_STATE")
    for name in ("info", "logs", "refs"):
        if os.path.lexists(dot/name):
            plain(dot/name)
    if (dot/"refs").exists():
        if files(dot/"refs"):
            raise SupplyError("PUBLIC_REFS")
    if plain(dot/"HEAD").read_bytes().strip() != M.encode():
        raise SupplyError("PUBLIC_HEAD")
    db = dot / "objects"
    dirs = {"info", "pack", *(f"{i:02x}" for i in range(256))}
    inventory = files(db, dirs)
    ids = []
    raw_objects = {}
    for name in inventory:
        if not re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{38}", name):
            raise SupplyError("PUBLIC_STORE_MEMBER")
        oid = name.replace("/", "")
        stream = zlib.decompressobj()
        obj = stream.decompress((db/name).read_bytes())
        if not stream.eof or stream.unused_data or hashlib.sha1(obj).hexdigest() != oid:
            raise SupplyError("PUBLIC_OBJECT_ID")
        raw_objects[oid] = obj
        ids.append(oid)
    if canonical(sorted(ids)) != M_STORE_SHA:
        raise SupplyError("PUBLIC_STORE_SET")
    if git(repo, env, "rev-parse", "HEAD").stdout.strip() != M.encode():
        raise SupplyError("PUBLIC_HEAD")
    return inventory, raw_objects


def unavailable(repo, env):
    """Require one explicit answer for every full object ID on a healthy repository."""
    evidence = {"ids": list(PRIVATE)}
    def reject(reason):
        error = SupplyError(reason)
        error.visibility = evidence
        return error
    try:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", str(repo), "cat-file",
             "--batch-check=%(objectname) %(objecttype)"],
            input=("\n".join(PRIVATE) + "\n").encode("ascii"), env=env,
            capture_output=True, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        evidence.update(error=type(exc).__name__, detail=str(exc))
        raise reject("PRIVATE_VISIBILITY_UNCONFIRMED") from exc
    evidence.update(returncode=result.returncode, stdout=result.stdout.decode("ascii","backslashreplace"),
                    stderr=result.stderr.decode("utf8","backslashreplace"))
    rows = result.stdout.split(b"\n")
    kinds = {b"missing", b"commit", b"tree", b"blob", b"tag"}
    if result.returncode or result.stderr or len(rows) != len(PRIVATE)+1 or rows[-1]:
        raise reject("PRIVATE_VISIBILITY_UNCONFIRMED")
    present = False
    for oid, row in zip(PRIVATE, rows):
        name, _, kind = row.partition(b" ")
        if name != oid.encode() or kind not in kinds:
            raise reject("PRIVATE_VISIBILITY_UNCONFIRMED")
        present |= kind != b"missing"
    if present:
        raise reject("PRIVATE_ALREADY_AVAILABLE")
    return evidence


def visibility_check(repo, env, record, boundary):
    try:
        result = unavailable(repo, env)
    except SupplyError as exc:
        record.setdefault("visibility", {})[boundary] = dict(
            status=str(exc), evidence=getattr(exc, "visibility", None))
        raise
    record.setdefault("visibility", {})[boundary] = dict(status="ABSENT", evidence=result)


@contextmanager
def on_exit(record, stage, finish):
    """Preserve the first failure even when an independent final check also fails."""
    try:
        yield
    except BaseException as primary:
        record.setdefault("diagnostics", []).append(dict(stage=stage + "/body", error=str(primary)))
        try:
            finish()
        except BaseException as later:
            record["diagnostics"].append(dict(stage=stage, error=str(later)))
        raise
    else:
        try:
            finish()
        except BaseException as exc:
            record.setdefault("diagnostics", []).append(dict(stage=stage, error=str(exc)))
            raise


@contextmanager
def owned_directory(parent, prefix, record, role):
    # No TemporaryDirectory finalizer. An unconfirmed job can outlive this process.
    path = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    entry = dict(path=str(path), state="ALLOCATED")
    record.setdefault("owned_directories", {})[role] = entry
    def finish():
        if record.get("cleanup_deferred"):
            entry["state"] = "RETAINED"
            return
        shutil.rmtree(path)
        entry["state"] = "REMOVED"
    with on_exit(record, role, finish):
        yield path


def read_manifest(bundle, expected, record):
    record["expected_manifest_sha256"] = expected
    if not expected:
        raise SupplyError("MISSING_MATERIAL_ANCHOR")
    manifest = plain(bundle / "manifest.json").read_bytes()
    digest = sha(manifest)
    record["measured_manifest_sha256"] = digest
    if expected != digest:
        raise SupplyError("MATERIAL_ANCHOR_MISMATCH")
    doc = json.loads(manifest, object_pairs_hook=unique)
    if set(doc) != {"schema", "objects", "roles"} or doc["schema"] != "fixed-object-supply/1":
        raise SupplyError("SUPPLY_SCHEMA")
    objects, roles = doc["objects"], doc["roles"]
    if canonical(objects) != OBJECTS_SHA:
        raise SupplyError("FIXED_OBJECT_CONTRACT")
    if canonical(roles) != ROLES_SHA:
        raise SupplyError("REVISION_PATH_ROLE")
    return objects, roles, digest


def validated(bundle, contract, public):
    objects, roles, digest = contract
    before = files(bundle, {"objects"})
    if before.get("manifest.json") != digest:
        raise SupplyError("MANIFEST_CHANGED")
    owner = {oid for oid, row in objects.items() if row["source"] == "owner"}
    names = {"manifest.json", *("objects/"+oid for oid in owner)}
    if before.keys() - names:
        raise SupplyError("EXTRA_MEMBER")
    if names - before.keys():
        raise SupplyError("MISSING_MEMBER")
    verified = {}
    for oid, row in objects.items():
        header = f"{row['type']} {row['size']}".encode() + b"\0"
        if oid in owner:
            raw = plain(bundle/"objects"/oid).read_bytes()
        else:
            obj = public[oid]
            if not obj.startswith(header):
                raise SupplyError("PUBLIC_TYPE_LENGTH")
            raw = obj[len(header):]
        if len(raw) != row["size"] or sha(raw) != row["sha256"]:
            raise SupplyError("OBJECT_BYTES")
        obj = header + raw
        if hashlib.sha1(obj).hexdigest() != oid:
            raise SupplyError("TYPED_OBJECT_ID")
        if oid in owner:
            verified[oid] = obj
    return before, verified, roles


def membership(repo, env, roles):
    # Use the same native Git resolver as the pinned consumers. Resolve mode as
    # well as object name, including the V/X controller slots separately.
    by_revision = {}
    for row in roles:
        by_revision.setdefault(row["revision"], []).append(row)
    for revision, rows in by_revision.items():
        names = [row["path"] for row in rows]
        data = git(repo, env, "ls-tree", "-r", "-z", revision, "--", *names).stdout
        actual = {}
        for item in data.split(b"\0"):
            if item:
                meta, name = item.split(b"\t", 1)
                actual[name.decode()] = meta.decode().split()
        for row in rows:
            if actual.get(row["path"]) != [row["mode"], "blob", row["git_blob"]]:
                raise SupplyError("GIT_MEMBERSHIP")


@contextmanager
def supply(repo, *, mode, bundle=None, expected_sha=None, scratch=None, record):
    """Yield an environment only after successful verification. Never mutate os.environ."""
    repo = plain(Path(repo))
    env = clean_env()
    record.update(mode=mode, ready=False)
    if mode == "development":
        if any(x is not None for x in (bundle, expected_sha, scratch)):
            raise SupplyError("MODE_CONFLICT")
        top = git(repo, env, "rev-parse", "--show-toplevel").stdout.decode().strip()
        if not plain(repo / ".git").is_dir() or Path(top) != repo:
            raise SupplyError("DEVELOPMENT_GIT")
        grafts = git(repo, env, "rev-parse", "--path-format=absolute",
                     "--git-path", "info/grafts").stdout.decode().strip()
        try:
            Path(grafts).lstat()
        except FileNotFoundError:
            pass
        else:
            raise SupplyError("DEVELOPMENT_GRAFTS")
        # The consumer inherits the same unmodified parent graph as the check.
        env["GIT_GRAFT_FILE"] = os.devnull
        head = git(repo, env, "rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip()
        record.update(checkout=head, baseline=PRIVATE[0])
        # Read and identify each commit body. Trees, blobs and execution evidence
        # remain the responsibility of the historical consumers.
        required = {"V": V, "X": PRIVATE[4], "Z": PRIVATE[6], "B": PRIVATE[1]}
        checked = {}
        for role, oid in required.items():
            result = git(repo, env, "cat-file", "commit", oid, check=False)
            if result.returncode:
                raise SupplyError("DEVELOPMENT_COMMIT_UNAVAILABLE:" + role)
            body = result.stdout
            if hashlib.sha1(b"commit " + str(len(body)).encode() + b"\0" + body).hexdigest() != oid:
                raise SupplyError("DEVELOPMENT_COMMIT_ID:" + role)
            checked[role] = oid
        # A missing direct parent can itself make merge-base exit with a Git error.
        ancestor = git(repo, env, "-c", "core.commitGraph=false", "merge-base",
                       "--is-ancestor", PRIVATE[0], head, check=False)
        if ancestor.returncode == 1:
            raise SupplyError("DEVELOPMENT_NOT_DESCENDANT")
        ancestor.check_returncode()

        if git(repo, env, "rev-parse", "--verify", "HEAD^{commit}").stdout.decode().strip() != head:
            raise SupplyError("DEVELOPMENT_HEAD_CHANGED")
        record.update(available_commits=checked, ready=True)
        yield env
        return
    if mode != "explicit" or bundle is None or scratch is None:
        raise SupplyError("SUPPLY_CONFIGURATION")
    try:
        bundle, scratch = plain(Path(bundle)), plain(Path(scratch))
        if any(a.is_relative_to(b) for a,b in ((bundle,repo),(repo,bundle),(scratch,bundle),(scratch,repo))):
            raise SupplyError("OVERLAPPING_ROOTS")
        contract = read_manifest(bundle, expected_sha, record)
        before_db, public = public_store(repo, env)
        visibility_check(repo, env, record, "before_supply")
        before, verified, roles = validated(bundle, contract, public)
        with owned_directory(scratch, "fixed-", record, "supply_store") as store:
            for oid, obj in verified.items():
                dest = store/oid[:2]/oid[2:]
                dest.parent.mkdir(exist_ok=True)
                with dest.open("xb") as f:
                    f.write(zlib.compress(obj))
                if zlib.decompress(dest.read_bytes()) != obj:
                    raise SupplyError("DEPLOYED_BYTES")
            snapshot = files(store)
            scoped = dict(env, GIT_ALTERNATE_OBJECT_DIRECTORIES=str(store))
            membership(repo, scoped, roles)
            record.update(ready=True, checkout=M, expected_manifest_sha256=expected_sha,
                          measured_manifest_sha256=before["manifest.json"], supplied=len(verified),
                          input_before=canonical(before), store_before=canonical(snapshot),
                          permanent_before=canonical(before_db))
            def finish_supply():
                if record.get("cleanup_deferred"):
                    record["release_check"] = "DEFERRED"
                    return
                record.update(release_check="PENDING")
                try:
                    visibility_check(repo, env, record, "release")
                except SupplyError as exc:
                    record.update(release_check=str(exc))
                    raise
                record.update(release_check="ABSENT", private_after_release=False)
                after = files(bundle, {"objects"})
                deployed = files(store)
                db = files(repo/".git/objects")
                if plain(repo/".git/HEAD").read_bytes().strip() != M.encode():
                    raise SupplyError("PUBLIC_HEAD_CHANGED")
                record.update(input_after=canonical(after), store_after=canonical(deployed),
                              permanent_after=canonical(db))
                if (before, snapshot, before_db) != (after, deployed, db):
                    raise SupplyError("MATERIALS_CHANGED")
            with on_exit(record, "release", finish_supply):
                yield scoped
    except FileNotFoundError as exc:
        if record["ready"]:
            raise
        raise SupplyError("SUPPLY_UNAVAILABLE") from exc

def main(argv=None):
    """Launch a local acceptance run or the existing read-only evaluate entry."""
    import argparse
    import sys
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", required=True, choices=("development", "explicit"))
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--expected-material-sha256")
    parser.add_argument("--scratch", type=Path)
    commands = parser.add_subparsers(dest="operation", required=True)
    unit = commands.add_parser("unit1")
    unit.add_argument("output", type=Path)
    ev = commands.add_parser("evaluate")
    ev.add_argument("arguments", nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    home = Path(__file__).resolve().parent
    record = {}
    if args.operation == "unit1":
        command = ["-c", "import sys;from unit1_check import run;sys.exit(run(sys.argv[1])['status']!='PASS')",
                   str(args.output.absolute())]
    else:
        command = ["-m", "obs.cli", "evaluate", *args.arguments]
    try:
        with supply(home.parents[1], mode=args.mode, bundle=args.bundle,
                    expected_sha=args.expected_material_sha256, scratch=args.scratch, record=record) as env:
            result = subprocess.run([sys.executable, "-B", *command], cwd=home, env=env)
            record["consumer_exit"] = result.returncode
        code = result.returncode
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        record.update(material_diagnostic=str(exc), consumer_started=record.get("ready", False))
        code = 7
    print(json.dumps(record, ensure_ascii=False), file=sys.stderr)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
