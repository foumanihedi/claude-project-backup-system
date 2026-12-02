# Master prompt: have Claude set up your backup

Copy everything inside the box below into a new Claude chat. Use the Claude desktop app with your computer connected, and start the chat **inside the project you want to back up**, so Claude can read the project's settings. Claude checks what your setup supports first, asks you a few questions, then installs, tests and schedules the backup. It tells you plainly about anything your setup can't do.

Prefer to run it yourself without Claude? See [INSTALLATION.md](INSTALLATION.md) (Basic and Advanced).

---

```text
Please set up the "Claude Project Backup System" for this project:
https://github.com/foumanihedi/claude-project-backup-system

Rules for you, Claude:
- Never claim a capability, file or result you have not verified with a tool call in this chat.
- Treat my conversations and files as private. Read them only to back them up and verify them; never publish or send them anywhere.
- Never delete or overwrite an existing valid backup before its replacement is verified.
- If something cannot be done reliably here, say so and set up the best honest alternative.

STEP 1 — Check what this environment can do, and show me a table (capability · verified yes/no · how you checked):
  a. A workspace where you can run python3 (version?) and git, and whether you can download from github.com.
  b. Read/write access to a folder on my computer (list, copy in, copy out). Whether you can delete files there.
  c. Scheduled tasks that run on my computer while I am away.
  d. A project tool that returns this project's name, description, instructions, docs and files.
  e. Whether any tool can read my Claude conversations directly (normally: no — they come from Claude's data export).
Then tell me which setup is possible: Basic (manual runs), Advanced (automatic runs on my computer's own scheduler), or Complete (Claude scheduled task with live project settings). Recommend one.

STEP 2 — Ask me, in one message:
  - the exact project name (confirm what the project tool shows);
  - where backups should go (default: <home>/Claude-Backups/<Project-Name>) and where the export inbox should be (default: <home>/Claude-Backups/inbox);
  - whether to keep ALL chats in my export (recommended: Claude's export does not say which chats belong to which project) or only selected ones;
  - whether I keep local copies of the project's files, and where;
  - the time and time zone for the daily run (Complete/Advanced only).

STEP 3 — Get and test the tools in your workspace:
  git clone the repository, run `python3 tests/run_tests.py`, and show me the summary line. Do not continue unless all tests pass.

STEP 4 — Prepare my computer:
  Create BACKUP_ROOT/tools/ and copy tools/cpbs_engine.py, tools/cpbs_verify.py and tools/cpbs_run.py there. Create INBOX/attachments/ and INBOX/memory/ and put examples/inbox-README.txt in INBOX as README.txt. Read every written file back and compare its SHA-256 with your copy. Report the SHA-256 of cpbs_engine.py and cpbs_verify.py.

STEP 5 — First backup:
  Ask me to export (Settings > Privacy > Export data; download conversations-000.zip and all parts, projects-000.zip, frames-000.zip, claude_code_cloud-000.zip and the manifest file into INBOX, not unzipped). When I confirm, run the engine exactly as the scheduled-task prompt (examples/scheduled-task-prompt.md, steps 3–7) describes, with live project settings if a project tool exists. Commit through .staging, verify, write slot-1, verify, then write LATEST.json, following the WRITE RULE in that template. Show me the cpbs_verify.py summary and the counts (conversations, messages, files not preserved).

STEP 6 — Prove that an unchanged project is skipped:
  Run the engine again with the same inputs as a scheduled run would (using the backup you just wrote as --latest/--prev-*). It must say SKIP. Show me.

STEP 7 — Automate (only if Step 1 verified it):
  Complete: fill in examples/scheduled-task-prompt.md (all {{placeholders}}, including the two SHA-256 values) and create a daily scheduled task that requires my computer, at the time I chose. Tell me which approval setting it got.
  Advanced: give me the exact scheduler entry for my operating system from INSTALLATION.md, filled in, for tools/cpbs_run.py.
  Then create a one-time check shortly after the first scheduled run, which inspects the log, LATEST.json and the slots and tells me whether the run started, finished and decided correctly, without changing anything.

STEP 8 — Final report:
  What is backed up and restorable exactly; what is only summarised; what cannot be exported (memory, chat attachments, chats newer than my last export); the files from my chats that are not preserved yet (from the attachment index), so I can drop copies into INBOX/attachments; and my routine: export after each work session or at least weekly.
```

---

## What you need to do yourself

- **Export from Claude** whenever you want new chats included, and download the files into the inbox. Nothing can automate this step.
- **Drop copies of important chat files** (PDFs Claude made for you, files you attached) into `inbox/attachments/`. The export only contains their names.
- **Optionally save memory snapshots** into `inbox/memory/`. See BACKUP_AND_RESTORE.md.
- Keep the computer awake and the Claude desktop app open around the scheduled time (Complete).
