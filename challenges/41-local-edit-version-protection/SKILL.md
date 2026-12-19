---
name: local-edit-version-protection
description: 对图稿/文档做局部修改时用哈希清单、改前改后 diff 与未改区域逐字验证保护其余部分不被顺带改动，适用于改一处文字/参数而其余版本必须原样保留的任务。
---

# 局部修改与连续版本保护（真改图 + 版本链）

## 平台执行协议（硬性交付流程，先做这个，不许只给修改建议）

平台评分看 `/app/output` 实际落盘的**真实修改后图片**、修改前后对照、修改记录：指定部分是否改好（颜色/材质/形状/替换素材）、保护区域是否原样、前几轮已确认修改是否延续。只交哈希清单、diff 报告或修改计划等于未交付——哈希工具只是验收手段，不是交付物。失败按降级继续产出真实图片，不停工只汇报，不编造。

### 1. 输入盘点：逐轮认清底图/目标/保护范围（不要假设）
```bash
ls -R /input
cat /input/case.json
ls -la /skills/weekly-skill/scripts/
```
读 case.json 与 task.md：记 `case_id`（无则看 `id`，都没有填 null 并声明，禁止自造）、`output_contract` 全部字段与必交文件名、原图与各版本文件路径、**每一轮**的指定底图版本、目标对象/区域、具体修改（颜色/材质/形状/替换素材）、保护范围、随附替换素材路径。轮次与版本依赖以输入为准：某轮说基于 v1 就用 v1 文件，哪怕已有更新的 v2；输入没写清底图时在 uncertainties 声明并选最有据的一版说明理由，不默默拿最新版。每轮先登记台账行：round、base_version、base 文件、target（对象描述+位置/bbox）、change、protected（对象/区域清单）、prior_confirmed_edits（此前已确认修改逐条抄录，后续每轮都要继承）。

### 2. 先落盘 result.json 骨架 + 版本目录
```bash
mkdir -p /app/output/versions /app/work
cat > /app/output/result.json <<'JSON'
{"case_id": null, "status": "partial", "result": {}, "evidence": [],
 "uncertainties": ["skeleton: work in progress"], "artifacts": [],
 "log": ["skeleton written before figure editing"]}
JSON
ls -la /app/output
```
把 case_id 换成第 1 步读到的值，并按 output_contract 补齐其全部字段（先占位，status=partial）。原图与每个中间版本复制进 `/app/output/versions/`（v0 原图、v1、v2…逐轮留档），永不覆盖唯一基线。

### 3. 执行步骤：每轮实际改图（三路选一，逐轮重复，底图=该轮指定版本）
- **A 可编辑源（SVG）**：只改目标元素。写 `/app/work/spec_r<N>.json`（source_svg=该轮底图、output_svg=/app/output/versions/v<N>.svg、element_id、set_attributes/set_text、base_version、round、ledger_path=/app/output/version_ledger.json）后实跑：
```bash
python3 /skills/weekly-skill/scripts/local_edit.py svg-edit /app/work/spec_r1.json --report /app/output/edit_report_r1.json
```
脚本验证除目标元素行外其余行逐字节不变并写哈希版本链。需 PNG 时从改后 SVG 导出（输入包工具/rsvg-convert/cairosvg 依次试），导出失败如实记录不拿旧图冒充。
- **B 位图确定性局部编辑（目标可用 bbox+颜色/形状/替换素材界定时优先）**：量出目标 bbox（像素坐标）与保护区 bbox，写 spec（operation=recolor/fill/shape/paste，from_color/to_color/tolerance 或 replacement_image+fit，protected_bboxes，base_version/round/ledger_path）后实跑：
```bash
python3 /skills/weekly-skill/scripts/local_edit.py edit /app/work/spec_r1.json --report /app/output/edit_report_r1.json
```
脚本只动 bbox 内像素，框外与保护区逐像素验证不变、changed 像素计数、哈希链入 version_ledger.json。recolor 匹配 0 像素会报错——回查 bbox/颜色/容差，不许把未改副本当成稿。
- **C 生图/图像编辑模型（材质、复杂形状、素材融合等确定性手段做不了时）**：调用生图模型编辑**该轮指定底图**，提示词写死四件事：①只改所列目标（对象/位置/确切新颜色材质形状或替换素材）；②保护清单逐条列明保持原样（非目标对象、背景、文字、数据、箭头关系）；③此前已确认修改逐条列明必须保留；④不新增不删除元素、不捏造原图不存在的实验细节。生成后立刻进第 4 步验收；目标没改好/保护区被改/旧修改丢失，带具体错误清单重试一次，仍不合格转 B 路做可确定部分或如实 partial，不交错图。模型不可用时转 B/A 路并记录。

文本/脚本类附属文件（图注、数据表）若也在保护范围，用版本守卫验收：
```bash
python3 /skills/weekly-skill/scripts/version_guard.py manifest --root /app/work/protected --out /app/work/before.json
python3 /skills/weekly-skill/scripts/version_guard.py compare --before /app/work/before.json --after /app/work/after.json --allowed <允许改的文件> --out /app/output/compare.json
```

