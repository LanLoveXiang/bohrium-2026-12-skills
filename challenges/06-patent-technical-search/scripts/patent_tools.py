#!/usr/bin/env python3
"""Patent search tools: number normalization, family dedup, claim breakdown.

Input JSON:
{"patents":[{"id":"X1","number":"CN 118123456 A","family_id":"F1",
              "priority_numbers":["CN202310000001"],"title":"...",
              "claims":[{"no":1,"text":"一种装置，包括：壳体；所述壳体内的传感器；..."}]}]}
Normalization: strip spaces/punctuation variants, split country code /
serial / kind code, drop leading zeros in serial. Kind code is preserved
(A=公开, B=授权公告等) -- CN...A and CN...B are the same application at
different stages, grouped but never silently merged into one record.
Family grouping: explicit family_id, else shared priority number (union-find),
else standalone. Claim breakdown: split independent claim into elements at
；/; and comprising/wherein/包括/其特征在于 markers; flag vague terms and
"所述X" antecedent-basis suspects (所述X whose X never appeared before).
This is a search/organization aid, NOT a legal opinion on validity/scope.
Usage: patent_tools.py input.json [output.json] | --self-test
"""
import json, re, sys

NUM_RE = re.compile(r"^([A-Z]{2})\s*([0-9][0-9\s\-/]*?)\s*([A-Z]\d?)?$")
VAGUE = ["约", "大约", "优选", "较佳", "等", "approximately", "about", "preferably",
         "substantially", "relatively", "etc"]

def normalize_number(raw):
    if not raw:
        return {"raw": raw, "normalized": None, "country": None, "serial": None,
                "kind": None, "parse_ok": False}
    s = re.sub(r"[\s\-/]", "", str(raw).strip().upper())
    m = NUM_RE.match(s)
    if not m:
        return {"raw": raw, "normalized": s, "country": None, "serial": None,
                "kind": None, "parse_ok": False}
    country, serial, kind = m.group(1), m.group(2).lstrip("0") or "0", m.group(3)
    normalized = country + serial + (kind or "")
    return {"raw": raw, "normalized": normalized, "country": country,
            "serial": serial, "kind": kind, "parse_ok": True,
            "application_key": country + serial}  # same application across kind codes

class DSU:
    def __init__(self, n): self.p = list(range(n))
    def find(self, x):
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]; x = self.p[x]
        return x
    def union(self, a, b):
        ra, rb = self.find(a), self.find(b)
        if ra != rb: self.p[rb] = ra

def group_families(patents, norms):
    n, dsu = len(patents), DSU(len(patents))
    basis = {}
    def link(i, j, why):
        if dsu.find(i) != dsu.find(j):
            dsu.union(i, j); basis.setdefault((min(i, j), max(i, j)), why)
    for i in range(n):
        for j in range(i + 1, n):
            fi, fj = patents[i].get("family_id"), patents[j].get("family_id")
            if fi and fi == fj:
                link(i, j, "same_family_id"); continue
            pi = {normalize_number(p)["application_key"] for p in patents[i].get("priority_numbers", [])}
            pj = {normalize_number(p)["application_key"] for p in patents[j].get("priority_numbers", [])}
            if pi & pj:
                link(i, j, "shared_priority"); continue
            if norms[i].get("application_key") and \
               norms[i]["application_key"] == norms[j].get("application_key"):
                link(i, j, "same_application_diff_kind")
    groups = {}
    for i in range(n):
        groups.setdefault(dsu.find(i), []).append(i)
    out = []
    for members in groups.values():
        out.append({"member_ids": [patents[i].get("id") for i in members],
                    "numbers": [norms[i]["normalized"] for i in members],
                    "countries": sorted({norms[i]["country"] for i in members if norms[i]["country"]}),
                    "grouping_basis": sorted({v for (a, b), v in basis.items()
                                               if a in members and b in members}) or ["standalone"]})
    return out

