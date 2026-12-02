# Testing

## 1. Automated tests (synthetic data)

```bash
python3 tests/run_tests.py
```

These tests build fake Claude exports (invented chats and an invented project) in a temporary folder and drive the real runner end-to-end. Expected result: **`22/22 tests passed`**. They need no network and leave nothing behind.

| # | Scenario | Expected |
|---|---|---|
| 1–2 | First backup | Created in slot-1 with the right counts |
| 3 | Same data again | SKIP, no second slot |
| 4 | `--dry-run` | Reports the decision and writes nothing |
| 5–6 | New reply in a chat and a new chat | CREATE in slot-2, slot-1 kept, old chat version kept |
| 7 | Same export downloaded again | SKIP |
| 8 | Older export dropped in by mistake | Ignored and flagged, SKIP |
| 9–11 | Chat deleted in Claude | CREATE that overwrites the *older* slot. The deleted chat is kept and marked missing, and the first backup's history is intact. |
| 12–13 | Memory snapshot and attachment added; attachment later removed from the inbox | CREATE, then SKIP, with the file still in the backup |
| 14–15 | A fresh lock from another run; a stale lock | Refuses to run (exit 3); takes over the stale lock |
| 16–17 | Both slots | Pass `cpbs_verify.py` |
| 18 | One flipped byte in a backup | Detected |
| 19 | Slot count | Exactly two |
| 20 | Same inputs twice | Byte-identical backup |
| 21–22 | Incremental test on a correct backup, and on one built without history | Passes the correct one, fails the broken one |

## 2. What has been tested, and what depends on your environment

| Area | Status |
|---|---|
| Engine, runner, verifier, incremental test on synthetic data | ✅ Automated, 22/22, Python 3.13 on Linux, run repeatedly (8 runs in a row all passed) |
| Engine on a **real** Claude export (one project, 8 chats, 36 messages, split export format of December 2026) | ✅ Backup verified: all chats byte-identical to the export |
| Claude scheduled task on macOS with the Claude desktop app (Complete setup) | ⚠️ Partly. Unattended runs started and wrote verified results. One early run failed safely because the project tool gave only extracted text for PDFs, which is why local copies of project files are used. A run simulated with the installed tools decided SKIP for an unchanged project. The first fully unattended run of the final template was still pending when this was published. |
| Real **second** export (incremental history on real data) | ⏳ Not yet done. Procedure below. |
| Advanced scheduler entries (cron, launchd, Task Scheduler) | ❌ Not tested; provided as examples |
| Windows, macOS local Python, Python below 3.13 | ❌ Not tested |
| Exports split into several `conversations-00N.zip` parts, very large exports, Team/Enterprise exports | ❌ Not tested. The code reads all parts, but this hasn't been exercised on real data. |

## 3. Checklist after installing

- [ ] `python3 tests/run_tests.py` → 22/22.
- [ ] First backup created: `slot-1/backup.zip`, `slot-1/MANIFEST.json`, `LATEST.json` and `backup-log.md` all exist.
- [ ] `cpbs_verify.py` on slot-1 passes, with `--export <inbox>` so every exported chat is checked byte-for-byte.
- [ ] Open a transcript in `01-conversations/transcripts/` and compare it with the chat in Claude.
- [ ] Run again without changes → `SKIP`, and no `slot-2/` appears.
- [ ] Look at `04-attachments/INDEX.md` and copy the important missing chat files into `inbox/attachments/`.
- [ ] Complete/Advanced: after the first scheduled run, `backup-log.md` has a new entry with the expected decision, and `.lock` is released (Complete) or gone (local runner).

## 4. Incremental test with a real export (safe: doesn't touch your backups)

Use this to see exactly how a new export changes your archive before letting the scheduled run use it.

1. Optionally first start a new chat, add a message to an existing chat, and delete a chat you don't need.
2. Export again and save the new files into a **separate folder**, for example `inbox/test-export-2/`. Neither the runner nor the scheduled task reads subfolders.
3. Build a trial backup without writing to your backup folder:
   ```bash
   L=BACKUP_ROOT/LATEST.json; S=BACKUP_ROOT/$(python3 -c "import json;print(json.load(open('$L'))['latest_slot'])")
   python3 tools/cpbs_engine.py --project "My Project" --export inbox/test-export-2 --out /tmp/cpbs-trial \
     --now "$(python3 -c 'import datetime;print(datetime.datetime.now().astimezone().isoformat(timespec="seconds"))')" --latest "$L" --prev-manifest "$S/MANIFEST.json" --prev-zip "$S/backup.zip"
   ```
4. Compare:
   ```bash
   python3 tools/cpbs_incremental_test.py "$S/backup.zip" /tmp/cpbs-trial/backup.zip inbox/test-export-2
   ```
   It prints conversations and messages **before and after**, and checks that:
   1. every earlier chat is intact byte-for-byte,
   2. new chats were added,
   3. changed chats got a new version and kept the old one,
   4. chats missing from the new export were kept and marked,
   5. no earlier message was lost.
5. If everything passes, move the new export files up into `inbox/`. The next run makes the real backup.

To also check rotation (point 6), build a further trial backup from `/tmp/cpbs-trial` with any small change, such as a memory snapshot. Then pass that backup's `backup.zip` as the 4th argument to `cpbs_incremental_test.py`.
