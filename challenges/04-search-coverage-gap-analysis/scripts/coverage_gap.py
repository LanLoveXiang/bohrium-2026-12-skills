#!/usr/bin/env python3
"""Search coverage & gap analysis against an INDEPENDENT reference set.

Core invariant: coverage = matched_reference / total_reference, where the
reference set comes from OUTSIDE the search being evaluated (gold-standard
bibliography, prior systematic review, expert list, citation chasing).
The retrieved set must NEVER define the denominator -- that yields a
tautological 100%. If the input declares the reference set was derived from
the search results, the tool refuses to call the number "coverage" and
reports it as invalid with status flags.

Input JSON:
{"reference_set":{"provenance":"...","independent":true,
                  "records":[{"id":"G1","doi":"...","title":"...","year":2020,
                              "indexed_in_searched_sources":true,
                              "query_terms_present":false,"synonym_present":true,
                              "excluded_by_limits":"language",
                              "was_retrieved_but_screened_out":false,
                              "evidence":"where this was checked"}]},
 "retrieved":[{"id":"S1","doi":"...","title":"...","source":"PubMed"}],
 "supplementary_retrieved":[... optional, after gap-filling searches ...],
 "query_terms":["..."]}
Matching: normalized DOI first, then exact normalized title, then fuzzy
title >=0.95 (flagged as fuzzy match, listed separately for verification).
Miss attribution taxonomy (deterministic priority, evidence required,
otherwise unknown_insufficient_evidence -- never guessed):
  screening_error > filter_excluded > not_indexed > terminology_mismatch
  > syntax_or_field_error > unknown_insufficient_evidence
Optional v4 fields: reference records may carry evidence_anchor
{file,field,record_id,value} (field-level anchor for the attribution) and
authors/year (title matches are flagged, not rejected, on year/author
mismatch); reference_set may carry version (frozen-set version, echoed with
a denominator fingerprint). Output adds hit_matrix (one row per deduped
reference item), coverage_excluding_fuzzy (conservative coverage),
identifier_conflicts, per-iteration newly_matched_ids/marginal gain with
zero-gain (empty supplementary search) flags, and supplementary marginal
benefit + still-missed attribution + stop assessment.
Optional v3 fields: reference records may carry usable=false or
status in {retracted,unavailable,identifier_anomaly,withdrawn} (gross vs
evaluable denominator, both reported); reference_graph edges
[{from,to}] (retained citation graph, dangling endpoints reported);
iterations [{iteration,query,source,retrieved:[records]}] for organizer-local
incremental import states and cumulative coverage per iteration.
Usage: coverage_gap.py input.json [output.json] | --self-test
"""
import hashlib, json, re, sys, unicodedata
from difflib import SequenceMatcher

def norm_doi(doi):
    if not doi: return None
    d = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", str(doi).strip().lower())
    return d.rstrip(" .;,)") or None

def norm_title(t):
    t = unicodedata.normalize("NFKC", str(t or "")).lower()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\u4e00-\u9fff]+", " ", t)).strip()

def match_ref(ref, retrieved):
    """Return (matched_record, basis) or (None, None)."""
    rd, rt = norm_doi(ref.get("doi")), norm_title(ref.get("title"))
    for r in retrieved:
        if rd and norm_doi(r.get("doi")) == rd:
            return r, "doi"
    for r in retrieved:
        if rt and norm_title(r.get("title")) == rt:
            if rd and norm_doi(r.get("doi")) and norm_doi(r.get("doi")) != rd:
                continue  # same title, different DOI: not the same item
            return r, "exact_title"
    best, best_ratio = None, 0.0
    for r in retrieved:
        if rd and norm_doi(r.get("doi")) and norm_doi(r.get("doi")) != rd:
            continue  # different DOI on both sides: never fuzzy-match across identifiers
        if rt and norm_title(r.get("title")):
            ratio = SequenceMatcher(None, rt, norm_title(r.get("title"))).ratio()
            if ratio > best_ratio:
                best, best_ratio = r, ratio
    if best is not None and best_ratio >= 0.95:
        return best, f"fuzzy_title_{best_ratio:.3f}"
    return None, None

