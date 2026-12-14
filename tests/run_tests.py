#!/usr/bin/env python3
"""FLT 标准测试运行器。

读取 tests/*_tests.json 中的断言目录，对 fixture 档案运行独立验证器，
逐条核对门禁、检查项结果、发现码计数与覆盖率快照。

用法：
    python tests/run_tests.py
    python tests/run_tests.py --out tests/test-report.json
    python tests/run_tests.py --suite look_through
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
ROOT = TESTS_DIR.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flt_core  # noqa: E402


def load_json(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def check_result(result, code):
    for verification in result["verifications"]:
        if verification["check_code"] == code:
            return verification["result"]
    return None


def codes_of(result):
    return Counter(item["code"] for item in result["findings"])


def compare_coverage(actual, expected):
    failures = []
    for key, want in expected.items():
        got = actual.get(key)
        if isinstance(want, float) or isinstance(got, float):
            if got is None or abs(float(got) - float(want)) > 0.0001:
                failures.append("覆盖率 %s：期望 %s，实际 %s" % (key, want, got))
        elif got != want:
            failures.append("覆盖率 %s：期望 %s，实际 %s" % (key, want, got))
    return failures


def evaluate(assertions, result):
    failures = []
    summary = result["summary"]
    gate = assertions.get("gate")
    if gate and summary["gate"] != gate:
        failures.append("门禁：期望 %s，实际 %s" % (gate, summary["gate"]))

    for code, want in (assertions.get("results") or {}).items():
        got = check_result(result, code)
        if got != want:
            failures.append("%s：期望 %s，实际 %s" % (code, want, got))

    codes = codes_of(result)
    for code in assertions.get("codes_present") or []:
        if codes.get(code, 0) == 0:
            failures.append("缺少发现码 %s" % code)
    for code in assertions.get("codes_absent") or []:
        if codes.get(code, 0):
            failures.append("不应出现发现码 %s（出现 %d 次）" % (code, codes[code]))
    for code, want in (assertions.get("code_counts") or {}).items():
        if codes.get(code, 0) != want:
            failures.append("发现码 %s 计数：期望 %d，实际 %d" % (code, want, codes.get(code)))

    coverage = assertions.get("coverage")
    if coverage:
        failures.extend(compare_coverage(result["coverage"], coverage))
    return failures


def main():
    parser = argparse.ArgumentParser(description="FLT 标准测试运行器")
    parser.add_argument("--out", help="把机器可读测试报告写入指定路径")
    parser.add_argument("--suite", help="只运行指定套件")
    args = parser.parse_args()

    catalog_paths = sorted(TESTS_DIR.glob("*_tests.json"))
    if args.suite:
        catalog_paths = [p for p in catalog_paths if p.stem == args.suite + "_tests"]
    if not catalog_paths:
        print("未找到测试目录文件。")
        return 2

    cache = {}
    suites_report = []
    total = passed = 0

    for catalog_path in catalog_paths:
        catalog = load_json(catalog_path)
        suite = catalog.get("suite", catalog_path.stem)
        print("[%s] %s" % (suite, catalog.get("description", "")))
        cases_report = []
        for case in catalog.get("cases", []):
            total += 1
            case_path = TESTS_DIR / case["file"]
            key = str(case_path.resolve())
            if key not in cache:
                dossier = flt_core.load_json(str(case_path))
                cache[key] = (dossier, flt_core.run_all_checks(
                    dossier, root=str(TESTS_DIR / "fixtures")))
            dossier, result = cache[key]
            failures = evaluate(case.get("assertions") or {}, result)
            ok = not failures
            passed += 1 if ok else 0
            print("  %s %-34s 门禁=%-6s 检查=%d" %
                  ("PASS" if ok else "FAIL", case["id"],
                   result["summary"]["gate"], len(result["verifications"])))
            for failure in failures:
                print("       - %s" % failure)
            cases_report.append({
                "id": case["id"],
                "file": case["file"],
                "purpose": case.get("purpose", ""),
                "passed": ok,
                "failures": failures,
                "gate": result["summary"]["gate"],
                "coverage": result["coverage"],
                "check_results": {v["check_code"]: v["result"] for v in result["verifications"]},
                "finding_counts": dict(sorted(codes_of(result).items())),
            })
        suites_report.append({
            "suite": suite,
            "description": catalog.get("description", ""),
            "cases": cases_report,
        })

    print("\n结果：%d/%d 断言组通过；执行档案 %d 个。" % (passed, total, len(cache)))
    for suite in suites_report:
        for case in suite["cases"]:
            cov = case["coverage"]
            print("  %-34s 门禁=%-6s 覆盖率 %.2f/%.2f/%.2f/%.2f" % (
                case["id"], case["gate"],
                cov.get("identified_ratio") or 0,
                cov.get("penetrated_ratio") or 0,
                cov.get("unpenetrable_ratio") or 0,
                cov.get("undisclosed_ratio") or 0))

    report = {
        "runner": "flt-standard-tests",
        "version": flt_core.VERSION,
        "generated_at": os.environ.get("FLT_GENERATED_AT", "2026-12-12T00:00:00+08:00"),
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "ok": passed == total,
        "executed_files": sorted(str(Path(path).relative_to(ROOT)) for path in cache),
        "suites": suites_report,
    }
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print("报告已写入：%s" % args.out)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
