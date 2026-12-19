# 提交说明：局部修改与连续版本保护

## 好任务

任务是"只改局部、其余原样"的可验证执行：改前哈希清单留底、允许范围前置声明、改后文件级 compare 与行级 region-check 双重验收。边界明确：不判断改动内容对错，只判断范围是否越界；二进制文件粒度限制明说。

## 好作品

脚本 version_guard.py 三个子命令构成完整链：manifest 生成 sha256 清单，compare 判允许范围外变化为 violation，region-check 验证未改区域文本段逐字按序完整出现并给出 diff 与变更行号。格式变化（行尾/属性重排）与内容误改分开报告，处置流程禁止改报告迁就结果、禁止自动回滚。

## 好效果

"只改了这一处"从口头保证变成可核查证据：连续多轮小改后仍能逐轮追溯哪轮动了什么。图稿返修、审稿意见逐条修改时不再担心顺带改坏已定稿部分，violation 在交付前被拦截而非出版后发现。

本轮迭代（第七批）：对照 G03 题面纠正重大错位——旧版只做文本哈希保护、明说产物全为文本，不生成/修改图稿；新版 SKILL.md 开头加平台执行协议（逐轮认底图/目标/保护范围、result.json 骨架+versions/ 留档、三路真改图：SVG 元素编辑/位图确定性局部编辑/生图模型锁保护清单与已确认修改、四维验收、前后对照+修改记录+必交验证），新增 scripts/local_edit.py（recolor/fill/shape/paste 只动 bbox 内像素、框外与保护区逐像素验证、compare 量化框外差异、contact-sheet 对照图、svg-edit 其余行字节不变、哈希版本链台账；Pillow 可选，缺失时如实报错不造图），rules.md 增 G03 专属规则与路线选择表。真实验证：local_edit.py --self-test 通过（SVG 改元素、两轮位图改色+形状、第二轮保留第一轮红色、哈希链 base 匹配、对照图生成），version_guard.py --self-test 通过；另在 /tmp 自造合成图实跑 edit/compare/contact-sheet CLI，框内差异 441 像素、框外 0、protected_ok=true。未做平台正式案例运行，不声称分数。
