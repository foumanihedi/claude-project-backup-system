# Installation

Choose one of three setups. All three use the same engine, so backups made one way can be continued another way. Each step says whether it has been tested (see [TESTING.md](TESTING.md)).

| Setup | Effort | Needs |
|---|---|---|
| [Basic](#basic--manual-runs) | 5 minutes | Python 3.9+ (tested on 3.13) |
| [Advanced](#advanced--automatic-runs-on-your-computer) | 15 minutes | Basic, plus a scheduler: cron (Linux), launchd (macOS) or Task Scheduler (Windows) |
| [Complete](#complete--claude-scheduled-task) | 20 minutes, guided by Claude | Claude desktop app with scheduled tasks and access to a folder on your computer |

All three need you to **export from Claude by hand** when you want new chats included. Nothing can automate that step; see [SAFETY_AND_LIMITATIONS.md](SAFETY_AND_LIMITATIONS.md).

---

## Basic — manual runs

1. **Get Python.** Run `python3 --version`; you need 3.9 or newer. On macOS, if it's missing, install it from python.org or run `xcode-select --install`.
2. **Download this repository** (green "Code" button → Download ZIP) and unzip it, for example to `~/claude-project-backup-system`.
3. **Check it works:**
   ```bash
   cd ~/claude-project-backup-system
   python3 tests/run_tests.py          # expect: 22/22 tests passed
   ```
4. **Make folders**, for example:
   ```
   ~/Claude-Backups/inbox/              ← export ZIPs go here
   ~/Claude-Backups/inbox/attachments/  ← copies of files from your chats (optional)
   ~/Claude-Backups/inbox/memory/       ← memory snapshots (optional)
   ~/Claude-Backups/My-Project/         ← backups are written here
   ```
5. **Configure:** copy `examples/config.example.json` to `~/Claude-Backups/config.json`. Set `project_name` to your project's exact name in Claude and adjust the folders. See [CONFIGURATION.md](CONFIGURATION.md).
6. **Export from Claude:** go to Settings → Privacy → Export data, and open the email (links expire after 24 hours and may work only once). Download `conversations-000.zip` (and any `-001`, `-002` parts), `projects-000.zip`, `frames-000.zip`, `claude_code_cloud-000.zip` and the `manifest-….json` file into the inbox. Don't unzip them.
7. **Back up:**
   ```bash
   python3 ~/claude-project-backup-system/tools/cpbs_run.py --config ~/Claude-Backups/config.json
   ```
   The first run creates `slot-1/`. Later runs print `SKIP` when nothing has changed, or create the next backup.
8. **Verify:** `cpbs_run.py` already verifies before switching `LATEST.json`. To check by hand:
   ```bash
   python3 tools/cpbs_verify.py ~/Claude-Backups/My-Project/slot-1/backup.zip ~/Claude-Backups/My-Project/slot-1/MANIFEST.json
   ```

In Basic mode the project's settings come from the export, so changes you make in Claude after your last export are not seen until you export again.

---

## Advanced — automatic runs on your computer

Do Basic first. Then schedule `cpbs_run.py` to run once a day, for example at 11:15. It only creates a backup when something has changed, so a daily run costs nothing on quiet days. Replace the paths with your own. **These scheduler entries are examples and were not tested as part of this repository.**

**macOS (launchd):** copy `examples/launchd.example.plist` to `~/Library/LaunchAgents/com.example.cpbs.plist`, edit the paths, then run:
```bash
launchctl load ~/Library/LaunchAgents/com.example.cpbs.plist
```
The Mac must be awake at the scheduled time. launchd runs a missed job when the Mac wakes.

**Linux (cron):** run `crontab -e` and add:
```
15 11 * * * /usr/bin/python3 /home/you/claude-project-backup-system/tools/cpbs_run.py --config /home/you/Claude-Backups/config.json >> /home/you/Claude-Backups/cron.log 2>&1
```

**Windows (Task Scheduler):** run in Command Prompt:
```
schtasks /Create /SC DAILY /ST 11:15 /TN "Claude project backup" /TR "py -3 C:\Users\you\claude-project-backup-system\tools\cpbs_run.py --config C:\Users\you\Claude-Backups\config.json"
```

Read `backup-log.md` after the first scheduled run to confirm it happened.

---

## Complete — Claude scheduled task

1. Open the Claude desktop app and **connect a folder** on your computer that will hold the backups and the inbox (for example `~/Claude-Backups`).
2. Open a chat **inside the project** you want to back up.
3. Paste the prompt from [MASTER_PROMPT.md](MASTER_PROMPT.md). Claude will:
   - check what your environment supports and tell you which setup is possible,
   - clone this repository into its workspace and run the tests,
   - install the tools into your backup folder and record their SHA-256 hashes,
   - make and verify the first backup, then prove that an unchanged project is skipped,
   - create a daily scheduled task from `examples/scheduled-task-prompt.md`, and a one-time check of its first run.
4. Keep the computer awake and the Claude desktop app open around the scheduled time.

**What the Complete setup adds:** it reads the project's *live* instructions, docs list and file list each day, so those changes are detected without a new export.

**What it can't do:** export your chats for you. Claude can't open the export email or download its files unattended.

If Claude reports that scheduled tasks or folder access aren't available, use Basic or Advanced instead.
