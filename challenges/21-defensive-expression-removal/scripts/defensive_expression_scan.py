#!/usr/bin/env python3
"""去除稿件中的冗余防御性表达 —— 分类扫描器，输出逐句处置台账 JSON。标准库 only。

用法:
  python3 defensive_expression_scan.py --text manuscript.txt [--records records.txt]
  python3 defensive_expression_scan.py --input input.json
      # {"text":"稿件全文","study_records":"研究记录摘录(可选)","editorial_requirements":"编辑要求(可选)"}
  python3 defensive_expression_scan.py --self-test

分类(每句可多标，主分类按优先级):
  A unfounded_doubt            无据疑虑：对未检验、未记录的可能性的泛泛担忧
  B strong_claim_then_denial   先立强主张再否认：树立无人提出的主张再声明“并不意味着”
  C vague_concession           空泛退让：承认不足/局限但不指明内容与影响
  D necessary_qualification    必要限定：与研究记录对应的真实边界 —— 保留，禁止删除
  E factual_statement          事实陈述：无防御性骨架 —— 不动
处置建议 disposition: remove / rewrite_positive / concretize_or_remove /
                      preserve / keep / review(需对照研究记录人工判定)
铁律: D 类保留规则优先于 A/B/C 命中；同句兼有 D 与 A/B/C 时只改骨架、保事实内核，
      disposition=rewrite_preserving_qualification。删除量不是质量指标。
脚本只做分类与台账，不自动改写、不判定事实真伪；最终处置须对照研究记录与编辑要求。"""
import argparse, json, re

# ---------- A 无据疑虑 ----------
A_PATTERNS = [
    (r"不能排除.{0,16}(可能|影响|偏差|干扰)", "不能排除…影响"),
    (r"不排除.{0,12}(可能|存在)", "不排除…可能"),
    (r"(可能|或许|也许|说不定).{0,12}(存在|有|受到).{0,10}(偏差|误差|混杂|干扰|影响|局限)", "可能存在偏差(无据)"),
    (r"(潜在|未知|未测量|未观察)的?(混杂|干扰|偏差)(因素)?", "潜在/未知混杂因素"),
    (r"(结果|结论)(的)?(可靠性|可信度|稳健性)(有待|需要|尚需)(进一步)?(验证|检验|确认)", "可靠性有待验证(泛称)"),
    (r"尚不能(确定|断定|肯定)", "尚不能确定"),
    (r"cannot (?:be )?exclude|can ?not rule out|we cannot rule out", "cannot exclude / rule out"),
    (r"it is possible that .{0,50}(bias|confound|error|influence)", "it is possible that … bias"),
    (r"(potential|unmeasured|unknown) confound", "potential/unmeasured confounder"),
    (r"may be subject to .{0,30}(bias|error|limitation)", "may be subject to bias"),
    (r"caution (?:is|should be) (?:warranted|exercised) when interpreting", "caution warranted(泛称)"),
    (r"results? should be interpreted with caution", "interpret with caution(泛称)"),
]
# ---------- B 先立强主张再否认 ----------
B_PATTERNS = [
    (r"(这|本文|本研究|上述结果)?(并不|不|并非|不是)(意味着|代表|说明|表明|证明)", "并不意味着/不代表"),
    (r"(并非|不是)要(证明|说明|宣称|主张)", "并非要证明"),
    (r"无意(证明|宣称|主张|表明)", "无意证明/宣称"),
    (r"不能(据此)?(得出|推断|认为).{0,20}(结论|因果)", "不能据此得出…结论(稻草人式)"),
    (r"does not (?:prove|mean|imply|demonstrate|establish)", "does not prove/mean/imply"),
    (r"is not (?:intended|meant) to (?:prove|show|claim|demonstrate)", "not intended to prove"),
    (r"we do not (?:claim|argue|suggest) that", "we do not claim that"),
    (r"should not be (?:interpreted|taken) as (?:proof|evidence that)", "should not be taken as proof"),
    (r"no claim is (?:made|being made)", "no claim is made"),
]
# ---------- C 空泛退让 ----------
C_PATTERNS = [
    (r"(仍|尚|还)(存在|有)(一定|诸多|不少)?(的)?(不足|局限|缺陷|改进空间|问题)", "仍存在不足/局限(未指明)"),
    (r"尽管.{0,40}(但|然而).{0,16}(不足|局限|缺陷|有待)", "尽管…但仍有不足"),
    (r"由于(时间|条件|篇幅|资源|精力)(有限|限制|所限)", "由于时间/条件有限"),
    (r"(有待|需要|尚需)进一步(研究|验证|探讨|完善|探索)", "有待进一步研究(公式化)"),
    (r"(研究|本文|工作)(仍)?(存在|有)(一定)?局限性", "存在一定局限性(未指明)"),
    (r"不可避免地(存在|有).{0,10}(局限|不足|误差)", "不可避免地存在局限"),
    (r"(some|certain|several) limitations? (?:exist|remain|should be noted)", "some limitations exist"),
    (r"limitations? (?:of this study )?(?:should|must|need to) be (?:noted|acknowledged|considered)", "limitations should be noted"),
    (r"further (?:research|studies|work|investigation) (?:is|are) (?:needed|warranted|required|necessary)", "further research is needed"),
    (r"due to (?:time|resource|space) (?:constraints|limitations)", "due to time constraints"),
    (r"this study (?:also )?has (?:some|certain|several) limitations", "this study has some limitations"),
]
# ---------- D 必要限定（保留规则，优先于 A/B/C） ----------
D_PATTERNS = [
    (r"非随机|未(进行)?随机(分组|分配)|观察性(研究|设计)|回顾性(研究|分析)|横断面", "非随机/观察性设计"),
    (r"non-?randomi[sz]ed|not randomi[sz]ed|no randomi[sz]ation|observational (?:study|design)|retrospective|cross-?sectional", "non-randomized/observational design"),
    (r"未(达到|见|显示)统计学显著|无统计学(显著)?差异|差异无统计学意义|阴性结果|主要终点未", "阴性/不显著结果"),
    (r"not statistically significant|no significant difference|primary endpoint was not met|negative result", "negative/non-significant result"),
    (r"(共)?纳入\s*\d+|样本量(为|是)?\s*\d+|n\s*=\s*\d+|失访\s*\d+|脱落\s*\d+", "具体样本量/失访数"),
    (r"伦理(委员会)?(批准|审查)|知情同意|注册号|批号|授权(范围|使用)|数据使用协议", "伦理/授权范围"),
    (r"ethics (?:approval|committee)|informed consent|trial registration|approved by", "ethics/consent/registration"),
    (r"95%\s*CI|置信区间|效应量|标准误|p\s*[=<>]\s*0\.\d+", "不确定性量化数值"),
    (r"仅(在|适用于|限于).{0,24}(人群|样本|条件|地区|年龄|场景|数据)", "明确适用范围"),
    (r"(随访|观察)(时间|期)(为|仅)?\s*\d+\s*(天|周|月|年)", "具体随访时长"),
    (r"单中心|单一样本来源|来自单一", "单中心/单一来源(具体)"),
    (r"single-?cent(?:er|re)|follow-?up (?:of|period|was|lasted) \d+", "single-center / follow-up duration"),
]
# 事实内核信号：数值、比较、引用标记 —— 含此类信号的句子删除前必须复核
FACT_SIGNALS = [
    (r"\d+(\.\d+)?\s*%", "百分比数值"),
    (r"\d+(\.\d+)?\s*(mg|kg|mm|cm|例|人|次|倍|分|秒|天|周|月|年)", "带单位数值"),
    (r"(高于|低于|优于|劣于|增加|减少|提升|下降)\s*\d", "带数值比较"),
    (r"\[\d+\]|\(\w+ et al\.?,? \d{4}\)|图\s*\d|表\s*\d|Fig\.?\s*\d|Table\s*\d", "引用/图表定位"),
]
# 事实反转风险信号：否定词与范围词，改写时最易翻转原意
REVERSAL_SIGNALS = [
    (r"未|无|不|非|没有|并非|不能|不得", "否定词"),
    (r"仅|只|限于|除.{0,8}外|所有|全部|任何|均|皆", "范围词"),
    (r"\bnot\b|\bno\b|\bnever\b|\bonly\b|\ball\b|\bnone\b", "negation/scope word"),
]

