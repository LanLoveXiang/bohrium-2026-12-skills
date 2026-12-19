# Bohrium AI Product Challenge 2026-12 — 57 题 Skill 包

- 入口：https://play.bohrium.com/competition/bohr-product?edition=2026-12
- 主题：学术效率；截止 2027-01-01 00:00（北京时间）；官方达标线最高有效分 ≥70，用户目标 ≥80；每题 5 次提交。
- 状态：57 包本地制作完成并通过校验（`validate.py --run-scripts`：57 包、0 错误、0 警告；346 个文本文件、57 个可运行脚本、总约 2.0MB）。未提交、未登录、未建 GitHub 仓库。

## 结构
- `manifest.json` / `manifest.csv`：57 题清单（赛道/题目/challenge_id/目录/状态/优先级/公开最佳分/GitHub 待办/备注）
- `shared/QUALITY_STANDARD.md`：共享质量标准
- `shared/OUTPUT_CONTRACT.md`：通用输出契约（登录下载任务包后逐题复核）
- `shared/validate.py`：校验器，`python3 shared/validate.py --run-scripts`
- `challenges/<NN-slug>/`：每题一包（SKILL.md / SUBMISSION.md / references/rules.md / scripts/ / examples/）

## 提交前待办（统一处理）
1. 登录后用 Playground CLI 下载每题任务包，复核输出契约与 challenge_id，更新 manifest。
2. 建公开 GitHub 仓库放 57 包，逐包写 GITHUB_URL.txt（+5 分），无痕窗口验证可打开。
3. 按优先级先交高分可达题（21/38/04/02/03/22），看反馈再迭代其余；每题 5 次机会，接收即计数。
4. 评分排队可能较久，勿卡截止日。
