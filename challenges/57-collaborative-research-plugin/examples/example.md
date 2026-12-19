# 科研协作插件 示例

> 自造示例，非正式案例：以下输入与数据均为演示而虚构，不代表真实论文、实验或课题组。

## 输入
见 examples/input.json，核心内容如下：
```json
{
  "today": "2026-12-19",
  "members": [
    "成员甲",
    "成员乙",
    "成员丙"
  ],
  "tasks": [
    {
      "id": "T1",
      "title": "完成第三批样品制备",
      "assignee": "成员甲",
      "due": "2026-12-18",
      "status": "done",
      "priority": "high",
      "project": "催化课题"
    },
    {
      "id": "T2",
      "title": "活性测试数据整理",
      "assignee": "成员乙",
      "due": "2026-12-16",
      "status": "doing",
      "priority": "high",
      "project": "催化课题"
    },
    {
      "id": "T3",
      "title": "XRD送样",
      "assignee": "",
      "due": "2026-12-20",
      "status": "todo",
      "priority": "normal",
      "project": "催化课题"
    },
    {
      "id": "T4",
      "title": "改性剂订货跟进",
      "assignee": "成员丙",
      "due": "2026-12-25",
      "status": "blocked",
      "priority": "normal",
      "project": "后勤"
    }
  ],
  "papers": [
    {
      "title": "低温催化综述",
      "owner": "成员乙",
      "status": "reading"
    }
  ],
  "meeting": {
    "date": "2026-12-22",
    "attendees": [
      "成员甲",
      "成员乙",
      "成员丙"
    ]
  }
}
```

## 调用
```bash
python3 scripts/team_ledger.py examples/input.json
python3 scripts/team_ledger.py --self-test
```

## 输出要点
输入四条任务（含逾期、无主、阻塞各一）与文献分工，运行team_ledger.py生成台账汇总、逾期CSV与周会纪要模板，演示协作闭环。
- 输出为结构化 JSON 或 Markdown 文本，可直接进入 SKILL.md 定义的后续步骤。
- 自检命令应输出 OK 且退出码为 0。
