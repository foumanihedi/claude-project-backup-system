"""Claude Project Backup System — backup engine (engine v3): knowledge first, files last.

Builds ONE backup decision from: a Claude data export (conversations), the project's settings, optional
memory snapshots and attachment copies, and optional local copies of the project's files.
It decides CREATE or SKIP by comparing a SHA-256 fingerprint of the whole state with the latest backup's.
Each backup is CUMULATIVE: every version of every conversation ever seen in an export, every memory
snapshot and every attachment the user supplied is carried into the next backup, so keeping only two
backups never loses history. The engine only reads its inputs and writes into --out; it never touches
existing backups (cpbs_run.py or the scheduled-task prompt does the safe commit).

Usage:
  python3 -I cpbs_engine.py (--live live.json | --project "Project name") --export EXPORT_DIR --out OUT_DIR --now ISO
         [--pdfs DIR] [--attachments DIR] [--memory DIR] [--only-conversations uuids.json]
         [--latest LATEST.json] [--prev-manifest MANIFEST.json] [--prev-zip backup.zip] [--inbox-name NAME]
Standard library only (Python 3.9+). `pdftotext` is used for PDF text if present (optional).
"""
import argparse, collections, hashlib, io, json, os, posixpath, re, subprocess, sys, zipfile

ENGINE_VERSION = 3
ap = argparse.ArgumentParser(description="Claude Project Backup System engine")
src = ap.add_mutually_exclusive_group(required=True)
src.add_argument("--live", help="project settings captured from Claude (see examples/live.example.json)")
src.add_argument("--project", help="project name; settings are then taken from the export's projects-*.zip")
for a in ("--export", "--out", "--now"):
    ap.add_argument(a, required=True)
for a in ("--pdfs", "--attachments", "--memory", "--only-conversations", "--latest", "--prev-manifest", "--prev-zip"):
    ap.add_argument(a)
ap.add_argument("--inbox-name", default="your export inbox folder", help="how reports refer to the inbox")
A = ap.parse_args()
INBOX = A.inbox_name

sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
jdump = lambda o: json.dumps(o, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")
norm = lambda s: re.sub(r"\s+", " ", (s or "").replace("–", "-").replace("—", "-")).strip().lower()
safe = lambda s, n=80: (re.sub(r"[^A-Za-z0-9._ ()-]+", "-", s or "").strip("-. ")[:n] or "unnamed")
os.makedirs(A.out, exist_ok=True)
live = json.load(open(A.live, encoding="utf-8")) if A.live else None
PROJECT = live["name"] if live else A.project
out, flags = {}, []

# ---------------------------------------------------------------- previous backup (cumulative stores)
prev_zip = zipfile.ZipFile(A.prev_zip) if A.prev_zip and os.path.exists(A.prev_zip) else None
pnames = set(prev_zip.namelist()) if prev_zip else set()
pread = lambda n: prev_zip.read(n) if prev_zip and n in pnames else None
archive = {"conversations": {}, "exports_ingested": []}
memory_store, attach_store, artifacts, prev_project_entry, prev_docs, prev_routines = {}, {}, {}, None, {}, None
if pread("01-conversations/archive.json"):                                   # v3 backup
    archive = json.loads(pread("01-conversations/archive.json"))
    prev_project_entry = json.loads(pread("02-project-context/export-project-entry.json") or b"null")
    prev_docs = {n[len("02-project-context/docs/"):]: pread(n) for n in pnames if n.startswith("02-project-context/docs/")}
    prev_routines = pread("02-project-context/scheduled-tasks/routines.json")
    for n in pnames:
        if n.startswith("03-memory/snapshots/"): memory_store[n.split("/", 2)[2]] = pread(n)
        if n.startswith("04-attachments/user-provided/"): attach_store[n.split("/", 2)[2]] = pread(n)
        if n.startswith("04-attachments/artifacts/"): artifacts[n] = pread(n)
elif pread("content/chat-history/conversations.json"):                     # migrate a v2 backup
    src = json.loads(pread("content/chat-history/SOURCE.json") or b"{}")
    eid = (src.get("index_file") or "unknown-export")
    for c in json.loads(pread("content/chat-history/conversations.json")):
        archive["conversations"][c["uuid"]] = {"status": "present", "absent_since_export": None, "versions": [
            {"hash": None, "first_seen_export": eid, "first_seen_export_created_at": src.get("export_created_at"),
             "conversation": c}]}
    archive["exports_ingested"].append({"export": eid, "export_created_at": src.get("export_created_at"),
                                        "zip_files": src.get("zip_files", []), "migrated_from": "engine v2 backup"})
    prev_project_entry = json.loads(pread("content/chat-history/project.json") or b"null")
    prev_docs = {n[len("content/docs/"):]: pread(n) for n in pnames if n.startswith("content/docs/")}

MSG_KEYS = ("uuid", "sender", "created_at", "text", "content", "files", "attachments", "parent_message_uuid")
def msg_hash(m): return sha(canon({k: m.get(k) for k in MSG_KEYS}))
def conv_hash(c):
    return sha(canon({"name": c.get("name"), "messages": sorted((msg_hash(m) for m in c["chat_messages"]))}))
for rec in archive["conversations"].values():                              # fill hashes for migrated versions
    for v in rec["versions"]:
        if v["hash"] is None: v["hash"] = conv_hash(v["conversation"])

# ---------------------------------------------------------------- 1. conversations from the newest export
names = sorted(os.listdir(A.export)) if A.export and os.path.isdir(A.export) else []
pick = lambda pat: [n for n in names if re.match(pat + r"-\d{3}( \(\d+\))?\.zip$", n)]
conv_zips, proj_zips, frame_zips, cc_zips = pick("conversations"), pick("projects"), pick("frames"), pick("claude_code_cloud")
manifests = sorted(n for n in names if n.startswith("manifest-") and n.endswith(".json"))
zip_meta = lambda n: {"name": n, "sha256": sha(open(os.path.join(A.export, n), "rb").read())}
changes, new_export = [], None
export_convs, export_project = {}, None
try:
    if not conv_zips: raise ValueError("no conversations-*.zip staged")
    for n in conv_zips:
        with zipfile.ZipFile(os.path.join(A.export, n)) as z:
            if z.testzip() is not None: raise ValueError(f"corrupt {n}")
            for m in z.namelist():
                if m.lower().endswith(".json"):
                    for c in json.loads(z.read(m)): export_convs[c["uuid"]] = c
    if A.only_conversations:
        keep = set(json.load(open(A.only_conversations, encoding="utf-8")))
        export_convs = {u: c for u, c in export_convs.items() if u in keep}
    for n in proj_zips:
        with zipfile.ZipFile(os.path.join(A.export, n)) as z:
            for m in z.namelist():
                if m.lower().endswith(".json"):
                    p = json.loads(z.read(m))
                    if isinstance(p, dict) and norm(p.get("name")) == norm(PROJECT): export_project = p
    created = None
    if manifests:
        created = json.load(open(os.path.join(A.export, manifests[-1]), encoding="utf-8")).get("created_at")
    if not created:
        created = max((m["created_at"] for c in export_convs.values() for m in c["chat_messages"]), default="")
    zips = [zip_meta(n) for n in conv_zips + proj_zips + frame_zips + cc_zips]
    eid = manifests[-1] if manifests else "export-" + zips[0]["sha256"][:12]
    seen_ids = {e["export"] for e in archive["exports_ingested"]}
    seen_zip = {z["sha256"] for e in archive["exports_ingested"] for z in e.get("zip_files", [])}
    last_created = max((e.get("export_created_at") or "" for e in archive["exports_ingested"]), default="")
    if eid in seen_ids or zips[0]["sha256"] in seen_zip:
        new_export = None                                                      # already ingested
    elif last_created and created <= last_created:
        flags.append(f"ignored export {eid} ({created}): older than the newest export already ingested ({last_created})")
    else:
        new_export = {"export": eid, "export_created_at": created, "zip_files": zips}
except Exception as e:
    flags.append(f"no usable new export ({e}); conversations carried forward from the previous backup")

if new_export:
    added_convs, changed_convs, gone = [], [], []
    for uid, c in export_convs.items():
        h = conv_hash(c)
        rec = archive["conversations"].get(uid)
        ver = {"hash": h, "first_seen_export": new_export["export"],
               "first_seen_export_created_at": new_export["export_created_at"], "conversation": c}
        if rec is None:
            archive["conversations"][uid] = {"status": "present", "absent_since_export": None, "versions": [ver]}
            added_convs.append(f"'{c.get('name') or 'untitled'}' ({len(c['chat_messages'])} messages)")
        else:
            old = rec["versions"][-1]["conversation"]
            if rec["status"] != "present":
                rec["status"], rec["absent_since_export"] = "present", None
                changed_convs.append(f"'{c.get('name') or 'untitled'}' reappeared in export")
            if rec["versions"][-1]["hash"] != h:
                om = {m["uuid"]: msg_hash(m) for m in old["chat_messages"]}
                nm = {m["uuid"]: msg_hash(m) for m in c["chat_messages"]}
                a = len(nm.keys() - om.keys()); r = len(om.keys() - nm.keys())
                mod = sum(1 for k in nm.keys() & om.keys() if nm[k] != om[k])
                rec["versions"].append(ver)
                changed_convs.append(f"'{c.get('name') or 'untitled'}': +{a} messages, {mod} modified, {r} no longer in export"
                                     + ("" if c.get("name") == old.get("name") else " (renamed)"))
    for uid, rec in archive["conversations"].items():
        if uid not in export_convs and rec["status"] == "present":
            rec["status"], rec["absent_since_export"] = "absent from newest export (deleted or moved?)", new_export["export"]
            gone.append(f"'{rec['versions'][-1]['conversation'].get('name') or 'untitled'}'")
    archive["exports_ingested"].append(new_export)
    changes += [f"new conversation {x}" for x in added_convs] + [f"conversation changed {x}" for x in changed_convs]
    changes += [f"conversation no longer in export (kept in archive): {x}" for x in gone]

if live is None:                                                           # --project mode
    pdf_names = sorted(n for n in os.listdir(A.pdfs) if not n.startswith(".")) if A.pdfs and os.path.isdir(A.pdfs) else []
    entry = export_project if (new_export and export_project) else prev_project_entry
    if entry is None and pread("02-project-context/project.json"):
        live = json.loads(pread("02-project-context/project.json"))
    elif entry is None:
        sys.exit(f"project '{PROJECT}' not found in the export's projects-*.zip (check the exact name)")
    else:
        live = {"name": entry.get("name"), "description": entry.get("description", ""),
                "instructions": entry.get("prompt_template", ""), "sync_sources": [],
                "docs": [{"path": d["filename"], "created_at": d.get("created_at")} for d in entry.get("docs", [])],
                "files": [{"path": n, "file_kind": "local copy", "created_at": None} for n in pdf_names],
                "knowledge_size": None}
    flags.append("project settings taken from the export (--project mode); edits made after the export are not seen")

# ---------------------------------------------------------------- 2. project context
proj_entry = export_project if (new_export and export_project) else prev_project_entry
if new_export and not export_project: flags.append("project not found in projects export; project entry carried forward")
docs = {}
if new_export and export_project:
    docs = {d["filename"]: d["content"].encode("utf-8") for d in export_project.get("docs", [])}
else:
    docs = dict(prev_docs)
for d in live["docs"]:
    if d["path"] not in docs:
        flags.append(f"project doc not in any export yet (export again to back up its content): {d['path']}")
if proj_entry:
    for k, ek in (("description", "description"), ("instructions", "prompt_template")):
        if live[k] != proj_entry.get(ek): flags.append(f"project {k} differs from the export copy (edited after the export?)")
routines = prev_routines
for n in cc_zips if new_export else []:
    with zipfile.ZipFile(os.path.join(A.export, n)) as z:
        for m in z.namelist():
            if m.endswith("routines.json"): routines = z.read(m)

# ---------------------------------------------------------------- 3. memory snapshots (user-supplied, cumulative)
mem_files = sorted(os.listdir(A.memory)) if A.memory and os.path.isdir(A.memory) else []
for n in mem_files:
    p = os.path.join(A.memory, n)
    if os.path.isfile(p) and not n.startswith(".") and n.lower() != "readme.txt":
        b = open(p, "rb").read()
        if memory_store.get(n) not in (None, b):
            n = f"{os.path.splitext(n)[0]} (changed {A.now[:10]}){os.path.splitext(n)[1]}"
        memory_store.setdefault(n, b)
# any memory file inside the export itself (none today; future-proof)
if new_export:
    for zn in conv_zips + proj_zips + cc_zips:
        with zipfile.ZipFile(os.path.join(A.export, zn)) as z:
            for m in z.namelist():
                if "memor" in m.lower():
                    memory_store.setdefault(f"from-export {new_export['export_created_at'][:10]} {safe(m.replace('/', '_'))}", z.read(m))

# ---------------------------------------------------------------- 4. attachments and referenced materials
att_files = sorted(os.listdir(A.attachments)) if A.attachments and os.path.isdir(A.attachments) else []
for n in att_files:
    p = os.path.join(A.attachments, n)
    if os.path.isfile(p) and not n.startswith(".") and n.lower() != "readme.txt":
        b = open(p, "rb").read()
        if attach_store.get(n) not in (None, b):
            n = f"{os.path.splitext(n)[0]} (changed {A.now[:10]}){os.path.splitext(n)[1]}"
        attach_store.setdefault(n, b)
if new_export:
    for zn in frame_zips:
        with zipfile.ZipFile(os.path.join(A.export, zn)) as z:
            for m in z.namelist():
                if m.startswith("artifacts/") and "/artifact-type/" not in m and not m.endswith("/"):
                    artifacts.setdefault("04-attachments/" + m, z.read(m))
latest_convs = sorted((rec["versions"][-1]["conversation"] for rec in archive["conversations"].values()),
                      key=lambda c: c["created_at"])
fkey = lambda n: re.sub(r"[^a-z0-9]", "", (n or "").lower())               # "v2 (Supervisor Revision)" == "v2 Supervisor Revision"
claude_written, written_by_key = {}, {}
for c in latest_convs:
    title = c.get("name") or f"untitled-{c['uuid'][:8]}"
    for m in c["chat_messages"]:
        for b in m.get("content") or []:
            i = b.get("input") or {}
            if b.get("type") == "tool_use" and b.get("name") == "Write" and isinstance(i.get("content"), str):
                key = f"04-attachments/claude-written-files/{c['created_at'][:10]}_{safe(title, 40)}/{safe(i.get('file_path', 'file').lstrip('/').replace('/', '__'), 120)}"
                claude_written[key] = i["content"].encode("utf-8")              # last write per path wins
                written_by_key[fkey(posixpath.basename(i.get("file_path", "")))] = key
user_by_key = {fkey(n): f"04-attachments/user-provided/{n}" for n in attach_store}
where = lambda fn: user_by_key.get(fkey(fn)) or written_by_key.get(fkey(fn))
index = []
for c in latest_convs:
    title = c.get("name") or f"untitled-{c['uuid'][:8]}"
    for m in c["chat_messages"]:
        for f in m.get("files") or []:
            fn = f.get("file_name")
            index.append({"conversation": title, "time": m["created_at"], "file_name": fn, "file_uuid": f.get("file_uuid"),
                          "direction": "attached by you" if m["sender"] == "human" else "file in Claude's reply",
                          "preserved": where(fn)})
        for b in m.get("content") or []:
            if b.get("type") == "tool_use" and b.get("name") == "SendUserFile":
                for p in (b.get("input") or {}).get("files", []):
                    bn = posixpath.basename(p)
                    index.append({"conversation": title, "time": m["created_at"], "direction": "sent to you by Claude",
                                  "file_name": bn, "file_uuid": None, "preserved": where(bn)})
miss = {}
for x in index:
    if not x["preserved"] and x["file_name"]: miss.setdefault(fkey(x["file_name"]), x["file_name"])
missing = sorted(miss.values())
if missing:
    flags.append(f"{len(missing)} chat file(s) whose content is not preserved yet — put copies in "
                 f"the attachments folder of {INBOX}: " + "; ".join(missing))

# ---------------------------------------------------------------- 5. project files (PDFs)
pdfs = []
for f in sorted(live["files"], key=lambda f: f["path"]):
    p = os.path.join(A.pdfs, f["path"]) if A.pdfs else None
    if p and os.path.exists(p):
        raw = open(p, "rb").read(); out[f"05-project-files/{f['path']}"] = raw
        pdfs.append({"path": f["path"], "sha256": sha(raw), "bytes": len(raw)})
        try:
            t = subprocess.run(["pdftotext", "-q", p, "-"], capture_output=True, check=True, timeout=120).stdout
            if t: out[f"05-project-files/text/{f['path']}.txt"] = t
        except Exception:
            pass
    else:
        pdfs.append({"path": f["path"], "sha256": None, "bytes": None})
        flags.append(f"no local copy of project file: {f['path']}")

# ---------------------------------------------------------------- 6. fingerprint + decision
live_part = {"name": live["name"], "description": live["description"], "instructions": live["instructions"],
             "sync_sources": live.get("sync_sources", []), "knowledge_size": live["knowledge_size"],
             "docs": sorted(({"path": d["path"], "created_at": d["created_at"]} for d in live["docs"]), key=lambda d: d["path"]),
             "files": sorted(({"path": f["path"], "file_kind": f["file_kind"], "created_at": f["created_at"]} for f in live["files"]), key=lambda d: d["path"])}
fp_input = {
    "1_conversations": {u: {"versions": [v["hash"] for v in r["versions"]], "present": r["status"] == "present"}
                        for u, r in sorted(archive["conversations"].items())},
    "2_project_context": {"live": live_part, "export_entry_sha256": sha(canon(proj_entry)) if proj_entry else None,
                          "docs": {k: sha(v) for k, v in sorted(docs.items())}},
    "3_memory": {k: sha(v) for k, v in sorted(memory_store.items())},
    "4_attachments": {"user_provided": {k: sha(v) for k, v in sorted(attach_store.items())},
                      "artifacts": {k: sha(v) for k, v in sorted(artifacts.items())}},
    "5_project_files": pdfs,
}
fingerprint = sha(canon(fp_input))
latest = json.load(open(A.latest, encoding="utf-8")) if A.latest and os.path.exists(A.latest) else None
prev_man = json.load(open(A.prev_manifest, encoding="utf-8")) if A.prev_manifest and os.path.exists(A.prev_manifest) else None
prev_fp = latest["latest_fingerprint"] if latest else (prev_man or {}).get("state_fingerprint")
if prev_fp == fingerprint:
    res = {"engine_version": ENGINE_VERSION, "decision": "SKIP", "fingerprint": fingerprint, "flags": flags,
           "reason": f"no changes since backup of {latest['latest_created_at'] if latest else prev_man['created_at']} "
                     f"(fingerprint {fingerprint[:12]})"}
    json.dump(res, open(os.path.join(A.out, "result.json"), "w"), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1)); sys.exit(0)

