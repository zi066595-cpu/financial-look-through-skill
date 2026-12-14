#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""20 类边界与缺陷注入测试：每项都必须被独立验证器发现。"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import flt_core as core
import validate_product_specific as vps
import diff_cross_platform as cpd

BASE = json.loads((TESTS / "fixtures" / "case-006-v12-platform.json").read_text(encoding="utf-8"))
PROFILE = TESTS / "fixtures" / "product-profiles"
records = []


def asset(d, aid):
    return next(a for a in d["assets"] if a["asset_id"] == aid)


def risk(d, rid):
    return next(r for r in d["risks"] if r["risk_id"] == rid)


def evidence(d, eid):
    return next(e for e in d["evidence"] if e["evidence_id"] == eid)


def bond_master(d, bm_id):
    return next(m for m in d["bond_masters"] if m["bond_master_id"] == bm_id)


def ps_case(tid, desc, file, mutate, check_id, expected):
    d = json.loads((PROFILE / file).read_text(encoding="utf-8"))
    mutate(d)
    result = vps.verify(d)
    found = [c for c in result["checks"] if c["id"] == check_id and c["status"] == expected]
    records.append({"id": tid, "description": desc, "ok": bool(found), "expected": check_id + ":" + expected,
                    "actual": result["checks"]})


def run(tid, desc, check_fn, mutate, code):
    d = copy.deepcopy(BASE)
    mutate(d)
    try:
        result = check_fn(d)
        findings = result[0] if isinstance(result, tuple) else result
        codes = [f.get("code") for f in findings]
        status = result[1] if isinstance(result, tuple) else "STRUCTURE"
    except Exception as exc:
        records.append({"id": tid, "description": desc, "ok": False, "error": repr(exc)})
        return
    records.append({"id": tid, "description": desc, "ok": code in codes, "expected": code,
                    "actual_codes": codes, "status": status})


run("I01", "缺失官方身份资料", core.check_v01,
    lambda d: d["products"][0].update({"identity_confidence": "UNCONFIRMED"}), "F010")
run("I02", "PDF 归档不可访问", core.check_v15,
    lambda d: evidence(d, "EV-0007").pop("archive", None), "F016")
run("I03", "PDF 扫描件无 OCR 文本", core.check_v03,
    lambda d: (evidence(d, "EV-0007").update({"original_text": "", "extraction_method": "SCAN_NO_OCR"}),
               asset(d, "AST-0007").update({"extraction_method": "SCAN_NO_OCR"})), "F011")
run("I04", "搜索无结果与资料不存在混同", core.check_v25,
    lambda d: [s.update({"status": "NO_RESULT"}) for s in d["retrieval_plan"]["searches"]], "F031")
run("I05", "同一债券多种简称模糊确认", core.check_v19,
    lambda d: (bond_master(d, "BM-0004").update({"mapping_method": "FUZZY_NAME", "mapping_status": "UNIQUE_MAPPING"}),
               asset(d, "AST-0007").update({"bond_master_id": "BM-0004"})), "F025")
run("I06", "债券发行人更名缺少变更证据", core.check_v19,
    lambda d: bond_master(d, "BM-0001").update({"issuer_former_names": ["旧主体名称"]}), "F025")
ps_case("I07", "ETF 以指数成份冒充实际持仓", "synthetic-etf-physical.json",
        lambda d: d["etf_profile"].update({"actual_holdings": []}), "PS-ETF-ACTUAL-MISSING", "FAIL")
run("I08", "历史报告与当前报告混用", core.check_v20,
    lambda d: (d["assets"].append({**copy.deepcopy(asset(d, "AST-0007")), "asset_id": "AST-HIST",
                                   "view_type": "HISTORICAL_SNAPSHOT", "report_date": "2025-06-30"}),
               d["relationships"].append({"relationship_id": "REL-H", "relation_type": "INVESTS_IN",
                                          "from_node": "AST-0001", "to_node": "AST-HIST",
                                          "report_date": "2025-06-30", "status": "FULL",
                                          "evidence_ids": ["EV-0007"]})), "F026")
run("I09", "多层基金嵌套父子重复计量", core.check_v20,
    lambda d: (d["assets"].append({**copy.deepcopy(asset(d, "AST-0002")), "asset_id": "AST-DUP",
                                   "view_type": "PRE_LOOKTHROUGH"}),
               d["relationships"].append({"relationship_id": "REL-DUP", "relation_type": "INVESTS_IN",
                                          "from_node": "PRD-0001", "to_node": "AST-DUP",
                                          "report_date": "2026-09-30", "status": "FULL",
                                          "evidence_ids": ["EV-0007"]})), "F026")
run("I10", "同一底层资产多路径未合并", core.check_v20,
    lambda d: asset(d, "AST-0007").pop("multi_path_group_id"), "F026")
run("I11", "载体份额未知仍给数值", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_UNAVAILABLE",
                                            "parent_ownership_share": 1.0}), "F024")
