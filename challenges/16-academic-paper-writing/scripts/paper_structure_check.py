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

    return {"paper_type": paper_type, "sections": mapped, "missing_functions": missing,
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