old_fp = (prev_man or {}).get("fingerprint_input") or {}
if old_fp.get("2_project_context") and old_fp["2_project_context"] != fp_input["2_project_context"]:
    o, n = old_fp["2_project_context"], fp_input["2_project_context"]
    for k in ("name", "description", "instructions", "sync_sources", "knowledge_size", "docs", "files"):
        if o["live"].get(k) != n["live"].get(k): changes.append(f"project {k} changed")
    if o.get("docs") != n.get("docs"): changes.append("project doc content changed")
for k, label in (("3_memory", "memory snapshot"), ):
    for x in sorted(set(fp_input[k]) - set(old_fp.get(k, {}))): changes.append(f"{label} added: {x}")
for x in sorted(set(fp_input["4_attachments"]["user_provided"]) - set(old_fp.get("4_attachments", {}).get("user_provided", {}))):
    changes.append(f"attachment preserved: {x}")
if old_fp.get("5_project_files") not in (None, fp_input["5_project_files"]): changes.append("project PDFs changed")
if not prev_fp: changes.insert(0, "first backup")
if not changes: changes.append("backup format or other state changed")
target = "slot-1" if not latest else ("slot-2" if latest["latest_slot"] == "slot-1" else "slot-1")

# ---------------------------------------------------------------- 7. write the backup
def block_md(b):
    t = b.get("type")
    if t == "text": return b.get("text", "")
    if t == "thinking": return "> _(Claude's reasoning — full text kept in the JSON)_"
    if t == "tool_use": return f"> _(Claude used a tool: {b.get('name', '?')})_"
    if t == "tool_result": return "> _(tool result — kept in the JSON)_"
    if t == "document": return f"> _(document: {b.get('title') or 'attached'})_"
    return f"> _({t})_"
