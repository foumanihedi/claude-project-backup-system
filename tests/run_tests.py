"""End-to-end tests with SYNTHETIC data only (no real conversations). Standard library only.

  python3 tests/run_tests.py

Builds fake Claude exports in a temporary folder and drives tools/cpbs_run.py through a realistic
sequence: first backup, unchanged re-runs, new/changed/deleted chats, re-downloaded and stale exports,
memory and attachment inboxes, lock contention, rotation between the two slots, tamper detection,
determinism, and the incremental chat-history test (including a deliberately broken backup).
"""
import copy, json, os, shutil, subprocess, sys, tempfile, time, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "tools")
PY = sys.executable
results = []

def check(name, ok, detail=""):
    results.append(bool(ok)); print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))

def msg(uuid, sender, text, t, parent):
    return {"uuid": uuid, "sender": sender, "text": text, "created_at": t, "updated_at": t, "attachments": [],
            "files": [], "parent_message_uuid": parent,
            "content": [{"type": "text", "text": text, "start_timestamp": t, "stop_timestamp": t}]}

def conv(uuid, name, t, pairs):
    msgs, parent = [], "00000000-0000-4000-8000-000000000000"
    for i, (q, a) in enumerate(pairs):
        u1, u2 = f"{uuid}-q{i}", f"{uuid}-a{i}"
        msgs += [msg(u1, "human", q, f"{t}:{i:02d}:00Z", parent), msg(u2, "assistant", a, f"{t}:{i:02d}:30Z", u1)]
        parent = u2
    return {"uuid": uuid, "name": name, "summary": "", "created_at": f"{t}:00:00Z", "updated_at": f"{t}:59:00Z",
            "account": {"uuid": "acct-demo"}, "chat_messages": msgs}

PROJECT = {"uuid": "proj-demo", "name": "Demo Research Project", "description": "A demo project for testing.",
           "prompt_template": "You are a helpful research assistant for the demo project.",
           "docs": [{"uuid": "d1", "filename": "notes/decisions.md", "content": "# Decisions\n- Use method A.\n", "created_at": "2026-01-01T10:00:00Z"}],
           "created_at": "2026-01-01T09:00:00Z", "updated_at": "2026-01-01T09:00:00Z"}
BASE = [conv("c1", "Planning", "2026-01-02T10", [("What should we study?", "Let's compare methods A and B.")]),
        conv("c2", "Throwaway chat", "2026-01-03T10", [("hello", "Hi!")]),
        conv("c3", "Literature notes", "2026-01-04T10", [("Summarise paper X", "Paper X proposes A."), ("And Y?", "Y proposes B.")])]

def write_export(inbox, convs, created, mtime):
    for n in os.listdir(inbox):
        p = os.path.join(inbox, n)
        if os.path.isfile(p) and (n.endswith(".zip") or n.startswith("manifest-")): os.remove(p)
    with zipfile.ZipFile(os.path.join(inbox, "conversations-000.zip"), "w") as z: z.writestr("conversations.json", json.dumps(convs))
    with zipfile.ZipFile(os.path.join(inbox, "projects-000.zip"), "w") as z: z.writestr("projects/proj-demo.json", json.dumps(PROJECT))
    json.dump({"created_at": created}, open(os.path.join(inbox, f"manifest-demo-{created[:10]}.json"), "w"))
    for n in os.listdir(inbox):
        p = os.path.join(inbox, n)
        if os.path.isfile(p): os.utime(p, (mtime, mtime))

def run(cfg, now, *extra):
    r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_run.py"), "--config", cfg, "--now", now, *extra], capture_output=True, text=True)
    return r.returncode, r.stdout + r.stderr

def latest(root): return json.load(open(os.path.join(root, "LATEST.json")))
def archive(zp): return json.loads(zipfile.ZipFile(zp).read("01-conversations/archive.json"))

