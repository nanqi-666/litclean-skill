# 文献抽取数据清洗报告

- 案例：`EXAMPLE-DEMO-001`
- 输入：`sample_case.json`（18 条记录）
- 输出主表：15 行；重复行：3；待确认项：1；变更记录：29 条

## 1. 口径

原始 `value_raw`/`unit_raw`/`temperature_raw` 全部保留；换算结果只写入 `value_canonical` 等派生列，并逐行记录换算系数与公式。任何无法确认的单位或指标进入 `pending_review.csv`，不插补、不裁剪。

## 2. 字段映射

已映射 23 列：`row_id`→`record_id`、`文献标识`→`paper_id`、`标题`→`title`、`年份`→`year`、`材料`→`material_raw`、`指标`→`property_raw`、`数值`→`value_raw`、`单位`→`unit_raw`、`温度`→`temperature_raw`、`页码`→`page`、`表号`→`table`、`原文`→`quote`

## 3. 待确认（按原因）

- `missing_value`：1 条

## 4. 抽样复核线索

- `r009` Fe2O3 / thermal_conductivity：12.5 W m-1 K-1 → 12.5 W/(m*K)（x 1  ->  W/(m*K)）
- `r008` Fe2O3 / youngs_modulus：180-220 GPa → — GPa（x 1  ->  GPa）
- `r013` graphene / sheet_resistance：350 ohm/sq → 350 ohm/sq（x 1  ->  ohm/sq）
- `r015` graphene / transmittance：91% % → 91 %（x 1  ->  %）
- `r001` LiFePO4 / specific_capacity：158 mAh g-1 → 158 mAh/g（x 1  ->  mAh/g）

## 5. 限制

本报告只描述结构化记录的清洗与换算，不重新抽取原文，也不判断实验结论。`pending_review.csv` 中的条目必须由人工确认后才能进入统计。