def transcript(c, note=""):
    msgs = c["chat_messages"]; kids = collections.Counter(m.get("parent_message_uuid") for m in msgs)
    L = [f"# {c.get('name') or 'Untitled conversation'}", "", f"- Conversation uuid: `{c['uuid']}`",
         f"- Created: {c['created_at']}  ·  Updated: {c['updated_at']}  ·  Messages: {len(msgs)}"] + ([f"- {note}"] if note else []) + [""]
    for m in sorted(msgs, key=lambda m: m["created_at"]):
        who = {"human": "You", "assistant": "Claude"}.get(m["sender"], m["sender"])
        br = "  _(one of several replies to the same message — branch)_" if kids[m.get("parent_message_uuid")] > 1 else ""
        L += [f"## {who} — {m['created_at']}{br}", ""] + ([block_md(b) for b in m.get("content") or []] or [m.get("text", "")]) + [""]
        fl = [f.get("file_name") or "unnamed" for f in (m.get("files") or [])]
        if fl: L += ["Files: " + ", ".join(fl), ""]
    return "\n".join(L)

out["01-conversations/archive.json"] = jdump(archive)
out["01-conversations/current/conversations.json"] = json.dumps(latest_convs, ensure_ascii=False, indent=1).encode()
for c in latest_convs:
    rec = archive["conversations"][c["uuid"]]
    stamp = c["created_at"][:10] + "_" + c["created_at"][11:13] + c["created_at"][14:16]
    note = ("NOT in the newest export (deleted or moved in Claude?) — preserved here" if rec["status"] != "present" else "")
    if len(rec["versions"]) > 1: note += f"{'; ' if note else ''}{len(rec['versions'])} versions kept in archive.json"
    out[f"01-conversations/transcripts/{stamp}_{safe(c.get('name') or 'untitled-' + c['uuid'][:8], 60)}.md"] = transcript(c, note).encode()
    for i, v in enumerate(rec["versions"][:-1], 1):
        out[f"01-conversations/earlier-versions/{stamp}_{safe(c.get('name') or c['uuid'][:8], 50)}_v{i}.md"] = \
            transcript(v["conversation"], f"earlier version {i}, first seen in export of {v['first_seen_export_created_at']}").encode()

