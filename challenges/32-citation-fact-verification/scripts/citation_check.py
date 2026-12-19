#!/usr/bin/env python3
"""引用-主张对应核验 v3:存在性/元数据一致性、强度-层级、支持判定自洽、
数值复算与跨位置一致性、typed findings/覆盖矩阵/无法核实登记完整性。标准库 only,不联网。
用法: python3 citation_check.py --input examples/input.json [--output out.json]
输入(claims/references 必填,其余可选但正式审查应全填):
 {"claims":[{"id","text","locator","claim_type","citation_keys":[],"strength",
    "support_verdict":"full|partial|none|unjudgeable","exceeded_dimensions":[],
    "verification_level":"fulltext|abstract|intext_only|not_checked",
    "source_quote","secondary_citation":bool,"numbers":[...]}],
  "references":[{"key","authors","year","title","venue","doi","evidence_level",
    "publication_status":"published|preprint|corrected|retracted|unknown"}],
  "findings":[{finding_id,category,finding_type,severity,locator,quote,basis,revision,missing_info?}],
  "numeric_checks":[{id,label,values:{abstract,body,table,figure},numerator,denominator,reported_percent,tolerance?}],
  "coverage":[{category,sections[],status,finding_count?,reason?}],
  "unverifiable":[{item_id,locator,what_missing,attempts[],disposition}]}
strength: causal|efficacy|association|descriptive|speculative
evidence_level: meta_analysis|rct|cohort|case_control|cross_sectional|case_series|animal|in_vitro|expert_opinion|unknown
  非医学层级来源 primary_source|dataset|standard|not_applicable:不套 RCT 层级,标 manual_semantic。
category: fact|citation_support|method|statistics|argument|norm
"""
import argparse, json, re, sys
from collections import Counter, defaultdict

RULES_VERSION = "citation-rules-3.1"
EVIDENCE_RANK = {"expert_opinion":1,"in_vitro":2,"animal":3,"case_series":4,
                 "cross_sectional":5,"case_control":6,"cohort":7,"rct":8,"meta_analysis":9,"unknown":0}
NON_HIERARCHY = {"primary_source","dataset","standard","not_applicable"}
# descriptive 可由动物/体外实验支撑(须显式限定外推,见 rules);association 须横断面以上
REQUIRED = {"causal":8,"efficacy":8,"association":5,"descriptive":2,"speculative":1}
STRONG_WORDS = ["导致","证明","证实","治愈","显著提高","首次证明","causes","proves","cures","demonstrates that"]
HEDGE_WORDS = ["可能","或许","提示","相关","may","might","suggests","associated"]
DOI_RE = re.compile(r"^10\.\d{4,9}/\S+$")
FINDING_CATEGORIES = {"fact","citation_support","method","statistics","argument","norm"}
FINDING_TYPES = {"error","insufficient_evidence","norm_issue","suggestion","pass","pending"}
SEVERITIES = {"critical","major","minor","suggestion"}
SUPPORT_VERDICTS = {"full","partial","none","unjudgeable"}
EXCEEDED_DIMS = {"population","intervention","outcome","numeric","time","certainty","direction","setting"}
VERIFY_LEVELS = {"fulltext","abstract","intext_only","not_checked"}
PUB_STATUS = {"published","preprint","corrected","retracted","unknown"}
COVERAGE_STATUS = {"pass","issue","pending","not_checked"}

def norm_title(t):
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", str(t or "").lower())

def first_author_surname(authors):
    a = str(authors or "").strip()
    if not a: return ""
    first = re.split(r"[;,、]|\band\b|&", a)[0].strip()
    # "Li A" / "Li, A." / "A. Li" 取最长字母 token 近似姓氏
    toks = [t.strip(" .") for t in re.split(r"[\s,]+", first) if t.strip(" .")]
    if not toks: return ""
    long_toks = [t for t in toks if len(t) > 1]
    return (long_toks[0] if long_toks else toks[0]).lower()