run("I12", "单一投资人但存在多项底层资产", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SOLE_INVESTOR_PRESUMPTION",
                                            "share_presumption": {
                                                "sole_investor_evidence": "唯一委托人",
                                                "carrier_structure": "集合信托",
                                                "other_investors": False,
                                                "other_assets": True,
                                                "liabilities_or_subordination": "无",
                                                "nav_reconciliation": "一致",
                                                "scope": "本报告期",
                                                "invalidation_conditions": "新增资产失效"}}), "F024")
run("I13", "资产金额口径冲突", core.check_v17,
    lambda d: risk(d, "RSK-0001")["amount_detail"].update({"amount_type": "PRODUCT_NET_ASSETS"}), "F023")
run("I14", "风险金额占位符无资产依据", core.check_v17,
    lambda d: (risk(d, "RSK-0001").update({"exposure_asset_ids": []}),
               risk(d, "RSK-0001")["amount_detail"].update({"amount_type": "CALCULATED_EXPOSURE"})), "F023")
run("I15", "资产类别错误", core.check_v22,
    lambda d: d.update({"category_assets": [{
        "category_id": "CAT-BAD", "category_type": "NOT_A_CATEGORY", "category_name": "错误类别",
        "category_amount": 100000000, "category_ratio": 0.1, "reporting_period": "2026-09-30",
        "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0007", "evidence_id": "EV-0007",
        "lookthrough_status": "IDENTIFIED",
        "amount_detail": {"amount_value": 100000000, "currency": "CNY", "amount_type": "CASH_BALANCE",
                          "amount_unit": "YUAN", "valuation_basis": "CASH_VALUE",
                          "valuation_date": "2026-09-30", "reporting_period": "2026-09-30",
                          "source_id": "EV-0007", "evidence_id": "EV-0007",
                          "confidence_status": "CONFIRMED_AMOUNT", "calculation_method": "CATEGORY"}}]}), "F028")
