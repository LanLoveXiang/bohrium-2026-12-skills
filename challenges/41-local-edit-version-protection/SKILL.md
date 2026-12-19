---
name: local-edit-version-protection
description: 对图稿/文档做局部修改时用哈希清单、改前改后 diff 与未改区域逐字验证保护其余部分不被顺带改动，适用于改一处文字/参数而其余版本必须原样保留的任务。
---

# 局部修改与连续版本保护

## 触发 / 不触发边界

触发：用户要求只改图稿/文档的局部（一处标签、一个参数、一行文字、一个子图），其余部分必须原样；或连续多轮小改后担心"越改越偏"，要求核对哪些文件/区域被动过。改前留底、改后验收都触发。

不触发：全文重写/整体重排（无"未改区域"可保护）；新文件从零生成；需要版本合并冲突解决（那是版本控制系统的工作，本包只做单线改前改后核对）。相邻区分：风格统一会改多图多处，不属局部保护；本包不判断改动内容对错，只判断改动范围是否越界。

## 输入盘点

登记：被保护文件清单（路径）、本次允许修改的文件与区域（文件级 allowed、行级 allowed-ranges）、改动要求本身。开始改之前先确认改前版本就是用户认可的基线——基线错了，保护得再严也是保护错误版本。文件为二进制（位图、专有格式）时只能做文件级哈希核对，行级区域验证不适用，须在 uncertainties 声明粒度限制；可编辑文本（SVG/脚本/MD/CSV）可做行级验证。

## 执行步骤

1. 改前留底：`python3 scripts/version_guard.py manifest --root <dir> --out before.json`，清单含每文件 sha256、字节数、行数；基线文件另存副本，永不原地覆盖唯一版本。
2. 明确允许范围：allowed 文件列表与每文件 allowed-ranges（改前行号区间），写进交付说明再动手改。
3. 实施局部修改，只动允许区域；编辑工具若会顺带改行尾/编码/格式化全文件，先关掉该行为或改后用 region-check 暴露。
4. 改后清单：再跑 manifest 得 after.json，`compare --before before.json --after after.json --allowed <文件列表> --out compare.json`，越界变化判 violation。
5. 行级验证：对每个改过的文本文件跑 `region-check --before-file <基线副本> --after-file <改后> --allowed-ranges <区间>`，未改区域文本段须逐字按序完整出现。
6. 有 violation 时先定位成因（误改/工具格式化/行尾变化），恢复或经用户确认扩大允许范围后重验；不许改报告迁就结果。
7. 汇总 result.json，附 before/after 清单与 diff 摘要。

## 判断规则要点

详见 references/rules.md。核心：哈希不一致只证明"变了"，不证明"变错了"，处置靠允许范围界定；允许范围必须改前声明，改后追认等于无保护；行尾（CRLF/LF）与末尾换行变化会让整文件哈希变、区域验证大面积失败，先查这类无害但刺眼的变化并单独报告，不与内容误改混为一谈；连续多轮修改每轮以新基线重新留底，清单链式保存可追溯每一轮。

## 质量门

- [ ] 改前 manifest 已生成且基线副本另存
- [ ] allowed 文件/行区间改前已声明
- [ ] compare 结果 protected_ok，或 violation 逐条有处置与用户确认
- [ ] 改过的文本文件逐个 region-check 通过
- [ ] diff 摘要与改动要求逐项对应，无多余变更行
- [ ] 原始唯一版本未被覆盖

## 异常与不确定性

基线版本不确定（用户说不清哪版是准的）：status=partial，先请用户指认基线再改，不边改边猜。编辑工具强制格式化导致大面积行变化：报告变化规模与成因，请用户决定接受格式化还是换编辑方式，不静默接受。文件在改前清单生成后、修改前被外部程序动过：compare 会暴露，须重新确认基线。区域验证的文本段找不到但 diff 显示仅空白差异：单独归类为格式变化报告，不判内容误改，也不掩盖。

## 输出契约

输出：before.json、after.json、compare.json、region-check 报告（.json）、diff 摘要（.md）、result.json。result.json：case_id 原样回填（缺失 null）、result{allowed_files, changed_files, violations, protected_ok}、evidence[{claim, source, locator（文件路径/行号）, quote_or_value（哈希前后值或变更行）}]、status、uncertainties[]、artifacts[]、log[]（含规则版本 version-guard-1.0）。产物全为文本；图稿修改产出可编辑 SVG 文本，不伪造图片数据。

## 禁止事项

禁止无改前清单直接改；禁止覆盖唯一基线版本；禁止改后扩大 allowed 范围来消除 violation（须用户确认并记录）；禁止把哈希一致说成内容正确（只证明未变）；禁止自动恢复/回滚用户文件（报告后由用户决定）；禁止静默接受编辑工具的全文件格式化。
