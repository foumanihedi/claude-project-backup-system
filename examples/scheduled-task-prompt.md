# Scheduled-task prompt template (Complete setup)

Claude fills in the `{{…}}` placeholders during installation (see MASTER_PROMPT.md) and saves the result as the prompt of a **scheduled task that requires your computer**. Every run starts fresh, so the prompt is complete and standalone.

Placeholders:

| Placeholder | Meaning | Example |
|---|---|---|
| `{{PROJECT_NAME}}` | Exact name of the Claude project | `My Research Project` |
| `{{BACKUP_ROOT}}` | Absolute path of the backup folder on your computer | `/Users/you/Claude-Backups/My-Research-Project` |
| `{{INBOX}}` | Absolute path of the export inbox | `/Users/you/Claude-Backups/inbox` |
| `{{PROJECT_FILES_DIR}}` | Absolute path of local copies of the project's files, or `none` | `/Users/you/Documents/My-Research-Project/papers` |
| `{{ENGINE_SHA256}}` / `{{VERIFY_SHA256}}` | SHA-256 of the installed tools | computed at install time |
| `{{TIMEZONE}}` | Your IANA time zone | `Europe/London` |

---

```text
Run the knowledge-first, change-based, rolling (keep-2) backup of the Claude Project "{{PROJECT_NAME}}" to the user's computer. Unattended scheduled run: do not ask questions; follow these steps exactly; report the outcome. Everything is READ-ONLY with respect to the project and the user's Claude conversations.

Priorities (the engine implements them): 1 conversation history, 2 project context, 3 memory, 4 attachments, 5 project files. Backups are cumulative: each new backup contains every conversation version, memory snapshot and attachment ever captured.

The decision (CREATE or SKIP), the fingerprint, the backup ZIP, the manifest and the new LATEST.json are produced ONLY by the engine stored on the computer. Never compute fingerprints yourself, never hand-edit engine outputs, never write a backup the engine did not decide to CREATE.

WRITE RULE (applies to every file you write to the computer): write it under /mnt/user-data/outputs/ first, wait 5 seconds, commit it, then stage the written file back and compare it byte-for-byte (SHA-256) with what you intended. If it differs, wait 10 seconds and commit once more; if it still differs, treat that write as failed. (A just-written file can briefly be served as an older copy.)

Paths on the computer:
- BACKUP_ROOT = {{BACKUP_ROOT}} (slot-1/, slot-2/, LATEST.json, .staging/incoming.zip, backup-log.md, .lock, tools/cpbs_engine.py, tools/cpbs_verify.py)
- INBOX = {{INBOX}} (READ-ONLY), with subfolders attachments/ and memory/
- PROJECT_FILES_DIR = {{PROJECT_FILES_DIR}} (READ-ONLY; "none" = not used)
Never write outside BACKUP_ROOT. Never touch the slot that LATEST.json names as latest. If files cannot be deleted, "removing" the oldest backup means overwriting its slot, which the engine targets automatically.

1. LOCK. List BACKUP_ROOT. If .lock exists and contains "state": "running" with started_at less than 3 hours ago, append a log entry "SKIPPED — another backup run is in progress (started <time>)", report and stop. Otherwise write .lock = {"state":"running","started_at":<now ISO>}. Whatever happens later, finish by writing .lock = {"state":"released","released_at":<now>,"outcome":<CREATED|SKIPPED|FAILED>}.

2. TOOLS. Copy BACKUP_ROOT/tools/cpbs_engine.py and cpbs_verify.py into ./run/tools/ in your workspace. Their SHA-256 must be exactly:
   cpbs_engine.py {{ENGINE_SHA256}}
   cpbs_verify.py {{VERIFY_SHA256}}
   If not: outcome FAILED ("backup tools changed or missing"), log, release lock, report. Run them with python3 -I from ./run/tools/.

3. LIVE PROJECT SETTINGS. Use the project tool to read the project's info. Write ./run/live.json with exactly these keys, values copied exactly: {"name", "description", "instructions", "sync_sources", "docs": [{"path","created_at"} for every doc], "files": [{"path","file_kind","created_at"} for every uploaded file], "knowledge_size"}. If no project tool is available, omit live.json and use --project "{{PROJECT_NAME}}" in step 5 instead.

4. STAGE INPUTS into your workspace (several calls if needed).
 - INBOX top level: stage only the NEWEST export set: the conversations-*.zip part(s), projects-*.zip, frames-*.zip and claude_code_cloud-*.zip with the newest modification time (re-downloads may be named like "conversations-000 (1).zip"; files of one export have times within 48 h of each other), plus the newest manifest-*.json. NEVER open, fetch or download any export_url.
 - INBOX/attachments/ and INBOX/memory/: every file.
 - PROJECT_FILES_DIR (unless "none"): every file named in live.json "files".
 - BACKUP_ROOT: LATEST.json, and the latest slot's MANIFEST.json and backup.zip (if they exist).

5. RUN THE ENGINE:
   python3 -I ./run/tools/cpbs_engine.py --live ./run/live.json --export <staged INBOX> --attachments <staged attachments> --memory <staged memory> --pdfs <staged project files> --out ./run/out --now <current time, ISO 8601 with {{TIMEZONE}} offset> --latest <staged LATEST.json> --prev-manifest <staged latest MANIFEST.json> --prev-zip <staged latest backup.zip>
   (omit any option whose input does not exist). Read ./run/out/result.json.
 - SKIP → write nothing except the log entry and the lock release; go to step 7.
 - CREATE → step 6.
 - engine error → FAILED; write nothing except log and lock release.

6. COMMIT (CREATE only), T = result.target_slot:
 a) Write ./run/out/backup.zip to BACKUP_ROOT/.staging/incoming.zip. Stage it back and run: python3 -I ./run/tools/cpbs_verify.py <staged incoming.zip> ./run/out/MANIFEST.json --export <staged INBOX> --prev-zip <staged latest backup.zip> (omit --prev-zip if none). Must exit 0, else FAILED (no slot or LATEST.json touched).
 b) Write backup.zip and MANIFEST.json to BACKUP_ROOT/T/. Stage both back; run cpbs_verify.py on them the same way; must exit 0, else FAILED (LATEST.json untouched; the verified copy stays in staging; say so).
 c) Commit point: write ./run/out/LATEST.json to BACKUP_ROOT/LATEST.json; stage it back; it must be byte-identical.
 d) Write ./run/out/empty.zip to BACKUP_ROOT/.staging/incoming.zip.

7. LOG. Read backup-log.md, append the entry, write it back under the WRITE RULE (stage back; the new entry and all earlier entries must be present):
## <YYYY-MM-DD HH:MM> — CREATED | SKIPPED | FAILED
- Run: scheduled, engine v3 (tool hashes verified), started <time>, finished <time>
- Decision/reason: <result.reason; for CREATE the list of changes and the target slot>
- Counts: <result.counts for CREATE>
- Flags: <result.flags or "none">
- Fingerprint: <result.fingerprint>
- Slots after run: latest=<slot, date>, previous=<slot, date or none>
Then release the lock (step 1).

8. REPORT to the user in two or three short sentences: CREATED/SKIPPED/FAILED and why; which backups exist; how current the conversation history is (date of the newest export ingested); if the newest export is older than 3 days, a reminder to export (Settings > Privacy > Export data, then put the ZIPs in the inbox). Never claim success unless step 6 verification passed and LATEST.json was written.
```
