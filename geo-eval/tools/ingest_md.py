#!/usr/bin/env python3
"""从 Markdown 测试数据 + 人工标准构建 gold.tsv 与沙箱输入。

用法：
    python3 tools/ingest_md.py <测试数据.md> <人工Output.md>

测试数据.md   —— 表头「原文 | 要素」（可含 POINT_X / POINT_Y）
人工Output.md —— 表头「原文 | 要素 | 人工译文」

产出：
    gold/gold.tsv      —— 按行序对齐两份文件，逐条建立 id
    sandbox/input.md   —— 测试数据原样拷贝，Translator 的唯一输入

若 gold/ 下已有旧 gold.tsv，会先备份为 gold.tsv.bak-<时间戳>，
并尝试把旧的「基线译文」「分析」「标签」按「原文+要素」带过来 ——
旧的差异分析对标注很有用，但**人工译文一律以新文件为准**（人工标准会修订）。
"""
from __future__ import annotations

import csv
import shutil
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "gold" / "gold.tsv"
SANDBOX_INPUT = ROOT / "sandbox" / "input.md"
FIELDS = ["id", "原文", "要素", "人工译文", "基线译文", "基线备注", "标签", "分析"]


def parse_table(path: Path) -> list[list[str]]:
    """抽取 Markdown 表格的数据行（跳过表头与分隔行）。"""
    rows = []
    header_seen = False
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(set(c) <= set("-: ") for c in cells if c):
            continue
        if not header_seen and cells and cells[0] in ("原文", "Source"):
            header_seen = True
            continue
        rows.append(cells)
    return rows


def load_old_gold() -> dict[str, dict]:
    if not GOLD.exists():
        return {}
    with GOLD.open(encoding="utf-8") as f:
        return {f"{r['原文']}\t{r['要素']}": r for r in csv.DictReader(f, delimiter="\t")}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 1
    test_path, gold_path = Path(sys.argv[1]), Path(sys.argv[2])
    for p in (test_path, gold_path):
        if not p.exists():
            print(f"找不到文件：{p}", file=sys.stderr)
            return 1

    test_rows = parse_table(test_path)
    gold_rows = parse_table(gold_path)

    if len(test_rows) != len(gold_rows):
        print(f"⚠️ 行数不一致：测试数据 {len(test_rows)} 行，人工标准 {len(gold_rows)} 行。"
              f"将按「原文+要素」对齐而非行序。")
        by_key = {f"{r[0]}\t{r[1]}": r for r in gold_rows if len(r) >= 3}
        pairs = [(t, by_key.get(f"{t[0]}\t{t[1]}")) for t in test_rows]
    else:
        pairs = list(zip(test_rows, gold_rows))
        mismatch = [i for i, (t, g) in enumerate(pairs, 1) if t[0] != g[0]]
        if mismatch:
            print(f"⚠️ {len(mismatch)} 行的原文在两份文件中不一致，"
                  f"首个在第 {mismatch[0]} 行：{pairs[mismatch[0]-1][0][0]!r} "
                  f"vs {pairs[mismatch[0]-1][1][0]!r}")

    old = load_old_gold()
    carried, changed = 0, []
    records = []
    for n, (t, g) in enumerate(pairs, start=1):
        src, elem = t[0], (t[1] if len(t) > 1 else "")
        manual = g[2] if g and len(g) > 2 else ""
        prev = old.get(f"{src}\t{elem}")
        if prev:
            carried += 1
            if prev["人工译文"] and prev["人工译文"] != manual:
                changed.append((src, prev["人工译文"], manual))
        records.append(
            {
                "id": f"G{n:03d}",
                "原文": src,
                "要素": elem,
                "人工译文": manual,
                "基线译文": prev["基线译文"] if prev else "",
                "基线备注": prev["基线备注"] if prev else "",
                # 人工译文变了的条目，旧标签失效，退回待标注
                "标签": (prev["标签"] if prev and not (prev["人工译文"] != manual)
                         else "UNLABELED") if prev else "UNLABELED",
                "分析": prev["分析"] if prev else "",
            }
        )

    if GOLD.exists():
        bak = GOLD.with_suffix(f".tsv.bak-{datetime.now():%Y%m%d-%H%M%S}")
        shutil.copy2(GOLD, bak)
        print(f"旧 gold 已备份 → {bak.name}")

    with GOLD.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, delimiter="\t")
        w.writeheader()
        w.writerows(records)

    shutil.copy2(test_path, SANDBOX_INPUT)

    missing = sum(1 for r in records if not r["人工译文"])
    print(f"\n已写入 gold/gold.tsv：{len(records)} 条（缺人工译文 {missing} 条）")
    print(f"已写入 sandbox/input.md：原样拷贝自 {test_path.name}")
    if carried:
        print(f"从旧 gold 带过来 {carried} 条的基线译文/分析")
    if changed:
        print(f"\n⚠️ {len(changed)} 条的人工译文与旧版不同，标签已重置为 UNLABELED：")
        for src, a, b in changed[:10]:
            print(f"   {src}: {a} → {b}")
        if len(changed) > 10:
            print(f"   …… 其余 {len(changed) - 10} 条见 gold.tsv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
