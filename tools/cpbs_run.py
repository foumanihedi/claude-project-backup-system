"""Claude Project Backup System — local runner (one complete, safe backup run on your own computer).

Usage:
  python3 cpbs_run.py --config config.json [--dry-run] [--now ISO-TIME]

What one run does:
  1. Takes a lock (no two runs at once; a lock older than lock_stale_hours is taken over).
  2. Picks the newest Claude export set in the inbox (conversations-*.zip parts + projects-*.zip, …).
  3. Runs cpbs_engine.py, which decides CREATE or SKIP from SHA-256 fingerprints.
  4. On CREATE: writes the backup to .staging/, verifies it, moves it into the slot holding the OLDER
     backup, verifies again, then atomically switches LATEST.json (the commit point), and empties staging.
     The newest valid backup is never touched; the older one is replaced only after its replacement verified.
  5. Appends to backup-log.md and releases the lock.
--dry-run: only reports what would happen (CREATE/SKIP and why); writes nothing.
Exit codes: 0 = CREATED or SKIPPED, 1 = FAILED, 3 = another run holds the lock.
Standard library only (Python 3.9+).
"""
import argparse, datetime, glob, json, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ap = argparse.ArgumentParser(); ap.add_argument("--config", required=True)
ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--now")
A = ap.parse_args()
cfg = json.load(open(os.path.expanduser(A.config), encoding="utf-8"))
X = lambda p: os.path.abspath(os.path.expanduser(p)) if p else None
root, inbox = X(cfg["backup_root"]), X(cfg["inbox"])
att = X(cfg.get("attachments_dir") or os.path.join(inbox, "attachments"))
mem = X(cfg.get("memory_dir") or os.path.join(inbox, "memory"))
pdfs, live = X(cfg.get("project_files_dir")), X(cfg.get("live_json"))
now = A.now or datetime.datetime.now().astimezone().isoformat(timespec="seconds")
os.makedirs(root, exist_ok=True)
LOCK, LOG, LATEST = os.path.join(root, ".lock"), os.path.join(root, "backup-log.md"), os.path.join(root, "LATEST.json")

def log(outcome, lines):
    if A.dry_run: return
    new = not os.path.exists(LOG)
    with open(LOG, "a", encoding="utf-8") as f:
        if new: f.write(f"# Backup log — {cfg.get('project_name', 'Claude project')}\n")
        f.write(f"\n## {now[:16].replace('T', ' ')} — {outcome}\n" + "".join(f"- {l}\n" for l in lines))

# 1. lock
if not A.dry_run:
    try:
        fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        try: started = json.load(open(LOCK))["started_at"]
        except Exception: started = None
        age = (datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(started)).total_seconds() / 3600 if started else 99
        if age < cfg.get("lock_stale_hours", 3):
            log("SKIPPED", [f"another backup run is in progress (started {started})"]); print("SKIPPED: locked"); sys.exit(3)
        os.remove(LOCK); fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, json.dumps({"state": "running", "started_at": now, "pid": os.getpid()}).encode()); os.close(fd)

def finish(code):
    if not A.dry_run and os.path.exists(LOCK): os.remove(LOCK)
    sys.exit(code)

