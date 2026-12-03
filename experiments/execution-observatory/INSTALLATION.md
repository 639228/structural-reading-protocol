# 0.3.0候補のソース導入

[English](INSTALLATION.en.md) · [Unit別の実行手順](publication/0.3.0/GUIDE_ja.md)

正式公開時は[専用Release](https://github.com/639228/structural-reading-protocol/releases/tag/execution-observatory-v0.3.0)の固定ソースZIP、独立原本、FILES.json、ASSET-LICENSES.txt、SHA256SUMS.txtを一つの取得用ディレクトリに保存する。公開前の候補検品では配布された同名の5資産を使う。最終のタグ対象・tree・外装指紋・版DOIは公開側の記録で確認する。GitHubが自動生成するSource codeとは別のZIPである。

取得用ディレクトリで下のPythonコードを実行する。先に外装目録の出所を独立したRelease記録で確認する。照合後、ZIPを新しい短いパスへ展開する。原本は展開先の外に保つ。

~~~python
from pathlib import Path
import hashlib, json, zipfile

root = Path(".")
source = "execution-observatory-v0.3.0-source.zip"
norm = "structural-reading-protocol-v8.3.20.txt"
wanted = {source, norm, "FILES.json", "ASSET-LICENSES.txt"}
rows = [line.split("  ", 1) for line in (root / "SHA256SUMS.txt").read_text("utf8").splitlines()]
def sha(data):
    return hashlib.sha256(data).hexdigest()
if len(rows) != len(wanted) or {name for _, name in rows} != wanted:
    raise ValueError("asset set")
for expected, name in rows:
    if sha((root / name).read_bytes()) != expected:
        raise ValueError(name)
files = json.loads((root / "FILES.json").read_bytes())["files"]
with zipfile.ZipFile(root / source) as archive:
    names = archive.namelist()
    if len(names) != len(files) or set(names) != set(files) or archive.testzip():
        raise ValueError("ZIP membership or CRC")
    for name, row in files.items():
        data = archive.read(name)
        if len(data) != row["bytes"] or sha(data) != row["sha256"]:
            raise ValueError(name)
print(len(files), "files verified")
~~~

cloneを使う場合は、タグ公開後に次を実行する。

~~~text
git clone --config core.autocrlf=false https://github.com/639228/structural-reading-protocol.git
git -C structural-reading-protocol switch --detach execution-observatory-v0.3.0
git -C structural-reading-protocol rev-parse HEAD "HEAD^{tree}"
~~~

初回から改行変換を抑える。外部attributes・filterによっては生バイトが異なるため、表示されたcommit・treeを公開記録、作業ファイルのサイズ・生SHAをFILES.jsonと照合する。旧9件と追加26件には個別の改行保護がない。モデルや原本をエディタで再保存しない。

MVPの作業場所は展開した `experiments/execution-observatory`。標準ライブラリによるソース実行を使用する。Unit 1は同梱runtimeで動き、外部規範を要しない。他の公開試験群に使うv8.3.20は234,925 bytes、SHA256 `b44fbfcc757668123773501b371062788e92b30e0b5532da21c6a3f030b9ce07`。[0.2.0の公開原本](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v0.2.0/structural-reading-protocol-v8.3.20.txt)も同一指紋である。試験ごとにソース外の新規出力先を選ぶ。

従来の軽量導入例では、OUTは専用出力、ASSESSMENTは入力run外の新規出力。OBS_UNIT1_OUTPUTを専用の新規パスに設定してからU01を実行する。

~~~text
python -B -m obs.cli --runs-dir OUT smoke
python -B -m unittest -v tests_unit1.test_unit1.Normative.test_norm_U01_A_explicit_relation
python -B -m obs.cli --runs-dir OUT run --provider mock --fixture fixtures/r8_start.json --run-id fresh
python -B -m obs.cli --runs-dir OUT evaluate fresh --source-root ../../runtime --output ASSESSMENT
~~~

同名ディレクトリがあればrun IDより先に解決される。必要な場合はrunの実パスを指定する。ZIPではGit由来情報がUNKNOWNになり得る。処理系・順序・監査引数は[版別ガイド](publication/0.3.0/GUIDE_ja.md)、帰属は[許諾](publication/0.3.0/LICENSES.md)を参照。
