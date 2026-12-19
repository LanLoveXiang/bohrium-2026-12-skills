#!/usr/bin/env python3
"""资料库盘点/去重/命名/实际整理:哈希清单、重复组、同名冲突、规范名提案、
可选 --apply-to 把文件复制进整理后目录(不删原件、不覆盖、写操作日志可回滚)。
标准库 only。用法:
  python3 library_audit.py --root /input --out manifest.json
  python3 library_audit.py --root /input --out manifest.json --apply-to /app/output/library
  python3 library_audit.py --self-test
元数据只取文件内可核对文本(txt/md/csv/json 首行/标题、PDF 文件头),不编造作者/年份/DOI。
"""
import argparse, hashlib, json, re, shutil, sys, tempfile
from collections import Counter, defaultdict
from pathlib import Path

TYPE_BY_EXT = {".pdf": "paper_pdf", ".docx": "document", ".doc": "document", ".txt": "text",
               ".md": "text", ".csv": "dataset", ".tsv": "dataset", ".xlsx": "dataset",
               ".json": "metadata", ".bib": "metadata", ".ris": "metadata",
               ".png": "figure", ".jpg": "figure", ".jpeg": "figure", ".tif": "figure",
               ".zip": "archive", ".pptx": "slides"}

def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()

def probe(p):
    """返回 (readable, first_title_line_or_None, note)。损坏/加密/无文本层如实标注。"""
    try:
        head = p.read_bytes()[:8192]
    except OSError as e:
        return False, None, f"unreadable: {e}"
    if p.suffix.lower() == ".pdf":
        if not head.startswith(b"%PDF"):
            return False, None, "pdf_header_invalid(疑损坏或改扩展名)"
        if b"/Encrypt" in head:
            return True, None, "pdf_encrypted_flag_in_header"
        return True, None, "pdf_binary:标题/作者/DOI须用PDF文本工具抽取后核对,本脚本不猜"
    if p.suffix.lower() in (".txt", ".md", ".csv", ".tsv", ".json", ".bib", ".ris"):
        try:
            text = head.decode("utf-8")
        except UnicodeDecodeError:
            try:
                text = head.decode("gb18030")
                return True, next((l.strip() for l in text.splitlines() if l.strip()), None), "decoded_gb18030(原编码非UTF-8)"
            except UnicodeDecodeError:
                return False, None, "decode_failed(疑乱码/二进制)"
        title = next((l.strip().lstrip("# ").strip() for l in text.splitlines() if l.strip()), None)
        return True, (title[:120] if title else None), "text_head"
    return True, None, "binary_not_probed"

def sanitize(stem, limit=80):
    s = re.sub(r"[\\/:*?\"<>|\x00-\x1f]+", "_", stem).strip(" .")
    s = re.sub(r"\s+", "_", s)
    return (s[:limit].rstrip("_") or "untitled")

def audit(root):
    root = Path(root)
    files = sorted(p for p in root.rglob("*") if p.is_file())
    entries, by_hash, by_name = [], defaultdict(list), defaultdict(list)
    for p in files:
        rel = str(p.relative_to(root))
        digest = sha256(p)
        readable, title, note = probe(p)
        e = {"path": rel, "name": p.name, "ext": p.suffix.lower(),
             "type_guess": TYPE_BY_EXT.get(p.suffix.lower(), "other"),
             "size_bytes": p.stat().st_size, "sha256": digest,
             "readable": readable, "probe_note": note, "title_candidate": title,
             "proposed_name": sanitize(p.stem) + p.suffix.lower()}
        entries.append(e); by_hash[digest].append(rel); by_name[p.name.lower()].append(rel)
    dup_groups = [{"sha256": h, "paths": ps, "keep": ps[0], "archive_copies": ps[1:]}
                  for h, ps in sorted(by_hash.items()) if len(ps) > 1]
    name_conflicts = [{"name": n, "paths": ps,
                       "same_content": len({next(e["sha256"] for e in entries if e["path"] == x) for x in ps}) == 1}
                      for n, ps in sorted(by_name.items()) if len(ps) > 1]
    # 提案名冲突:同提案名不同内容加哈希后缀区分,绝不覆盖
    seen = {}
    for e in entries:
        key = e["proposed_name"].lower()
        if key in seen and seen[key] != e["sha256"]:
            stem, dot, ext = e["proposed_name"].rpartition(".")
            e["proposed_name"] = f"{stem}__{e['sha256'][:8]}.{ext}" if dot else f"{e['proposed_name']}__{e['sha256'][:8]}"
            e["name_conflict_resolved_by_hash_suffix"] = True
        seen.setdefault(e["proposed_name"].lower(), e["sha256"])
    return {"root": str(root), "total_files": len(entries),
            "type_counts": dict(Counter(e["type_guess"] for e in entries)),
            "unreadable": [e["path"] for e in entries if not e["readable"]],
            "duplicate_groups": dup_groups, "same_name_conflicts": name_conflicts,
            "entries": entries}

