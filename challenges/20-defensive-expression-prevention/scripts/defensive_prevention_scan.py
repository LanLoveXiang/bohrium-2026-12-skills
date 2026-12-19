#!/usr/bin/env python3
"""起草期防御性表达预警扫描 v2：中英模式库 + 改法建议，在写作当下拦截而非事后清理。标准库 only。

用法:
  python3 defensive_prevention_scan.py --text draft.txt [--stage outline|draft]
      [--design observational|randomized|exploratory|qualitative]
      [--checklist boundaries.txt] [--word-range 800-1200]
  python3 defensive_prevention_scan.py --text draft.txt --out prevention_scan.json [--strict]
  python3 defensive_prevention_scan.py --input input.json
      # {"text":"...","stage":"draft","design":"observational",
      #  "checklist":["非随机","阴性结果"],"word_range":[800,1200]}
  python3 defensive_prevention_scan.py --self-test

预警类别: unfounded_doubt 无据疑虑 / strong_claim_then_denial 先立强主张再否认 /
  vague_concession 空泛退让 / hedge_stacking 限定语叠加 /
  paragraph_opening_concession 段首退让 / overclaim_causal 因果越界(仅观察性/探索性设计)。
必要限定(具体设计/样本/数值边界)不预警，只标注保留。含具体锚点(数值/检验/校正说明)的
疑虑/退让句降为 exempted_candidates：不是自动放行，须人工确认锚点对应研究记录后才可保留。
--checklist 为起草前边界清单(一行一条必写短语)，输出逐条 present/missing，缺项即 R2 风险。
空稿/未填标记未填/重复段/正文附来源表或自评表为无歧义硬预警，verdict 必 revise。
--checklist 匹配做空格归一（86 例=86例），仍缺即真缺。脚本只预警不改写。"""
import argparse, json, re

