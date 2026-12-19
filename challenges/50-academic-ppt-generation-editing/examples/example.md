# 学术PPT生成与编辑 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "theme": "light",
  "aspect": "16:9",
  "footer": "示例课题组组会",
  "slides": [
    {
      "title": "低温活性不足是主要瓶颈",
      "bullets": [
        "现有催化剂80摄氏度转化率仅41%",
        "工业窗口要求低于100摄氏度"
      ],
      "notes": "先讲瓶颈，再引出改性策略。"
    },
    {
      "title": "表面改性使转化率提高到64%",
      "bullets": [
        "改性后64%对对照41%（n=3）",
        "200小时衰减小于5%"
      ],
      "notes": "强调重复次数与稳定性，预判问题：水热稳定性未验证。",
      "figure_caption": "图2 转化率随温度曲线，来源：示例论文图2"
    },
    {
      "title": "结论与下一步",
      "bullets": [
        "改性策略有效且稳定",
        "下一步验证水热稳定性"
      ],
      "notes": "收尾留问答时间。"
    }
  ]
}
```

## 调用
```bash
python3 scripts/html_slides.py examples/input.json
python3 scripts/html_slides.py --self-test
```

## 输出要点
输入三页标题要点与备注，运行html_slides.py先做密度检查（逐页字数与超限标记），再生成自包含HTML幻灯：light主题、页码、备注区、键盘翻页。示例演示生成路径与检查报告格式。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。

## 真实 PPTX 生成（本轮新增）
同一 input.json（slides 别名格式）可直接生成可编辑 PPTX + 预览：
```bash
python3 scripts/build_deck.py examples/input.json --outdir /app/output --render
python3 scripts/build_deck.py --edit starting.pptx --edits edits.json --outdir /app/output --render
python3 scripts/build_deck.py --self-test
```
产出 presentation.pptx、presentation.pdf、preview/page-*.png、slides.html、evidence_map.md/csv、density_report.json、deck_manifest.json（编辑模式另有 edit_log.md）。示例数据为虚构，仅演示接口。
