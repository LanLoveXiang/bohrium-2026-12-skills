# 论文转学术PPT 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "paper_title": "示例论文：低温处理对催化剂活性的影响",
  "talk_minutes": 12,
  "audience": "同行组会",
  "sections": [
    {
      "heading": "引言",
      "text": "现有催化剂在低温下活性不足，限制工业应用。本工作提出表面改性策略。",
      "figures": []
    },
    {
      "heading": "方法",
      "text": "采用浸渍法制备样品，反应温度80至200摄氏度，每组重复3次。",
      "figures": [
        "图1 制备流程"
      ]
    },
    {
      "heading": "结果",
      "text": "改性后转化率由41%提高到64%（n=3），200小时稳定性测试衰减小于5%。",
      "figures": [
        "图2 转化率曲线",
        "表1 动力学参数"
      ]
    },
    {
      "heading": "讨论",
      "text": "活性提升可能源于表面酸性位点增加，但高温水热稳定性尚未验证。",
      "figures": []
    },
    {
      "heading": "结论",
      "text": "表面改性显著提高低温活性，后续需验证水热稳定性。",
      "figures": []
    }
  ]
}
```

## 调用
```bash
python3 scripts/outline_builder.py examples/input.json
python3 scripts/outline_builder.py --self-test
```

## 输出要点
输入一份五章节的示例论文结构与12分钟组会约束，运行outline_builder.py得到逐页大纲：每页含主张句草稿、证据图号、来源章节与分钟数，并报告总时长偏差与无证据页。人工再把标题改写成结论句、核对数值后生成HTML幻灯文本。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。

## 生成真实 PPTX（定稿 pages.json 后）

```bash
python3 scripts/build_deck.py pages.json --outdir /app/output --render
# 有给定模板/起始 deck 时继承其母版版式：
python3 scripts/build_deck.py pages.json --outdir /app/output --template /input/template.pptx --render
python3 scripts/build_deck.py --self-test
```

产物：presentation.pptx（含备注）、presentation.pdf 与 preview/page-*.png 预览、slides.html、evidence_map.md/csv、deck_manifest.json（页数/标题抽取/渲染状态验证）。

## pages.json 字段（定稿生成前逐页填齐）

每页：`title_claim`（结论句≤30字）/`bullets`（≤6条、每条≤40字）/`evidence`（图/表/段落）/`figure_ref`/`source_locator`（章节段落或页码）/`quote_or_value`（原文数值片段逐字，页面每个数值须能在其中找到）/`notes`（过渡/强调/预判问题，不复述要点）/`minutes`/`backup`（备份页标 true，不占固定页数）。生成后看 deck_manifest.json 的 warnings 逐项清零再交付。
