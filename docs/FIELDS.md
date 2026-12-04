# 字段字典（Field Dictionary）

版本 `1.2.0`。原始列名按“精确 → 去空格/标点 → 子串”三级匹配规范字段；未命中列原样保留在 `extras`。

> 本文件由 `scripts/render_docs.py` 生成。

## 规范字段

| 字段 | 中文 | 类型 | 说明 |
|---|---|---|---|
| `record_id` | 行号/记录号 | string | 输入行身份，清洗后保持不变，用于回指输入行 |
| `paper_id` | 文献标识 | string | DOI/标题哈希/内部编号，是可追溯的主键 |
| `doi` | DOI | string | 统一小写、去 https://doi.org/ 前缀 |
| `title` | 文献标题 | string |  |
| `year` | 年份 | int |  |
| `journal` | 期刊 | string |  |
| `authors` | 作者 | string |  |
| `material_raw` | 物质原始写法 | string |  |
| `material_name` | 物质规范名 | string | 同义词归一后的名称 |
| `material_key` | 物质判定键 | string | 化学式规范化后的键，用于去重与合并 |
| `formula` | 化学式 | string | 下标还原为普通字符，去空格 |
| `property_raw` | 指标原始写法 | string |  |
| `property_key` | 指标规范键 | string |  |
| `property_label` | 指标中文名 | string |  |
| `quantity_kind` | 量纲类别 | string |  |
| `value_raw` | 数值原始写法 | string |  |
| `value_num` | 数值 | float |  |
| `value_low` | 区间下限 | float |  |
| `value_high` | 区间上限 | float |  |
| `value_sd` | 不确定度 | float | ± 后的数值，含义由 value_uncertainty_type 说明 |
| `value_uncertainty_type` | 不确定度语义 | string | sd/se/ci95/range/unknown |
| `value_op` | 比较算子 | string | eq / approx / lt / gt / range |
| `unit_raw` | 单位原始写法 | string |  |
| `unit_canonical` | 规范单位 | string |  |
| `value_canonical` | 规范数值 | float |  |
| `conversion_factor` | 换算系数 | float |  |
| `conversion_formula` | 换算公式 | string |  |
| `temperature_raw` | 条件温度原文 | string |  |
| `temperature_K` | 条件温度(K) | float |  |
| `pressure_raw` | 条件压力原文 | string |  |
| `pressure_MPa` | 条件压力(MPa) | float |  |
| `atmosphere` | 气氛 | string |  |
| `method` | 方法/工艺 | string |  |
| `sample_form` | 样品形态 | string |  |
| `dopant` | 掺杂 | string |  |
| `page` | 页码 | string |  |
| `section` | 章节 | string |  |
| `table` | 表号 | string |  |
| `figure` | 图号 | string |  |
| `quote` | 原文片段 | string |  |
| `extraction_tool` | 抽取工具 | string |  |

## 别名表（节选，完整见 resources/fields.json）

- `record_id` ← `id`、`row_id`、`row`、`rowid`、`no`、`index`、`idx`、`编号`、`序号`、`行号`、`记录号`、`行标识`、`row_identity`、`line_id`
- `paper_id` ← `paper`、`paperid`、`paper_key`、`doc_id`、`document_id`、`文献id`、`文献编号`、`文献标识`、`文章id`、`record_source`、`source_id`
- `doi` ← `doi`、`doi_id`、`digital_object_identifier`、`doi号`
- `title` ← `title`、`paper_title`、`article_title`、`标题`、`题目`、`文献标题`、`论文标题`
- `year` ← `year`、`pub_year`、`publication_year`、`py`、`年份`、`发表年份`、`出版年`
- `journal` ← `journal`、`source`、`venue`、`publication`、`期刊`、`来源期刊`、`刊物`
- `authors` ← `authors`、`author`、`author_list`、`作者`、`作者列表`
- `material_raw` ← `material`、`materials`、`substance`、`sample`、`compound`、`material_name_raw`、`材料`、`物质`、`样品`、`化合物`、`材质`、`材料名称`
- `formula` ← `formula`、`chemical_formula`、`chem_formula`、`化学式`、`分子式`
- `property_raw` ← `property`、`metric`、`parameter`、`quantity`、`prop`、`指标`、`性质`、`性能`、`参数`、`物理量`、`测量项`
- `value_raw` ← `value`、`val`、`measurement`、`measured_value`、`数值`、`测量值`、`值`、`结果值`、`数据`
- `unit_raw` ← `unit`、`units`、`uom`、`单位`、`计量单位`
- `temperature_raw` ← `temperature`、`temp`、`t`、`test_temperature`、`annealing_temperature`、`温度`、`测试温度`、`退火温度`
- `pressure_raw` ← `pressure`、`press`、`p`、`压力`、`压强`
- `atmosphere` ← `atmosphere`、`ambient`、`gas`、`气氛`、`环境`、`气体`
- `method` ← `method`、`process`、`synthesis`、`technique`、`preparation`、`方法`、`工艺`、`制备方法`、`合成方法`
- `sample_form` ← `form`、`sample_form`、`shape`、`形态`、`样品形态`
- `dopant` ← `dopant`、`doping`、`掺杂`、`掺杂元素`
- `page` ← `page`、`pages`、`p.`、`页码`、`页`
- `section` ← `section`、`sec`、`章节`、`小节`
- `table` ← `table`、`tab`、`table_id`、`表`、`表格`、`表号`
- `figure` ← `figure`、`fig`、`figure_id`、`图`、`图号`
- `quote` ← `quote`、`sentence`、`context`、`evidence`、`原文`、`原句`、`证据句`、`上下文`
- `extraction_tool` ← `tool`、`extractor`、`extraction_tool`、`parser`、`抽取工具`、`抽取器`
- `notes` ← `note`、`notes`、`comment`、`remark`、`备注`、`说明`、`注释`

## 关键字段

`paper_id`、`material_raw`、`property_raw`、`value_raw` 缺失时该行标 `incomplete` 并进入待确认清单；若整批数据都没有该列，则只记一次全局说明，不逐行刷屏。
