#!/usr/bin/env python3
"""Build a claim-alignment matrix across documents and detect conflicts.

Stdlib only. Input JSON schema:
{
  "documents": [{"id": "D1", "title": str, "year": int}],
  "numeric_tolerance": 0.05,          // 相对差阈值，缺省 0.05
  "claims": [{"claim_id": "C1", "topic": str, "statement": str,
              "positions": [{"doc_id": "D1",
                             "stance": "support|oppose|mixed|not_addressed",
                             "value": num, "unit": str,
                             "locator": "p.3, Table 2", "quote": str,
                             "conditions": str}]}]
}
Outputs JSON report (matrix + conflicts + coverage) to stdout or --out,
and optionally a Markdown matrix via --md.
Usage: python3 build_alignment_matrix.py input.json [--out r.json] [--md matrix.md]
       python3 build_alignment_matrix.py --self-test
"""
import argparse, json, sys
from collections import Counter, defaultdict

STANCES = {"support", "oppose", "mixed", "not_addressed"}
STANCE_MARK = {"support": "支持", "oppose": "反对", "mixed": "混合/有条件",
               "not_addressed": "未涉及"}


def issue(level, code, locator, message):
    return {"level": level, "code": code, "locator": locator, "message": message}


def build(doc):
    issues, conflicts = [], []
    if not isinstance(doc, dict):
        return {"ok": False, "issues": [issue("error", "not_object", "$", "输入必须是 JSON 对象")],
                "matrix": [], "conflicts": [], "coverage": {}}
    documents = doc.get("documents") or []
    doc_ids = [str(d.get("id")) for d in documents if isinstance(d, dict) and d.get("id")]
    if len(documents) < 2:
        issues.append(issue("error", "too_few_documents", "$.documents",
                            "多文档整合至少需要 2 篇文档"))
    for did, n in Counter(doc_ids).items():
        if n > 1:
            issues.append(issue("error", "duplicate_document", "$.documents",
                                f"文档 id 重复: {did}"))
    tol = doc.get("numeric_tolerance", 0.05)
    if not isinstance(tol, (int, float)) or tol < 0:
        issues.append(issue("error", "bad_tolerance", "$.numeric_tolerance",
                            f"numeric_tolerance 无效: {tol!r}")); tol = 0.05

    claims = doc.get("claims") or []
    if not claims:
        issues.append(issue("error", "no_claims", "$.claims", "无主张条目"))
    matrix, coverage = [], {d: Counter() for d in doc_ids}
    seen_claims = Counter()
    for ci, claim in enumerate(claims):
        loc = f"claims[{ci}]"
        if not isinstance(claim, dict):
            issues.append(issue("error", "claim_not_object", loc, "主张条目不是对象")); continue
        cid = claim.get("claim_id") or loc
        seen_claims[str(cid)] += 1
        if not (claim.get("statement") or "").strip():
            issues.append(issue("error", "claim_no_statement", str(cid), "主张缺 statement"))
        if not (claim.get("topic") or "").strip():
            issues.append(issue("warning", "claim_no_topic", str(cid), "主张缺 topic，无法按主题归组"))
        row = {"claim_id": cid, "topic": claim.get("topic"),
               "statement": claim.get("statement"), "cells": {}}
        positions = claim.get("positions") or []
        seen_docs = Counter()
        numeric = []   # (doc_id, value, unit, conditions)
        stances = defaultdict(list)
        for pos in positions:
            if not isinstance(pos, dict):
                issues.append(issue("error", "position_not_object", str(cid), "立场条目不是对象")); continue
            did = str(pos.get("doc_id"))
            seen_docs[did] += 1
            if did not in doc_ids:
                issues.append(issue("error", "unknown_document", str(cid),
                                    f"立场引用了未声明的文档: {did}")); continue
            stance = pos.get("stance")
            if stance not in STANCES:
                issues.append(issue("error", "bad_stance", str(cid),
                                    f"{did} 立场无效: {stance!r}，应为 {sorted(STANCES)}")); continue
            coverage[did][stance] += 1
            stances[stance].append(did)
            # 轻量警告:数值/条件完整性(只警告不改值)
            if isinstance(pos.get("value"), (int, float)):
                if stance == "not_addressed":
                    issues.append(issue("warning", "not_addressed_with_value", str(cid),
                                        f"{did} 标 not_addressed 却带数值 {pos['value']}:"
                                        "确认是未涉及还是漏登记立场,该值不参与数值比较"))
                else:
                    if not str(pos.get("unit") or "").strip():
                        issues.append(issue("warning", "value_no_unit", str(cid),
                                            f"{did} 数值缺单位:单位随值记录,无单位不进定量合成"))
                    if not str(pos.get("conditions") or "").strip():
                        issues.append(issue("warning", "value_no_conditions", str(cid),
                                            f"{did} 数值缺条件:条件(样本/口径/预算等)随值记录"))
            if stance == "mixed" and not str(pos.get("conditions") or "").strip():
                issues.append(issue("warning", "mixed_no_conditions", str(cid),
                                    f"{did} mixed 缺条件:mixed 必须写清有条件支持的条件"))
            if stance != "not_addressed":
                if not (pos.get("locator") or "").strip():
                    issues.append(issue("error", "position_no_locator", str(cid),
                                        f"{did} 对该主张的立场缺定位（页/表/段），不可核验"))
                if not (pos.get("quote") or "").strip():
                    issues.append(issue("warning", "position_no_quote", str(cid),
                                        f"{did} 立场缺原文摘录，复核时需回原文"))
            row["cells"][did] = {"stance": stance, "value": pos.get("value"),
                                 "unit": pos.get("unit"), "conditions": pos.get("conditions"),
                                 "source_document_id": did,
                                 "paragraph_id": pos.get("paragraph_id"),
                                 "locator": pos.get("locator"),
                                 "quote": pos.get("quote")}
            if stance != "not_addressed" and isinstance(pos.get("value"), (int, float)):
                numeric.append((did, pos["value"], pos.get("unit"), pos.get("conditions")))
        for did, n in seen_docs.items():
            if n > 1:
                issues.append(issue("error", "duplicate_position", str(cid),
                                    f"文档 {did} 对同一主张有 {n} 条立场，须先合并"))
        for did in doc_ids:
            if did not in row["cells"]:
                issues.append(issue("warning", "missing_cell", str(cid),
                                    f"文档 {did} 对该主张无记录：须显式标 not_addressed，"
                                    "空白会被误读为默认同意"))
                row["cells"][did] = {"stance": "not_addressed", "value": None,
                                     "unit": None, "conditions": None,
                                     "source_document_id": did, "paragraph_id": None,
                                     "locator": None, "quote": None,
                                     "inferred_missing": True}
        if stances.get("support") and stances.get("oppose"):
            conflicts.append({"claim_id": cid, "type": "stance_conflict",
                              "support": stances["support"], "oppose": stances["oppose"],
                              "mixed": stances.get("mixed", []),
                              "note": "立场直接冲突：整合结论须呈现分歧并比较条件/方法，"
                                      "不得只报多数意见"})
        units = {u for _, _, u, _ in numeric if u}
        if len(units) > 1:
            conflicts.append({"claim_id": cid, "type": "unit_mismatch",
                              "units": sorted(units),
                              "note": "数值单位不一致，换算并注明换算式后再比较"})
        elif len(numeric) >= 2:
            vals = [(d, v) for d, v, _, _ in numeric]
            lo, hi = min(vals, key=lambda t: t[1]), max(vals, key=lambda t: t[1])
            base = max(abs(lo[1]), abs(hi[1]))
            rel = abs(hi[1] - lo[1]) / base if base else 0.0
            if rel > tol:
                conds = {d: c for d, _, _, c in numeric}
                conflicts.append({"claim_id": cid, "type": "numeric_divergence",
                                  "min": {"doc_id": lo[0], "value": lo[1]},
                                  "max": {"doc_id": hi[0], "value": hi[1]},
                                  "relative_difference": round(rel, 4),
                                  "tolerance": tol, "conditions": conds,
                                  "note": "数值分歧超阈值：先核对条件（温度/样本/口径）"
                                          "再判断是真冲突还是条件不同"})
        matrix.append(row)
    for cid, n in seen_claims.items():
        if n > 1:
            issues.append(issue("error", "duplicate_claim", "$.claims", f"claim_id 重复: {cid}"))
    errors = [i for i in issues if i["level"] == "error"]
    return {"ok": not errors, "documents": doc_ids,
            "counts": {"documents": len(doc_ids), "claims": len(matrix),
                       "conflicts": len(conflicts),
                       "errors": len(errors), "warnings": len(issues) - len(errors)},
            "matrix": matrix, "conflicts": conflicts, "issues": issues,
            "coverage": {d: dict(c) for d, c in coverage.items()}}