PATTERNS = [
    ("unfounded_doubt", r"不能排除.{0,12}(可能|影响|偏差|混杂)", "无据疑虑：没有给出疑虑的来源或检验",
     "要么给出依据与检验结果，要么删去；确有未测因素时写明具体变量与为何未测"),
    ("unfounded_doubt", r"(可能|或许|也许).{0,10}(存在|有).{0,8}(偏差|误差|影响|局限|混杂)", "无据疑虑：泛称可能有偏差",
     "写明偏差方向与量级估计，或删除"),
    ("unfounded_doubt", r"尚(不明确|不清楚|不能确定|无法确定|待(明确|确定|验证))", "无据疑虑：尚不明确但不说缺什么证据",
     "写明缺哪项数据/检验、补上后能回答什么；记录未提及则整句不写"),
    ("unfounded_doubt", r"(需|应|须|要)(谨慎|慎重)(解读|解释|看待|对待)", "空泛谨慎：不说谨慎的理由",
     "写明具体原因(设计/样本/测量)及其影响方向，或删除"),
    ("unfounded_doubt", r"cannot (?:be )?exclude|we cannot rule out", "Unfounded doubt: exclusion without basis",
     "State what was tested, or delete; name the specific unmeasured factor if real"),
    ("unfounded_doubt", r"it is possible that .{0,40}(bias|error|confound)", "Unfounded doubt: possible bias, no evidence",
     "Quantify direction/magnitude or remove"),
    ("unfounded_doubt", r"(should|must) be interpreted with caution|interpret(ed)? with caution", "Vague caution, no reason given",
     "Name the concrete reason (design/sample/measurement) and its direction, or delete"),
    ("unfounded_doubt", r"remains? (unclear|unknown|to be (determined|clarified))", "Unclear what evidence is missing",
     "State which data/test is missing and what it would settle, or delete"),
    ("strong_claim_then_denial", r"(并非|不是|并不意味着|不代表).{0,20}(证明|说明|表明|意味着)", "先立强主张再否认的句式骨架",
     "直接陈述实际做了什么、得到什么，不先树立稻草人主张"),
    ("strong_claim_then_denial", r"这(并不|不)意味着", "否认式限定",
     "改写为正向陈述：本研究显示的是 X，范围为 Y"),
    ("strong_claim_then_denial", r"(无意|并非旨在|不旨在)(证明|说明|声称)", "意图声明式设防",
     "删意图声明，让设计与结果自己说话"),
    ("strong_claim_then_denial", r"does not (?:prove|mean|imply|demonstrate)", "Strong-claim-then-denial frame",
     "State positively what the study shows and its scope"),
    ("strong_claim_then_denial", r"not (?:intended|meant) to (?:prove|show|claim)", "Intent disclaimer",
     "Delete intent disclaimer; let design and results speak"),
    ("vague_concession", r"尽管.{0,30}但(仍|是)?(存在|有).{0,10}(不足|局限|缺陷)", "空泛退让：承认不足但不说是什么",
     "写明具体局限及其对结论的影响，或删去整句"),
    ("vague_concession", r"(仍|尚)(存在|有)(一定)?(的)?(不足|局限|改进空间)", "空泛退让",
     "具体化：哪个环节、影响多大、后续如何改进"),
    ("vague_concession", r"(存在|有)(一定|某些|诸多)(的)?(不足|局限|缺陷|问题)", "空泛退让：一定/某些不足",
     "逐条写局限名称→影响→缓解，不写总括自贬"),
    ("vague_concession", r"由于(时间|条件|篇幅)(有限|限制)", "以条件有限作退让",
     "若确影响设计，写明受影响的具体环节；否则删除"),
    ("vague_concession", r"(在)?一定程度上|在某种程度上|相对而言.{0,8}(较|更)", "模糊程度词稀释主张",
     "给出数值/比较基准，或删程度词直接陈述"),
    ("vague_concession", r"(样本量|样本)(较|偏|相对)?小(?![^，。；]{0,6}\d)", "只说样本小、不给数字与影响",
     "写实际 n、精度/功效受何影响；记录有数字必须带数字"),
    ("vague_concession", r"(some|certain) limitations (?:exist|remain)|limitations? (?:should|must) be (?:noted|acknowledged)",
     "Vague concession: limitations exist, unnamed",
     "Name each limitation and its effect on the conclusion, or delete"),
    ("vague_concession", r"not without (its )?limitations|despite (these|the|its) limitations",
     "Formulaic limitations concession",
     "Name the limitation in this sentence or drop the frame"),
    ("vague_concession", r"further (?:research|studies|work) (?:is|are) (?:needed|warranted|required)",
     "Formulaic further-research concession",
     "Specify the exact open question and design that would answer it"),
    ("vague_concession", r"(有待|需要)进一步(研究|验证|探讨)", "公式化展望退让",
     "写明待答的具体问题与所需设计"),
    ("vague_concession", r"(未来|今后|后续)(将|应|可)?(进一步|继续)?(深入)?(研究|探讨|探索|验证)(?![^。]{0,10}(样本|设计|队列|试验|数据|指标))",
     "公式化展望：只说未来研究、不说问题与设计",
     "展望=具体问题+所需设计/数据；写不出就删展望句"),
    ("vague_concession", r"(具有|有)(重要|广阔|良好|潜在).{0,6}(意义|前景|价值|应用前景)|为.{0,12}提供(了)?(新的)?(思路|参考|依据|借鉴)",
     "公式化意义宣称，无具体落点",
     "写清对谁、在哪个决策/环节有用；无记录支撑则删"),
    ("vague_concession", r"(provides?|offers?) (new |valuable )?(insights?|evidence|reference)|broad (application )?prospects?",
     "Formulaic significance claim",
     "State who can use this, for which decision; otherwise delete"),
]
# 观察性/探索性设计下才触发的因果越界（R3 证据力度）
CAUSAL_PATTERNS = [
    (r"(证明|证实)了|导致|引起|造成|使得.{0,12}(升高|降低|增加|减少|改善|恶化)", "观察性/探索性设计写成因果断言",
     "改关联表述：与…相关/伴随…；因果只在随机干预且记录支持时写"),
    (r"\b(proves?|causes?|caused|leads? to|results? in|demonstrates? that)\b", "Causal claim beyond design",
     "Use association language unless randomized design supports causality"),
]
HEDGES = ["可能", "也许", "或许", "大概", "似乎", "好像", "一定程度", "相对",
          "may", "might", "could", "possibly", "potentially", "perhaps", "seems", "appear"]
