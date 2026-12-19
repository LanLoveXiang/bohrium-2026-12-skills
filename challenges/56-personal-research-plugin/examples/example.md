# 个人科研插件 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "today": "2026-12-19",
  "topics": [
    {
      "name": "催化",
      "keywords": [
        "催化",
        "catalyst",
        "转化率"
      ]
    },
    {
      "name": "表征",
      "keywords": [
        "XRD",
        "电镜",
        "光谱"
      ]
    }
  ],
  "inbox": [
    {
      "title": "表面改性催化剂的低温活性",
      "authors": "示例作者",
      "year": 2026,
      "keywords": [
        "催化",
        "转化率"
      ],
      "source": "组会推荐"
    },
    {
      "title": "XRD原位表征进展",
      "authors": "示例作者二",
      "year": 2025,
      "keywords": [
        "XRD",
        "表征"
      ],
      "source": "数据库推送"
    },
    {
      "title": "表面改性催化剂的低温活性",
      "authors": "示例作者",
      "year": 2026,
      "keywords": [
        "催化"
      ],
      "source": "重复收藏"
    },
    {
      "title": "无关的园艺笔记",
      "authors": "示例",
      "year": 2024,
      "keywords": [
        "园艺"
      ],
      "source": "误收藏"
    }
  ],
  "done": [
    "完成改性样品第三批制备",
    "提交月度进展表"
  ],
  "read": [
    {
      "title": "低温催化综述",
      "takeaway": "酸性位点密度是关键描述符"
    }
  ],
  "blockers": [
    "改性剂订货未到"
  ]
}
```

## 调用
```bash
python3 scripts/research_inbox.py examples/input.json
python3 scripts/research_inbox.py --self-test
```

## 输出要点
输入四条收件箱（含一条重复、一条未分类）、两个主题与本周记录，运行research_inbox.py一条命令生成分类JSON、阅读队列与周报Markdown，演示插件完整闭环。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。
