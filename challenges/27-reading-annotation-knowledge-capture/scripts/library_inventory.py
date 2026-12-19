#!/usr/bin/env python3
"""Actual document-library inventory, annotation extraction, index & search.

Stdlib only (PDF/docx extraction uses pypdf/PyPDF2/fitz if present, else is
reported as unavailable -- never fabricated). Walks a real input directory:
- inventory: rel path, size, sha256, mtime, permission bits, readable, ext,
  directory hierarchy; zero-byte / unreadable / corrupt-header flags;
- duplicates & aliases: same sha256 under different names = duplicate/alias
  group; version groups by filename with _v2/(1)/-copy/date suffixes stripped;
- metadata sidecars (.json/.yaml/.yml/.csv) parsed for keys; version notes
  (files whose name/text mention version/版本/修订) listed, not assumed;
- text extraction txt/md/csv/json/html/docx(xml)/pdf(if lib) with line
  locators; annotations: markdown ==highlight==, html <mark>, PDF /Annots;
- inverted index (Latin words + CJK bigrams) -> index.json; --query searches
  it and returns ranked hits with file + line/page locator + snippet, so
  search questions are answered from evidence, not memory;
- recovery: rebuilding index.json from the inventory is the recovery op for
  a missing/corrupt index; every operation is appended to operations_log.
Outputs in --out-dir: inventory.json, annotations_extracted.json, index.json,
search_results.json (when queries given), operations_log.json.
Usage: library_inventory.py --input-dir /input --out-dir /app/output
       [--query "..."]... [--queries-file queries.json] | --self-test
"""
import argparse, csv, hashlib, html, io, json, os, re, stat, sys, zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

RULE_VERSION = "library-inventory-1.0"
TEXT_EXT = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".html", ".htm", ".tex"}
VERSION_SUFFIX = re.compile(
    r"([_\-\s]v\d+|[_\-\s]version\d*|\s*\(\d+\)|[_\-\s]copy|[_\-\s]副本|"
    r"[_\-\s]\d{4}[-_]\d{2}[-_]\d{2}|[_\-\s]final|[_\-\s]修订\d*)$", re.I)


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def tokens(text):
    text = str(text).lower()
    out = re.findall(r"[a-z0-9][a-z0-9\-]{1,}", text)
    for run in re.findall(r"[一-鿿]{2,}", text):
        out += [run[i:i + 2] for i in range(len(run) - 1)] + [run]
    return out


def extract_pdf(p):
    """Return (pages_text, annotations, status). Never fabricates."""
    try:
        try:
            from pypdf import PdfReader
        except ImportError:
            from PyPDF2 import PdfReader
    except ImportError:
        try:
            import fitz
        except ImportError:
            return [], [], "pdf_extraction_unavailable_no_library"
        doc = fitz.open(str(p))
        pages, anns = [], []
        for i, page in enumerate(doc, 1):
            pages.append(page.get_text())
            for a in page.annots() or []:
                info = a.info or {}
                anns.append({"page": i, "type": str(a.type), "rect": list(a.rect),
                             "content": info.get("content", ""), "title": info.get("title", "")})
        return pages, anns, "ok_fitz"
    reader = PdfReader(str(p))
    if reader.is_encrypted:
        return [], [], "pdf_encrypted"
    pages, anns = [], []
    for i, page in enumerate(reader.pages, 1):
        pages.append(page.extract_text() or "")
        for ref in page.get("/Annots") or []:
            obj = ref.get_object()
            anns.append({"page": i, "type": str(obj.get("/Subtype", "")),
                         "rect": [float(x) for x in obj.get("/Rect", [])],
                         "content": str(obj.get("/Contents", "") or ""),
                         "quadpoints": [float(x) for x in obj.get("/QuadPoints", [])]})
    return pages, anns, "ok_pypdf"


