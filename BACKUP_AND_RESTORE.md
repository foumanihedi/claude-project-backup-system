# Backup and restore

## What is inside one backup (`backup.zip`)

The folders are numbered by importance.

| Folder | Contents | Restorable? |
|---|---|---|
| `01-conversations/archive.json` | **Every version of every chat ever captured**, exactly as exported: all messages, Claude's responses (including reasoning and tool steps), timestamps, parent links (branches), and which export each version first came from. Chats missing from the newest export are kept and marked. | Exactly |
| `01-conversations/current/conversations.json` | The latest version of each chat, in Claude's export format | Exactly |
| `01-conversations/transcripts/`, `earlier-versions/` | One readable Markdown file per chat (and per earlier version). Full text of prompts and replies; reasoning and tool steps appear as short placeholders. | Readable copy |
| `02-project-context/` | `instructions.md`, `description.md`, `project.json` (live settings), `export-project-entry.json`, `docs/` (full text), `scheduled-tasks/routines.json` (if exported) | Exactly |
| `03-memory/snapshots/` | Memory snapshots you saved, all versions | Exactly (as text) |
| `04-attachments/user-provided/` | Files you dropped into `inbox/attachments/` | Exactly |
| `04-attachments/claude-written-files/` | The text of files Claude wrote with its file-writing tool, as found in the export (last version per path) | Exactly, as exported; later edits made by other means may be missing |
| `04-attachments/artifacts/` | Exported artifact pages (`frames-*.zip`), without the shared runtime files | Exactly |
| `04-attachments/INDEX.md`, `index.json` | Every file mentioned in a chat, and whether its content is preserved | Index only |
| `05-project-files/` (+ `text/`) | Local copies of the project's files, plus extracted text if `pdftotext` is installed | Exactly |
| `06-knowledge-archive/KNOWLEDGE_ARCHIVE.md` | Instructions, description, a timeline of chats, and **every prompt and reply in time order across all chats** | Reconstruction aid, built from the raw data and never replacing it |
| `06-knowledge-archive/RESTORE_GUIDE.md` | Restore steps for this backup | — |
| `state.json`, `MANIFEST.json` | Fingerprint and its inputs, counts, flags, SHA-256 of every file | Integrity data |

## How a run works

1. **Lock.** If another run holds a fresh lock, stop.
2. **Collect.** Gather the newest export set from the inbox, the attachment and memory folders, local project files, and the live settings (Complete setup).
3. **Decide.** `cpbs_engine.py` merges the new export into the previous backup's archive, computes the SHA-256 fingerprint and compares it with `LATEST.json`. If they're the same, it's a **SKIP**: nothing is written except the log line.
4. **Build.** On **CREATE**, the new backup contains the previous backup's whole archive plus the new versions.
5. **Stage and verify.** The new backup is written to `.staging/incoming.zip`, then `cpbs_verify.py` checks it. It must also contain everything from the previous backup (`--prev-zip`).
6. **Replace the older backup.** The new backup goes into the slot that holds the *older* backup (never the newest), and is verified again.
7. **Commit.** `LATEST.json` is switched to the new slot. Until this moment, the previous backup remains the official latest one.
8. **Clean up.** Staging is emptied, the log is appended and the lock released.

If any step fails, the run stops and leaves `LATEST.json` pointing at the last good backup.

### Two-backup retention

- There are always at most two backups: the newest and the one before it.
- Because each backup is cumulative, the newest one already contains all the history. The older one is a safety net in case the newest is damaged.
- In the local runner, slot files are replaced atomically (`os.replace`). In the Claude scheduled task, files can't be deleted on the computer, so the older slot is *overwritten*, still only after the staging copy has verified.

## Checking a backup

```bash
python3 tools/cpbs_verify.py BACKUP_ROOT/slot-1/backup.zip BACKUP_ROOT/slot-1/MANIFEST.json
# optional: --export INBOX (all chats in that export must be inside, byte-for-byte)
#           --prev-zip OTHER/backup.zip (nothing from the older backup may be missing)
```

## Restoring

### A. Getting your data back (exact)

1. Open `LATEST.json` to see which slot is newest, and unzip that slot's `backup.zip` anywhere. If it's damaged, use the other slot.
2. Run `cpbs_verify.py` on it first.
3. Your conversations are in `01-conversations/`: raw JSON in `archive.json` and `current/`, readable files in `transcripts/`. Your project settings, docs and files are in `02-…` to `05-…`.

### B. Rebuilding a Claude project ("reconstructing Claude's understanding")

Claude can't import old conversations as live chats. You can give a new project the same knowledge:

1. Create a new project. Paste `02-project-context/instructions.md` into its instructions and `description.md` into its description.
2. Upload the docs (`02-project-context/docs/`), project files (`05-project-files/`) and important attachments (`04-attachments/user-provided/`).
3. Upload `06-knowledge-archive/KNOWLEDGE_ARCHIVE.md`, plus any transcripts you rely on, as project knowledge.
4. Paste a memory snapshot into Claude's memory settings if you use memory. Memory import may behave inconsistently.
5. In the first chat, ask Claude to read the knowledge archive and summarise the project's state, decisions and open questions. Check that summary yourself.

## Saving memory snapshots

Claude's data export does not contain memory. To keep it:
- Open Claude's memory settings (Settings → Your Claude → Manage your memory, or Settings → Memory), copy the text and save it as `inbox/memory/memory-YYYY-MM-DD.md`, **or**
- in a chat inside the project, ask: *"Write out your memories verbatim, exactly as they appear in your memory."* That chat then arrives with your next export.

## Testing with a real second export

To check how your real data is handled, without touching your backups, see the "Incremental test with a real export" section in [TESTING.md](TESTING.md).
