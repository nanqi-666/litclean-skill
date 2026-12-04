# litclean — 文献抽取记录清洗与标准化

把从论文里抽出来的表格记录，变成**可统计、可追溯、可复核**的数据表。
面向材料/能源/器件类文献的抽取结果：同一指标有多种写法、同一物质有多个别名、同一篇论文被多个工具重复抽取，
还有区间、±、`<`/`>`、科学计数、欧式小数、复合单位、缺失标记混在一起。

本仓库是一个可直接安装的 **Skill**：`SKILL.md` 定义触发条件与硬约束，`scripts/litclean.py` 是端到端流水线，
`resources/*.json` 是可替换的规则库、字段字典、单位表与物质同义词表，`docs/` 是由配置生成的说明文档。

## 为什么不是“让模型逐行改写”

逐行改写无法回答三个问题：改了什么、依据什么、能否复现。本项目的做法是把判断压进规则与代码：

- **原始值不改写**：`value_raw` / `unit_raw` / `temperature_raw` 逐字保留，换算只写 `value_canonical`、`temperature_K`、`pressure_MPa` 等派生列。
- **每次改写都留痕**：`change_log.csv` 每条含 `record_id`、`field`、`before`、`after`、`rule_id`、`formula`、`evidence`。
- **不敢确认的不猜**：单位无法解析、量纲不符、指标未识别、数值歧义，一律进 `pending_review.csv`，不插补、不裁剪。
- **去重可复算**：判定键是 `(论文, 物质键, 指标键, 规范值, 规范单位, 条件键)` 六元组；条件不同不合并，来源不同只给合并建议。
- **确定性**：纯标准库、无随机数、排序固定；同输入复跑 `clean_table.csv` 的 sha256 不变。

## 快速开始

```bash
python3 scripts/litclean.py --input examples/sample_case.json --out examples/sample_output
python3 scripts/selftest.py        # 自检：恒等式、确定性、规则可追溯、空输入不编造
python3 scripts/render_docs.py     # 从 resources/*.json 重新生成 docs/RULES|FIELDS|UNITS.md
```

退出码：`0` 成功 / `2` 部分成功 / `3` 无可识别记录（不生成任何记录）。

## 输出

| 文件 | 说明 |
|---|---|
| `result.json` | 结构化主结果：`case_id`、`status`、`summary`、`self_check`、`clean_table`、`duplicates`、`change_log`、`merge_suggestions`、`pending_review`、`artifacts`、`uncertainty`、`limitations` |
| `clean_table.csv` | 可统计主表（UTF-8-SIG） |
| `duplicates.csv` | 重复/版本变体行，保留原值 |
| `change_log.csv` | 行级变更记录 |
| `pending_review.csv` | 待人工确认清单 |
| `field_mapping.json` | 列名映射与未映射列 |
| `report.md` | 人读版报告 |

## 目录结构

```
SKILL.md                  Skill 定义：触发条件、调用方式、硬约束、异常处理、自查清单
scripts/litclean.py       主流水线（纯标准库）
scripts/render_docs.py    文档生成（规则/字段/单位与配置同源）
scripts/selftest.py       自检套件
resources/rules.json      31 条规则：ID、优先级、触发条件、动作、失效情形
resources/fields.json     规范字段、中英文别名、关键字段
resources/properties.json 38 类指标：中文名、量纲类别、规范单位、合理区间
resources/units.json      基础单位、SI 前缀、仿射单位（温度）、复合单位别名
resources/materials.json  物质同义词（化学式 ↔ 中文名 ↔ 商品名）
docs/                     RULES / FIELDS / UNITS / METHODS
examples/                 合成示例输入、示例输出、示例说明（非真实数据）
tests/                    固定夹具（嵌套表、中文表头、空输入）
```

## 覆盖的脏数据形态

欧式小数（`3,2`）、千分位（`1,234`）、科学计数（`1.2 × 10^3`、`1.2e3`）、区间（`180-220`）、
不确定度（`3.20 ± 0.05`、`12.3(4)`）、算子（`<0.01`、`~5`）、缺失标记（`n.d.`、`—`、`未报告`）、
复合单位（`W m-1 K-1`、`mAh g-1`、`mS/cm`、`Ω·cm`、`mA cm-2`）、温度仿射（`25 °C`→`298.15 K`）、
物质别名（`titania`/`二氧化钛`/`TiO2`）、跨工具重复抽取、同指标不同条件、未知指标、未知单位。

## 明确不做的事

- 不解析 PDF、不重新抽取原文（只处理结构化记录）。
- 不判断论文结论对错，不做统计建模 / meta 分析。
- 单位表未覆盖的冷门量纲不会被猜成某个系数，只会进待确认清单。

## 许可

MIT，见 `LICENSE`。示例数据为合成数据，不对应任何真实文献。
