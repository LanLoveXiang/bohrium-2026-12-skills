# 示例（自造示例，非正式案例）

输入：`examples/input.json`，虚构 5 条批注：一条定义、一条带疑问评论、一条重复导出、一条无页码孤儿、一条方法。

调用：`python3 scripts/annotation_cards.py --input examples/input.json --output /tmp/cards.json --markdown /tmp/cards.md`

输出要点（自造数据）：重复两条合并为一卡且保留两条批注；疑问卡进待查清单不生成答案；无页码条目标 locator_missing 进孤儿队；卡片三栏分离，复习队列按 1/3/7/14/30 天排期且每日不超上限；条数对账闭合。

## 文件库示例（自造）
真实文件库先盘点：`python3 scripts/library_inventory.py --input-dir <材料目录> --out-dir out --query "信度 一致性"`，得到 inventory.json（哈希/权限/重复别名/版本组）、annotations_extracted.json、index.json、search_results.json（命中带行号定位）、operations_log.json；再把抽取批注整理为 annotations.json 跑 annotation_cards.py 出卡片。
