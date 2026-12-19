#!/usr/bin/env python3
"""Nanopublication 生成与校验：Head/Assertion/Provenance/Pubinfo 四图 TriG + 证据链检查。
标准库 only，不联网、不发布。输入结构见 examples/input.json。
单条输入: {base_uri, assertion[], provenance{}, pubinfo{},
           assertion_text, confidence{level,basis}, source_metadata{...}}
批量输入: {"items":[单条, ...]} 或顶层列表 -> 拼接全部四图 TriG，
报告含 assertion_table、重复断言检测与汇总计数。
用法: python3 nanopub_build.py input.json [-o nanopub.trig] [--report validation.json]
      python3 nanopub_build.py --self-test
"""
import argparse, hashlib, json, re, sys
from datetime import datetime

RULES_VERSION = "rules-v2"
# 关系受控词表（slug 形式）；模板 URI 谓语不在表内时报警提示映射，见 rules.md 映射表
RELATION_VOCAB = {
    "associated-with", "causes", "inhibits", "activates", "increases",
    "decreases", "binds-to", "interacts-with", "treats", "prevents",
    "diagnoses", "predicts", "correlated-with", "part-of", "located-in",
    "expressed-in", "measured-value", "effect-size", "ic50-nm",
    "no-association-found", "derived-from", "supports", "contradicts",
}
SOURCE_FIELDS = ("title", "authors", "year", "version", "doi_or_id")
URI_RE = re.compile(r"^(https?://|urn:)[^\s<>\"{}|^`\\]+$")
PREFIXES = {
    "np": "http://www.nanopub.org/nschema#",
    "prov": "http://www.w3.org/ns/prov#",
    "dcterms": "http://purl.org/dc/terms/",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
}


