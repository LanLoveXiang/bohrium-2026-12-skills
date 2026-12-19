#!/usr/bin/env python3
"""论文结构/论证完整性检查：章节功能、主张-证据对应、摘要要素。标准库 only。
用法: python3 paper_structure_check.py --input input.json
      python3 paper_structure_check.py --text draft.md
      python3 paper_structure_check.py --self-test
输入JSON: {"sections":[{"title":"引言","text":"..."}],
           "claims":[{"id":"C1","claim":"...","evidence_refs":["图1","表2"]}],
           "evidence_items":[{"id":"图1","kind":"figure"}],
           "paper_type":"empirical|review|methods|theory"}
输出JSON: 章节功能覆盖、孤儿主张、无主张支撑的证据、摘要要素缺失、风险清单。"""
import argparse, json, re, sys

FUNCTIONS = {
    "abstract": ["摘要", "abstract"],
    "introduction": ["引言", "绪论", "背景", "introduction", "background"],
    "related_work": ["相关工作", "文献综述", "related work", "literature review"],
    "methods": ["方法", "材料与方法", "实验设计", "methods", "methodology", "materials and methods"],
    "results": ["结果", "实验结果", "results", "findings"],
    "discussion": ["讨论", "discussion"],
    "limitations": ["局限", "不足", "limitations"],
    "conclusion": ["结论", "结语", "conclusion", "conclusions"],
    "references": ["参考文献", "references", "bibliography"],
}
REQUIRED = {
    "empirical": ["abstract", "introduction", "methods", "results", "discussion", "conclusion", "references"],
    "review": ["abstract", "introduction", "related_work", "discussion", "conclusion", "references"],
    "methods": ["abstract", "introduction", "methods", "results", "discussion", "conclusion", "references"],
    "theory": ["abstract", "introduction", "discussion", "conclusion", "references"],
}
ABSTRACT_ELEMENTS = {
    "问题/背景": ["问题", "背景", "挑战", "gap", "problem", "background", "challenge"],
    "方法": ["方法", "采用", "提出", "method", "propose", "approach", "using"],
    "结果(带数值或明确结论)": [r"\d", "结果", "表明", "result", "show", "found"],
    "意义/结论": ["结论", "意义", "表明", "conclude", "suggest", "implication"],
}
STRONG_CLAIM = ["证明了", "证实", "首次", "显著优于", "proves", "proven", "first to", "state-of-the-art", "outperforms all"]


def classify_title(title):
    t = title.strip().lower()
    t = re.sub(r"^[\d一二三四五六七八九十\.\、\s]+", "", t)
    for fn, keys in FUNCTIONS.items():
        if any(k in t for k in keys):
            return fn
    return "unknown"


def parse_markdown(text):
    sections, cur = [], None
    for line in text.splitlines():
        m = re.match(r"^#{1,3}\s+(.+)$", line)
        if m:
            cur = {"title": m.group(1).strip(), "text": ""}
            sections.append(cur)
        elif cur is not None:
            cur["text"] += line + "\n"
    return sections


