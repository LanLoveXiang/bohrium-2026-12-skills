#!/usr/bin/env python3
"""Build a claim-alignment matrix across documents and detect conflicts.

Stdlib only. Input JSON schema:
{
  "documents": [{"id": "D1", "title": str, "year": int}],
  "numeric_tolerance": 0.05,          // 相对差阈值，缺省 0.05
  "field_dictionary": [{"field": "yield", "group": "结论"}],  // 冻结字段字典,主张以 field 引用
  "claims": [{"claim_id": "C1", "topic": str, "field": "yield", "statement": str,
              "positions": [{"doc_id": "D1",
                             "stance": "support|oppose|mixed|not_addressed",
                             "value": num, "unit": str,
                             "locator": "p.3, Table 2", "quote": str,
                             "conditions": str,
                             "comparable": false,        // 可比性门判定不可比时填,数值不进分歧比较
                             "comparability_note": str}]}]  // 不可比原因(任务/指标/单位/材料/预算等)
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
    if not isinstance(documents, list):
        issues.append(issue("error", "documents_not_list", "$.documents",
                            "documents 必须是数组")); documents = []
    doc_ids = []
    for d in documents:
        if not isinstance(d, dict) or not str(d.get("id") or "").strip():
            issues.append(issue("error", "document_no_id", "$.documents",
                                f"文档条目缺 id: {d!r}")); continue
        doc_ids.append(str(d["id"]))
    if len(documents) < 2:
        issues.append(issue("error", "too_few_documents", "$.documents",
                            "多文档整合至少需要 2 篇文档"))
    for did, n in Counter(doc_ids).items():
        if n > 1:
            issues.append(issue("error", "duplicate_document", "$.documents",
                                f"文档 id 重复: {did}"))
    tol = doc.get("numeric_tolerance", 0.05)
    if isinstance(tol, bool) or not isinstance(tol, (int, float)) or tol < 0:
        issues.append(issue("error", "bad_tolerance", "$.numeric_tolerance",
                            f"numeric_tolerance 无效: {tol!r}")); tol = 0.05
    elif tol >= 1:
        issues.append(issue("warning", "tolerance_large", "$.numeric_tolerance",
                            f"numeric_tolerance={tol} ≥100%:数值分歧几乎永不触发,确认阈值口径"))

    # 字段字典一致性:可选 field_dictionary(字符串列表/{field,group} 列表/字段->定义 对象);
    # 主张以 field 引用字典字段,引用不存在=error,字典字段无主张行=warning(须在未报告/不可比清单交代)
    dict_fields, dict_groups = [], {}
    raw_dict = doc.get("field_dictionary")
    if raw_dict is None:
        issues.append(issue("warning", "no_field_dictionary", "$.field_dictionary",
                            "未提供 field_dictionary:主张行与冻结字段字典的一致性无法机检,"
                            "请把字段字典随输入一并给出"))
    elif isinstance(raw_dict, dict):
        dict_fields = [str(k) for k in raw_dict]
    elif isinstance(raw_dict, list):
        for e in raw_dict:
            name = e if isinstance(e, str) else (
                e.get("field") or e.get("name") or e.get("id")) if isinstance(e, dict) else None
            if name:
                dict_fields.append(str(name))
                grp = e.get("group") if isinstance(e, dict) else None
                if grp:
                    dict_groups.setdefault(str(grp), []).append(str(name))
                elif isinstance(e, dict):
                    issues.append(issue("warning", "field_no_group",
                                        "$.field_dictionary",
                                        f"字段 {name} 缺 group(对象/数据/方法/条件/指标/结论/局限):"
                                        "字段组覆盖无法机检"))
            else:
                issues.append(issue("error", "bad_field_dictionary_entry",
                                    "$.field_dictionary", f"字段字典条目无法识别: {e!r}"))
    else:
        issues.append(issue("error", "bad_field_dictionary", "$.field_dictionary",
                            "field_dictionary 应为列表或对象"))
    for name, n in Counter(dict_fields).items():
        if n > 1:
            issues.append(issue("error", "duplicate_field", "$.field_dictionary",
                                f"字段字典字段重复: {name}"))
    dict_field_set = set(dict_fields)

    claims = doc.get("claims") or []
    if not isinstance(claims, list):
        issues.append(issue("error", "claims_not_list", "$.claims",
                            "claims 必须是数组")); claims = []
    if not claims:
        issues.append(issue("error", "no_claims", "$.claims", "无主张条目"))
    matrix, coverage = [], {d: Counter() for d in doc_ids}
    noncomparable, seen_statements = [], {}
    seen_claims = Counter()
    for ci, claim in enumerate(claims):
        loc = f"claims[{ci}]"
        if not isinstance(claim, dict):
            issues.append(issue("error", "claim_not_object", loc, "主张条目不是对象")); continue
        cid = claim.get("claim_id") or loc
        seen_claims[str(cid)] += 1
        if not isinstance(claim.get("statement"), str) or not claim["statement"].strip():
            issues.append(issue("error", "claim_no_statement", str(cid), "主张缺 statement"))
        else:
            norm_stmt = "".join(claim["statement"].split()).lower()
            if norm_stmt in seen_statements:
                issues.append(issue("warning", "possible_duplicate_claim", str(cid),
                                    f"statement 与 {seen_statements[norm_stmt]} 相同:确认是否重复登记同一主张"))
            seen_statements.setdefault(norm_stmt, str(cid))
        if not isinstance(claim.get("topic"), str) or not claim["topic"].strip():
            issues.append(issue("warning", "claim_no_topic", str(cid), "主张缺 topic，无法按主题归组"))
        field = claim.get("field")
        if dict_field_set:
            if field is None:
                issues.append(issue("error", "claim_no_field", str(cid),
                                    "已给字段字典但主张未标注 field:无法核对它对应字典哪一行,"
                                    "补 field 后复跑"))
            elif str(field) not in dict_field_set:
                issues.append(issue("error", "unknown_field", str(cid),
                                    f"主张 field={field!r} 不在字段字典中:先冻结字典再抽取,"
                                    "不得抽取中途自创字段"))
        row = {"claim_id": cid, "topic": claim.get("topic"), "field": field,
               "statement": claim.get("statement"), "cells": {}}
        positions = claim.get("positions") or []
        if not isinstance(positions, list):
            issues.append(issue("error", "positions_not_list", str(cid),
                                "positions 必须是数组")); positions = []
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
            # 单元格来源定位:标注的来源必须就是本列文档,防张冠李戴
            src = pos.get("source_document_id")
            if src is not None and str(src) != did:
                issues.append(issue("error", "cell_source_mismatch", str(cid),
                                    f"单元格 doc_id={did} 却标注 source_document_id={src}:"
                                    "取值必须来自它标注的那篇,先核对再交付"))
            if isinstance(pos.get("value"), bool):
                issues.append(issue("error", "value_is_bool", str(cid),
                                    f"{did} value 为布尔值:数值格须填实测数值,布尔判定放 stance/quote"))
            elif pos.get("value") is not None and not isinstance(pos["value"], (int, float)):
                issues.append(issue("warning", "value_not_numeric", str(cid),
                                    f"{did} value 非数值 {pos['value']!r}:定量比较只认数值,"
                                    "文本取值请放 quote/conditions"))
            # 轻量警告:数值/条件完整性(只警告不改值)
            if isinstance(pos.get("value"), (int, float)) and not isinstance(pos.get("value"), bool):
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
                if not str(pos.get("locator") or "").strip() \
                        and not str(pos.get("paragraph_id") or "").strip():
                    issues.append(issue("error", "position_no_locator", str(cid),
                                        f"{did} 对该主张的立场缺定位（paragraph_id 或页/表/图），"
                                        "不可核验;材料未给 paragraph_id 时填页/表定位,不得编造"))
                if not str(pos.get("quote") or "").strip():
                    issues.append(issue("warning", "position_no_quote", str(cid),
                                        f"{did} 立场缺原文摘录，复核时需回原文"))
                elif len(str(pos["quote"])) > 300:
                    issues.append(issue("warning", "quote_too_long", str(cid),
                                        f"{did} quote 超 300 字:原文片段应短引定位句,长引文不便逐格核对"))
            elif str(pos.get("quote") or "").strip() or str(pos.get("locator") or "").strip():
                issues.append(issue("warning", "not_addressed_with_evidence", str(cid),
                                    f"{did} 标 not_addressed 却带定位/摘录:确认是真未涉及还是漏登记立场"))
            row["cells"][did] = {"stance": stance, "value": pos.get("value"),
                                 "unit": pos.get("unit"), "conditions": pos.get("conditions"),
                                 "source_document_id": did,
                                 "paragraph_id": pos.get("paragraph_id"),
                                 "locator": pos.get("locator"),
                                 "quote": pos.get("quote"),
                                 "comparable": pos.get("comparable") is not False}
            if pos.get("comparable") is False:
                noncomparable.append({
                    "claim_id": cid, "doc_id": did,
                    "reason": pos.get("comparability_note") or pos.get("conditions")
                              or "未写不可比原因",
                    "value": pos.get("value"), "unit": pos.get("unit")})
                if not str(pos.get("comparability_note") or "").strip():
                    issues.append(issue("warning", "noncomparable_no_reason", str(cid),
                                        f"{did} 标 comparable=false 却未写 comparability_note:"
                                        "不可比须点名差在哪项条件"))
            # 定量比较只认:已述+可比+数值+带单位(无单位/不可比只并列呈现,不进分歧判定)
            if stance != "not_addressed" and pos.get("comparable") is not False \
                    and isinstance(pos.get("value"), (int, float)) \
                    and not isinstance(pos.get("value"), bool) \
                    and str(pos.get("unit") or "").strip():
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
    used_fields = {str(r["field"]) for r in matrix if r.get("field") is not None}
    for name in dict_fields:
        if name not in used_fields:
            issues.append(issue("warning", "field_without_row", "$.field_dictionary",
                                f"字段字典字段 {name} 无主张行:须补行,或在未报告/不可比清单"
                                "显式交代,不得静默落空"))
    errors = [i for i in issues if i["level"] == "error"]
    # 硬校验汇总:单元格计数闭合、每格来源标注、已定位格占比(只汇总,不改矩阵)
    cells = [c for r in matrix for c in r["cells"].values()]
    addressed = [c for c in cells if c["stance"] != "not_addressed"]
    located = [c for c in addressed
               if str(c.get("paragraph_id") or "").strip()
               or str(c.get("locator") or "").strip()]
    checks = {
        "cells_equal_documents_x_claims": len(cells) == len(doc_ids) * len(matrix),
        "every_row_covers_all_documents":
            all(set(r["cells"]) == set(doc_ids) for r in matrix),
        "coverage_plus_inferred_equals_claims": all(
            sum(coverage[d].values())
            + sum(1 for r in matrix if r["cells"].get(d, {}).get("inferred_missing"))
            == len(matrix) for d in doc_ids),
        "every_cell_has_source_document_id":
            all(c.get("source_document_id") in doc_ids for c in cells),
        "addressed_cells_located": len(located) == len(addressed),
        "field_dictionary_consistent":
            not any(i["code"] in ("unknown_field", "duplicate_field",
                                  "bad_field_dictionary", "bad_field_dictionary_entry")
                    for i in issues),
    }
    validation = {"ok": not errors and all(checks.values()),
                  "errors": [i["message"] for i in errors],
                  "warnings": [i["message"] for i in issues if i["level"] == "warning"],
                  "checks": checks,
                  "cell_location_coverage": {
                      "addressed_cells": len(addressed), "located_cells": len(located),
                      "inferred_missing_cells":
                          sum(1 for c in cells if c.get("inferred_missing"))}}
    # 共识/分歧/缺口汇总(脚本算,整合报告与 result.json 直接引用,防手数不一致):
    # 共识=≥2 篇已述且全 support;分歧=有冲突记录;缺口=已述 ≤1 篇(证据不足,不下结论)
    conflict_ids = {c["claim_id"] for c in conflicts}
    consensus, disputed, gaps = [], [], []
    for row in matrix:
        addressed_stances = [c["stance"] for c in row["cells"].values()
                             if c["stance"] != "not_addressed"
                             and not c.get("inferred_missing")]
        if row["claim_id"] in conflict_ids:
            disputed.append(row["claim_id"])
        elif len(addressed_stances) >= 2 and all(s == "support" for s in addressed_stances):
            consensus.append(row["claim_id"])
        elif len(addressed_stances) <= 1:
            gaps.append(row["claim_id"])
    summary = {"consensus_claims": consensus, "disputed_claims": disputed,
               "gap_claims": gaps,
               "stance_counts": {d: dict(coverage[d]) for d in doc_ids},
               "noncomparable_cells": len(noncomparable),
               "field_groups": dict_groups,
               "fields_without_row": [n for n in dict_fields if n not in used_fields]}
    return {"ok": not errors, "documents": doc_ids, "validation": validation,
            "summary": summary, "noncomparable": noncomparable,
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
             "| 主张 | 字段 | 主题 | " + " | ".join(docs) + " |",
             "|---|---|---|" + "---|" * len(docs)]
    for row in report["matrix"]:
        cells = [_cell_text(row["cells"].get(d, {}), d) for d in docs]
        stmt = (row.get("statement") or "").replace("|", "／")
        lines.append(f"| {row['claim_id']}: {stmt} | {row.get('field') or ''} | "
                     f"{row.get('topic') or ''} | " + " | ".join(cells) + " |")
    s = report.get("summary") or {}
    lines += ["", "## 整合概览（脚本汇总）", "",
              f"- 共识（≥2 篇已述且全支持）: {', '.join(map(str, s.get('consensus_claims', []))) or '无'}",
              f"- 分歧（有冲突记录，逐条归因见下）: {', '.join(map(str, s.get('disputed_claims', []))) or '无'}",
              f"- 缺口（已述 ≤1 篇，不下结论）: {', '.join(map(str, s.get('gap_claims', []))) or '无'}"]
    if report["conflicts"]:
        lines += ["", "## 冲突清单", ""]
        for c in report["conflicts"]:
            detail = ""
            if c["type"] == "stance_conflict":
                detail = f" 支持={c['support']} 反对={c['oppose']} 混合={c['mixed']}"
            elif c["type"] == "numeric_divergence":
                detail = (f" min={c['min']['doc_id']}:{c['min']['value']}"
                          f" max={c['max']['doc_id']}:{c['max']['value']}"
                          f" 相对差={c['relative_difference']} 阈值={c['tolerance']}")
            elif c["type"] == "unit_mismatch":
                detail = f" 单位={c['units']}"
            lines.append(f"- {c['claim_id']} [{c['type']}]{detail} {c['note']}")
    if report.get("noncomparable"):
        lines += ["", "## 不可比清单（只并列呈现，未进定量比较）", ""]
        for nc in report["noncomparable"]:
            lines.append(f"- {nc['claim_id']} / {nc['doc_id']}: {nc['reason']}")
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
    # 字段字典一致性 + 单元格来源定位硬校验
    dict_doc = {"documents": [{"id": "D1"}, {"id": "D2"}],
                "field_dictionary": [{"field": "yield", "group": "结论"},
                                     {"field": "cost", "group": "条件"}],
                "claims": [
                    {"claim_id": "C1", "topic": "t", "field": "yield", "statement": "s",
                     "positions": [
                         {"doc_id": "D1", "stance": "support", "value": 1, "unit": "%",
                          "conditions": "c", "paragraph_id": "p-12", "quote": "q"},
                         {"doc_id": "D2", "stance": "not_addressed"}]},
                    {"claim_id": "C2", "topic": "t", "field": "invented", "statement": "s",
                     "positions": [
                         {"doc_id": "D1", "stance": "support", "quote": "q",
                          "source_document_id": "D2"},
                         {"doc_id": "D2", "stance": "not_addressed"}]}]}
    dr = build(dict_doc)
    dcodes = {i["code"] for i in dr["issues"]}
    assert {"unknown_field", "field_without_row", "cell_source_mismatch",
            "position_no_locator"} <= dcodes, dcodes
    assert not dr["validation"]["ok"]
    assert dr["validation"]["checks"]["cells_equal_documents_x_claims"]
    assert dr["validation"]["cell_location_coverage"] == {
        "addressed_cells": 2, "located_cells": 1, "inferred_missing_cells": 0}
    ok_doc = {"documents": [{"id": "D1"}, {"id": "D2"}],
              "field_dictionary": ["yield"],
              "claims": [{"claim_id": "C1", "topic": "t", "field": "yield",
                          "statement": "s",
                          "positions": [
                              {"doc_id": "D1", "stance": "support", "locator": "p.1",
                               "quote": "q"},
                              {"doc_id": "D2", "stance": "not_addressed"}]}]}
    assert build(ok_doc)["validation"]["ok"]
    # 可比性门机检:comparable=false 的数值不进分歧判定,进不可比清单;无单位数值同样不进
    comp_doc = {"documents": [{"id": "D1"}, {"id": "D2"}, {"id": "D3"}],
                "field_dictionary": [{"field": "yield", "group": "结论"}],
                "claims": [{"claim_id": "C1", "topic": "t", "field": "yield",
                            "statement": "s",
                            "positions": [
                                {"doc_id": "D1", "stance": "support", "value": 90,
                                 "unit": "%", "conditions": "c", "locator": "p.1",
                                 "quote": "q"},
                                {"doc_id": "D2", "stance": "support", "value": 10,
                                 "unit": "%", "conditions": "c2", "locator": "p.2",
                                 "quote": "q", "comparable": False,
                                 "comparability_note": "污染物不同"},
                                {"doc_id": "D3", "stance": "support", "value": 91,
                                 "unit": "%", "conditions": "c", "locator": "p.3",
                                 "quote": "q"}]}]}
    cr = build(comp_doc)
    assert not any(c["type"] == "numeric_divergence" for c in cr["conflicts"]), cr["conflicts"]
    assert cr["noncomparable"][0]["doc_id"] == "D2"
    assert cr["summary"]["consensus_claims"] == ["C1"], cr["summary"]
    assert cr["summary"]["field_groups"] == {"结论": ["yield"]}
    assert "不可比清单" in to_markdown(cr) and "整合概览" in to_markdown(cr)
    # 已给字典但主张无 field = error;布尔 value = error;类型守卫不崩
    nofield = build({"documents": [{"id": "D1"}, {"id": "D2"}],
                     "field_dictionary": ["yield"],
                     "claims": [{"claim_id": "C1", "topic": "t", "statement": "s",
                                 "positions": [{"doc_id": "D1", "stance": "support",
                                                "value": True, "locator": "p.1",
                                                "quote": "q"},
                                               {"doc_id": "D2",
                                                "stance": "not_addressed"}]}]})
    nfcodes = {i["code"] for i in nofield["issues"]}
    assert {"claim_no_field", "value_is_bool"} <= nfcodes, nfcodes
    assert not nofield["validation"]["ok"]
    assert build({"documents": "x", "claims": "y"})["ok"] is False
    assert build({"documents": [{"title": "no id"}, {"id": "D2"}],
                  "claims": [{"claim_id": "C1", "statement": "s",
                              "positions": "z"}]})["ok"] is False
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