def _cell_text(c, doc_id):
    """五段格式:值+单位|条件|source_document_id|paragraph_id/定位|原文片段。"""
    def clean(x):
        return str(x).replace("|", "／").replace("\n", " ").strip() if x not in (None, "") else "—"
    stance = STANCE_MARK.get(c.get("stance"), "?")
    if c.get("stance") == "not_addressed" and c.get("value") is None:
        seg1 = f"{stance}（未报告）"
    elif c.get("value") is not None:
        seg1 = f"{stance} {c['value']}{c.get('unit') or ''}"
    else:
        seg1 = stance
    # paragraph_id 缺失时用页/表/图定位,绝不编造 paragraph_id
    loc = c.get("paragraph_id") or c.get("locator")
    return "｜".join([clean(seg1), clean(c.get("conditions")),
                      clean(c.get("source_document_id") or doc_id),
                      clean(loc), clean(c.get("quote"))])


def to_markdown(report):
    docs = report["documents"]
    lines = ["单元格五段格式：值（单位）｜条件｜source_document_id｜paragraph_id/定位｜原文片段", "",
             "| 主张 | 主题 | " + " | ".join(docs) + " |",
             "|---|---|" + "---|" * len(docs)]
    for row in report["matrix"]:
        cells = [_cell_text(row["cells"].get(d, {}), d) for d in docs]
        stmt = (row.get("statement") or "").replace("|", "／")
        lines.append(f"| {row['claim_id']}: {stmt} | {row.get('topic') or ''} | "
                     + " | ".join(cells) + " |")
    if report["conflicts"]:
        lines += ["", "## 冲突清单", ""]
        for c in report["conflicts"]:
            lines.append(f"- {c['claim_id']} [{c['type']}] {c['note']}")
    return "\n".join(lines) + "\n"