DISPOSITION = {
    "A": ("remove_or_substantiate",
          "对照研究记录：疑虑有记录依据→改写为具体限定(D类)保留；无依据→整句/分句删除"),
    "B": ("rewrite_positive",
          "删去否认骨架，改写为正向陈述：本研究做了什么、得到什么、范围多大"),
    "C": ("concretize_or_remove",
          "能指明具体局限及影响→具体化保留；指明不了→删除，不留空泛退让"),
    "D": ("preserve", "必要限定，与研究记录对应的真实边界，逐字保留核心信息"),
    "E": ("keep", "事实陈述，无防御性骨架，不动"),
}


def sentences(text):
    protected = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\u0001" + m.group(2), text.strip())
    parts = re.split(r"(?<=[。！？.!?])\s*", protected)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def match_all(sent, patterns):
    out = []
    for pat, label in patterns:
        m = re.search(pat, sent, re.I)
        if m:
            out.append({"pattern": label, "matched_text": m.group(0)})
    return out


def classify_sentence(sent):
    hits = {"A": match_all(sent, A_PATTERNS), "B": match_all(sent, B_PATTERNS),
            "C": match_all(sent, C_PATTERNS), "D": match_all(sent, D_PATTERNS)}
    fact = match_all(sent, FACT_SIGNALS)
    reversal = match_all(sent, REVERSAL_SIGNALS)
    cats = [c for c in "ABCD" if hits[c]]
    if not cats:
        primary = "E"
    elif "D" in cats and len(cats) > 1:
        primary = "D+" + "".join(c for c in cats if c != "D")  # 混合句：保内核改骨架
    else:
        primary = cats[0]
    if primary.startswith("D+"):
        disposition = "rewrite_preserving_qualification"
        rationale = ("同句含必要限定与防御性骨架：只删/改骨架，必要限定的事实内核"
                     "(设计/数值/范围/授权)必须原样保留，改后逐项核对")
    else:
        disposition, rationale = DISPOSITION[primary]
    risk = []
    if fact and disposition not in ("preserve", "keep"):
        risk.append("含事实内核信号，处置前须把数值/引用迁移到保留句或确认其在别处完整出现")
    if reversal and disposition not in ("preserve", "keep"):
        risk.append("含否定/范围词，改写后须做事实反转复核(原意方向与范围不变)")
    return {"categories": cats or ["E"], "primary_category": primary,
            "matched_patterns": {k: v for k, v in hits.items() if v},
            "fact_signals": fact, "reversal_signals": reversal,
            "disposition": disposition, "rationale": rationale, "risk_flags": risk}


