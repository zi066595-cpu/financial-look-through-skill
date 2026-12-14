#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""产品专项验证测试：基金、ETF、联接、FOF、REIT 合成夹具与缺陷注入。"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validate_product_specific as vps

PROFILES = TESTS / "fixtures" / "product-profiles"
records = []


def load(name):
    return json.loads((PROFILES / name).read_text(encoding="utf-8"))


def run_case(tid, desc, file, expected_status):
    d = load(file)
    result = vps.verify(d)
    ok = result["status"] == expected_status
    records.append({"id": tid, "description": desc, "kind": "baseline", "ok": ok,
                    "expected": expected_status, "actual": result["status"],
                    "checks": result["checks"]})
    return result


def inject(tid, desc, file, mutation, check_id, expected_check_status, baseline_status=None):
    d = copy.deepcopy(load(file))
    mutation(d)
    result = vps.verify(d)
    found = [c for c in result["checks"] if c["id"] == check_id and c["status"] == expected_check_status]
    ok = bool(found) and (baseline_status is None or result["status"] == baseline_status)
    records.append({"id": tid, "description": desc, "kind": "negative", "ok": ok,
                    "expected": "%s:%s" % (check_id, expected_check_status), "actual": result["status"],
                    "checks": result["checks"], "found": found})


run_case("F01", "股票基金基线", "synthetic-equity-fund.json", "PASS")
run_case("F02", "债券基金基线", "synthetic-bond-fund.json", "PASS")
run_case("F03", "货币基金基线", "synthetic-money-market-fund.json", "PASS")
run_case("F04", "指数基金基线", "synthetic-index-fund.json", "PASS")
run_case("F05", "ETF 完全复制基线（权重差异 PARTIAL）", "synthetic-etf-physical.json", "PARTIAL")
run_case("F06", "ETF 抽样复制基线（成份差异 PARTIAL）", "synthetic-etf-sampling.json", "PARTIAL")
run_case("F07", "ETF 联接基金基线", "synthetic-etf-feeder.json", "PASS")
run_case("F08", "FOF 基线", "synthetic-fof.json", "PASS")
run_case("F09", "REIT 接口态基线", "synthetic-reit.json", "PARTIAL")

inject("N01", "基金资产组合金额超过净值", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"]["asset_allocation"].append({"name": "其他", "amount": 200000000, "ratio": 0.2}),
       "PS-FUND-ALLOC-AMOUNT", "FAIL")
inject("N02", "基金前十大超过 10 条", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"]["top10_stocks"].extend(
           [{"code": "600%03d" % i, "name": "超限%d" % i, "amount": 1000000, "ratio": 0.001} for i in range(50, 62)]),
       "PS-FUND-TOP10-COUNT", "FAIL")
inject("N03", "基金前十权重合计超过 100%", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"]["top10_stocks"][0].update({"ratio": 1.2}),
       "PS-FUND-TOP10-RATIO", "FAIL")
inject("N04", "基金代码非 6 位", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"].update({"fund_code": "12345"}),
       "PS-FUND-CODE", "WARN")
inject("N05", "基金份额非正", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"].update({"units": 0}),
       "PS-FUND-UNITS", "FAIL")
inject("N06", "声称完整组合但无资产组合", "synthetic-equity-fund.json",
       lambda d: (d["fund_profile"].update({"holding_disclosure_level": "FULL_PORTFOLIO"}),
                  d["fund_profile"].update({"asset_allocation": []})),
       "PS-FUND-FULL-CLAIM", "FAIL")
inject("N07", "债券基金前五大超过 5 条", "synthetic-bond-fund.json",
       lambda d: d["fund_profile"]["top5_bonds"].append(
           {"code": "102600099", "name": "超限债券", "amount": 1000000, "ratio": 0.001}),
       "PS-FUND-TOP5-COUNT", "FAIL")
inject("N08", "货币基金资产组合金额超过净值", "synthetic-money-market-fund.json",
       lambda d: d["fund_profile"]["asset_allocation"].append({"name": "其他", "amount": 200000000, "ratio": 0.2}),
       "PS-FUND-ALLOC-AMOUNT", "FAIL")
inject("N09", "指数基金前十大超过 10 条", "synthetic-index-fund.json",
       lambda d: d["fund_profile"]["top10_stocks"].append(
           {"code": "600099", "name": "超限", "amount": 1000000, "ratio": 0.001}),
       "PS-FUND-TOP10-COUNT", "FAIL")
inject("N10", "ETF 只有指数成份没有实际持仓", "synthetic-etf-physical.json",
       lambda d: d["etf_profile"].update({"actual_holdings": []}),
       "PS-ETF-ACTUAL-MISSING", "FAIL")
inject("N11", "ETF 只有 PCF 没有实际持仓", "synthetic-etf-physical.json",
       lambda d: d["etf_profile"].update({"actual_holdings": [], "index_constituents": []}),
       "PS-ETF-PCF-AS-ACTUAL", "FAIL")
inject("N12", "ETF 实际持仓权重合计超过 100%", "synthetic-etf-physical.json",
       lambda d: d["etf_profile"]["actual_holdings"][0].update({"weight": 0.75}),
       "PS-ETF-ACTUAL-WEIGHT", "FAIL")
