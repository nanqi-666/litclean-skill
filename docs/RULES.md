# 规则库（Rule Library）

版本 `1.2.0`。规则按 priority 从小到大执行；同一字段命中第一条即停止，后续规则不再改写该字段。任何写操作都必须在 `change_log.csv` 留下 `rule_id` 与 `evidence`。

> 本文件由 `scripts/render_docs.py` 从 `resources/rules.json` 生成，请勿手改；改规则请改 JSON 后重跑。

| Rule ID | 名称 | 优先级 | 作用域 | 触发条件 | 动作 | 失效情形 |
|---|---|---|---|---|---|---|
| `R-001` | 字段别名映射 | 10 | column | 列名（小写、去空格与标点后）命中 fields.json.synonyms | 映射到规范字段；原始列名写入 field_mapping.mapped[raw]=canonical | 同一原始列名可映射到多个规范字段时应取更具体者并在 field_mapping.ambiguous 记录 |
| `R-002` | 未映射列隔离 | 20 | column | 列名未命中任何别名 | 原样保留在 extras，列入 field_mapping.unmapped，不丢弃、不改名 | 不允许静默删列 |
| `R-003` | DOI 规范化 | 30 | doi | doi 非空 | 小写、去空白、去 https://doi.org/ / http://dx.doi.org/ 前缀、去末尾句点 | 形如 10.xxxx/... 之外的字符串标记 invalid_doi，不丢弃 |
| `R-004` | 行身份保持 | 30 | record_id | 存在 record_id 列 | 逐字保留，作为所有输出与变更记录的锚点 | 缺列时按输入顺序生成 row-0001 形式并在 uncertainty 说明是生成值 |
| `R-010` | 数值解析 | 40 | value | value_raw 含数字 | 支持小数点/逗号小数、千分位、科学计数（1.2e3、1.2x10^3）、Unicode 负号与短横线 | 解析出多个不同数字且无区间语义时置 pending |
| `R-011` | 区间解析 | 41 | value | value_raw 形如 a-b / a to b / a~b 且两侧均为数字 | value_low=a, value_high=b, value_op=range；value_num 置空，不取中点 | 负号与连接号歧义（如 -5--3）按带符号数字优先解析 |
| `R-012` | 不确定度解析 | 42 | value | value_raw 含 ± 或括号内小数（12.3(4)） | value_num 取中心值，value_sd 取不确定度，value_uncertainty_type=unknown（除非原文写明 SD/SE/CI） | 不得把不确定度当中心值，也不得默认其为标准差 |
| `R-013` | 比较算子解析 | 43 | value | value_raw 含 < <= > >= ~ ≈ | 写入 value_op，数值部分写入 value_num（界限值），不做插值 | 算子与区间同时出现时置 pending |
| `R-014` | 缺失标记识别 | 44 | value | value_raw 属于 n.d./n.a./N/A/-/—/未报告/not reported | value 全部置空，missing_reason 记录原文，绝不插补 | 禁止用 0 或均值替代 |
| `R-020` | 单位书写归一 | 50 | unit | unit_raw 非空 | 统一 micro 符号 μ→u、times/×→*、中点·→*、去多余空格、统一大小写 | 归一后的字符串写入 unit_normalized，原串保留 |
| `R-021` | 数量级前缀展开 | 51 | unit | 单位分量带 SI 前缀（k/M/m/u/n/p 等） | 把前缀并入换算系数并在 conversion_formula 写明（如 mS/cm = 1e-3 S / 1e-2 m） | 前缀与单位名歧义（m 既可为 meter 又可为 milli）时优先整体表匹配 |
| `R-022` | 复合单位维度校验 | 52 | unit | 单位为乘除复合式（W/(m*K)、mA/cm^2） | 解析为量纲向量，与指标的目标量纲比较；一致才换算 | 量纲不一致 → 不换算，置 pending 并写 reason=dimension_mismatch |
| `R-023` | 仿射温度换算 | 53 | unit | 单位为 C/℃/F 且目标量纲为温度 | T[K]=T[C]+273.15 或 (T[F]+459.67)*5/9，公式写入 conversion_formula | 摄氏/华氏不得当作纯比例单位处理 |
| `R-024` | 规范单位换算 | 54 | unit | 量纲一致且目标单位已知 | value_canonical = value * factor，factor 与公式逐行记录；原始值与原始单位不改动 | 换算后超出 plausible_range 只标记不裁剪 |
| `R-025` | 不可换算处置 | 55 | unit | 单位缺失、无法解析或量纲不匹配 | 保留原值与原单位，conversion_status ∈ {no_unit, unparsed_unit, dimension_mismatch}，进 pending_review | 禁止猜测单位 |
| `R-030` | 指标别名映射 | 60 | property | property_raw 命中 properties.json.aliases（含中文与符号） | 写入 property_key / property_label / quantity_kind | 命中多个指标时取最长别名并记 ambiguous_property |
| `R-031` | 指标未知处置 | 61 | property | 未命中任何别名 | property_key=null，保留原文，进 pending_review（reason=unknown_property） | 不得套用最相近的指标 |
| `R-032` | 量纲反推 | 62 | property | 指标未知但单位可解析 | 仅记录 unit_dimension，供人工确认，不自动绑定指标 | 不得据此换算 |
| `R-040` | 化学式规范化 | 70 | material | material_raw 含化学式形态 | Unicode 下标→数字、去空格与电荷标记、元素首字母大写 | 非化学式（商品名、缩写）走同义词表 |
| `R-041` | 物质同义词归一 | 71 | material | material_raw 命中 materials.json.synonyms | 映射到规范名与判定键 | 同义词表冲突时以最长匹配为准并记 conflict |
| `R-042` | 物质判定键 | 72 | material | 已得到规范名或化学式 | chemical_formula 形态用去空格化学式，否则用规范化名称 slug，作为去重键的一部分 | 无法判定时用整串原文，不允许回退到空键 |
| `R-050` | 完全重复检测 | 80 | dedupe | 两条记录 (paper, material_key, property_key, value_canonical, unit_canonical, condition_key) 全等，且来源定位相同 | 保留信息更全的一条（并列时保留 record_id 最小者），另一条 row_status=exact_duplicate 并写 merged_into | 只在 clean_table 保留主记录，重复记录仍完整保存在 duplicates.csv |
| `R-051` | 跨来源重复/版本变体 | 81 | dedupe | 同上但来源定位（page/table/extraction_tool）不同 | row_status=cross_source_duplicate，合并建议写入 merge_suggestions，待人工确认 | 不得自动删除，避免把两次独立抽取当一条 |
| `R-052` | 不同条件防误并 | 82 | dedupe | paper+material+property 相同但条件（温度/压力/方法/形态/掺杂）不同 | 不合并，标记 same_property_different_condition=1 | 条件缺省时按“不同条件”处理（保守），并记 condition_missing |
| `R-060` | 关键字段缺失 | 90 | quality | critical_fields 任一为空 | 行保留，row_status=incomplete，进 pending_review 并写明缺哪个字段 | 不得因缺字段删行 |
| `R-061` | 越界提示 | 91 | quality | value_canonical 超出 properties.range | flag=out_of_range，保留原值，进 pending_review（可能是单位错或量级错） | 不得裁剪、不得置空 |
| `R-062` | 行内字段冲突 | 92 | quality | 同一行出现互斥信息（如单位与指标量纲不符、value_raw 与 value_num 不一致） | flag=row_conflict，进 pending_review | 不得择一保留而不说明 |
| `R-063` | 单位-指标一致性 | 93 | quality | 指标已知但单位量纲与其 target 量纲不符 | 不换算，flag=dimension_mismatch，进 pending_review | 严禁强行套用换算系数 |
| `R-070` | 变更留痕 | 100 | audit | 任何字段被规范化、换算、合并、补全或标记 | 写一条 change_log：record_id, field, before, after, rule_id, formula, evidence | 无 rule_id 或无 evidence 的变更不得写入输出 |
| `R-071` | 证据回指 | 101 | audit | 任意输出行 | evidence 必须能回指输入文件、行号、原始定位字段（page/table/section/quote） | 定位缺失时写 locator_status=missing 并在不确定项中列出 |
| `R-080` | 确定性输出 | 110 | runtime | 重复运行同一输入 | 输出顺序按 (paper_key, material_key, property_key, record_id) 排序；不使用随机数与时间戳作为排序键 | 两跑不一致视为缺陷 |
| `R-081` | 自检计数 | 111 | runtime | 每次运行结束 | 核对 n_input = n_primary + n_duplicate + n_incomplete_excluded 等恒等式，写入 self_check | 恒等式不成立时 status=partial 并写明差额 |
| `R-090` | 空表处置 | 120 | runtime | 输入中没有可识别的记录数组 | status=failed，reason=no_records，不生成任何合成数据 | 禁止编造记录 |

## 规则优先级为什么这样排

1. **先身份后内容**：行身份（R-004）与列映射（R-001）必须最先确定，否则后续证据无法回指。
2. **先解析后换算**：数值语义（区间/±/算子）没定下来就换算，会把区间算成一个点。
3. **先量纲后数值**：量纲不一致时任何系数都是错的，因此 R-022/R-063 在 R-024 之前拦截。
4. **先去重后统计**：重复行不先标记，覆盖率与均值都会被重复计数污染。
5. **留痕贯穿全程**：R-070/R-071 不是最后一步，而是每次写操作的准入条件。
