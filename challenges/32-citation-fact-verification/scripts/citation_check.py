#!/usr/bin/env python3
"""引用-主张对应核验：存在性、著录格式、主张强度 vs 证据等级。标准库 only，不联网。
用法: python3 citation_check.py --input examples/input.json [--output out.json]
输入: {"claims":[{"id","text","citation_keys":[],"strength"}],
       "references":[{"key","authors","year","title","venue","doi","evidence_level"}]}
strength: causal|efficacy|association|descriptive|speculative
evidence_level: meta_analysis|rct|cohort|case_control|cross_sectional|case_series|animal|in_vitro|expert_opinion|unknown
  非医学层级来源用 primary_source|dataset|standard|not_applicable:不套 RCT 层级,
  强度判定改人工语义核对(脚本标 strength_check=manual_semantic,不误报 unknown)。
可选 findings: [{finding_id,category,finding_type,severity,locator,quote,basis,revision}]
  category: fact|citation_support|method|statistics|argument|norm
  finding_type: error|insufficient_evidence|norm_issue|suggestion|pass|pending
  severity: critical|major|minor|suggestion
  脚本校验每条 finding 字段齐全、取值合法、quote/locator 非空,输出 findings_validation。
"""
import argparse, json, re, sys
from collections import Counter

RULES_VERSION = "citation-rules-2.0"
# 主张强度所需最低证据等级（数值越大证据越强）
EVIDENCE_RANK = {"expert_opinion":1,"in_vitro":2,"animal":3,"case_series":4,
                 "cross_sectional":5,"case_control":6,"cohort":7,"rct":8,"meta_analysis":9,"unknown":0}
# 不适用医学证据层级的来源类型:强度靠语义对齐人工判定,脚本不套层级
NON_HIERARCHY = {"primary_source","dataset","standard","not_applicable"}
REQUIRED = {"causal":8,"efficacy":8,"association":5,"descriptive":4,"speculative":1}
# 文本中暗示强因果/疗效的词，与声明的 strength 交叉核对
STRONG_WORDS = ["导致","证明","证实","治愈","显著提高","causes","proves","cures","demonstrates that"]
HEDGE_WORDS = ["可能","或许","提示","相关","may","might","suggests","associated"]
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")

def check_reference(ref):
    issues = []
    for f in ("key","authors","year","title"):
        if not ref.get(f): issues.append(f"missing_field:{f}")
    y = ref.get("year")
    if y is not None and not (isinstance(y,int) and 1800 <= y <= 2100):
        issues.append(f"year_implausible:{y}")
    if ref.get("doi") and not DOI_RE.match(str(ref["doi"]).strip()):
        issues.append(f"doi_format_invalid:{ref['doi']}")
    if not ref.get("venue") and not ref.get("doi"):
        issues.append("no_venue_and_no_doi:无法定位来源")
    if ref.get("evidence_level","unknown") not in set(EVIDENCE_RANK) | NON_HIERARCHY:
        issues.append(f"evidence_level_unknown_value:{ref.get('evidence_level')}")
    return issues

FINDING_CATEGORIES = {"fact","citation_support","method","statistics","argument","norm"}
FINDING_TYPES = {"error","insufficient_evidence","norm_issue","suggestion","pass","pending"}
SEVERITIES = {"critical","major","minor","suggestion"}

def validate_findings(findings):
    """审查台账完整性:每条 typed finding 必须有类别/类型/严重度/定位/原文/依据/修改建议。"""
    errors = []
    seen = set()
    for i, f in enumerate(findings or []):
        fid = f.get("finding_id") or f"#{i}"
        if fid in seen: errors.append(f"duplicate_finding_id:{fid}")
        seen.add(fid)
        if f.get("category") not in FINDING_CATEGORIES:
            errors.append(f"bad_category:{fid}={f.get('category')}")
        if f.get("finding_type") not in FINDING_TYPES:
            errors.append(f"bad_finding_type:{fid}={f.get('finding_type')}")
        if f.get("severity") not in SEVERITIES:
            errors.append(f"bad_severity:{fid}={f.get('severity')}")
        for field in ("locator","quote","basis","revision"):
            if not str(f.get(field) or "").strip():
                errors.append(f"missing_{field}:{fid}")
    by_cat = Counter(f.get("category") for f in findings or [])
    return {"findings_total": len(findings or []),
            "by_category": {c: by_cat.get(c, 0) for c in sorted(FINDING_CATEGORIES)},
            "categories_missing": [c for c in sorted(FINDING_CATEGORIES) if not by_cat.get(c)],
            "errors": errors,
            "status": "pass" if not errors else "blocked"}