def attribute_miss(ref, query_terms):
    """Classify one missed reference item. Evidence-gated: without the
    diagnostic fields the answer is unknown, not a plausible story."""
    ev = ref.get("evidence")
    def out(code, why):
        return {"reason_code": code, "explanation": why,
                "evidence": ev, "evidence_missing": not bool(ev)}
    if ref.get("was_retrieved_but_screened_out"):
        return out("screening_error", "曾被检出但在筛选阶段被误排，须复核筛选台账并恢复")
    if ref.get("excluded_by_limits"):
        return out("filter_excluded",
                   f"被限定条件排除（{ref['excluded_by_limits']}）：年份/语言/文献类型/全文限定须逐项复核是否合理")
    if ref.get("indexed_in_searched_sources") is False:
        return out("not_indexed", "未被所检数据库收录，属数据库覆盖缺口，须补检其他来源而非改检索式")
    if ref.get("query_terms_present") is False and ref.get("synonym_present"):
        return out("terminology_mismatch",
                   "题名/摘要未用检索词而用了同义词/旧称/缩写，须把该同义词补入检索式并复检")
    if ref.get("query_terms_present") is False:
        return out("terminology_mismatch",
                   "题名/摘要不含任一检索词，须检查同义词、主题词与自由词组合")
    if ref.get("indexed_in_searched_sources") and ref.get("query_terms_present"):
        return out("syntax_or_field_error",
                   "已被收录且含检索词却未检出，疑似检索式语法/字段限定/布尔逻辑错误，须逐子句排查")
    return out("unknown_insufficient_evidence",
               "缺少诊断字段（是否被收录/是否含检索词/是否被限定排除），无法归因，须先补查再下结论")

def match_flags(ref, rec, basis):
    """Title-based matches are kept but flagged on year/author mismatch
    (online-vs-print year drift is common; flag for adjudication, do not
    silently reject or silently accept)."""
    flags = []
    if basis != "doi":
        ry, cy = ref.get("year"), rec.get("year")
        if ry and cy and str(ry) != str(cy):
            flags.append(f"year_mismatch ref={ry} retrieved={cy}")
        ra = {norm_title(a).split()[-1] for a in ref.get("authors") or [] if norm_title(a)}
        ca = {norm_title(a).split()[-1] for a in rec.get("authors") or [] if norm_title(a)}
        if ra and ca and not (ra & ca):
            flags.append("author_surname_no_overlap")
    return flags

def identifier_conflicts(ref_records, retrieved):
    """Same normalized title but different DOI on both sides: listed for
    adjudication (preprint vs published version etc.), never auto-matched."""
    out = []
    for ref in ref_records:
        rd, rt = norm_doi(ref.get("doi")), norm_title(ref.get("title"))
        if not (rd and rt):
            continue
        for rec in retrieved:
            cd = norm_doi(rec.get("doi"))
            if cd and cd != rd and norm_title(rec.get("title")) == rt:
                out.append({"reference_id": ref.get("id"), "reference_doi": rd,
                            "retrieved_id": rec.get("id"), "retrieved_doi": cd,
                            "title": ref.get("title"),
                            "disposition": "同题不同 DOI，不自动匹配，逐条人工裁决（预印本/正式版/勘误）"})
    return out

def coverage(ref_records, retrieved):
    matched, missed, fuzzy = [], [], []
    for ref in ref_records:
        rec, basis = match_ref(ref, retrieved)
        if rec is None:
            missed.append(ref)
        else:
            entry = {"reference_id": ref.get("id"), "retrieved_id": rec.get("id"),
                     "source": rec.get("source"), "match_basis": basis,
                     "match_flags": match_flags(ref, rec, basis)}
            matched.append(entry)
            if basis.startswith("fuzzy"):
                fuzzy.append(entry)
    total = len(ref_records)
    return {"reference_total": total, "matched": len(matched), "missed": len(missed),
            "coverage": round(len(matched) / total, 4) if total else None,
            "matched_detail": matched, "fuzzy_matches_needing_verification": fuzzy,
            "_missed_records": missed}


UNUSABLE_STATUS={"retracted","unavailable","identifier_anomaly","withdrawn","撤稿","无法获取","标识异常"}
def is_unusable(ref):
    return ref.get("usable") is False or str(ref.get("status","")).lower() in UNUSABLE_STATUS
