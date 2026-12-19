# 示例：文献元数据标准化

> 自造示例，非正式案例。记录与 DOI 均为虚构，仅演示流程。

## 输入

`input.json` 共 4 条：前两条实为同一文献（DOI 前缀/大小写不同、期刊一缩写一全称）；第 3 条含顺序歧义的拼音名、未映射期刊缩写、年份后缀与非法 DOI；第 4 条作者截断、年份越界、无 DOI。

## 调用

```bash
python3 scripts/metadata_standardize.py examples/input.json -o cleaned.json --csv comparison.csv
```

## 输出要点

- 第 0、1 条 DOI 均规范化为 `10.1000/xyz123` 并组成强重复组，但两条都保留、未删除。
- `SMITH, John A.` → `Smith, J. A.`；`Zhang Wei` 标 `author_ambiguous` 不调序；`李雷` 原样保留。
- `J. Biol. Chem.` 展开为全称；`J. Phys.` 不在映射表，标 `journal_unmapped` 原样保留不猜。
- `2024a` 抽出 2024 并标 `year_suffix`；2099 标 `year_out_of_range`；`10.12/bad` 标 `doi_invalid`。
- comparison.csv 逐字段对照原始/标准化值，原始值列未被覆盖；summary 注明格式合规不等于 DOI 真实存在。

## 数据值清洗示例（本题主体）

`data_input.json` 4 行：r1/r2 同身份（25 °C = 298.15 K）判 duplicate_extraction；r3 缺失保持空缺；r4 小数逗号 1,5 mg/L 换算为 0.0015 g/L 并给公式。

```bash
python3 scripts/metadata_standardize.py examples/data_input.json -o cleaned.json --csv comparison.csv
python3 scripts/metadata_standardize.py --self-test
```