def check_reference(ref):
    issues = []
    for f in ("key","authors","year","title"):
        if not ref.get(f): issues.append(f"missing_field:{f}")
    y = ref.get("year")
    if y is not None and not (isinstance(y,int) and not isinstance(y,bool)
                              and 1800 <= y <= 2100):
        issues.append(f"year_implausible:{y}")
    if ref.get("doi") and not DOI_RE.match(str(ref["doi"]).strip()):
        issues.append(f"doi_format_invalid:{ref['doi']}")
    if not ref.get("venue") and not ref.get("doi"):
        issues.append("no_venue_and_no_doi:无法定位来源")
    if ref.get("evidence_level","unknown") not in set(EVIDENCE_RANK) | NON_HIERARCHY:
        issues.append(f"evidence_level_unknown_value:{ref.get('evidence_level')}")
    ps = ref.get("publication_status")
    if ps is not None and ps not in PUB_STATUS:
        issues.append(f"publication_status_unknown_value:{ps}")
    elif ps == "retracted":
        issues.append("source_retracted:被引来源已撤稿,须单列 finding 并评估结论依赖")
    elif ps == "corrected":
        issues.append("source_corrected:来源有更正,须核更正是否影响被引数值/结论")
    elif ps == "preprint":
        issues.append("source_preprint:预印本未正式发表,正文须标注且不得按正式版引用")
    return issues

def validate_findings(findings):
    errors, warnings, seen, seen_content = [], [], set(), set()
    for i, f in enumerate(findings or []):
        if not isinstance(f, dict):
            errors.append(f"finding_not_object:#{i}"); continue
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
        # 类型-严重度自洽:pass 不得配 critical/major;error 不得配 suggestion
        if f.get("finding_type") == "pass" and f.get("severity") in ("critical","major"):
            errors.append(f"pass_with_high_severity:{fid}")
        if f.get("finding_type") == "error" and f.get("severity") == "suggestion":
            errors.append(f"error_with_suggestion_severity:{fid}")
        # pending/insufficient 必须登记缺什么,否则复核者无从补核
        if f.get("finding_type") in ("pending","insufficient_evidence") and not str(f.get("missing_info") or "").strip():
            errors.append(f"missing_missing_info:{fid}(pending/证据不足须写缺什么)")
        # critical/major 的 revision 不能是空话
        rev = str(f.get("revision") or "")
        if f.get("severity") in ("critical","major") and len(rev) < 12:
            warnings.append(f"revision_too_vague:{fid}(major以上须写具体改写/补证/删除动作)")
        if len(str(f.get("quote") or "")) > 160:
            warnings.append(f"quote_too_long:{fid}(原文片段应短引≤40字/词,长引文不便逐条回查)")
        content_key = (f.get("category"), str(f.get("locator") or "").strip(),
                       str(f.get("quote") or "").strip()[:80])
        if content_key in seen_content and content_key[1]:
            warnings.append(f"possible_duplicate_finding:{fid}(同类别+定位+原文)")
        seen_content.add(content_key)
    dict_findings = [f for f in findings or [] if isinstance(f, dict)]
    by_cat = Counter(f.get("category") for f in dict_findings)
    by_type = Counter(f.get("finding_type") for f in dict_findings)
    by_sev = Counter(f.get("severity") for f in dict_findings)
    return {"findings_total": len(findings or []),
            "by_category": {c: by_cat.get(c, 0) for c in sorted(FINDING_CATEGORIES)},
            "by_type": {t: by_type.get(t, 0) for t in sorted(FINDING_TYPES)},
            "by_severity": {s: by_sev.get(s, 0) for s in sorted(SEVERITIES)},
            "categories_missing": [c for c in sorted(FINDING_CATEGORIES) if not by_cat.get(c)],
            "errors": errors, "warnings": warnings,
            "status": "pass" if not errors else "blocked"}