def split_claim(text):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    # split preamble from body at comprising / 包括 / 其特征在于
    m = re.search(r"(comprising|including|包括|其特征在于|特征在于)[:：]?", text, re.I)
    preamble, body = (text[:m.end()], text[m.end():]) if m else ("", text)
    parts = [p.strip(" ；;。") for p in re.split(r"[；;]", body) if p.strip(" ；;。")]
    elements, seen_text = [], preamble
    for idx, part in enumerate(parts, 1):
        flags = []
        for v in VAGUE:
            if v.lower() in part.lower():
                flags.append(f"模糊限定词「{v}」：保护范围解读须标注不确定性")
        for ref in re.findall(r"所述([^\s，。；、]{1,12})", part):
            core = re.sub(r"(的|中|上|内|之间).*", "", ref)
            if core and core not in seen_text:
                flags.append(f"疑似缺乏先行基础：「所述{ref}」中的「{core}」未在前文出现")
        elements.append({"element_no": idx, "text": part, "flags": flags})
        seen_text += "；" + part
    return {"preamble": preamble.strip(), "elements": elements,
            "element_count": len(elements)}

# ===== 有限语料检索：号码查询 / 主题查询 / 筛选判定 / 版本与状态口径 =====
def _text_of(rec):
    parts=[str(rec.get(k,"")) for k in ("title","abstract","applicant","assignee")]
    parts += [str(x) for x in (rec.get("keywords") or [])]
    parts += [str(x) for x in (rec.get("ipc") or rec.get("cpc") or [])]
    parts += [str(c.get("text","")) for c in (rec.get("claims") or [])]
    return " ".join(parts)
def run_queries(data):
    """在给定有限语料内执行号码/主题查询；语料外不存在=未覆盖，不等于世上不存在。"""
    patents=data.get("patents",[]); literature=data.get("technical_literature",[])
    norms=[normalize_number(p.get("number")) for p in patents]
    results=[]
    for q in data.get("queries",[]):
        qtype=q.get("type"); hits=[]
        if qtype=="number":
            want=normalize_number(q.get("number") or q.get("text") or "")
            for i,p in enumerate(patents):
                fields={"number":norms[i]}
                for key in ("application_number","publication_number","grant_number"):
                    if p.get(key): fields[key]=normalize_number(p[key])
                for pri in (p.get("priority_numbers") or []):
                    fields.setdefault("priority",[]).append(normalize_number(pri)) if isinstance(fields.get("priority"),list) else fields.update(priority=[normalize_number(pri)])
                matched=[]
                for fname,fv in fields.items():
                    vals=fv if isinstance(fv,list) else [fv]
                    for v in vals:
                        if want.get("normalized") and v.get("normalized")==want["normalized"]:
                            matched.append({"field":fname,"match":"exact_normalized","value":v["normalized"]})
                        elif want.get("application_key") and v.get("application_key")==want["application_key"]:
                            matched.append({"field":fname,"match":"same_application_diff_kind","value":v.get("normalized"),
                                            "note":"同申请不同种类码/阶段,不是同一文本,权利要求可能已改"})
                if matched:
                    hits.append({"id":p.get("id"),"number":norms[i].get("normalized"),"matched":matched,
                                 "source_locator":p.get("source_locator")})
            results.append({"query":q,"type":"number","hit_count":len(hits),"hits":hits,
                "zero_hit_meaning":"语料内无命中只说明本有限语料未覆盖,禁止写成该专利不存在"})
        elif qtype=="topic":
            kws=[str(k).lower() for k in (q.get("keywords") or [])]
            codes=[str(c).upper() for c in (q.get("ipc") or q.get("cpc") or [])]
            for pool,kind in ((patents,"patent"),(literature,"technical_literature")):
                for rec in pool:
                    text=_text_of(rec).lower(); rec_codes=[str(c).upper() for c in (rec.get("ipc") or rec.get("cpc") or [])]
                    kw_hits=[k for k in kws if k in text]
                    code_hits=[c for c in codes if any(rc.startswith(c) for rc in rec_codes)]
                    if not kw_hits and not code_hits: continue
                    score=len(kw_hits)*2+len(code_hits)*3
                    decision="include" if (kw_hits and (code_hits or len(kw_hits)>=2)) else "uncertain"
                    hits.append({"id":rec.get("id"),"kind":kind,"score":score,"keyword_hits":kw_hits,
                                 "classification_hits":code_hits,"screening":decision,
                                 "screening_reason":("关键词+分类号双命中" if kw_hits and code_hits else
                                     "多关键词命中" if len(kw_hits)>=2 else "单关键词命中,须人工看摘要/权利要求再定"),
                                 "source_locator":rec.get("source_locator")})
            hits.sort(key=lambda h:-h["score"])
            results.append({"query":q,"type":"topic","hit_count":len(hits),"hits":hits,
                "screening_counts":{d:sum(1 for h in hits if h["screening"]==d) for d in ("include","uncertain")},
                "note":"exclude 须逐条给理由(主题不符/仅背景提及/重复披露),不得静默丢弃;排序分只是可解释启发式,不是相关性真值"})
        else:
            results.append({"query":q,"type":qtype,"hit_count":0,"hits":[],
                            "error":"未知查询类型,只支持 number/topic;如实记录不猜测执行"})
    return results
