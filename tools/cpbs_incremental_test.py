"""Claude Project Backup System — incremental chat-history test: baseline backup + a real second export -> candidate backup.

Usage: python3 -I incremental_test.py BASELINE_ZIP CANDIDATE_ZIP EXPORT2_DIR [ROTATED_ZIP]
Read-only. Prints before/after counts and PASS/FAIL per requirement; exit 0 only if all pass.
ROTATED_ZIP (optional): a further backup built from CANDIDATE (simulating the overwrite of the
baseline's slot) — proves the cumulative archive survives rotation.
"""
import hashlib, json, os, re, sys, zipfile

base_zip, cand_zip, exp2 = sys.argv[1:4]
rot_zip = sys.argv[4] if len(sys.argv) > 4 else None
sha = lambda b: hashlib.sha256(b).hexdigest()
canon = lambda o: json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
R = []
def check(name, ok, detail=""):
    R.append(bool(ok)); print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f" — {detail}" if detail else ""))
def archive(z): return json.loads(zipfile.ZipFile(z).read("01-conversations/archive.json"))
def stats(a):
    convs = a["conversations"]
    msgs = {(u, m["uuid"]): canon(m) for u, r in convs.items() for v in r["versions"] for m in v["conversation"]["chat_messages"]}
    cur = sum(len(r["versions"][-1]["conversation"]["chat_messages"]) for r in convs.values())
    return {"conversations": len(convs), "versions": sum(len(r["versions"]) for r in convs.values()),
            "messages_current": cur, "distinct_messages_all_versions": len(msgs),
            "missing_from_newest_export": sum(r["status"] != "present" for r in convs.values()),
            "exports_ingested": len(a["exports_ingested"])}, msgs

A0, A1 = archive(base_zip), archive(cand_zip)
s0, m0 = stats(A0); s1, m1 = stats(A1)
e2 = {}
for f in sorted(os.listdir(exp2)):
    if re.match(r"conversations-\d{3}( \(\d+\))?\.zip$", f):
        with zipfile.ZipFile(os.path.join(exp2, f)) as z:
            for n in z.namelist():
                if n.endswith(".json"): e2.update({c["uuid"]: c for c in json.loads(z.read(n))})
e2_msgs = sum(len(c["chat_messages"]) for c in e2.values())
print("BEFORE (current verified backup):", json.dumps(s0))
print(f"SECOND EXPORT: {len(e2)} conversations, {e2_msgs} messages")
print("AFTER  (test backup):           ", json.dumps(s1), "\n")

old_ids, new_ids = set(A0["conversations"]), set(e2)
added, gone = new_ids - old_ids, old_ids - new_ids
latest0 = {u: r["versions"][-1] for u, r in A0["conversations"].items()}
modified = {u for u in old_ids & new_ids if latest0[u]["hash"] != A1["conversations"][u]["versions"][-1]["hash"]}
unchanged = (old_ids & new_ids) - modified
def title(u):
    r = A1["conversations"].get(u) or A0["conversations"].get(u) or {"versions": [{"conversation": e2.get(u, {})}]}
    return r["versions"][-1]["conversation"].get("name") or f"untitled-{u[:8]}"

# 1 first-export conversations intact
intact = all(any(v["hash"] == latest0[u]["hash"] and canon(v["conversation"]) == canon(latest0[u]["conversation"])
                 for v in A1["conversations"].get(u, {}).get("versions", [])) for u in old_ids)
check("1. Every conversation from the first export is intact, byte-for-byte", intact, f"{len(old_ids)} conversations")
# 2 new conversations added
check("2. New conversations from the second export added", all(u in A1["conversations"] and
      canon(A1["conversations"][u]["versions"][-1]["conversation"]) == canon(e2[u]) for u in added),
      f"{len(added)} new: " + ", ".join(title(u) for u in sorted(added)) if added else "none in this export")
# 3 modified conversations keep previous versions
mod_ok = all(len(A1["conversations"][u]["versions"]) >= 2 and
             canon(A1["conversations"][u]["versions"][-2]["conversation"]) == canon(latest0[u]["conversation"]) and
             canon(A1["conversations"][u]["versions"][-1]["conversation"]) == canon(e2[u]) for u in modified)
details = []
for u in sorted(modified):
    o = {m["uuid"] for m in latest0[u]["conversation"]["chat_messages"]}; n = {m["uuid"] for m in e2[u]["chat_messages"]}
    details.append(f"{title(u)}: {len(o)}→{len(n)} messages (+{len(n - o)}, −{len(o - n)})")
check("3. Modified conversations: new version stored, previous version kept", mod_ok,
      "; ".join(details) if details else "none in this export")
check("   Unchanged conversations did not get a new version",
      all(len(A1["conversations"][u]["versions"]) == len(A0["conversations"][u]["versions"]) for u in unchanged), f"{len(unchanged)} unchanged")
# 4 deleted conversations retained and marked
check("4. Conversations missing from the second export retained and marked", all(
      u in A1["conversations"] and A1["conversations"][u]["status"] != "present" for u in gone),
      f"{len(gone)} missing: " + ", ".join(title(u) for u in sorted(gone)) if gone else "none in this export")
# 5 no message lost
lost = [k for k in m0 if m1.get(k) != m0[k]]
check("5. No historical message, prompt or response lost or altered", not lost,
      (f"{len(m0)} messages before, all present in the test backup ({len(m1)} distinct messages across all versions)"
       if not lost else f"{len(lost)} of {len(m0)} earlier messages missing or altered"))
check("   Every message of the second export is in the test backup",
      all((u, m["uuid"]) in m1 and m1[(u, m["uuid"])] == canon(m) for u, c in e2.items() for m in c["chat_messages"]), f"{e2_msgs} messages")
# 6 rotation keeps the cumulative archive
if rot_zip:
    A2 = archive(rot_zip); s2, m2 = stats(A2)
    check("6. After rotation (baseline's slot overwritten) the cumulative archive is complete",
          all(m2.get(k) == v for k, v in {**m0, **m1}.items()) and
          all({x["hash"] for x in r["versions"]} <= {x["hash"] for x in A2["conversations"][u]["versions"]}
              for a in (A0, A1) for u, r in a["conversations"].items()),
          f"third backup holds {s2['conversations']} conversations, {s2['versions']} versions, {s2['distinct_messages_all_versions']} distinct messages")
print(f"\n{sum(R)}/{len(R)} checks passed"); sys.exit(0 if all(R) else 1)
