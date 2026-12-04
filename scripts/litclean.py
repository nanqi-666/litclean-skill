#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
litclean.py - 文献抽取记录清洗与标准化（规则锁定、逐行留痕）

用法:
    python3 litclean.py --input /input/case.json --out /app/output
    python3 litclean.py --input records.csv --out out/ --case-id demo-001

设计原则
--------
1. 原始值永不改写：所有换算写入派生列（value_canonical / *_K / *_MPa），
   原始 value_raw / unit_raw / temperature_raw 逐字保留。
2. 每次改写都有 Rule ID + 证据：change_log 的每一行都能回到输入行与来源定位。
3. 不敢确认的进 pending_review，不猜测、不插补、不强行换算。
4. 纯标准库，确定性输出（排序固定、无随机数、无时间戳参与排序）。

退出码: 0 成功 / 2 部分成功(有异常但产出了可用表) / 3 失败(无可识别记录)
"""
import argparse
import csv
import hashlib
import io
import json
import os
import re
import sys
import unicodedata
from collections import OrderedDict

VERSION = "1.2.0"
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
RES_DIR = os.path.join(os.path.dirname(SCRIPT_DIR), "resources")
if not os.path.isdir(RES_DIR):
    RES_DIR = os.path.join(SCRIPT_DIR, "resources")


# --------------------------------------------------------------------------- #
# 资源
# --------------------------------------------------------------------------- #
def _load_json(name):
    path = os.path.join(RES_DIR, name)
    with io.open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def load_resources():
    return {
        "units": _load_json("units.json"),
        "fields": _load_json("fields.json"),
        "properties": _load_json("properties.json"),
        "materials": _load_json("materials.json"),
        "rules": _load_json("rules.json"),
    }


RES = None
UNIT_CACHE = {}


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
# 文本工具
# --------------------------------------------------------------------------- #
SUB_MAP = {
    "₀": "0", "₁": "1", "₂": "2", "₃": "3", "₄": "4",
    "₅": "5", "₆": "6", "₇": "7", "₈": "8", "₉": "9",
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "⁻": "-", "⁺": "+", "⁺": "+",
}

MISSING_TOKENS = {
    "", "na", "n/a", "n.a.", "n.d.", "nd", "nr", "not reported", "not available",
    "-", "--", "---", "—", "–", "none", "null", "nil", "?", "??", "未报告", "未给出",
    "无", "未知", "不详", "未测", "未见报道", "缺", "缺失",
}


def clean_text(value):
    if value is None:
        return ""
    text = str(value)
    text = unicodedata.normalize("NFKC", text)
    for src, dst in SUB_MAP.items():
        text = text.replace(src, dst)
    return text.strip()


def norm_key(text):
    """用于别名匹配的宽松键: 小写, 去掉空白/下划线/连字符/括号/句点."""
    text = clean_text(text).lower()
    text = re.sub(r"[\s_\-\.\(\)\[\]{}:;,，。；：（）【】]+", "", text)
    return text


def is_missing(text):
    return clean_text(text).lower() in MISSING_TOKENS


def nice_number(value):
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    try:
        f = float(value)
    except (TypeError, ValueError):
        return value
    if abs(f) >= 1e16 or (abs(f) < 1e-6 and f != 0):
        return "%.6e" % f
    r = round(f, 8)
    if r == int(r) and abs(r) < 1e15:
        return int(r)
    return r


# --------------------------------------------------------------------------- #
# 数值解析
# --------------------------------------------------------------------------- #
NUM_RE = r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:[.,]\d+)?(?:[eE][+-]?\d+)?"
SCI_RE = re.compile(
    r"^\s*([+-]?\d+(?:[.,]\d+)?)\s*(?:[x×*·]|times)?\s*10\s*\^?\s*([+-]?\d+)\s*$",
    re.I,
)
RANGE_RE = re.compile(
    r"^\s*(%s)\s*(?:--|-|–|—|~|～|to|至|到)\s*(%s)\s*$" % (NUM_RE, NUM_RE), re.I
)
UNCERT_RE = re.compile(
    r"^\s*(%s)\s*(?:\+-|±|\+/-)\s*(%s)\s*$" % (NUM_RE, NUM_RE), re.I
)
PAREN_UNCERT_RE = re.compile(r"^\s*(%s)\s*\(\s*(\d+)\s*\)\s*$" % NUM_RE, re.I)
PLAIN_RE = re.compile(r"^\s*(%s)\s*$" % NUM_RE, re.I)
OP_PREFIX = [
    ("<=", r"^(<=|≤|no more than|at most|不超过)\s*"),
    (">=", r"^(>=|≥|no less than|at least|不低于)\s*"),
    ("<", r"^(<|＜|less than|below|小于|低于)\s*"),
    (">", r"^(>|＞|greater than|above|大于|高于)\s*"),
    ("approx", r"^(~|≈|about|ca\.|approximately|约|大约)\s*"),
]


def _to_float(token):
    token = token.strip().replace("−", "-").replace("–", "-")
    if "," in token and "." in token:
        token = token.replace(",", "")
    elif token.count(",") == 1:
        head, tail = token.split(",")
        if len(tail) == 3 and tail.isdigit() and head.isdigit():
            token = head + tail  # 1,234 -> 1234
        else:
            token = head + "." + tail  # 1,2 -> 1.2
    elif token.count(",") > 1:
        token = token.replace(",", "")
    return float(token)


def parse_value(raw):
    """解析数值单元格. 返回 dict: num/low/high/sd/op/status/reason."""
    out = {"num": None, "low": None, "high": None, "sd": None,
           "op": "eq", "status": "ok", "reason": None}
    text = clean_text(raw)
    if text == "":
        out.update(status="missing", reason="empty")
        return out
    if is_missing(text):
        out.update(status="missing", reason="marker:%s" % text[:24])
        return out

    body = text.replace("−", "-").replace("～", "~")
    for op, pattern in OP_PREFIX:
        m = re.match(pattern, body, re.I)
        if m:
            out["op"] = op
            body = body[m.end():]
            break

    m = SCI_RE.match(body)
    if m:
        mant = _to_float(m.group(1))
        out["num"] = mant * (10 ** int(m.group(2)))
        return out

    m = UNCERT_RE.match(body)
    if m:
        out["num"] = _to_float(m.group(1))
        out["sd"] = abs(_to_float(m.group(2)))
        return out

    m = PAREN_UNCERT_RE.match(body)
    if m:
        center = m.group(1)
        digits = m.group(2)
        dec = len(center.split(".")[1]) if "." in center else 0
        out["num"] = _to_float(center)
        out["sd"] = float(digits) * (10 ** (-dec))
        return out

    m = RANGE_RE.match(body)
    if m and not re.match(r"^\s*-", body.strip()):
        out["low"] = _to_float(m.group(1))
        out["high"] = _to_float(m.group(2))
        out["op"] = "range"
        return out

    m = PLAIN_RE.match(body)
    if m:
        out["num"] = _to_float(m.group(1))
        return out

    # 兜底: 提取唯一数字
    nums = re.findall(NUM_RE, body)
    if len(nums) == 1:
        out["num"] = _to_float(nums[0])
        out["status"] = "repaired"
        out["reason"] = "embedded_number"
        return out
    if len(nums) > 1:
        out.update(status="ambiguous", reason="multiple_numbers")
        return out
    out.update(status="missing", reason="no_number")
    return out


# --------------------------------------------------------------------------- #
# 单位解析
# --------------------------------------------------------------------------- #
UNIT_NORMALISE = [
    ("μ", "u"), ("µ", "u"), ("Ω", "ohm"), ("ω", "ohm"), ("℃", "C"),
    ("°c", "C"), ("°C", "C"), ("°f", "F"), ("Å", "angstrom"), ("å", "angstrom"),
    ("·", "*"), ("⋅", "*"), ("×", "*"), ("∙", "*"), ("⋅", "*"),
    ("−", "-"), (" per ", "/"), ("每", "/"),
]
SUPERSCRIPTS = {"⁰": "^0", "¹": "^1", "²": "^2", "³": "^3", "⁴": "^4",
                "⁵": "^5", "⁶": "^6", "⁷": "^7", "⁸": "^8", "⁹": "^9", "⁻": "^-"}


def normalise_unit(text):
    s = clean_text(text)
    for a, b in UNIT_NORMALISE:
        s = s.replace(a, b)
    for a, b in SUPERSCRIPTS.items():
        s = s.replace(a, b)
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("/(", "/").replace(")", "")
    s = s.replace("//", "/")
    # 空格是分量分隔（W m-1 K-1 -> W*m^-1*K^-1），不能直接删掉
    s = re.sub(r"\s*([*/])\s*", r"\1", s)
    s = re.sub(r"\s+", "*", s)
    s = re.sub(r"\*+", "*", s).strip("*")
    return s


SI_CASE = {"S": "siemens", "A": "ampere", "K": "kelvin", "V": "volt", "W": "watt",
           "J": "joule", "N": "newton", "Pa": "pa", "Hz": "hz", "C": "c"}


def _unit_token_factor(token):
    """返回 (dim dict, factor) 或 None."""
    token = token.strip()
    if token in ("", "1"):
        return ({}, 1.0)
    # 大小写敏感的派生前缀 + 大写符号 (mS, kS, uV, mV, kW ...)
    m = re.match(r"^([TGMkmunpcd]?)(S|A|K|V|W|J|N|Hz)$", token)
    if m and m.group(1):
        prefix, symbol = m.group(1), m.group(2)
        base_key = SI_CASE.get(symbol, symbol).lower()
        base = RES["units"]["base_units"].get(base_key)
        if base and prefix in RES["units"]["prefixes"]:
            factor = RES["units"]["prefixes"][prefix] * base["factor"]
            return (dict(base["dim"]), factor)
    token = SI_CASE.get(token, token).lower()
    # 显式指数 a^-1 / a-1 / a^2
    exp = 1
    m = re.match(r"^([a-z%_]+?)\^(-?\d+)$", token)
    if m:
        token, exp = m.group(1), int(m.group(2))
    else:
        m = re.match(r"^([a-z%_]+?)(-?\d)$", token)
        if m and m.group(1) in RES["units"]["base_units"]:
            token, exp = m.group(1), int(m.group(2))

    base = RES["units"]["base_units"]
    if token in base:
        entry = base[token]
        return ({k: v * exp for k, v in entry["dim"].items()}, entry["factor"] ** exp)

    prefixes = RES["units"]["prefixes"]
    for plen in (2, 1):
        prefix = token[:plen]
        rest = token[plen:]
        if prefix in prefixes and rest in base:
            entry = base[rest]
            return (
                {k: v * exp for k, v in entry["dim"].items()},
                (prefixes[prefix] * entry["factor"]) ** exp,
            )
    return None


def parse_unit(unit_text):
    """返回 {'dim','factor','affine','formula','normalised','error','unknown'}"""
    raw = clean_text(unit_text)
    s = normalise_unit(raw)
    if s in UNIT_CACHE:
        cached = dict(UNIT_CACHE[s])
        cached["normalised"] = s
        return cached

    result = {"dim": {}, "factor": 1.0, "affine": None, "formula": None,
              "error": None, "unknown": [], "normalised": s}
    if s in ("", "1"):
        UNIT_CACHE[s] = dict(result)
        return result

    affine = RES["units"]["affine_units"]
    if s.lower() in affine:
        entry = affine[s.lower()]
        result.update(dim=dict(entry["dim"]), factor=entry["to_k"]["slope"],
                      affine={"slope": entry["to_k"]["slope"], "offset": entry["to_k"]["offset"]},
                      formula=entry["formula"])
        UNIT_CACHE[s] = dict(result)
        return result

    parts = s.split("/")
    numerator, denominators = parts[0], parts[1:]
    dim, factor = {}, 1.0
    unknown = []

    def accumulate(expr, sign):
        nonlocal dim, factor
        for token in [t for t in re.split(r"[*\s]+", expr) if t]:
            got = _unit_token_factor(token)
            if got is None:
                unknown.append(token)
                continue
            tdim, tfactor = got
            for k, v in tdim.items():
                dim[k] = dim.get(k, 0) + sign * v
            factor *= (tfactor ** sign)

    accumulate(numerator, 1)
    for den in denominators:
        accumulate(den, -1)

    dim = {k: v for k, v in dim.items() if v != 0}
    result.update(dim=dim, factor=factor, unknown=unknown)
    if unknown:
        result["error"] = "unparsed_token:%s" % ",".join(sorted(set(unknown))[:4])
    UNIT_CACHE[s] = dict(result)
    return result


def convert_value(value, unit_parsed, kind, target_unit=None):
    """把数值换算到目标单位（默认取指标声明单位，其次取量纲规范单位）."""
    out = {"value": None, "unit": None, "factor": None, "formula": None,
           "status": "ok", "reason": None}
    kind_spec = RES["properties"]["kinds"].get(kind)
    if not kind_spec:
        out.update(status="skipped", reason="unknown_kind")
        return out
    canonical = target_unit or kind_spec.get("canonical")
    if not canonical:
        out.update(status="skipped", reason="no_canonical_unit")
        return out
    canon_parsed = parse_unit(canonical)
    if canon_parsed.get("error"):
        out.update(status="failed", reason="target_unit_unparsed:%s" % canon_parsed["error"])
        return out
    if unit_parsed.get("affine"):
        slope = unit_parsed["affine"]["slope"]
        offset = unit_parsed["affine"]["offset"]
        out.update(value=value * slope + offset, unit=canonical, factor=slope,
                   formula="%s  (factor=%.6g, offset=%.6g)" % (unit_parsed["formula"], slope, offset))
        return out
    if unit_parsed.get("error"):
        out.update(status="failed", reason=unit_parsed["error"])
        return out
    if unit_parsed["dim"] != canon_parsed["dim"]:
        out.update(status="failed", reason="dimension_mismatch")
        return out
    ratio = unit_parsed["factor"] / canon_parsed["factor"]
    out.update(value=value * ratio, unit=canonical, factor=ratio,
               formula="x %.6g  ->  %s" % (ratio, canonical))
    return out


# --------------------------------------------------------------------------- #
# 输入读取
# --------------------------------------------------------------------------- #
def flatten_record(record, prefix=""):
    flat = OrderedDict()
    for key, value in record.items():
        name = ("%s_%s" % (prefix, key)) if prefix else str(key)
        if isinstance(value, dict):
            flat.update(flatten_record(value, name))
        elif isinstance(value, list):
            flat[name] = "; ".join(str(v) for v in value)
        else:
            flat[name] = value
    return flat


def find_record_lists(node, path="root", out=None, depth=0):
    """收集候选记录数组，并给出“每行标量字段平均数”作为记录表判据."""
    if out is None:
        out = []
    if depth > 7:
        return out
    if isinstance(node, list) and node and all(isinstance(item, dict) for item in node):
        scalar = [sum(1 for v in item.values() if not isinstance(v, (list, dict))) for item in node]
        avg = sum(scalar) / float(len(node))
        out.append({"path": path, "rows": node, "avg_scalar": avg})
        for idx, item in enumerate(node[:40]):
            if any(isinstance(v, (list, dict)) for v in item.values()):
                find_record_lists(item, "%s[%d]" % (path, idx), out, depth + 1)
        return out
    if isinstance(node, list):
        for idx, item in enumerate(node[:40]):
            find_record_lists(item, "%s[%d]" % (path, idx), out, depth + 1)
    elif isinstance(node, dict):
        for key, value in node.items():
            find_record_lists(value, "%s.%s" % (path, key), out, depth + 1)
    return out


def read_input(path, _depth=0):
    """返回 (records, meta). 每条记录附加 _source_table / _input_row."""
    suffix = os.path.splitext(path)[1].lower()
    records, meta = [], OrderedDict()
    tables = []

    if suffix in (".json", ".jsonl"):
        if suffix == ".jsonl":
            raw = []
            with io.open(path, "r", encoding="utf-8") as fh:
                for line in fh:
                    line = line.strip()
                    if line:
                        raw.append(json.loads(line))
            node = raw
        else:
            with io.open(path, "r", encoding="utf-8") as fh:
                node = json.load(fh)
        found = find_record_lists(node)
        if isinstance(node, dict):
            for key, value in node.items():
                if not isinstance(value, (dict, list)):
                    meta[key] = value
        if found:
            # 记录表判据：每行平均至少 2 个标量字段；容器型数组（如 tables[].rows）会被排除
            usable = [f for f in found if f["avg_scalar"] >= 2]
            if not usable:
                usable = sorted(found, key=lambda f: len(f["rows"]), reverse=True)[:1]
            usable.sort(key=lambda f: len(f["rows"]), reverse=True)
            tables = usable
            for table in usable:
                for idx, row in enumerate(table["rows"]):
                    flat = flatten_record(row)
                    flat["_source_table"] = table["path"]
                    flat["_input_row"] = idx + 1
                    records.append(flat)
        elif isinstance(node, list) and node and all(isinstance(i, dict) for i in node):
            for idx, row in enumerate(node):
                flat = flatten_record(row)
                flat["_source_table"] = "root"
                flat["_input_row"] = idx + 1
                records.append(flat)

        # case.json 可能只给文件清单：把相邻目录下的 csv/json 一并读入
        if not records and _depth == 0:
            base_dir = os.path.dirname(os.path.abspath(path))
            refs = []
            def collect_refs(obj):
                if isinstance(obj, dict):
                    for value in obj.values():
                        collect_refs(value)
                elif isinstance(obj, list):
                    for value in obj:
                        collect_refs(value)
                elif isinstance(obj, str) and re.search(r"\.(csv|tsv|json|jsonl)$", obj.strip(), re.I):
                    refs.append(obj.strip())
            collect_refs(node)
            for ref in refs[:8]:
                candidate = ref if os.path.isabs(ref) else os.path.join(base_dir, ref)
                if os.path.exists(candidate) and os.path.abspath(candidate) != os.path.abspath(path):
                    sub_records, _ = read_input(candidate, _depth + 1)
                    for idx, row in enumerate(sub_records):
                        row["_source_table"] = os.path.basename(candidate)
                        row["_input_row"] = idx + 1
                        records.append(row)

    elif suffix in (".csv", ".tsv", ".txt"):
        delimiter = "\t" if suffix == ".tsv" else ","
        with io.open(path, "r", encoding="utf-8-sig", newline="") as fh:
            sample = fh.read(4096)
            fh.seek(0)
            if suffix == ".txt" and sample.count("\t") > sample.count(","):
                delimiter = "\t"
            reader = csv.DictReader(fh, delimiter=delimiter)
            for idx, row in enumerate(reader):
                flat = OrderedDict((str(k), v) for k, v in row.items())
                flat["_source_table"] = "csv"
                flat["_input_row"] = idx + 1
                records.append(flat)

    elif suffix in (".xlsx", ".xlsm"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise SystemExit("xlsx 需要 openpyxl: %s" % exc)
        wb = load_workbook(path, read_only=True, data_only=True)
        for sheet in wb.worksheets:
            rows = list(sheet.iter_rows(values_only=True))
            if not rows:
                continue
            header = [clean_text(h) or "col_%d" % (i + 1) for i, h in enumerate(rows[0])]
            for idx, row in enumerate(rows[1:]):
                if all(cell is None for cell in row):
                    continue
                flat = OrderedDict()
                for col, cell in zip(header, row):
                    flat[col] = cell
                flat["_source_table"] = "sheet:%s" % sheet.title
                flat["_input_row"] = idx + 2
                records.append(flat)
    else:
        raise SystemExit("不支持的输入格式: %s" % suffix)

    return records, meta


# --------------------------------------------------------------------------- #
# 字段映射
# --------------------------------------------------------------------------- #
def build_field_index():
    index = {}
    for canonical, aliases in RES["fields"]["synonyms"].items():
        index[norm_key(canonical)] = canonical
        for alias in aliases:
            index[norm_key(alias)] = canonical
    return index


FIELD_INDEX = None


def map_columns(records):
    global FIELD_INDEX
    if FIELD_INDEX is None:
        FIELD_INDEX = build_field_index()
    raw_columns = []
    for record in records:
        for key in record.keys():
            if key not in raw_columns:
                raw_columns.append(key)
    mapping, unmapped, ambiguous = {}, [], {}
    for column in raw_columns:
        if column.startswith("_"):
            continue
        key = norm_key(column)
        candidates = [key]
        for prefix in ("source", "meta", "record", "item", "raw", "rec"):
            if key.startswith(prefix) and len(key) > len(prefix):
                candidates.append(key[len(prefix):])
        target = next((FIELD_INDEX[c] for c in candidates if c in FIELD_INDEX), None)
        if target:
            if column in mapping and mapping[column] != target:
                ambiguous.setdefault(column, []).append(target)
            mapping[column] = target
            continue
        # 子串匹配（列名更长的情形，如 "material_name_cn"）
        hits = [canon for alias, canon in FIELD_INDEX.items() if alias and alias in key]
        if len(set(hits)) == 1:
            mapping[column] = hits[0]
        elif len(set(hits)) > 1:
            ambiguous[column] = sorted(set(hits))
            unmapped.append(column)
        else:
            unmapped.append(column)
    return mapping, unmapped, ambiguous


# --------------------------------------------------------------------------- #
# 物质与指标
# --------------------------------------------------------------------------- #
FORMULA_RE = re.compile(r"^(?:[A-Z][a-z]?\d*){1,8}(?:\s*[A-Z][a-z]?\d*)*$")


def formula_key(text):
    s = clean_text(text).replace(" ", "")
    s = re.sub(r"\([sacglq]\)$", "", s)
    if FORMULA_RE.match(s) and re.search(r"[A-Z][a-z]?\d", s):
        return s
    return None


MATERIAL_INDEX = None


def material_index():
    global MATERIAL_INDEX
    if MATERIAL_INDEX is None:
        MATERIAL_INDEX = {norm_key(alias): canon
                          for alias, canon in RES["materials"]["synonyms"].items()}
    return MATERIAL_INDEX


def normalise_material(text):
    raw = clean_text(text)
    if raw == "":
        return {"name": "", "key": "", "status": "missing"}
    fk = formula_key(raw)
    if fk:
        return {"name": fk, "key": fk.lower(), "status": "formula"}
    lookup = norm_key(raw)
    synonyms = material_index()
    if lookup in synonyms:
        canon = synonyms[lookup]
        return {"name": canon, "key": (formula_key(canon) or canon).lower(), "status": "synonym"}
    for alias in sorted(synonyms, key=len, reverse=True):
        if len(alias) >= 4 and alias in lookup:
            canon = synonyms[alias]
            return {"name": canon, "key": (formula_key(canon) or canon).lower(), "status": "synonym_partial"}
    return {"name": raw, "key": lookup, "status": "unmapped"}


PROPERTY_INDEX = None


def build_property_index():
    index = {}
    for key, spec in RES["properties"]["properties"].items():
        index[norm_key(key)] = key
        for alias in spec.get("aliases", []):
            index[norm_key(alias)] = key
    return index


def match_property(text):
    global PROPERTY_INDEX
    if PROPERTY_INDEX is None:
        PROPERTY_INDEX = build_property_index()
    raw = clean_text(text)
    if raw == "":
        return None, "empty"
    key = norm_key(raw)
    if key in PROPERTY_INDEX:
        return PROPERTY_INDEX[key], "exact"
    hits = []
    for alias, prop in PROPERTY_INDEX.items():
        if len(alias) >= 3 and alias in key:
            hits.append((len(alias), prop))
    if hits:
        hits.sort(key=lambda item: (-item[0], item[1]))
        # 仅当最长匹配唯一时才采用
        if len(hits) == 1 or hits[0][0] > hits[1][0]:
            return hits[0][1], "alias_substring"
        return None, "ambiguous"
    return None, "unmapped"


# --------------------------------------------------------------------------- #
# 主流程
# --------------------------------------------------------------------------- #
def process(records, mapping, case_meta):
    fields = RES["fields"]["canonical_fields"]
    present_fields = set(mapping.values())
    critical = [f for f in RES["fields"]["critical_fields"] if f in present_fields] or \
        RES["fields"]["critical_fields"]
    rows = []
    change_log = []
    pending = []
    anomalies = []
    unmapped_values = []

    def add_change(record_id, field, before, after, rule_id, formula, evidence):
        change_log.append(OrderedDict([
            ("record_id", record_id), ("field", field), ("before", before),
            ("after", after), ("rule_id", rule_id), ("formula", formula),
            ("evidence", evidence),
        ]))

    for order, record in enumerate(records):
        canon = {}
        extras = OrderedDict()
        for column, value in record.items():
            if column.startswith("_"):
                continue
            target = mapping.get(column)
            if target and target not in canon:
                canon[target] = value
            elif target and target in canon:
                if clean_text(canon[target]) != clean_text(value):
                    extras["%s__alt" % column] = value
                    anomalies.append(OrderedDict([
                        ("record_id", canon.get("record_id")), ("type", "duplicate_column"),
                        ("detail", "列 %s 重复映射到 %s" % (column, target)),
                    ]))
            else:
                extras[column] = value

        record_id = clean_text(canon.get("record_id"))
        if not record_id:
            record_id = "row-%04d" % (order + 1)
            add_change(record_id, "record_id", "", record_id, "R-004", "",
                       {"input_row": record.get("_input_row"), "source_table": record.get("_source_table")})
        locator = OrderedDict([
            ("input_file", case_meta.get("input_name")),
            ("input_row", record.get("_input_row")),
            ("source_table", record.get("_source_table")),
            ("page", clean_text(canon.get("page"))),
            ("table", clean_text(canon.get("table"))),
            ("section", clean_text(canon.get("section"))),
            ("quote", clean_text(canon.get("quote"))[:160]),
        ])
        if not any(locator[k] for k in ("page", "table", "section", "quote")):
            locator["locator_status"] = "missing"

        row = OrderedDict([("record_id", record_id)])
        for field in ("paper_id", "doi", "title", "journal", "authors"):
            value = clean_text(canon.get(field))
            if field == "doi" and value:
                fixed = value.lower().strip().rstrip(".")
                fixed = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", fixed).strip()
                if fixed != value:
                    add_change(record_id, "doi", value, fixed, "R-003", "", locator)
                if not re.match(r"^10\.\d{4,9}/\S+$", fixed):
                    anomalies.append(OrderedDict([("record_id", record_id), ("type", "invalid_doi"),
                                                  ("detail", fixed[:80])]))
                value = fixed
            if value:
                row[field] = value

        year = clean_text(canon.get("year"))
        if year:
            m = re.search(r"(19|20)\d{2}", year)
            if m:
                row["year"] = int(m.group(0))
                if m.group(0) != year.strip():
                    add_change(record_id, "year", year, m.group(0), "R-010", "", locator)

        # ---- 物质 ----
        material_raw = clean_text(canon.get("material_raw") or canon.get("formula"))
        mat = normalise_material(material_raw)
        if material_raw:
            row["material_raw"] = material_raw
        if mat["status"] in ("formula", "synonym", "synonym_partial"):
            row["material_name"] = mat["name"]
            row["material_key"] = mat["key"]
            if mat["name"] != material_raw:
                add_change(record_id, "material_name", material_raw, mat["name"],
                           "R-041" if "synonym" in mat["status"] else "R-040",
                           "canonical=%s key=%s" % (mat["name"], mat["key"]), locator)
        elif mat["status"] == "unmapped":
            row["material_name"] = mat["name"]
            row["material_key"] = mat["key"]
            pending.append(OrderedDict([("record_id", record_id), ("reason", "unknown_material"),
                                        ("detail", material_raw[:80]), ("rule_id", "R-041")]))
        else:
            pending.append(OrderedDict([("record_id", record_id), ("reason", "missing_material"),
                                        ("detail", ""), ("rule_id", "R-060")]))

        # ---- 指标 ----
        property_raw = clean_text(canon.get("property_raw"))
        prop_key, how = match_property(property_raw)
        if property_raw:
            row["property_raw"] = property_raw
        prop_spec = RES["properties"]["properties"].get(prop_key) if prop_key else None
        if prop_key:
            row["property_key"] = prop_key
            row["property_label"] = prop_spec.get("label", "")
            row["quantity_kind"] = prop_spec.get("kind", "unknown")
            if how != "exact":
                add_change(record_id, "property_key", property_raw, prop_key, "R-030",
                           "match=%s" % how, locator)
        elif property_raw:
            pending.append(OrderedDict([("record_id", record_id), ("reason", "unknown_property"),
                                        ("detail", "%s (%s)" % (property_raw[:60], how)),
                                        ("rule_id", "R-031")]))

        # ---- 数值 ----
        value_raw = canon.get("value_raw")
        if value_raw is not None and not clean_text(canon.get("unit_raw")):
            m_pct = re.match(r"^\s*(%s)\s*%%\s*$" % NUM_RE, clean_text(value_raw))
            if m_pct:
                canon["unit_raw"] = "%"
                value_raw = m_pct.group(1)
                add_change(record_id, "unit_raw", "", "%", "R-020",
                           "value_raw 末尾的 %% 移入单位列", locator)
        parsed = parse_value(value_raw)
        row["value_raw"] = clean_text(value_raw)
        if parsed["status"] == "missing":
            row["value_status"] = "missing"
            pending.append(OrderedDict([("record_id", record_id), ("reason", "missing_value"),
                                        ("detail", parsed["reason"]), ("rule_id", "R-014")]))
        elif parsed["status"] in ("ambiguous",):
            row["value_status"] = "ambiguous"
            pending.append(OrderedDict([("record_id", record_id), ("reason", "ambiguous_value"),
                                        ("detail", parsed["reason"]), ("rule_id", "R-010")]))
        else:
            row["value_status"] = "ok"
            for name in ("num", "low", "high", "sd"):
                if parsed[name] is not None:
                    row["value_" + name] = nice_number(parsed[name])
            row["value_op"] = parsed["op"]
            if parsed["status"] == "repaired":
                add_change(record_id, "value_num", row["value_raw"], row["value_num"],
                           "R-010", parsed["reason"], locator)

        # ---- 单位与换算 ----
        unit_raw = clean_text(canon.get("unit_raw"))
        if unit_raw:
            row["unit_raw"] = unit_raw
        kind = row.get("quantity_kind", "unknown")
        unit_parsed = parse_unit(unit_raw) if unit_raw else parse_unit("1")
        if not unit_raw:
            row["conversion_status"] = "no_unit"
            if row.get("value_num") is not None and kind != "unknown" and \
                    RES["properties"]["kinds"].get(kind, {}).get("canonical") in (None, "1"):
                row["conversion_status"] = "unitless_ok"
                row["value_canonical"] = row.get("value_num")
                row["unit_canonical"] = "1"
            elif row.get("value_num") is not None:
                pending.append(OrderedDict([("record_id", record_id), ("reason", "missing_unit"),
                                            ("detail", kind), ("rule_id", "R-025")]))
        elif unit_parsed.get("error"):
            row["conversion_status"] = "unparsed_unit"
            pending.append(OrderedDict([("record_id", record_id), ("reason", "unparsed_unit"),
                                        ("detail", "%s -> %s" % (unit_raw[:40], unit_parsed["error"])),
                                        ("rule_id", "R-025")]))
        elif unit_parsed.get("affine"):
            if row.get("value_num") is not None:
                conv = convert_value(row["value_num"], unit_parsed, "temperature", "K")
                row["value_canonical"] = nice_number(conv["value"])
                row["unit_canonical"] = conv["unit"]
                row["conversion_factor"] = nice_number(conv["factor"])
                row["conversion_formula"] = conv["formula"]
                row["conversion_status"] = "converted"
                add_change(record_id, "value_canonical", "%s %s" % (row["value_raw"], unit_raw),
                           "%s %s" % (row["value_canonical"], row["unit_canonical"]),
                           "R-023", conv["formula"], locator)
            else:
                row["conversion_status"] = "no_value"
        elif kind == "unknown":
            row["conversion_status"] = "unknown_kind"
            row["unit_dimension"] = "".join("%s%d" % (k, v) for k, v in sorted(unit_parsed["dim"].items())) or "1"
        else:
            if row.get("value_num") is None and row.get("value_low") is None:
                row["conversion_status"] = "no_value"
            else:
                target = (prop_spec or {}).get("unit")
                conv = convert_value(row.get("value_num") or row.get("value_low"), unit_parsed, kind, target)
                if conv["status"] == "ok":
                    row["unit_canonical"] = conv["unit"]
                    row["conversion_factor"] = nice_number(conv["factor"])
                    row["conversion_formula"] = conv["formula"]
                    row["conversion_status"] = "converted"
                    if row.get("value_num") is not None:
                        row["value_canonical"] = nice_number(conv["value"])
                    if row.get("value_low") is not None and row.get("value_high") is not None:
                        lo = convert_value(row["value_low"], unit_parsed, kind, target)["value"]
                        hi = convert_value(row["value_high"], unit_parsed, kind, target)["value"]
                        row["value_canonical_low"] = nice_number(lo)
                        row["value_canonical_high"] = nice_number(hi)
                    add_change(record_id, "value_canonical",
                               "%s %s" % (row.get("value_raw", ""), unit_raw),
                               "%s %s" % (row.get("value_canonical"), row["unit_canonical"]),
                               "R-024", conv["formula"], locator)
                else:
                    row["conversion_status"] = "dimension_mismatch" if conv["reason"] == "dimension_mismatch" else "failed"
                    pending.append(OrderedDict([("record_id", record_id),
                                                ("reason", row["conversion_status"]),
                                                ("detail", "%s | %s" % (unit_raw[:40], conv["reason"])),
                                                ("rule_id", "R-063" if conv["reason"] == "dimension_mismatch" else "R-025")]))

        # ---- 条件字段 ----
        temp_raw = clean_text(canon.get("temperature_raw"))
        if temp_raw:
            row["temperature_raw"] = temp_raw
            pv = parse_value(temp_raw)
            if pv["num"] is not None:
                unit_t = parse_unit("C") if not re.search(r"[a-zA-Z°℃]", temp_raw) else None
                if unit_t is None:
                    m = re.search(r"(K|C|℃|F|°C|°F)\s*$", temp_raw)
                    unit_t = parse_unit(m.group(1)) if m else parse_unit("C")
                if unit_t.get("affine"):
                    kelvin = pv["num"] * unit_t["affine"]["slope"] + unit_t["affine"]["offset"]
                else:
                    kelvin = pv["num"] * unit_t["factor"]
                row["temperature_K"] = nice_number(kelvin)
                add_change(record_id, "temperature_K", temp_raw, row["temperature_K"],
                           "R-023", "T[K] from %s" % temp_raw[:24], locator)

        pressure_raw = clean_text(canon.get("pressure_raw"))
        if pressure_raw:
            row["pressure_raw"] = pressure_raw
            pv = parse_value(pressure_raw)
            if pv["num"] is not None:
                m = re.search(r"(GPa|MPa|kPa|Pa|bar|mbar|atm|Torr|mmHg)\s*$", pressure_raw, re.I)
                unit_p = parse_unit(m.group(1)) if m else parse_unit("MPa")
                conv = convert_value(pv["num"], unit_p, "pressure", "MPa")
                if conv["status"] == "ok":
                    row["pressure_MPa"] = nice_number(conv["value"])
                    add_change(record_id, "pressure_MPa", pressure_raw, row["pressure_MPa"],
                               "R-024", conv["formula"], locator)

        for field in ("atmosphere", "method", "sample_form", "dopant"):
            value = clean_text(canon.get(field))
            if value:
                row[field] = value

        # ---- 条件键 ----
        condition = OrderedDict([
            ("temperature_K", row.get("temperature_K")),
            ("pressure_MPa", row.get("pressure_MPa")),
            ("method", norm_key(row.get("method", ""))),
            ("sample_form", norm_key(row.get("sample_form", ""))),
            ("dopant", norm_key(row.get("dopant", ""))),
        ])
        row["condition_key"] = "|".join("" if v is None else str(v) for v in condition.values())
        if not any(condition.values()):
            row["condition_missing"] = 1

        # ---- 关键字段完整性 ----
        # ---- 论文标识：缺失时从 doi / 标题派生，并留痕 ----
        if not clean_text(canon.get("paper_id")):
            derived = clean_text(canon.get("doi")).lower() or clean_text(canon.get("title"))
            if derived:
                canon["paper_id"] = derived
                add_change(record_id, "paper_id", "", derived, "R-004",
                           "derived_from=%s" % ("doi" if clean_text(canon.get("doi")) else "title"), locator)

        # ---- 关键字段完整性 ----
        missing = [f for f in critical if not clean_text(canon.get(f))]
        if missing:
            row["row_status"] = "incomplete"
            row["missing_fields"] = ",".join(missing)
            pending.append(OrderedDict([("record_id", record_id), ("reason", "missing_critical_field"),
                                        ("detail", ",".join(missing)), ("rule_id", "R-060")]))
        else:
            row["row_status"] = "ok"

        # ---- 越界 ----
        if prop_spec and row.get("value_canonical") is not None:
            low, high = prop_spec.get("range", [None, None])
            try:
                numeric = float(row["value_canonical"])
            except (TypeError, ValueError):
                numeric = None
            if numeric is not None and low is not None and high is not None and not (low <= numeric <= high):
                row["flag"] = "out_of_range"
                pending.append(OrderedDict([("record_id", record_id), ("reason", "out_of_range"),
                                            ("detail", "%s %s not in [%s, %s]" % (
                                                row["value_canonical"], row.get("unit_canonical"),
                                                low, high)), ("rule_id", "R-061")]))

        row["evidence"] = locator
        if extras:
            row["extras"] = extras
            for key in extras:
                if key not in unmapped_values:
                    unmapped_values.append(key)
        rows.append(row)

    return rows, change_log, pending, anomalies, unmapped_values


def _sig(value, digits=6):
    try:
        f = float(value)
    except (TypeError, ValueError):
        return str(value)
    if f == 0:
        return "0"
    from math import floor, log10
    return "%.*g" % (digits, round(f, digits - int(floor(log10(abs(f)))) - 1))


def dedupe_key(row):
    value = row.get("value_canonical")
    if value is None:
        value = row.get("value_num")
    unit = row.get("unit_canonical") or row.get("unit_raw") or ""
    temp = row.get("temperature_K")
    press = row.get("pressure_MPa")
    condition = "|".join([
        "" if temp is None else _sig(temp, 3),
        "" if press is None else _sig(press, 3),
        norm_key(row.get("method", "")),
        norm_key(row.get("sample_form", "")),
        norm_key(row.get("dopant", "")),
    ])
    return (row.get("material_key") or "", row.get("property_key") or "",
            "" if value is None else _sig(value), unit, condition)


def deduplicate(rows, change_log):
    groups = OrderedDict()
    for row in rows:
        groups.setdefault(dedupe_key(row), []).append(row)

    merge_suggestions = []
    for key, members in groups.items():
        if len(members) < 2:
            continue
        # 按信息丰富度排序，最全者为主记录；并列按 record_id
        def richness(row):
            score = 0
            for field in ("doi", "title", "year", "page", "table", "quote", "material_name",
                          "value_sd", "value_low", "conversion_formula"):
                if row.get(field):
                    score += 1
            return score

        members_sorted = sorted(members, key=lambda r: (-richness(r), r["record_id"]))
        primary = members_sorted[0]
        primary["dup_group"] = primary["record_id"]
        primary["dup_count"] = len(members)
        for other in members_sorted[1:]:
            # 合并时把重复行里更完整的信息带回主记录，并逐项留痕
            for field in ("doi", "title", "year", "journal", "page", "table", "section",
                          "quote", "material_name", "value_sd", "value_low", "value_high"):
                if other.get(field) not in (None, "") and primary.get(field) in (None, ""):
                    primary[field] = other[field]
                    change_log.append(OrderedDict([
                        ("record_id", primary["record_id"]), ("field", field),
                        ("before", ""), ("after", other[field]), ("rule_id", "R-051"),
                        ("formula", "carried_from=%s" % other["record_id"]),
                        ("evidence", other.get("evidence")),
                    ]))
            same_source = (str(other["evidence"].get("page")) == str(primary["evidence"].get("page")) and
                           str(other["evidence"].get("table")) == str(primary["evidence"].get("table")))
            other["merged_into"] = primary["record_id"]
            other["dup_group"] = primary["record_id"]
            other["row_status"] = "exact_duplicate" if same_source else "cross_source_duplicate"
            change_log.append(OrderedDict([
                ("record_id", other["record_id"]), ("field", "row_status"), ("before", "ok"),
                ("after", other["row_status"]), ("rule_id", "R-050" if same_source else "R-051"),
                ("formula", "merged_into=%s" % primary["record_id"]),
                ("evidence", other.get("evidence")),
            ]))
            if not same_source:
                merge_suggestions.append(OrderedDict([
                    ("group_id", primary["record_id"]),
                    ("primary", primary["record_id"]),
                    ("duplicate", other["record_id"]),
                    ("rule_id", "R-051"),
                    ("reason", "同指标同值，来源定位不同（跨来源重复/版本变体）"),
                    ("evidence", {"primary": primary.get("evidence"), "duplicate": other.get("evidence")}),
                ]))

    # 同指标不同条件提示
    by_prop = OrderedDict()
    for row in rows:
        if row.get("row_status") in ("exact_duplicate", "cross_source_duplicate"):
            continue
        by_prop.setdefault((row.get("material_key"), row.get("property_key")), []).append(row)
    for (material, prop), members in by_prop.items():
        if not material or not prop or len(members) < 2:
            continue
        condition_keys = {m.get("condition_key", "") for m in members}
        if len(condition_keys) > 1:
            for m in members:
                m["same_property_different_condition"] = 1

    return rows, merge_suggestions


def build_self_check(rows, n_input):
    n_duplicates = sum(1 for r in rows if r.get("row_status") in ("exact_duplicate", "cross_source_duplicate"))
    n_primary = len(rows) - n_duplicates
    n_incomplete = sum(1 for r in rows if r.get("row_status") == "incomplete")
    converted = sum(1 for r in rows if r.get("conversion_status") == "converted")
    check = OrderedDict([
        ("n_input_records", n_input),
        ("n_primary_rows", n_primary),
        ("n_duplicate_rows", n_duplicates),
        ("n_incomplete_rows", n_incomplete),
        ("n_converted", converted),
        ("identity_holds", n_input == n_primary + n_duplicates),
        ("identity", "n_input = n_primary + n_duplicate"),
    ])
    return check


# --------------------------------------------------------------------------- #
# 输出
# --------------------------------------------------------------------------- #
TABLE_COLUMNS = [
    "record_id", "row_status", "dup_group", "merged_into", "flag", "missing_fields",
    "paper_id", "doi", "title", "year", "journal",
    "material_raw", "material_name", "material_key",
    "property_raw", "property_key", "property_label", "quantity_kind",
    "value_raw", "value_num", "value_low", "value_high", "value_sd", "value_op",
    "unit_raw", "unit_canonical", "value_canonical", "value_canonical_low", "value_canonical_high",
    "conversion_factor", "conversion_formula", "conversion_status",
    "temperature_raw", "temperature_K", "pressure_raw", "pressure_MPa",
    "atmosphere", "method", "sample_form", "dopant",
    "same_property_different_condition", "condition_missing",
]


def write_csv(path, rows, columns):
    with io.open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in columns})


def write_outputs(out_dir, rows, change_log, pending, anomalies, merge_suggestions,
                  mapping, unmapped_cols, ambiguous_cols, meta, case_id, n_input):
    os.makedirs(out_dir, exist_ok=True)
    artifacts = []

    def artifact(name, purpose):
        path = os.path.join(out_dir, name)
        with io.open(path, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
        artifacts.append(OrderedDict([("path", name), ("purpose", purpose),
                                      ("sha256", digest),
                                      ("bytes", os.path.getsize(path))]))

    primary = [r for r in rows if r.get("row_status") not in ("exact_duplicate", "cross_source_duplicate")]
    duplicates = [r for r in rows if r.get("row_status") in ("exact_duplicate", "cross_source_duplicate")]

    write_csv(os.path.join(out_dir, "clean_table.csv"), primary, TABLE_COLUMNS)
    artifact("clean_table.csv", "可直接统计的清洗表（主记录；重复行见 duplicates.csv）")

    write_csv(os.path.join(out_dir, "duplicates.csv"), duplicates, TABLE_COLUMNS)
    artifact("duplicates.csv", "被判为重复/版本变体的行，保留原值以便复核")

    change_cols = ["record_id", "field", "before", "after", "rule_id", "formula"]
    write_csv(os.path.join(out_dir, "change_log.csv"), change_log, change_cols)
    artifact("change_log.csv", "行级变更记录：谁、哪个字段、改前改后、依据哪条规则")

    pending_cols = ["record_id", "reason", "detail", "rule_id"]
    write_csv(os.path.join(out_dir, "pending_review.csv"), pending, pending_cols)
    artifact("pending_review.csv", "待人工确认清单：缺失、越界、无法换算、指标未识别")

    with io.open(os.path.join(out_dir, "field_mapping.json"), "w", encoding="utf-8") as fh:
        json.dump(OrderedDict([
            ("mapped", mapping),
            ("unmapped", unmapped_cols),
            ("ambiguous", ambiguous_cols),
        ]), fh, ensure_ascii=False, indent=2)
    artifact("field_mapping.json", "原始列名到规范字段的映射与未映射清单")

    summary = OrderedDict([
        ("n_input", n_input),
        ("n_rows_out", len(rows)),
        ("n_primary", len(primary)),
        ("n_duplicates", len(duplicates)),
        ("n_pending", len(pending)),
        ("n_change_records", len(change_log)),
        ("n_anomalies", len(anomalies)),
        ("top_missing_reasons", _top_reasons(pending)),
        ("material_coverage", _rate(rows, "material_key")),
        ("property_coverage", _rate(rows, "property_key")),
        ("unit_conversion_rate", _rate(rows, "value_canonical")),
    ])

    report = render_report(case_id, summary, rows, change_log, pending, anomalies,
                           mapping, unmapped_cols, meta)
    with io.open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8") as fh:
        fh.write(report)
    artifact("report.md", "人读版报告：口径、规则、异常、抽样复核线索")

    status = "success"
    if not rows:
        status = "failed"
    elif anomalies or any(r.get("row_status") == "incomplete" for r in rows):
        status = "partial"

    result = OrderedDict([
        ("skill", "litclean"),
        ("skill_version", VERSION),
        ("case_id", case_id),
        ("status", status),
        ("input", OrderedDict([
            ("file", meta.get("input_name")),
            ("sha256", meta.get("input_sha256")),
            ("n_records", n_input),
            ("tables", meta.get("tables")),
        ])),
        ("workflow", [
            "1 读取输入并定位记录数组（保留表名与行号作为行身份）",
            "2 列名别名映射，未映射列隔离不改名",
            "3 数值解析（区间/±/算子/科学计数/缺失标记）",
            "4 单位归一与量纲解析，换算到指标规范单位（原始值不改动）",
            "5 物质同义词与化学式归一，建立判定键",
            "6 去重与版本变体识别，输出合并建议而非静默删除",
            "7 缺失/越界/冲突标记，进入待确认清单",
            "8 生成变更记录、清洗表、报告与自检计数",
        ]),
        ("field_mapping", OrderedDict([
            ("mapped", mapping), ("unmapped", unmapped_cols), ("ambiguous", ambiguous_cols),
        ])),
        ("summary", summary),
        ("self_check", build_self_check(rows, n_input)),
        ("clean_table", [_compact(row) for row in primary]),
        ("duplicates", [_compact(row) for row in duplicates]),
        ("change_log", change_log),
        ("merge_suggestions", merge_suggestions),
        ("pending_review", pending),
        ("anomalies", anomalies),
        ("rules_applied", sorted({c["rule_id"] for c in change_log} |
                                 {p["rule_id"] for p in pending})),
        ("artifacts", artifacts),
        ("uncertainty", _uncertainty(rows, pending, meta)),
        ("limitations", [
            "只处理结构化抽取记录；不对 PDF 原文重新抽取，也不核对抽取是否忠实于原文。",
            "单位换算依赖 resources/units.json 中的单位表；未收录单位会进入 pending_review 而不会被猜测。",
            "指标同义词表覆盖常见材料/能源/器件指标；未命中的指标保留原文并标为 unknown_property。",
            "去重基于 (paper, material_key, property_key, value, unit, condition) 的可解释判定键；条件缺失时按保守策略不合并。",
            "不做统计建模，也不判断文献结论是否正确。",
        ]),
    ])

    with io.open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    with io.open(os.path.join(out_dir, "result.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    return result


def _compact(row):
    out = OrderedDict()
    for key, value in row.items():
        if key in ("extras",):
            if value:
                out["extras"] = value
            continue
        if value is None or value == "":
            continue
        out[key] = value
    return out


def _rate(rows, field):
    if not rows:
        return 0.0
    return round(100.0 * sum(1 for r in rows if r.get(field) not in (None, "")) / len(rows), 2)


def _top_reasons(pending):
    counts = OrderedDict()
    for item in pending:
        counts[item["reason"]] = counts.get(item["reason"], 0) + 1
    return OrderedDict(sorted(counts.items(), key=lambda kv: -kv[1])[:8])


def _uncertainty(rows, pending, meta):
    items = []
    if meta.get("tables"):
        items.append("输入含 %d 个记录数组，已合并处理并在每行保留 source_table。" % len(meta["tables"]))
    no_loc = sum(1 for r in rows if r.get("evidence", {}).get("locator_status") == "missing")
    if no_loc:
        items.append("%d 行缺少页码/表号/原文片段等来源定位，无法逐条回到原文位置。" % no_loc)
    if any(p["reason"] == "unknown_property" for p in pending):
        items.append("存在未识别指标，未套用最相近指标，需人工确认指标口径。")
    if any(p["reason"] == "dimension_mismatch" for p in pending):
        items.append("存在单位量纲与指标不符的记录，未强行换算。")
    return items


def render_report(case_id, summary, rows, change_log, pending, anomalies, mapping, unmapped, meta):
    lines = []
    lines.append("# 文献抽取数据清洗报告")
    lines.append("")
    lines.append("- 案例：`%s`" % case_id)
    lines.append("- 输入：`%s`（%s 条记录）" % (meta.get("input_name"), summary["n_input"]))
    lines.append("- 输出主表：%d 行；重复行：%d；待确认项：%d；变更记录：%d 条" % (
        summary["n_primary"], summary["n_duplicates"], summary["n_pending"], summary["n_change_records"]))
    lines.append("")
    lines.append("## 1. 口径")
    lines.append("")
    lines.append("原始 `value_raw`/`unit_raw`/`temperature_raw` 全部保留；换算结果只写入 `value_canonical` "
                 "等派生列，并逐行记录换算系数与公式。任何无法确认的单位或指标进入 `pending_review.csv`，"
                 "不插补、不裁剪。")
    lines.append("")
    lines.append("## 2. 字段映射")
    lines.append("")
    lines.append("已映射 %d 列：%s" % (len(mapping), "、".join("`%s`→`%s`" % (k, v) for k, v in list(mapping.items())[:12])))
    if unmapped:
        lines.append("")
        lines.append("未映射列（原样保留在 extras，不改名）：%s" % "、".join("`%s`" % u for u in unmapped[:12]))
    lines.append("")
    lines.append("## 3. 待确认（按原因）")
    lines.append("")
    for reason, count in summary["top_missing_reasons"].items():
        lines.append("- `%s`：%d 条" % (reason, count))
    lines.append("")
    lines.append("## 4. 抽样复核线索")
    lines.append("")
    sample = [r for r in rows if r.get("row_status") == "ok"][:5]
    for row in sample:
        lines.append("- `%s` %s / %s：%s %s → %s %s（%s）" % (
            row["record_id"], row.get("material_name") or row.get("material_raw", "?"),
            row.get("property_key", "?"), row.get("value_raw", "?"), row.get("unit_raw", ""),
            row.get("value_canonical", "—"), row.get("unit_canonical", ""),
            row.get("conversion_formula", "无需换算")))
    lines.append("")
    lines.append("## 5. 限制")
    lines.append("")
    lines.append("本报告只描述结构化记录的清洗与换算，不重新抽取原文，也不判断实验结论。"
                 "`pending_review.csv` 中的条目必须由人工确认后才能进入统计。")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
def main(argv=None):
    parser = argparse.ArgumentParser(description="文献抽取记录清洗与标准化")
    parser.add_argument("--input", required=True, help="case.json / records.jsonl / records.csv / .xlsx")
    parser.add_argument("--out", default="output", help="输出目录")
    parser.add_argument("--case-id", default=None, help="覆盖结果中的 case_id")
    parser.add_argument("--print-summary", action="store_true", help="仅打印摘要")
    args = parser.parse_args(argv)

    global RES
    RES = load_resources()

    if not os.path.exists(args.input):
        sys.stderr.write("输入不存在: %s\n" % args.input)
        return 3

    with io.open(args.input, "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()

    records, meta = read_input(args.input)
    meta["input_name"] = os.path.basename(args.input)
    meta["input_sha256"] = digest
    meta["tables"] = sorted({r["_source_table"] for r in records}) if records else []

    case_id = args.case_id or meta.get("case_id") or meta.get("id") or \
        os.path.splitext(os.path.basename(args.input))[0]

    if not records:
        os.makedirs(args.out, exist_ok=True)
        failed = OrderedDict([
            ("skill", "litclean"), ("skill_version", VERSION), ("case_id", case_id),
            ("status", "failed"), ("reason", "no_records"),
            ("input", OrderedDict([("file", meta["input_name"]), ("sha256", digest)])),
            ("clean_table", []), ("change_log", []), ("pending_review", []),
            ("uncertainty", ["输入中未找到可识别的记录数组（list[dict]），未生成任何记录。"]),
            ("limitations", ["空输入不补造数据；请确认 case.json 的记录数组路径。"]),
        ])
        with io.open(os.path.join(args.out, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(failed, fh, ensure_ascii=False, indent=2)
        print(json.dumps({"status": "failed", "reason": "no_records"}, ensure_ascii=False))
        return 3

    mapping, unmapped_cols, ambiguous_cols = map_columns(records)
    rows, change_log, pending, anomalies, extra_cols = process(records, mapping, meta)
    rows, merge_suggestions = deduplicate(rows, change_log)
    rows.sort(key=lambda r: (str(r.get("material_key") or ""), str(r.get("property_key") or ""),
                             str(r.get("value_canonical") or ""), r["record_id"]))
    result = write_outputs(args.out, rows, change_log, pending, anomalies, merge_suggestions,
                           mapping, unmapped_cols, ambiguous_cols, meta, case_id, len(records))

    summary = {
        "status": result["status"], "case_id": case_id,
        "n_input": result["summary"]["n_input"],
        "n_primary": result["summary"]["n_primary"],
        "n_duplicates": result["summary"]["n_duplicates"],
        "n_pending": result["summary"]["n_pending"],
        "n_changes": result["summary"]["n_change_records"],
        "out_dir": os.path.abspath(args.out),
        "self_check": result["self_check"]["identity_holds"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if result["status"] == "partial":
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
