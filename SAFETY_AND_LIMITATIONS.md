# Safety and limitations

Please read this before relying on the system.

## Privacy and security

- **Backups contain your complete chat history** (by default from *all* chats in the export), plus project instructions, documents, attachments you add and memory snapshots. Treat them like any private document.
- **Nothing is encrypted.** Keep backups on a disk you control. If you sync them to a cloud drive, that provider can read them. Encrypt the folder or disk if that matters to you.
- **Never put backups, exports, `config.json` or `live.json` in a public repository.** The included `.gitignore` excludes them, but check before every push.
- **The tools only read** your exports and folders, and only write inside the backup folder (and, during a run, a temporary folder). They make no network connections.
- **Export download links** (in the email and in the `manifest-….json` file) let a signed-in browser download your data. Don't share them. The tools never open them.
- **Complete setup:** the scheduled task checks the SHA-256 of the installed engine and verifier before every run and refuses to run if they changed. If you update the tools on purpose, update the hashes in the task too.
- Backups can include personal data of **other people** mentioned in your chats. Handle them accordingly.

## Limitations of Claude's data export

These come from Claude itself, not from this system.

| Limitation | Effect | What you can do |
|---|---|---|
| The export is **requested by hand** (Settings → Privacy → Export data), arrives by email, and its links expire after 24 hours and may work only once | No tool can export your chats automatically. Chats newer than your last export aren't backed up. | Export after each working session, or at least weekly. The Complete setup reminds you. |
| **Deleted chats are missing** from exports made after the deletion | A chat created and deleted between two exports is lost for good. A chat deleted after an export is kept by this system and marked "missing from the newest export". | Export regularly. |
| **Chat attachments aren't included**, only their names | PDFs you attached, or files Claude made and sent you, can't be restored from the export. | Put copies in `inbox/attachments/`. Every backup lists what is still missing. |
| **Memory isn't included** | Project or account memory can't be backed up automatically. | Save snapshots in `inbox/memory/`. |
| **No project label on chats** | The export doesn't say which chats belong to which project. | Keep all chats (the default), or list chat IDs. |
| **Team and Enterprise plans** | Members can only export if an owner allows it. | Ask your organisation's owner. |
| **Export format may change** | Claude could change file names or fields. The engine handles the formats seen in 2026, including split exports (`conversations-000.zip`, `projects-000.zip`, …) and older single-ZIP exports. | Run `tests/run_tests.py` and a real-export test after a format change. |

## Restore limitations

- Conversations **can't be re-imported** into Claude as live chats. You get exact data back, and you can rebuild a project's knowledge by uploading the knowledge archive (see BACKUP_AND_RESTORE.md).
- Internal data such as the project's search index, chat-search data or Claude's internal reasoning state can't be exported, so it can't be restored. Claude's "understanding" of a project consists of its instructions, its knowledge files, memory and the conversations. The first, second and fourth are covered, and memory is covered if you save snapshots.
- Nothing can recreate a conversation that never appeared in any export.

## Platform limitations and known risks

| Area | Detail |
|---|---|
| **Claude scheduled tasks** (Complete) | Runs need your computer awake, online and the Claude desktop app open. A run took about 14 minutes in testing. If a run is missed, the next one catches up, because the state is compared, not the date. |
| **Deleting files** (Complete) | Claude's scheduled runs can't delete files on your computer, so the older backup is *overwritten* in its slot, and only after the new one passed verification. |
| **Stale reads** (Complete) | Writing a file to your computer right after creating it in Claude's workspace once sent an older copy. The task prompt therefore waits, reads every write back and compares SHA-256 before continuing. |
| **Values copied by Claude** (Complete) | The live project settings (name, description, instructions, file lists) are copied by Claude into `live.json`. A copying mistake would cause one unnecessary backup, not data loss: history is still carried forward. |
| **Doc edits** | Live mode notices doc edits through the project's knowledge size and doc dates. An edit that keeps the size the same is only seen with your next export. |
| **Overlapping runs** | A lock prevents them. A lock older than `lock_stale_hours` (default 3) is assumed stale and taken over. |
| **Two backups only** | If both slots were damaged at once (for example, the disk fails), the backups are gone. Keep an occasional extra copy of one slot elsewhere, for example monthly. |
| **Archive growth** | Every version of every chat is kept, so the archive only grows. Text is small; attachments and PDFs make up most of the size. |
| **Python** | The tools use only the standard library. They were tested on Python 3.13 on Linux, and Python 3.9+ is expected to work but wasn't tested. Windows paths weren't tested. |
| **PDF text** | Extracted only if `pdftotext` (poppler) is installed. The original files are kept either way. |

## Honesty rules for Claude (used in the master prompt)

- Claude only reports a capability, result or file as real after checking it with a tool.
- Summaries and the knowledge archive always come *in addition to* the raw conversations, never instead of them.
- If a requirement can't be met in an environment, Claude says so instead of simulating it.