out["02-project-context/instructions.md"] = live["instructions"].encode()
out["02-project-context/description.md"] = live["description"].encode()
out["02-project-context/project.json"] = jdump(live_part)
if proj_entry: out["02-project-context/export-project-entry.json"] = jdump(proj_entry)
for k, v in docs.items(): out[f"02-project-context/docs/{k}"] = v
if routines: out["02-project-context/scheduled-tasks/routines.json"] = routines

for k, v in memory_store.items(): out[f"03-memory/snapshots/{k}"] = v
out["03-memory/README.md"] = ("# Memory\n\n" + (f"{len(memory_store)} memory snapshot(s) preserved in snapshots/.\n" if memory_store else
    "No memory snapshot has been supplied. Claude's data export does not contain memory, so memory is only "
    "preserved if you save snapshots yourself.\n") +
    "\nTo add one: in Claude, open Settings > Your Claude > Manage (Your memory), copy the text, save it as "
    "memory-YYYY-MM-DD.md in the memory folder of " + INBOX + ". Or, in a chat inside the project, ask Claude to "
    "'Write out your memories verbatim, exactly as they appear in your memory' — that chat then arrives with your next export.\n").encode()

for k, v in attach_store.items(): out[f"04-attachments/user-provided/{k}"] = v
for k, v in artifacts.items(): out[k] = v
for k, v in claude_written.items(): out[k] = v
out["04-attachments/index.json"] = jdump(index)
idx = ["# Files referenced in conversations", "", "| When | Conversation | File | How | Preserved |", "|---|---|---|---|---|"]
idx += [f"| {x['time'][:16]} | {x['conversation']} | {x['file_name']} | {x['direction']} | {x['preserved'] or '**not yet — add a copy to the attachments folder**'} |" for x in index]
idx += ["", "Claude's data export keeps only the names of files in chats, not their contents.",
        "claude-written-files/ holds the text of every file Claude wrote with its Write tool (last version per path); "
        "later edits Claude made by other means may not be reflected."]
