# 最小调用示例（EXAMPLE）

> 本目录下的数据是**合成的演示数据**，只用于说明输入输出形态。它不是任何正式测试案例，也不是真实论文数据；
> 示例里的数值与文献信息不对应任何真实文献。

## 1. 输入

`examples/sample_case.json`：18 条记录，覆盖了实际清洗时最常遇到的 8 类脏数据：

| 类型 | 例子 | 期望行为 |
|---|---|---|
| 跨来源重复 | `LiFePO4` 比容量 158 mAh/g 被两个抽取工具各抽一次（`mAh g-1` / `mAh/g`，25 °C / 298 K） | 判为完全重复，保留信息更全的一条，另一条进 `duplicates.csv` |
| 条件不同不能合并 | 同一篇论文 60 °C 下的另一组 158 mAh/g | 不合并，标 `same_property_different_condition=1` |
| 欧式小数 | `3,2` eV | 解析为 3.2 |
| 不确定度 | `3.20 ± 0.05` eV | 中心值 3.20，`value_sd=0.05`，不把 ±0.05 当中心值 |
| 科学计数 + 前缀 | `1.2 × 10^3` mS/cm | 换算为 1.2 S/cm |
| 算子 | `<0.01` S/cm | `value_op="<"`，值 0.01，不插值 |
| 区间 | `180-220` GPa | `value_low/high`，不取中点 |
| 未知/缺失 | `n.d.`、`foo` 单位、未收录指标 | 进 `pending_review.csv`，不猜 |

## 2. 调用

```bash
python3 scripts/litclean.py --input examples/sample_case.json --out examples/sample_output
```

## 3. 输出（节选）

`examples/sample_output/result.json` 的摘要：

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

`clean_table.csv` 的一行（已按列裁剪，实际文件列更全）：

| record_id | material_name | property_key | value_raw | unit_raw | value_canonical | unit_canonical | row_status |
|---|---|---|---|---|---|---|---|
| r006 | ZnO | electrical_conductivity | 1.2 × 10^3 | mS/cm | 1.2 | S/cm | ok |

对应的 `change_log.csv` 行：

| record_id | field | before | after | rule_id | formula |
|---|---|---|---|---|---|
| r006 | value_canonical | 1.2 × 10^3 mS/cm | 1.2 S/cm | R-024 | x 0.001 -> S/cm |

（真实输出里 `before/after` 为原串与规范串的完整形式，`evidence` 列会带页码与表号。）

## 4. 复跑

同一条命令再跑一次到 `examples/sample_output_rerun`，`clean_table.csv` 的 sha256 应与第一次完全一致。
