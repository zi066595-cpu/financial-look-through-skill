#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""持仓校验：金额、单位、比例、日期一致性。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core


def main():
    parser = argparse.ArgumentParser(description="FLT 持仓校验（V02/V04/V05）")
    parser.add_argument("--dossier", required=True, help="dossier.json 路径")
    parser.add_argument("--out", help="结果 JSON 输出路径")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    findings = []
    results = {}
    for code, func in (("V02", core.check_v02), ("V04", core.check_v04), ("V05", core.check_v05)):
        item_findings, result, method, values = func(dossier)
        findings.extend(item_findings)
        results[code] = {"result": result, "method": method, "values": values, "findings": item_findings}

    summary = {
        "dossier_id": dossier.get("dossier_id"),
        "checks": results,
        "findings": findings,
        "error_count": len(core.error_findings(findings)),
        "warning_count": len([f for f in findings if f["severity"] == "WARN"]),
    }
    if args.out:
        core.dump_json(summary, args.out)
    if not args.quiet:
        print("持仓校验：%s" % dossier.get("dossier_id"))
        for item in findings:
            print("  [%s][%s] %s" % (item["severity"], item["code"], item["message"]))
        print("  结果：ERROR %d / WARN %d" % (summary["error_count"], summary["warning_count"]))
        print("  V02=%s V04=%s V05=%s" % tuple(results[c]["result"] for c in ("V02", "V04", "V05")))
    return 0 if summary["error_count"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
