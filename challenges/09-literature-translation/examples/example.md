# 文献翻译 — 示例

> 自造示例，非正式案例：以下材料与数据均为自造，仅演示流程与脚本用法，不代表平台案例或预制答案。

## 输入
见 `examples/input.json`（自造数据）：S1–S3 为故意带错的译文，S4 为按声明保留原文的参考文献条目（`status="retained_original"`，计入台账、不判未译）。

## 调用
```bash
python3 scripts/check_translation_fidelity.py examples/input.json --out fidelity_report.json
python3 scripts/check_translation_fidelity.py --self-test
python3 scripts/check_translation_fidelity.py --extract-terms source.txt --out term_candidates.json
```
平台运行时脚本在 Skill 安装目录下，先定位再跑：`SCRIPT=$(find /skills . -name check_translation_fidelity.py 2>/dev/null | head -1)`。

## 输出要点（实跑结果）
脚本报 7 error / 6 warning（禁用 variant 已升 error）：citation_missing（S1 丢 [12]）、term_variant_used（热处理）、term_drift（annealing 两译法）、formula_missing（S2 丢 $E_g$）、S3 的 number_missing（2020）、label_missing（Fig. 2a）、author_citation_missing（Smith）、acronym_missing（SEM）、negation_possibly_dropped、hedge_possibly_dropped、hedge_upgraded（suggest/may 被译成「证明」）、relation_possibly_dropped（although 丢失）、length_ratio_outlier；metrics 显示台账平衡（4 段 = 3 已译 + 1 保留原文）、invariant_preservation_rate=0.6364、term_consistency_rate=0.5。
处置：S1 改「退火」并补 [12]；S2 改「带隙 $E_g$」；S3 改「扫描电子显微镜（SEM）图像（图 2a）提示涂层可能不会开裂，尽管 Smith et al. (2020) 报告了相反结果。」复跑后 error=0、warning=0，两项比率均为 1.0。

## 处置原则
先按 SKILL.md 盘点与登记，再跑脚本；报告中的 error 逐条回原始材料修正后复跑，warning 哨兵逐条核对或书面解释，无法修正的写入 result.json 的 uncertainties/human_confirm 并下调 status，不改报告本身。译文全文须进入 result.json 主字段，只交计数等于未交译文。