def validate_coverage(coverage, findings):
    """覆盖矩阵:六类齐全、状态合法、pending/not_checked 有理由、条数与台账一致。"""
    if coverage is None:
        return {"status":"not_provided","errors":[],"warnings":["coverage未提供:正式审查须填六类覆盖矩阵"]}
    errors, warnings, seen = [], [], set()
    by_cat = Counter(f.get("category") for f in findings or [] if isinstance(f, dict))
    for row in coverage:
        if not isinstance(row, dict):
            errors.append("coverage_row_not_object"); continue
        cat = row.get("category")
        if cat not in FINDING_CATEGORIES: errors.append(f"bad_coverage_category:{cat}"); continue
        if cat in seen: errors.append(f"duplicate_coverage_category:{cat}")
        seen.add(cat)
        if row.get("status") not in COVERAGE_STATUS:
            errors.append(f"bad_coverage_status:{cat}={row.get('status')}")
        if row.get("status") in ("pending","not_checked") and not str(row.get("reason") or "").strip():
            errors.append(f"coverage_reason_missing:{cat}({row.get('status')}须写理由)")
        if not row.get("sections"):
            warnings.append(f"coverage_sections_empty:{cat}(须写覆盖章节)")
        fc = row.get("finding_count")
        if fc is None:
            warnings.append(f"coverage_finding_count_missing:{cat}(须填条数与台账对账)")
        elif findings is not None and fc != by_cat.get(cat, 0):
            errors.append(f"coverage_count_mismatch:{cat} 矩阵={fc} 台账={by_cat.get(cat,0)}")
        cat_types = [f.get("finding_type") for f in findings or []
                     if isinstance(f, dict) and f.get("category") == cat]
        if row.get("status") == "pass" and any(ft != "pass" for ft in cat_types):
            warnings.append(f"coverage_pass_but_has_issues:{cat}")
        if row.get("status") == "issue" and not any(
                ft in ("error", "insufficient_evidence", "norm_issue") for ft in cat_types):
            warnings.append(f"coverage_issue_without_issue_findings:{cat}"
                            "(状态 issue 却无问题类 finding,核对状态或补台账)")
    missing = sorted(FINDING_CATEGORIES - seen)
    if missing: errors.append(f"coverage_categories_missing:{','.join(missing)}")
    return {"status":"pass" if not errors else "blocked","errors":errors,"warnings":warnings,
            "categories_covered":sorted(seen)}

def validate_numeric_checks(checks):
    """跨位置数值一致性 + 百分比复算。values 为同量在摘要/正文/表/图的值。"""
    if checks is None:
        return {"status":"not_provided","results":[],"warnings":["numeric_checks未提供:关键量须填表D机读版"]}
    results, warnings, errors, seen_ids = [], [], [], set()
    for c in checks:
        if not isinstance(c, dict):
            errors.append("numeric_check_not_object"); continue
        cid = c.get("id") or c.get("label") or "?"
        if cid in seen_ids: errors.append(f"duplicate_numeric_check_id:{cid}")
        seen_ids.add(cid)
        if not str(c.get("label") or "").strip():
            warnings.append(f"numeric_check_no_label:{cid}(须写量名+单位+分母+时间窗)")
        issues = []
        raw_vals = c.get("values") or {}
        if not isinstance(raw_vals, dict):
            errors.append(f"numeric_values_not_object:{cid}"); raw_vals = {}
        vals = {k: v for k, v in raw_vals.items()
                if isinstance(v,(int,float)) and not isinstance(v,bool)}
        if len(vals) >= 2:
            lo, hi = min(vals.values()), max(vals.values())
            tol = c.get("tolerance")
            if tol is None:  # 默认容差:末位四舍五入量级,取相对0.1%与绝对0.05较大者
                tol = max(0.05, abs(hi) * 0.001)
            if hi - lo > tol:
                issues.append(f"cross_location_mismatch:{cid} {vals} 差={hi-lo:.4g}>容差{tol:.4g}")
        num, den, rep = c.get("numerator"), c.get("denominator"), c.get("reported_percent")
        recomputed = None
        def _is_num(x): return isinstance(x,(int,float)) and not isinstance(x,bool)
        if _is_num(den) and den <= 0:
            issues.append(f"denominator_nonpositive:{cid} 分母={den}")
        if _is_num(num) and num < 0:
            issues.append(f"numerator_negative:{cid} 分子={num}")
        if _is_num(num) and _is_num(den) and den > 0:
            recomputed = round(100.0 * num / den, 4)
            if _is_num(rep) and abs(recomputed - rep) > 0.1:
                issues.append(f"percent_recompute_mismatch:{cid} 报告={rep}% 复算={recomputed}% ({num}/{den})")
            if num > den and c.get("percent_of_total", True):
                issues.append(f"numerator_exceeds_denominator:{cid} {num}>{den}")
        if not vals and recomputed is None:
            warnings.append(f"numeric_check_empty:{cid}(无values也无分子分母)")
        results.append({"id":cid,"label":c.get("label"),"values":vals,
                        "recomputed_percent":recomputed,"issues":issues,
                        "verdict":"fail" if issues else "pass"})
    return {"status":"blocked" if errors else
            ("pass" if all(r["verdict"]=="pass" for r in results) else "issues_found"),
            "results":results,"warnings":warnings,"errors":errors}

