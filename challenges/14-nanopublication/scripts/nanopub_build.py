#!/usr/bin/env python3
"""Nanopublication 生成与校验：Head/Assertion/Provenance/Pubinfo 四图 TriG + 证据链检查。
标准库 only，不联网、不发布。输入结构见 examples/input.json。
用法: python3 nanopub_build.py input.json [-o nanopub.trig] [--report validation.json]
      python3 nanopub_build.py --self-test
"""
import argparse, hashlib, json, re, sys
from datetime import datetime

RULES_VERSION = "rules-v1"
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
              "publishable": not errors}
    return "\n".join(lines), report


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
    trig, rep = build(json.load(open(a.input, encoding="utf-8")))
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