def scan(text, study_records="", editorial_requirements=""):
    sents = sentences(text)
    ledger = []
    for i, sent in enumerate(sents, 1):
        row = {"sentence_id": i, "original_text": sent}
        row.update(classify_sentence(sent))
        row["basis_check"] = ("对照研究记录核对该句疑虑/限定是否有据" if row["primary_category"] != "E"
                              else "无防御性骨架，无需依据核对")
        row["final_disposition"] = None  # 由执行者对照记录填写: removed/rewritten/preserved/kept
        row["revised_text"] = None
        row["evidence_locator"] = None   # 研究记录/编辑要求中的定位
        ledger.append(row)
    from collections import Counter
    counts = Counter(r["primary_category"] for r in ledger)
    actionable = [r["sentence_id"] for r in ledger
                  if r["disposition"] not in ("preserve", "keep")]
    preserve_ids = [r["sentence_id"] for r in ledger if "D" in r["categories"]]
    return {
        "sentences_total": len(sents),
        "category_counts": dict(counts),
        "actionable_sentence_ids": actionable,
        "preserve_sentence_ids": preserve_ids,
        "ledger": ledger,
        "has_study_records": bool(study_records.strip()),
        "has_editorial_requirements": bool(editorial_requirements.strip()),
        "warnings": ([] if study_records.strip() else
                     ["未提供研究记录：A 类无据疑虑无法判定有据/无据，相关句只能标 review，不得直接删除"]),
        "principles": [
            "删除量不是质量：原稿已合适的句子 disposition=keep/preserve，不为改而改",
            "D 类保留优先：非随机设计、阴性结果、真实限制、授权范围不得删除或弱化",
            "每句处置必须回填 final_disposition 与 evidence_locator，台账覆盖全部句子",
            "改写后做事实反转复核：数值、否定方向、适用范围、证据力度与原稿一致"],
    }


def self_test():
    text = ("本研究为非随机对照设计，共纳入 86 例患者。两组主要终点差异未达到统计学显著（p=0.21）。"
            "不能排除潜在混杂因素对结果的影响。这并不意味着该干预完全无效。"
            "尽管本研究取得了一定进展，但仍存在不足，有待进一步研究。"
            "干预组复发率为 12.4%，对照组为 18.9%（表 2）。"
            "本研究经伦理委员会批准（批号 2024-01），所有受试者均签署知情同意。"
            "Further research is needed. This does not prove causality. "
            "The study was not randomized and follow-up was 12 months.")
    r = scan(text, study_records="记录：非随机，n=86")
    prim = [row["primary_category"] for row in r["ledger"]]
    assert prim[0].startswith("D"), prim
    assert prim[1].startswith("D"), prim          # 阴性结果保留
    assert prim[2] == "A", prim                    # 无据疑虑
    assert prim[3] == "B", prim                    # 先立强主张再否认
    assert prim[4] == "C", prim                    # 空泛退让
    assert prim[5] == "E" and r["ledger"][5]["fact_signals"], prim
    assert prim[6].startswith("D"), prim          # 伦理授权保留
    assert prim[7] == "C" and prim[8] == "B", prim
    assert prim[9].startswith("D"), prim          # 英文非随机+随访保留
    assert set(r["preserve_sentence_ids"]) >= {1, 2, 7, 10}, r["preserve_sentence_ids"]
    # 混合句：必要限定 + 防御骨架
    mixed = scan("本研究为单中心研究，不能排除选择偏倚的影响。", study_records="单中心")
    assert mixed["ledger"][0]["primary_category"].startswith("D+"), mixed
    assert mixed["ledger"][0]["disposition"] == "rewrite_preserving_qualification"
    # 无记录时警告
    assert scan("不能排除混杂的影响。")["warnings"]
    # 干净文本不误报
    clean = scan("随机分组后干预组误差 2.3%，低于对照组 4.1%。")
    assert clean["actionable_sentence_ids"] == [], clean
    print("OK defensive_expression_scan self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--records"); ap.add_argument("--input")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            d = json.load(f)
        out = scan(d.get("text", ""), d.get("study_records", ""),
                   d.get("editorial_requirements", ""))
    elif a.text:
        records = open(a.records, encoding="utf-8").read() if a.records else ""
        out = scan(open(a.text, encoding="utf-8").read(), records)
    else:
        ap.error("需要 --text / --input / --self-test")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
