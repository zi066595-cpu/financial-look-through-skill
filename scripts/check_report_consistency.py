#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 报告与结构化档案一致性检查。

在最终报告生成前后核对：
- 载体总数、分类数量；
- 费用计费基数、时点折算金额、期间状态；
- 持仓日期、净值日期；
- 报告金额与 dossier 金额；
- 结论是否带证据。

发现不一致时输出明确警告并定位冲突字段，不静默选择数字，不覆盖原始数据。

用法：
    python scripts/check_report_consistency.py --dossier dossier.json \
        --report-json report.json --report-md report.md
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import calc_fees
import check_carriers
import validate_dates


def _marker(md_text, name):
    match = re.search(r"<!--\s*%s:\s*(\{.*?\})\s*-->" % re.escape(name), md_text, re.S)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except json.JSONDecodeError:
        return None


def _amount(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), 2)
    return None


def check(dossier, report=None, report_md=""):
    findings = []

    def add(code, ok, message, field="", severity="ERROR"):
        findings.append({"code": code, "ok": bool(ok), "severity": severity,
                         "message": message, "field": field})

    product = (dossier.get("products") or [{}])[0]

    # 1. 载体
    register = ((dossier.get("x_extensions") or {}).get("carriers") or {})
    if register:
        agg = check_carriers.check_register(register)
        items = register.get("items") or []
        add("RC01_CARRIER_TOTAL",
            agg["carrier_total"] == len(items),
            "载体总数与逐项清单一致（%d）。" % len(items) if agg["carrier_total"] == len(items)
            else "载体总数 %d 与逐项清单 %d 不一致。" % (agg["carrier_total"], len(items)),
            "x_extensions.carriers.summary.carrier_total")
        summary = register.get("summary") or {}
        stated = summary.get("category_counts") or {}
        for category, value in stated.items():
            ok = int(value) == agg["category_counts"].get(str(category).upper(), 0)
            add("RC02_CARRIER_CATEGORY", ok,
                "分类 %s：报告 %s，逐项 %d。" % (category, value, agg["category_counts"].get(str(category).upper(), 0))
                if not ok else "分类 %s 一致（%s）。" % (category, value),
                "x_extensions.carriers.summary.category_counts.%s" % category)
        carrier_marker = _marker(report_md, "CARRIER-SUMMARY")
        if carrier_marker is not None:
            add("RC03_CARRIER_MARKER",
                int(carrier_marker.get("total", -1)) == len(items) and
                {str(k): int(v) for k, v in (carrier_marker.get("category_counts") or {}).items()} ==
                {str(k): int(v) for k, v in agg["category_counts"].items()},
                "报告内嵌载体汇总与档案一致。" if int(carrier_marker.get("total", -1)) == len(items)
                else "报告内嵌载体汇总与档案不一致。",
                "report.md#CARRIER-SUMMARY")

    # 2. 费用
    fees = ((dossier.get("x_extensions") or {}).get("fees") or {})
    if fees:
        calc = calc_fees.compute_fees(fees, product.get("net_assets"))
        point = calc["point_in_time"]
        marker = _marker(report_md, "FEE-SUMMARY")
        if marker is not None:
            stated_total = _amount(marker.get("known_amount_total_per_year"))
            ok = (stated_total is None and point["known_amount_total_per_year"] is None) or \
                 (stated_total is not None and point["known_amount_total_per_year"] is not None and
                  abs(stated_total - point["known_amount_total_per_year"]) <= 0.02)
            add("RC04_FEE_AMOUNT", ok,
                "报告费用合计与复算一致。" if ok else
                "报告费用合计 %s 与复算 %.2f 不一致。" %
                (stated_total, point["known_amount_total_per_year"] or 0),
                "report.md#FEE-SUMMARY.known_amount_total_per_year")
            stated_burden = marker.get("product_level_burden_pct")
            ok = (stated_burden is None and point["product_level_burden_pct"] is None) or \
                 (stated_burden is not None and point["product_level_burden_pct"] is not None and
                  abs(float(stated_burden) - point["product_level_burden_pct"]) <= 1e-6)
            add("RC05_FEE_BURDEN", ok,
                "报告时点折算费率与复算一致。" if ok else
                "报告时点折算费率 %s 与复算 %s 不一致。" %
                (stated_burden, point["product_level_burden_pct"]),
                "report.md#FEE-SUMMARY.product_level_burden_pct")
            stated_period = marker.get("period_status")
            add("RC06_FEE_PERIOD", stated_period == calc["period_actual"]["status"],
                "报告期间费用状态与计算一致（%s）。" % stated_period
                if stated_period == calc["period_actual"]["status"] else
                "报告期间费用状态 %s 与计算 %s 不一致。" %
                (stated_period, calc["period_actual"]["status"]),
                "report.md#FEE-SUMMARY.period_status")
            stated_basis = marker.get("bases")
            actual_bases = sorted({row.get("rate_basis") for row in
                                   (calc["contract_nominal"]["product_level"] or []) if row.get("rate_basis")})
            add("RC07_FEE_BASIS", sorted(stated_basis or []) == actual_bases,
                "报告计费基数与档案一致。" if sorted(stated_basis or []) == actual_bases else
                "报告计费基数 %s 与档案 %s 不一致。" % (stated_basis, actual_bases),
                "report.md#FEE-SUMMARY.bases")

    # 3. 日期
    dates = validate_dates.validate_dates(dossier)
    if dates["status"] != "NOT_APPLICABLE":
        md = ((dossier.get("x_extensions") or {}).get("market_data") or {})
        add("RC08_HOLDING_DATE", bool(md.get("holding_date")),
            "报告持仓日期明确：%s。" % md.get("holding_date") if md.get("holding_date")
            else "报告未明确持仓日期。", "x_extensions.market_data.holding_date")
        add("RC09_NAV_DATE", bool(md.get("nav_as_of")),
            "报告净值日期明确：%s。" % md.get("nav_as_of") if md.get("nav_as_of")
            else "报告未明确净值日期。", "x_extensions.market_data.nav_as_of")
        if md.get("holding_date") and md["holding_date"] not in report_md:
            add("RC10_HOLDING_NOT_IN_REPORT", False,
                "报告正文未出现持仓日期 %s。" % md["holding_date"], "report.md")
        if md.get("nav_as_of") and md["nav_as_of"] not in report_md:
            add("RC11_NAV_NOT_IN_REPORT", False,
                "报告正文未出现净值日期 %s。" % md["nav_as_of"], "report.md")

    # 4. 报告金额
    if report:
        summary_net = _amount((report.get("product_summary") or {}).get("net_assets"))
        dossier_net = _amount(product.get("net_assets"))
        if summary_net is not None and dossier_net is not None:
            add("RC12_REPORT_NET_ASSETS", abs(summary_net - dossier_net) <= 0.02,
                "报告净资产与档案一致（%.2f）。" % dossier_net if abs(summary_net - dossier_net) <= 0.02
                else "报告净资产 %.2f 与档案 %.2f 不一致。" % (summary_net, dossier_net),
                "report.json#product_summary.net_assets")
        for idx, conclusion in enumerate(report.get("conclusions") or []):
            if not (conclusion.get("evidence_ids") or []):
                add("RC13_CONCLUSION_NO_EVIDENCE", False,
                    "第 %d 条结论没有证据编号。" % (idx + 1), "report.json#conclusions[%d]" % idx)

    errors = [x for x in findings if not x["ok"] and x["severity"] == "ERROR"]
    return {
        "status": "PASS" if not errors else "FAIL",
        "checks": findings,
        "messages": [x["message"] for x in findings if not x["ok"]],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="FLT 报告与档案一致性检查")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--report-json")
    parser.add_argument("--report-md")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    report = json.loads(Path(args.report_json).read_text(encoding="utf-8")) if args.report_json else None
    report_md = Path(args.report_md).read_text(encoding="utf-8") if args.report_md else ""
    result = check(dossier, report, report_md)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())