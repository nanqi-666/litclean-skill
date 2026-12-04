---
name: literature-record-cleaner
description: 把文献抽取记录（case.json 中的记录数组，或 CSV/JSONL/XLSX 表）端到端清洗成可统计的数据表：字段别名映射、数值/区间/±/算子解析、单位换算到指标规范单位、物质同义词与化学式归一、可解释去重与版本变体识别，并输出逐行变更记录、待人工确认清单与自检报告。用户要求“清洗文献提取数据 / 统一单位 / 去重 / 生成可统计表 / 保留来源与换算依据”时使用。
license: MIT
version: 1.2.0
---

# 文献抽取记录清洗与标准化（litclean）

## 这个 Skill 解决什么问题

一批从论文里抽出来的记录，常常长这样：同一指标写成 `band gap` / `Eg` / `带隙`，同一物质写成 `TiO2` / `titania` / `二氧化钛`，数值里混着 `3,2`（欧式小数）、`1.2 × 10^3`、`180-220`、`3.20 ± 0.05`、`<0.01`、`n.d.`，单位横跨 `mAh g-1`、`mS/cm`、`W m-1 K-1`、`Ω·cm`，同一篇论文的同一条数据被两个抽取工具各抽了一遍，还有若干行缺页码或缺单位。

本 Skill 把它们变成：**一张可直接统计的表 + 一份逐行变更记录 + 一份待人工确认清单 + 一份可复核的报告**。原始值一律不改写，换算只写派生列；每个改动都带 Rule ID 与来源定位；不敢确认的值进待确认清单，绝不猜测、绝不插补。

## 何时使用 / 不适用

适用：
- 输入是结构化抽取记录（JSON 记录数组、JSONL、CSV/TSV、XLSX），需要字段规范、单位统一、去重、缺失与异常标记。
- 需要把“改了什么、依据哪条规则、回到哪一行”讲清楚，供他人复核。
- 需要判断“重复记录”与“重复实验”的边界，并给出合并建议而不是静默删除。

不适用：
- 需要重新从 PDF 抽取字段（本 Skill 不解析 PDF，只处理已抽取的结构化记录）。
- 需要判断论文结论是否正确、做统计建模或 meta 分析。
- 输入是纯文本摘要、图片或扫描件。

## 快速开始（三条命令）

```bash
# 1) 主流程：一次跑完，产出全部交付物
python3 scripts/litclean.py --input /input/case.json --out /app/output

# 2) 只想要一行摘要（CI/自检用）
python3 scripts/litclean.py --input /input/case.json --out /app/output --print-summary

# 3) 复跑校验：同输入再跑一次，比较 clean_table.csv 的 sha256 是否一致
python3 scripts/litclean.py --input /input/case.json --out /app/output_rerun
```

退出码：`0` 成功；`2` 部分成功（产出了可用表，但有异常/待确认项）；`3` 失败（输入中没有可识别的记录数组，**不生成任何合成数据**）。

依赖：Python 3.8+，仅标准库；读 `.xlsx` 时可选 `openpyxl`。不联网、不写系统目录。

## 输入

- 首选 `/input/case.json`。脚本会递归寻找“记录数组”（元素为字典、且元素内不再嵌套列表/字典的列表），支持多个表（如 `tables[].rows`）合并处理，并为每行保留 `source_table` 与 `input_row` 作为行身份。
- 也接受 `.jsonl`、`.csv`、`.tsv`、`.xlsx`。
- 列名支持中英文与常见变体（见 `resources/fields.json` 的 `synonyms`）；未命中的列不丢弃、不改名，原样保留在 `extras`。

## 输出（全部写到 `--out` 目录）

| 文件 | 内容 | 用途 |
|---|---|---|
| `result.json` | 结构化主结果：`case_id`、`status`、`input`、`workflow`、`field_mapping`、`summary`、`self_check`、`clean_table`、`duplicates`、`change_log`、`merge_suggestions`、`pending_review`、`anomalies`、`rules_applied`、`artifacts`、`uncertainty`、`limitations` | 机器可读的交付主件 |
| `clean_table.csv` | 可直接统计的清洗表（主记录，UTF-8-SIG） | 交给统计/绘图 |
| `duplicates.csv` | 被判为重复/版本变体的行，保留原值 | 复核合并决定 |
| `change_log.csv` | 行级变更：`record_id, field, before, after, rule_id, formula` | 逐条追溯 |
| `pending_review.csv` | 待人工确认：缺失、越界、单位无法解析、指标未识别 | 人工接管清单 |
| `field_mapping.json` | 原始列名 → 规范字段；未映射/歧义清单 | 换一批表时改配置 |
| `report.md` | 人读版报告：口径、映射、待确认分布、抽样复核线索、限制 | 交付说明 |

`result.json` 的关键字段：

