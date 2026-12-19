#!/usr/bin/env python3
"""术语库七件套结构与关联校验：terms/pending/sources/evidence/changes/run-log。
标准库 only。用法:
  python3 terminology_package_check.py --package /app/output
  python3 terminology_package_check.py --input bundle.json   # {terms:[],pending:[],...}
  python3 terminology_package_check.py --self-test
校验：稳定 ID 唯一、collected 条目字段与证据关联、证据引文/位置/阅读范围、
来源去重（同 DOI/同标题不同入口）、pending 原因分类、changes 引用与前后值、
孤儿证据/来源。结构通过不等于学术核验通过。"""
import argparse, json, os, re, sys
from collections import defaultdict

PENDING_REASONS = {"missing", "unread", "access_failed", "concept_mismatch",
                   "insufficient_evidence", "conflicting_sources", "needs_expert"}
TERM_REQUIRED = ["id", "zh", "en", "subdomain", "definition", "usage_boundary",
                 "aliases", "evidence_ids", "collection_status"]
EVIDENCE_REQUIRED = ["id", "source_id", "quote", "locator", "reading_scope", "term_ids"]
SOURCE_REQUIRED = ["id", "title", "identifier", "language", "access_status"]


def norm(s):
    return re.sub(r"[\s\-_]+", " ", str(s or "").strip().lower())