PRESERVE_HINTS = [
    (r"非随机|未随机|观察性研究|回顾性|横断面", "非随机/观察性设计——必要限定，保留"),
    (r"随机(分组|对照|分配)|双盲|单盲|盲法", "随机/盲法设计事实——保留"),
    (r"样本量|n\s*=\s*\d+|共纳入\s*\d+|纳入.{0,6}\d+\s*(例|人|名)", "样本量信息——保留"),
    (r"未(达到|见)统计学显著|无统计学差异|阴性结果|p\s*[=>]\s*0\.\d+", "阴性/不显著结果——保留，不得弱化或删除"),
    (r"伦理(批准|审查)|知情同意|注册号|授权", "伦理/授权范围——保留"),
    (r"95%\s*CI|置信区间|效应量", "不确定性量化——保留"),
    (r"随访|单中心|多中心|纳入标准|排除标准|主要终点|次要终点|缺失数据", "随访/中心/标准/终点——设计边界，保留"),
    (r"non-?randomi[sz]ed|observational|retrospective|cross-?sectional", "Non-randomized design — preserve"),
    (r"not statistically significant|no significant difference", "Negative result — preserve"),
    (r"follow-?up|single-?cent(er|re)|inclusion criteria|primary (endpoint|outcome)", "Design boundary — preserve"),
]
# 具体锚点：数值/统计量/已做检验。含锚点的疑虑/退让句降为豁免候选（仍须人工核对记录）。
ANCHOR = re.compile(r"\d|95%\s*CI|置信区间|敏感性分析|校正后|调整(了|后)|亚组分析|"
                    r"sensitivity analysis|adjusted for|subgroup", re.I)
OPENING_CONCESSION = re.compile(
    r"^(尽管|虽然|然而|但是|但|不过|遗憾的是|值得注意的是|需要指出的是|"
    r"although|however|nevertheless|admittedly|it should be noted)", re.I)


def sentences(text):
    protected = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\u0001" + m.group(2), text.strip())
    parts = re.split(r"(?<=[。！？.!?])\s*", protected)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def word_count_est(text):
    """中文按字、英文按词的估算字数，与常见字数范围口径一致。"""
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    en = len(re.findall(r"[A-Za-z][A-Za-z'-]*", text))
    nums = len(re.findall(r"\d+(?:\.\d+)?", text))
    return cjk + en + nums


