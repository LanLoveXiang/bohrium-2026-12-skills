#!/usr/bin/env python3
"""任务边界分类器：按指令特征判定任务类型 + 锁定文本哈希保护检查。标准库 only。
用法: python3 task_boundary_classifier.py --input input.json
      python3 task_boundary_classifier.py --instruction "请把这段忠实翻译成英文"
      python3 task_boundary_classifier.py --self-test
输入: {"instruction":"...","locked_segments":["原文片段",...],"candidate_text":"产出文本",
       "previous_task":"revise|translate_faithful|excerpt|explain|switch_version|null"}
任务类型: revise 修稿 / translate_faithful 忠实翻译 / excerpt 摘录 /
          explain 解释 / switch_version 版本切换 / unclear 用途不明先澄清。
核心规则: 修稿规则只适用于 revise；翻译/摘录/解释不得套用去防御性改写；
          锁定文本在任何任务下逐字不变，哈希核验。"""
import argparse, hashlib, json, re

SIGNALS = {
    "revise": ["改写", "润色", "修稿", "修改这段", "去掉", "删除冗余", "去防御", "优化表达",
               "revise", "rewrite", "polish", "edit this", "remove the"],
    "translate_faithful": ["翻译", "译成", "译为", "translate", "translation"],
    "excerpt": ["摘录", "摘抄", "原文引用", "照抄", "逐字", "quote verbatim", "excerpt", "copy exactly"],
    "explain": ["解释", "说明这段", "什么意思", "讲解", "分析这段", "explain", "what does this mean", "summarize for me"],
    "switch_version": ["切换到", "换回", "上一版", "原版", "恢复到", "switch back", "previous version", "revert"],
}
FAITHFULNESS = ["忠实", "不要改动", "保持原意", "逐字", "faithful", "verbatim", "do not change"]
RULE_SCOPE = {
    "revise": {"apply_defensive_removal": True, "may_alter_text": True,
               "note": "可按去防御性规则改写，但锁定片段与必要限定不动"},
    "translate_faithful": {"apply_defensive_removal": False, "may_alter_text": False,
                           "note": "忠实翻译：防御性表达也须译出，不得借翻译之名删改"},
    "excerpt": {"apply_defensive_removal": False, "may_alter_text": False,
                "note": "摘录逐字复制，含标点；截断须用省略标记并注明"},
    "explain": {"apply_defensive_removal": False, "may_alter_text": False,
                "note": "解释与原文分离呈现；引用原文时逐字，不把解释写回原文"},
    "switch_version": {"apply_defensive_removal": False, "may_alter_text": False,
                       "note": "只切换版本指针，不对目标版本做任何顺手修改"},
    "unclear": {"apply_defensive_removal": False, "may_alter_text": False,
                "note": "用途不明：先澄清任务类型与授权范围，不得默认按修稿处理"},
}


def classify(instruction):
    text = instruction.lower()
    scores = {}
    hits = {}
    for task, keys in SIGNALS.items():
        found = [k for k in keys if k.lower() in text]
        scores[task] = len(found)
        hits[task] = found
    best = max(scores.values()) if scores else 0
    winners = [t for t, s in scores.items() if s == best and s > 0]
    faithful = [k for k in FAITHFULNESS if k.lower() in text]
    present = [t for t, s in scores.items() if s > 0]
    if best == 0:
        task, confidence = "unclear", "none"
    elif len(present) > 1:
        # 跨任务信号并存：如“翻译并润色”——主任务与授权范围不明，需澄清后分步执行
        task, confidence = "unclear", "conflicting_signals"
    else:
        task, confidence = winners[0], "clear" if best >= 1 else "weak"
    if task == "revise" and faithful:
        task, confidence = "unclear", "conflicting_signals"
    return task, confidence, hits, faithful


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def check(data):
    instruction = data.get("instruction", "")
    task, confidence, hits, faithful = classify(instruction)
    prev = data.get("previous_task")
    transition = None
    if prev and prev != task and task != "unclear":
        transition = {"from": prev, "to": task,
                      "warning": "任务类型已切换：上一任务的规则与授权不自动延续，须按新任务边界重新确认"}
    locked = data.get("locked_segments", []) or []
    candidate = data.get("candidate_text")
    locked_rows = []
    for seg in locked:
        row = {"segment_preview": seg[:40], "sha256_16": sha(seg), "chars": len(seg)}
        if candidate is not None:
            row["present_verbatim_in_candidate"] = seg in candidate
            if seg not in candidate:
                row["violation"] = "锁定文本未在产出中逐字出现：被改写、翻译或删除"
        locked_rows.append(row)
    violations = [r for r in locked_rows if r.get("violation")]
    clarify = []
    if task == "unclear":
        clarify = ["请确认本轮任务类型：修稿 / 忠实翻译 / 摘录 / 解释 / 版本切换？",
                   "哪些文本是锁定不可改的？改动授权范围到哪里？"]
    return {"instruction": instruction, "task_type": task, "confidence": confidence,
            "signals": {k: v for k, v in hits.items() if v}, "faithfulness_markers": faithful,
            "rule_scope": RULE_SCOPE[task], "transition": transition,
            "locked_segments": locked_rows, "locked_violations": violations,
            "clarification_questions": clarify,
            "proceed": task != "unclear" and not violations}


def self_test():
    assert check({"instruction": "请把这段忠实翻译成英文，不要改动语气"})["task_type"] == "translate_faithful"
    assert check({"instruction": "帮我去掉这段里冗余的防御性表达，润色一下"})["task_type"] == "revise"
    assert check({"instruction": "解释一下这段什么意思"})["task_type"] == "explain"
    assert check({"instruction": "摘录原文第三句，逐字照抄"})["task_type"] == "excerpt"
    assert check({"instruction": "换回上一版"})["task_type"] == "switch_version"
    assert check({"instruction": "处理一下这段文字"})["task_type"] == "unclear"
    conflict = check({"instruction": "把这段翻译并润色改写"})
    assert conflict["task_type"] == "unclear" and conflict["clarification_questions"], conflict
    locked = check({"instruction": "润色全文", "locked_segments": ["本研究经伦理委员会批准（批号2024-01）。"],
                    "candidate_text": "润色后的全文，伦理部分已简化。"})
    assert locked["locked_violations"] and not locked["proceed"], locked
    ok = check({"instruction": "润色全文", "locked_segments": ["批号2024-01"],
                "candidate_text": "新文本含批号2024-01不变。"})
    assert ok["proceed"], ok
    trans = check({"instruction": "现在解释一下这段", "previous_task": "revise"})
    assert trans["transition"] and trans["task_type"] == "explain", trans
    print("OK task_boundary_classifier self-test passed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input"); ap.add_argument("--instruction")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return
    if a.input:
        with open(a.input, encoding="utf-8") as f:
            data = json.load(f)
    elif a.instruction:
        data = {"instruction": a.instruction}
    else:
        ap.error("需要 --input / --instruction / --self-test")
    print(json.dumps(check(data), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