def validate_unverifiable(items, claims):
    if items is None:
        return {"status":"not_provided","warnings":["unverifiable未提供:无法核实项须登记(无则填空数组)"]}
    errors, seen = [], set()
    for it in items:
        if not isinstance(it, dict):
            errors.append("unverifiable_not_object"); continue
        iid = it.get("item_id") or "?"
        if iid in seen: errors.append(f"duplicate_unverifiable_id:{iid}")
        seen.add(iid)
        for f in ("locator","what_missing","disposition"):
            if not str(it.get(f) or "").strip(): errors.append(f"unverifiable_missing_{f}:{iid}")
        attempts = it.get("attempts")
        if not isinstance(attempts, list) or not any(str(a).strip() for a in attempts):
            errors.append(f"unverifiable_no_attempts:{iid}(须记已尝试路径,证明非未查)")
    # support=unjudgeable 的主张必须在登记表中出现(按 claim_id 或 item_id 引用)
    registered = {str(it.get("claim_id") or it.get("item_id"))
                  for it in items if isinstance(it, dict)}
    for cl in claims or []:
        if cl.get("support_verdict") == "unjudgeable" and str(cl.get("id")) not in registered:
            errors.append(f"unjudgeable_not_registered:{cl.get('id')}")
    return {"status":"pass" if not errors else "blocked","errors":errors,
            "unverifiable_total":len(items)}

def support_issues(cl):
    """支持判定四级与证据层级/超出维度的自洽性(语义判定本身靠人工读原文)。"""
    issues = []
    sv, vl = cl.get("support_verdict"), cl.get("verification_level")
    dims = cl.get("exceeded_dimensions") or []
    if sv is not None and sv not in SUPPORT_VERDICTS:
        issues.append(f"support_verdict_unknown_value:{sv}")
    if vl is not None and vl not in VERIFY_LEVELS:
        issues.append(f"verification_level_unknown_value:{vl}")
    for d in dims:
        if d not in EXCEEDED_DIMS: issues.append(f"exceeded_dimension_unknown_value:{d}")
    if sv == "full" and dims:
        issues.append(f"support_full_but_dimensions_exceeded:{dims}(完全支持不得有超出维度)")
    if sv == "partial" and not dims:
        issues.append("support_partial_without_dimensions:部分支持须指明超出维度(对象/干预/结局/数值/时间/确定性/方向/场景)")
    if sv in ("full","partial","none") and vl in ("not_checked","intext_only",None):
        issues.append(f"support_judged_without_source_text:判定={sv}但核查层级={vl or '未填'},须读摘要/全文或改unjudgeable")
    if sv in ("full","partial","none") and not str(cl.get("source_quote") or "").strip():
        issues.append("support_without_source_quote:支持判定须附来源对应片段")
    if vl == "abstract" and sv == "full" and cl.get("claim_type") in ("numeric","method"):
        issues.append("abstract_only_full_support:仅摘要对数值/方法细节主张上限为部分支持并声明")
    return issues

