#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.1 全量测试入口：依次运行全部测试并汇总结果。

本入口只跑 10 个既有套件（含 B+1 兼容扩展套件）。交付修正回归 tests/check_delivery_repair.py
单独执行，不计入 541，避免与测试统计口径混淆：
  python tests/check_delivery_repair.py --baseline <修正前Investigations> --out tests/delivery-repair-report.json
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent

SUITES = [
    ("legacy", "run_tests.py", None),
    ("v12", "run_v12_tests.py", "v12-test-report.json"),
    ("architecture", "run_architecture_tests.py", "architecture-test-report.json"),
    ("product_specific", "run_product_specific_tests.py", "product-specific-test-report.json"),
    ("cross_platform", "run_cross_platform_tests.py", "cross-platform-test-report.json"),
    ("defect_injection", "run_defect_injection_tests.py", "defect-injection-test-report.json"),
    ("migration", "run_migration_tests.py", "migration-test-report.json"),
    ("boundary", "run_boundary_tests.py", "boundary-test-report.json"),
    ("rebuild", "run_rebuild_tests.py", "rebuild-test-report.json"),
    ("b1_extension", "run_b1_tests.py", "b1-test-report.json"),
]

rows = []
for name, script, report_file in SUITES:
    proc = subprocess.run([sys.executable, str(TESTS / script)], capture_output=True, text=True,
                          encoding="utf-8", cwd=str(ROOT))
    total = passed = failed = None
    if report_file and (TESTS / report_file).exists():
        data = json.loads((TESTS / report_file).read_text(encoding="utf-8"))
        total, passed, failed = data.get("total"), data.get("passed"), data.get("failed")
    else:
        match = re.search(r"(\d+)/(\d+) 断言组通过", proc.stdout or "")
        if match:
            passed, total = int(match.group(1)), int(match.group(2))
            failed = total - passed
    rows.append({
        "suite": name,
        "script": script,
        "returncode": proc.returncode,
        "total": total,
        "passed": passed,
        "failed": failed,
        "stdout_tail": (proc.stdout or "")[-800:],
        "stderr_tail": (proc.stderr or "")[-400:],
    })

ok = all(r["returncode"] == 0 and (r["failed"] in (None, 0)) for r in rows)
summary = {
    "suite": "FLT v1.2.1 full test run",
    "status": "PASS" if ok else "FAIL",
    "suites": rows,
    "total_tests": sum(r["total"] or 0 for r in rows if r["total"]),
    "passed": sum(r["passed"] or 0 for r in rows if r["passed"]),
    "failed": sum(r["failed"] or 0 for r in rows if r["failed"]),
}
(TESTS / "v12-full-test-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
                                                   encoding="utf-8", newline="\n")
print(json.dumps({k: summary[k] for k in ("status", "total_tests", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in rows:
    print("%-18s rc=%s %s/%s failed=%s" % (r["suite"], r["returncode"], r["passed"], r["total"], r["failed"]))
sys.exit(0 if ok else 1)