def claim_versions(data):
    """同一专利不同文本版本(公开/授权/WO/影印件)的权利要求并列,禁止默认等同。"""
    out=[]
    for p in data.get("patents",[]):
        versions=p.get("claim_versions") or ([{"version":p.get("kind") or "given_text","claims":p.get("claims") or [],
            "source_locator":p.get("source_locator")}] if p.get("claims") else [])
        if not versions: continue
        rows=[]
        for v in versions:
            rows.append({"version":v.get("version"),"source_locator":v.get("source_locator"),
                         "claim_count":len(v.get("claims") or []),
                         "independent_claims":[c.get("no") for c in (v.get("claims") or []) if c.get("independent",True)],
                         "ocr_boundary":v.get("ocr_boundary") or p.get("ocr_boundary"),
                         "note":"版本间权利要求范围可能不同;WO 合并 OCR 文本边界不清处标 ocr_boundary,不据此断言要素缺失"})
        out.append({"patent_id":p.get("id"),"versions":rows,
                    "equal_scope_assumed":False,
                    "judgment":"observed links/同族观察不等于权利要求等同;逐版引用、逐版定位"})
    return out
def legal_status_table(data):
    """无官方登记来源+查询日期,一律 unknown;转载/聚合站不算登记依据。"""
    rows=[]
    for p in data.get("patents",[]):
        st=p.get("legal_status") or {}
        official=bool(st.get("official_source")) and bool(st.get("query_date"))
        rows.append({"patent_id":p.get("id"),"number":normalize_number(p.get("number")).get("normalized"),
            "status":st.get("status") if official else "unknown",
            "official_source":st.get("official_source"),"query_date":st.get("query_date"),
            "reported_status_unverified":None if official else st.get("status"),
            "note":("官方登记+查询日期齐全" if official else
                    "当前官方法律状态未知:不得由年份/种类码/转载页推测有效或失效")})
    return rows
def authorization_grading(data):
    """数据源绿/黄/红分级:绿=授权可展示,黄=仅内部/仅著录项,红=未授权/需登录抓取禁止。"""
    rows=[]
    for src in data.get("sources",[]):
        lic=str(src.get("license") or src.get("authorization") or "").lower()
        if any(k in lic for k in ("public","open","official","公开","官方")): grade,cap="green","可引用著录项与定位,注明库名/版本/查询日期"
        elif any(k in lic for k in ("internal","subscription","licensed","订阅","内部")): grade,cap="yellow","仅内部使用、只展示著录项与自有摘要,不外发原文"
        else: grade,cap="red","未确认授权:不抓取、不展示原文,能力降级为仅用已给语料并声明缺口"
        rows.append({"source":src.get("name"),"grade":grade,"capability":cap,
                     "version":src.get("version"),"query_date":src.get("query_date")})
    return rows

