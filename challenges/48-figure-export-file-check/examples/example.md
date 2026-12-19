# 示例（自造示例，非正式案例）

自造示例：印刷目标（单栏 85 mm、双栏 175 mm、照片 300 dpi、线条图 600 dpi、最小字号 7 pt）下检查 3 张虚构图，输入见 input.json。

调用：
`python3 scripts/figure_export_check.py --input examples/input.json --out-dir output`

实测输出要点（脚本实际运行结果）：
- Fig1_workflow.svg（线条图、170×105 mm、CMYK、字体已嵌、最小 8 pt）：PASS，双栏宽内。
- Fig2_micrograph.tiff（照片、85×85 mm、300 dpi、CMYK、最小 7.5 pt）：PASS，像素尺寸换算为 1004×1004 px。
- Fig3 final version.png：FAIL，四项不合格——文件名含空格与版本词、宽 190 mm 超双栏 175 mm、线条图仅 200 dpi（需 600）、最小字号 6 pt（需 7 pt）；另有线条图用位图、印刷目标却用 RGB 两条 warn。
- 汇总 pass 2、warn 0、fail 1；修复路径：改名为 Fig3_*.svg 或 600 dpi TIFF、宽改到 175 mm 内、字号提到 7 pt 以上、转 CMYK 后重跑。