def check(bundle):
    terms = bundle.get("terms", []) or []
    pending = bundle.get("pending", []) or []
    sources = bundle.get("sources", []) or []
    evidence = bundle.get("evidence", []) or []
    changes = bundle.get("changes", []) or []
    errors, warnings = [], []

    def ids(items, label):
        seen, dup = set(), []
        for it in items:
            i = it.get("id")
            if not i:
                errors.append(f"{label} 存在缺 id 条目: {str(it)[:80]}")
            elif i in seen:
                dup.append(i)
            seen.add(i)
        if dup:
            errors.append(f"{label} id 重复: {sorted(set(dup))}")
        return seen

    term_ids = ids(terms, "terms"); pend_ids = ids(pending, "pending")
    src_ids = ids(sources, "sources"); ev_ids = ids(evidence, "evidence")
    ids(changes, "changes")
    overlap = term_ids & pend_ids
    if overlap:
        errors.append(f"同一 id 同时在 terms 与 pending: {sorted(overlap)}（状态须唯一）")

    # 来源去重：同 identifier(DOI 等) 或同规范化标题 = 同一论文不同入口，不得重复计数
    by_ident, by_title = defaultdict(list), defaultdict(list)
    for s in sources:
        for f in SOURCE_REQUIRED:
            if f not in s or (isinstance(s.get(f), str) and not s[f].strip()):
                errors.append(f"sources[{s.get('id')}] 缺字段 {f}")
        if s.get("identifier"):
            by_ident[norm(s["identifier"])].append(s["id"])
        if s.get("title"):
            by_title[norm(s["title"])].append(s["id"])
    for k, v in list(by_ident.items()) + list(by_title.items()):
        if len(v) > 1:
            errors.append(f"疑似同一来源重复登记 {v}（键: {k[:60]}）：合并为一条并在 changes 记录去向，不得重复计数")

    ev_by_id = {e.get("id"): e for e in evidence}
    referenced_ev, referenced_src = set(), set()
    for e in evidence:
        for f in EVIDENCE_REQUIRED:
            if f not in e or (isinstance(e.get(f), str) and not e[f].strip()):
                errors.append(f"evidence[{e.get('id')}] 缺字段 {f}（引文/位置/阅读范围缺一不可）")
        if e.get("source_id") not in src_ids:
            errors.append(f"evidence[{e.get('id')}] source_id={e.get('source_id')} 不在 sources 中")
        else:
            referenced_src.add(e["source_id"])
        for t in e.get("term_ids", []) or []:
            if t not in term_ids and t not in pend_ids:
                errors.append(f"evidence[{e.get('id')}] term_ids 含未知条目 {t}")
        q = str(e.get("quote", ""))
        if q and len(q) > 300:
            warnings.append(f"evidence[{e.get('id')}] 引文 {len(q)} 字偏长：只保留短引文")

    zh_en_seen = {}
    for t in terms:
        for f in TERM_REQUIRED:
            if f not in t:
                errors.append(f"terms[{t.get('id')}] 缺字段 {f}")
        for f in ("zh", "en", "definition", "usage_boundary"):
            if f in t and not str(t.get(f, "")).strip():
                errors.append(f"terms[{t.get('id')}] 字段 {f} 为空")
        status = t.get("collection_status")
        if status not in ("collected", "draft"):
            errors.append(f"terms[{t.get('id')}] collection_status={status} 非法（collected/draft；评审状态另记 review_status）")
        evs = t.get("evidence_ids") or []
        if status == "collected" and not evs:
            errors.append(f"terms[{t.get('id')}] collected 但无 evidence_ids：无证据不得收录，应移入 pending")
        for ev in evs:
            if ev not in ev_ids:
                errors.append(f"terms[{t.get('id')}] evidence_ids 含未知证据 {ev}")
            else:
                referenced_ev.add(ev)
                if t.get("id") not in (ev_by_id[ev].get("term_ids") or []):
                    warnings.append(f"terms[{t.get('id')}] 与 evidence[{ev}] 关联单向：补齐双向 term_ids")
        key = (norm(t.get("zh")), norm(t.get("en")))
        if key in zh_en_seen:
            errors.append(f"terms 中英完全重复: {t.get('id')} 与 {zh_en_seen[key]}（合并并记录去向）")
        zh_en_seen[key] = t.get("id")

    # 同中异英 / 同英异中：警告级，须有裁决记录（aliases 或 changes）
    zh2en, en2zh = defaultdict(set), defaultdict(set)
    for t in terms:
        if t.get("zh") and t.get("en"):
            zh2en[norm(t["zh"])].add(norm(t["en"])); en2zh[norm(t["en"])].add(norm(t["zh"]))
    for zh, ens in zh2en.items():
        if len(ens) > 1:
            warnings.append(f"同中异英「{zh}」→{sorted(ens)}：选首选、余入 aliases 并注语境，或拆条目")
    for en, zhs in en2zh.items():
        if len(zhs) > 1:
            warnings.append(f"同英异中「{en}」→{sorted(zhs)}：辨同义/异概念，异概念拆条目加限定")

    for p in pending:
        if not str(p.get("zh", "")).strip() and not str(p.get("en", "")).strip():
            errors.append(f"pending[{p.get('id')}] 中英文皆空")
        reason = p.get("reason")
        if reason not in PENDING_REASONS:
            errors.append(f"pending[{p.get('id')}] reason={reason} 非法，须为 {sorted(PENDING_REASONS)}")
        if not str(p.get("reason_detail", "")).strip():
            errors.append(f"pending[{p.get('id')}] 缺 reason_detail（说明缺什么、下一步补证动作）")
        for ev in p.get("evidence_ids") or []:
            if ev not in ev_ids:
                errors.append(f"pending[{p.get('id')}] evidence_ids 含未知证据 {ev}")
            else:
                referenced_ev.add(ev)

    known_ids = term_ids | pend_ids | src_ids | ev_ids
    for c in changes:
        for f in ("id", "action", "target_id", "reason"):
            if not str(c.get(f, "")).strip():
                errors.append(f"changes[{c.get('id')}] 缺字段 {f}")
        if c.get("action") in ("revise", "merge", "remove", "move_to_pending", "promote") \
                and "before" not in c:
            errors.append(f"changes[{c.get('id')}] action={c.get('action')} 缺 before（修改前值）")
        if c.get("action") in ("add", "revise", "merge", "promote") and "after" not in c:
            errors.append(f"changes[{c.get('id')}] action={c.get('action')} 缺 after（修改后值/合并去向）")
        tgt = c.get("target_id")
        if tgt and tgt not in known_ids and not str(tgt).startswith("new:"):
            warnings.append(f"changes[{c.get('id')}] target_id={tgt} 不在现表（若已合并/删除须在 after 注明去向）")

    orphan_ev = sorted(ev_ids - referenced_ev)
    if orphan_ev:
        warnings.append(f"孤儿证据（未被任何条目引用）: {orphan_ev}")
    orphan_src = sorted(src_ids - referenced_src)
    if orphan_src:
        warnings.append(f"未被证据引用的来源: {orphan_src}（确认是否实际阅读，未读标 unread）")

    return {"counts": {"terms": len(terms), "pending": len(pending), "sources": len(sources),
                       "evidence": len(evidence), "changes": len(changes),
                       "collected": sum(1 for t in terms if t.get("collection_status") == "collected")},
            "errors": errors, "warnings": warnings,
            "structure_ok": not errors,
            "note": "结构检查通过不能等同于学术核验通过；collected 为整理者收录，评审状态单独记录。"}


