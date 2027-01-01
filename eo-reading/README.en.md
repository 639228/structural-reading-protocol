# Read together with EO Reading 0.2.0

[日本語](README.md) · [Release](https://github.com/639228/structural-reading-protocol/releases/tag/eo-reading-v0.2.0) · [Checksums](SHA256SUMS.txt) · [Licenses](../NOTICE.md)

Return to an earlier reading, compare it with a new passage and keep both the first impression and the reason you changed your mind. Most bundled reference material is in Japanese. The collection includes an adult-themed example in an essay.

## Choose one free download

- **ChatGPT on the web** — [Personal plugin ZIP](https://github.com/639228/structural-reading-protocol/releases/download/eo-reading-v0.2.0/eo-reading-plugin-0.2.0.zip). In Plugins, use Add and upload the ZIP intact if that option is available. Check EO Reading 0.2.0 and the execution-observatory skill, connect if prompted, then select EO Reading in a new chat. Availability depends on your workspace and permissions. This is a personal copy. Future changes to this repository do not update it. [OpenAI help](https://help.openai.com/en/articles/20001256-plugins-in-chatgpt)
- **An Agent Skills host** — [Skill ZIP](https://github.com/639228/structural-reading-protocol/releases/download/eo-reading-v0.2.0/eo-reading-skill-0.2.0.zip). Import the ZIP if supported or place the entire extracted `execution-observatory` folder in your host's skills directory. For a personal Codex skill, the usual path is `$HOME/.agents/skills/execution-observatory/`. Start a new session. [Skill locations](https://learn.chatgpt.com/docs/build-skills)

Both packages include the same Execution Observatory 1.0.1. No separate model API key is required by these utilities. Your AI service's plan and limits still apply. Use the direct links above. GitHub Latest points to the separate protocol release v1.0.5. Source code downloads contain the full repository.

## Try one passage

> Let's read this together with EO Reading. “She came to the station to buy a ticket. She sat on a bench with her back to the gate.” What stands out to you? What is still open?

At a stopping point, ask for a short text file with the reading, its evidence and what could change it. Review it and keep a copy. If the assistant actually used EO to save a note, ask for a handoff card. A conversation summary is useful too, but does not establish an audited session.

Add the file to a private project's sources under a distinct name, for example `station-A-01.txt`. Provide any necessary source text separately. Only use material you may share with that service. In a new chat in the same project ask “Let's continue. What was the earlier reading based on?” If the chat cannot find it, name the file or attach it directly. A saved response can appear in the project without being retrieved by a new chat. [Projects](https://help.openai.com/en/articles/10169521-projects-in-chatgpt)

Now add “Her brother came running from the photographer’s across the square, carrying a white package.” Ask what has changed. Save the new reading under a new name and keep the old one. Two activities can both have a note numbered 4. Identify the activity and compare the record and its short fingerprint. There is no automatic write-back.

## Resume the underlying activity

For full records use an environment with CPython 3.12, subprocess support, UTF-8 and private writable storage outside the kit, version control and sync folders. Ask the assistant to check the kit (597 files) and storage separately. If a path fails a safety check, use a separate permitted parent and a fresh child. Never disable checks. Temporary workspaces may disappear.

1. Choose the participant, work and scope of storage. Initialize only a new activity store. For an existing one, verify its owner and full expected head. Work with one writer at a time.
2. Save the observation with its evidence. Ask for a card of the selected note and a separate private backup. Keep both `history.zip` and `receipt.json`. Record the kit edition, owner, top-level head and history ZIP SHA-256 separately in a trusted place.
3. On return, use your own trusted backup, that same kit edition and the separate full values to restore to a fresh location. Re-audit the activity and check the earlier note. An activity audit head or a short card fingerprint cannot replace the top-level head.
4. Append the new passage and observation, referring back to the earlier note when relevant. Create a new package, pins and card. Keep the older generation until the new one has been successfully restored and checked. Preserve both sides of a conflict. Do not merge or replay interrupted writes automatically.

The backup is **unencrypted** and can include source text and local paths. Keep it out of shared projects, Git and public uploads. Review even a short card before sharing. A card carries a selected observation. It cannot reconstruct a complete private store. A matching audit does not certify an interpretation.

The bundled 1.0.1 historical file `heritage/reports/R22.md` contains R1 material. Do not cite it as R22. [Verification and rebuild](verify.md) · [Kit](../kit/README.en.md)