def scan(text, stage="draft", design=None, checklist=None, word_range=None):
    warnings, preserved, exempted = [], [], []
    sents = sentences(text)
    for i, sent in enumerate(sents, 1):
        keep = [note for pat, note in PRESERVE_HINTS if re.search(pat, sent, re.I)]
        if keep:
            preserved.append({"sentence_id": i, "text": sent, "preserve_reasons": keep})
        anchored = bool(ANCHOR.search(sent))
        for cat, pat, label, fix in PATTERNS:
            m = re.search(pat, sent, re.I)
            if not m:
                continue
            item = {"sentence_id": i, "category": cat, "matched": m.group(0),
                    "sentence": sent, "problem": label, "suggested_fix": fix,
                    "also_has_preserve_content": bool(keep),
                    "action": "保留必要限定部分，仅改防御性骨架" if keep else "改写或删除该表达"}
            if anchored and cat in ("unfounded_doubt", "vague_concession"):
                item["exemption_reason"] = "句中含具体锚点(数值/检验/校正)，人工确认锚点对应研究记录后可保留，否则按预警处置"
                exempted.append(item)
            else:
                warnings.append(item)
        hedges = [h for h in HEDGES if re.search(r"\b" + re.escape(h) + r"\b" if h.isascii() else re.escape(h), sent, re.I)]
        if len(hedges) >= 2:
            warnings.append({"sentence_id": i, "category": "hedge_stacking",
                             "matched": "+".join(hedges), "sentence": sent,
                             "problem": "限定语叠加（%s）稀释结论" % "/".join(hedges),
                             "suggested_fix": "只留一个与证据力度匹配的限定，其余删；能给数值就给数值",
                             "also_has_preserve_content": bool(keep),
                             "action": "保留必要限定部分，仅改防御性骨架" if keep else "改写或删除该表达"})
        if design in ("observational", "exploratory", "qualitative"):
            for pat, label, fix in CAUSAL_PATTERNS:
                m = re.search(pat, sent, re.I)
                if m:
                    warnings.append({"sentence_id": i, "category": "overclaim_causal",
                                     "matched": m.group(0), "sentence": sent, "problem": label,
                                     "suggested_fix": fix, "also_has_preserve_content": bool(keep),
                                     "action": "改关联/提示表述，力度与设计匹配"})
    paras = [p.strip() for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]
    for pi, para in enumerate(paras, 1):
        first = sentences(para)[0] if sentences(para) else ""
        if OPENING_CONCESSION.match(first):
            warnings.append({"sentence_id": None, "paragraph_id": pi,
                             "category": "paragraph_opening_concession",
                             "matched": first[:24], "sentence": first,
                             "problem": "段首即退让/转折，段落主张被自我削弱",
                             "suggested_fix": "段首改正向主张句（发现+范围），边界移到段末具体写",
                             "also_has_preserve_content": False, "action": "重排段落结构"})
    # 无歧义硬预警：空稿、未填标记、重复段、正文附表（措辞类预警仍保持 warning 性质逐条处置）
    if not text.strip():
        warnings.append({"sentence_id": None, "category": "empty_text",
                         "matched": "", "sentence": "",
                         "problem": "正文为空，未交付讨论正文",
                         "suggested_fix": "按分诊与约束单起草完整正文后复跑",
                         "also_has_preserve_content": False, "action": "补写正文"})
    for m in re.finditer(r"〈[^〉]*〉|\b" + "TO" + r"DO\b|\b" + "X"*3 + r"+\b|待填|待补充|\[insert[^\]]*\]|<[A-Za-z_][^>]{0,29}>", text, re.I):
        warnings.append({"sentence_id": None, "category": "placeholder_left",
                         "matched": m.group(0), "sentence": m.group(0),
                         "problem": "未填标记未填，正文未完成",
                         "suggested_fix": "填入研究记录的真实数值/名称；记录没有则删该句并记 uncertainties",
                         "also_has_preserve_content": False, "action": "填实或删除"})
    seen_paras = {}
    for pi, para in enumerate(paras, 1):
        key = re.sub(r"\s", "", para)
        if len(key) >= 30 and key in seen_paras:
            warnings.append({"sentence_id": None, "paragraph_id": pi,
                             "category": "duplicate_paragraph",
                             "matched": para[:24], "sentence": para[:60],
                             "problem": f"与第 {seen_paras[key]} 段完全重复，疑似复制未改",
                             "suggested_fix": "删重复段或改写为本段应写内容，复核字数",
                             "also_has_preserve_content": False, "action": "删除或改写"})
        seen_paras.setdefault(key, pi)
    for m in re.finditer(r"(来源核对表|来源表|自评表|分诊表|预警台账|处置台账)", text):
        warnings.append({"sentence_id": None, "category": "body_appendix",
                         "matched": m.group(0), "sentence": m.group(0),
                         "problem": "正文附来源/自评/台账表，题面要求正文不另附表",
                         "suggested_fix": "移入 result.json 的 evidence/log，正文只留讨论本身",
                         "also_has_preserve_content": False, "action": "移出正文"})
    by_cat = {}
    for w in warnings:
        by_cat[w["category"]] = by_cat.get(w["category"], 0) + 1
    wc = word_count_est(text)
    out = {"stage": stage, "design": design, "sentences": len(sents),
           "char_count_no_space": len(re.sub(r"\s", "", text)),
           "word_count_est": wc, "paragraphs": len(paras),
           "warnings": warnings, "warnings_by_category": by_cat,
           "exempted_candidates": exempted,
           "preserved_qualifications": preserved,
           "warning_density_per_1000_chars": round(len(warnings) * 1000 / max(len(re.sub(r"\s", "", text)), 1), 2),
           "drafting_advice": [
               "起草时每写一个限定语先问：它对应研究记录里的哪一条事实？答不上来就不写。",
               "结论句先写正向主张+范围，再检查是否需要限定，而不是先否认一个没人提出的主张。",
               "局限段落逐条写：局限是什么→影响哪个结论→影响方向/量级→已采取的缓解。",
               "展望句写具体问题与设计，禁止公式化收尾。",
               "exempted_candidates 不是放行：逐条确认锚点在研究记录中有对应条目，确认不了按预警处置。"],
           "note": "预警只提示句式风险；是否保留取决于研究记录，脚本不自动改写事实。"}
    if checklist:
        squashed = re.sub(r"\s", "", text)
        out["boundary_checklist"] = [
            {"item": item, "present": re.sub(r"\s", "", item) in squashed}
            for item in checklist if item.strip()]
        out["boundary_missing"] = [c["item"] for c in out["boundary_checklist"] if not c["present"]]
    out["checks_complete"] = bool(checklist) and bool(word_range) and design is not None
    if not out["checks_complete"]:
        out["checks_missing"] = [n for n, v in (("design", design),
                                 ("checklist", checklist), ("word_range", word_range)) if not v]
    if word_range:
        lo, hi = word_range
        out["word_range"] = [lo, hi]
        out["word_count_in_range"] = lo <= wc <= hi
    out["verdict"] = ("pass" if not warnings and not out.get("boundary_missing")
                      and out.get("word_count_in_range", True) else "revise")
    return out


