# 0.4.0候補の取得と照合

[English](INSTALLATION.en.md) · [版別ガイド](publication/0.4.0/GUIDE_ja.md)

検品時は供給された暫定5資産を使う。正式公開後は専用Releaseの同じ5資産を同じディレクトリに取得する。 [Execution Observatory MVP 0.4.0](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.4.0)

正式再現は固定ソースZIPから始める。GitHub自動生成のSource codeには別の取得条件がある。

- execution-observatory-v0.4.0-source.zip
- structural-reading-protocol-v8.3.20.txt
- FILES.json
- ASSET-LICENSES.txt
- SHA256SUMS.txt

外装SHA256SUMSの来歴を独立した配布記録と照合する。ダウンロード先を作業位置として次のPythonを実行する。照合後にZIPだけを短い未使用パスへ展開し、規範は外に置く。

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

タグ公開後のcloneでは、最初のcheckoutより前から改行変換を抑える。

~~~powershell
git clone --config core.autocrlf=false https://github.com/639228/structural-reading-protocol.git
git -C structural-reading-protocol switch --detach execution-observatory-v0.4.0
git -C structural-reading-protocol rev-parse HEAD "HEAD^{tree}"
~~~

外部attributesとfilterも確認し、公開記録のcommit・treeと全作業ファイルのサイズ・SHAをFILES.jsonに照合する。既存.gitattributesはすべての追加パスを個別保護していない。Windowsの改行変換はFILES.jsonの生SHAと、Unit 7・8固定計装モデル内のコード指紋の両方を変え得る。任意のclone設定での一致は保証範囲外である。

標準ライブラリを使い、展開したMVPから実行する。Unit 1は同梱のv8.3.18とIndexを使用。他の公開群には独立規範を指定する。旧版の軽量導入例と版別手順も参照できる。 [0.3.0 INSTALLATION.md](https://github.com/639228/structural-reading-protocol/blob/execution-observatory-v0.3.0/experiments/execution-observatory/INSTALLATION.md) · [0.3.0](publication/0.3.0/GUIDE_ja.md) · [0.4.0 LICENSES](publication/0.4.0/LICENSES.md)