out["04-attachments/INDEX.md"] = "\n".join(idx).encode()

# chronological knowledge archive (deterministic, built only from the preserved data)
events = sorted(((m["created_at"], c, m) for c in latest_convs for m in c["chat_messages"]), key=lambda x: x[0])
K = [f"# Knowledge archive — {live['name']}", "",
     f"Built {A.now} from {len(latest_convs)} conversations / {len(events)} messages. Chronological across all chats. "
     "This is a reconstruction aid: upload it to a new project as knowledge to give Claude the history.", "",
     "## Project instructions", "", live["instructions"], "", "## Project description", "", live["description"], "",
     "## Project knowledge", ""] + [f"- doc: {k}" for k in sorted(docs)] + [f"- file: {p['path']}" for p in pdfs] + \
    ["", "## Timeline of conversations", ""] + \
    [f"- {c['created_at'][:16]} — {c.get('name') or 'untitled'} ({len(c['chat_messages'])} messages)"
     + ("" if archive['conversations'][c['uuid']]['status'] == 'present' else " — not in newest export") for c in latest_convs] + \
    ["", "## Every message in order", ""]
for t, c, m in events:
    who = {"human": "You", "assistant": "Claude"}.get(m["sender"], m["sender"])
    text = "\n\n".join(b.get("text", "") for b in (m.get("content") or []) if b.get("type") == "text" and b.get("text")) or m.get("text", "")
    fl = [f.get("file_name") or "unnamed" for f in (m.get("files") or [])]
    K += [f"### {t[:19]} · {who} · {c.get('name') or 'untitled'}", "", text or "_(no text — tools only)_", ""] + (["Files: " + ", ".join(fl), ""] if fl else [])
