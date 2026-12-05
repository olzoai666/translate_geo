# 评测报告 · v0-baseline-from-xlsx

> ⚠️ 仍有 **73** 条标签未经人工确认（UNLABELED 或带 `?` 的建议值），这些条目不计入任何指标，hard_acc 主指标暂不可用。
> 处理：`python3 tools/labels.py export` → 编辑 `gold/labeling.md` 去掉问号 → `python3 tools/labels.py import gold/labeling.md`


## 指标

| 指标 | 基数 | 均值 | 标准差 | 逐次 |
|:---|---:|---:|---:|:---|
| hard_acc（主） | 21 | 1.0 | 0.0 | [1.0] |
| soft_acc（次） | 0 | — | — | 无该子集 |
| overall_acc（参考） | 94 | 0.2234 | 0.0 | [0.2234] |
| format_viol（应为 0） | 94 | 16 | 0.0 | [16] |
| lexicon_rate（越低越好） | 94 | 0.0 | 0.0 | [0.0] |
| instability | 94 | 0 条 | | 跨 1 次 run 译文不一致 |
| regression | 0 | ✅ 全绿 | | |

> ⚠️ 只跑了 1 次。单次结果无法区分「规则改好了」与「这次运气好」，至少跑 3 次再下结论。

## 格式违规（硬约束，优先修）

| id | 原文 | 本次译文 | 问题 |
|:---|:---|:---|:---|
| G002 | A Medical Clinic | A 医疗诊所 | 译文含空格 |
| G007 | Abc Premium Hostel | ABC 高级旅社 | 译文含空格 |
| G009 | Acacia @ Sengkang South | 阿卡西亚@南盛港社区中心 | 译名 11 字，超过常规上限 10（需备注说明） |
| G012 | ACC EduHub | ACC 教育中心 | 译文含空格 |
| G014 | ACE Marketplace | ACE 市场 | 译文含空格 |
| G015 | ActiveSG Sembawang Sport Centre | ActiveSG 三巴旺体育中心 | 译文残留英文原文；译文含空格 |
| G017 | AcuHealth TCM Medical Centre | AcuHealth 中医医疗中心 | 译文残留英文原文；译文含空格 |
| G020 | Adelphi Family & Youth Centre | 阿德尔菲家庭与青年中心 | 译名 11 字，超过常规上限 10（需备注说明） |
| G033 | AE Medical Clinic | AE 医疗诊所 | 译文含空格 |
| G034 | Aekedim Mastery | 埃克迪姆·马斯特里幼儿园 | 译名 11 字，超过常规上限 10（需备注说明） |
| G045 | AGrader | A 格雷德幼儿园 | 译文含空格 |
| G046 | AGrader Learning Centre | A 格雷德学习中心 | 译文含空格 |
| G047 | AGrader Learning Centre | A 格雷德学习中心 | 译文含空格 |
| G050 | Ahmad Ibrahim Road Highway Strip | 艾哈迈德·易卜拉欣高速路段 | 译名 12 字，超过常规上限 10（需备注说明） |
| G080 | Amara Sanctuary Resort Sentosa | 圣淘沙阿马拉圣殿度假酒店 | 译名 12 字，超过常规上限 10（需备注说明） |
| G089 | Amphitheatre at Clementi Woods Park | 金文泰森林公园圆形剧场 | 译名 11 字，超过常规上限 10（需备注说明） |

