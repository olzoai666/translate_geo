#!/usr/bin/env bash
# 准备隔离沙箱并跑 Translator。
#
# 用法：
#   tools/run_eval.sh <版本标签> [次数,默认3]
# 例：
#   tools/run_eval.sh v1-baseline 3
#
# 两种模式，自动选择：
#   [自动] 检测到 claude CLI → 直接冷启动跑 N 次，输出收进 runs/<tag>/
#   [手动] 没有 CLI（桌面版 Claude Code）→ 只建好 N 个沙箱目录并打印操作指引，
#          你在每个目录里各开一个新会话跑，跑完执行 tools/collect.sh <tag>
#
# 隔离保证（两种模式相同）：
#   沙箱建在仓库之外的 ~/geo-eval-sandboxes/ 下，目录内只有
#     - input.md（四列，无任何答案）
#     - .claude/skills/geo-transliterate（当前规则的快照拷贝）
#   gold/、reports/、runs/、仓库 CLAUDE.md 均不在可达范围内，
#   Translator 物理上看不到人工标准，也看不到历次分析。

set -euo pipefail

TAG="${1:?用法: tools/run_eval.sh <版本标签> [次数]}"
N="${2:-3}"

EVAL_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$EVAL_ROOT/.." && pwd)"
SKILL_SRC="$REPO_ROOT/.claude/skills/geo-transliterate"
INPUT="$EVAL_ROOT/sandbox/input.md"
OUTDIR="$EVAL_ROOT/runs/$TAG"
SANDBOX_ROOT="$HOME/geo-eval-sandboxes"

[[ -d "$SKILL_SRC" ]] || { echo "找不到 skill：$SKILL_SRC" >&2; exit 1; }
[[ -f "$INPUT" ]]     || { echo "找不到输入：$INPUT（先跑 tools/extract_gold.py）" >&2; exit 1; }

mkdir -p "$OUTDIR" "$SANDBOX_ROOT"

# 记录本轮所用规则的确切版本，保证结果可追溯
SKILL_HASH="$(find "$SKILL_SRC" -type f -name '*.md' -exec shasum {} \; | sort | shasum | cut -d' ' -f1)"
GIT_HASH="$(git -C "$REPO_ROOT" rev-parse --short HEAD 2>/dev/null || echo nogit)"
GIT_DIRTY="$(git -C "$REPO_ROOT" status --porcelain -- .claude/skills/geo-transliterate 2>/dev/null | wc -l | tr -d ' ')"

cat > "$OUTDIR/meta.json" <<EOF
{
  "tag": "$TAG",
  "runs": $N,
  "date": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "git_head": "$GIT_HASH",
  "skill_uncommitted_files": $GIT_DIRTY,
  "skill_content_hash": "$SKILL_HASH"
}
EOF

if [[ "$GIT_DIRTY" != "0" ]]; then
  echo "⚠️  skill 有 $GIT_DIRTY 个未提交改动。建议先 commit，否则本轮结果无法精确复现。"
  echo
fi

PROMPT='读取当前目录下的 input.md，使用 geo-transliterate skill 翻译表格中的全部地名。

严格要求：
- 输出严格 4 列：原文 | 要素 | 译文 | 备注
- 行序与 input.md 完全一致，一行不多一行不少
- 备注列不得为空，无特殊情况填 —
- 结果写入当前目录下的 output.md，文件中只包含该表格，不要任何额外说明文字'

# ---- 建沙箱 ----
SANDBOXES=()
for i in $(seq 1 "$N"); do
  WORK="$SANDBOX_ROOT/${TAG}-r${i}"
  rm -rf "$WORK"
  mkdir -p "$WORK/.claude/skills"
  cp -R "$SKILL_SRC" "$WORK/.claude/skills/geo-transliterate"
  cp "$INPUT" "$WORK/input.md"
  printf '%s\n' "$PROMPT" > "$WORK/PROMPT.txt"
  SANDBOXES+=("$WORK")
done

# ---- 自动模式 ----
if command -v claude >/dev/null 2>&1; then
  echo "检测到 claude CLI，自动模式：跑 $N 次"
  echo
  for i in $(seq 1 "$N"); do
    WORK="${SANDBOXES[$((i-1))]}"
    echo "── run $i/$N  沙箱：$WORK"
    (
      cd "$WORK"
      claude -p "$PROMPT" \
        --permission-mode acceptEdits \
        --allowedTools "Read,Write,Edit,Glob,Grep" \
        > "$OUTDIR/r${i}.log" 2>&1
    ) || echo "   ⚠️ run $i 退出码非 0，详见 $OUTDIR/r${i}.log"

    if [[ -f "$WORK/output.md" ]]; then
      cp "$WORK/output.md" "$OUTDIR/r${i}.md"
      echo "   ✓ $OUTDIR/r${i}.md（$(grep -c '^|' "$OUTDIR/r${i}.md") 行表格）"
    else
      echo "   ✗ 未生成 output.md，改用 stdout 兜底"
      cp "$OUTDIR/r${i}.log" "$OUTDIR/r${i}.md"
    fi
  done
  echo
  echo "打分：python3 tools/score.py runs/$TAG/r*.md"
  exit 0
fi

# ---- 手动模式 ----
cat <<EOF
未检测到 claude CLI，手动模式。已建好 $N 个隔离沙箱：

$(printf '  %s\n' "${SANDBOXES[@]}")

对**每一个**沙箱目录，各开一个**全新会话**（不要复用同一个会话，
复用会让后面几次看到前面的输出，失去独立性），把工作目录设为该沙箱，
然后发送 PROMPT.txt 里的内容：

$PROMPT

$N 次都跑完后，回到 geo-eval 目录执行：

  tools/collect.sh $TAG
  python3 tools/score.py runs/$TAG/r*.md

若想改用自动模式，安装 CLI 后重跑本脚本即可：
  npm install -g @anthropic-ai/claude-code
EOF