def self_test():
    doc = {"documents": [{"id": "D1"}, {"id": "D2"}, {"id": "D3"}],
           "numeric_tolerance": 0.05,
           "claims": [
               {"claim_id": "C1", "topic": "产率", "statement": "退火提高产率",
                "positions": [
                    {"doc_id": "D1", "stance": "support", "value": 87.5, "unit": "%",
                     "locator": "p.3", "quote": "q", "conditions": "450°C"},
                    {"doc_id": "D2", "stance": "oppose", "value": 61.0, "unit": "%",
                     "locator": "Table 2", "quote": "q", "conditions": "300°C"},
                    {"doc_id": "D3", "stance": "not_addressed"}]},
               {"claim_id": "C2", "topic": "稳定性", "statement": "样品稳定",
                "positions": [{"doc_id": "D1", "stance": "support", "locator": "p.5",
                               "quote": "q"}]}]}
    r = build(doc)
    types = {c["type"] for c in r["conflicts"]}
    assert "stance_conflict" in types and "numeric_divergence" in types, r["conflicts"]
    codes = {i["code"] for i in r["issues"]}
    assert "missing_cell" in codes, codes
    assert r["matrix"][1]["cells"]["D2"]["stance"] == "not_addressed"
    md = to_markdown(r)
    assert "C1" in md and "冲突清单" in md
    bad = {"documents": [{"id": "D1"}],
           "claims": [{"claim_id": "C1", "statement": "s",
                       "positions": [{"doc_id": "DX", "stance": "maybe"}]}]}
    codes = {i["code"] for i in build(bad)["issues"]}
    assert "too_few_documents" in codes and "unknown_document" in codes, codes
    # 五段格式与 quote 保留
    cell = r["matrix"][0]["cells"]["D1"]
    assert cell["quote"] == "q" and cell["source_document_id"] == "D1", cell
    assert "87.5%｜450°C｜D1｜p.3｜q" in md, md
    assert "未涉及（未报告）｜—｜D3｜—｜—" in md, md
    # 轻量警告
    warn_doc = {"documents": [{"id": "D1"}, {"id": "D2"}],
                "claims": [{"claim_id": "C1", "topic": "t", "statement": "s",
                            "positions": [
                                {"doc_id": "D1", "stance": "mixed", "value": 3,
                                 "locator": "p.1", "quote": "q"},
                                {"doc_id": "D2", "stance": "not_addressed", "value": 9}]}]}
    wcodes = {i["code"] for i in build(warn_doc)["issues"]}
    assert {"value_no_unit", "value_no_conditions", "mixed_no_conditions",
            "not_addressed_with_value"} <= wcodes, wcodes
    print("self-test OK: build_alignment_matrix")


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", nargs="?", help="主张对齐输入 JSON 路径")
    p.add_argument("--out", help="报告 JSON 输出路径（缺省打印到 stdout）")
    p.add_argument("--md", help="同时写出 Markdown 对齐矩阵路径")
    p.add_argument("--strict", action="store_true", help="有 error 时退出码为 1")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args(argv)
    if a.self_test:
        self_test(); return 0
    if not a.input:
        p.error("需要输入 JSON 路径，或使用 --self-test")
    with open(a.input, encoding="utf-8") as f:
        report = build(json.load(f))
    text = json.dumps(report, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    if a.md:
        with open(a.md, "w", encoding="utf-8") as f:
            f.write(to_markdown(report))
    return 1 if (a.strict and not report["ok"]) else 0


if __name__ == "__main__":
    sys.exit(main())