tmp = tempfile.mkdtemp(prefix="cpbs-")
try:
    # 2. newest export set
    exp = os.path.join(tmp, "export"); os.makedirs(exp)
    pat = re.compile(r"(conversations|projects|frames|claude_code_cloud)-\d{3}( \(\d+\))?\.zip$")
    cands = [p for p in glob.glob(os.path.join(inbox, "*")) if pat.search(os.path.basename(p))]
    convs = [p for p in cands if os.path.basename(p).startswith("conversations-")]
    if convs:
        newest = max(os.path.getmtime(p) for p in convs)
        chosen = [p for p in cands if abs(os.path.getmtime(p) - newest) <= 48 * 3600]
        mans = sorted(glob.glob(os.path.join(inbox, "manifest-*.json")), key=os.path.getmtime)
        for p in chosen + mans[-1:]: shutil.copy2(p, exp)
    # 3. engine
    latest = json.load(open(LATEST)) if os.path.exists(LATEST) else None
    prev = os.path.join(root, latest["latest_slot"]) if latest else None
    out = os.path.join(tmp, "out")
    cmd = [sys.executable, "-I", os.path.join(HERE, "cpbs_engine.py"), "--export", exp, "--out", out, "--now", now,
           "--inbox-name", cfg.get("inbox_name", inbox)]
    cmd += ["--live", live] if live else ["--project", cfg["project_name"]]
    for flag, val in (("--pdfs", pdfs), ("--attachments", att), ("--memory", mem),
                      ("--only-conversations", X(cfg.get("only_conversations_file")))):
        if val and os.path.exists(val): cmd += [flag, val]
    if latest:
        cmd += ["--latest", LATEST, "--prev-manifest", os.path.join(prev, "MANIFEST.json"), "--prev-zip", os.path.join(prev, "backup.zip")]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        log("FAILED", ["engine error: " + (r.stderr.strip().splitlines() or ["?"])[-1]]); print(r.stderr); finish(1)
    res = json.load(open(os.path.join(out, "result.json"), encoding="utf-8"))
    print(json.dumps({k: res[k] for k in ("decision", "reason", "flags") if k in res}, ensure_ascii=False, indent=1))
    if A.dry_run:
        print(f"DRY RUN: would {'create a new backup' if res['decision'] == 'CREATE' else 'skip (nothing changed)'}; nothing was written.")
        finish(0)
    if res["decision"] == "SKIP":
        log("SKIPPED", [f"Reason: {res['reason']}", f"Flags: {'; '.join(res['flags']) or 'none'}", f"Fingerprint: {res['fingerprint']}"])
        print("SKIPPED: nothing has changed since the last backup, so no new backup was needed.")
        finish(0)
    # 4. safe commit
    T = res["target_slot"]; slot = os.path.join(root, T); stg = os.path.join(root, ".staging")
    os.makedirs(slot, exist_ok=True); os.makedirs(stg, exist_ok=True)
    def verify(zip_path, man_path):
        v = [sys.executable, "-I", os.path.join(HERE, "cpbs_verify.py"), zip_path, man_path]
        if os.listdir(exp): v += ["--export", exp]
        if latest: v += ["--prev-zip", os.path.join(prev, "backup.zip")]
        return subprocess.run(v, capture_output=True, text=True)
    shutil.copyfile(os.path.join(out, "backup.zip"), os.path.join(stg, "incoming.zip"))
    v = verify(os.path.join(stg, "incoming.zip"), os.path.join(out, "MANIFEST.json"))
    if v.returncode != 0:
        log("FAILED", ["staging copy failed verification; no slot or LATEST.json touched"] + [l for l in v.stdout.splitlines() if l.startswith("FAIL")])
        finish(1)
    for name, srcp in (("backup.zip", os.path.join(stg, "incoming.zip")), ("MANIFEST.json", os.path.join(out, "MANIFEST.json"))):
        shutil.copyfile(srcp, os.path.join(slot, name + ".tmp")); os.replace(os.path.join(slot, name + ".tmp"), os.path.join(slot, name))
    v = verify(os.path.join(slot, "backup.zip"), os.path.join(slot, "MANIFEST.json"))
    if v.returncode != 0:
        log("FAILED", [f"{T} copy failed verification; LATEST.json still points to the previous backup; verified copy kept in .staging"])
        finish(1)
    shutil.copyfile(os.path.join(out, "LATEST.json"), LATEST + ".tmp"); os.replace(LATEST + ".tmp", LATEST)   # commit point
    open(os.path.join(stg, "incoming.zip"), "wb").close()
    newl = json.load(open(LATEST))
    c = res["counts"]
    log("CREATED", [f"Changes: {'; '.join(res['reason'])}", f"Target: {T}",
                    f"Counts: {c['conversations']} conversations, {c['conversation_versions']} versions, {c['messages_current']} messages, "
                    f"{c['memory_snapshots']} memory snapshots, {c['attachments_preserved']} attachments preserved, {c['chat_files_not_preserved']} chat files not preserved",
                    f"Flags: {'; '.join(res['flags']) or 'none'}", f"Fingerprint: {res['fingerprint']}",
                    f"Verified: staging and {T} copies passed cpbs_verify.py",
                    f"Slots after run: latest={newl['latest_slot']} ({newl['latest_created_at']}), previous={newl['previous_slot']} ({newl['previous_created_at']})"])
    print(f"CREATED {T}: a new backup was made and verified."); finish(0)
finally:
    shutil.rmtree(tmp, ignore_errors=True)
