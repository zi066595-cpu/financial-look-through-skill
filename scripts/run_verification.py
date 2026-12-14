#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立验证器：执行 V01–V16，输出验证记录、覆盖率与门禁。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core


def main():
    parser = argparse.ArgumentParser(description="FLT 独立验证（V01–V16）")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--root", help="证据归档根目录")
    parser.add_argument("--require-archive-files", action="store_true")
    parser.add_argument("--out", help="验证结果 JSON")
    parser.add_argument("--report-out", help="报告 JSON（report.schema.json）")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    root = args.root or str(Path(args.dossier).resolve().parent)
    result = core.run_all_checks(dossier, root, args.require_archive_files)
    summary = result["summary"]
    payload = {
        "dossier_id": dossier.get("dossier_id"),
        "skill_version": core.VERSION,
        "as_of_date": dossier.get("as_of_date"),
        "summary": summary,
        "coverage": result["coverage"],
        "verifications": result["verifications"],
        "findings": result["findings"],
        "structure_findings": result["structure_findings"],
    }
    if args.out:
        core.dump_json(payload, args.out)
    if args.report_out:
        core.dump_json(core.build_report(dossier, result), args.report_out)

    if not args.quiet:
        print("独立验证：%s（%s）" % (dossier.get("dossier_id"), dossier.get("mode")))
        print("  %-4s %-16s %s" % ("项", "结果", "错误/警告"))
        for item in result["verifications"]:
            errors = len([f for f in item["findings"] if f["severity"] == "ERROR"])
            warns = len([f for f in item["findings"] if f["severity"] == "WARN"])
            print("  %-4s %-16s E%d / W%d" % (item["check_code"], item["result"], errors, warns))
        print("  合计：PASS %d / FAIL %d / PARTIAL %d / NOT_VERIFIABLE %d / CONFLICT %d" % (
            summary["pass"], summary["fail"], summary["partial"],
            summary["not_verifiable"], summary["conflict"]))
        print("  门禁：%s ｜ 收敛：%s" % (summary["gate"], summary["converged"]))
        cov = result["coverage"]
        print("  覆盖率：已识别 %s ｜ 已穿透 %s ｜ 无法穿透 %s ｜ 未披露 %s" % (
            cov["identified_ratio"], cov["penetrated_ratio"],
            cov["unpenetrable_ratio"], cov["undisclosed_ratio"]))
    return 0 if summary["gate"] == "PASSED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
