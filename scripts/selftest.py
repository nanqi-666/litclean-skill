#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""litclean 自检：跑固定夹具，校验恒等式、确定性、规则可追溯、待确认项完整性。

用法: python3 scripts/selftest.py
退出码 0 全部通过；1 有断言失败。
"""
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(SCRIPT_DIR)
FIXTURES = [
    ("examples/sample_case.json", "success"),
    ("tests/nested.json", "success"),
    ("tests/zh_headers.csv", "success"),
]

failures = []


def check(condition, message):
    if not condition:
        failures.append(message)
        print("FAIL  %s" % message)
    else:
        print("ok    %s" % message)


def run(fixture, out_dir):
    cmd = [sys.executable, os.path.join(SCRIPT_DIR, "litclean.py"),
           "--input", os.path.join(ROOT, fixture), "--out", out_dir]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    return proc


def sha(path):
    with io.open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def main():
    rules = {r["id"] for r in json.load(io.open(os.path.join(ROOT, "resources", "rules.json"),
                                                encoding="utf-8"))["rules"]}
    work = tempfile.mkdtemp(prefix="litclean_selftest_")
    try:
        for fixture, expected in FIXTURES:
            name = os.path.basename(fixture).replace(".", "_")
            out_a = os.path.join(work, name + "_a")
            out_b = os.path.join(work, name + "_b")
            proc = run(fixture, out_a)
            check(proc.returncode == 0, "%s 退出码 0（实际 %d）" % (fixture, proc.returncode))
            result_path = os.path.join(out_a, "result.json")
            check(os.path.exists(result_path), "%s 产出 result.json" % fixture)
            if not os.path.exists(result_path):
                continue
            result = json.load(io.open(result_path, encoding="utf-8"))
            check(result["status"] in (expected, "partial"), "%s status=%s" % (fixture, result["status"]))
            check(result["self_check"]["identity_holds"], "%s 恒等式成立" % fixture)
            table_rows = list(csv.DictReader(io.open(os.path.join(out_a, "clean_table.csv"), encoding="utf-8-sig")))
            check(len(table_rows) == result["summary"]["n_primary"], "%s 表行数=summary.n_primary" % fixture)
            used = {c["rule_id"] for c in result["change_log"]} | {p["rule_id"] for p in result["pending_review"]}
            check(used <= rules, "%s 规则 ID 均在规则库中（越界: %s）" % (fixture, sorted(used - rules)))
            check(all(p.get("reason") for p in result["pending_review"]), "%s 待确认项均有原因" % fixture)
            check(all(c.get("evidence") is not None for c in result["change_log"]), "%s 变更均有证据" % fixture)
            run(fixture, out_b)
            check(sha(os.path.join(out_a, "clean_table.csv")) == sha(os.path.join(out_b, "clean_table.csv")),
                  "%s 复跑结果一致" % fixture)

        # 空输入必须失败而不是编造
        empty = os.path.join(work, "empty.json")
        with io.open(empty, "w", encoding="utf-8") as fh:
            fh.write('{"case_id": "empty", "note": "no records"}')
        out_empty = os.path.join(work, "empty_out")
        proc = subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, "litclean.py"),
                               "--input", empty, "--out", out_empty],
                              capture_output=True, text=True, encoding="utf-8")
        check(proc.returncode == 3, "空输入退出码 3（实际 %d）" % proc.returncode)
        result = json.load(io.open(os.path.join(out_empty, "result.json"), encoding="utf-8"))
        check(result["status"] == "failed" and result["reason"] == "no_records", "空输入标记 failed/no_records")
        check(result["clean_table"] == [], "空输入不产出记录")
    finally:
        shutil.rmtree(work, ignore_errors=True)

    print("")
    if failures:
        print("%d 项失败" % len(failures))
        return 1
    print("全部通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
