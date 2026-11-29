"""Keep this small verifier in independently trusted custody. Invoke with python -I -B."""
import hashlib
from pathlib import Path
import sys
path=Path(sys.argv[1])
raw=path.read_bytes()
if hashlib.sha256(raw).hexdigest()!=sys.argv[2]:
    print("ENTRY_ANCHOR",file=sys.stderr)
    raise SystemExit(7)
sys.argv=[str(path),*sys.argv[3:]]
exec(compile(raw,str(path),"exec"),{"__name__":"__main__","__file__":str(path)})
