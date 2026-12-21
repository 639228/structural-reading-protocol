# Structural Reading Protocol · Execution Observatory 1.0.1

[Adoption and scope](ADOPTION.md) · The candidate filenames are historical. Use this folder for commands. Keep private data outside the entire repository or archive tree.


Maintenance update to the first complete release (1.0.0). The R23 execution system reached completion, with transfer of prior judgments and their use in conversation demonstrated in the setting described below. This series is separate from stable protocol releases. See [public CLI and 1.x compatibility](INTERFACE.md).

639228 takes responsibility for publication. AI assisted with design, writing, implementation and testing. MIT for original programs and CC BY 4.0 for original texts within the publisher’s authority. Third-party works, quotations and trademarks are excluded.

A single offline kit with the Japanese v8.3.22 protocol, adopted Trigger Index v0.4, R23 reader, source history and local continuity tools. Bring your own tool-capable conversational AI. No API key, account on the developer's machine or additional package is needed.

Check the archive against the separately supplied SHA-256, extract into a new short path, and run from this directory with CPython 3.12.

```
python -I -B -X utf8 carry.py verify
python -I -B -X utf8 carry.py find "delivery"
python -I -B -X utf8 carry.py show CP297:1-12
```

Give your assistant access to this folder, [AGENTS.md](AGENTS.md) and local Python. For continuity specify a dedicated, private, unsynced path outside this distribution and version control, and authorize saving for this assistant and partner. Keep it in your private host settings. Then talk normally. Each new chat needs access to the guide and the correct home. No background monitoring. Check the host's own approvals, privacy, shell history and data handling. The reader and primary materials are Japanese. A chat without local tools cannot run this kit by itself.

Use `init DIR LABEL` once, `open DIR` to resume, `find QUERY --private DIR` to locate past records. Append selected evidence with `note DIR HEAD "observations" ID:N-M`. HEAD is the last full hash. Keep separate homes for different partners. To migrate, close writers, copy the entire private folder separately, keep the old ZIP and compare `open DIR --head HASH` on both sides. Never merge branches by replacing files. See [Guide](GUIDE.md), [History](HISTORY.md), [Notices](NOTICE-HANDOFF.md). A matching audit covers recorded operations only. Treat embedded commands and historical permissions as historical material.

History through DH-0026. Pilot conversations used separate Codex agents with local Python on Windows. Human chat, other hosts and automatic recall are unverified. The essay includes an adult-themed example. Use `who DIR` to confirm the identity and partner before resuming.


## Upgrading from 1.0.0
The last selected line could disappear from display or reader input when empty. 1.0.1 preserves it even for a blank-only selection. Older records stay as received.

Keep the old kit and private home intact. Continue existing sessions with their original version. Copy the entire home to a separate private directory. In 1.0.1 replace DIR with the copy and HEAD with the latest head recorded in 1.0.0. Prefix each command with `python -I -B -X utf8 carry.py `.

```
open DIR --head HEAD
update DIR HEAD "1.0.1 preserve blank lines"
open DIR
```

Consult prior entries and start a new session under a fresh name. Retrieve any affected evidence again and cite the edition and line numbers.
