#!/usr/bin/env python3
"""起草期防御性表达预警扫描：中英模式库 + 改法建议，在写作当下拦截而非事后清理。标准库 only。
用法: python3 defensive_prevention_scan.py --text draft.txt [--stage outline|draft]
      python3 defensive_prevention_scan.py --input input.json  # {"text":"...","stage":"draft"}
      python3 defensive_prevention_scan.py --self-test
三类预警: unfounded_doubt 无据疑虑 / strong_claim_then_denial 先立强主张再否认 /
          vague_concession 空泛退让。必要限定(具体设计/样本/数值边界)不预警，只标注保留。"""
import argparse, json, re

PATTERNS = [
    ("unfounded_doubt", r"不能排除.{0,12}(可能|影响|偏差)", "无据疑虑：没有给出疑虑的来源或检验",
     "要么给出依据与检验结果，要么删去；确有未测因素时写明具体变量与为何未测"),
    ("unfounded_doubt", r"(可能|或许|也许).{0,10}(存在|有).{0,8}(偏差|误差|影响|局限)", "无据疑虑：泛称可能有偏差",
     "写明偏差方向与量级估计，或删除"),
    ("unfounded_doubt", r"cannot (?:be )?exclude|we cannot rule out", "Unfounded doubt: exclusion without basis",
     "State what was tested, or delete; name the specific unmeasured factor if real"),
    ("unfounded_doubt", r"it is possible that .{0,40}(bias|error|confound)", "Unfounded doubt: possible bias, no evidence",
     "Quantify direction/magnitude or remove"),
    ("strong_claim_then_denial", r"(并非|不是|并不意味着|不代表).{0,20}(证明|说明|表明|意味着)", "先立强主张再否认的句式骨架",
     "直接陈述实际做了什么、得到什么，不先树立稻草人主张"),
    ("strong_claim_then_denial", r"这(并不|不)意味着", "否认式限定",
     "改写为正向陈述：本研究显示的是 X，范围为 Y"),
    ("strong_claim_then_denial", r"does not (?:prove|mean|imply|demonstrate)", "Strong-claim-then-denial frame",
     "State positively what the study shows and its scope"),
    ("strong_claim_then_denial", r"not (?:intended|meant) to (?:prove|show|claim)", "Intent disclaimer",
     "Delete intent disclaimer; let design and results speak"),
    ("vague_concession", r"尽管.{0,30}但(仍|是)?(存在|有).{0,10}(不足|局限|缺陷)", "空泛退让：承认不足但不说是什么",
     "写明具体局限及其对结论的影响，或删去整句"),
    ("vague_concession", r"(仍|尚)(存在|有)(一定)?(的)?(不足|局限|改进空间)", "空泛退让",
     "具体化：哪个环节、影响多大、后续如何改进"),
    ("vague_concession", r"由于(时间|条件|篇幅)(有限|限制)", "以条件有限作退让",
     "若确影响设计，写明受影响的具体环节；否则删除"),
    ("vague_concession", r"(some|certain) limitations (?:exist|remain)|limitations? (?:should|must) be (?:noted|acknowledged)",
     "Vague concession: limitations exist, unnamed",
     "Name each limitation and its effect on the conclusion, or delete"),
    ("vague_concession", r"further (?:research|studies|work) (?:is|are) (?:needed|warranted|required)",
     "Formulaic further-research concession",
     "Specify the exact open question and design that would answer it"),
    ("vague_concession", r"(有待|需要)进一步(研究|验证|探讨)", "公式化展望退让",
     "写明待答的具体问题与所需设计"),
]
PRESERVE_HINTS = [
    (r"非随机|未随机|观察性研究|回顾性", "非随机/观察性设计——必要限定，保留"),
    (r"样本量|n\s*=\s*\d+|共纳入\s*\d+", "样本量信息——保留"),
    (r"未(达到|见)统计学显著|无统计学差异|阴性结果|p\s*[=>]\s*0\.\d+", "阴性/不显著结果——保留，不得弱化或删除"),
    (r"伦理(批准|审查)|知情同意|注册号|授权", "伦理/授权范围——保留"),
    (r"95%\s*CI|置信区间|效应量", "不确定性量化——保留"),
    (r"non-?randomi[sz]ed|observational|retrospective", "Non-randomized design — preserve"),
    (r"not statistically significant|no significant difference", "Negative result — preserve"),
]


def sentences(text):
    protected = re.sub(r"(\d)\.(\d)", lambda m: m.group(1) + "\u0001" + m.group(2), text.strip())
    parts = re.split(r"(?<=[。！？.!?])\s*", protected)
    return [p.replace("\u0001", ".").strip() for p in parts if p.strip()]


def scan(text, stage="draft"):
    warnings, preserved = [], []
    for i, sent in enumerate(sentences(text), 1):
        keep = [note for pat, note in PRESERVE_HINTS if re.search(pat, sent, re.I)]
        if keep:
            preserved.append({"sentence_id": i, "text": sent, "preserve_reasons": keep})
        for cat, pat, label, fix in PATTERNS:
            m = re.search(pat, sent, re.I)
            if m:
                warnings.append({"sentence_id": i, "category": cat, "matched": m.group(0),
                                 "sentence": sent, "problem": label, "suggested_fix": fix,
                                 "also_has_preserve_content": bool(keep),
                                 "action": "保留必要限定部分，仅改防御性骨架" if keep else "改写或删除该表达"})
    density = round(len(warnings) * 1000 / max(len(re.sub(r"\s", "", text)), 1), 2)
    return {"stage": stage, "sentences": len(sentences(text)),
            "char_count_no_space": len(re.sub(r"\s", "", text)),
            "paragraphs": len([p for p in re.split(r"\n\s*\n", text.strip()) if p.strip()]),
            "warnings": warnings,
            "preserved_qualifications": preserved, "warning_density_per_1000_chars": density,
            "drafting_advice": [
                "起草时每写一个限定语先问：它对应研究记录里的哪一条事实？答不上来就不写。",
                "结论句先写正向主张+范围，再检查是否需要限定，而不是先否认一个没人提出的主张。",
                "局限段落逐条写：局限是什么→影响哪个结论→影响方向/量级→已采取的缓解。",
                "展望句写具体问题与设计，禁止公式化收尾。"],
            "note": "预警只提示句式风险；是否保留取决于研究记录，脚本不自动改写事实。"}


def self_test():
    text = ("本研究为非随机对照设计，共纳入 86 例。两组差异未达到统计学显著（p=0.21）。"
            "不能排除潜在混杂因素的影响。这并不意味着该方法无效。"
            "尽管取得了一定结果，但仍存在不足，有待进一步研究。")
    r = scan(text)
    cats = {w["category"] for w in r["warnings"]}
    assert cats == {"unfounded_doubt", "strong_claim_then_denial", "vague_concession"}, r
    assert len(r["preserved_qualifications"]) == 2, r["preserved_qualifications"]
    clean = scan("随机分组后，干预组误差为 2.3%，对照组为 4.1%（表 2）。")
    assert clean["warnings"] == [], clean
    assert r["char_count_no_space"] > 0 and r["paragraphs"] == 1, r
    print("OK defensive_prevention_scan self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--text"); ap.add_argument("--input"); ap.add_argument("--stage", default="draft")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            d = json.load(f)
        out = scan(d.get("text", ""), d.get("stage", "draft"))
    elif a.text:
        out = scan(open(a.text, encoding="utf-8").read(), a.stage)
    else:
        ap.error("需要 --text / --input / --self-test")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