def verify(data):
    if not isinstance(data, dict):
        data = {}
    claims = data.get("claims") if isinstance(data.get("claims"), list) else []
    refs = [r for r in data.get("references", []) if isinstance(r, dict)] \
        if isinstance(data.get("references"), list) else []
    claims = [c for c in claims if isinstance(c, dict)]
    ref_by_key, findings = {}, []
    for r in refs:
        k = r.get("key")
        if k in ref_by_key: findings.append({"type":"duplicate_reference_key","key":k,"severity":"error"})
        ref_by_key[k] = r
        for iss in check_reference(r):
            findings.append({"type":"reference_format","key":k,"detail":iss,
                             "severity":"error" if iss.startswith(("missing","source_retracted")) else "warning"})
    # 元数据一致性:同 DOI、同题名重复著录、同作者同年歧义
    def _norm_doi(d):
        s = str(d).strip().lower()
        for pre in ("https://doi.org/", "http://doi.org/", "doi:"):
            if s.startswith(pre): s = s[len(pre):]
        return s
    for doi,c in Counter(_norm_doi(r["doi"]) for r in refs if r.get("doi")).items():
        if c>1: findings.append({"type":"duplicate_doi","doi":doi,"count":c,"severity":"warning"})
    title_groups = defaultdict(list)
    for r in refs:
        if norm_title(r.get("title")): title_groups[norm_title(r.get("title"))].append(r.get("key"))
    for t,ks in title_groups.items():
        if len(ks)>1: findings.append({"type":"duplicate_title","keys":ks,"severity":"warning",
                                        "detail":"同一题名重复著录两键,引用计数虚增风险"})
    ay_groups = defaultdict(list)
    for r in refs:
        sn = first_author_surname(r.get("authors"))
        if sn and r.get("year"): ay_groups[(sn,r["year"])].append(r)
    for (sn,yr),rs in ay_groups.items():
        if len(rs)>1 and len({norm_title(r.get("title")) for r in rs})>1:
            findings.append({"type":"same_author_year_ambiguity","author":sn,"year":yr,
                             "keys":[r.get("key") for r in rs],"severity":"warning",
                             "detail":"同作者同年多篇,正文引用须带a/b后缀消歧"})
    cited, claim_results = set(), []
    ref_claim_count = Counter()
    seen_claim_ids = Counter(str(cl.get("id")) for cl in claims if cl.get("id"))
    for cl in claims:
        keys = cl.get("citation_keys") or []
        if not isinstance(keys, list):
            keys = [keys]
        cited.update(keys); ref_claim_count.update(keys)
        issues, best = [], 0
        if not cl.get("id"):
            issues.append("claim_id_missing:主张须编号(C1..Cn)供表C/台账回指")
        elif seen_claim_ids[str(cl["id"])] > 1:
            issues.append(f"duplicate_claim_id:{cl['id']}")
        if not str(cl.get("text") or "").strip():
            issues.append("claim_text_missing:主张须登记原文")
        if not keys: issues.append("no_citation:主张无引用支撑")
        # 表C完整性:带引用主张必须有支持判定与核查层级;无引用不得判支持
        if keys and not cl.get("support_verdict"):
            issues.append("support_verdict_missing:带引用主张须填四级支持判定"
                          "(full/partial/none/unjudgeable),不得只查存在性")
        if keys and not cl.get("verification_level"):
            issues.append("verification_level_missing:须声明核查层级"
                          "(fulltext/abstract/intext_only/not_checked)")
        if not keys and cl.get("support_verdict") in ("full", "partial", "none"):
            issues.append("support_judged_without_citation:无引用主张不得判支持/不支持,"
                          "改记无引用并登记待补证")
        if not str(cl.get("locator") or "").strip():
            issues.append("claim_locator_missing:主张须有定位串(章节+段/页/表图号)")
        if cl.get("claim_type") == "numeric" and not cl.get("numbers"):
            issues.append("numeric_claim_without_numbers:数值型主张须登记数值/单位/分母/时间窗")
        if len(keys) >= 6:
            issues.append(f"citation_stacking:{len(keys)}条引用堆叠支撑单一主张,须逐条核哪条真支持、删装饰性引用")
        if cl.get("secondary_citation"):
            issues.append("secondary_citation:二手引用,数据/结论应直引原始研究,综述转述须标注")
        for k in keys:
            if k not in ref_by_key:
                issues.append(f"citation_not_found:{k}（引用不存在于参考文献表）")
            else:
                best = max(best, EVIDENCE_RANK.get(ref_by_key[k].get("evidence_level","unknown"),0))
                ps = ref_by_key[k].get("publication_status")
                if ps == "retracted": issues.append(f"cites_retracted_source:{k}")
                elif ps == "preprint": issues.append(f"cites_preprint:{k}(正文须标注预印本状态)")
        strength = cl.get("strength","descriptive")
        levels = [ref_by_key[k].get("evidence_level","unknown") for k in keys if k in ref_by_key]
        manual = bool(levels) and all(lv in NON_HIERARCHY for lv in levels)
        if strength not in REQUIRED: issues.append(f"strength_unknown_value:{strength}")
        elif manual:
            pass
        elif keys and all(k in ref_by_key for k in keys):
            if best == 0: issues.append("evidence_level_unknown:无法判定强度是否匹配，须人工核原文")
            elif best < REQUIRED[strength]:
                issues.append(f"strength_exceeds_evidence:主张={strength}需≥{REQUIRED[strength]}级，最高证据={best}级")
        text = str(cl.get("text") or "")
        if any(w in text for w in STRONG_WORDS) and strength in ("association","descriptive","speculative"):
            issues.append("wording_stronger_than_declared_strength:正文含强因果词但标注强度较低")
        if strength in ("causal","efficacy") and any(w in text for w in HEDGE_WORDS) and not any(w in text for w in STRONG_WORDS):
            issues.append("wording_hedged_but_strength_high:正文为推测语气却标注因果/疗效")
        for yr in re.findall(r"[(（][^)）]*?((?:19|20)\d{2})[)）]", text):
            years = {ref_by_key[k].get("year") for k in keys if k in ref_by_key}
            if years and int(yr) not in years:
                issues.append(f"intext_year_mismatch:正文{yr} vs 文献{sorted(y for y in years if y)}")
        # 正文作者姓氏 vs 文献表第一作者(形如 (Smith, 2020) / Smith et al. (2020))
        surnames = {first_author_surname(ref_by_key[k].get("authors")) for k in keys if k in ref_by_key}
        surnames.discard("")
        for name in re.findall(r"[(（]\s*([A-Za-z][A-Za-z\-']+)[^)）]*?(?:19|20)\d{2}", text) + \
                    re.findall(r"\b([A-Z][A-Za-z\-']+)\s+et al\.?\s*[(（](?:19|20)\d{2}", text):
            if surnames and name.lower() not in surnames:
                issues.append(f"intext_author_mismatch:正文{name} vs 文献表第一作者{sorted(surnames)}")
        issues.extend(support_issues(cl))
        if cl.get("support_verdict") == "none":
            issues.append("support_none:来源不支持该主张(语义判定)")
        elif cl.get("support_verdict") in ("partial","unjudgeable"):
            issues.append(f"support_{cl['support_verdict']}:支持判定为{'部分支持,须按超出维度改写' if cl['support_verdict']=='partial' else '无法判定,已登记待复核'}")
        verdict = "fail" if any(s in i for i in issues for s in
                    ("not_found","no_citation","exceeds_evidence","cites_retracted",
                     "support_full_but","support_judged_without","support_none",
                     "duplicate_claim_id")) \
                  else ("review" if issues else "pass")
        claim_results.append({"claim_id":cl.get("id"),"verdict":verdict,"issues":issues,
                              "best_evidence_rank":best,"citation_keys":keys,
                              "support_verdict":cl.get("support_verdict"),
                              "verification_level":cl.get("verification_level"),
                              "strength_check":"manual_semantic" if manual else "hierarchy"})
    # 单一来源支撑过多强主张:集中度风险(该来源若不支持,多条结论连带)
    strong_by_ref = Counter()
    for cl in claims:
        if cl.get("strength") in ("causal","efficacy"):
            strong_by_ref.update(cl.get("citation_keys") or [])
    for k,c in strong_by_ref.items():
        if c >= 4:
            findings.append({"type":"single_source_concentration","key":k,"strong_claims":c,
                             "severity":"warning","detail":"单一来源支撑≥4条因果/疗效主张,须逐条语义对齐并评估连带风险"})
    orphans = [k for k in ref_by_key if k not in cited]
    for k in orphans:
        findings.append({"type":"orphan_reference","key":k,"severity":"warning",
                         "detail":"参考文献未被任何主张引用"})
    fv = validate_findings(data.get("findings"))
    cov_v = validate_coverage(data.get("coverage"), data.get("findings"))
    summary = {"claims_total":len(claims),
               "support_verdict_missing":sum(
                   1 for c in claim_results
                   if any("support_verdict_missing" in i for i in c["issues"])),
               "verification_levels":dict(Counter(
                   c["verification_level"] for c in claim_results
                   if c["verification_level"])),
               "findings_total":fv["findings_total"],
               "findings_by_category":fv["by_category"],
               "findings_by_severity":fv["by_severity"],
               "categories_missing":fv["categories_missing"],
               "pass":sum(c["verdict"]=="pass" for c in claim_results),
               "review":sum(c["verdict"]=="review" for c in claim_results),
               "fail":sum(c["verdict"]=="fail" for c in claim_results),
               "support_verdicts":dict(Counter(c["support_verdict"] for c in claim_results if c["support_verdict"])),
               "references_total":len(refs),"orphan_references":orphans}
    return {"rules_version":RULES_VERSION,"summary":summary,
            "claim_results":claim_results,"reference_findings":findings,
            "findings_validation":fv,
            "coverage_validation":cov_v,
            "numeric_validation":validate_numeric_checks(data.get("numeric_checks")),
            "unverifiable_validation":validate_unverifiable(data.get("unverifiable"), claims),
            "note":"存在性仅核对输入材料内部一致性；文献是否真实存在、原文是否支持主张，须查原文并记入 evidence，未查者不得写成已核实。"}