### 4. 每轮验收（评分四维逐项过，不过不进下一轮）
```bash
python3 /skills/weekly-skill/scripts/local_edit.py compare <底图> <本轮成稿> --allowed-bbox x0,y0,x1,y1 --report /app/output/compare_r1.json
python3 /skills/weekly-skill/scripts/local_edit.py contact-sheet <原图或上一确认版> <最终版> /app/output/before_after.png
```
①指定部分改好：目标颜色/材质/形状/素材与要求逐项核对（目视+像素抽查，如目标区主色）；②保护区原样：compare 的 outside_diff_pixels=0（B 路）/其余行字节不变（A 路）/逐元素目视对照（C 路，另跑 compare 用目标并集框量化框外差异）；③已确认修改延续：逐条核对 prior_confirmed_edits 在本轮成稿仍在（抽查像素/元素），version_ledger.json 哈希链 base_matches_previous_output 与指定底图关系说清（指定底图不是上一版时如实记分支，不假装线性）；④融合与文件：边缘无明显贴片感、尺寸与原图一致（差异声明）、成稿可打开。任一项不过回到第 3 步修该轮，不带错进下一轮、不改报告迁就结果、不事后扩大 allowed 范围掩盖越界（确需扩大须记录理由并重验）。

### 5. 修改记录 + 必交文件验证 + 自检结束
写 `/app/output/change_record.md`（或契约指定名）：逐轮 round/base_version/target/change/protected/验收结论/成稿文件，附 version_ledger.json 哈希链摘要。最终版图稿按 output_contract 文件名落 /app/output（契约未指定时 `figure.png`，可编辑源另交 `figure.svg` 且内容一致），对照图 `before_after.png`。
```bash
ls -la /app/output /app/output/versions
python3 -m json.tool /app/output/result.json > /dev/null && echo result.json valid
python3 -m json.tool /app/output/version_ledger.json > /dev/null && echo ledger valid
python3 -c "from PIL import Image; im=Image.open('/app/output/figure.png'); print(im.size, im.mode)"
```
逐一验证必交文件存在非空：真实修改后图片（不是原图复制，除非确证无修改并说明）、前后对照、修改记录、版本台账、result.json。缺图回第 3 步补产；缺对照跑 contact-sheet；缺记录按台账补写。补全 result.json：case_id、output_contract 全部字段、status、result{rounds:[{round,base_version,target,change,protected_ok,outside_diff_pixels,output_file}],final_version,prior_edits_preserved}、evidence（逐轮 claim/source=底图文件/locator=目标 bbox 或元素 id/quote_or_value=改前改后哈希与差异像素数，含脚本实际命令输出与最终 ls 清单）、uncertainties、artifacts（实际文件清单含 versions/）、log（含实际命令与规则版本 local-edit-2.0/version-guard-1.0）。最后 `ls -la /app/output` 确认 artifacts 与清单一致才结束。Pillow/生图模型不可用等失败如实写进 uncertainties 与 log，status=partial，不编造像素验证结论。

## 触发 / 不触发边界
触发：只改图中指定对象/区域的颜色、材质、形状或替换素材，其余保护；连续多轮修改须选对底图并继承已确认修改。成组文字/双语排版归 G04，不在本包。
不触发：全文重绘/整体重排（无保护区）；从零生成新图；版本合并冲突解决。不得凭空捏造或恢复原图不存在的真实实验细节。

## 判断规则要点
详见 `references/rules.md`。核心：底图版本与保护范围改前声明；只动指定元素、其余逐像素/逐元素不变并量化证明；每版留档+哈希链可回溯；已确认修改是后续每轮的硬约束；格式变化（行尾/属性重排）与内容误改分开报告；哈希一致只证明未变、不证明内容正确。

## 质量门
- [ ] 每轮底图=输入指定版本，台账与 versions/ 留档齐全
- [ ] 每轮目标改动落实，保护区 outside_diff=0 或逐元素对照有据
- [ ] prior_confirmed_edits 逐条在最终版核对仍在
- [ ] before_after 对照图 + change_record + version_ledger 落盘
- [ ] 原图未覆盖，最终图非原图复制冒充
- [ ] 必交文件逐一验证，result.json 含 output_contract 全部字段

## 异常与不确定性
底图版本说不清：声明假设与依据，status 不高于 partial。生图模型反复改坏保护区：转确定性路或 partial 并附失败清单。目标定位不准（bbox 含保护对象）：先缩小/分片编辑并逐片验收。替换素材尺寸/比例不合：cover/contain 选择写明，不拉伸变形冒充融合。工具强制全文件格式化：报告规模与成因，不静默接受。

## 输出契约
平台必交（/app/output，契约优先）：真实修改后图片、前后对照图、修改记录、result.json；本包默认另交 versions/ 逐版留档、version_ledger.json、edit_report_r<N>.json、compare_r<N>.json。提交包只收文本，但运行时生成的图片是二进制产物不受此限；不得以清单/建议代替图稿，不得伪造图片数据。

## 禁止事项
禁止无底图确认直接改、拿最新版冒充指定底图；禁止覆盖唯一基线；禁止改后扩大 allowed 掩盖越界；禁止把哈希一致说成内容正确；禁止自动回滚用户文件；禁止捏造原图不存在的实验细节；禁止只交保护报告不交改后图。
