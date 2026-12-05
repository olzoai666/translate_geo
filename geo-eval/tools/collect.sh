#!/usr/bin/env bash
# 手动模式收尾：把各沙箱里生成的 output.md 收进 runs/<tag>/。
#
# 用法：
#   tools/collect.sh <版本标签>

set -euo pipefail

TAG="${1:?用法: tools/collect.sh <版本标签>}"
EVAL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SANDBOX_ROOT="$HOME/geo-eval-sandboxes"
OUTDIR="$EVAL_ROOT/runs/$TAG"

mkdir -p "$OUTDIR"

found=0
missing=()
for WORK in "$SANDBOX_ROOT/${TAG}-r"*; do
  [[ -d "$WORK" ]] || continue
  i="${WORK##*-r}"
  if [[ -f "$WORK/output.md" ]]; then
    cp "$WORK/output.md" "$OUTDIR/r${i}.md"
    echo "✓ r${i}.md（$(grep -c '^|' "$OUTDIR/r${i}.md") 行表格）"
    found=$((found + 1))
  else
    missing+=("$WORK")
  fi
done

if [[ ${#missing[@]} -gt 0 ]]; then
  echo
  echo "⚠️ 以下沙箱还没有 output.md，尚未跑完："
  printf '   %s\n' "${missing[@]}"
fi

if [[ $found -eq 0 ]]; then
  echo "没有收到任何输出。确认沙箱目录名是 ${TAG}-r1 / ${TAG}-r2 …" >&2
  exit 1
fi

echo
if [[ $found -lt 3 ]]; then
  echo "⚠️ 只收到 $found 次结果。少于 3 次无法区分「规则改好了」与「这次运气好」。"
fi
echo "打分：python3 tools/score.py runs/$TAG/r*.md"