def graph_summary(data, deduped_refs):
    edges=(data.get("reference_graph") or {}).get("edges") if isinstance(data.get("reference_graph"),dict) else data.get("reference_graph")
    if edges is None:
        edges=[]
        for r in deduped_refs:
            for to in r.get("references") or []: edges.append({"from":r.get("id"),"to":to})
            for frm in r.get("cited_by") or []: edges.append({"from":frm,"to":r.get("id")})
    ids={r.get("id") for r in deduped_refs}
    dangling=[e for e in edges if e.get("from") not in ids or e.get("to") not in ids]
    degree={}
    for e in edges:
        for k in ("from","to"):
            if e.get(k) in ids: degree[e[k]]=degree.get(e[k],0)+1
    return {"edges_total":len(edges),"dangling_edges":dangling,
            "nodes_with_edges":len(degree),
            "isolated_reference_ids":[r.get("id") for r in deduped_refs if degree.get(r.get("id"),0)==0]}
def iteration_summary(data, deduped_refs):
    out=[]; cumulative=[]; prev_ids=set(); prev_cov=None
    for it in data.get("iterations") or []:
        recs=it.get("retrieved") or []
        cumulative=cumulative+recs
        c=coverage(deduped_refs,cumulative); c.pop("_missed_records")
        states={}
        for r in recs: states[r.get("import_state","unspecified")]=states.get(r.get("import_state","unspecified"),0)+1
        cur_ids={m["reference_id"] for m in c["matched_detail"]}
        newly=sorted(cur_ids-prev_ids)
        out.append({"iteration":it.get("iteration"),"query":it.get("query"),
                    "source":it.get("source"),"imported":len(recs),
                    "import_states":states,"cumulative_matched":c["matched"],
                    "cumulative_coverage":c["coverage"],
                    "newly_matched_ids":newly,"newly_matched_count":len(newly),
                    "marginal_coverage_gain":(round(c["coverage"]-prev_cov,4)
                        if c["coverage"] is not None and prev_cov is not None else None),
                    "zero_gain":len(newly)==0,
                    "zero_gain_note":("本轮无新增命中：补检空转，不得宣称遗漏下降；"
                        "按停止规则评估是否终止补检" if not newly else None)})
        prev_ids, prev_cov = cur_ids, c["coverage"]
    return out