w = tempfile.mkdtemp(prefix="cpbs-test-")
try:
    inbox, root, files = (os.path.join(w, d) for d in ("inbox", "backups", "project-files"))
    for d in (inbox, os.path.join(inbox, "attachments"), os.path.join(inbox, "memory"), files): os.makedirs(d)
    open(os.path.join(files, "paper.pdf"), "wb").write(b"%PDF-1.4\n% synthetic test file\n%%EOF\n")
    cfg = os.path.join(w, "config.json")
    json.dump({"project_name": "Demo Research Project", "backup_root": root, "inbox": inbox,
               "project_files_dir": files}, open(cfg, "w"))
    t0 = time.time() - 10 * 86400

    write_export(inbox, BASE, "2026-01-05T12:00:00+00:00", t0)
    code, out = run(cfg, "2026-01-05T13:00:00+00:00")
    check("First backup is created in slot-1", code == 0 and latest(root)["latest_slot"] == "slot-1", out.strip().splitlines()[-1])
    first_zip = os.path.join(w, "first.zip"); shutil.copy(os.path.join(root, "slot-1", "backup.zip"), first_zip)
    m = json.load(open(os.path.join(root, "slot-1", "MANIFEST.json")))
    check("First backup holds 3 conversations / 8 messages", m["counts"]["conversations"] == 3 and m["counts"]["messages_current"] == 8)

    code, out = run(cfg, "2026-01-06T13:00:00+00:00")
    check("Unchanged project → SKIP, no slot-2", code == 0 and "SKIP" in out and not os.path.exists(os.path.join(root, "slot-2")))
    code, out = run(cfg, "2026-01-06T14:00:00+00:00", "--dry-run")
    check("--dry-run reports and writes nothing", code == 0 and "SKIP" in out and not os.path.exists(os.path.join(root, ".lock")))

    # new reply in c1, new chat c4
    v2 = copy.deepcopy(BASE)
    v2[0]["chat_messages"] += [msg("c1-q9", "human", "Add method C?", "2026-01-07T10:00:00Z", "c1-a0"),
                               msg("c1-a9", "assistant", "Yes, C is worth adding.", "2026-01-07T10:00:30Z", "c1-q9")]
    v2.append(conv("c4", "Drafting", "2026-01-07T11", [("Draft the intro", "Here is a draft intro.")]))
    write_export(inbox, v2, "2026-01-07T12:00:00+00:00", t0 + 2 * 86400)
    code, out = run(cfg, "2026-01-07T13:00:00+00:00")
    L = latest(root)
    check("New reply + new chat → CREATE in slot-2, slot-1 kept", code == 0 and L["latest_slot"] == "slot-2" and L["previous_slot"] == "slot-1"
          and os.path.exists(os.path.join(root, "slot-1", "backup.zip")))
    a = archive(os.path.join(root, "slot-2", "backup.zip"))
    check("Changed chat keeps its previous version", len(a["conversations"]["c1"]["versions"]) == 2)
    second_zip = os.path.join(w, "second.zip"); shutil.copy(os.path.join(root, "slot-2", "backup.zip"), second_zip)
    second_export = os.path.join(w, "export2"); shutil.copytree(inbox, second_export, ignore=shutil.ignore_patterns("attachments", "memory"))

    code, out = run(cfg, "2026-01-07T14:00:00+00:00")
    check("Same export again (re-download) → SKIP", "SKIP" in out)

    # stale export dropped by mistake
    old = os.path.join(inbox, "old"); os.makedirs(old)
    write_export(old, BASE[:2], "2026-01-01T12:00:00+00:00", t0 + 3 * 86400)   # differs from every real export
    for n in os.listdir(old): shutil.move(os.path.join(old, n), os.path.join(inbox, n.replace("-000", "-000 (1)")))
    shutil.rmtree(old)
    code, out = run(cfg, "2026-01-08T13:00:00+00:00")
    if "older than" not in out: print(out)
    check("Older export dropped by mistake → ignored, SKIP", "SKIP" in out and "older than the newest export" in out)

    # c2 deleted in Claude
    v3 = [c for c in v2 if c["uuid"] != "c2"]
    write_export(inbox, v3, "2026-01-09T12:00:00+00:00", t0 + 5 * 86400)
    code, out = run(cfg, "2026-01-09T13:00:00+00:00")
    L = latest(root)
    check("Deleted chat → CREATE, rotates into slot-1 (oldest replaced)", L["latest_slot"] == "slot-1" and L["previous_slot"] == "slot-2")
    a3 = archive(os.path.join(root, "slot-1", "backup.zip"))
    check("Deleted chat retained and marked missing", "c2" in a3["conversations"] and a3["conversations"]["c2"]["status"] != "present")
    r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_incremental_test.py"), first_zip, os.path.join(root, "slot-1", "backup.zip"),
                        inbox], capture_output=True, text=True)
    check("Incremental test: first backup's history intact after rotation", r.returncode == 0, r.stdout.strip().splitlines()[-1])

    # memory + attachment inboxes
    open(os.path.join(inbox, "memory", "memory-2026-01-10.md"), "w").write("Prefers concise answers.")
    open(os.path.join(inbox, "attachments", "figure.png"), "wb").write(b"\x89PNG synthetic")
    code, out = run(cfg, "2026-01-10T13:00:00+00:00")
    check("Memory snapshot + attachment → CREATE", "memory snapshot added" in open(os.path.join(root, "backup-log.md")).read())
    os.remove(os.path.join(inbox, "attachments", "figure.png"))
    code, out = run(cfg, "2026-01-11T13:00:00+00:00")
    zl = os.path.join(root, latest(root)["latest_slot"], "backup.zip")
    check("Attachment removed from inbox later → SKIP, still in backup",
          "SKIP" in out and "04-attachments/user-provided/figure.png" in zipfile.ZipFile(zl).namelist())

    # lock contention
    json.dump({"state": "running", "started_at": "2026-01-12T12:59:00+00:00"}, open(os.path.join(root, ".lock"), "w"))
    os.utime(os.path.join(root, ".lock"))
    code, out = subprocess.run([PY, os.path.join(TOOLS, "cpbs_run.py"), "--config", cfg], capture_output=True, text=True).returncode, ""
    stale = code == 0
    json.dump({"state": "running", "started_at": __import__("datetime").datetime.now().astimezone().isoformat()}, open(os.path.join(root, ".lock"), "w"))
    code = subprocess.run([PY, os.path.join(TOOLS, "cpbs_run.py"), "--config", cfg], capture_output=True, text=True).returncode
    check("Fresh lock held by another run → refuses to run (exit 3)", code == 3)
    os.remove(os.path.join(root, ".lock"))
    check("Stale lock (older than lock_stale_hours) is taken over", stale)

    # integrity
    for s in ("slot-1", "slot-2"):
        r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_verify.py"), os.path.join(root, s, "backup.zip"), os.path.join(root, s, "MANIFEST.json")], capture_output=True, text=True)
        check(f"{s} passes cpbs_verify.py", r.returncode == 0, r.stdout.strip().splitlines()[-1])
    bad = os.path.join(w, "tampered.zip"); b = bytearray(open(os.path.join(root, "slot-1", "backup.zip"), "rb").read()); b[len(b) // 2] ^= 1
    open(bad, "wb").write(b)
    r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_verify.py"), bad, os.path.join(root, "slot-1", "MANIFEST.json")], capture_output=True, text=True)
    check("A single flipped byte is detected", r.returncode != 0)
    check("Exactly two backup slots exist", sorted(d for d in os.listdir(root) if d.startswith("slot-")) == ["slot-1", "slot-2"])

    # determinism + broken-history detection
    outs = []
    for i in range(2):
        o = os.path.join(w, f"det{i}")
        subprocess.run([PY, "-I", os.path.join(TOOLS, "cpbs_engine.py"), "--project", "Demo Research Project", "--export", second_export,
                        "--out", o, "--now", "2026-01-07T13:00:00+00:00"], capture_output=True, check=True)
        outs.append(open(os.path.join(o, "backup.zip"), "rb").read())
    check("Same inputs → byte-identical backup", outs[0] == outs[1])
    r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_incremental_test.py"), first_zip, second_zip, second_export],
                       capture_output=True, text=True)
    check("Incremental test passes on the real second backup", r.returncode == 0, r.stdout.strip().splitlines()[-1])
    o = os.path.join(w, "nohist")
    subprocess.run([PY, "-I", os.path.join(TOOLS, "cpbs_engine.py"), "--project", "Demo Research Project", "--export", inbox,
                    "--out", o, "--now", "2026-01-09T13:00:00+00:00"], capture_output=True, check=True)
    r = subprocess.run([PY, os.path.join(TOOLS, "cpbs_incremental_test.py"), first_zip, os.path.join(o, "backup.zip"), inbox], capture_output=True, text=True)
    check("Incremental test FAILS a backup that lost history (as it should)", r.returncode != 0)
finally:
    shutil.rmtree(w, ignore_errors=True)
print(f"\n{sum(results)}/{len(results)} tests passed")
sys.exit(0 if all(results) else 1)