inject("N13", "PCF 日与持仓报告期不同必须保留 INFO", "synthetic-etf-physical.json",
       lambda d: None, "PS-ETF-PCF-DATE", "INFO", "PARTIAL")
inject("N14", "ETF 现金替代权重过高", "synthetic-etf-physical.json",
       lambda d: d["etf_profile"].update({"cash_substitution": [{"code": "CASH", "name": "现金替代", "weight": 0.25}]}),
       "PS-ETF-CASH-SUB", "PARTIAL")
inject("N15", "ETF 复制方式未知", "synthetic-etf-physical.json",
       lambda d: d["etf_profile"].update({"replication_method": "UNKNOWN"}),
       "PS-ETF-REPLICATION", "PARTIAL")
inject("N16", "ETF 联接缺少目标 ETF", "synthetic-etf-feeder.json",
       lambda d: d["etf_profile"]["feeder_relationship"].update({"target_etf": None}),
       "PS-ETF-FEEDER-TARGET", "FAIL")
inject("N17", "ETF 联接持有比例非法", "synthetic-etf-feeder.json",
       lambda d: d["etf_profile"]["feeder_relationship"].update({"holding_ratio": 1.2}),
       "PS-ETF-FEEDER-RATIO", "FAIL")
inject("N18", "ETF 联接目标未登记为资产节点", "synthetic-etf-feeder.json",
       lambda d: d.update({"assets": []}),
       "PS-ETF-FEEDER-TARGET-NODE", "FAIL")
inject("N19", "FOF 子基金缺少专项档案", "synthetic-fof.json",
       lambda d: d["assets"][0].pop("fund_profile"),
       "PS-FOF-CHILD-PROFILE", "PARTIAL")
inject("N20", "REIT 未提供专项档案", "synthetic-reit.json",
       lambda d: d.pop("reit_profile"),
       "PS-REIT-INTERFACE", "PARTIAL")
inject("N21", "ETF 实际持仓与指数成份存在差异", "synthetic-etf-sampling.json",
       lambda d: None, "PS-ETF-CONSTITUENT-DIFF", "PARTIAL", "PARTIAL")
inject("N22", "ETF 实际权重与指数权重存在差异", "synthetic-etf-physical.json",
       lambda d: None, "PS-ETF-WEIGHT-DIFF", "PARTIAL", "PARTIAL")
inject("N23", "基金资产类别比例合计超过 100%", "synthetic-equity-fund.json",
       lambda d: d["fund_profile"]["asset_allocation"][0].update({"ratio": 1.2}),
       "PS-FUND-ALLOC-RATIO", "FAIL")
inject("N24", "债券基金前五大权重合计超过 100%", "synthetic-bond-fund.json",
       lambda d: d["fund_profile"]["top5_bonds"][0].update({"ratio": 1.1}),
       "PS-FUND-TOP5-RATIO", "FAIL")
inject("N25", "ETF 现金替代正常仅作 INFO/PARTIAL", "synthetic-etf-sampling.json",
       lambda d: d["etf_profile"].update({"cash_substitution": [{"code": "CASH", "name": "现金替代", "weight": 0.25}]}),
       "PS-ETF-CASH-SUB", "PARTIAL", "PARTIAL")
inject("N26", "联接基金自身资产组合超过净值", "synthetic-etf-feeder.json",
       lambda d: d["fund_profile"]["asset_allocation"].append({"name": "其他", "amount": 100000000, "ratio": 0.2}),
       "PS-FUND-ALLOC-AMOUNT", "FAIL")
inject("N27", "FOF 自身资产组合超过净值", "synthetic-fof.json",
       lambda d: d["fund_profile"]["asset_allocation"].append({"name": "其他", "amount": 100000000, "ratio": 0.15}),
       "PS-FUND-ALLOC-AMOUNT", "FAIL")
inject("N28", "ETF 目标 ETF 缺少专项档案", "synthetic-etf-feeder.json",
       lambda d: d["assets"][0].pop("etf_profile"),
       "PS-ETF-FEEDER-TARGET-PROFILE", "PARTIAL", "PARTIAL")
inject("N29", "REIT 缺少基础设施类型", "synthetic-reit.json",
       lambda d: d["reit_profile"].pop("property_type"),
       "PS-REIT-PROPERTY", "FAIL")
inject("N30", "REIT 缺少评估值", "synthetic-reit.json",
       lambda d: d["reit_profile"].pop("valuation_amount"),
       "PS-REIT-VALUATION", "PARTIAL", "PARTIAL")
inject("N31", "ETF 实际与指数权重差异保留", "synthetic-etf-physical.json",
       lambda d: None, "PS-ETF-WEIGHT-DIFF", "PARTIAL", "PARTIAL")

report = {
    "suite": "FLT v1.2.0 product-specific tests (synthetic contract fixtures)",
    "data_quality_flag": "SYNTHETIC_CONTRACT_FIXTURE_NOT_REAL",
    "total": len(records),
    "passed": sum(1 for r in records if r["ok"]),
    "failed": sum(1 for r in records if not r["ok"]),
    "tests": records,
}
(TESTS / "product-specific-test-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in records:
    if not r["ok"]:
        print("FAIL", r["id"], r["description"], r.get("expected"), r.get("actual"))
sys.exit(0 if report["failed"] == 0 else 1)
