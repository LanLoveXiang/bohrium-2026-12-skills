#!/usr/bin/env python3
"""Knowledge-base QA citation checker: every factual sentence must carry a
paragraph citation whose doc/version/paragraph exists, whose quote is a
verbatim substring, and whose numbers/proper names appear in the cited text.
Unsupported sentences are blocked, never silently passed. Stdlib only.
Usage: check_citations.py --input qa.json [--output check.json]
       check_citations.py --inventory DIR [--output inventory.json]
       check_citations.py --self-test
Input: {"knowledge_base":[{"doc_id","current_version",
          "versions":{ver:[{"para_id","text"}]}}],
        "answer_sentences":[{"text","citations":[{"doc_id","version",
          "para_id","quote","historical":bool?}]}],
        "allow_historical": false}
Also accepts flat docs: {"doc_id","version","paragraphs":[...]}.
"""
import argparse, hashlib, json, os, re, stat, sys, tempfile, unicodedata
from pathlib import Path

RULE_VERSION = "kb-qa-citation-v1"
NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|°C|℃|天|年|月|日|小时|分钟|mg|g|kg|ml|L|mm|cm|m)?")
QUOTED_RE = re.compile(r"[「『“\"]([^」』”\"]{2,30})[」』”\"]")


def norm(s):
    s = unicodedata.normalize("NFKC", str(s or ""))
    return re.sub(r"\s+", "", s)


def build_index(kb):
    index, current = {}, {}
    for doc in kb:
        did = doc["doc_id"]
        if "versions" in doc:
            current[did] = doc.get("current_version")
            for ver, paras in doc["versions"].items():
                for p in paras:
                    index[(did, str(ver), p["para_id"])] = p["text"]
        else:
            ver = str(doc.get("version"))
            current[did] = ver
            for p in doc.get("paragraphs", []):
                index[(did, ver, p["para_id"])] = p["text"]
    return index, current


def numbers_in(text):
    return {re.sub(r"\s+", "", m.group(0)) for m in NUM_RE.finditer(str(text))}


def check(data):
    index, current = build_index(data.get("knowledge_base", []))
    allow_hist = bool(data.get("allow_historical"))
    sentences_out, blocked = [], 0
    for i, sent in enumerate(data.get("answer_sentences", []), 1):
        text = sent.get("text", "")
        problems, cited_texts = [], []
        cits = sent.get("citations") or []
        if sent.get("kind") == "transition":
            sentences_out.append({"index": i, "text": text, "status": "skipped_transition",
                                  "problems": []})
            continue
        if not cits:
            problems.append("missing_citation")
        for c in cits:
            key = (c.get("doc_id"), str(c.get("version")), c.get("para_id"))
            if c.get("doc_id") not in current:
                problems.append(f"unknown_doc:{c.get('doc_id')}")
                continue
            if str(c.get("version")) != str(current[c["doc_id"]]) \
                    and not (allow_hist or c.get("historical")):
                problems.append(f"stale_version:{c['doc_id']} cited {c.get('version')} "
                                f"current {current[c['doc_id']]}")
            para = index.get(key)
            if para is None:
                problems.append(f"paragraph_not_found:{key}")
                continue
            cited_texts.append(para)
            quote = c.get("quote") or ""
            if not quote:
                problems.append(f"missing_quote:{key}")
            elif norm(quote) not in norm(para):
                problems.append(f"quote_mismatch:{key}")
        if cited_texts:
            joined = norm(" ".join(cited_texts))
            for num in sorted(numbers_in(text)):
                if norm(num) not in joined:
                    problems.append(f"number_not_in_citation:{num}")
            for name in QUOTED_RE.findall(text):
                if norm(name) not in joined:
                    problems.append(f"quoted_name_not_in_citation:{name}")
        status = "blocked" if problems else "ok"
        blocked += status == "blocked"
        sentences_out.append({"index": i, "text": text, "status": status,
                              "problems": problems, "citations": cits})
    total = len(sentences_out)
    return {"rule_version": RULE_VERSION,
            "status": "pass" if blocked == 0 and total else "blocked",
            "sentences": total, "blocked_sentences": blocked,
            "citation_coverage": (f"{total - blocked}/{total}" if total else "0/0"),
            "details": sentences_out,
            "note": "blocked sentences must be fixed, downgraded to "
                    "'not in knowledge base', or removed with a record"}