def load_package(path):
    bundle = {}
    for name in ("terms", "pending", "sources", "evidence", "changes", "run-log"):
        fp = os.path.join(path, name + ".json")
        if not os.path.exists(fp):
            bundle[name] = None
            continue
        with open(fp, encoding="utf-8") as f:
            data = json.load(f)
        bundle[name] = data.get(name.replace("-", "_"), data) if isinstance(data, dict) else data
    missing = [n for n, v in bundle.items() if v is None]
    bundle = {k: (v if v is not None else []) for k, v in bundle.items()}
    return bundle, missing


def self_test():
    good = {
        "terms": [{"id": "T001", "zh": "比表面积", "en": "specific surface area",
                   "subdomain": "孔结构表征", "definition": "单位质量材料的表面积",
                   "usage_boundary": "须注明测定方法与模型", "aliases": ["SSA"],
                   "evidence_ids": ["E001"], "collection_status": "collected"}],
        "pending": [{"id": "P001", "zh": "回滞环", "en": "hysteresis loop",
                     "reason": "access_failed", "reason_detail": "目标文献全文未取得，待补证",
                     "evidence_ids": []}],
        "sources": [{"id": "S001", "title": "示例文献（自造）", "identifier": "10.0000/demo",
                     "language": "zh", "access_status": "read"}],
        "evidence": [{"id": "E001", "source_id": "S001", "quote": "比表面积为……",
                      "locator": "第2节第1段", "reading_scope": "摘要与第2节",
                      "term_ids": ["T001"]}],
        "changes": [{"id": "C001", "action": "add", "target_id": "T001",
                     "reason": "C02 建表新增", "after": {"zh": "比表面积"}}]}
    r = check(good)
    assert r["structure_ok"], r["errors"]
    bad = json.loads(json.dumps(good))
    bad["terms"][0]["evidence_ids"] = []
    bad["sources"].append({"id": "S002", "title": "示例文献（自造）", "identifier": "10.0000/demo",
                           "language": "en", "access_status": "read"})
    bad["pending"][0]["reason"] = "unknown_reason"
    r2 = check(bad)
    assert not r2["structure_ok"] and len(r2["errors"]) >= 3, r2["errors"]
    print("OK terminology_package_check self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--package"); ap.add_argument("--input")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.package:
        bundle, missing = load_package(a.package)
        out = check(bundle)
        if missing:
            out["errors"] = [f"缺必交文件: {m}.json" for m in missing] + out["errors"]
            out["structure_ok"] = False
        summary = os.path.join(a.package, "summary.md")
        if not os.path.exists(summary):
            out["errors"].append("缺必交文件: summary.md"); out["structure_ok"] = False
    elif a.input:
        with open(a.input, encoding="utf-8") as f:
            out = check(json.load(f))
    else:
        ap.error("需要 --package / --input / --self-test")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if not out["structure_ok"]:
        sys.exit(2)


if __name__ == "__main__":
    main()
