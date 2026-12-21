"""Build the 1.0.1 release ZIP from this source tree. Python 3.12, standard library."""
import hashlib, json, subprocess, sys, zipfile, zlib
from pathlib import Path

def build(root, target, expected=None):
    kit = root / 'kit'
    result = subprocess.run([sys.executable, '-I', '-B', '-X', 'utf8', 'carry.py', 'verify'],
                            cwd=kit, check=True, stdout=subprocess.PIPE)
    edition = json.loads(result.stdout)['version']
    if expected and edition != expected['manifest_sha256']:
        raise ValueError('Unexpected edition')
    files = json.loads((kit / 'manifest.json').read_bytes())
    if target.resolve().is_relative_to(kit.resolve()):
        raise ValueError('Write outside kit')
    with zipfile.ZipFile(target, 'x') as archive:
        for key in sorted([*files, 'manifest.json']):
            raw = (kit / key).read_bytes()
            if hashlib.sha256(raw).hexdigest() != files.get(key, edition):
                raise ValueError(key)
            meta = zipfile.ZipInfo(key, (2026, 1, 1, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            archive.writestr(meta, raw, zipfile.ZIP_DEFLATED, compresslevel=9)
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    print(digest, target.name, zlib.ZLIB_RUNTIME_VERSION)
    if expected and digest != expected['sha256']:
        raise ValueError('ZIP bytes differ. Check Python and zlib versions and compare the extracted files.')

if __name__ == '__main__':
    source = Path(__file__).resolve().parents[1]
    build(source, Path(sys.argv[1]), json.loads((source / 'RELEASE.json').read_bytes()))
