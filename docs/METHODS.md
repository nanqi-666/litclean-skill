# 使用与方法说明（METHODS）

## 1. 它是怎么工作的

`litclean` 是一条固定顺序的流水线，每一步都有 Rule ID（见 `docs/RULES.md`），输入输出都可单独核对：

```
输入记录
  → 定位记录数组 + 行身份(R-004)
  → 列名别名映射(R-001/R-002)
  → 数值语义解析(R-010~R-014)         value_raw → value_num / value_low/high / value_sd / value_op
  → 单位归一与量纲解析(R-020~R-025)    unit_raw → 量纲向量 + 换算系数
  → 换算到指标规范单位(R-024/R-063)    value_canonical / temperature_K / pressure_MPa（原始值不动）
  → 物质归一(R-040~R-042)              material_name / material_key
  → 去重与版本变体(R-050~R-052)        row_status / merged_into / merge_suggestions
  → 质量标记(R-060~R-063)              row_status=incomplete / flag / pending_review
  → 留痕与自检(R-070/R-071/R-080/R-081) change_log / self_check / artifacts
```

关键设计取舍：

1. **判定键可解释**：去重键是 `(论文, 物质键, 指标键, 规范值, 规范单位, 条件键)` 六元组，任何人都能复算；
   条件键里温度按 3 位有效数字、压力按 3 位有效数字比较，避免“25 °C vs 298 K”被当成两个实验。
2. **条件缺失按“不同”处理**：宁可漏合并，也不把两次不同实验并成一条（R-052）。
3. **合并只给建议**：来源定位相同的完全重复才自动标 `exact_duplicate`；来源不同的标 `cross_source_duplicate`
   并写入 `merge_suggestions`，由人确认（R-050/R-051）。
4. **合并会带回信息**：主记录缺失的 DOI、页码、表号、原文片段、不确定度会从重复行补入，并逐项记 change_log。

## 2. 一次完整调用

```bash
# 目录结构（提交目录）
# SKILL.md  scripts/litclean.py  resources/*.json  docs/*.md  examples/

python3 scripts/litclean.py --input /input/case.json --out /app/output
```

运行后会打印摘要（JSON）：

```json
{
  "status": "success",
  "case_id": "EXAMPLE-DEMO-001",
  "n_input": 18,
  "n_primary": 15,
  "n_duplicates": 3,
  "n_pending": 1,
  "n_changes": 29,
  "self_check": true
}
```

（以上数字来自 `examples/sample_case.json` 的示例运行，仅用于说明输出形态。）

## 3. 输入形态与适配

| 输入 | 说明 |
|---|---|
| `case.json`（记录数组在任意层级） | 递归查找元素为字典、且元素内不再嵌套列表/字典的数组；多表合并，逐行记 `source_table` |
| `case.json`（`tables[].rows` 形态） | 每个表分别识别，`source_table` 记为 `...tables[0].rows` |
| `.jsonl` | 一行一条记录 |
| `.csv` / `.tsv` | 首行为表头；自动识别 UTF-8 BOM |
| `.xlsx` | 需要 `openpyxl`；每个 sheet 视为一张表 |

列名可以是中文、英文或混写。换一批数据时优先改 `resources/fields.json` 的 `synonyms`，
而不是改代码；物质同义词改 `resources/materials.json`；新增指标改 `resources/properties.json`。

## 4. 输出怎么读

- `clean_table.csv`：主记录，一行一个可统计观测。列 `row_status` 只可能是 `ok` / `incomplete`；
  重复行不在这里，在 `duplicates.csv`。
- `change_log.csv`：每行一次改写。`formula` 列写换算系数或合并来源，`rule_id` 指向规则库。
- `pending_review.csv`：人工接管清单。`reason` 取值固定：`missing_value`、`ambiguous_value`、
  `missing_unit`、`unparsed_unit`、`dimension_mismatch`、`unknown_property`、`unknown_material`、
  `missing_critical_field`、`out_of_range`。
- `result.json`：把以上内容结构化，另含 `summary`、`self_check`、`uncertainty`、`limitations`。

## 5. 适用场景与边界

适用：材料/能源/器件类论文的抽取记录清洗；跨抽取工具合并；投稿前的数据表规范化；给统计与绘图准备输入。

不适用（必须说明而不是硬做）：
- 从 PDF 重新抽取字段（本 Skill 不解析 PDF）。
- 判断实验结论对错、做 meta 分析或统计检验。
- 单位表未覆盖的冷门量纲（会进 `pending_review`，不会猜）。

## 6. 失败处理

| 现象 | 处置 |
|---|---|
| 退出码 3 / `status=failed` | 输入中没有记录数组；检查 `case.json` 结构，不要补造数据 |
| `self_check.identity_holds=false` | 说明有行在流程中丢失，属缺陷；回滚该次输出并报告 |
| `pending_review` 比例过高（>30%） | 多半是列名或指标词表不匹配；先看 `field_mapping.unmapped`，补 `fields.json` 后重跑 |
| 单位大面积 `unparsed_unit` | 检查 `unit_raw` 是否带中文说明或括号注释；必要时在 `units.json` 增加别名 |
| `dimension_mismatch` 集中出现 | 可能是指标映射错（例如把“热导率”映射成了“电导率”），核对 `property_key` |

## 7. 自查方法

```bash
# 1) 结构自检：恒等式、计数、artifacts 哈希
python3 -c "import json;r=json.load(open('output/result.json',encoding='utf-8'));print(r['status'], r['self_check'])"

# 2) 确定性：同输入跑两次，比较清洗表哈希
python3 scripts/litclean.py --input /input/case.json --out out_a >/dev/null
python3 scripts/litclean.py --input /input/case.json --out out_b >/dev/null
sha256sum out_a/clean_table.csv out_b/clean_table.csv

# 3) 规则覆盖：change_log 里的 rule_id 是否都在规则库
python3 -c "import json,csv;rules={r['id'] for r in json.load(open('resources/rules.json'))['rules']};used={row['rule_id'] for row in csv.DictReader(open('output/change_log.csv',encoding='utf-8-sig'))};print('unknown rules:', used-rules)"
```

## 8. 复现与版本

- 纯标准库、无网络、无随机数；输出按 `(material_key, property_key, value_canonical, record_id)` 排序。
- 结果里记录输入文件 sha256 与每个产物的 sha256（`result.json.artifacts`），可判断两次运行是否同一份数据。
- 规则与词表变更必须提升 `resources/*.json` 的 `version` 并同步本文件；历史输出不追溯改写。
