#!/usr/bin/env python3
"""Research library audit: naming, version chains, duplicate hashes, archive advice.
Read-only: never deletes, moves or renames anything. Stdlib only.
Usage:
  audit_library.py --input files.json [--output audit.json] [--markdown audit.md]
  audit_library.py --scan DIR [--output audit.json] [--markdown audit.md]
  audit_library.py --self-test
Input JSON: {"files":[{"path":str,"size":int,"sha256":str?,"modified":iso?}]}
"""
import argparse, hashlib, json, re, sys
from collections import Counter, defaultdict
from pathlib import Path

RULE_VERSION = "library-audit-v1"
AMBIGUOUS = ["final", "最终版", "终稿", "定稿", "new", "最新", "副本", "copy"]
TEMP_PREFIX = ("~$",)
TEMP_EXT = {".tmp", ".part", ".crdownload"}
TEMP_NAMES = {".ds_store", "thumbs.db"}
DATE_RE = re.compile(r"^(\d{4})[-_]?(\d{2})[-_]?(\d{2})")
VERSION_RE = re.compile(r"[_\- ]?v(\d+)(?:\.(\d+))?\b", re.I)
COPY_RE = re.compile(r"\s*\(\d+\)\s*$|[-_ ]副本$|[-_ ]copy$", re.I)


def stem_of(path):
    name = Path(path).name
    return name[: -len(Path(name).suffix)] if Path(name).suffix else name


def extract_version(stem):
    m = VERSION_RE.search(stem)
    if not m:
        return None
    return (int(m.group(1)), int(m.group(2) or 0))


def normalize_stem(stem):
    s = DATE_RE.sub("", stem)
    s = VERSION_RE.sub("", s)
    s = COPY_RE.sub("", s)
    for w in AMBIGUOUS:
        s = re.sub(re.escape(w), "", s, flags=re.I)
    s = re.sub(r"[\s_\-]+", "", s).lower()
    return s


def naming_issues(path):
    name = Path(path).name
    stem, ext = stem_of(path), Path(name).suffix
    issues = []
    if not DATE_RE.match(stem):
        issues.append("missing_date")
    if extract_version(stem) is None:
        issues.append("missing_version")
    low = stem.lower()
    if any(w in low for w in AMBIGUOUS) or COPY_RE.search(stem):
        issues.append("ambiguous_token")
    if re.search(r"[#%&{}]", name):
        issues.append("risky_symbol")
    if " " in stem and ("_" in stem or "-" in stem):
        issues.append("inconsistent_separator")
    if ext and ext != ext.lower():
        issues.append("ext_case")
    return issues


def is_temp(path):
    name = Path(path).name
    return (name.startswith(TEMP_PREFIX) or Path(name).suffix.lower() in TEMP_EXT
            or name.lower() in TEMP_NAMES)


def suggest_name(f, version_hint):
    stem, ext = stem_of(f["path"]), Path(f["path"]).suffix.lower()
    s = COPY_RE.sub("", stem)
    for w in AMBIGUOUS:
        s = re.sub(re.escape(w), "", s, flags=re.I)
    s = re.sub(r"[\s\-]+", "_", s).strip("_")
    if not DATE_RE.match(s):
        mod = str(f.get("modified") or "")[:10]
        date = mod if re.match(r"\d{4}-\d{2}-\d{2}", mod) else "undated"
        s = f"{date}_{s}"
    if extract_version(s) is None and version_hint:
        s = f"{s}_v{version_hint:02d}"
    return s + ext


