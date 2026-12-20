# Install and resume
Check the [ZIP](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v1.0.0/execution-observatory-1.0.0.zip) against [RELEASE.json](RELEASE.json) and extract into a new short path. For a source download open kit, or clone as follows.

```
git clone --branch execution-observatory-v1.0.0 https://github.com/639228/structural-reading-protocol.git srp
cd srp/kit
```

In the kit root, with CPython 3.12 and its standard library, run the following.

```
python -I -B -X utf8 carry.py verify
python -I -B -X utf8 carry.py show ADOPTION.md:1-10
```

If verification fails, retain the archive and try a fresh extraction. Keep the manifest intact. See [the English guide](kit/README.en.md) for your assistant and private state. Preserve the exact version before migration. The local CLI needs no API account.
