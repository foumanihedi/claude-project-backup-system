# Configuration

## config.json (used by `tools/cpbs_run.py`)

Start from `examples/config.example.json`. `~` is expanded to your home folder.

| Key | Required | Meaning |
|---|---|---|
| `project_name` | yes | The project's exact name in Claude. Used to find the project in the export's `projects-*.zip` (dashes and spacing are normalised). |
| `backup_root` | yes | Where `slot-1/`, `slot-2/`, `LATEST.json`, `backup-log.md` and `.staging/` live. Use one backup root per project. |
| `inbox` | yes | Folder where you put Claude export files. Only its top level is scanned for exports. |
| `attachments_dir` | no | Default: `<inbox>/attachments`. Copies of chat files. Every file found is kept in all later backups. |
| `memory_dir` | no | Default: `<inbox>/memory`. Memory snapshots, kept the same way. |
| `project_files_dir` | no | Local copies of the project's uploaded files (for example PDFs). `null` means none. |
| `live_json` | no | A file with the project's live settings (`examples/live.example.json`). `null` means settings are taken from the export. |
| `only_conversations_file` | no | A JSON list of conversation UUIDs to keep (`examples/only-conversations.example.json`). `null` means **all chats in the export**. |
| `lock_stale_hours` | no | Default 3. A lock older than this is assumed to come from a crashed run and is taken over. |
| `inbox_name` | no | How reports refer to the inbox. |

## Which chats are kept?

Claude's export doesn't say which chats belong to which project. The default keeps **all chats in the export**, both inside and outside projects, so knowledge from a chat held outside the project isn't lost. To keep only some, list their UUIDs in `only_conversations_file`; they're the `uuid` values in the export's `conversations.json`. Be aware that new chats you don't add to the list won't be kept.

## Engine options (`tools/cpbs_engine.py`)

`cpbs_run.py` and the scheduled-task prompt call these for you.

| Option | Meaning |
|---|---|
| `--live FILE` or `--project NAME` | Project settings from a live capture, or from the export |
| `--export DIR` | Folder holding **one** export set (all `conversations-*.zip` parts are read together) |
| `--out DIR` | Where `result.json`, and on CREATE `backup.zip`, `MANIFEST.json` and `LATEST.json`, are written |
| `--now ISO` | Timestamp recorded in the backup |
| `--pdfs`, `--attachments`, `--memory` | Optional input folders |
| `--only-conversations FILE` | Optional chat filter |
| `--latest`, `--prev-manifest`, `--prev-zip` | The current newest backup. Required for change detection and for carrying the history forward. |

## What counts as a change

The fingerprint is a SHA-256 over:

1. every conversation version ID (computed from message content) and whether each chat is still present in the newest export,
2. the project's name, description, instructions, synced sources, docs list with dates, file list with dates and knowledge size (live mode), plus the docs' content and the project entry from the export,
3. memory snapshots,
4. attachments and exported artifacts,
5. local project files.

**Not counted:** timestamps of the run, the export's own file names, and re-downloads of an export that was already processed. An export that is *older* than one already processed is ignored and flagged.

## Schedule

- **Complete:** set by the Claude scheduled task (daily at a time you choose).
- **Advanced:** your scheduler's entry (see INSTALLATION.md).

Daily is a good default: runs on days with no change finish without writing anything.

## Folder layout on disk

```
Claude-Backups/
├── inbox/                      ← you put files here
│   ├── conversations-000.zip, projects-000.zip, frames-000.zip, claude_code_cloud-000.zip, manifest-….json
│   ├── attachments/
│   └── memory/
└── My-Project/                 ← backup_root
    ├── LATEST.json             ← which slot is newest (the commit point)
    ├── slot-1/ backup.zip, MANIFEST.json
    ├── slot-2/ backup.zip, MANIFEST.json
    ├── .staging/incoming.zip   ← empty except during a run
    ├── backup-log.md
    └── tools/                  ← Complete setup: the installed engine and verifier
```