def self_test():
    data = {"claims":[
        {"id":"C1","text":"该干预导致症状改善 (Li, 2021)。","locator":"§Intro ¶2","citation_keys":["li2021"],"strength":"causal",
         "support_verdict":"full","verification_level":"fulltext","source_quote":"symptoms improved vs control"},
        {"id":"C2","text":"该药治愈了疾病。","locator":"§Intro ¶3","citation_keys":["wang2020"],"strength":"efficacy"},
        {"id":"C3","text":"某因素与结局相关。","locator":"§Discussion ¶1","citation_keys":["ghost2099"],"strength":"association"},
        {"id":"C4","text":"无引用的断言。","locator":"§Discussion ¶2","citation_keys":[],"strength":"descriptive"}],
      "references":[
        {"key":"li2021","authors":"Li A","year":2021,"title":"RCT of X","venue":"J Test","doi":"10.1000/xyz123","evidence_level":"rct","publication_status":"published"},
        {"key":"wang2020","authors":"Wang B","year":2020,"title":"Case report","venue":"","doi":"bad-doi","evidence_level":"case_series"},
        {"key":"orphan2019","authors":"Zhao C","year":2019,"title":"Unused","venue":"J","evidence_level":"cohort"}]}
    r = verify(data)
    v = {c["claim_id"]:c["verdict"] for c in r["claim_results"]}
    assert v == {"C1":"pass","C2":"fail","C3":"fail","C4":"fail"}, v
    assert r["summary"]["orphan_references"] == ["orphan2019"]
    assert any(f["type"]=="reference_format" for f in r["reference_findings"])
    nh = verify({"claims":[{"id":"C9","text":"该常数取值为 3.1 (Data, 2022)。","locator":"§Methods ¶1",
                            "citation_keys":["ds2022"],"strength":"descriptive",
                            "support_verdict":"full","verification_level":"fulltext",
                            "source_quote":"constant = 3.1"}],
                 "references":[{"key":"ds2022","authors":"Data Team","year":2022,
                                "title":"Dataset","venue":"Repo","evidence_level":"dataset"}]})
    assert nh["claim_results"][0]["verdict"] == "pass", nh
    assert nh["claim_results"][0]["strength_check"] == "manual_semantic"
    good = [{"finding_id":"F1","category":"statistics","finding_type":"error",
             "severity":"major","locator":"Results para 2","quote":"p=0.04",
             "basis":"表2 同一检验 p=0.40","revision":"核对原始输出后统一为复算值并注明检验方法"}]
    assert validate_findings(good)["status"] == "pass"
    assert validate_findings(good)["categories_missing"]
    assert validate_findings([dict(good[0], quote="")])["status"] == "blocked"
    # pending 缺 missing_info 拦截;pass 配 major 拦截
    assert validate_findings([dict(good[0], finding_type="pending", severity="minor")])["status"] == "blocked"
    assert validate_findings([dict(good[0], finding_type="pass")])["status"] == "blocked"
    # 支持判定自洽:full+超出维度、未读原文就判 full、partial 无维度
    bad_support = verify({"claims":[
        {"id":"S1","text":"x (Li, 2021)","locator":"§1","citation_keys":["li2021"],"strength":"descriptive",
         "support_verdict":"full","exceeded_dimensions":["population"],"verification_level":"fulltext","source_quote":"q"},
        {"id":"S2","text":"y (Li, 2021)","locator":"§1","citation_keys":["li2021"],"strength":"descriptive",
         "support_verdict":"partial","verification_level":"not_checked"}],
        "references":[data["references"][0]]})
    s1 = bad_support["claim_results"][0]["issues"]; s2 = bad_support["claim_results"][1]["issues"]
    assert any("support_full_but" in i for i in s1), s1
    assert any("partial_without_dimensions" in i for i in s2) and any("without_source" in i for i in s2), s2
    # 元数据:同题名重复、同作者同年歧义、撤稿、作者姓氏不符、引用堆叠、二手引用
    meta = verify({"claims":[{"id":"M1","text":"结论 (Smith, 2020)。","locator":"§2","strength":"descriptive",
                              "citation_keys":["a","b","c","d","e","f"],"secondary_citation":True}],
        "references":[
            {"key":"a","authors":"Jones A","year":2020,"title":"Same Title","venue":"J","evidence_level":"cohort","publication_status":"retracted"},
            {"key":"b","authors":"Jones A","year":2020,"title":"Other Title","venue":"J","evidence_level":"cohort"},
            {"key":"c","authors":"Kim C","year":2019,"title":"Same Title","venue":"J","evidence_level":"cohort"},
            {"key":"d","authors":"Lee D","year":2018,"title":"T4","venue":"J","evidence_level":"cohort"},
            {"key":"e","authors":"Park E","year":2017,"title":"T5","venue":"J","evidence_level":"cohort"},
            {"key":"f","authors":"Choi F","year":2016,"title":"T6","venue":"J","evidence_level":"cohort"}]})
    types = {f["type"] for f in meta["reference_findings"]}
    assert {"duplicate_title","same_author_year_ambiguity"} <= types, types
    mi = meta["claim_results"][0]["issues"]
    assert any("citation_stacking" in i for i in mi) and any("secondary_citation" in i for i in mi)
    assert any("cites_retracted" in i for i in mi) and any("intext_author_mismatch" in i for i in mi), mi
    # 数值复算与跨位置
    nv = validate_numeric_checks([
        {"id":"N1","label":"有效率","values":{"abstract":62.5,"table":62.5},"numerator":25,"denominator":40,"reported_percent":62.5},
        {"id":"N2","label":"n","values":{"abstract":120,"body":118}},
        {"id":"N3","label":"占比","numerator":1,"denominator":3,"reported_percent":50.0}])
    assert [x["verdict"] for x in nv["results"]] == ["pass","fail","fail"], nv
    # 覆盖矩阵与无法核实登记
    cov = [{"category":c,"sections":["全文"],"status":"issue","finding_count":(1 if c=="statistics" else 0)}
           for c in sorted(FINDING_CATEGORIES)]
    assert validate_coverage(cov, good)["status"] == "pass"
    assert validate_coverage(cov[:-1], good)["status"] == "blocked"
    assert validate_coverage([dict(cov[0], status="not_checked")]+cov[1:], good)["status"] == "blocked"
    uv = validate_unverifiable([{"item_id":"U1","claim_id":"C7","locator":"§3","what_missing":"原文全文",
                                 "attempts":["DOI检索"],"disposition":"pending"}],
                                [{"id":"C7","support_verdict":"unjudgeable"}])
    assert uv["status"] == "pass", uv
    assert validate_unverifiable([], [{"id":"C7","support_verdict":"unjudgeable"}])["status"] == "blocked"
    anim = verify({"claims":[{"id":"A1","text":"小鼠中观察到该通路激活 (Chen, 2019)。","locator":"§1",
        "citation_keys":["chen2019"],"strength":"descriptive","support_verdict":"partial",
        "exceeded_dimensions":["population"],"verification_level":"abstract","source_quote":"pathway activated in mice"}],
        "references":[{"key":"chen2019","authors":"Chen C","year":2019,"title":"Mech","venue":"J","evidence_level":"animal"}]})
    assert anim["claim_results"][0]["verdict"] == "review", anim["claim_results"]
    # citation-rules-3.1:带引用缺支持判定/核查层级、重复 claim_id、无引用判支持、DOI 前缀归一
    miss = verify({"claims":[
        {"id":"X1","text":"a (Li, 2021)","locator":"§1","citation_keys":["li2021"],
         "strength":"descriptive"},
        {"id":"X1","text":"b","locator":"§2","citation_keys":[],
         "strength":"descriptive","support_verdict":"full"}],
        "references":[data["references"][0],
                      dict(data["references"][0], key="li2021b",
                           doi="https://doi.org/10.1000/XYZ123")]})
    xi = [i for c in miss["claim_results"] for i in c["issues"]]
    assert any("support_verdict_missing" in i for i in xi), xi
    assert any("verification_level_missing" in i for i in xi), xi
    assert any("duplicate_claim_id" in i for i in xi), xi
    assert any("support_judged_without_citation" in i for i in xi), xi
    assert miss["summary"]["support_verdict_missing"] == 1
    assert any(f["type"] == "duplicate_doi" for f in miss["reference_findings"])
    # 数值校验:分母非正/重复 id 拦截;覆盖状态与台账不一致警告
    nv2 = validate_numeric_checks([
        {"id":"N1","label":"占比","numerator":5,"denominator":0},
        {"id":"N1","label":"占比2","values":{"body":3}}])
    assert nv2["status"] == "blocked" and nv2["results"][0]["verdict"] == "fail", nv2
    cov2 = validate_coverage(
        [dict(c, status="issue", finding_count=(1 if c["category"]=="statistics" else 0))
         for c in cov], good)
    assert any("coverage_issue_without_issue_findings" in w
               for w in cov2["warnings"]), cov2
    assert verify({"claims":"bad","references":42})["summary"]["claims_total"] == 0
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