def apply_plan(manifest, root, target):
    """实际复制整理:每份唯一内容一份进 <target>/<type>/<proposed_name>;
    重复副本进 <target>/_duplicates/ 留档不删;目标已存在同哈希跳过(幂等),
    同名不同哈希加后缀。返回操作日志(可据此回滚:删除 copied 目标即可,原件未动)。"""
    root, target = Path(root), Path(target)
    dup_paths = {p for g in manifest["duplicate_groups"] for p in g["archive_copies"]}
    ops = []
    for e in manifest["entries"]:
        sub = "_duplicates" if e["path"] in dup_paths else e["type_guess"]
        dest = target / sub / e["proposed_name"]
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.exists():
            if sha256(dest) == e["sha256"]:
                ops.append({"op": "skip_idempotent", "src": e["path"], "dest": str(dest)}); continue
            stem, dot, ext = dest.name.rpartition(".")
            dest = dest.with_name(f"{stem}__{e['sha256'][:8]}.{ext}" if dot else f"{dest.name}__{e['sha256'][:8]}")
        shutil.copy2(root / e["path"], dest)
        ok = sha256(dest) == e["sha256"]
        ops.append({"op": "copy_duplicate_archive" if sub == "_duplicates" else "copy",
                    "src": e["path"], "dest": str(dest), "sha256": e["sha256"], "verified": ok})
    return ops

def self_test():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "in"; (root / "a").mkdir(parents=True); (root / "b").mkdir()
        (root / "a" / "paper.pdf").write_bytes(b"%PDF-1.4 fake")
        (root / "b" / "paper.pdf").write_bytes(b"%PDF-1.4 fake")          # 重复下载
        (root / "b" / "notes.txt").write_text("# 实验记录标题\n正文", encoding="utf-8")
        (root / "a" / "data.csv").write_text("x,y\n1,2\n", encoding="utf-8")
        (root / "a" / "broken.pdf").write_bytes(b"not a pdf")
        m = audit(root)
        assert m["total_files"] == 5 and len(m["duplicate_groups"]) == 1, m
        assert m["same_name_conflicts"][0]["same_content"] is True, m
        assert "a/broken.pdf" in m["unreadable"], m
        ops = apply_plan(m, root, Path(td) / "out")
        assert all(o.get("verified", True) for o in ops), ops
        assert (Path(td) / "out" / "_duplicates" / "paper.pdf").exists()
        assert (root / "b" / "paper.pdf").exists()  # 原件未删
        ops2 = apply_plan(m, root, Path(td) / "out")  # 幂等重跑
        assert all(o["op"] == "skip_idempotent" for o in ops2), ops2
    print("OK library_audit self-test")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root"); ap.add_argument("--out"); ap.add_argument("--apply-to")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.root:
        ap.error("need --root or --self-test")
    m = audit(a.root)
    if a.apply_to:
        m["operations"] = apply_plan(m, a.root, a.apply_to)
    text = json.dumps(m, ensure_ascii=False, indent=2)
    if a.out:
        Path(a.out).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({k: m[k] for k in ("total_files", "type_counts", "unreadable")},
                     ensure_ascii=False),
          f"duplicate_groups={len(m['duplicate_groups'])}",
          f"operations={len(m.get('operations', []))}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
