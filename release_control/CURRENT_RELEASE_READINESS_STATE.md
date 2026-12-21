# Execution Observatory 1.0.1 ｜ ソースと配布物
[対応表](../RELEASE.json) と [正式採択記録](../kit/ADOPTION.md) を参照。新しい公開形式では main、タグ、Source code の kit 以下だけを相対パスを維持して配布する。Git管理情報、上位の案内、再生成器は実行用目録の外に置く。旧公開記録は各版のコミットに保存されている。公開成否は外部のReleaseと版別登録で確認する。

From the repository root with CPython 3.12.14 and zlib 1.3.2, use an unused output path outside the tree.

```
python -I -B -X utf8 tools/package.py ../execution-observatory-1.0.1.zip
```

一致すべきものは kit 内の相対パスと全ファイルのバイト列。再生成器はZIP自体の指紋も照合する。圧縮器が違う場合は展開内容と容器を別に調べる。GitHub自動アーカイブは外側にディレクトリと案内を含む。GitHub配布ZIPとZenodo収録ZIPには同じバイト列を用いる。