def analyze(data):
    ref_block = data.get("reference_set", {})
    ref_records = ref_block.get("records", [])
    retrieved = data.get("retrieved", [])
    warnings = []
    # deduplicate reference set itself; duplicates would inflate denominator
    seen, deduped_refs, ref_dups = set(), [], []
    for r in ref_records:
        key = norm_doi(r.get("doi")) or norm_title(r.get("title"))
        if key and key in seen:
            ref_dups.append(r.get("id")); continue
        seen.add(key); deduped_refs.append(r)
    if ref_dups:
        warnings.append(f"参考集内部重复 {ref_dups}，已去重后计算分母，原始条数 {len(ref_records)}")
    independent = ref_block.get("independent")
    if independent is not True:
        warnings.append("参考集独立性未确认（independent 非 true）：若参考集来自本次检索结果本身，"
                        "覆盖率是同义反复、恒为虚高，不得作为覆盖率报告")
    if not ref_block.get("provenance"):
        warnings.append("参考集未注明来源（provenance 缺失），覆盖率的分母不可审计")
    base = coverage(deduped_refs, retrieved)
    missed_records = base.pop("_missed_records")
    query_terms = data.get("query_terms", [])
    attribution = []
    for ref in missed_records:
        a = attribute_miss(ref, query_terms)
        attribution.append({"reference_id": ref.get("id"), "doi": ref.get("doi"),
                            "title": ref.get("title"),
                            "evidence_anchor": ref.get("evidence_anchor"),
                            "evidence_anchor_missing": not bool(ref.get("evidence_anchor")),
                            **a})
    # v4 input hygiene: unmatchable refs, retrieved duplicates, missing source
    unmatchable = [r.get("id") for r in deduped_refs
                   if not norm_doi(r.get("doi")) and not norm_title(r.get("title"))]
    if unmatchable:
        warnings.append(f"参考记录缺 DOI 且缺题名、无法匹配 {unmatchable}：保留在分母并标标识异常，不得删除")
    if not deduped_refs:
        warnings.append("参考集为空：覆盖率不可计算（null），不得报告 0 或 100%")
    if deduped_refs and not retrieved:
        warnings.append("检出集为空：覆盖率为 0 属实，但须区分『检索无结果』与『来源超时/接口异常未导入』，后者标不可评价")
    ret_keys, ret_dups = set(), []
    for r in retrieved:
        k = norm_doi(r.get("doi")) or norm_title(r.get("title"))
        if k and k in ret_keys:
            ret_dups.append(r.get("id"))
        ret_keys.add(k)
    if ret_dups:
        warnings.append(f"检出集内部重复 {ret_dups}：不影响分子（按参考条目计数），但检出总数不得用作覆盖率证据")
    no_source = [r.get("id") for r in retrieved if not r.get("source")]
    if no_source:
        warnings.append(f"检出记录缺 source 字段 {no_source}：来源级覆盖率不含这些记录，须声明")
    anchor_missing = [a["reference_id"] for a in attribution if a["evidence_anchor_missing"]]
    if attribution and anchor_missing:
        warnings.append(f"漏检归因缺字段级证据锚点（evidence_anchor: file/field/record_id/value）"
                        f" {len(anchor_missing)}/{len(attribution)} 条 {anchor_missing}：补锚点后才可逐条复核")
    by_reason = {}
    for a in attribution:
        by_reason[a["reason_code"]] = by_reason.get(a["reason_code"], 0) + 1
    sources = sorted({r.get("source") for r in retrieved if r.get("source")})
    per_source = {}
    for s in sources:
        c = coverage(deduped_refs, [r for r in retrieved if r.get("source") == s])
        c.pop("_missed_records")
        per_source[s] = {"matched": c["matched"], "coverage": c["coverage"]}
    # v3: gross vs evaluable denominator, unique source contribution, reconciliation
    unusable=[r for r in deduped_refs if is_unusable(r)]
    evaluable=[r for r in deduped_refs if not is_unusable(r)]
    eval_cov=coverage(evaluable,retrieved); eval_cov.pop("_missed_records")
    matched_ids={m["reference_id"] for m in base["matched_detail"]}
    source_hits={}
    for src in sources:
        c=coverage(deduped_refs,[r for r in retrieved if r.get("source")==src]); c.pop("_missed_records")
        source_hits[src]={m["reference_id"] for m in c["matched_detail"]}
    unique_hits={src:sorted(ids-set().union(*[v for k,v in source_hits.items() if k!=src]) if len(source_hits)>1 else ids)
                 for src,ids in source_hits.items()}
    for src in per_source:
        per_source[src]["unique_matched_ids"] = unique_hits.get(src, [])
        per_source[src]["unique_matched_count"] = len(unique_hits.get(src, []))
    fuzzy_n = len(base["fuzzy_matches_needing_verification"])
    flagged = [m for m in base["matched_detail"] if m.get("match_flags")]
    if flagged:
        warnings.append(f"题名匹配存在年份/作者不一致标记 {[m['reference_id'] for m in flagged]}："
                        "保留匹配但须逐条裁决并记录，不得静默接受")
    conflicts = identifier_conflicts(deduped_refs, retrieved)
    if conflicts:
        warnings.append(f"标识冲突（同题不同 DOI）{len(conflicts)} 条：已单列 identifier_conflicts，裁决前按漏检计")
    fingerprint = hashlib.sha256("\n".join(sorted(
        f"{r.get('id')}|{norm_doi(r.get('doi')) or norm_title(r.get('title'))}"
        for r in deduped_refs)).encode("utf-8")).hexdigest()[:16]
    unknown_n=by_reason.get("unknown_insufficient_evidence",0)
    if attribution and unknown_n/len(attribution)>1/3:
        warnings.append(f"unknown 归因占比 {unknown_n}/{len(attribution)} 超过 1/3,漏检分析未完成,须补查诊断字段")
    if unusable:
        warnings.append(f"不可用参考记录 {len(unusable)} 条(撤稿/无法获取/标识异常),毛分母与可评价分母两个口径均已报告")
    reconciliation={
      "reference_raw":len(ref_records),"duplicates_removed":len(ref_dups),
      "reference_deduped":len(deduped_refs),"matched":base["matched"],"missed":base["missed"],
      "matched_plus_missed_equals_deduped":base["matched"]+base["missed"]==len(deduped_refs),
      "attribution_sum":sum(by_reason.values()),
      "attribution_equals_missed":sum(by_reason.values())==base["missed"],
      "unusable":len(unusable),"evaluable":len(evaluable),
      "evaluable_plus_unusable_equals_deduped":len(evaluable)+len(unusable)==len(deduped_refs)}
    result = {"reference_provenance": ref_block.get("provenance"),
              "reference_independent": independent,
              "reference_set_version": ref_block.get("version"),
              "denominator_fingerprint": fingerprint,
              "fingerprint_note": "去重后参考集 id+标识的 SHA-256 前16位；同分母复算时指纹须一致，不一致说明分母被改动",
              "fuzzy_match_count": fuzzy_n,
              "coverage_excluding_fuzzy": (round((base["matched"]-fuzzy_n)/len(deduped_refs),4)
                                           if deduped_refs else None),
              "conservative_coverage_note": "剔除模糊题名匹配后的保守覆盖率；模糊匹配未裁决前主结论同时报此值",
              "identifier_conflicts": conflicts,
              "unmatchable_reference_ids": unmatchable,
              "denominator_definition": "独立参考集去重后条数；严禁以检出集定义分母",
              "retrieved_total": len(retrieved),
              "coverage_before_supplementary": base,
              "per_source_coverage": per_source,
              "miss_attribution": attribution,
              "misses_by_reason": by_reason,
              "miss_rate":(round(base["missed"]/len(deduped_refs),4) if deduped_refs else None),
              "unknown_attribution_share":(round(unknown_n/len(attribution),4) if attribution else None),
              "denominators":{"gross":len(deduped_refs),"evaluable":len(evaluable),
                "unusable_ids":[r.get("id") for r in unusable],
                "coverage_gross":base["coverage"],"coverage_evaluable":eval_cov["coverage"],
                "note":"两个口径都报,禁止只报高者;主结论注明所用口径"},
              "unique_source_hits":unique_hits,
              "reference_graph":graph_summary(data,deduped_refs),
              "iterations":iteration_summary(data,deduped_refs),
              "reconciliation":reconciliation,
              "warnings": warnings}
    supp = data.get("supplementary_retrieved")
    if supp is not None:
        after = coverage(deduped_refs, retrieved + supp)
        still = after.pop("_missed_records")
        result["coverage_after_supplementary"] = after
        result["coverage_delta"] = (round(after["coverage"] - base["coverage"], 4)
                                    if after["coverage"] is not None and base["coverage"] is not None else None)
        result["still_missed_ids"] = [r.get("id") for r in still]
        result["supplementary_note"] = ("补检后覆盖率仍以同一参考集为分母复算；"
                                        "补检新增但不在参考集内的文献单列，不进分子")
        ref_keys = {norm_doi(r.get("doi")) or norm_title(r.get("title")) for r in deduped_refs}
        after_ids={m["reference_id"] for m in after["matched_detail"]}
        result["supplementary_newly_matched_ids"]=sorted(after_ids-matched_ids)
        result["supplementary_outside_reference"] = [
            r.get("id") for r in supp
            if (norm_doi(r.get("doi")) or norm_title(r.get("title"))) not in ref_keys]
        newly = result["supplementary_newly_matched_ids"]
        still_attr = [{"reference_id": r.get("id"),
                       **attribute_miss(r, query_terms)} for r in still]
        still_by_reason = {}
        for a in still_attr:
            still_by_reason[a["reason_code"]] = still_by_reason.get(a["reason_code"], 0) + 1
        result["supplementary_marginal_benefit"] = {
            "newly_matched_count": len(newly), "coverage_delta": result["coverage_delta"],
            "zero_gain": len(newly) == 0,
            "note": ("补检无新增命中：边际收益为零，遗漏未下降，如实报告残余遗漏，"
                     "不得宣称改善" if not newly else
                     "边际收益=新增命中数与覆盖率增量，同分母复算")}
        result["still_missed_attribution"] = still_attr
        result["still_missed_by_reason"] = still_by_reason
        result["stop_assessment"] = (
            "残余漏检为零，可停止补检" if not still else
            "补检零新增命中：按停止规则评估终止，报告残余遗漏规模/类别/接受理由"
            if not newly else
            "补检仍有新增命中：可按残余漏检类别再定向一轮，或达查询预算后停止并报告残余")
    # v4: unified per-reference hit matrix (one row per deduped reference item)
    matched_by_id = {m["reference_id"]: m for m in base["matched_detail"]}
    attr_by_id = {a["reference_id"]: a for a in attribution}
    after_ids_all = ({m["reference_id"] for m in result["coverage_after_supplementary"]["matched_detail"]}
                     if "coverage_after_supplementary" in result else set())
    newly_set = set(result.get("supplementary_newly_matched_ids") or [])
    hit_matrix = []
    for ref in deduped_refs:
        rid = ref.get("id"); m = matched_by_id.get(rid); a = attr_by_id.get(rid)
        hit_matrix.append({
            "reference_id": rid, "doi": ref.get("doi"), "title": ref.get("title"),
            "usable": not is_unusable(ref),
            "status": "matched" if m else "missed",
            "match_basis": m["match_basis"] if m else None,
            "match_flags": m.get("match_flags", []) if m else [],
            "retrieved_id": m["retrieved_id"] if m else None,
            "source": m["source"] if m else None,
            "miss_reason_code": a["reason_code"] if a else None,
            "miss_explanation": a["explanation"] if a else None,
            "evidence": a["evidence"] if a else ref.get("evidence"),
            "evidence_anchor": ref.get("evidence_anchor"),
            "supplementary_status": ("newly_matched" if rid in newly_set else
                                     "matched_before" if m else
                                     "still_missed" if "coverage_after_supplementary" in result
                                     else "not_supplemented")})
    result["hit_matrix"] = hit_matrix
    result["hit_matrix_rows"] = len(hit_matrix)
    result["reconciliation"]["hit_matrix_rows_equals_deduped"] = \
        len(hit_matrix) == len(deduped_refs)
    return result

