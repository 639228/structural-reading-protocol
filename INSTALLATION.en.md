# Install and resume

For ChatGPT and Agent Skills, see [EO Reading setup and handoff](eo-reading/README.en.md). The instructions below cover the standalone kit.

Check the [ZIP](https://github.com/639228/structural-reading-protocol/releases/download/execution-observatory-v1.0.1/execution-observatory-1.0.1.zip) against [RELEASE.json](RELEASE.json) and extract into a new short path. For a source download open kit, or clone as follows.

```
git clone --branch execution-observatory-v1.0.1 https://github.com/639228/structural-reading-protocol.git srp
cd srp/kit
```

In the kit root, with CPython 3.12 and its standard library, run the following.

```
python -I -B -X utf8 carry.py verify
python -I -B -X utf8 carry.py show ADOPTION.md:1-10
```

If verification fails, retain the archive and try a fresh extraction. Keep the manifest intact. See [the English guide](kit/README.en.md) for your assistant and private state. Preserve the exact version before migration. The local CLI needs no API account.

## Upgrading from 1.0.0
The last selected line could disappear from display or reader input when empty. 1.0.1 preserves it even for a blank-only selection. Older records stay as received.

Keep the old kit and private home intact. Continue existing sessions with their original version. Copy the entire home to a separate private directory. In 1.0.1 replace DIR with the copy and HEAD with the latest head recorded in 1.0.0. Prefix each command with `python -I -B -X utf8 carry.py `.

```
open DIR --head HEAD
update DIR HEAD "1.0.1 preserve blank lines"
open DIR
```

Consult prior entries and start a new session under a fresh name. Retrieve any affected evidence again and cite the edition and line numbers.
