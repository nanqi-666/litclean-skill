#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从 resources/*.json 生成 docs/RULES.md、docs/FIELDS.md、docs/UNITS.md，保证文档与配置一致。

用法: python3 scripts/render_docs.py [--docs docs]
"""
import argparse
import io
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
RES = os.path.join(ROOT, "resources")


def load(name):
    with io.open(os.path.join(RES, name), "r", encoding="utf-8") as fh:
        return json.load(fh)


def render_rules():
    data = load("rules.json")
    lines = ["# 规则库（Rule Library）", "",
             "版本 `%s`。规则按 priority 从小到大执行；同一字段命中第一条即停止，后续规则不再改写该字段。"
             "任何写操作都必须在 `change_log.csv` 留下 `rule_id` 与 `evidence`。" % data["version"], "",
             "> 本文件由 `scripts/render_docs.py` 从 `resources/rules.json` 生成，请勿手改；改规则请改 JSON 后重跑。", "",
             "| Rule ID | 名称 | 优先级 | 作用域 | 触发条件 | 动作 | 失效情形 |",
             "|---|---|---|---|---|---|---|"]
    for rule in sorted(data["rules"], key=lambda r: r["priority"]):
        lines.append("| `%s` | %s | %d | %s | %s | %s | %s |" % (
            rule["id"], rule["name"], rule["priority"], rule["scope"],
            rule["when"], rule["action"], rule["failure"]))
    lines.append("")
    lines.append("## 规则优先级为什么这样排")
    lines.append("")
    lines.append("1. **先身份后内容**：行身份（R-004）与列映射（R-001）必须最先确定，否则后续证据无法回指。")
    lines.append("2. **先解析后换算**：数值语义（区间/±/算子）没定下来就换算，会把区间算成一个点。")
    lines.append("3. **先量纲后数值**：量纲不一致时任何系数都是错的，因此 R-022/R-063 在 R-024 之前拦截。")
    lines.append("4. **先去重后统计**：重复行不先标记，覆盖率与均值都会被重复计数污染。")
    lines.append("5. **留痕贯穿全程**：R-070/R-071 不是最后一步，而是每次写操作的准入条件。")
    return "\n".join(lines) + "\n"


def render_fields():
    data = load("fields.json")
    lines = ["# 字段字典（Field Dictionary）", "",
             "版本 `%s`。原始列名按“精确 → 去空格/标点 → 子串”三级匹配规范字段；未命中列原样保留在 `extras`。" % data["version"], "",
             "> 本文件由 `scripts/render_docs.py` 生成。", "",
             "## 规范字段", "",
             "| 字段 | 中文 | 类型 | 说明 |", "|---|---|---|---|"]
    for name, spec in data["canonical_fields"].items():
        lines.append("| `%s` | %s | %s | %s |" % (name, spec.get("cn", ""), spec.get("dtype", ""), spec.get("desc", "")))
    lines.append("")
    lines.append("## 别名表（节选，完整见 resources/fields.json）")
    lines.append("")
    for name, aliases in data["synonyms"].items():
        lines.append("- `%s` ← %s" % (name, "、".join("`%s`" % a for a in aliases)))
    lines.append("")
    lines.append("## 关键字段")
    lines.append("")
    lines.append("`%s` 缺失时该行标 `incomplete` 并进入待确认清单；若整批数据都没有该列，则只记一次全局说明，不逐行刷屏。"
                 % "`、`".join(data["critical_fields"]))
    return "\n".join(lines) + "\n"


def render_units():
    data = load("units.json")
    props = load("properties.json")
    lines = ["# 单位表与换算口径（Units）", "",
             "版本 `%s`。单位先归一书写（μ→u、·/×→*、上标→^n、空格→乘号），再按量纲解析。" % data["version"], "",
             "> 本文件由 `scripts/render_docs.py` 生成。", "",
             "## SI 前缀", "",
             "| 前缀 | 倍数 |", "|---|---|"]
    for prefix, factor in sorted(data["prefixes"].items(), key=lambda kv: kv[1]):
        lines.append("| `%s` | %g |" % (prefix, factor))
    lines.append("")
    lines.append("## 仿射单位（温度）")
    lines.append("")
    lines.append("| 单位 | 公式 |")
    lines.append("|---|---|")
    for unit, spec in data["affine_units"].items():
        lines.append("| `%s` | `%s` |" % (unit, spec["formula"]))
    lines.append("")
    lines.append("## 复合单位示例")
    lines.append("")
    lines.append("`W m-1 K-1` → `W*m^-1*K^-1` → 量纲 `M1 L1 T-3 K-1`；`mS/cm` → 前缀 m + S 除以 cm → 与 `S/cm` 同量纲，系数 1；"
                 "`mAh g-1` → `mAh*g^-1`，其中 `Ah` 按 3600 C 计。")
    lines.append("")
    lines.append("## 指标 → 量纲类别 → 规范单位")
    lines.append("")
    lines.append("| 指标键 | 中文 | 量纲类别 | 规范单位 | 合理区间（仅提示，不裁剪） |")
    lines.append("|---|---|---|---|---|")
    for key, spec in props["properties"].items():
        lines.append("| `%s` | %s | %s | `%s` | %s |" % (
            key, spec.get("label", ""), spec.get("kind", ""), spec.get("unit", ""),
            "–".join("%g" % v for v in spec.get("range", []))))
    lines.append("")
    lines.append("## 量纲类别")
    lines.append("")
    lines.append("| 类别 | 规范单位 |")
    lines.append("|---|---|")
    for kind, spec in props["kinds"].items():
        lines.append("| `%s` | `%s` |" % (kind, spec.get("canonical")))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--docs", default=os.path.join(ROOT, "docs"))
    args = parser.parse_args()
    os.makedirs(args.docs, exist_ok=True)
    for name, text in (("RULES.md", render_rules()), ("FIELDS.md", render_fields()), ("UNITS.md", render_units())):
        path = os.path.join(args.docs, name)
        with io.open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        print("wrote %s (%d bytes)" % (path, len(text.encode("utf-8"))))


if __name__ == "__main__":
    main()
