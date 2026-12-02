# Getting started: a plain-language guide

[فارسی (Persian version)](GETTING_STARTED-farsi.md)

This guide is for people who **don't** write code. No technical knowledge is needed; you'll copy and paste a few things, and we'll tell you exactly what to expect at each step.

---

## What this does, in one paragraph

When you work with Claude on a project, the most valuable thing is often the **conversations**: the questions you asked, Claude's answers, the decisions you made together. This tool keeps a safe copy of all of that on your own computer, plus your project's instructions and files. It checks for changes once a day (or when you ask). If nothing changed, it does nothing. If something changed, it makes a new copy that **includes everything from before**, checks that the copy is complete and undamaged, and only then replaces the oldest one. You always have the two most recent copies.

## One thing to know first

Claude doesn't let any tool download your conversations automatically. **You** ask Claude for a copy of your data, a few clicks plus an email. This tool then takes care of everything else. Think of it like photos on a phone: the backup can only include the photos you've already transferred.

- ✅ Do this after each working session, or at least once a week.
- ⚠️ Conversations newer than your last export aren't in the backup yet.

---

## Which way should I set it up?

| If you… | Choose | What it's like |
|---|---|---|
| Use the **Claude desktop app** and want it to run by itself every day | **Way 1: let Claude set it up** (recommended) | You paste one message into Claude and answer a few questions |
| Don't use the desktop app, or prefer to press "go" yourself | **Way 2: run it yourself** | You copy and paste one line into a window on your computer |

---

## Way 1: let Claude set it up (recommended)

**You need:** the Claude desktop app on your computer (Mac or Windows), signed in.

1. **Make a folder for your backups.** In Finder (Mac) or File Explorer (Windows), create a folder called `Claude-Backups`, for example in your Documents folder.
2. **Give Claude access to that folder.** In the Claude desktop app, open a chat **inside the project you want to back up**. Click the **+** button, choose **Add folder**, and pick `Claude-Backups`.
3. **Paste the setup message.** Open [MASTER_PROMPT.md](MASTER_PROMPT.md), copy everything inside the grey box, paste it into that chat and send it.
4. **Answer Claude's questions.** Claude first checks what your computer and account allow and shows you a small table, then asks for:
   - the project's name (Claude will suggest it),
   - where to keep the backups (just accept the suggestion),
   - whether to keep **all** your chats (recommended) or only some,
   - what time of day the backup should run.
