#!/usr/bin/env python3
"""从 geo-transliterate-comparison.xlsx 提取评测基准数据。

产出：
  gold/gold.tsv      —— 人工标准（含基线译文与分析，供 Analyst 使用）
  sandbox/input.md   —— Translator 唯一输入（四列，不含任何答案）

gold.tsv 列：
  id  原文  要素  人工译文  基线译文  基线备注  标签  分析

「标签」初始为 UNLABELED，需人工/Analyst 补为 HARD / SOFT / NOISE：
  HARD  —— 硬错：违反译音表、通名漏译误译、切音错误、格式违规
  SOFT  —— 路径分歧：音译 vs 意译等两可判断，不计入主指标
  NOISE —— 人工答案本身存疑，排除出所有指标
"""
from __future__ import annotations

import csv
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
XLSX = ROOT.parent / "地名翻译" / "geo-transliterate-comparison.xlsx"


def read_sheet(path: Path) -> list[list[str]]:
    """读取 inlineStr 格式的单表 xlsx，按列位置补齐空单元格。"""
    with zipfile.ZipFile(path) as z:
        xml = z.read("xl/worksheets/sheet1.xml").decode("utf-8")
    rows = []
    for row_xml in re.findall(r"<row[^>]*>.*?</row>", xml, re.S):
        cells = {}
        for cell_xml in re.findall(r'<c r="([A-Z]+)\d+"[^>]*>(.*?)</c>', row_xml, re.S):
            ref, body = cell_xml
            texts = re.findall(r"<t[^>]*>(.*?)</t>", body, re.S)
            cells[ref] = unescape("".join(texts)).strip()
        if not cells:
            continue
        width = max(col_index(c) for c in cells) + 1
        rows.append([cells.get(col_name(i), "") for i in range(width)])
    return rows


def unescape(s: str) -> str:
    return (
        s.replace("&lt;", "<").replace("&gt;", ">")
        .replace("&quot;", '"').replace("&apos;", "'")
        .replace("&amp;", "&")
    )


def col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def col_name(idx: int) -> str:
    name = ""
    idx += 1
    while idx:
        idx, rem = divmod(idx - 1, 26)
        name = chr(65 + rem) + name
    return name


def main() -> int:
    if not XLSX.exists():
        print(f"找不到源文件：{XLSX}", file=sys.stderr)
        return 1

    rows = read_sheet(XLSX)
    header, body = rows[0], rows[1:]
    print(f"表头：{header}")

    def cell(row, i):
        return row[i] if i < len(row) else ""

    gold_path = ROOT / "gold" / "gold.tsv"
    input_path = ROOT / "sandbox" / "input.md"

    seen: dict[str, int] = {}
    records = []
    for n, row in enumerate(body, start=1):
        src = cell(row, 0)
        if not src:
            continue
        key = f"{src}\t{cell(row, 1)}"
        seen[key] = seen.get(key, 0) + 1
        records.append(
            {
                "id": f"G{n:03d}",
                "原文": src,
                "要素": cell(row, 1),
                "人工译文": cell(row, 4),
                "基线译文": cell(row, 2),
                "基线备注": cell(row, 3),
                "标签": "UNLABELED",
                "分析": cell(row, 5).replace("\n", " "),
            }
        )

    dupes = {k: v for k, v in seen.items() if v > 1}
    if dupes:
        print(f"警告：{len(dupes)} 组「原文+要素」重复，打分需按 id 对齐而非按原文对齐：")
        for k in list(dupes)[:5]:
            print("  ", k.replace("\t", " / "))

    with gold_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(records[0]), delimiter="\t", quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        w.writerows(records)

    # Translator 输入：四列，POINT_X / POINT_Y 源表未提供，留空占位
    lines = [
        "| 原文 | 要素 | POINT_X | POINT_Y |",
        "|:---|:---|:---|:---|",
    ]
    lines += [f"| {r['原文']} | {r['要素']} |  |  |" for r in records]
    input_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    missing_gold = sum(1 for r in records if not r["人工译文"])
    print(f"\n已写入 {gold_path.relative_to(ROOT)}：{len(records)} 条"
          f"（缺人工译文 {missing_gold} 条）")
    print(f"已写入 {input_path.relative_to(ROOT)}：{len(records)} 行")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