def audit(files):
    rows = []
    for f in files:
        rows.append({**f, "stem": stem_of(f["path"]),
                     "norm_stem": normalize_stem(stem_of(f["path"])),
                     "version": extract_version(stem_of(f["path"])),
                     "issues": naming_issues(f["path"]),
                     "is_temp": is_temp(f["path"])})
    # duplicate groups by hash (L1) and suspected (L2: same size+norm stem, no hash)
    by_hash = defaultdict(list)
    for r in rows:
        if r.get("sha256"):
            by_hash[r["sha256"]].append(r)
    dup_groups, redundant_bytes = [], 0
    keep_candidate = {}
    for h, grp in sorted(by_hash.items()):
        if len(grp) < 2:
            continue
        ranked = sorted(grp, key=lambda r: (r["is_temp"], len(r["issues"]),
                                             len(r["path"])))
        keep = ranked[0]
        keep_candidate[h] = keep["path"]
        redundant = sum(int(r.get("size") or 0) for r in grp) - int(keep.get("size") or 0)
        redundant_bytes += redundant
        dup_groups.append({"sha256": h, "files": [r["path"] for r in grp],
                           "keep_candidate": keep["path"],
                           "redundant_bytes": redundant, "level": "L1_byte_identical"})
    suspected = []
    by_key = defaultdict(list)
    for r in rows:
        if not r.get("sha256"):
            by_key[(r["norm_stem"], r.get("size"))].append(r)
    for (stem, size), grp in sorted(by_key.items(), key=lambda kv: str(kv[0])):
        if len(grp) > 1 and size:
            suspected.append({"norm_stem": stem, "size": size,
                              "files": [r["path"] for r in grp],
                              "level": "L2_suspected_no_hash"})
    # version chains
    by_stem = defaultdict(list)
    for r in rows:
        if r["norm_stem"] and not r["is_temp"]:
            by_stem[r["norm_stem"]].append(r)
    chains, conflicts = [], []
    for stem, grp in sorted(by_stem.items()):
        versions = [r for r in grp if r["version"]]
        if len(grp) < 2 or not versions:
            continue
        ordered = sorted(grp, key=lambda r: (r["version"] or (0, 0),
                                             str(r.get("modified") or "")))
        latest = ordered[-1]
        chain = {"norm_stem": stem,
                 "files": [{"path": r["path"], "version": r["version"],
                            "modified": r.get("modified")} for r in ordered],
                 "suspected_latest": latest["path"]}
        # conflict: highest version not the most recently modified
        timed = [r for r in grp if r.get("modified")]
        if timed:
            newest = max(timed, key=lambda r: str(r["modified"]))
            if newest["path"] != latest["path"] and newest["version"] and latest["version"]:
                chain["conflict"] = ("highest version is not most recently modified: "
                                     f"{latest['path']} vs {newest['path']}")
                conflicts.append(chain["conflict"])
        same_ver = Counter(r["version"] for r in versions)
        forked = [v for v, c in same_ver.items() if c > 1]
        if forked:
            hashes = {r.get("sha256") for r in versions if r["version"] in forked}
            if len(hashes) > 1:
                chain["conflict"] = chain.get("conflict", "") + " same version, different hash (forked)"
                conflicts.append(f"{stem}: same version different hash")
        chains.append(chain)
    # disposition per file
    existing_names = Counter(Path(r["path"]).name for r in rows)
    suggested_seen = Counter()
    table = []
    for r in rows:
        reasons = []
        if r["is_temp"]:
            disp = "临时文件候选"; reasons.append("temp/lock file pattern")
        elif r.get("sha256") in keep_candidate and keep_candidate[r["sha256"]] != r["path"]:
            disp = "归档候选"; reasons.append("byte-identical duplicate of keep candidate")
        elif any(r["path"] in s["files"] for s in suspected):
            disp = "待人工确认"; reasons.append("suspected duplicate without hash")
        elif r["issues"]:
            disp = "改名建议"; reasons.append("naming: " + ",".join(r["issues"]))
        else:
            disp = "保留"; reasons.append("naming ok, no duplicate")
        sugg = None
        if disp == "改名建议":
            hint = (r["version"][0] if r["version"] else 1)
            sugg = suggest_name(r, hint)
            suggested_seen[sugg] += 1
            if existing_names.get(sugg) or suggested_seen[sugg] > 1:
                sugg = sugg.rsplit(".", 1)[0] + f"_{chr(96 + suggested_seen[sugg] + 1)}." + sugg.rsplit(".", 1)[1] \
                    if "." in sugg else sugg + "_b"
                reasons.append("suggested name collided; suffix added")
        table.append({"path": r["path"], "size": r.get("size"),
                      "sha256": r.get("sha256"), "modified": r.get("modified"),
                      "issues": r["issues"], "disposition": disp,
                      "suggested_name": sugg, "reasons": reasons})
    counts = Counter(t["disposition"] for t in table)
    assert sum(counts.values()) == len(files), "disposition counts must close"
    return {"rule_version": RULE_VERSION, "total_files": len(files),
            "total_bytes": sum(int(f.get("size") or 0) for f in files),
            "duplicate_groups": dup_groups, "suspected_duplicates": suspected,
            "version_chains": chains, "version_conflicts": conflicts,
            "redundant_bytes": redundant_bytes,
            "disposition_counts": dict(counts), "table": table,
            "note": "advice only; no file was deleted, moved or renamed"}