run("I16", "风险金额占位且超出资产总额", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_amount": 2000000000}), "F023")
run("I17", "历史调查快照进入当前五分区", lambda d: core.check_v21(d, d["coverage"]),
    lambda d: (d["assets"].append({**copy.deepcopy(asset(d, "AST-0007")), "asset_id": "AST-H2",
                                   "view_type": "HISTORICAL_SNAPSHOT", "report_date": "2025-06-30"}),
               d["coverage"].update({"total_accountable": 1200000000, "penetrated_amount": 1100000000})), "F027")
run("I18", "过期资料仍标 CURRENT", core.check_v24,
    lambda d: d["products"][0].update({"report_date": "2024-01-01", "freshness_status": "CURRENT"}), "F030")
run("I19", "retrieval_plan 为空壳", core.check_v25,
    lambda d: d.update({"retrieval_plan": {}}), "F031")
run("I20", "同一资产穿透前后重复进入最终合计", core.check_v20,
    lambda d: (d["assets"].append({**copy.deepcopy(asset(d, "AST-0007")), "asset_id": "AST-PRE",
                                   "view_type": "PRE_LOOKTHROUGH"}),
               d["relationships"].append({"relationship_id": "REL-P", "relation_type": "INVESTS_IN",
                                          "from_node": "AST-0001", "to_node": "AST-PRE",
                                          "report_date": "2026-09-30", "status": "FULL",
                                          "evidence_ids": ["EV-0007"]})), "F026")

# v1.2.1 专项缺陷注入（E01 / E02 / E03 / E05 / E06）

def cat_dossier(status="UNDISCLOSED", included=None, overlap="NOT_APPLICABLE"):
    d = copy.deepcopy(BASE)
    d["schema_version"] = "1.2.1"
    d["skill_version"] = "1.2.1"
    d["assets"] = []
    d["relationships"] = []
    d["risks"] = []
    d["products"][0]["disclosure_scope"] = "CATEGORY_AGGREGATE"
    d["category_assets"] = [{
        "category_id": "CAT-9001", "category_type": "MEDIUM_TERM_NOTE",
        "category_name": "中期票据（类别级披露）", "category_amount": 400000000,
        "category_ratio": 0.4, "reporting_period": "2026-09-30",
        "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0007", "evidence_id": "EV-0007",
        "lookthrough_status": status, "disclosure_scope": "CATEGORY_AGGREGATE",
        "overlap_status": overlap, "included_asset_ids": included or [],
        "amount_detail": {"amount_value": 400000000, "currency": "CNY",
                          "amount_type": "BOND_VALUATION", "amount_unit": "YUAN",
                          "valuation_basis": "MARKET_VALUE", "valuation_date": "2026-09-30",
                          "reporting_period": "2026-09-30", "source_id": "EV-0007",
                          "evidence_id": "EV-0007", "confidence_status": "CONFIRMED_AMOUNT",
                          "calculation_method": "CATEGORY_DISCLOSURE"},
    }]
    d["coverage"] = core.compute_coverage(d)
    return d


def e06_inject(d):
    d["coverage"].update({"undisclosed_amount": 0.0, "undisclosed_ratio": 0.0,
                          "identified_unresolved_amount": 400000000.0,
                          "identified_unresolved_ratio": 0.4})


run("I27", "E06：类别级 UNDISCLOSED 被错误归入已识别未折算", core.check_v21,
    e06_inject, "F027")


def e01_inject(d):
    d["products"][0].update({"total_assets": 1200000000, "total_liabilities": 0})
    d["coverage"] = core.compute_coverage(d)


run("I28", "E01：资产负债恒等式人为失衡", core.check_v21, e01_inject, "F027")


def e03_inject(d):
    base = json.loads((TESTS / "fixtures" / "case-006-v12-platform.json").read_text(encoding="utf-8"))
    base["schema_version"] = "1.2.1"
    base["skill_version"] = "1.2.1"
    cat = cat_dossier("UNAVAILABLE")["category_assets"][0]
    cat.update({"included_asset_ids": ["AST-0007"], "overlap_status": "NO_OVERLAP",
                "category_amount": 180000000})
    base["category_assets"] = [cat]
    base["coverage"] = core.compute_coverage(base)
    d.clear()
    d.update(base)


run("I29", "E03：类别汇总与逐笔明细重复计量", core.check_v04, e03_inject, "F008")


def e05_inject(d):
    built = cat_dossier("UNAVAILABLE")
    built["risks"] = [{
        "risk_id": "RSK-9001", "category": "R01", "title": "类别级城投敞口（越权确认）",
        "exposure_asset_ids": [], "category_asset_ids": ["CAT-9001"],
        "exposure_amount": 400000000, "exposure_ratio": 0.4, "ratio_denominator": "TOTAL_ASSETS",
        "confidence": "CONFIRMED", "status": "OPEN", "as_of_date": "2026-12-12",
        "evidence_ids": ["EV-0007"],
        "amount_detail": {"amount_value": 400000000, "currency": "CNY",
                          "amount_type": "CALCULATED_EXPOSURE", "amount_unit": "YUAN",
                          "valuation_basis": "GROSS_EXPOSURE", "valuation_date": "2026-09-30",
                          "reporting_period": "2026-09-30", "source_id": "EV-0007",
                          "evidence_id": "EV-0007", "confidence_status": "CONFIRMED_AMOUNT",
                          "calculation_method": "CATEGORY_EXPOSURE"},
        "notes": "", "x_extensions": {}}]
    built["coverage"] = core.compute_coverage(built)
    d.clear()
    d.update(built)


run("I30", "E05：只有类别证据却确认风险", lambda d: core.check_v17(d), e05_inject, "F023")


def e02_inject(d):
    d["retrieval_plan"]["carriers_to_lookthrough"] = []
    d["retrieval_plan"]["no_carrier_reason"] = "NO_NESTING"
    d["retrieval_plan"]["no_carrier_evidence_ids"] = ["EV-0007"]
    d["retrieval_plan"]["no_carrier_basis"] = "未检索即声明无嵌套载体"


run("I31", "E02：存在嵌套载体却声明 NO_NESTING", core.check_v25, e02_inject, "F031")

# 专项/跨平台缺陷

ps_case("I21", "ETF 指数与实际持仓不一致", "synthetic-etf-sampling.json", lambda d: None,
        "PS-ETF-CONSTITUENT-DIFF", "PARTIAL")
ps_case("I22", "PCF 日期与持仓报告期不一致", "synthetic-etf-physical.json", lambda d: None,
        "PS-ETF-PCF-DATE", "INFO")
ps_case("I23", "FOF 子基金缺少专项档案", "synthetic-fof.json", lambda d: d["assets"][0].pop("fund_profile"),
        "PS-FOF-CHILD-PROFILE", "PARTIAL")
ps_case("I24", "基金净资产下降导致组合超限", "synthetic-equity-fund.json",
        lambda d: d["fund_profile"].update({"nav": 900000000}), "PS-FUND-ALLOC-AMOUNT", "FAIL")
ps_case("I25", "基金份额变化后单位数非正", "synthetic-money-market-fund.json",
        lambda d: d["fund_profile"].update({"units": -1}), "PS-FUND-UNITS", "FAIL")


def cross_case(tid, desc):
    left = copy.deepcopy(BASE)
    left["producer"] = {"platform": "OPENAI", "model": "SYNTHETIC"}
    right = copy.deepcopy(BASE)
    right["producer"] = {"platform": "CLAUDE", "model": "SYNTHETIC"}
    right["risks"][0]["exposure_amount"] = 210000000
    result = cpd.compare(left, right)
    # v1.2.1 / E07：结论词汇由 MATERIAL_DIFF 细化为 MATERIAL_DIFFERENCE（五态规范）
    records.append({"id": tid, "description": desc, "ok": result["conclusion"] == "MATERIAL_DIFFERENCE",
                    "actual": result["conclusion"], "diff": result["diff"]})


cross_case("I26", "跨平台关键金额差异必须输出结构 diff")

report = {
    "suite": "FLT v1.2.0 defect injection tests",
    "total": len(records),
    "passed": sum(1 for r in records if r["ok"]),
    "failed": sum(1 for r in records if not r["ok"]),
    "tests": records,
}
(TESTS / "defect-injection-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                        encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in records:
    if not r["ok"]:
        print("FAIL", r["id"], r["description"], str(r.get("actual_codes") or r.get("actual"))[:400])
sys.exit(0 if report["failed"] == 0 else 1)
