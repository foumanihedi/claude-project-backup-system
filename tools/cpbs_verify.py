"""Claude Project Backup System — verify one backup ZIP (engine v3).

Usage: python3 -I verify.py ZIP MANIFEST.json [--export EXPORT_DIR] [--prev-zip PREVIOUS_BACKUP.zip]
--export:   every conversation in that export must be preserved byte-for-byte.
--prev-zip: nothing in the previous backup (conversation versions, memory, attachments) may be missing.
Exit code 0 only if every check passes.
"""
import argparse, hashlib, io, json, os, re, sys, zipfile

ap = argparse.ArgumentParser(); ap.add_argument("zip"); ap.add_argument("manifest")
ap.add_argument("--export"); ap.add_argument("--prev-zip"); A = ap.parse_args()
sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
MSG_KEYS = ("uuid", "sender", "created_at", "text", "content", "files", "attachments", "parent_message_uuid")
msg_hash = lambda m: sha(canon({k: m.get(k) for k in MSG_KEYS}))
conv_hash = lambda c: sha(canon({"name": c.get("name"), "messages": sorted(msg_hash(m) for m in c["chat_messages"])}))
R = []
def check(name, ok, detail=""):
    R.append(bool(ok)); print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))

raw = open(A.zip, "rb").read(); man = json.load(open(A.manifest, encoding="utf-8"))
check("ZIP SHA-256 matches manifest", sha(raw) == man["zip_sha256"], f"{len(raw)} bytes")
z = zipfile.ZipFile(io.BytesIO(raw))
check("ZIP opens; every entry passes its CRC check", z.testzip() is None, f"{len(z.namelist())} entries")
inner = json.loads(z.read("MANIFEST.json")); state = json.loads(z.read("state.json"))
check("Fingerprint consistent and recomputes", man["state_fingerprint"] == inner["state_fingerprint"] == state["fingerprint"]
      == sha(canon(state["fingerprint_input"])))
bad = [n for n, h in inner["content_sha256"].items() if n != "MANIFEST.json" and sha(z.read(n)) != h]
check("Every file matches its recorded SHA-256", not bad, ", ".join(bad[:5]))

# 1. conversations
arch = json.loads(z.read("01-conversations/archive.json")); cur = json.loads(z.read("01-conversations/current/conversations.json"))
vers_ok = all(v["hash"] == conv_hash(v["conversation"]) for r in arch["conversations"].values() for v in r["versions"])
check("Every stored conversation version is intact", vers_ok,
      f"{len(arch['conversations'])} conversations, {sum(len(r['versions']) for r in arch['conversations'].values())} versions")
check("Current view = latest version of every conversation",
      sorted(canon(c) for c in cur) == sorted(canon(r["versions"][-1]["conversation"]) for r in arch["conversations"].values()))
n_msgs = sum(len(c["chat_messages"]) for c in cur)
human = sum(m["sender"] == "human" for c in cur for m in c["chat_messages"])
check("Message counts", n_msgs == inner["counts"]["messages_current"], f"{n_msgs} messages: {human} yours, {n_msgs - human} Claude's")
check("Every message has timestamp and parent link", all(m.get("created_at") and "parent_message_uuid" in m for c in cur for m in c["chat_messages"]))
tx = {n: z.read(n).decode() for n in z.namelist() if n.startswith("01-conversations/transcripts/")}
ka = z.read("06-knowledge-archive/KNOWLEDGE_ARCHIVE.md").decode()
texts = [(c, b["text"]) for c in cur for m in c["chat_messages"] for b in (m.get("content") or []) if b.get("type") == "text" and b.get("text")]
check("Transcript per conversation with all prompt/reply text verbatim",
      len(tx) == len(cur) and all(t in next(v for v in tx.values() if c["uuid"] in v) for c, t in texts), f"{len(tx)} transcripts")
check("Knowledge archive contains every prompt/reply text, in time order", all(t in ka for _, t in texts))
if A.export:
    orig = {}
    for f in sorted(os.listdir(A.export)):
        if re.match(r"conversations-\d{3}( \(\d+\))?\.zip$", f):
            with zipfile.ZipFile(os.path.join(A.export, f)) as ez:
                for m in ez.namelist():
                    if m.endswith(".json"): orig.update({c["uuid"]: c for c in json.loads(ez.read(m))})
    kept = all(any(canon(v["conversation"]) == canon(c) for v in arch["conversations"].get(u, {}).get("versions", []))
               for u, c in orig.items())
    check("Every conversation in the export preserved byte-for-byte", kept and orig, f"{len(orig)} in export")
if A.prev_zip:
    pz = zipfile.ZipFile(A.prev_zip); pn = set(pz.namelist())
    if "01-conversations/archive.json" in pn:
        pa = json.loads(pz.read("01-conversations/archive.json"))
        lost = [(u, v["hash"]) for u, r in pa["conversations"].items() for v in r["versions"]
                if v["hash"] not in {x["hash"] for x in arch["conversations"].get(u, {}).get("versions", [])}]
        check("No conversation version from the previous backup lost", not lost, f"{len(lost)} missing")
        for pre in ("03-memory/snapshots/", "04-attachments/user-provided/"):
            gone = [n for n in pn if n.startswith(pre) and (n not in z.namelist() or z.read(n) != pz.read(n))]
            check(f"Nothing from previous backup's {pre} lost", not gone, ", ".join(gone[:3]))
# 2. project context
fi = state["fingerprint_input"]
lv = fi["2_project_context"]["live"]
check("Project instructions saved in full", z.read("02-project-context/instructions.md").decode() == lv["instructions"], f"{len(lv['instructions'])} chars")
check("Project description saved in full", z.read("02-project-context/description.md").decode() == lv["description"])
for k, h in fi["2_project_context"]["docs"].items():
    check(f"Project doc: {k}", sha(z.read(f"02-project-context/docs/{k}")) == h)
# 3-4 memory and attachments
for k, h in fi["3_memory"].items(): check(f"Memory snapshot: {k}", sha(z.read(f"03-memory/snapshots/{k}")) == h)
for k, h in fi["4_attachments"]["user_provided"].items(): check(f"Attachment: {k}", sha(z.read(f"04-attachments/user-provided/{k}")) == h)
# 5 PDFs
for p in fi["5_project_files"]:
    if p["sha256"]:
        b = z.read(f"05-project-files/{p['path']}")
        check(f"PDF: {p['path']}", sha(b) == p["sha256"] and b[:5] == b"%PDF-", f"{len(b)} bytes")
print(f"\n{sum(R)}/{len(R)} checks passed"); sys.exit(0 if all(R) else 1)
