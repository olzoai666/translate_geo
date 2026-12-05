#!/usr/bin/env python3
"""gold.tsv 标签管理。标签决定哪些差异会驱动规则修改。

  HARD  —— 违反现有规则，或可通过补规则/补词表系统性修复。计入主指标。
  SOFT  —— 两可判断（音译 vs 意译路径、同音标可选字偏好），无系统解法。
            只看整体倾向，不逐条打补丁，否则必然过拟合到这 94 条。
  NOISE —— 人工答案本身存疑（如我方采用了官方译名而人工是字面直译）。排除出全部指标。

子命令：
  stat                     标注进度与分布
  suggest                  按「分析」列措辞给出启发式建议，写回为 HARD? / SOFT?
  export [文件]            导出待标注工作表（Markdown），默认 gold/labeling.md
  set <标签> <id> [id...]  批量设定，如：set HARD G009 G014 G021
  import <文件>            从工作表回填（读「id | 标签」两列）
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "gold" / "gold.tsv"
VALID = {"HARD", "SOFT", "NOISE", "UNLABELED", "HARD?", "SOFT?"}

# 「分析」列里指向两可判断的措辞 —— 命中即倾向 SOFT
SOFT_CUES = [
    "均有依据", "两种路径", "侧重不同", "均按", "可选字", "用字差异",
    "选字差异", "两者均", "均可", "偏好", "语义侧重",
]
# 指向可系统修复的措辞 —— 命中即倾向 HARD
HARD_CUES = [
    "漏译", "未补译", "更符合", "更准确", "更合适", "应", "错误", "违反",
    "不符合", "官方", "后置", "省译", "遗漏",
]


def load() -> tuple[list[str], list[dict]]:
    with GOLD.open(encoding="utf-8") as f:
        r = csv.DictReader(f, delimiter="\t")
        return list(r.fieldnames), list(r)


def save(fields: list[str], rows: list[dict]) -> None:
    with GOLD.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def is_diff(r: dict) -> bool:
    a = r["基线译文"].replace(" ", "")
    b = r["人工译文"].replace(" ", "")
    return a != b


def cmd_stat(rows: list[dict]) -> None:
    c = Counter(r["标签"] for r in rows)
    diff = sum(is_diff(r) for r in rows)
    print(f"共 {len(rows)} 条；基线与人工一致 {len(rows) - diff} 条，有差异 {diff} 条")
    for k in ("HARD", "SOFT", "NOISE", "HARD?", "SOFT?", "UNLABELED"):
        if c.get(k):
            print(f"  {k:<10} {c[k]:>3}")
    pending = c.get("UNLABELED", 0) + c.get("HARD?", 0) + c.get("SOFT?", 0)
    if pending:
        print(f"\n待确认 {pending} 条。带 ? 的是启发式建议，需人工确认后去掉问号。")
    else:
        print("\n✅ 标注完成，hard_acc 主指标可用。")


def cmd_suggest(fields: list[str], rows: list[dict]) -> None:
    n = 0
    for r in rows:
        if r["标签"] != "UNLABELED":
            continue
        if not is_diff(r):
            # 基线已与人工一致：将来若答错即为倒退，默认按 HARD 保护
            r["标签"] = "HARD"
            n += 1
            continue
        text = r["分析"]
        soft = sum(cue in text for cue in SOFT_CUES)
        hard = sum(cue in text for cue in HARD_CUES)
        r["标签"] = "SOFT?" if soft >= hard else "HARD?"
        n += 1
    save(fields, rows)
    print(f"已为 {n} 条写入建议标签。")
    cmd_stat(rows)
    print("\n下一步：python3 tools/labels.py export，在工作表里逐条确认后 import 回填。")


def cmd_export(rows: list[dict], path: Path) -> None:
    md = [
        "# 标注工作表",
        "",
        "把「标签」列改成最终值（HARD / SOFT / NOISE，去掉问号），存盘后执行：",
        "",
        "```bash",
        f"python3 tools/labels.py import {path.relative_to(ROOT)}",
        "```",
        "",
        "判据：**改规则能不能系统性修好这一类？** 能 → HARD；",
        "只是用字偏好、无普适规则可循 → SOFT；人工答案本身可疑 → NOISE。",
        "",
        "| id | 标签 | 原文 | 要素 | 基线译文 | 人工译文 | 分析 |",
        "|:---|:---|:---|:---|:---|:---|:---|",
    ]
    for r in rows:
        if not is_diff(r):
            continue
        analysis = r["分析"].replace("|", "／")
        md.append(
            f"| {r['id']} | {r['标签']} | {r['原文']} | {r['要素']} | "
            f"{r['基线译文']} | {r['人工译文']} | {analysis} |"
        )
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"已导出 {sum(is_diff(r) for r in rows)} 条待标注 → {path.relative_to(ROOT)}")


def cmd_import(fields: list[str], rows: list[dict], path: Path) -> None:
    by_id = {r["id"]: r for r in rows}
    updated, bad = 0, []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip().startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 2 or not re.fullmatch(r"G\d{3}", cells[0]):
            continue
        label = cells[1].upper()
        if label not in VALID:
            bad.append((cells[0], cells[1]))
            continue
        if by_id.get(cells[0]) and by_id[cells[0]]["标签"] != label:
            by_id[cells[0]]["标签"] = label
            updated += 1
    save(fields, rows)
    print(f"回填 {updated} 条。")
    if bad:
        print(f"⚠️ {len(bad)} 条标签无法识别，已跳过：{bad[:5]}")
    cmd_stat(rows)


def cmd_set(fields: list[str], rows: list[dict], label: str, ids: list[str]) -> None:
    label = label.upper()
    if label not in VALID:
        print(f"标签须为 {sorted(VALID)} 之一", file=sys.stderr)
        raise SystemExit(1)
    by_id = {r["id"]: r for r in rows}
    hit = [i for i in ids if i in by_id]
    for i in hit:
        by_id[i]["标签"] = label
    save(fields, rows)
    print(f"已将 {len(hit)} 条设为 {label}。")
    miss = set(ids) - set(hit)
    if miss:
        print(f"⚠️ 未找到：{sorted(miss)}")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    fields, rows = load()
    cmd = sys.argv[1]

    if cmd == "stat":
        cmd_stat(rows)
    elif cmd == "suggest":
        cmd_suggest(fields, rows)
    elif cmd == "export":
        p = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "gold" / "labeling.md"
        cmd_export(rows, p if p.is_absolute() else ROOT / p)
    elif cmd == "import":
        p = Path(sys.argv[2])
        cmd_import(fields, rows, p if p.is_absolute() else ROOT / p)
    elif cmd == "set":
        cmd_set(fields, rows, sys.argv[2], sys.argv[3:])
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