def inventory(root):
    """Walk a real file library: path/type/size/permission/sha256/readable
    per file plus same-hash duplicate groups. Read-only; never modifies."""
    root = Path(root)
    files, errors = [], []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            fp = Path(dirpath) / name
            rel = str(fp.relative_to(root))
            rec = {"path": rel, "extension": fp.suffix.lower(),
                   "type": fp.suffix.lower().lstrip(".") or "no_extension"}
            try:
                st = fp.stat()
                rec["size"] = st.st_size
                rec["permission"] = oct(stat.S_IMODE(st.st_mode))
                rec["readable"] = os.access(fp, os.R_OK)
                h = hashlib.sha256()
                with open(fp, "rb") as fh:
                    for chunk in iter(lambda: fh.read(65536), b""):
                        h.update(chunk)
                rec["sha256"] = h.hexdigest()
            except OSError as e:
                rec["readable"] = False
                rec["error"] = f"{type(e).__name__}: {e}"
                errors.append(rel)
            files.append(rec)
    by_hash = {}
    for f in files:
        if f.get("sha256") and f.get("size"):
            by_hash.setdefault(f["sha256"], []).append(f["path"])
    dup = [{"sha256": h, "paths": ps} for h, ps in sorted(by_hash.items())
           if len(ps) > 1]
    return {"rule_version": RULE_VERSION, "root": str(root),
            "file_count": len(files), "files": files,
            "duplicate_groups": dup, "unreadable": errors,
            "note": "same sha256 = duplicate copies (alias); same title "
                    "with different sha256 = different versions, keep both"}


def self_test():
    p = Path(__file__).resolve().parent.parent / "examples" / "input.json"
    data = json.loads(p.read_text(encoding="utf-8"))
    res = check(data)
    assert res["status"] == "blocked" and res["blocked_sentences"] == 2, res
    d = res["details"]
    assert d[0]["status"] == "ok"
    assert any(x.startswith("stale_version") for x in d[1]["problems"])
    assert d[2]["problems"] == ["missing_citation"]
    # fabricated quote and invented number are caught
    bad = json.loads(json.dumps(data))
    bad["answer_sentences"] = [
        {"text": "样品应在 99°C 保存。", "citations": [
            {"doc_id": "手册A", "version": "v3", "para_id": "P-001",
             "quote": "样品应在 99°C 保存"}]}]
    r2 = check(bad)
    probs = r2["details"][0]["problems"]
    assert any(x.startswith("quote_mismatch") for x in probs), probs
    assert any(x.startswith("number_not_in_citation") for x in probs), probs
    # clean answer passes
    good = json.loads(json.dumps(data))
    good["answer_sentences"] = good["answer_sentences"][:1]
    assert check(good)["status"] == "pass"
    with tempfile.TemporaryDirectory() as td:
        Path(td, "a.txt").write_text("same", encoding="utf-8")
        Path(td, "sub").mkdir()
        Path(td, "sub", "b.txt").write_text("same", encoding="utf-8")
        Path(td, "c.md").write_text("other", encoding="utf-8")
        inv = inventory(td)
        assert inv["file_count"] == 3 and len(inv["duplicate_groups"]) == 1, inv
        assert inv["duplicate_groups"][0]["paths"] == ["a.txt", "sub/b.txt"]
        assert all(f["sha256"] and f["permission"] for f in inv["files"])
    print("OK check_citations self-test")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--inventory")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if a.inventory:
        res = inventory(a.inventory)
        if a.output:
            Path(a.output).write_text(json.dumps(res, ensure_ascii=False,
                                                  indent=2), encoding="utf-8")
        print(json.dumps({k: res[k] for k in ("file_count", "unreadable")},
                         ensure_ascii=False))
        print(f"duplicate_groups={len(res['duplicate_groups'])}")
        return 0
    if not a.input:
        ap.error("need --input or --inventory")
    res = check(json.loads(Path(a.input).read_text(encoding="utf-8")))
    if a.output:
        Path(a.output).write_text(json.dumps(res, ensure_ascii=False, indent=2),
                                   encoding="utf-8")
    print(json.dumps({k: res[k] for k in ("status", "sentences",
                                          "blocked_sentences", "citation_coverage")},
                     ensure_ascii=False))
    return 0 if res["status"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())
