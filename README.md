# Claude Project Backup System

Keep a safe, verifiable, local copy of your work with Claude: **every conversation first**, then your project's instructions and settings, memory snapshots, chat attachments, and project files.

It is built from a real setup that was put together and debugged with Claude for one research project. Everything in this repository is generic: no real conversations or personal data are included.

> 👋 **New here and not technical?** Start with **[GETTING_STARTED.md](GETTING_STARTED.md)**, a plain-language, step-by-step guide (also in [Farsi / فارسی](GETTING_STARTED-farsi.md)).

> **Status:** the tools pass an automated end-to-end test suite on synthetic data (22/22 tests, Python 3.13, Linux). The Claude-scheduled-task mode has been used for real on macOS with the Claude desktop app for one project; see [TESTING.md](TESTING.md) for exactly what was and wasn't tested.

---

## Why

If you lose access to a Claude project, you lose more than files. You lose the conversations in which decisions were made. Claude's own data export contains those conversations, but:

- you have to request it by hand, and each export is only a snapshot,
- a chat you delete is missing from every later export,
- it doesn't include the files attached to chats, or memory.

This system turns those snapshots into one **cumulative, versioned archive**: once a conversation, message or file has been captured, no later backup drops it.

## What gets preserved (in priority order)

| # | What | How |
|---|---|---|
| 1 | **Raw conversation history**: every prompt and response, with timestamps and branch structure | From Claude's official data export, byte-for-byte. Every version of every chat is kept, and chats later deleted in Claude stay in the archive, marked as missing. |
| 2 | **Project instructions, description, docs, settings** | From the export's project entry or, in Claude-run mode, from the live project |
| 3 | **Memory** | Only snapshots you save yourself; Claude's export contains no memory |
| 4 | **Chat attachments, artifacts, files Claude wrote** | Artifacts and the text of files Claude wrote come from the export; other attachments only if you drop copies into an inbox folder |
| 5 | **Project files** (PDFs etc.) | From a local folder you point it at |
| + | **Knowledge archive** | A chronological, readable file of every message, rebuilt each time from the raw data and never a replacement for it, plus a restore guide |

## How it works

```
Claude export ZIPs ─┐
memory/ snapshots ──┤                         ┌─ slot-1/backup.zip ┐  two most recent
attachments/ copies ┼─► cpbs_engine.py ──► ...│                    │  valid backups
project files ──────┤   SHA-256 fingerprint   └─ slot-2/backup.zip ┘
project settings ───┘   CREATE or SKIP          LATEST.json = which one is newest
```

1. The **engine** fingerprints the whole state with SHA-256. If nothing changed since the latest backup, it does nothing.
2. If something changed, it builds a new backup that contains **everything from the previous one plus the changes**.
3. The new backup is written to a staging area and **verified**. Only then does it replace the *older* of the two backups, gets verified again, and only then does `LATEST.json` switch to it.
4. A lock prevents overlapping runs. Every run is recorded in `backup-log.md`.

## Three setups

The system checks what your environment can do before switching anything on.

| | **Basic** | **Advanced** | **Complete** |
|---|---|---|---|
| Who | Anyone with Python 3 | Comfortable with a scheduler | Claude desktop app with scheduled tasks and access to a folder on your computer |
| Runs | When you run one command | Automatically (cron / launchd / Task Scheduler) | Automatically, as a Claude scheduled task |
| Change detection, skips duplicates | ✅ | ✅ | ✅ |
| Cumulative versioned chat archive | ✅ | ✅ | ✅ |
| Two-backup retention with verify-before-replace | ✅ | ✅ | ✅ |
| Live project settings (not just from the export) | — | — | ✅ |
| Integrity check of every backup | ✅ | ✅ | ✅ |
| You still export from Claude by hand | yes | yes | yes |

## Quick start (Basic, about 5 minutes)

1. Install Python 3.9 or newer (tested on 3.13). Download this repository.
2. In Claude, go to **Settings → Privacy → Export data**. Download `conversations-000.zip` and `projects-000.zip` from the email into a folder, for example `~/Claude-Backups/inbox`.
3. Copy `examples/config.example.json` to `config.json` and edit the project name and folders.
4. Run:
   ```bash
   python3 tools/cpbs_run.py --config config.json
   ```
5. Check it:
   ```bash
   python3 tools/cpbs_verify.py ~/Claude-Backups/MyProject/slot-1/backup.zip ~/Claude-Backups/MyProject/slot-1/MANIFEST.json
   ```

For Advanced and Complete, see [INSTALLATION.md](INSTALLATION.md). For the Complete setup, paste [MASTER_PROMPT.md](MASTER_PROMPT.md) into Claude.

## Documentation

| File | For |
|---|---|
| [GETTING_STARTED.md](GETTING_STARTED.md) | **Plain-language guide for non-technical users: start here** |
| [GETTING_STARTED-farsi.md](GETTING_STARTED-farsi.md) | The same guide in Farsi (فارسی) |
| [INSTALLATION.md](INSTALLATION.md) | Setting up Basic, Advanced or Complete |
| [CONFIGURATION.md](CONFIGURATION.md) | Every option, the folder layout, choosing which chats to keep |
| [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md) | What is inside a backup, how runs work, how to restore |
| [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md) | Privacy, security, platform limits, known risks |
| [TESTING.md](TESTING.md) | Running the tests, checking your install, testing with a real second export |
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | The prompt that has Claude set up the Complete system for you |

## Repository layout

```
tools/cpbs_engine.py            decides CREATE/SKIP and builds a backup (reads inputs, writes only to --out)
tools/cpbs_run.py               one safe local run: lock → engine → staging → verify → slot → verify → LATEST.json
tools/cpbs_verify.py            integrity and completeness checks for one backup
tools/cpbs_incremental_test.py  proves a new backup kept all history from an older one
tests/run_tests.py              22 end-to-end tests on synthetic data
examples/                       config, live settings, scheduler entries, scheduled-task prompt template
```

Standard library only: no packages to install. `pdftotext` is used to add PDF text if it's present (optional).

## Important limits

- **The export step is manual.** Claude has no supported way to automate it, so chats newer than your last export aren't backed up yet.
- **Chat attachments aren't in the export.** Only their names are, so drop copies into the `attachments/` inbox to keep them.
- **Memory isn't in the export.** Save snapshots yourself.
- **The archive can't recreate missing chats.** A chat deleted before it appeared in any export can't be recovered.
- **Backups aren't encrypted and contain all your chats.** Store them like any private document, and never commit them to a public repository.

Details: [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).

## License

[MIT](LICENSE): free to use, copy, modify and share, with no warranty.