out["06-knowledge-archive/KNOWLEDGE_ARCHIVE.md"] = "\n".join(K).encode()
out["06-knowledge-archive/RESTORE_GUIDE.md"] = """# Restoring this project

## Restorable exactly (byte-for-byte)
- Every conversation, every prompt and every Claude response, with timestamps, order and branch structure, as Claude exported them: 01-conversations/archive.json (all versions) and current/conversations.json. Readable copies: transcripts/.
- Project instructions and description: 02-project-context/instructions.md, description.md.
- Project docs: 02-project-context/docs/.
- Project PDFs: 05-project-files/.
- Files you put in the inbox's attachments folder (for example files Claude sent you in chats): 04-attachments/user-provided/.
- Memory snapshots you supplied: 03-memory/snapshots/.
- The text of files Claude wrote with its Write tool: 04-attachments/claude-written-files/.

## Usable only to reconstruct Claude's understanding (cannot be put back as it was)
- Conversations cannot be re-imported into Claude as live chats. To give a new project the history, upload 06-knowledge-archive/KNOWLEDGE_ARCHIVE.md (and the transcripts you need) as project knowledge.
- Project memory cannot be restored automatically; paste a snapshot into memory settings or into project knowledge. Memory imports are experimental.
- Claude has no hidden "understanding" beyond these: instructions, project knowledge, memory and the conversations themselves.

## To rebuild the project
1. Create a new project; paste 02-project-context/instructions.md into its instructions and description.md into its description.
2. Upload the docs (02-project-context/docs/), the PDFs (05-project-files/) and the key files from 04-attachments/user-provided/.
3. Upload 06-knowledge-archive/KNOWLEDGE_ARCHIVE.md as knowledge. Start the first chat by asking Claude to read it (and any continuity or summary documents you keep).
""".encode()

