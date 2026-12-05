#!/usr/bin/env python3
"""确定性打分器：比对 Translator 输出与人工标准。

用法：
    python3 tools/score.py runs/<tag>/r1.md [r2.md r3.md ...] [--tag <名称>]

产出：
    reports/<tag>/report.md    —— 给 Analyst 看的错误清单（这份可以带 gold）
    reports/<tag>/score.json   —— 机器可读指标，供 log.md 与趋势对比

指标说明：
    hard_acc        主指标。HARD 子集的精确匹配率，规则改动应当推高它。
    soft_acc        次指标。SOFT（两可判断）子集，看分布迁移而非追求满分。
    overall_acc     全集精确匹配率，仅供参考，受 SOFT 噪声影响大。
    format_viol     格式硬约束违规数，应恒为 0。
    lexicon_rate    命中惯用译名表的条目占比。上升 = 靠词表而非规则得分 = 泛化退化。
    regression_pass 回归清单是否全绿。任一条失败即视为本轮不可接受。
    instability     多次 run 之间给出不同译文的条目数。规则模糊度的直接读数，无需 gold。
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GOLD = ROOT / "gold" / "gold.tsv"
REGRESSION = ROOT / "gold" / "regression.tsv"
CONVENTIONAL = ROOT.parent / ".claude" / "skills" / "geo-transliterate" / "references" / "conventional.md"

MAX_LEN_NORMAL = 10
MAX_LEN_SPECIAL = 13


def normalize(s: str) -> str:
    """比对前的归一化：抹掉不构成实质差异的排版噪声。

    SKILL.md 已禁止译文含空格，所以「ACC 教育中心」vs「ACC教育中心」是格式问题，
    不该计入译名准确率——格式违规由 check_format 单独统计。
    """
    s = s.strip().replace(" ", "").replace("　", "")
    for a, b in [("（", "("), ("）", ")"), ("－", "-"), ("—", "-"), ("–", "-")]:
        s = s.replace(a, b)
    return s


def load_gold() -> list[dict]:
    rows = []
    with GOLD.open(encoding="utf-8") as f:
        header = f.readline().rstrip("\n").split("\t")
        for line in f:
            if not line.strip():
                continue
            rows.append(dict(zip(header, line.rstrip("\n").split("\t"))))
    return rows


def parse_output_table(path: Path) -> list[dict]:
    """从 Translator 输出中抽取四列表格。容忍表格前后有说明文字。"""
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if not cells or all(set(c) <= set("-: ") for c in cells):
            continue  # 分隔行
        if cells[0] in ("原文", "Source"):
            continue  # 表头
        rows.append({"原文": cells[0], "cells": cells})
    return rows


def load_lexicon() -> set[str]:
    """惯用译名表中的原文条目（小写）。"""
    entries = set()
    if not CONVENTIONAL.exists():
        return entries
    for line in CONVENTIONAL.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 2 or cells[0] in ("原文",) or set(cells[0]) <= set("-: "):
            continue
        entries.add(cells[0].lower())
    return entries


def check_format(translation: str, note: str, ncols: int) -> list[str]:
    """SKILL.md「硬性约束」的可自动检测部分。"""
    v = []
    if ncols != 4:
        v.append(f"列数={ncols}（应为 4）")
    if not note:
        v.append("备注为空（应填 —）")
    # 允许导则认可的缩写大写字母，小写字母串视为未译
    if re.search(r"[a-z]{2,}", translation):
        v.append("译文残留英文原文")
    if re.search(r"[，,]", translation):
        v.append("译文含逗号")
    if " " in translation.strip():
        v.append("译文含空格")
    han = len(re.findall(r"[一-鿿]", translation))
    if han > MAX_LEN_SPECIAL:
        v.append(f"译名 {han} 字，超过特殊上限 {MAX_LEN_SPECIAL}")
    elif han > MAX_LEN_NORMAL:
        v.append(f"译名 {han} 字，超过常规上限 {MAX_LEN_NORMAL}（需备注说明）")
    return v


def align(gold: list[dict], out_rows: list[dict]) -> tuple[dict[str, dict], list[str]]:
    """优先按行序对齐（输出要求行序与输入一致），行数不符时降级为按原文对齐。"""
    warnings = []
    if len(out_rows) == len(gold):
        return {g["id"]: o for g, o in zip(gold, out_rows)}, warnings

    warnings.append(f"输出 {len(out_rows)} 行 ≠ 输入 {len(gold)} 行，降级为按原文对齐")
    by_src = defaultdict(list)
    for o in out_rows:
        by_src[o["原文"].lower()].append(o)
    mapping = {}
    for g in gold:
        bucket = by_src.get(g["原文"].lower())
        if bucket:
            mapping[g["id"]] = bucket.pop(0)
    missing = [g["id"] for g in gold if g["id"] not in mapping]
    if missing:
        warnings.append(f"{len(missing)} 条未在输出中找到：{', '.join(missing[:8])}")
    return mapping, warnings


def score_one(gold: list[dict], path: Path, lexicon: set[str]) -> dict:
    out_rows = parse_output_table(path)
    mapping, warnings = align(gold, out_rows)

    per_item = {}
    for g in gold:
        o = mapping.get(g["id"])
        cells = o["cells"] if o else []
        translation = cells[2] if len(cells) > 2 else ""
        note = cells[3] if len(cells) > 3 else ""
        per_item[g["id"]] = {
            "id": g["id"],
            "原文": g["原文"],
            "要素": g["要素"],
            "标签": g["标签"],
            "人工译文": g["人工译文"],
            "本次译文": translation,
            "本次备注": note,
            "match": bool(translation) and normalize(translation) == normalize(g["人工译文"]),
            "missing": o is None,
            "format": check_format(translation, note, len(cells)) if o else ["整行缺失"],
            "lexicon": g["原文"].lower() in lexicon,
        }
    return {"file": str(path), "warnings": warnings, "items": per_item}


def rate(items: list[dict]) -> float | None:
    return round(sum(i["match"] for i in items) / len(items), 4) if items else None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("outputs", nargs="+", type=Path)
    ap.add_argument("--tag", default=None, help="报告目录名，默认取第一个输出文件的父目录名")
    args = ap.parse_args()

    for p in args.outputs:
        if not p.exists():
            print(f"找不到输出文件：{p}", file=sys.stderr)
            return 1

    gold = load_gold()
    lexicon = load_lexicon()
    runs = [score_one(gold, p, lexicon) for p in args.outputs]

    # 带 ? 的是 labels.py 的启发式建议，未经人工确认，不计入任何指标
    unlabeled = sum(1 for g in gold if g["标签"] not in ("HARD", "SOFT", "NOISE"))

    # ---- 单次指标 ----
    per_run = []
    for r in runs:
        items = list(r["items"].values())
        scored = [i for i in items if i["标签"] != "NOISE"]
        hard = [i for i in items if i["标签"] == "HARD"]
        soft = [i for i in items if i["标签"] == "SOFT"]
        lex_hit = [i for i in scored if i["lexicon"] and i["match"]]
        per_run.append(
            {
                "file": r["file"],
                "hard_acc": rate(hard),
                "soft_acc": rate(soft),
                "overall_acc": rate(scored),
                "format_viol": sum(len(i["format"]) > 0 for i in items),
                "lexicon_rate": round(len(lex_hit) / max(1, sum(i["match"] for i in scored)), 4),
                "warnings": r["warnings"],
            }
        )

    def agg(key):
        vals = [r[key] for r in per_run if r[key] is not None]
        if not vals:
            return None
        return {
            "mean": round(statistics.mean(vals), 4),
            "stdev": round(statistics.stdev(vals), 4) if len(vals) > 1 else 0.0,
            "runs": vals,
        }

    # ---- 跨 run 稳定性（不需要 gold）----
    instability = []
    if len(runs) > 1:
        for g in gold:
            variants = Counter(normalize(r["items"][g["id"]]["本次译文"]) for r in runs)
            if len(variants) > 1:
                instability.append(
                    {"id": g["id"], "原文": g["原文"], "变体": dict(variants),
                     "人工译文": g["人工译文"]}
                )

    # ---- 回归清单 ----
    regression = {"checked": 0, "failed": []}
    if REGRESSION.exists():
        lines = [l for l in REGRESSION.read_text(encoding="utf-8").splitlines()
                 if l.strip() and not l.startswith("#")]
        if lines:
            header = lines[0].split("\t")
            for line in lines[1:]:
                rec = dict(zip(header, line.split("\t")))
                rid = rec.get("id")
                if not rid:
                    continue
                regression["checked"] += 1
                # 每一次 run 都必须命中，才算通过
                if not all(r["items"].get(rid, {}).get("match") for r in runs):
                    regression["failed"].append(
                        {"id": rid, "原文": rec.get("原文", ""),
                         "期望": rec.get("人工译文", ""),
                         "实得": [r["items"].get(rid, {}).get("本次译文", "") for r in runs]}
                    )

    tag = args.tag or args.outputs[0].parent.name
    outdir = ROOT / "reports" / tag
    outdir.mkdir(parents=True, exist_ok=True)

    label_counts = Counter(g["标签"] for g in gold)
    summary = {
        "tag": tag,
        "n_runs": len(runs),
        "n_items": len(gold),
        "unlabeled": unlabeled,
        "n_hard": label_counts.get("HARD", 0),
        "n_soft": label_counts.get("SOFT", 0),
        "n_noise": label_counts.get("NOISE", 0),
        "hard_acc": agg("hard_acc"),
        "soft_acc": agg("soft_acc"),
        "overall_acc": agg("overall_acc"),
        "format_viol": agg("format_viol"),
        "lexicon_rate": agg("lexicon_rate"),
        "instability_count": len(instability),
        "regression_pass": not regression["failed"],
        "regression_checked": regression["checked"],
        "per_run": per_run,
    }
    (outdir / "score.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # ---- 人类可读报告 ----
    md = [f"# 评测报告 · {tag}", ""]
    if unlabeled:
        md.append(f"> ⚠️ 仍有 **{unlabeled}** 条标签未经人工确认（UNLABELED 或带 `?` 的建议值），"
                  f"这些条目不计入任何指标，hard_acc 主指标暂不可用。\n"
                  f"> 处理：`python3 tools/labels.py export` → 编辑 `gold/labeling.md` 去掉问号 → "
                  f"`python3 tools/labels.py import gold/labeling.md`\n")
    for r in per_run:
        for w in r["warnings"]:
            md.append(f"> ⚠️ {Path(r['file']).name}：{w}")
    md.append("")

    md.append("## 指标")
    md.append("")
    n_scored = len(gold) - summary["n_noise"]
    md.append("| 指标 | 基数 | 均值 | 标准差 | 逐次 |")
    md.append("|:---|---:|---:|---:|:---|")
    for key, label, base in [
        ("hard_acc", "hard_acc（主）", summary["n_hard"]),
        ("soft_acc", "soft_acc（次）", summary["n_soft"]),
        ("overall_acc", "overall_acc（参考）", n_scored),
        ("format_viol", "format_viol（应为 0）", len(gold)),
        ("lexicon_rate", "lexicon_rate（越低越好）", n_scored),
    ]:
        a = summary[key]
        if a is None:
            md.append(f"| {label} | {base} | — | — | 无该子集 |")
        else:
            md.append(f"| {label} | {base} | {a['mean']} | {a['stdev']} | {a['runs']} |")
    md.append(f"| instability | {len(gold)} | {len(instability)} 条 | | 跨 {len(runs)} 次 run 译文不一致 |")
    md.append(f"| regression | {regression['checked']} | "
              f"{'✅ 全绿' if summary['regression_pass'] else '❌ 有失败'} | | |")
    md.append("")

    if len(runs) == 1:
        md.append("> ⚠️ 只跑了 1 次。单次结果无法区分「规则改好了」与「这次运气好」，"
                  "至少跑 3 次再下结论。\n")

    if regression["failed"]:
        md.append("## ❌ 回归失败（本轮不可接受，须先修复）")
        md.append("")
        md.append("| id | 原文 | 期望 | 实得 |")
        md.append("|:---|:---|:---|:---|")
        for r in regression["failed"]:
            md.append(f"| {r['id']} | {r['原文']} | {r['期望']} | {' / '.join(r['实得'])} |")
        md.append("")

    fmt_rows = [i for i in runs[0]["items"].values() if i["format"]]
    if fmt_rows:
        md.append("## 格式违规（硬约束，优先修）")
        md.append("")
        md.append("| id | 原文 | 本次译文 | 问题 |")
        md.append("|:---|:---|:---|:---|")
        for i in fmt_rows:
            md.append(f"| {i['id']} | {i['原文']} | {i['本次译文']} | {'；'.join(i['format'])} |")
        md.append("")

    if instability:
        md.append("## 不稳定条目（规则模糊度信号，与 gold 无关）")
        md.append("")
        md.append("同一条在多次 run 中给出不同译文，说明 SKILL.md 对该情形未给出确定判断路径。"
                  "这类条目即使碰巧答对，规则也需要收紧。")
        md.append("")
        md.append("| id | 原文 | 各次变体 | 人工译文 |")
        md.append("|:---|:---|:---|:---|")
        for i in instability:
            variants = "；".join(f"{k}×{v}" for k, v in i["变体"].items())
            md.append(f"| {i['id']} | {i['原文']} | {variants} | {i['人工译文']} |")
        md.append("")

    for label, title in [("HARD", "HARD 错误清单（驱动规则修改）"),
                         ("SOFT", "SOFT 分歧清单（看整体倾向，勿逐条打补丁）"),
                         ("UNLABELED", "未打标签的差异条目（待分类）")]:
        rows = [i for i in runs[0]["items"].values()
                if i["标签"] == label and not i["match"]]
        if not rows:
            continue
        md.append(f"## {title} · {len(rows)} 条")
        md.append("")
        md.append("| id | 原文 | 要素 | 本次译文 | 人工译文 |")
        md.append("|:---|:---|:---|:---|:---|")
        for i in rows:
            md.append(f"| {i['id']} | {i['原文']} | {i['要素']} | {i['本次译文']} | {i['人工译文']} |")
        md.append("")

    (outdir / "report.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print(f"报告：{(outdir / 'report.md').relative_to(ROOT)}")
    print(f"指标：{(outdir / 'score.json').relative_to(ROOT)}")
    print(json.dumps(
        {k: summary[k] for k in
         ("hard_acc", "soft_acc", "overall_acc", "format_viol",
          "lexicon_rate", "instability_count", "regression_pass")},
        ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
