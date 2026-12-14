#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""穿透敞口与覆盖率计算：路径、合并敞口、分区、主体敞口。"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core


def build_exposure(dossier):
    graph = core.Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, cycles = graph.enumerate_paths(root)
    path_rows = []
    consolidated = {}
    by_sector = {}
    by_flag = {}
    sector_unresolved = set()

    for index, path in enumerate(paths, start=1):
        if len(path) < 2:
            continue
        exposure, shares = graph.path_exposure(path)
        leaf = path[-1]
        node = graph.nodes.get(leaf)
        if not node or node["kind"] != "asset":
            continue
        asset = node["obj"]
        key = core.canonical_key(asset)
        status, bucket = graph.classify_leaf(leaf)
        path_id = "PATH-%04d" % index
        path_rows.append({
            "path_id": path_id,
            "depth": len(path) - 1,
            "nodes": path,
            "node_names": [graph.nodes[n]["name"] for n in path],
            "terminal_id": leaf,
            "terminal_name": node["name"],
            "terminal_type": node["type"],
            "asset_class": asset.get("asset_class"),
            "exposure_amount": round(exposure, 2) if exposure is not None else None,
            "shares": [round(s, 6) for s in shares],
            "coverage_bucket": bucket,
            "status": status,
            "evidence_ids": asset.get("evidence_ids", []),
        })

        row = consolidated.setdefault(key, {
            "canonical_key": key,
            "asset_name": node["name"],
            "asset_class": asset.get("asset_class"),
            "exposure_amount": 0.0,
            "path_ids": [],
            "terminal_status": status,
        })
        if exposure is not None:
            row["exposure_amount"] += exposure
        row["path_ids"].append(path_id)

        sector = asset.get("issuer_sector")
        if isinstance(sector, str) and sector.strip().upper() in ("", "UNKNOWN", "UNDISCLOSED"):
            sector = None
        sector_status = asset.get("issuer_sector_status") or ("CONFIRMED" if sector else "UNKNOWN")
        if sector:
            by_sector.setdefault(sector, {}).setdefault(sector_status, 0.0)
            if exposure is not None:
                by_sector[sector][sector_status] += exposure
        else:
            sector_unresolved.add(asset.get("asset_id") or asset.get("canonical_key") or "UNKNOWN")
        for flag in asset.get("risk_flags", []) or []:
            by_flag.setdefault(flag, 0.0)
            if exposure is not None:
                by_flag[flag] += exposure

    consolidated_rows = []
    for key, row in sorted(consolidated.items()):
        row["exposure_amount"] = round(row["exposure_amount"], 2)
        row["path_count"] = len(row["path_ids"])
        row["multi_path"] = len(row["path_ids"]) > 1
        consolidated_rows.append(row)

    all_node_sum = sum(n["amount_cny"] for n in graph.nodes.values()
                       if n["kind"] == "asset" and n["amount_cny"] is not None)
    leaf_sum = sum(r["exposure_amount"] for r in path_rows if r["exposure_amount"] is not None)

    coverage = core.compute_coverage(dossier, graph)
    units = core.portfolio_units(dossier, graph)
    category_rows = [{
        "category_id": row["category_id"],
        "category_name": row["category_name"],
        "category_type": row["category_type"],
        "amount": row["amount"],
        "bucket": row["bucket"],
        "overlap_status": row["overlap_status"],
        "included_asset_ids": row["included_asset_ids"],
        "counted": row["counted"],
    } for row in units["category_rows"]]
    findings = []
    if sector_unresolved:
        sample = "、".join(sorted(sector_unresolved)[:5])
        findings.append(core.finding(
            "SECTOR_UNRESOLVED",
            "%d 个资产缺少已确认的发行人行业（示例：%s）；保留 UNKNOWN，脚本不做实体推断。"
            % (len(sector_unresolved), sample),
            target_type="asset", target_id=sample, severity="WARNING"))
    for func in (core.check_v04, core.check_v05, core.check_v14):
        item_findings, _result, _method, _values = func(dossier) if func is not core.check_v14 \
            else func(dossier, coverage)
        findings.extend(item_findings)

    return {
        "dossier_id": dossier.get("dossier_id"),
        "as_of_date": dossier.get("as_of_date"),
        "coverage": coverage,
        "balance_sheet": core.balance_sheet((dossier.get("products") or [{}])[0]),
        "category_assets": category_rows,
        "overlap": coverage.get("overlap"),
        "leverage": coverage.get("leverage"),
        "paths": path_rows,
        "consolidated": consolidated_rows,
        "by_issuer_sector": {
            sector: {status: round(amount, 2) for status, amount in statuses.items()}
            for sector, statuses in sorted(by_sector.items())
        },
        "by_issuer_sector_note": "行业只取 AI 写入的 issuer_sector；缺失保留 UNKNOWN 并列入 findings，脚本不做实体推断。",
        "sector_unresolved_count": len(sector_unresolved),
        "by_risk_flag": {flag: round(amount, 2) for flag, amount in sorted(by_flag.items())},
        "reconciliation": {
            "all_node_sum": round(all_node_sum, 2),
            "leaf_path_sum": round(leaf_sum, 2),
            "double_count_delta": round(all_node_sum - leaf_sum, 2),
            "note": "all_node_sum 同时包含载体与其子资产，禁止用于敞口合计；leaf_path_sum 才是合并敞口。",
        },
        "cycles": cycles,
        "findings": findings,
    }


def main():
    parser = argparse.ArgumentParser(description="FLT 敞口与覆盖率计算")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--out")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    result = build_exposure(dossier)
    if args.out:
        core.dump_json(result, args.out)
    if not args.quiet:
        cov = result["coverage"]
        print("敞口计算：%s" % result["dossier_id"])
        print("  路径 %d 条；合并资产 %d 个" % (len(result["paths"]), len(result["consolidated"])))
        print("  已穿透 %.2f / 无法穿透 %.2f / 未披露 %.2f / 总额 %s" % (
            cov["penetrated_amount"], cov["unpenetrable_amount"],
            cov["undisclosed_amount"], cov["total_accountable"]))
        print("  覆盖率：已识别 %s，已穿透 %s" % (cov["identified_ratio"], cov["penetrated_ratio"]))
        print("  重复差额（禁止使用）：%.2f" % result["reconciliation"]["double_count_delta"])
        cat_rows = result["category_assets"]
        if cat_rows:
            print("  类别级资产 %d 类；类别金额合计 %.2f" % (
                len(cat_rows), sum((r["amount"] or 0) for r in cat_rows)))
        lev = result["leverage"] or {}
        print("  资产负债：净资产 %s / 总资产 %s / 总负债 %s / 恒等式 %s / 杠杆 %s" % (
            lev.get("net_assets"), lev.get("total_assets"), lev.get("total_liabilities"),
            lev.get("identity_status"), lev.get("leverage_ratio")))
        flags = result["by_risk_flag"]
        if flags:
            print("  风险标签敞口：" + ", ".join("%s=%.2f" % (k, v) for k, v in flags.items()))
    return 1 if core.error_findings(result["findings"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
