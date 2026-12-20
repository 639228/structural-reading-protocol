# 導入と再開
[配布ZIP](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v1.0.0/execution-observatory-1.0.0.zip) のSHA-256を [RELEASE.json](RELEASE.json) と照合して短い新規の場所に展開してください。ソースからなら次の2行で同版の場所に移ります。main の現行版にも kit があります。

```
git clone --branch execution-observatory-v1.0.0 https://github.com/639228/structural-reading-protocol.git srp
cd srp/kit
```

配布ZIPなら展開した直下で、以降は共通です。CPython 3.12 の標準ライブラリを使用します。

```
python -I -B -X utf8 carry.py verify
python -I -B -X utf8 carry.py show ADOPTION.md:1-10
python -I -B -X utf8 carry.py find "以前の判断"
```

verify が失敗したら元の配布物を保全し、新規に展開して確認します。目録や検証条件を手元の変更に合わせて書き換えないでください。同期フォルダーに実行記録を置かないでください。[AIの導入](kit/README.md) と [移設・別版への更新](kit/GUIDE.md) を確認します。会話のAI自体は別に用意します。有料APIは使いません。
