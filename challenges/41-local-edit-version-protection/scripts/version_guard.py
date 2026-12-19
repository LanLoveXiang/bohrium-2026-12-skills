#!/usr/bin/env python3
"""局部修改的版本保护工具（纯标准库）：哈希清单 / 前后 diff / 未改区域一致性验证。

子命令:
  manifest --root DIR [--files a.svg,b.md] --out manifest.json
      对文件逐个记录 sha256、字节数、行数（文本文件），生成不可抵赖的改前清单。
  compare --before before.json --after after.json --allowed fig1.svg,notes.md --out report.json
      allowed 之外任何文件哈希变化/新增/删除都判为越界修改（violation）。
  region-check --before-file old.svg --after-file new.svg --allowed-ranges 10-14,30-30
      allowed-ranges 为改前文件的 1 起行号区间；区间外的连续文本段必须在改后文件中
      逐字、按序完整出现，否则判未改区域被动过。输出 unified diff 摘要与变更行号。
原则: 只读校验，永不改写被保护文件；哈希不一致只报告不自动恢复（恢复须人工确认版本）。
"""
import argparse, difflib, hashlib, json, sys
from pathlib import Path

RULE_VERSION = "version-guard-1.0"


def file_entry(p: Path, rel: str):
    data = p.read_bytes()
    entry = {"path": rel, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    try:
        entry["lines"] = data.decode("utf-8").count("\n") + (0 if data.endswith(b"\n") or not data else 1)
    except UnicodeDecodeError:
        entry["lines"] = None  # 非文本只记哈希，不做行级判断
    return entry


def build_manifest(root, files=None):
    root = Path(root)
    if files:
        paths = [root / f for f in files]
        rels = list(files)
    else:
        paths = sorted(p for p in root.rglob("*") if p.is_file())
        rels = [str(p.relative_to(root)) for p in paths]
    entries = []
    for p, rel in zip(paths, rels):
        if not p.is_file():
            entries.append({"path": rel, "missing": True})
        else:
            entries.append(file_entry(p, rel))
    return {"rule_version": RULE_VERSION, "root": str(root), "files": entries}


def compare(before, after, allowed):
    b = {e["path"]: e for e in before["files"]}
    a = {e["path"]: e for e in after["files"]}
    allowed = set(allowed)
    changed, added, removed, violations = [], [], [], []
    for path in sorted(set(b) | set(a)):
        if path not in b:
            added.append(path)
            if path not in allowed:
                violations.append({"path": path, "kind": "unexpected_added"})
        elif path not in a:
            removed.append(path)
            if path not in allowed:
                violations.append({"path": path, "kind": "unexpected_removed"})
        elif b[path].get("sha256") != a[path].get("sha256"):
            changed.append({"path": path, "before_sha256": b[path].get("sha256"),
                            "after_sha256": a[path].get("sha256"),
                            "before_bytes": b[path].get("bytes"),
                            "after_bytes": a[path].get("bytes")})
            if path not in allowed:
                violations.append({"path": path, "kind": "changed_outside_allowed"})
    return {"rule_version": RULE_VERSION, "allowed": sorted(allowed),
            "changed": changed, "added": added, "removed": removed,
            "violations": violations, "protected_ok": not violations}


def parse_ranges(spec):
    ranges = []
    for part in (spec or "").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            s, e = part.split("-", 1)
            ranges.append((int(s), int(e)))
        else:
            ranges.append((int(part), int(part)))
    return sorted(ranges)


def region_check(before_text, after_text, ranges):
    """区间外文本段须在改后逐字按序出现；同时给出 diff 变更行。"""
    blines = before_text.splitlines(keepends=True)
    protected_segments, cur = [], []
    allowed_lines = set()
    for s, e in ranges:
        allowed_lines.update(range(s, e + 1))
    for i, line in enumerate(blines, start=1):
        if i in allowed_lines:
            if cur:
                protected_segments.append("".join(cur)); cur = []
        else:
            cur.append(line)
    if cur:
        protected_segments.append("".join(cur))
    pos, broken = 0, []
    for idx, seg in enumerate(protected_segments):
        found = after_text.find(seg, pos)
        if found < 0:
            broken.append({"segment": idx, "preview": seg[:80].replace("\n", "\\n"),
                           "note": "未改区域文本在改后文件中找不到逐字对应，可能被顺带改动或重排"})
        else:
            pos = found + len(seg)
    diff = list(difflib.unified_diff(before_text.splitlines(), after_text.splitlines(),
                                     fromfile="before", tofile="after", lineterm=""))
    changed_before, changed_after = [], []
    sm = difflib.SequenceMatcher(a=before_text.splitlines(), b=after_text.splitlines())
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != "equal":
            changed_before.extend(range(i1 + 1, i2 + 1))
            changed_after.extend(range(j1 + 1, j2 + 1))
    outside = [ln for ln in changed_before if ln not in allowed_lines]
    return {"rule_version": RULE_VERSION, "allowed_ranges": [list(r) for r in ranges],
            "protected_segments": len(protected_segments), "broken_segments": broken,
            "changed_before_lines": changed_before, "changed_after_lines": changed_after,
            "changed_outside_allowed": outside,
            "protected_ok": not broken and not outside,
            "diff": diff[:400], "diff_truncated": len(diff) > 400}


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "fig1.svg").write_text("<svg>\n<text>old</text>\n</svg>\n", encoding="utf-8")
        (root / "fig2.svg").write_text("<svg>keep</svg>\n", encoding="utf-8")
        before = build_manifest(root)
        assert len(before["files"]) == 2
        assert all(len(e["sha256"]) == 64 for e in before["files"])
        (root / "fig1.svg").write_text("<svg>\n<text>new</text>\n</svg>\n", encoding="utf-8")
        after = build_manifest(root)
        rep = compare(before, after, allowed=["fig1.svg"])
        assert rep["protected_ok"] and [c["path"] for c in rep["changed"]] == ["fig1.svg"]
        (root / "fig2.svg").write_text("<svg>tampered</svg>\n", encoding="utf-8")
        rep2 = compare(before, build_manifest(root), allowed=["fig1.svg"])
        assert not rep2["protected_ok"]
        assert rep2["violations"][0]["path"] == "fig2.svg"
    old = "l1\nl2\nTARGET old\nl4\nl5\n"
    new = "l1\nl2\nTARGET new\nl4\nl5\n"
    rc = region_check(old, new, [(3, 3)])
    assert rc["protected_ok"] and rc["changed_before_lines"] == [3], rc
    rc2 = region_check(old, new.replace("l5", "l5!"), [(3, 3)])
    assert not rc2["protected_ok"] and rc2["changed_outside_allowed"] == [5]
    assert parse_ranges("10-14,30") == [(10, 14), (30, 30)]
    print("version_guard self-test OK")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd")
    m = sub.add_parser("manifest"); m.add_argument("--root", required=True)
    m.add_argument("--files", default=""); m.add_argument("--out", required=True)
    c = sub.add_parser("compare"); c.add_argument("--before", required=True)
    c.add_argument("--after", required=True); c.add_argument("--allowed", default="")
    c.add_argument("--out", required=True)
    r = sub.add_parser("region-check"); r.add_argument("--before-file", required=True)
    r.add_argument("--after-file", required=True); r.add_argument("--allowed-ranges", default="")
    r.add_argument("--out", default="")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.cmd == "manifest":
        files = [f.strip() for f in a.files.split(",") if f.strip()] or None
        man = build_manifest(a.root, files)
        Path(a.out).write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"files": len(man["files"])}))
    elif a.cmd == "compare":
        before = json.loads(Path(a.before).read_text(encoding="utf-8"))
        after = json.loads(Path(a.after).read_text(encoding="utf-8"))
        allowed = [f.strip() for f in a.allowed.split(",") if f.strip()]
        rep = compare(before, after, allowed)
        Path(a.out).write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"protected_ok": rep["protected_ok"],
                          "violations": len(rep["violations"])}))
        sys.exit(0 if rep["protected_ok"] else 2)
    elif a.cmd == "region-check":
        rep = region_check(Path(a.before_file).read_text(encoding="utf-8"),
                           Path(a.after_file).read_text(encoding="utf-8"),
                           parse_ranges(a.allowed_ranges))
        text = json.dumps(rep, ensure_ascii=False, indent=2)
        if a.out:
            Path(a.out).write_text(text, encoding="utf-8")
        print(json.dumps({"protected_ok": rep["protected_ok"],
                          "changed_outside_allowed": rep["changed_outside_allowed"]}))
        sys.exit(0 if rep["protected_ok"] else 2)
    else:
        ap.error("subcommand required (or --self-test)")


if __name__ == "__main__":
    main()
