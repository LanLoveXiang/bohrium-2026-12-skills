# 学术PPT生成与编辑 提交说明

## 好任务
好任务：给出逐页标题要点或一份待改的幻灯文本，并说明主题、比例、页数或修改清单。难点是密度控制与编辑最小化：既要把过密页压到能讲，又不能擅自改动数值与主张。

## 好作品
好作品：自包含HTML幻灯（主题样式、页码、备注、键盘翻页、打印样式）加密度检查报告与编辑日志。脚本html_slides.py确定性渲染并逐页量字数，超限页自动报警，改动全程可追溯。

## 好效果
好效果：打开浏览器即可放映，逐页复制进PPT软件继续编辑；听众不再面对满屏小字，讲者有备注可依。相比一次性生成不可改的幻灯图，HTML源让后续每次改版都便宜且可核对。

## 本轮迭代记录（第七批，低分段修复）
首轮终分 58.67。复盘发现首版与题面实质错位：只交付 HTML 幻灯并明确拒绝生成 PPTX，与题面"可编辑演示文件+渲染预览+模板/起始 deck"的要求相悖；且假设逐页内容已给定、无页级证据映射文件、无版本记录。本轮真实改动：新增 scripts/build_deck.py（纯标准库 zip+xml 写 OpenXML，不依赖 python-pptx）——生成模式产出真实可编辑 PPTX（母版/版式/主题/备注）+ slides.html + evidence_map.md/csv + density_report.json + deck_manifest.json，--template 继承模板母版版式，--render 用 LibreOffice 渲染 PDF 并 pdftoppm 出逐页 PNG 预览（无 soffice 时如实记 render_status=unavailable）；编辑模式 --edit/--edits 只改点名页标题/要点/备注，未点名页与母版字节级保留并产出 edit_log.md。SKILL.md 新增平台执行协议（盘点→result.json 骨架→页级规划表证据锚定→脚本实跑→必交逐项验证→output_contract 自检→ls 确认），交付契约纠正为 PPTX+预览+证据映射；rules.md 补版式槽位、叙事角色、图表插入、异常处置表与复核入口。真实验证：build_deck.py --self-test 在本机通过（生成 3 页 PPTX、LibreOffice 渲染 PDF+3 张 PNG 预览、模板模式继承、slides 别名输入、编辑模式未改页字节一致均断言通过）；另以 examples/input.json 在 /tmp 实跑 --render，产出 presentation.pptx 可解包（3 页）及 PDF/PNG/证据映射/密度报告。未做正式案例运行，不声称分数变化。