def self_test():
    text = ("本研究为非随机对照设计，共纳入 86 例。两组差异未达到统计学显著（p=0.21）。"
            "不能排除潜在混杂因素的影响。这并不意味着该方法无效。"
            "尽管取得了一定结果，但仍存在不足，有待进一步研究。")
    r = scan(text)
    cats = {w["category"] for w in r["warnings"]}
    assert {"unfounded_doubt", "strong_claim_then_denial", "vague_concession"} <= cats, r
    assert len(r["preserved_qualifications"]) == 2, r["preserved_qualifications"]
    clean = scan("随机分组后，干预组误差为 2.3%，对照组为 4.1%（表 2）。")
    assert clean["warnings"] == [] and clean["verdict"] == "pass", clean
    # 豁免：含具体锚点的疑虑句降为候选，不进 warnings
    ex = scan("校正年龄与基线血压后效应仍为 0.42（95% CI 0.18–0.66），但不能排除未测混杂的影响。")
    assert ex["warnings"] == [] and len(ex["exempted_candidates"]) == 1, ex
    # 限定叠加 + 段首退让
    hs = scan("尽管结果可能也许存在偏差。\n\n干预组误差更低。")
    hc = {w["category"] for w in hs["warnings"]}
    assert "hedge_stacking" in hc and "paragraph_opening_concession" in hc, hs
    # 因果越界只在观察性设计触发
    assert scan("该因素导致住院率升高。", design="observational")["warnings_by_category"].get("overclaim_causal") == 1
    assert scan("该因素导致住院率升高。", design="randomized")["warnings"] == []
    # 边界清单 + 字数范围
    ck = scan(text, checklist=["非随机", "随访"], word_range=[10, 1000])
    assert ck["boundary_missing"] == ["随访"] and ck["word_count_in_range"] is True, ck
    assert scan(text, word_range=[1000, 2000])["word_count_in_range"] is False
    # 硬预警：空稿/未填标记/重复段/正文附表；清单空格归一
    assert scan("")["verdict"] == "revise"
    assert "empty_text" in scan("")["warnings_by_category"]
    ph = scan("干预组误差为〈数值〉，" + "TO" + "DO 待填。")
    assert "placeholder_left" in ph["warnings_by_category"] and ph["verdict"] == "revise", ph
    para = "本研究为非随机对照设计，共纳入八十六例受试者，随访十二周后评估主要终点变化。"
    dp = scan(para + "\n\n" + para)
    assert "duplicate_paragraph" in dp["warnings_by_category"], dp
    ba = scan("讨论正文如下。\n\n来源表：条目一。")
    assert "body_appendix" in ba["warnings_by_category"], ba
    ck2 = scan("共纳入 86 例，随访12周。", checklist=["86例", "随访 12 周", "单中心"])
    assert ck2["boundary_missing"] == ["单中心"], ck2
    assert scan("正文。")["checks_complete"] is False
    assert r["char_count_no_space"] > 0 and r["paragraphs"] == 1 and r["word_count_est"] > 0, r
    print("OK defensive_prevention_scan self-test passed (v2)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--input"); ap.add_argument("--stage", default="draft")
    ap.add_argument("--design", choices=["observational", "randomized", "exploratory", "qualitative"])
    ap.add_argument("--checklist", help="边界清单文件，一行一条必写短语")
    ap.add_argument("--word-range", help="如 800-1200")
    ap.add_argument("--out", help="扫描 JSON 写到该路径（缺省打印 stdout）")
    ap.add_argument("--strict", action="store_true", help="verdict 非 pass 时退出码为 1")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    checklist = None
    if a.checklist:
        checklist = [ln.strip() for ln in open(a.checklist, encoding="utf-8") if ln.strip()]
    word_range = None
    if a.word_range:
        lo, hi = a.word_range.split("-"); word_range = [int(lo), int(hi)]
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            d = json.load(f)
        out = scan(d.get("text", ""), d.get("stage", "draft"), d.get("design", a.design),
                   d.get("checklist", checklist), d.get("word_range", word_range))
    elif a.text:
        out = scan(open(a.text, encoding="utf-8").read(), a.stage, a.design, checklist, word_range)
    else:
        ap.error("需要 --text / --input / --self-test")
    rendered = json.dumps(out, ensure_ascii=False, indent=2)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(rendered + "\n")
    else:
        print(rendered)
    if a.strict and out.get("verdict") != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