def esc(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\r", "\\r")


def is_uri(s):
    return isinstance(s, str) and bool(URI_RE.match(s))


def canonical_assertion(triples):
    parts = []
    for t in triples:
        parts.append(f"{t.get('subject','')}|{t.get('predicate','')}|{t.get('object','')}|{t.get('object_type','uri')}")
    return "\n".join(sorted(parts))


def build(data):
    errors, warnings = [], []
    base = (data.get("base_uri") or "https://example.org/nanopub/").rstrip("/") + "/"
    if "example.org" in base:
        warnings.append("命名空间为示例域名 example.org，发布前须替换为自有持久命名空间")
    triples = data.get("assertion") or []
    if not triples:
        errors.append("assertion 为空：至少需要一条三元组")
    for i, t in enumerate(triples):
        for k in ("subject", "predicate", "object"):
            if not t.get(k):
                errors.append(f"assertion[{i}] 缺 {k}")
        if t.get("subject") and not is_uri(t["subject"]):
            errors.append(f"assertion[{i}] subject 非合法 URI: {t['subject']!r}")
        if t.get("predicate") and not is_uri(t["predicate"]):
            errors.append(f"assertion[{i}] predicate 必须为 URI: {t['predicate']!r}")
        ot = t.get("object_type", "uri")
        if ot == "uri" and t.get("object") and not is_uri(t["object"]):
            errors.append(f"assertion[{i}] object 声明为 uri 但不合法: {t['object']!r}")
        if ot == "literal" and t.get("datatype") and not is_uri(t["datatype"]):
            errors.append(f"assertion[{i}] datatype 非合法 URI")
        for k in ("subject", "predicate", "object"):
            v = str(t.get(k, ""))
            if "example.org" in v:
                warnings.append(f"assertion[{i}] {k} 为模板 URI 待映射: {v}")
    prov = data.get("provenance") or {}
    for k, label in (("derived_from", "来源 derived_from"), ("evidence_quote", "逐字证据摘录"),
                     ("source_locator", "证据定位"), ("method", "得出方式 method")):
        if not prov.get(k):
            errors.append(f"证据链断裂：provenance 缺{label}")
    pub = data.get("pubinfo") or {}
    for k, label in (("creator", "creator"), ("created", "created"), ("license", "license")):
        if not pub.get(k):
            errors.append(f"pubinfo 缺 {label}")
    if pub.get("created"):
        try:
            datetime.fromisoformat(str(pub["created"]).replace("Z", "+00:00"))
        except ValueError:
            errors.append(f"pubinfo.created 非 ISO 8601: {pub['created']!r}")
    if pub.get("creator") and not is_uri(str(pub["creator"])):
        warnings.append("creator 非 URI，建议用 ORCID 等持久标识 URI")
    if not pub.get("title"):
        warnings.append("pubinfo 缺 title")
    # --- v2: 断言粒度 / 置信度 / 来源元数据 / 主体混淆检查 ---
    atext = str(data.get("assertion_text") or "")
    if atext:
        joins = len(re.findall(r"\b(and|but|while|whereas)\b|且|同时|并且|；|;", atext, re.I))
        if joins >= 2 or len(atext) > 280:
            warnings.append("assertion_text 疑似过宽（多关系并列或过长），应拆为单一可验证断言")
    else:
        warnings.append("缺 assertion_text：断言表需要一条单一可验证的自然语言陈述")
    conf = data.get("confidence") or {}
    if conf.get("level") not in ("high", "medium", "low"):
        warnings.append("confidence.level 缺失或不在 high/medium/low")
    if not conf.get("basis"):
        warnings.append("confidence.basis 缺失：置信度必须写依据（direct/indirect、样本、限定完整度）")
    sm = data.get("source_metadata") or {}
    missing_sm = [f for f in SOURCE_FIELDS if not sm.get(f)]
    if missing_sm:
        warnings.append(f"source_metadata 缺字段 {missing_sm}：来源链（题名/作者/年份/版本/标识符）不完整")
    for i, t in enumerate(triples):
        if t.get("subject") and t.get("subject") == t.get("object"):
            warnings.append(f"assertion[{i}] 主体与宾语相同，疑似主体混淆")
        pred = str(t.get("predicate") or "")
        slug = pred.rstrip("/").rsplit("/", 1)[-1].rsplit("#", 1)[-1].lower()
        if "example.org" in pred and slug not in RELATION_VOCAB:
            warnings.append(f"assertion[{i}] 谓语 {slug!r} 不在受控词表，须映射或标 unmapped")

    digest = hashlib.sha256(canonical_assertion(triples).encode("utf-8")).hexdigest()[:16]
    np_uri = f"{base}{digest}"
    lines = [f"@prefix {p}: <{u}> ." for p, u in PREFIXES.items()]
    lines += ["", f"<{np_uri}#head> {{",
              f"  <{np_uri}> a np:Nanopublication ;",
              f"    np:hasAssertion <{np_uri}#assertion> ;",
              f"    np:hasProvenance <{np_uri}#provenance> ;",
              f"    np:hasPublicationInfo <{np_uri}#pubinfo> .", "}", "",
              f"<{np_uri}#assertion> {{"]
    for t in triples:
        if t.get("object_type", "uri") == "literal":
            obj = f'"{esc(t.get("object",""))}"'
            if t.get("datatype"):
                obj += f"^^<{t['datatype']}>"
            elif t.get("lang"):
                obj += f"@{t['lang']}"
        else:
            obj = f"<{t.get('object','')}>"
        lines.append(f"  <{t.get('subject','')}> <{t.get('predicate','')}> {obj} .")
    lines += ["}", "", f"<{np_uri}#provenance> {{",
              f"  <{np_uri}#assertion> prov:wasDerivedFrom <{prov.get('derived_from','')}> ;"]
    if prov.get("method"):
        lines.append(f'    dcterms:description "method: {esc(prov["method"])}" ;')
    if prov.get("evidence_quote"):
        lines.append(f'    rdfs:comment "evidence: {esc(prov["evidence_quote"])}" ;')
    if prov.get("source_locator"):
        lines.append(f'    dcterms:source "locator: {esc(prov["source_locator"])}" ;')
    lines[-1] = lines[-1].rstrip(" ;") + " ."
    lines += ["}", "", f"<{np_uri}#pubinfo> {{",
              f"  <{np_uri}> dcterms:creator <{pub.get('creator','')}> ;" if is_uri(str(pub.get("creator", "")))
              else f'  <{np_uri}> dcterms:creator "{esc(pub.get("creator",""))}" ;',
              f'    dcterms:created "{esc(pub.get("created",""))}"^^xsd:dateTime ;',
              f"    dcterms:license <{pub.get('license','')}> ;" if is_uri(str(pub.get("license", "")))
              else f'    dcterms:license "{esc(pub.get("license",""))}" ;']
    if pub.get("title"):
        lines.append(f'    dcterms:title "{esc(pub["title"])}" ;')
    lines[-1] = lines[-1].rstrip(" ;") + " ."
    lines += ["}", ""]
    report = {"rules_version": RULES_VERSION, "nanopub_uri": np_uri,
              "local_id_note": "本地标识由断言内容哈希派生，未经注册不是持久标识",
              "triple_count": len(triples), "errors": errors, "warnings": warnings,
              "publishable": not errors,
              "assertion_table_row": {
                  "assertion_id": data.get("assertion_id"),
                  "assertion_text": data.get("assertion_text"),
                  "triples": triples,
                  "evidence_quote": prov.get("evidence_quote"),
                  "evidence_locator": prov.get("source_locator"),
                  "evidence_type": prov.get("evidence_type"),
                  "confidence": data.get("confidence"),
                  "source_metadata": data.get("source_metadata"),
                  "nanopub_id": np_uri}}
    return "\n".join(lines), report


def build_batch(items):
    """批量：逐条 build，拼接 TriG，检测重复断言（同内容哈希），汇总报告。"""
    trigs, reports, seen, duplicates = [], [], {}, []
    for i, item in enumerate(items):
        trig, rep = build(item)
        trigs.append(trig)
        reports.append(rep)
        key = rep["nanopub_uri"].rsplit("/", 1)[-1]
        if key in seen:
            duplicates.append({"index": i, "duplicate_of_index": seen[key],
                               "assertion_id": item.get("assertion_id"),
                               "note": "与先前断言内容哈希相同，应合并登记不重复发布"})
        else:
            seen[key] = i
    report = {"rules_version": RULES_VERSION, "mode": "batch",
              "item_count": len(items),
              "publishable_count": sum(1 for r in reports if r["publishable"]),
              "error_count": sum(len(r["errors"]) for r in reports),
              "warning_count": sum(len(r["warnings"]) for r in reports),
              "duplicates": duplicates,
              "assertion_table": [r["assertion_table_row"] for r in reports],
              "items": reports,
              "publishable": all(r["publishable"] for r in reports) and not duplicates}
    return "\n".join(trigs), report


def self_test():
    good = {"base_uri": "https://example.org/nanopub/",
            "assertion": [{"subject": "https://example.org/entity/gene-a",
                           "predicate": "https://example.org/rel/associated-with",
                           "object": "https://example.org/entity/disease-b", "object_type": "uri"},
                          {"subject": "https://example.org/entity/gene-a",
                           "predicate": "https://example.org/rel/effect-size",
                           "object": "1.8", "object_type": "literal",
                           "datatype": "http://www.w3.org/2001/XMLSchema#decimal"}],
            "provenance": {"derived_from": "https://example.org/paper/1",
                           "evidence_quote": "Gene A was associated with disease B (OR=1.8).",
                           "source_locator": "p.3, Results para 2", "method": "manual extraction"},
            "pubinfo": {"creator": "https://orcid.org/0000-0000-0000-0000",
                        "created": "2026-12-19T10:00:00+08:00",
                        "license": "https://creativecommons.org/licenses/by/4.0/",
                        "title": "Gene A associated with disease B"}}
    trig, rep = build(good)
    assert rep["publishable"] and rep["triple_count"] == 2, rep
    for frag in ("#head", "#assertion", "#provenance", "#pubinfo", "np:hasAssertion"):
        assert frag in trig, frag
    trig2, rep2 = build(good)
    assert rep2["nanopub_uri"] == rep["nanopub_uri"]  # 内容哈希可复现
    bad = {"assertion": [{"subject": "not a uri", "predicate": "关联", "object": ""}],
           "provenance": {}, "pubinfo": {"created": "昨天"}}
    _, rep3 = build(bad)
    assert not rep3["publishable"] and len(rep3["errors"]) >= 6, rep3["errors"]
    # v2 批量：两条不同断言 + 一条重复，重复被检出，断言表行数对齐
    good2 = dict(good, assertion_id="A2",
                 assertion=[{"subject": "https://example.org/entity/gene-a",
                             "predicate": "https://example.org/rel/predicts",
                             "object": "https://example.org/entity/outcome-c",
                             "object_type": "uri"}],
                 assertion_text="Gene A predicts outcome C in the studied cohort.",
                 confidence={"level": "medium", "basis": "direct quote, single cohort"},
                 source_metadata={"title": "Paper", "authors": ["X"], "year": 2026,
                                  "version": "published", "doi_or_id": "10.1/x"})
    trig_b, rep_b = build_batch([dict(good, assertion_id="A1"), good2,
                                 dict(good, assertion_id="A1dup")])
    assert rep_b["item_count"] == 3 and len(rep_b["assertion_table"]) == 3
    assert len(rep_b["duplicates"]) == 1 and rep_b["duplicates"][0]["index"] == 2
    assert trig_b.count("np:Nanopublication") == 3
    # 过宽断言与缺置信度依据应报警
    wide = dict(good, assertion_text="A causes B and C inhibits D while E increases F; G also changed.")
    _, rep_w = build(wide)
    assert any("过宽" in w for w in rep_w["warnings"]), rep_w["warnings"]
    print("OK nanopub_build self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?"); ap.add_argument("-o", "--output")
    ap.add_argument("--report"); ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("需要 input.json 或 --self-test")
    data = json.load(open(a.input, encoding="utf-8"))
    if isinstance(data, list):
        trig, rep = build_batch(data)
    elif isinstance(data, dict) and isinstance(data.get("items"), list):
        trig, rep = build_batch(data["items"])
    else:
        trig, rep = build(data)
    if a.output:
        open(a.output, "w", encoding="utf-8").write(trig)
    else:
        print(trig)
    if a.report:
        open(a.report, "w", encoding="utf-8").write(json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
    else:
        print(json.dumps(rep, ensure_ascii=False, indent=2), file=sys.stderr)
    return 0 if rep["publishable"] else 1


if __name__ == "__main__":
    sys.exit(main())
