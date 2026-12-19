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