def self_test():
    data = {"reference_set": {"provenance": "prior systematic review bibliography",
                              "independent": True, "records": [
        {"id": "G1", "doi": "10.1/a", "title": "Alpha study"},
        {"id": "G2", "doi": "10.1/b", "title": "Beta study",
         "indexed_in_searched_sources": False, "evidence": "checked source list 2026-12-01"},
        {"id": "G3", "doi": "10.1/c", "title": "Gamma study",
         "query_terms_present": False, "synonym_present": True, "evidence": "abstract uses old term"},
        {"id": "G4", "doi": "10.1/d", "title": "Delta study", "excluded_by_limits": "language=EN only"},
        {"id": "G5", "doi": "10.1/e", "title": "Epsilon study"},
        {"id": "G1dup", "doi": "https://doi.org/10.1/A", "title": "Alpha study"}]},
        "retrieved": [{"id": "S1", "doi": "10.1/a", "title": "Alpha study", "source": "PubMed"},
                      {"id": "S2", "doi": "10.1/z", "title": "Irrelevant", "source": "PubMed"}],
        "supplementary_retrieved": [{"id": "S3", "doi": "10.1/c", "title": "Gamma study", "source": "Embase"},
                                    {"id": "S4", "doi": "10.1/new", "title": "Brand new", "source": "Embase"}],
        "query_terms": ["gamma"]}
    out = analyze(data)
    b = out["coverage_before_supplementary"]
    assert b["reference_total"] == 5 and b["matched"] == 1 and b["coverage"] == 0.2, b
    reasons = {a["reference_id"]: a["reason_code"] for a in out["miss_attribution"]}
    assert reasons == {"G2": "not_indexed", "G3": "terminology_mismatch",
                       "G4": "filter_excluded", "G5": "unknown_insufficient_evidence"}, reasons
    a = out["coverage_after_supplementary"]
    assert a["matched"] == 2 and a["coverage"] == 0.4 and out["coverage_delta"] == 0.2
    assert out["still_missed_ids"] == ["G2", "G4", "G5"]
    assert out["supplementary_outside_reference"] == ["S4"]
    assert out["per_source_coverage"]["PubMed"]["coverage"] == 0.2
    # non-independent reference set must warn, not silently pass
    bad = analyze({"reference_set": {"independent": False, "records": [{"id": "X", "doi": "10.1/a"}]},
                   "retrieved": [{"id": "S1", "doi": "10.1/a"}]})
    assert any("同义反复" in w for w in bad["warnings"])
    # v3: reconciliation / denominators / graph / iterations / newly matched
    assert out["reconciliation"]["matched_plus_missed_equals_deduped"] is True
    assert out["reconciliation"]["attribution_equals_missed"] is True
    assert out["supplementary_newly_matched_ids"]==["G3"]
    assert out["unique_source_hits"]["PubMed"]==["G1"]
    v3=analyze({"reference_set":{"provenance":"graph","independent":True,"records":[
        {"id":"A","doi":"10.1/a","title":"A"},{"id":"B","doi":"10.1/b","title":"B","status":"retracted"},
        {"id":"C","doi":"10.1/c","title":"C"}]},
      "retrieved":[{"id":"S1","doi":"10.1/a","title":"A","source":"Crossref"}],
      "reference_graph":{"edges":[{"from":"A","to":"C"},{"from":"A","to":"ZZ"}]},
      "iterations":[{"iteration":1,"query":"q1","source":"Crossref",
                     "retrieved":[{"id":"S1","doi":"10.1/a","source":"Crossref","import_state":"new"}]},
                    {"iteration":2,"query":"q2","source":"EuropePMC",
                     "retrieved":[{"id":"S2","doi":"10.1/c","source":"EuropePMC","import_state":"new"}]}]})
    assert v3["denominators"]["gross"]==3 and v3["denominators"]["evaluable"]==2
    assert v3["denominators"]["coverage_evaluable"]==0.5
    assert len(v3["reference_graph"]["dangling_edges"])==1
    assert [i["cumulative_matched"] for i in v3["iterations"]]==[1,2]
    # v4: hit matrix / conservative coverage / marginal benefit / zero-gain
    assert out["hit_matrix_rows"]==5
    assert out["reconciliation"]["hit_matrix_rows_equals_deduped"] is True
    hm={r["reference_id"]:r for r in out["hit_matrix"]}
    assert hm["G1"]["status"]=="matched" and hm["G1"]["supplementary_status"]=="matched_before"
    assert hm["G3"]["supplementary_status"]=="newly_matched"
    assert hm["G2"]["status"]=="missed" and hm["G2"]["supplementary_status"]=="still_missed"
    assert out["supplementary_marginal_benefit"]["newly_matched_count"]==1
    assert out["supplementary_marginal_benefit"]["zero_gain"] is False
    assert out["still_missed_by_reason"]=={"not_indexed":1,"filter_excluded":1,
                                            "unknown_insufficient_evidence":1}
    assert out["coverage_excluding_fuzzy"]==0.2 and out["denominator_fingerprint"]
    assert [i["newly_matched_ids"] for i in v3["iterations"]]==[["A"],["C"]]
    assert not any(i["zero_gain"] for i in v3["iterations"])
    zg=analyze({"reference_set":{"provenance":"p","independent":True,"records":[
        {"id":"A","doi":"10.1/a","title":"A"}]},
      "retrieved":[{"id":"S1","doi":"10.1/x","title":"X","source":"Crossref"}],
      "supplementary_retrieved":[{"id":"S2","doi":"10.1/y","title":"Y","source":"Crossref"}]})
    assert zg["supplementary_marginal_benefit"]["zero_gain"] is True
    assert "零新增" in zg["stop_assessment"]
    conf=analyze({"reference_set":{"provenance":"p","independent":True,"records":[
        {"id":"A","doi":"10.1/a","title":"Same title","year":2020,
         "evidence_anchor":{"file":"case.json","field":"records[0]","record_id":"A","value":"10.1/a"}}]},
      "retrieved":[{"id":"S1","doi":"10.1/preprint","title":"Same title","source":"Crossref"}]})
    assert len(conf["identifier_conflicts"])==1
    assert conf["hit_matrix"][0]["status"]=="missed"
    assert conf["miss_attribution"][0]["evidence_anchor"]["field"]=="records[0]"
    print("OK coverage_gap self-test passed")

if __name__ == "__main__":
    if "--self-test" in sys.argv:
        self_test()
    elif len(sys.argv) >= 2:
        with open(sys.argv[1], encoding="utf-8") as f:
            out = analyze(json.load(f))
        text = json.dumps(out, ensure_ascii=False, indent=2)
        if len(sys.argv) >= 3:
            with open(sys.argv[2], "w", encoding="utf-8") as f:
                f.write(text + "\n")
        else:
            print(text)
    else:
        print(__doc__); sys.exit(2)