def extract_docx(p):
    with zipfile.ZipFile(p) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    xml = re.sub(r"</w:p>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def inventory(input_dir, out_dir, queries):
    input_dir, out_dir = Path(input_dir), Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ops = [{"op": "inventory_start", "input_dir": str(input_dir),
            "at": datetime.now(timezone.utc).isoformat()}]
    files, annotations, index = [], [], defaultdict(list)
    doc_text = {}
    for p in sorted(q for q in input_dir.rglob("*") if q.is_file()):
        rel = str(p.relative_to(input_dir))
        st = p.stat()
        rec = {"path": rel, "dir": str(Path(rel).parent), "ext": p.suffix.lower(),
               "size": st.st_size,
               "mtime": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
               "permissions": oct(stat.S_IMODE(st.st_mode)),
               "readable": os.access(p, os.R_OK), "sha256": None, "flags": []}
        if st.st_size == 0:
            rec["flags"].append("zero_byte")
        if not rec["readable"]:
            rec["flags"].append("permission_denied")
            files.append(rec)
            continue
        try:
            rec["sha256"] = sha256(p)
        except OSError as e:
            rec["flags"].append(f"hash_failed:{e}")
        text, pages = "", []
        try:
            if rec["ext"] in TEXT_EXT:
                raw = p.read_bytes()
                try:
                    text = raw.decode("utf-8")
                except UnicodeDecodeError:
                    text = raw.decode("utf-8", "replace")
                    rec["flags"].append("decode_replacements_utf8")
                if rec["ext"] in (".html", ".htm"):
                    for m in re.finditer(r"<mark[^>]*>(.*?)</mark>", text, re.S | re.I):
                        annotations.append({"source": rel, "kind": "html_mark",
                                            "excerpt": html.unescape(re.sub(r"<[^>]+>", "", m.group(1))),
                                            "locator": f"char:{m.start()}"})
                    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
                if rec["ext"] == ".md":
                    for m in re.finditer(r"==(.+?)==", text, re.S):
                        line = text[:m.start()].count("\n") + 1
                        annotations.append({"source": rel, "kind": "md_highlight",
                                            "excerpt": m.group(1).strip(),
                                            "locator": f"line:{line}"})
                if rec["ext"] == ".json":
                    try:
                        rec["metadata_keys"] = sorted(json.loads(text).keys()) \
                            if isinstance(json.loads(text), dict) else ["<list>"]
                    except Exception:
                        rec["flags"].append("corrupt_json")
                if rec["ext"] == ".csv":
                    rec["metadata_keys"] = next(csv.reader(io.StringIO(text)), [])
            elif rec["ext"] == ".pdf":
                if not p.read_bytes()[:5].startswith(b"%PDF"):
                    rec["flags"].append("corrupt_pdf_header")
                pages, anns, status = extract_pdf(p)
                rec["extraction_status"] = status
                rec["page_count"] = len(pages)
                if pages and not any(t.strip() for t in pages):
                    rec["flags"].append("no_text_layer_possibly_scan_ocr_needed")
                text = "\n".join(pages)
                for a in anns:
                    annotations.append({"source": rel, "kind": "pdf_annotation", **a})
            elif rec["ext"] == ".docx":
                text = extract_docx(p)
                rec["extraction_status"] = "ok_docx_xml"
            else:
                rec["extraction_status"] = "not_extracted_binary_or_unknown"
        except Exception as e:  # corrupt/encrypted/etc: record, keep going
            rec["flags"].append(f"extraction_failed:{type(e).__name__}:{e}")
        rec["text_chars"] = len(text)
        if text:
            doc_text[rel] = text
            for tok in set(tokens(text)):
                index[tok].append(rel)
        stem = VERSION_SUFFIX.sub("", p.stem).strip().lower()
        rec["version_group_key"] = stem + rec["ext"]
        if re.search(r"version|版本|修订|changelog", rel, re.I) or \
                re.search(r"version note|版本说明|修订记录", text[:2000], re.I):
            rec["is_version_note_candidate"] = True
        files.append(rec)

    by_hash = defaultdict(list)
    for f in files:
        if f["sha256"]:
            by_hash[f["sha256"]].append(f["path"])
    duplicates = [{"sha256": h, "paths": ps, "kind": "duplicate_or_alias_same_content"}
                  for h, ps in by_hash.items() if len(ps) > 1]
    by_group = defaultdict(list)
    for f in files:
        by_group[f["version_group_key"]].append(f["path"])
    version_groups = [{"group": g, "paths": ps} for g, ps in by_group.items() if len(ps) > 1]

    results = []
    for q in queries:
        qt = tokens(q)
        scores = Counter()
        for t in qt:
            for rel in index.get(t, []):
                scores[rel] += 1
        hits = []
        for rel, score in scores.most_common(10):
            text = doc_text.get(rel, "")
            pos = min([text.lower().find(t) for t in qt if text.lower().find(t) >= 0]
                      or [0])
            hits.append({"path": rel, "score": score,
                         "locator": f"line:{text[:pos].count(chr(10)) + 1}",
                         "snippet": text[max(0, pos - 80):pos + 160].replace("\n", " ")})
        results.append({"query": q, "hits": hits,
                        "status": "hits" if hits else "no_hit_do_not_fabricate_answer"})
        ops.append({"op": "search", "query": q, "hit_count": len(hits)})

    inv = {"rule_version": RULE_VERSION, "input_dir": str(input_dir),
           "file_count": len(files), "files": files,
           "duplicate_alias_groups": duplicates, "version_groups": version_groups,
           "version_note_candidates": [f["path"] for f in files
                                       if f.get("is_version_note_candidate")],
           "flagged": [{"path": f["path"], "flags": f["flags"]}
                       for f in files if f["flags"]],
           "annotation_count": len(annotations),
           "indexed_documents": sorted(doc_text), "index_terms": len(index)}
    ops.append({"op": "index_rebuilt", "terms": len(index),
                "documents": len(doc_text),
                "note": "recovery op for missing/corrupt index: rebuild from inventory"})
    (out_dir / "inventory.json").write_text(json.dumps(inv, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "annotations_extracted.json").write_text(
        json.dumps(annotations, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "index.json").write_text(
        json.dumps({"rule_version": RULE_VERSION, "terms": dict(index)},
                   ensure_ascii=False), encoding="utf-8")
    if queries:
        (out_dir / "search_results.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / "operations_log.json").write_text(
        json.dumps(ops, ensure_ascii=False, indent=2), encoding="utf-8")
    return inv, results


def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        src, out = Path(td) / "lib", Path(td) / "out"
        (src / "papers").mkdir(parents=True)
        (src / "papers" / "note_v1.md").write_text(
            "# 批注\n==信度是指测量结果的一致性== 重要\n版本说明 v1\n", encoding="utf-8")
        (src / "papers" / "note_v2.md").write_text(
            "# 批注\n信度与效度的区别需要查证。\n", encoding="utf-8")
        (src / "alias_copy.md").write_text(
            (src / "papers" / "note_v1.md").read_text(encoding="utf-8"), encoding="utf-8")
        (src / "empty.txt").write_text("", encoding="utf-8")
        (src / "meta.json").write_text('{"title":"x","version":"2"}', encoding="utf-8")
        inv, res = inventory(src, out, ["信度 一致性", "不存在的术语xyz"])
        assert inv["file_count"] == 5
        assert inv["duplicate_alias_groups"], inv
        assert any("note" in g["group"] for g in inv["version_groups"]), inv["version_groups"]
        assert inv["annotation_count"] >= 1
        assert any(f["path"] == "empty.txt" for f in inv["flagged"])
        assert res[0]["hits"] and res[0]["hits"][0]["locator"].startswith("line:")
        assert res[1]["status"].startswith("no_hit")
        for name in ("inventory.json", "index.json", "search_results.json",
                     "operations_log.json", "annotations_extracted.json"):
            assert (out / name).stat().st_size > 0, name
    print("library_inventory self-test OK")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input-dir"); ap.add_argument("--out-dir", default="/app/output")
    ap.add_argument("--query", action="append", default=[])
    ap.add_argument("--queries-file")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); sys.exit(0)
    if not a.input_dir:
        ap.error("need --input-dir")
    queries = list(a.query)
    if a.queries_file:
        data = json.loads(Path(a.queries_file).read_text(encoding="utf-8"))
        queries += data if isinstance(data, list) else data.get("queries", [])
    inv, _ = inventory(a.input_dir, a.out_dir, queries)
    print(json.dumps({"files": inv["file_count"], "annotations": inv["annotation_count"],
                      "duplicate_groups": len(inv["duplicate_alias_groups"]),
                      "version_groups": len(inv["version_groups"]),
                      "flagged": len(inv["flagged"])}, ensure_ascii=False))