state = {"engine_version": ENGINE_VERSION, "fingerprint": fingerprint, "fingerprint_input": fp_input}
out["state.json"] = jdump(state)
manifest = {"engine_version": ENGINE_VERSION, "created_at": A.now, "slot": target, "state_fingerprint": fingerprint,
            "changes": changes, "flags": flags, "fingerprint_input": fp_input,
            "counts": {"conversations": len(latest_convs), "conversation_versions": sum(len(r["versions"]) for r in archive["conversations"].values()),
                       "messages_current": len(events), "conversations_not_in_newest_export": sum(r["status"] != "present" for r in archive["conversations"].values()),
                       "exports_ingested": len(archive["exports_ingested"]), "memory_snapshots": len(memory_store),
                       "attachments_preserved": len(attach_store), "chat_files_not_preserved": len(missing),
                       "claude_written_files": len(claude_written), "artifact_files": len(artifacts)},
            "newest_export": archive["exports_ingested"][-1] if archive["exports_ingested"] else None,
            "content_sha256": {n: sha(b) for n, b in sorted(out.items())}}
out["MANIFEST.json"] = jdump(manifest)
zpath = os.path.join(A.out, "backup.zip")
with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
    for n in sorted(out):
        zi = zipfile.ZipInfo(n, date_time=(1980, 1, 1, 0, 0, 0)); zi.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(zi, out[n])
zb = open(zpath, "rb").read()
manifest["zip_sha256"], manifest["zip_bytes"] = sha(zb), len(zb)
json.dump(manifest, open(os.path.join(A.out, "MANIFEST.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
json.dump({"latest_slot": target, "latest_fingerprint": fingerprint, "latest_created_at": A.now,
           "previous_slot": latest["latest_slot"] if latest else None,
           "previous_fingerprint": latest["latest_fingerprint"] if latest else None,
           "previous_created_at": latest["latest_created_at"] if latest else None},
          open(os.path.join(A.out, "LATEST.json"), "w"), indent=1)
open(os.path.join(A.out, "empty.zip"), "wb").close()
res = {"engine_version": ENGINE_VERSION, "decision": "CREATE", "target_slot": target, "fingerprint": fingerprint,
       "reason": changes, "flags": flags, "counts": manifest["counts"], "zip_sha256": manifest["zip_sha256"],
       "zip_bytes": len(zb), "entries": len(out)}
json.dump(res, open(os.path.join(A.out, "result.json"), "w"), ensure_ascii=False, indent=1)
print(json.dumps(res, ensure_ascii=False, indent=1))