- `status`：`success` / `partial` / `failed`，与 `uncertainty`、`limitations` 一起说明完成边界。
- `self_check.identity_holds`：`n_input = n_primary + n_duplicate` 是否成立；不成立说明流程有缺陷。
- `change_log[]`：每条含 `record_id`、`field`、`before`、`after`、`rule_id`、`formula`、`evidence`。
- `pending_review[]`：每条含 `record_id`、`reason`、`detail`、`rule_id`。

## 处理流程（与 Rule ID 对应）

1. **定位记录与行身份**（R-004）：保留 `record_id`；缺失时按输入顺序生成 `row-0001` 形式并注明是生成值；论文标识缺失时从 DOI/标题派生并留痕。
2. **列名映射**（R-001/R-002）：别名表命中即映射；未命中列隔离进 `extras`，不改名不丢弃。
3. **数值解析**（R-010~R-014）：欧式小数、千分位、科学计数、区间、`±`、`<`/`>`、`n.d.` 等缺失标记；解析失败不猜，置 `ambiguous`。
4. **单位归一与换算**（R-020~R-025、R-063）：单位表达式按量纲解析（乘积/除、SI 前缀、复合单位），与指标目标量纲一致才换算；`°C/°F` 走仿射公式；量纲不符不强行换算，进待确认。
5. **物质归一**（R-040~R-042）：Unicode 下标还原、化学式规范化、同义词表映射，生成判定键。
6. **去重**（R-050~R-052）：判定键 =（论文, 物质键, 指标键, 规范值, 规范单位, 条件键）。来源定位相同 → 完全重复；来源不同 → 跨来源重复/版本变体（只给合并建议）；条件不同 → 不合并，标 `same_property_different_condition`。
7. **质量标记**（R-060~R-063）：关键字段缺失、越界、行内冲突、单位与指标不一致，逐条进待确认。
8. **留痕与自检**（R-070/R-071/R-080/R-081）：任何写操作都有 change_log；输出排序固定、可复跑；结束核对恒等式。

完整规则清单见 `docs/RULES.md`，字段字典见 `docs/FIELDS.md`，单位表与换算口径见 `docs/UNITS.md`。

## 硬约束（执行时不得违反）

- **原始值不改写**：`value_raw`、`unit_raw`、`temperature_raw` 永远保留原串；换算只写 `value_canonical`、`temperature_K`、`pressure_MPa` 等派生列。
- **不插补**：缺失就是缺失，不允许用 0、均值或上一行填充。
- **不裁剪**：越界只标记 `out_of_range`，不截断、不置空。
- **不猜单位/指标**：单位无法解析或指标未识别时保留原文并进 `pending_review`。
- **不静默删除**：重复行进 `duplicates.csv`，不合并到看不见。

## 异常处理

| 情况 | 行为 |
|---|---|
| `case.json` 里找不到记录数组 | `status=failed`、`reason=no_records`、退出码 3，不产出任何记录 |
| 列名是没见过的语言/写法 | 该列进 `field_mapping.unmapped`，值进 `extras`，其余流程照常 |
| 单位不在表中 | `conversion_status=unparsed_unit`，原值保留，进待确认 |
| 单位量纲与指标不符 | `conversion_status=dimension_mismatch`，不换算，进待确认 |
| 数值同时出现多个数字且无区间语义 | `value_status=ambiguous`，进待确认 |
| 同指标同值但条件不同 | 不合并，标 `same_property_different_condition=1` |
| 条件字段全缺 | 按“不同条件”保守处理，`condition_missing=1` |

## 自查清单（交付前跑一遍）

1. `result.json` 存在且 `case_id` 与输入一致。
2. `self_check.identity_holds == true`；否则说明有行丢失。
3. `clean_table.csv` 行数 = `summary.n_primary`。
4. 随机抽 3 行 `change_log`，都能在 `clean_table.csv`/`duplicates.csv` 里找到同一 `record_id`，且 `rule_id` 在 `docs/RULES.md` 中存在。
5. `pending_review.csv` 的每一行都有 `reason` 与 `rule_id`，没有空原因。
6. 同输入复跑一次，`clean_table.csv` 的 sha256 不变。

## 最小调用示例

见 `examples/EXAMPLE.md`（输入 `examples/sample_case.json`，输出在 `examples/sample_output/`）。示例数据是**合成的演示数据**，仅用于说明接口与输出格式，不是任何正式测试案例，也不是真实论文数据。

## 版本与维护

- 版本 1.2.0：规则库 31 条、可识别指标 38 类、单位表 80+ 基础单位与 10 个 SI 前缀。
- 换一批数据只需改 `resources/fields.json`（列名别名）与 `resources/materials.json`（物质同义词）；新增指标在 `resources/properties.json` 增加一条即可，无需改代码。
- 规则改动必须同步 `docs/RULES.md` 与版本号；历史输出不追溯改写。