def verify(data):
    claims, refs = data.get("claims",[]), data.get("references",[])
    ref_by_key, findings = {}, []
    for r in refs:
        k = r.get("key")
        if k in ref_by_key: findings.append({"type":"duplicate_reference_key","key":k,"severity":"error"})
        ref_by_key[k] = r
        for iss in check_reference(r):
            findings.append({"type":"reference_format","key":k,"detail":iss,
                             "severity":"error" if iss.startswith("missing") else "warning"})
    dois = Counter(str(r["doi"]).lower() for r in refs if r.get("doi"))
    for doi,c in dois.items():
        if c>1: findings.append({"type":"duplicate_doi","doi":doi,"count":c,"severity":"warning"})
    cited = set()
    claim_results = []
    for cl in claims:
        keys = cl.get("citation_keys") or []
        cited.update(keys)
        issues, best = [], 0
        if not keys: issues.append("no_citation:主张无引用支撑")
        for k in keys:
            if k not in ref_by_key:
                issues.append(f"citation_not_found:{k}（引用不存在于参考文献表）")
            else:
                best = max(best, EVIDENCE_RANK.get(ref_by_key[k].get("evidence_level","unknown"),0))
        strength = cl.get("strength","descriptive")
        levels = [ref_by_key[k].get("evidence_level","unknown") for k in keys if k in ref_by_key]
        manual = bool(levels) and all(lv in NON_HIERARCHY for lv in levels)
        if strength not in REQUIRED: issues.append(f"strength_unknown_value:{strength}")
        elif manual:
            pass  # 非层级来源:语义支持判定见人工台账,脚本不误报
        elif keys and all(k in ref_by_key for k in keys):
            if best == 0: issues.append("evidence_level_unknown:无法判定强度是否匹配，须人工核原文")
            elif best < REQUIRED[strength]:
                issues.append(f"strength_exceeds_evidence:主张={strength}需≥{REQUIRED[strength]}级，最高证据={best}级")
        text = cl.get("text","")
        if any(w in text for w in STRONG_WORDS) and strength in ("association","descriptive","speculative"):
            issues.append("wording_stronger_than_declared_strength:正文含强因果词但标注强度较低")
        if strength in ("causal","efficacy") and any(w in text for w in HEDGE_WORDS) and not any(w in text for w in STRONG_WORDS):
            issues.append("wording_hedged_but_strength_high:正文为推测语气却标注因果/疗效")
        # 正文年份与引用年份不一致（形如 (Smith, 2020)）
        for yr in re.findall(r"[(（][^)）]*?((?:19|20)\d{2})[)）]", text):
            years = {ref_by_key[k].get("year") for k in keys if k in ref_by_key}
            if years and int(yr) not in years:
                issues.append(f"intext_year_mismatch:正文{yr} vs 文献{sorted(y for y in years if y)}")
        verdict = "fail" if any("not_found" in i or "no_citation" in i or "exceeds" in i for i in issues) \
                  else ("review" if issues else "pass")
        claim_results.append({"claim_id":cl.get("id"),"verdict":verdict,"issues":issues,
                              "best_evidence_rank":best,"citation_keys":keys,
                              "strength_check":"manual_semantic" if manual else "hierarchy"})
    orphans = [k for k in ref_by_key if k not in cited]
    for k in orphans:
        findings.append({"type":"orphan_reference","key":k,"severity":"warning",
                         "detail":"参考文献未被任何主张引用"})
    summary = {"claims_total":len(claims),
               "pass":sum(c["verdict"]=="pass" for c in claim_results),
               "review":sum(c["verdict"]=="review" for c in claim_results),
               "fail":sum(c["verdict"]=="fail" for c in claim_results),
               "references_total":len(refs),"orphan_references":orphans}
    return {"rules_version":RULES_VERSION,"summary":summary,
            "claim_results":claim_results,"reference_findings":findings,
            "findings_validation":validate_findings(data.get("findings")),
            "note":"存在性仅核对输入材料内部一致性；文献是否真实存在、原文是否支持主张，须查原文并记入 evidence，未查者不得写成已核实。"}

def self_test():
    data = {"claims":[
        {"id":"C1","text":"该干预导致症状改善 (Li, 2021)。","citation_keys":["li2021"],"strength":"causal"},
        {"id":"C2","text":"该药治愈了疾病。","citation_keys":["wang2020"],"strength":"efficacy"},
        {"id":"C3","text":"某因素与结局相关。","citation_keys":["ghost2099"],"strength":"association"},
        {"id":"C4","text":"无引用的断言。","citation_keys":[],"strength":"descriptive"}],
      "references":[
        {"key":"li2021","authors":"Li A","year":2021,"title":"RCT of X","venue":"J Test","doi":"10.1000/xyz123","evidence_level":"rct"},
        {"key":"wang2020","authors":"Wang B","year":2020,"title":"Case report","venue":"","doi":"bad-doi","evidence_level":"case_series"},
        {"key":"orphan2019","authors":"Zhao C","year":2019,"title":"Unused","venue":"J","evidence_level":"cohort"}]}
    r = verify(data)
    v = {c["claim_id"]:c["verdict"] for c in r["claim_results"]}
    assert v == {"C1":"pass","C2":"fail","C3":"fail","C4":"fail"}, v
    assert r["summary"]["orphan_references"] == ["orphan2019"]
    assert any(f["type"]=="reference_format" for f in r["reference_findings"])
    # 非医学层级来源不误报 unknown
    nh = verify({"claims":[{"id":"C9","text":"该常数取值为 3.1 (Data, 2022)。",
                            "citation_keys":["ds2022"],"strength":"descriptive"}],
                 "references":[{"key":"ds2022","authors":"Data Team","year":2022,
                                "title":"Dataset","venue":"Repo","evidence_level":"dataset"}]})
    assert nh["claim_results"][0]["verdict"] == "pass", nh
    assert nh["claim_results"][0]["strength_check"] == "manual_semantic"
    # findings 台账校验:齐全通过、缺 quote 拦截、类别覆盖统计
    good = [{"finding_id":"F1","category":"statistics","finding_type":"error",
             "severity":"major","locator":"Results para 2","quote":"p=0.04",
             "basis":"表2 同一检验 p=0.40","revision":"核对后统一为复算值"}]
    assert validate_findings(good)["status"] == "pass"
    assert validate_findings(good)["categories_missing"]
    bad = [dict(good[0], quote="")]
    assert validate_findings(bad)["status"] == "blocked"
    print("OK citation_check self-test passed")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input, encoding="utf-8") as f: result = verify(json.load(f))
    out = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
