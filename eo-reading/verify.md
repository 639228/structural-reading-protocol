# 配布物を確かめる / Verify the downloads

[使い方](README.md) · [English guide](README.en.md) · [SHA-256](SHA256SUMS.txt)

## ダウンロードの照合

選んだZIPのファイル名と、計算した64桁を上の一覧の同じ行と照合します。下はPluginの例。Skillなら `plugin` を `skill` に置き換えます。合わなければ開かず、入手先と版を確認してください。指紋だけでは配布者の本人性は保証できません。

Compare all 64 hex digits with the matching filename before importing. For the Skill, replace `plugin` with `skill`. Stop on a mismatch. A digest by itself is not a signature.

```powershell
Get-FileHash -Algorithm SHA256 .\eo-reading-plugin-0.2.0.zip
```

```sh
shasum -a 256 eo-reading-plugin-0.2.0.zip
```

## 内部の確認と復帰 / Inspect and resume

CPython 3.12。展開した Skill は `execution-observatory`、Plugin は `skills/execution-observatory` の下で実行します。Use the folder containing SKILL.md.

```text
python -I -B -X utf8 scripts/eo/carry.py verify
python -I -B -X utf8 scripts/relay.py --help
```

期待値 / Expected — 597 files, 584 catalog entries, manifest SHA-256 `a0aaf5a63498025f4c84932f53a994661118a88f34cdb5075d7e0fccd769e6e9`.

次の引数は例です。実物に置き換え、パスは絶対パスにします。保存先は別に設け、引数に機密を書きません。以下は自分で管理する対応版の記録専用です。Use absolute paths, the full trusted values and a new destination. Keep sensitive text off command lines.

```text
python -I -B -X utf8 scripts/relay.py state STORE HEAD
python -I -B -X utf8 scripts/relay.py card STORE HEAD NAME NUMBER NEW.txt
python -I -B -X utf8 scripts/relay.py pack STORE HEAD NEW_PACKAGE
python -I -B -X utf8 scripts/relay.py resume PACKAGE ZIP_SHA HEAD OWNER NEW_STORE
```

- STORE は私有の保存先。NAME は活動名。NUMBER は今回の活動の監査を参照するメモ番号。以前のメモを直接参照したことも照合するなら card の末尾に `--parent` とそのメモの完全な指紋を指定します。確認するのは明示された直接参照です。
- PACKAGE は履歴ZIPと受領票の入ったフォルダー。ZIP_SHA は中の history.zip の値です。事前に別に保管した owner と head を使用します。書込みは一人ずつ。リンク、不明なファイル、上限超過、版違い、原票の欠落があれば止めます。展開後256 MiB、3万項目まで。監査は意味の正しさを保証しません。
- See the Japanese examples in the installed references/relay_ja.md and [EO guide](../kit/GUIDE.md). The optional parent check verifies an explicit reference. The history archive limit is 30,000 entries and 256 MiB uncompressed. Never rely on an untrusted archive or on its own receipt as the sole source of expected values.

## ソースから再生成 / Rebuild

Use the repository at tag `eo-reading-v0.2.0` with CPython 3.12.16 and zlib 1.4. Choose a new directory outside the checkout.

```text
python -I -B -X utf8 tools/package_reading.py ../eo-reading-out
```

The builder verifies the [1.0.1 kit](../RELEASE.json), adds the four explicitly named wrapper files from this tag, and checks the resulting ZIP hashes. The skill uses three of the four files. The plugin adds the compatibility manifest. Different compression libraries can change ZIP bytes. The builder fails if the published hashes differ.

ソースの `SKILL.md.in` は再生成時に SKILL.md となり、参照先とキットが所定の場所に入ります。ソース断片だけで導入しないでください。旧来の本体単体の生成器は変更していません。
