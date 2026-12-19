#!/usr/bin/env python3
"""Nanopublication 生成与校验：Head/Assertion/Provenance/Pubinfo 四图 TriG + 证据链检查。
标准库 only，不联网、不发布。输入结构见 examples/input.json。
单条输入: {base_uri, assertion[], provenance{}, pubinfo{},
           assertion_text, confidence{level,basis}, source_metadata{...},
           可选表B字段: subject_label, predicate_slug, object_or_value, unit,
           qualifiers[], polarity, status, source_id}
批量输入: {"items":[单条, ...]} 或顶层列表 -> 拼接全部四图 TriG，
报告含 assertion_table（表B全字段）、重复/近重复/潜在冲突检测与
summary 汇总（证据类型/置信度/谓语词表覆盖/模板URI计数）。
校验含: 定位粒度、摘录长度、断言数值与摘录核对、否定极性一致性、
置信度与证据等级一致性、数值字面量数据类型、多主体混杂。
用法: python3 nanopub_build.py input.json [-o nanopub.trig] [--report validation.json]
      python3 nanopub_build.py --result /app/output/result.json [--report result_check.json]
      python3 nanopub_build.py --self-test
硬校验（error，退出码 1）：assertion_text/confidence.level+basis/polarity/
evidence_type/status 缺失或枚举非法；批量 items 为空、assertion_id 重复；
--result 模式核对 result.json 外层字段、status 枚举、evidence 非空、
断言表逐行必填字段与枚举、证据摘录/定位非空（evidence_missing 除外）。
来源元数据缺口、定位粒度、模板 URI 等仍为 warning（诚实缺失不阻断）。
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
        if k == "evidence_quote" and prov.get("evidence_type") == "missing":
            continue  # 诚实标 missing 时不逼填摘录（填了反而是编造风险）
        if not str(prov.get(k) or "").strip():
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
        errors.append("缺 assertion_text：断言表需要一条单一可验证的自然语言陈述")
    conf = data.get("confidence") or {}
    if conf.get("level") not in ("high", "medium", "low"):
        errors.append(f"confidence.level 缺失或非法: {conf.get('level')!r}（须 high/medium/low）")
    if not str(conf.get("basis") or "").strip():
        errors.append("confidence.basis 缺失：置信度必须写依据（direct/indirect、样本、限定完整度）")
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
        if t.get("object_type") == "literal" and re.fullmatch(
                r"-?\d+(\.\d+)?([eE][+-]?\d+)?", str(t.get("object", "")).strip()) \
                and not t.get("datatype"):
            warnings.append(f"assertion[{i}] 数值字面量缺 datatype（且须在表B登记 unit），裸数值不可机读")
    subjects = {t.get("subject") for t in triples if t.get("subject")}
    if len(subjects) > 1:
        warnings.append(f"一条 nanopub 含 {len(subjects)} 个不同主体，疑似多条断言塞入一条，应拆分")
    if len(triples) > 4:
        warnings.append(f"assertion 含 {len(triples)} 条三元组，疑似过宽，复核是否应拆为多条断言")
    # --- v3: 证据锚定粒度 / 数值核对 / 极性与置信度一致性 ---
    quote = str(prov.get("evidence_quote") or "")
    locator = str(prov.get("source_locator") or "")
    etype = prov.get("evidence_type")
    if etype not in ("direct", "indirect", "missing"):
        errors.append(f"provenance.evidence_type 缺失或非法: {etype!r}（须 direct/indirect/missing）")
    if etype == "missing" and quote:
        warnings.append("evidence_type=missing 但存在 evidence_quote，口径矛盾须修正")
    if etype in ("direct", "indirect") and not quote:
        errors.append(f"evidence_type={etype} 但无逐字摘录，证据链断裂")
    if quote and len(quote) > 600:
        warnings.append(f"evidence_quote 长 {len(quote)} 字符，疑似整段复制；取最小充分片段（通常一句/表内一行）")
    if quote and len(quote) < 10:
        warnings.append("evidence_quote 过短（<10 字符），不足以支撑断言复核")
    if locator and not re.search(
            r"(p\.?\s*\d|page|页|para|段|table|表\s*\d|fig|图\s*\d|section|§|line|行|suppl|补充)",
            locator, re.I):
        warnings.append(f"source_locator {locator!r} 未见页/段/表/图粒度定位，他人无法回到原文")
    if atext and quote:
        qnums = set(re.findall(r"\d+(?:\.\d+)?", quote))
        missing_nums = [n for n in re.findall(r"\d+(?:\.\d+)?", atext) if n not in qnums]
        if missing_nums:
            warnings.append(f"assertion_text 数值 {missing_nums} 未出现在证据摘录中，"
                            "逐个核对来源（推导值须在 confidence.basis 说明）")
    polarity = data.get("polarity")
    if polarity not in ("positive", "negative", "no_evidence"):
        errors.append(f"polarity 缺失或非法: {polarity!r}（须 positive/negative/no_evidence）")
    if data.get("status") is not None and data.get("status") not in (
            "ok", "evidence_missing", "conflict"):
        errors.append(f"status 非法: {data.get('status')!r}（须 ok/evidence_missing/conflict）")
    if data.get("qualifiers") is not None and not isinstance(data.get("qualifiers"), list):
        errors.append("qualifiers 须为数组")
    neg = re.search(r"\b(no|not|never|none|without)\b|未|无关联|没有|不显著", atext, re.I)
    if neg and polarity == "positive":
        warnings.append("assertion_text 含否定表述但 polarity=positive，复核极性"
                        "（区分『发现无关联』negative 与『未发现/未报告』no_evidence）")
    if conf.get("level") == "high" and etype in ("indirect", "missing"):
        warnings.append(f"confidence=high 但 evidence_type={etype}，置信度与证据等级不一致，须降级")
    if data.get("status") == "evidence_missing" and conf.get("level") == "high":
        warnings.append("status=evidence_missing 但 confidence=high，口径矛盾")
    year = sm.get("year")
    if year is not None and not (isinstance(year, int) and 1500 <= year <= 2100):
        warnings.append(f"source_metadata.year {year!r} 非合理年份整数，核对来源元数据")
    if sm.get("authors") is not None and not (isinstance(sm["authors"], list) and sm["authors"]):
        warnings.append("source_metadata.authors 应为非空列表") 
    if prov.get("derived_from") and not is_uri(str(prov["derived_from"])):
        warnings.append("provenance.derived_from 非 URI（材料文件名时 TriG 中按字面量写入），"
                        "有 DOI/持久标识时应改用 URI 以便追回")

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
    derived = str(prov.get("derived_from", ""))
    lines += ["}", "", f"<{np_uri}#provenance> {{",
              f"  <{np_uri}#assertion> prov:wasDerivedFrom <{derived}> ;" if is_uri(derived)
              else f'  <{np_uri}#assertion> prov:wasDerivedFrom "{esc(derived)}" ;']
    if prov.get("method"):
        lines.append(f'    dcterms:description "method: {esc(prov["method"])}" ;')
    if prov.get("evidence_quote"):
        lines.append(f'    rdfs:comment "evidence: {esc(prov["evidence_quote"])}" ;')
    if prov.get("source_locator"):
        lines.append(f'    dcterms:source "locator: {esc(prov["source_locator"])}" ;')
    # 限定/极性/证据类型/置信度随 TriG 携带，聚合方只读 TriG 也能看到边界
    if data.get("qualifiers"):
        lines.append(f'    dcterms:description "qualifiers: '
                     f'{esc("; ".join(str(q) for q in data["qualifiers"]))}" ;')
    if data.get("polarity"):
        lines.append(f'    dcterms:description "polarity: {esc(data["polarity"])}" ;')
    if prov.get("evidence_type"):
        lines.append(f'    dcterms:description "evidence_type: {esc(prov["evidence_type"])}" ;')
    if conf.get("level"):
        lines.append(f'    dcterms:description "confidence: {esc(conf["level"])}'
                     f' ({esc(conf.get("basis", ""))})" ;')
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
                  # 表B全字段：输入提供则原样透传，缺省由首条三元组派生
                  "assertion_id": data.get("assertion_id"),
                  "assertion_text": data.get("assertion_text"),
                  "subject": data.get("subject_label") or (triples[0].get("subject") if triples else None),
                  "predicate": data.get("predicate_slug") or (
                      str(triples[0].get("predicate", "")).rstrip("/").rsplit("/", 1)[-1]
                      .rsplit("#", 1)[-1] if triples else None),
                  "predicate_uri": triples[0].get("predicate") if triples else None,
                  "object_or_value": data.get("object_or_value") or (
                      triples[0].get("object") if triples else None),
                  "unit": data.get("unit"),
                  "qualifiers": data.get("qualifiers") or [],
                  "polarity": data.get("polarity"),
                  "triples": triples,
                  "evidence_quote": prov.get("evidence_quote"),
                  "evidence_locator": prov.get("source_locator"),
                  "evidence_type": prov.get("evidence_type"),
                  "confidence_level": conf.get("level"),
                  "confidence_basis": conf.get("basis"),
                  "confidence": data.get("confidence"),
                  "source_id": data.get("source_id") or sm.get("doi_or_id"),
                  "source_metadata": data.get("source_metadata"),
                  "nanopub_id": np_uri,
                  "status": data.get("status") or (
                      "evidence_missing" if etype == "missing" else "ok")}}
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
    # 近重复（同主体-谓语-宾语但限定/极性不同：不是重复，须确认各自保留理由）
    # 与潜在冲突（同主体-谓语、极性相反或宾语不同：各自保留互引，不合并不裁决）
    near_dups, conflicts = [], []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            a, b = items[i], items[j]
            ta = (a.get("assertion") or [{}])[0]; tb = (b.get("assertion") or [{}])[0]
            if not (ta.get("subject") and ta.get("subject") == tb.get("subject")
                    and ta.get("predicate") == tb.get("predicate")):
                continue
            pair = {"assertion_ids": [a.get("assertion_id"), b.get("assertion_id")]}
            if ta.get("object") == tb.get("object"):
                if (a.get("qualifiers") or []) != (b.get("qualifiers") or []) \
                        or a.get("polarity") != b.get("polarity"):
                    near_dups.append({**pair, "note": "同主体-关系-宾语但限定/极性不同，"
                                      "确认非重复后各自保留并在表E登记"})
            else:
                conflicts.append({**pair, "note": "同主体-关系但宾语/数值不同，疑似结论冲突或"
                                  "不同条件结果：各自保留、互引、status 标 conflict 待人工核对"})
            if {a.get("polarity"), b.get("polarity")} == {"positive", "negative"}:
                conflicts.append({**pair, "note": "同主体-关系极性相反：冲突断言各自形式化，不合并、不裁决"})
    rows = [r["assertion_table_row"] for r in reports]
    def count_by(key):
        out = {}
        for r in rows:
            out[str(r.get(key))] = out.get(str(r.get(key)), 0) + 1
        return out
    summary = {
        "by_evidence_type": count_by("evidence_type"),
        "by_confidence_level": count_by("confidence_level"),
        "by_polarity": count_by("polarity"),
        "by_status": count_by("status"),
        "predicate_in_vocab": sum(1 for r in rows if r.get("predicate") in RELATION_VOCAB),
        "predicate_unmapped": [r["assertion_id"] for r in rows
                               if r.get("predicate") not in RELATION_VOCAB],
        "template_uri_warnings": sum(1 for r in reports for w in r["warnings"]
                                     if "模板 URI" in w),
        "evidence_missing_ids": [r["assertion_id"] for r in rows
                                 if r.get("status") == "evidence_missing"],
        "note": "汇总供增益对照与完整性核对：direct 占比、置信度分布、词表覆盖率均由此复算"}
    batch_errors = []
    if not items:
        batch_errors.append("items 为空：至少需要一条断言，不得空集交付")
    ids = [str(it.get("assertion_id")) for it in items if isinstance(it, dict)
           and it.get("assertion_id")]
    dup_ids = sorted({x for x in ids if ids.count(x) > 1})
    if dup_ids:
        batch_errors.append(f"assertion_id 重复: {dup_ids}，逐条改唯一 id 后重跑")
    if len(ids) != len(items):
        batch_errors.append("存在缺 assertion_id 的条目：断言表每行须有唯一 id")
    report = {"rules_version": RULES_VERSION, "mode": "batch",
              "batch_errors": batch_errors,
              "item_count": len(items),
              "publishable_count": sum(1 for r in reports if r["publishable"]),
              "error_count": sum(len(r["errors"]) for r in reports),
              "warning_count": sum(len(r["warnings"]) for r in reports),
              "duplicates": duplicates,
              "near_duplicates": near_dups,
              "potential_conflicts": conflicts,
              "summary": summary,
              "assertion_table": rows,
              "items": reports,
              "publishable": bool(items) and not batch_errors
              and all(r["publishable"] for r in reports) and not duplicates}
    return "\n".join(trigs), report


ROW_REQUIRED = ("assertion_id", "assertion_text", "subject", "predicate",
                "object_or_value", "confidence_basis")
ROW_ENUMS = {"polarity": ("positive", "negative", "no_evidence"),
             "evidence_type": ("direct", "indirect", "missing"),
             "confidence_level": ("high", "medium", "low"),
             "status": ("ok", "evidence_missing", "conflict")}
STATUS_OK = ("completed", "partial", "blocked", "成功", "部分完成", "无法判断", "失败")


def check_result(data):
    """核对平台 result.json：外层契约字段 + 断言表（表B）逐行硬校验。"""
    errors, warnings = [], []
    if not isinstance(data, dict):
        return {"ok": False, "errors": ["result.json 顶层不是对象"], "warnings": []}
    for f in ("case_id", "result", "evidence", "status", "uncertainties"):
        if f not in data:
            errors.append(f"result.json 缺外层字段: {f}")
    status = data.get("status")
    if status not in STATUS_OK:
        errors.append(f"status 缺失或非法: {status!r}（须 completed/partial/blocked）")
    if status in ("completed", "成功") and not data.get("case_id"):
        errors.append("status=completed 但 case_id 为空：须原样回填输入 case_id")
    if not isinstance(data.get("uncertainties"), list):
        errors.append("uncertainties 须为数组（无存疑写 []）")
    ev = data.get("evidence")
    if status in ("completed", "成功") and not ev:
        errors.append("status=completed 但外层 evidence 为空：关键结论须有证据定位")
    if isinstance(ev, list):
        for i, e in enumerate(ev):
            if isinstance(e, dict):
                for k in ("claim", "source", "locator", "quote_or_value"):
                    if not str(e.get(k) or "").strip():
                        errors.append(f"evidence[{i}] 缺/空 {k}")
            elif not str(e or "").strip():
                errors.append(f"evidence[{i}] 为空")
    elif ev is not None and not isinstance(ev, (dict, str)):
        errors.append("evidence 须为数组（每项含 claim/source/locator/quote_or_value）")
    result = data.get("result")
    if not isinstance(result, dict):
        errors.append("result 须为对象（含六张交付表）")
        result = {}
    rows = None
    for key in ("assertion_table", "table_b", "assertions"):
        if isinstance(result.get(key), list):
            rows = result[key]
            break
    if rows is None and isinstance(data.get("assertion_table"), list):
        rows = data["assertion_table"]
    if rows is None:
        errors.append("result 内缺 assertion_table（表B）数组")
        rows = []
    if status in ("completed", "成功") and not rows:
        errors.append("status=completed 但 assertion_table 为空")
    seen = set()
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            errors.append(f"assertion_table[{i}] 不是对象")
            continue
        rid = r.get("assertion_id") or f"#{i}"
        if r.get("assertion_id") in seen:
            errors.append(f"assertion_id 重复: {rid}")
        seen.add(r.get("assertion_id"))
        for k in ROW_REQUIRED:
            if not str(r.get(k) or "").strip():
                errors.append(f"{rid}: 表B字段 {k} 缺/空")
        for k, allowed in ROW_ENUMS.items():
            if r.get(k) not in allowed:
                errors.append(f"{rid}: {k} 缺失或非法: {r.get(k)!r}（须 {'/'.join(allowed)}）")
        if r.get("qualifiers") is not None and not isinstance(r.get("qualifiers"), list):
            errors.append(f"{rid}: qualifiers 须为数组")
        if r.get("evidence_type") != "missing" and r.get("status") != "evidence_missing":
            for k in ("evidence_quote", "evidence_locator"):
                if not str(r.get(k) or "").strip():
                    errors.append(f"{rid}: {k} 为空（无支撑须标 evidence_type=missing）")
    return {"ok": not errors, "rules_version": RULES_VERSION, "errors": errors,
            "warnings": warnings, "assertion_rows": len(rows),
            "case_id": data.get("case_id"), "status": status}


def self_test():
    good = {"base_uri": "https://example.org/nanopub/",
            "assertion": [{"subject": "https://example.org/entity/gene-a",
                           "predicate": "https://example.org/rel/associated-with",
                           "object": "https://example.org/entity/disease-b", "object_type": "uri"},
                          {"subject": "https://example.org/entity/gene-a",
                           "predicate": "https://example.org/rel/effect-size",
                           "object": "1.8", "object_type": "literal",
                           "datatype": "http://www.w3.org/2001/XMLSchema#decimal"}],
            "assertion_text": "Gene A was associated with disease B (OR 1.8).",
            "polarity": "positive", "status": "ok",
            "confidence": {"level": "medium", "basis": "direct quote, single study"},
            "provenance": {"derived_from": "https://example.org/paper/1",
                           "evidence_quote": "Gene A was associated with disease B (OR=1.8).",
                           "evidence_type": "direct",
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
    # v3: 表B全字段透传 + 限定/极性进 TriG + 一致性报警 + 汇总/冲突检出
    full = dict(good2, subject_label="Gene A", predicate_slug="predicts",
                object_or_value="outcome C", unit=None,
                qualifiers=["single cohort", "adults"], polarity="positive",
                status="ok", source_id="10.1/x")
    full["provenance"] = dict(good2["provenance"], evidence_type="direct",
                              evidence_quote="Gene A predicts outcome C in the studied cohort.",
                              source_locator="p.4, Results para 1")
    trig_f, rep_f = build(full)
    row = rep_f["assertion_table_row"]
    assert row["subject"] == "Gene A" and row["predicate"] == "predicts"
    assert row["qualifiers"] == ["single cohort", "adults"] and row["polarity"] == "positive"
    assert row["confidence_level"] == "medium" and row["source_id"] == "10.1/x"
    assert "qualifiers: single cohort; adults" in trig_f and "polarity: positive" in trig_f
    bad_num = dict(full, assertion_text="Gene A predicts outcome C with HR 2.5 in adults.")
    _, rep_n = build(bad_num)
    assert any("未出现在证据摘录" in w for w in rep_n["warnings"]), rep_n["warnings"]
    bad_conf = dict(full, confidence={"level": "high", "basis": "x"})
    bad_conf["provenance"] = dict(full["provenance"], evidence_type="indirect")
    _, rep_c = build(bad_conf)
    assert any("置信度与证据等级不一致" in w for w in rep_c["warnings"])
    neg_item = dict(full, assertion_id="A3", polarity="negative",
                    assertion=[{"subject": "https://example.org/entity/gene-a",
                                "predicate": "https://example.org/rel/predicts",
                                "object": "https://example.org/entity/outcome-d",
                                "object_type": "uri"}],
                    assertion_text="Gene A does not predict outcome D.")
    _, rep_b2 = build_batch([full, neg_item])
    assert rep_b2["summary"]["by_evidence_type"] == {"direct": 2}
    assert rep_b2["summary"]["predicate_in_vocab"] == 2
    assert len(rep_b2["potential_conflicts"]) >= 1
    # 硬校验: 枚举非法/缺字段 = error; 空批量/重复 id 不可发布
    _, rep_e = build(dict(good, polarity="maybe"))
    assert not rep_e["publishable"] and any("polarity" in e for e in rep_e["errors"])
    _, rep_empty = build_batch([])
    assert not rep_empty["publishable"] and rep_empty["batch_errors"]
    _, rep_dupid = build_batch([dict(good, assertion_id="A1"),
                                dict(good2, assertion_id="A1")])
    assert not rep_dupid["publishable"] and any("重复" in e for e in rep_dupid["batch_errors"])
    # --result 契约模式: 合格通过, 缺字段/空证据/枚举非法报错
    row = {"assertion_id": "A1", "assertion_text": "Gene A associated with disease B.",
           "subject": "Gene A", "predicate": "associated-with",
           "object_or_value": "disease B", "qualifiers": [], "polarity": "positive",
           "evidence_quote": "Gene A was associated with disease B.",
           "evidence_locator": "p.3, Results para 2", "evidence_type": "direct",
           "confidence_level": "medium", "confidence_basis": "direct quote",
           "status": "ok"}
    res = {"case_id": "C1", "status": "completed", "uncertainties": [],
           "evidence": [{"claim": "A-B", "source": "paper", "locator": "p.3",
                         "quote_or_value": "associated"}],
           "result": {"assertion_table": [row]}}
    assert check_result(res)["ok"], check_result(res)
    bad_res = {"status": "done", "evidence": [], "uncertainties": "none",
               "result": {"assertion_table": [dict(row, polarity="?", evidence_quote="")]}}
    r_bad = check_result(bad_res)
    assert not r_bad["ok"] and len(r_bad["errors"]) >= 5, r_bad["errors"]
    print("OK nanopub_build self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?"); ap.add_argument("-o", "--output")
    ap.add_argument("--report"); ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--result", help="核对平台 result.json 外层契约与断言表")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input and not a.result:
        ap.error("需要 input.json、--result result.json 或 --self-test")
    path = a.result or a.input
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        print(f"ERROR: 无法读取/解析 {path}: {e}", file=sys.stderr)
        return 2
    if a.result:
        rep = check_result(data)
        text = json.dumps(rep, ensure_ascii=False, indent=2)
        if a.report:
            open(a.report, "w", encoding="utf-8").write(text + "\n")
        print(text)
        return 0 if rep["ok"] else 1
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