5. **Export your data when Claude asks.** See [How to export your data](#how-to-export-your-data-step-by-step) below.
6. **Wait for Claude's report.** Claude makes the first backup, checks it, proves that an unchanged project is correctly skipped, and sets up the daily run. It also tells you about any limitation it found.
7. **Approve if asked.** Claude may show buttons asking for permission (for example to create the daily task). That's normal; read and approve.

**After that:** keep your computer awake and the Claude app open around the time you chose. Each day you'll get a short message: *created*, *skipped (nothing changed)* or *failed (and why)*.

---

## Way 2: run it yourself

**You need:** a Mac, Windows or Linux computer and about 10 minutes the first time.

### Step 1: get the tool
1. Go to the top of this page on GitHub, click the green **Code** button, then **Download ZIP**.
2. Open your Downloads folder and double-click the ZIP to unpack it. Move the folder `claude-project-backup-system` into your Documents folder.

### Step 2: make three folders
Inside Documents, create `Claude-Backups`. Inside it, create a folder called `inbox`, and inside `inbox` create `attachments` and `memory`:
```
Documents/
└── Claude-Backups/
    └── inbox/
        ├── attachments/
        └── memory/
```

### Step 3: tell the tool about your project
1. In `claude-project-backup-system/examples/`, find `config.example.json`. Copy it into `Claude-Backups` and rename the copy to `config.json`.
2. Open `config.json` with TextEdit (Mac) or Notepad (Windows). Change only these lines:
   - `"project_name"`: your project's **exact** name as shown in Claude.
   - `"backup_root"`: `"~/Documents/Claude-Backups/My-Project"` (any name you like at the end).
   - `"inbox"`: `"~/Documents/Claude-Backups/inbox"`.
   - Also change the two lines that say `attachments` and `memory` so they start with `~/Documents/Claude-Backups/inbox/` too.
3. Save. On a Mac in TextEdit, choose *Format → Make Plain Text* first if asked.

### Step 4: export your data
Follow [How to export your data](#how-to-export-your-data-step-by-step). Put the downloaded files into `Claude-Backups/inbox`.

### Step 5: run the backup
1. **Open the command window.**
   - **Mac:** press Cmd+Space, type **Terminal**, press Enter.
   - **Windows:** press the Windows key, type **cmd**, press Enter.
2. **Copy, paste and press Enter:**
   - **Mac / Linux:**
     ```
     python3 ~/Documents/claude-project-backup-system/tools/cpbs_run.py --config ~/Documents/Claude-Backups/config.json
     ```
   - **Windows:**
     ```
     py -3 %USERPROFILE%\Documents\claude-project-backup-system\tools\cpbs_run.py --config %USERPROFILE%\Documents\Claude-Backups\config.json
     ```
3. **What you should see:** a few lines of text ending with **`CREATED slot-1: a new backup was made and verified.`** That's your first backup. Run the same line again any time; when nothing has changed, the last line starts with **`SKIPPED`**, which means "nothing new, nothing to do".

> **If the Mac asks to install "command line developer tools"**, click *Install*, wait for it to finish, and try again. That installs the Python the tool needs. On Windows, if `py` isn't recognised, install Python from **python.org** (tick "Add python.exe to PATH") and try again.

To have it run automatically every day, see INSTALLATION.md ("Advanced"). That part is more technical, and the scheduling examples there weren't tested on every system.

---

## How to export your data, step by step

1. In Claude (website or desktop app), open **Settings → Privacy** and click **Export data**.
2. Wait for the email from Claude, usually a few minutes.
3. Open the email on the same computer. The download links **work for 24 hours and may work only once**, so download each file completely the first time.
4. Download these files and **don't unzip them**:
   - `conversations-000.zip` (and `conversations-001.zip` etc. if there are more), the most important one,
   - `projects-000.zip`,
   - `frames-000.zip` and `claude_code_cloud-000.zip` (nice to have),
   - the small `manifest-….json` file, if offered.
5. Move them into your **inbox** folder (`Claude-Backups/inbox`). If your computer renames a file to something like `conversations-000 (1).zip`, that's fine.

You can delete old export files from the inbox later. The backup keeps everything it has already captured.

---

## Two things the export leaves out, and what to do

1. **Files from your chats** (PDFs you attached, documents Claude made for you): the export contains only their *names*. Save copies of the important ones into `inbox/attachments`. Any file name is fine. Each backup includes a list called `INDEX.md` showing which files are still missing.
2. **Claude's memory**, if you use it: copy the text from Claude's memory settings (Settings → Your Claude → Manage your memory), paste it into a new text file and save it in `inbox/memory` as, for example, `memory-2026-06-01.md`.

---

## How do I know it's working?

- Open your backup folder (for example `Claude-Backups/My-Project`). You'll see:
  - `slot-1` (and later `slot-2`): your two most recent backups,
  - `LATEST.json`: a tiny note saying which one is newest,
  - `backup-log.md`: a diary of every run. Open it with TextEdit or Notepad; each entry says **CREATED**, **SKIPPED** or **FAILED** and why.
- The backup checks itself after every run. If a check fails, nothing is replaced and the log says so.

## How do I get my conversations back?

1. Open `LATEST.json` to see whether `slot-1` or `slot-2` is newest, open that folder and double-click `backup.zip` to unpack it.
2. Inside:
   - `01-conversations/transcripts/`: **one readable file per conversation**, with your questions and Claude's answers in order.
   - `06-knowledge-archive/KNOWLEDGE_ARCHIVE.md`: everything from all chats in one file, in time order.
   - `02-project-context/`: your project's instructions, description and documents.
   - `04-attachments/` and `05-project-files/`: files.
3. **To continue in a new Claude project:** create the project, paste the instructions from `02-project-context/instructions.md`, upload your documents and `KNOWLEDGE_ARCHIVE.md`, and ask Claude to read it and summarise where you left off. Claude can't turn backups back into live chats, but this gives a new project the full history.

More detail: [BACKUP_AND_RESTORE.md](BACKUP_AND_RESTORE.md).

---

## Keep it private

- Your backups contain **all your chats**. Keep them on your own computer or an encrypted drive.
- **Never upload your backup folder, your export files or `config.json` to GitHub** or any public website.
- Don't share the download links from Claude's export email.

## Quick answers

**Does it slow down my computer or use the internet?** No. It reads files in your folders and writes to your backup folder. It makes no internet connections.

**What if I skip a day, or my computer was off?** Nothing is lost. The next run compares what's there and catches up.

**Why only two backups?** Each new backup already contains everything from before, so the newest one is complete. The second is a safety net in case the newest is ever damaged. For extra safety, copy one slot to an external drive now and then.

**I deleted a chat in Claude. Is it gone from the backup?** No. If it was in an earlier export, the backup keeps it and marks it as "missing from the newest export".

**Can it back up chats I haven't exported?** No. Only what appears in an export can be backed up. That's why regular exports matter.

**Something went wrong. Where do I look?** Open `backup-log.md` in your backup folder; the last entry says what happened. In Way 1, you can also paste that entry into Claude and ask for help.

## Words used in this guide

| Word | Meaning |
|---|---|
| **Export** | The copy of your data that Claude emails you (Settings → Privacy → Export data) |
| **Inbox** | The folder where you put the export files |
| **Slot** | One of the two places where a backup is kept (`slot-1`, `slot-2`) |
| **Skipped** | Nothing changed, so no new backup was needed. This is good. |
| **Fingerprint** | A code computed from your data. If even one letter changes, the code changes, which is how the tool knows something is new. |
| **Terminal / Command Prompt** | A window where you paste a line of text to run a program (Way 2 only) |