def analyze(data):
    patents = data.get("patents", [])
    norms = [normalize_number(p.get("number")) for p in patents]
    claims = []
    for p in patents:
        for c in p.get("claims", []):
            claims.append({"patent_id": p.get("id"), "claim_no": c.get("no"),
                           "independent": c.get("independent", True),
                           **split_claim(c.get("text", ""))})
    return {"patents": [{"id": p.get("id"), **norms[i], "title": p.get("title")}
                        for i, p in enumerate(patents)],
            "unparseable_numbers": [patents[i].get("id") for i, x in enumerate(norms)
                                    if not x["parse_ok"]],
            "families": group_families(patents, norms),
            "family_count": len(group_families(patents, norms)),
            "claim_breakdowns": claims,
            "query_results": run_queries(data),
            "claim_versions": claim_versions(data),
            "legal_status": legal_status_table(data),
            "authorization": authorization_grading(data),
            "corpus_scope": {"patent_records": len(patents),
                             "technical_literature": len(data.get("technical_literature", [])),
                             "note": "有限语料:observed links 不是穷尽同族,零命中不是不存在,同族成员权利要求不等同"},
            "disclaimer": "检索整理辅助工具，不构成专利有效性/保护范围的法律意见"}

def self_test():
    assert normalize_number("CN 118123456 A")["normalized"] == "CN118123456A"
    assert normalize_number("us-001234567-b2")["normalized"] == "US1234567B2"
    assert normalize_number("WO2024/012345")["application_key"] == "WO2024012345"
    assert not normalize_number("not a number!!")["parse_ok"]
    data = {"patents": [
        {"id": "P1", "number": "CN118123456A", "family_id": "F1",
         "claims": [{"no": 1, "text": "一种检测装置，包括：壳体；设置于所述壳体内的传感器；"
                                      "与所述控制器连接的报警器；约呈圆形的盖板"}]},
        {"id": "P2", "number": "CN118123456B", "priority_numbers": ["CN202310000001"]},
        {"id": "P3", "number": "US1234567B2", "priority_numbers": ["CN 202310000001"]},
        {"id": "P4", "number": "EP3456789A1"}]}
    out = analyze(data)
    fams = [set(f["member_ids"]) for f in out["families"]]
    assert {"P1", "P2", "P3"} in fams and {"P4"} in fams, fams
    cb = out["claim_breakdowns"][0]
    assert cb["element_count"] == 4
    all_flags = " ".join(f for e in cb["elements"] for f in e["flags"])
    assert "控制器" in all_flags and "模糊限定词" in all_flags
    q=run_queries({"patents":data["patents"],"technical_literature":[
        {"id":"L1","title":"sensor alarm device","keywords":["sensor","alarm"]}],
        "queries":[{"type":"number","number":"CN118123456B"},
                   {"type":"topic","keywords":["sensor","alarm"],"ipc":[]},
                   {"type":"number","number":"CN999999999A"}]})
    assert q[0]["hit_count"]>=1 and any(m["match"]=="exact_normalized" for h in q[0]["hits"] for m in h["matched"])
    assert q[2]["hit_count"]==0 and "未覆盖" in q[2]["zero_hit_meaning"]
    ls=legal_status_table({"patents":[{"id":"P9","number":"CN118123456A","legal_status":{"status":"有效"}}]})
    assert ls[0]["status"]=="unknown" and ls[0]["reported_status_unverified"]=="有效"
    ag=authorization_grading({"sources":[{"name":"USPTO","license":"official public"},{"name":"商业库","license":""}]})
    assert [r["grade"] for r in ag]==["green","red"]
    cv=claim_versions({"patents":[{"id":"P1","claim_versions":[
        {"version":"WO OCR","claims":[{"no":1,"text":"x"}],"ocr_boundary":"与下一件合并"}]}]})
    assert cv[0]["equal_scope_assumed"] is False and cv[0]["versions"][0]["ocr_boundary"]
    print("OK patent_tools self-test passed")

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