def check(data):
    paper_type = data.get("paper_type", "empirical")
    sections = data.get("sections", [])
    mapped = []
    for s in sections:
        fn = classify_title(s.get("title", ""))
        chars = len(re.sub(r"\s", "", s.get("text", "")))
        mapped.append({"title": s.get("title", ""), "function": fn, "chars": chars,
                       "empty": chars < 30})
    present = {m["function"] for m in mapped}
    required = REQUIRED.get(paper_type, REQUIRED["empirical"])
    missing = [f for f in required if f not in present]
    empty_sections = [m["title"] for m in mapped if m["empty"] and m["function"] != "references"]

    abstract_text = ""
    for s, m in zip(sections, mapped):
        if m["function"] == "abstract":
            abstract_text += s.get("text", "")
    abstract_missing = []
    if abstract_text:
        for elem, pats in ABSTRACT_ELEMENTS.items():
            if not any(re.search(p, abstract_text, re.I) for p in pats):
                abstract_missing.append(elem)

    claims = data.get("claims", [])
    evidence_ids = {e.get("id") for e in data.get("evidence_items", [])}
    claim_rows, orphan_claims, dangling_refs = [], [], []
    cited_evidence = set()
    for c in claims:
        refs = c.get("evidence_refs", []) or []
        cited_evidence.update(refs)
        strong = [w for w in STRONG_CLAIM if w.lower() in c.get("claim", "").lower()]
        row = {"id": c.get("id"), "claim": c.get("claim", ""), "evidence_refs": refs,
               "strong_wording": strong, "supported": bool(refs)}
        claim_rows.append(row)
        if not refs:
            orphan_claims.append(c.get("id"))
        for r in refs:
            if evidence_ids and r not in evidence_ids:
                dangling_refs.append({"claim_id": c.get("id"), "missing_evidence": r})
    unused_evidence = sorted(x for x in evidence_ids if x not in cited_evidence)

    risks = []
    if missing:
        risks.append(f"缺失必需章节功能: {', '.join(missing)}")
    if empty_sections:
        risks.append(f"章节近乎为空(<30字): {', '.join(empty_sections)}")
    if orphan_claims:
        risks.append(f"无证据引用的主张: {', '.join(map(str, orphan_claims))}")
    if dangling_refs:
        risks.append(f"主张引用了不存在的证据项: {dangling_refs}")
    if unused_evidence:
        risks.append(f"证据项未被任何主张引用(可能冗余或漏写结论): {', '.join(unused_evidence)}")
    if abstract_missing:
        risks.append(f"摘要缺要素: {', '.join(abstract_missing)}")
    for row in claim_rows:
        if row["strong_wording"] and not row["supported"]:
            risks.append(f"主张{row['id']}含强措辞{row['strong_wording']}但无证据支撑")

    # 数值一致性: 摘要数值必须是正文(非摘要)数值的子集
    def nums(t): return set(re.findall(r"\d+(?:\.\d+)?\s*(?:%|‰)?", t.replace(",","")))
    body_text="\n".join(sec.get("text","") for sec,m in zip(sections,mapped) if m["function"] not in ("abstract","references"))
    abstract_only_numbers=sorted(n.strip() for n in nums(abstract_text)-nums(body_text)) if abstract_text else []
    if abstract_only_numbers: risks.append(f"摘要独有数值(正文未出现,疑漂移或编造): {abstract_only_numbers}")
    # 引用: 正文 [n]/(作者,年份) 与参考文献条目对账(仅编号制可自动对账)
    full_text="\n".join(sec.get("text","") for sec in sections)
    cited_nums=sorted({int(x) for x in re.findall(r"\[(\d+)\]", body_text)})
    ref_text="\n".join(sec.get("text","") for sec,m in zip(sections,mapped) if m["function"]=="references")
    ref_nums=sorted({int(x) for x in re.findall(r"^\s*\[?(\d+)\]?[\.、\s]", ref_text, re.M)})
    citation_check={"cited_numbers":cited_nums,"reference_numbers":ref_nums,
      "cited_without_entry":[n for n in cited_nums if ref_nums and n not in ref_nums],
      "entry_never_cited":[n for n in ref_nums if n not in cited_nums],
      "doi_in_references":re.findall(r"10\.\d{4,9}/[^\s,;]+", ref_text)}
    if citation_check["cited_without_entry"]: risks.append(f"正文引用无参考文献条目: {citation_check['cited_without_entry']}")
    if citation_check["entry_never_cited"]: risks.append(f"参考文献从未被引用(装饰性引用?): {citation_check['entry_never_cited']}")
    # 图表三向对齐: 正文引用 vs 图注/表题
    fig_refs=sorted(set(re.findall(r"(?:图|Fig\.?|Figure)\s*(\d+)", body_text)))
    tab_refs=sorted(set(re.findall(r"(?:表|Table)\s*(\d+)", body_text)))
    fig_caps=sorted(set(re.findall(r"(?:图|Fig\.?|Figure)\s*(\d+)\s*[:：.、]", full_text)))
    tab_caps=sorted(set(re.findall(r"(?:表|Table)\s*(\d+)\s*[:：.、]", full_text)))
    figure_table_check={"figure_refs":fig_refs,"figure_captions":fig_caps,"table_refs":tab_refs,"table_captions":tab_caps,
      "figures_referenced_no_caption":[n for n in fig_refs if fig_caps and n not in fig_caps],
      "tables_referenced_no_caption":[n for n in tab_refs if tab_caps and n not in tab_caps]}
    if figure_table_check["figures_referenced_no_caption"]: risks.append(f"正文引用图无图注: {figure_table_check['figures_referenced_no_caption']}")
    if figure_table_check["tables_referenced_no_caption"]: risks.append(f"正文引用表无表题: {figure_table_check['tables_referenced_no_caption']}")
    # 声明字段
    decl_keys={"data_availability":["数据可得性","data availability","数据可用性"],"ethics":["伦理","ethics","IRB","批准号"],
      "conflict_of_interest":["利益冲突","conflict of interest","competing interest"],"author_contributions":["作者贡献","author contribution","CRediT"],
      "funding":["基金","资助","funding","grant"]}
    declarations={k:any(x.lower() in full_text.lower() for x in v) for k,v in decl_keys.items()}
    missing_decl=[k for k,v in declarations.items() if not v]
    if missing_decl: risks.append(f"声明字段未检出(须补写或显式标注材料未提供,不得编造): {missing_decl}")
    return {"abstract_only_numbers":abstract_only_numbers,"citation_check":citation_check,
            "figure_table_check":figure_table_check,"declarations_present":declarations,
            "paper_type": paper_type, "sections": mapped, "missing_functions": missing,
            "empty_sections": empty_sections, "abstract_missing_elements": abstract_missing,
            "claim_evidence_table": claim_rows, "orphan_claims": orphan_claims,
            "dangling_refs": dangling_refs, "unused_evidence": unused_evidence,
            "risks": risks,
            "note": "结构检查只定位问题，不判定科学正确性；缺失章节可能因期刊格式合并，需人工确认。"}


