# geo-transliterate 评测脚手架

在单一人工标准数据集（94 条）上迭代优化 `geo-transliterate` skill，同时防止
上下文污染与过拟合。

## 三个角色，只隔离第一个

| 角色 | 能看到什么 | 隔离方式 |
|:---|:---|:---|
| **Translator** | 只有 `sandbox/input.md` + skill 快照 | `run_eval.sh` 在仓库之外的 `~/geo-eval-sandboxes/` 建干净目录，gold 物理不可达 |
| **Scorer** | 输出 + gold | 纯 Python，无 LLM，无记忆 |
| **Analyst** | `reports/*/report.md` + 规则文件 | **不隔离**，历史信息是必要输入 |

「上次跑过一遍所以记得答案」这个问题只存在于 Translator。Analyst 必须看到人工答案，
否则无从改起——那不是污染。

## 目录

```
gold/gold.tsv          人工标准 + 基线译文 + 分析 + 标签    ← 永不进沙箱
gold/regression.tsv    已修复案例，每轮必须全绿
gold/labeling.md       标注工作表（labels.py export 生成）
sandbox/input.md       Translator 唯一输入，四列，无答案
runs/<tag>/r*.md       各次冷启动的原始输出 + meta.json（skill 版本指纹）
reports/<tag>/         report.md（错误清单）+ score.json（指标）
log.md                 每轮结果的纵向记录
tools/                 extract_gold.py / run_eval.sh / score.py / labels.py
```

## 一次迭代的完整流程

```bash
cd geo-eval

# 0. 首次：提取 gold 与输入（源 xlsx 变更时才需重跑）
python3 tools/extract_gold.py

# 1. 首次：给差异条目打标签（决定哪些差异驱动规则修改）
python3 tools/labels.py suggest      # 启发式预标注为 HARD? / SOFT?
python3 tools/labels.py export       # 生成 gold/labeling.md
#    → 编辑 labeling.md，把问号改成最终标签
python3 tools/labels.py import gold/labeling.md
python3 tools/labels.py stat

# 2. 改规则，提交（未提交时结果无法精确复现，脚本会警告）
git add .claude/skills/geo-transliterate && git commit -m "rule: ..."

# 3. 建隔离沙箱并跑 3 次
tools/run_eval.sh v2-方位词后置 3

# 4. 打分
python3 tools/score.py runs/v2-方位词后置/r*.md

# 5. 读 reports/v2-方位词后置/report.md，决定下一步；把结果记入 log.md
```

### 第 3 步在本机是手动模式

这台机器上没有 `claude` CLI（只有桌面版），所以 `run_eval.sh` 只负责**建沙箱**，
执行要你手工触发：

1. 跑 `tools/run_eval.sh <tag> 3`，它会建好
   `~/geo-eval-sandboxes/<tag>-r1 / -r2 / -r3`
2. 对**每个**沙箱各开一个**全新会话**，工作目录设为该沙箱，发送目录里 `PROMPT.txt` 的内容。
   **三次必须是三个独立新会话** —— 复用同一会话会让后两次看到前一次的输出，
   稳定性指标就失去意义
3. 三次都跑完后回到 `geo-eval/` 执行 `tools/collect.sh <tag>` 收回输出

装了 CLI（`npm install -g @anthropic-ai/claude-code`）之后 `run_eval.sh` 会自动切到
全自动模式，三次连跑，不需要 `collect.sh`。

## 接受一轮改动的条件

四条全部满足才算改进，缺一不可：

1. `regression_pass` 为 true —— 历史修复没有倒退
2. `format_viol` 为 0
3. `hard_acc` 均值提升，且**提升幅度大于两轮的标准差之和** —— 否则只是抖动
4. `lexicon_rate` 没有上升 —— 上升意味着靠往惯用词表塞条目得分，泛化在退化

## 防过拟合的硬规矩

94 条太小，改对 3 条就是 3.2%，而 run-to-run 抖动本身可能有 ±3%。所以：

- **每个版本必跑 3 次**，看均值和标准差，不看单次
- **规则必须写成通则形式**，禁止在 `general-rules.md` / `guideline-rules.md` 里出现
  具体地名。要固定某个具体地名的译法，只能进 `conventional.md`，并且这会推高
  `lexicon_rate` —— 这个代价是故意设计的
- **SOFT 条目不逐条打补丁**。它们只用来观察人工的整体倾向（例如"人工系统性偏向
  专名整体音译"），倾向确认后写成**一条**优先级规则，而不是 20 条例外
- **`instability` 优先于 `hard_acc`**。同一条在 3 次 run 里给出不同译文，说明
  SKILL.md 对该情形没给出确定的判断路径。这类条目即使碰巧答对，规则也该收紧，
  而且这个信号完全不依赖 gold，不消耗测试集

## 已知缺口

- **POINT_X / POINT_Y 为空**。源 xlsx 未保留经纬度列，`sandbox/input.md` 留了空占位。
  skill 把坐标用于消歧，因此当前评测无法覆盖这条路径。若能找回原始坐标，回填 input.md
  后应重跑基线。
- **只有一套 gold**。这套脚手架能防污染、能测稳定性，但**无法证明泛化**。
  真正的泛化验证需要第二套数据，见下。

## 扩测试集的三条路（按性价比排序）

1. **一致性自测（零人工成本）**：构造同一规则的变体输入（如 10 个 `-burgh` 结尾的
   虚构地名），只检查 skill 是否**一致**应用规则，不需要 gold
2. **异源 holdout**：从公开中英对照地名资源抽 50 条，与你的文档不同源，最能暴露过拟合
3. **同源扩充**：从原始文档再抽 100 条人工标注，优先覆盖当前出错的类型
