#!/usr/bin/env python3
"""论证结构抽取：主张/证据/推理标记、循环论证与逻辑跳跃清单。标准库 only。
用法: python3 argument_extract.py --input examples/input.json
输入: {"paragraphs":["段落1",...]} 或 {"text":"全文"}
输出: 逐句分类(claim/evidence/reasoning/hedge/absolute)、推理链、风险标记。
注意: 标记词分类是初筛,最终判定须人工读上下文;脚本不代替语义判断。
"""
import argparse, json, re, sys
from collections import Counter

RULES_VERSION = "argument-rules-1.0"
EVIDENCE_MARK = ["数据显示","实验结果","观察到","测量","样本","统计","调查发现","例如","比如",
                 "data show","we observed","measured","for example","results show"]
CLAIM_MARK = ["因此","由此可见","表明","证明","说明","结论是","我们认为","主张",
              "therefore","thus","conclude","indicates","demonstrates"]
REASON_MARK = ["因为","由于","基于","根据","鉴于","because","since","based on","given that"]
HEDGE_MARK = ["可能","或许","也许","提示","倾向于","may","might","possibly","suggests"]
ABSOLUTE_MARK = ["显然","必然","毫无疑问","所有","完全","永远","任何","无一例外","必然导致",
                 "obviously","certainly","all ","always","never","undoubtedly"]
CAUSAL_MARK = ["导致","引起","造成","促进","抑制","causes","leads to","results in"]
STOP = set("的了是在和与及或而但这那一个我们他们研究结果表明因此因为由于可以进行通过对于以及".split())

def split_sentences(text):
    parts = re.split(r"(?<=[。！？.!?])\s*", text.strip())
    return [p.strip() for p in parts if p.strip()]

def content_tokens(s):
    zh = [ch for ch in s if "\u4e00" <= ch <= "\u9fff"]
    bigrams = {"".join(zh[i:i+2]) for i in range(len(zh)-1)}
    words = {w.lower() for w in re.findall(r"[A-Za-z]{3,}", s)}
    return (bigrams | words) - STOP

def classify(s):
    tags = []
    if any(m in s for m in EVIDENCE_MARK): tags.append("evidence")
    if any(m in s for m in CLAIM_MARK): tags.append("claim")
    if any(m in s for m in REASON_MARK): tags.append("reasoning")
    if any(m in s for m in HEDGE_MARK): tags.append("hedged")
    if any(m in s for m in ABSOLUTE_MARK): tags.append("absolute_wording")
    if any(m in s for m in CAUSAL_MARK): tags.append("causal_wording")
    if re.search(r"\d+(\.\d+)?\s*(%|％|倍|例|人|mg|mm|p\s*[<=>])", s): tags.append("quantitative")
    return tags or ["unclassified"]

def analyze(data):
    paras = data.get("paragraphs") or [data.get("text","")]
    sentences = []
    for pi, p in enumerate(paras):
        for s in split_sentences(p):
            sentences.append({"index":len(sentences),"paragraph":pi,"text":s,"tags":classify(s)})
    flags = []
    # 1) 无证据支撑的主张: 主张句所在段落及前一段均无 evidence/quantitative
    for s in sentences:
        if "claim" in s["tags"]:
            window = [x for x in sentences if x["paragraph"] in (s["paragraph"], s["paragraph"]-1)]
            if not any("evidence" in x["tags"] or "quantitative" in x["tags"] for x in window):
                flags.append({"type":"unsupported_claim","sentence":s["index"],
                              "detail":"主张句邻近段落无证据/定量标记,疑似跳跃,须人工核对是否有隐含引用"})
    # 2) 循环论证嫌疑: 证据句与主张句内容词高度重合且证据句无定量/外部来源标记
    claims = [s for s in sentences if "claim" in s["tags"]]
    evid = [s for s in sentences if "evidence" in s["tags"] or "reasoning" in s["tags"]]
    for c in claims:
        ct = content_tokens(c["text"])
        if len(ct) < 4: continue
        for e in evid:
            if e["index"] == c["index"]: continue
            et = content_tokens(e["text"])
            if not et: continue
            jacc = len(ct & et) / len(ct | et)
            if jacc >= 0.45 and "quantitative" not in e["tags"]:
                flags.append({"type":"possible_circular","claim_sentence":c["index"],
                              "evidence_sentence":e["index"],"token_jaccard":round(jacc,3),
                              "detail":"论据与主张措辞高度重合且无定量/外部证据,疑似以结论证结论"})
    # 3) 绝对化/因果跳跃
    for s in sentences:
        if "absolute_wording" in s["tags"] and "hedged" not in s["tags"]:
            flags.append({"type":"absolute_wording","sentence":s["index"],
                          "detail":"绝对化措辞:核对样本范围与反例,通常应限定适用条件"})
        if "causal_wording" in s["tags"] and "evidence" not in s["tags"]:
            flags.append({"type":"causal_without_evidence_marker","sentence":s["index"],
                          "detail":"因果措辞无同句证据标记:核对设计是否支持因果(随机化/时序/混杂控制)"})
    # 推理链: 按出现顺序的 evidence -> reasoning -> claim
    chain = [{"index":s["index"],"role":next((t for t in ("evidence","reasoning","claim") if t in s["tags"]),"other"),
              "text":s["text"][:80]} for s in sentences
             if any(t in s["tags"] for t in ("evidence","reasoning","claim"))]
    counts = Counter(t for s in sentences for t in s["tags"])
    return {"rules_version":RULES_VERSION,"sentence_count":len(sentences),
            "tag_counts":dict(counts),"sentences":sentences,"chain":chain,"flags":flags,
            "checklist":["每个claim是否能指到具体evidence句/表/图编号",
                         "相关性证据是否被写成因果结论","样本结论是否外推到总体而无限定",
                         "是否只报支持性证据(选择性报告)","限定词(可能/在本样本中)是否在结论处被删掉",
                         "反例与竞争解释是否被讨论"],
            "note":"标记词初筛不等于逻辑判定;每条flag须回读上下文确认或驳回并记录理由。"}

def self_test():
    data = {"paragraphs":[
        "实验数据显示,干预组评分提高 23%。因此该干预有效。",
        "显然,所有患者都必然从该疗法中获益。",
        "因为该疗法有效,所以我们认为该疗法有效。因此该疗法有效。"]}
    r = analyze(data)
    types = {f["type"] for f in r["flags"]}
    assert "absolute_wording" in types, types
    assert r["tag_counts"].get("evidence",0) >= 1 and r["tag_counts"].get("claim",0) >= 2
    assert "unsupported_claim" in types or "possible_circular" in types, types
    print("OK argument_extract self-test passed")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--input"); ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true"); a = ap.parse_args()
    if a.self_test: self_test(); sys.exit(0)
    if not a.input: ap.error("--input required (or --self-test)")
    with open(a.input, encoding="utf-8") as f: result = analyze(json.load(f))
    out = json.dumps(result, ensure_ascii=False, indent=2)
    if a.output:
        with open(a.output,"w",encoding="utf-8") as f: f.write(out+"\n")
    print(out)