def self_test():
    data = {"paper_type": "empirical",
            "sections": [{"title": "摘要", "text": "针对分类问题，本文提出一种方法，在数据集上准确率提升3.2%，结果表明该方法有效。"},
                         {"title": "1 引言", "text": "背景" * 40},
                         {"title": "2 方法", "text": "方法细节" * 40},
                         {"title": "3 结果", "text": "结果描述" * 40}],
            "claims": [{"id": "C1", "claim": "准确率提升3.2%", "evidence_refs": ["表1"]},
                       {"id": "C2", "claim": "本方法首次证明了该定理", "evidence_refs": []}],
            "evidence_items": [{"id": "表1", "kind": "table"}, {"id": "图2", "kind": "figure"}]}
    r = check(data)
    assert "discussion" in r["missing_functions"] and "conclusion" in r["missing_functions"], r
    assert r["orphan_claims"] == ["C2"], r
    assert r["unused_evidence"] == ["图2"], r
    assert any("强措辞" in x for x in r["risks"]), r
    d2={"sections":[{"title":"摘要","text":"问题:复发。方法:对照。结果:复发率9.9%。意义:提示有效。"},
      {"title":"3 结果","text":"见图1与表1,复发率12.4%[1][3]。图1: 复发曲线。表1: 两组复发率。"},
      {"title":"参考文献","text":"[1] 张三. 某研究. 某刊, 2020. doi:10.1000/xyz123\n[2] 李四. 另一研究. 某刊, 2021."}],
      "claims":[],"evidence_items":[]}
    r2=check(d2)
    assert r2["abstract_only_numbers"]==["9.9%"], r2
    assert r2["citation_check"]["cited_without_entry"]==[3] and r2["citation_check"]["entry_never_cited"]==[2], r2
    assert r2["figure_table_check"]["figures_referenced_no_caption"]==[] , r2
    assert "data_availability" in str(r2["risks"]), r2
    secs = parse_markdown("# 标题\n## 引言\n正文\n## 方法\n细节\n")
    assert [classify_title(s["title"]) for s in secs[1:]] == ["introduction", "methods"]
    print("OK paper_structure_check self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--text"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.text:
        with open(a.text, encoding="utf-8") as f:
            data = {"sections": parse_markdown(f.read())}
    elif a.input:
        with open(a.input, encoding="utf-8") as f:
            data = json.load(f)
    else:
        ap.error("需要 --input 或 --text 或 --self-test")
    print(json.dumps(check(data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