def scan_dir(root):
    files = []
    for p in sorted(Path(root).rglob("*")):
        if p.is_file() and not p.is_symlink():
            h = hashlib.sha256()
            with p.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    h.update(chunk)
            st = p.stat()
            files.append({"path": str(p.relative_to(root)), "size": st.st_size,
                          "sha256": h.hexdigest(),
                          "modified": __import__("datetime").datetime.fromtimestamp(
                              st.st_mtime).isoformat(timespec="seconds")})
    return files


def to_markdown(res):
    lines = ["# 资料库审计建议表（只建议，不删改）", "",
             f"文件总数 {res['total_files']}，重复组 {len(res['duplicate_groups'])}，"
             f"冗余字节 {res['redundant_bytes']}，处置计数 {res['disposition_counts']}", "",
             "| 路径 | 处置 | 命名问题 | 建议新名 | 理由 |", "|---|---|---|---|---|"]
    for t in res["table"]:
        lines.append(f"| {t['path']} | {t['disposition']} | {','.join(t['issues']) or '-'} "
                     f"| {t['suggested_name'] or '-'} | {'; '.join(t['reasons'])} |")
    if res["version_conflicts"]:
        lines += ["", "## 版本冲突"] + [f"- {c}" for c in res["version_conflicts"]]
    return "\n".join(lines) + "\n"


def self_test():
    files = [
        {"path": "papers/Zhang2024.pdf", "size": 100, "sha256": "a" * 64, "modified": "2026-01-05T10:00:00"},
        {"path": "dl/Zhang2024 (1).pdf", "size": 100, "sha256": "a" * 64, "modified": "2026-02-01T10:00:00"},
        {"path": "稿件/论文final.docx", "size": 50, "sha256": "b" * 64, "modified": "2026-03-02T10:00:00"},
        {"path": "数据/2026-03-01_循环_v01.xlsx", "size": 10, "sha256": "c" * 64, "modified": "2026-03-01T10:00:00"},
        {"path": "数据/2026-03-05_循环_v02.xlsx", "size": 12, "sha256": "d" * 64, "modified": "2026-03-05T10:00:00"},
        {"path": "稿件/~$论文final.docx", "size": 1, "sha256": "e" * 64, "modified": "2026-03-02T10:01:00"},
    ]
    res = audit(files)
    assert res["total_files"] == 6
    assert len(res["duplicate_groups"]) == 1 and res["redundant_bytes"] == 100
    assert res["duplicate_groups"][0]["keep_candidate"] == "papers/Zhang2024.pdf"
    disp = {t["path"]: t["disposition"] for t in res["table"]}
    assert disp["dl/Zhang2024 (1).pdf"] == "归档候选"
    assert disp["稿件/~$论文final.docx"] == "临时文件候选"
    assert sum(res["disposition_counts"].values()) == 6
    assert any(c["suspected_latest"].endswith("v02.xlsx") for c in res["version_chains"])
    # conflict: v02 older than v01
    bad = [dict(files[3], modified="2026-04-01T10:00:00"), files[4]]
    assert audit(bad)["version_conflicts"], "version/time conflict must be flagged"
    # no-hash suspected duplicates are never L1
    nohash = [{"path": "a/x.pdf", "size": 9}, {"path": "b/x.pdf", "size": 9}]
    r2 = audit(nohash)
    assert not r2["duplicate_groups"] and r2["suspected_duplicates"]
    print("OK audit_library self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--scan")
    ap.add_argument("--output"); ap.add_argument("--markdown")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if a.scan:
        files = scan_dir(a.scan)
    elif a.input:
        data = json.loads(Path(a.input).read_text(encoding="utf-8"))
        files = data["files"] if isinstance(data, dict) else data
    else:
        ap.error("need --input or --scan")
    res = audit(files)
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    if a.markdown:
        Path(a.markdown).write_text(to_markdown(res), encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("total_files", "disposition_counts",
                                          "redundant_bytes")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
