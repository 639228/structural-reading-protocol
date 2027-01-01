# 導入と再開

ChatGPTやAgent Skillsで使う方は [EO Reading の導入・継承・履歴更新](eo-reading/README.md) へ。以下は本体単体の手順です。

[配布ZIP](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v1.0.1/execution-observatory-1.0.1.zip) のSHA-256を [RELEASE.json](RELEASE.json) と照合して短い新規の場所に展開してください。ソースからなら次の2行で同版の場所に移ります。main の現行版にも kit があります。

```
git clone --branch execution-observatory-v1.0.1 https://github.com/639228/structural-reading-protocol.git srp
cd srp/kit
```

配布ZIPなら展開した直下で、以降は共通です。CPython 3.12 の標準ライブラリを使用します。

```
python -I -B -X utf8 carry.py verify
python -I -B -X utf8 carry.py show ADOPTION.md:1-10
python -I -B -X utf8 carry.py find "以前の判断"
```

verify が失敗したら元の配布物を保全し、新規に展開して確認します。目録や検証条件を手元の変更に合わせて書き換えないでください。同期フォルダーに実行記録を置かないでください。[AIの導入](kit/README.md) と [移設・別版への更新](kit/GUIDE.md) を確認します。会話のAI自体は別に用意します。有料APIは使いません。

## 1.0.0からの更新
原典の指定範囲の最後が空行のとき、1.0.0では表示や読解器への受渡しでその行が欠けることがありました。1.0.1では空行だけの選択も保持します。旧記録の欠落は補いません。

1.0.0と保存先全体を保全し、旧活動は旧版で継続します。別の私的な場所に保存先全体を複製し、1.0.1で次を実行します。`DIR` は複製先、`HEAD` は旧版で控えた最新値に置き換えます。各行に `python -I -B -X utf8 carry.py ` を付けます。

```
open DIR --head HEAD
update DIR HEAD "1.0.1 空行の保持"
open DIR
```

更新後は旧記録を参照し、新しい名前で活動を始めます。旧回答や判断の根拠に必要な範囲は、版と行番号を添えて改めて取得します。
