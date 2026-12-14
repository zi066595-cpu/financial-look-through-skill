#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.1 独立边界测试 BT01–BT12。

每个用例都记录：输入数据（构造方式）、测试目的、预期结果、实际结果、PASS/FAIL、对应缺陷编号。
这些用例不依赖既有测试套件的断言，直接调用 flt_core 的检查函数。
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flt_core as core
import classify_product
import diff_cross_platform as diff
import migrate_dossier as mig

FIXTURE = json.loads((TESTS / "fixtures" / "case-006-v12-platform.json").read_text(encoding="utf-8"))
records = []


def fresh():
    d = copy.deepcopy(FIXTURE)
    d["schema_version"] = "1.2.1"
    d["skill_version"] = "1.2.1"
    return d


def finalize(d):
    d["coverage"] = core.compute_coverage(d)
    return d


def clone_asset(src, **overrides):
    a = copy.deepcopy(src)
    a.update(overrides)
    if "amount" in overrides:
        if isinstance(a.get("amount_detail"), dict):
            a["amount_detail"]["amount_value"] = overrides["amount"]
        if a.get("amount_normalized_cny") is not None:
            a["amount_normalized_cny"] = overrides["amount"]
        if a.get("ratio_basis") == "NET_ASSETS":
            a["ratio"] = round(overrides["amount"] / 1000000000.0, 6)
    return a


def add_relation(d, rid, frm, to, amount, rtype="INVESTS_IN"):
    d["relationships"].append({
        "relationship_id": rid, "relation_type": rtype, "from_node": frm, "to_node": to,
        "from_node_type": "PRODUCT", "to_node_type": "BOND", "amount": amount,
        "amount_unit": "YUAN", "ratio": round(amount / 1000000000.0, 6), "ratio_basis": "NET_ASSETS",
        "report_date": "2026-09-30", "status": "FULL", "status_scope": "季报",
        "evidence_ids": ["EV-0001"], "notes": "", "x_extensions": {},
    })


def run(d):
    return core.run_all_checks(d)


def verdict(d, code):
    result = run(d)
    for v in result["verifications"]:
        if v["check_code"] == code:
            return v["result"], v["findings"]
    return "MISSING", []


def record(cid, purpose, defect, expected, actual, ok, detail):
    records.append({"id": cid, "purpose": purpose, "defect": defect, "expected": expected,
                    "actual": actual, "ok": bool(ok), "detail": detail})


# ------------------------------------------------------------------ BT01 杠杆
def bt01():
    d = fresh()
    p = d["products"][0]
    extra = clone_asset(d["assets"][2], asset_id="AST-0099", asset_name_raw="超短融 102600099",
                        amount=90000000, evidence_ids=["EV-0007"], source_evidence_id="EV-0007")
    d["assets"].append(extra)
    add_relation(d, "REL-0099", p["product_id"], "AST-0099", 90000000)
    gross = core.portfolio_units(d)["known_total"]
    p["net_assets"] = 1000000000
    p["total_assets"] = gross
    p["total_liabilities"] = gross - 1000000000
    finalize(d)
    bs = core.balance_sheet(p)
    v04, f04 = verdict(d, "V04")
    v22, f22 = verdict(d, "V22")
    cov = d["coverage"]
    ok = (bs["identity"]["status"] == "BALANCED" and v04 != "FAIL" and v22 != "FAIL"
          and cov["denominator_basis"] == "PRODUCT_TOTAL_ASSETS"
          and abs(cov["total_accountable"] - gross) < 1
          and abs(bs["leverage_ratio"] - gross / 1000000000.0) < 1e-6
          and abs(bs["nav_exposure_ratio"] - gross / 1000000000.0) < 1e-6)
    return ok, "恒等式=%s，V04=%s，V22=%s，分母=%s，杠杆=%.4f" % (
        bs["identity"]["status"], v04, v22, cov["denominator_basis"], bs["leverage_ratio"] or 0), {
        "v04_findings": [x["message"] for x in f04], "v22_findings": [x["message"] for x in f22]}


# ------------------------------------------------------ BT02 无嵌套载体 ETF
def etf_like():
    d = fresh()
    d["category_assets"] = []
    bank = d["assets"][2]
    d["assets"] = [
        clone_asset(bank, asset_id="AST-1001", asset_name_raw="22 城投 01", asset_class="B05",
                    node_type="BOND", amount=400000000, bond_code="102600101"),
        clone_asset(bank, asset_id="AST-1002", asset_name_raw="23 交投 02", asset_class="B02",
                    node_type="BOND", amount=350000000, bond_code="102600102"),
        clone_asset(bank, asset_id="AST-1003", asset_name_raw="24 国债 05", asset_class="A01",
                    node_type="BOND", amount=250000000, bond_code="102600103"),
    ]
    d["relationships"] = []
    for i, a in enumerate(d["assets"], start=1):
        add_relation(d, "REL-10%02d" % i, d["products"][0]["product_id"], a["asset_id"], a["amount"])
    d["risks"] = []
    d["retrieval_plan"]["carriers_to_lookthrough"] = []
    d["retrieval_plan"]["no_carrier_reason"] = "NO_NESTING"
    d["retrieval_plan"]["no_carrier_evidence_ids"] = ["EV-0001", "EV-0002"]
    d["retrieval_plan"]["no_carrier_basis"] = "季报披露为直接持有债券，无基金/信托/资管计划等载体"
    p = d["products"][0]
    p["net_assets"] = 1000000000
    p["total_assets"] = 1000000000
    p["total_liabilities"] = 0
    finalize(d)
    return d


def bt02():
    d = etf_like()
    v25, f25 = verdict(d, "V25")
    ok = v25 != "FAIL"
    return ok, "V25=%s" % v25, {"findings": [x["message"] for x in f25]}


# ------------------------------------------------- BT03 仅类别级披露的金额勾稽
def category_only():
    d = fresh()
    d["assets"] = []
    d["relationships"] = []
    d["risks"] = []
    d["products"][0]["disclosure_scope"] = "CATEGORY_AGGREGATE"
    d["category_assets"] = [
        {"category_id": "CAT-0001", "category_type": "MEDIUM_TERM_NOTE", "category_name": "中期票据",
         "category_amount": 600000000, "category_ratio": 0.6, "reporting_period": "2026-09-30",
         "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0001", "evidence_id": "EV-0001",
         "lookthrough_status": "UNAVAILABLE", "disclosure_scope": "CATEGORY_AGGREGATE",
         "overlap_status": "NOT_APPLICABLE", "included_asset_ids": [],
         "amount_detail": {"amount_value": 600000000, "currency": "CNY", "amount_type": "BOND_VALUATION",
                           "amount_unit": "YUAN", "valuation_basis": "MARKET_VALUE",
                           "valuation_date": "2026-09-30", "reporting_period": "2026-09-30",
                           "source_id": "EV-0001", "evidence_id": "EV-0001",
                           "confidence_status": "CONFIRMED_AMOUNT", "calculation_method": "DISCLOSED_AMOUNT"}},
        {"category_id": "CAT-0002", "category_type": "ENTERPRISE_BOND", "category_name": "企业债",
         "category_amount": 400000000, "category_ratio": 0.4, "reporting_period": "2026-09-30",
         "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0001", "evidence_id": "EV-0001",
         "lookthrough_status": "UNAVAILABLE", "disclosure_scope": "CATEGORY_AGGREGATE",
         "overlap_status": "NOT_APPLICABLE", "included_asset_ids": [],
         "amount_detail": {"amount_value": 400000000, "currency": "CNY", "amount_type": "BOND_VALUATION",
                           "amount_unit": "YUAN", "valuation_basis": "MARKET_VALUE",
                           "valuation_date": "2026-09-30", "reporting_period": "2026-09-30",
                           "source_id": "EV-0001", "evidence_id": "EV-0001",
                           "confidence_status": "CONFIRMED_AMOUNT", "calculation_method": "DISCLOSED_AMOUNT"}},
    ]
    p = d["products"][0]
    p["net_assets"] = 1000000000
    p["total_assets"] = 1000000000
    p["total_liabilities"] = 0
    finalize(d)
    return d


def bt03():
    d = category_only()
    v04, f04 = verdict(d, "V04")
    v22, f22 = verdict(d, "V22")
    cov = d["coverage"]
    ok = (v04 != "FAIL" and v22 != "FAIL"
          and abs(cov["known_amount"] - 1000000000) < 1
          and abs(cov["unpenetrable_amount"] - 1000000000) < 1)
    return ok, "V04=%s，V22=%s，known=%.0f，unpenetrable=%.0f" % (
        v04, v22, cov["known_amount"], cov["unpenetrable_amount"]), {
        "v04": [x["message"] for x in f04], "v22": [x["message"] for x in f22]}


# --------------------------------------------- BT04 类别级 UNDISCLOSED 归集
def bt04():
    d = category_only()
    d["category_assets"][0]["lookthrough_status"] = "UNDISCLOSED"
    d["category_assets"][0]["category_name"] = "其他债券（未披露明细）"
    finalize(d)
    cov = d["coverage"]
    v21, f21 = verdict(d, "V21")
    ok = (abs(cov["undisclosed_amount"] - 600000000) < 1
          and cov["undisclosed_ratio"] > 0.5
          and abs(cov["identified_unresolved_amount"] - 0) < 1
          and v21 != "FAIL")
    return ok, "undisclosed=%.0f (%.2f%%)，identified_unresolved=%.0f，V21=%s" % (
        cov["undisclosed_amount"], cov["undisclosed_ratio"] * 100,
        cov["identified_unresolved_amount"], v21), {"v21": [x["message"] for x in f21]}


# ------------------------------------- BT05 已知主体但金额无法折算
def bt05():
    d = etf_like()
    a = d["assets"][1]
    a["amount_detail"].update({"amount_value": None, "confidence_status": "UNQUANTIFIED_AMOUNT",
                               "amount_value_unknown_reason": "季报仅披露主体名称与持仓只数，未披露金额"})
    finalize(d)
    cov = d["coverage"]
    v21, f21 = verdict(d, "V21")
    ok = (abs(cov["identified_unresolved_amount"] - 350000000) < 1
          and abs(cov["undisclosed_amount"]) < 1
          and v21 != "FAIL")
    return ok, "identified_unresolved=%.0f，undisclosed=%.0f，V21=%s" % (
        cov["identified_unresolved_amount"], cov["undisclosed_amount"], v21), {"v21": [x["message"] for x in f21]}


# ------------------------------------------------ BT06 类别汇总与逐笔重复
def bt06():
    d = etf_like()
    cat = {"category_id": "CAT-0001", "category_type": "MEDIUM_TERM_NOTE", "category_name": "中期票据",
           "category_amount": 400000000, "category_ratio": 0.4, "reporting_period": "2026-09-30",
           "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0001", "evidence_id": "EV-0001",
           "lookthrough_status": "UNAVAILABLE", "disclosure_scope": "CATEGORY_AGGREGATE",
           "overlap_status": "NO_OVERLAP", "included_asset_ids": ["AST-1001"],
           "amount_detail": {"amount_value": 400000000, "currency": "CNY", "amount_type": "BOND_VALUATION",
                             "amount_unit": "YUAN", "valuation_basis": "MARKET_VALUE",
                             "valuation_date": "2026-09-30", "reporting_period": "2026-09-30",
                             "source_id": "EV-0001", "evidence_id": "EV-0001",
                             "confidence_status": "CONFIRMED_AMOUNT", "calculation_method": "DISCLOSED_AMOUNT"}}
    d["category_assets"] = [cat]
    d["products"][0]["disclosure_scope"] = "PARTIAL_DETAIL"
    finalize(d)
    v04, f04 = verdict(d, "V04")
    ok = v04 == "FAIL" and any("重复" in x["message"] or "重叠" in x["message"] for x in f04)
    return ok, "V04=%s" % v04, {"findings": [x["message"] for x in f04]}


# ------------------------------------- BT07 直接持有与多层嵌套混合
def bt07():
    d = fresh()
    # PRD → TRUST(300M) → FUND(200M) → BOND(120M)
    trust = clone_asset(d["assets"][0], asset_id="AST-2001", amount=300000000,
                        share_scope="TOP_LEVEL_DIRECT", share_status="VERIFIED_SHARE",
                        parent_ownership_share=1.0, share_evidence_ids=["EV-0003"])
    fund = clone_asset(d["assets"][1], asset_id="AST-2002", amount=200000000, node_type="FUND",
                       share_scope="NESTED_CARRIER", share_status="VERIFIED_SHARE",
                       parent_ownership_share=round(200000000 / 300000000, 6),
                       share_evidence_ids=["EV-0005"], carrier_net_assets=400000000)
    bond = clone_asset(d["assets"][2], asset_id="AST-2003", amount=120000000, node_type="BOND",
                       share_scope="NOT_APPLICABLE")
    d["assets"] = [trust, fund, bond]
    pid = d["products"][0]["product_id"]
    d["relationships"] = []
    add_relation(d, "REL-2001", pid, "AST-2001", 300000000)
    add_relation(d, "REL-2002", "AST-2001", "AST-2002", 200000000)
    add_relation(d, "REL-2003", "AST-2002", "AST-2003", 120000000)
    d["risks"] = []
    finalize(d)
    v18, f18 = verdict(d, "V18")
    v10, f10 = verdict(d, "V10")
    graph = core.Graph(d)
    paths, _cycles = graph.enumerate_paths(pid)
    ok = (v18 != "FAIL" and v10 != "FAIL" and max(len(p) - 1 for p in paths) == 3)
    return ok, "V18=%s，V10=%s，最大深度=%d" % (
        v18, v10, max(len(p) - 1 for p in paths)), {
        "v18": [x["message"] for x in f18], "v10": [x["message"] for x in f10]}


# ------------------------------------------------ BT08 单笔金额实质篡改
def bt08():
    left = etf_like()
    right = copy.deepcopy(left)
    right["assets"][0]["amount"] = 408000000          # +2%
    right["assets"][0]["amount_detail"]["amount_value"] = 408000000
    left["producer"] = {"platform": "OPENAI", "model": "SYNTHETIC"}
    right["producer"] = {"platform": "CLAUDE", "model": "SYNTHETIC"}
    res = diff.compare(left, right)
    hit = [r for r in res["diff"] if r.get("object") == "AST-1001" and r.get("field") == "amount"]
    ok = res["conclusion"] == "MATERIAL_DIFFERENCE" and hit
    return ok, "结论=%s，命中对象=%s" % (res["conclusion"],
                                    [r.get("object") for r in res["diff"]]), {"diff": res["diff"]}


# ------------------------------------------ BT09 类别资产关联潜在风险
def risk_for_category(confidence="SUSPECTED", unquantified=True):
    d = category_only()
    cat = d["category_assets"][0]
    cat["risk_tags"] = ["LGFV_EXPOSURE"]
    risk = {
        "risk_id": "RSK-9001", "category": "R01", "title": "中期票据潜在城投敞口（类别级）",
        "exposure_asset_ids": [], "category_asset_ids": ["CAT-0001"],
        "exposure_amount": None if unquantified else 600000000,
        "exposure_ratio": None, "ratio_denominator": "TOTAL_ASSETS",
        "confidence": confidence, "status": "OPEN", "as_of_date": "2026-12-12",
        "evidence_ids": ["EV-0001"],
        "amount_detail": {"amount_value": None if unquantified else 600000000, "currency": "CNY",
                          "amount_type": "CALCULATED_EXPOSURE", "amount_unit": "YUAN",
                          "valuation_basis": "GROSS_EXPOSURE", "valuation_date": "2026-09-30",
                          "reporting_period": "2026-09-30", "source_id": "EV-0001",
                          "evidence_id": "EV-0001",
                          "confidence_status": "UNQUANTIFIED_AMOUNT" if unquantified else "CONFIRMED_AMOUNT",
                          "calculation_method": "CATEGORY_EXPOSURE"},
        "unquantified_reason": "仅披露中期票据类别金额，未披露具体发行人，无法确认城投属性和金额归集",
        "notes": "", "x_extensions": {},
    }
    if unquantified:
        risk["amount_detail"]["amount_value_unknown_reason"] = risk["unquantified_reason"]
    d["risks"] = [risk]
    finalize(d)
    return d


def bt09():
    d = risk_for_category("SUSPECTED", True)
    v17, f17 = verdict(d, "V17")
    v28, f28 = verdict(d, "V28")
    bad = risk_for_category("CONFIRMED", False)
    v17_bad, f17_bad = verdict(bad, "V17")
    ok = (v17 != "FAIL" and v28 != "FAIL" and v17_bad == "FAIL")
    return ok, "类别风险登记 V17=%s V28=%s；强行 CONFIRMED 时 V17=%s" % (v17, v28, v17_bad), {
        "v17": [x["message"] for x in f17], "v28": [x["message"] for x in f28],
        "confirmed_variant": [x["message"] for x in f17_bad]}


# -------------------------------------- BT10 分类决策已移除 + 分类审计
def bt10():
    registry = classify_product.load_registry()
    try:
        classify_product.classify({"product_id": "P0", "product_name": "ETF联接"}, registry)
        removed = False
    except classify_product.DecisionRemovedError:
        removed = True

    product = {
        "product_id": "P1", "product_name": "华夏沪深300ETF联接A",
        "product_classification": {
            "product_type_l1": "PUBLIC_MUTUAL_FUND",
            "product_type_l2": "ETF_FEEDER_FUND",
            "product_attributes": ["FEEDER_STRUCTURE"],
            "classification_status": "CONFIRMED",
            "classification_confidence": 0.9,
            "classification_evidence": ["EV-9001"],
            "classification_basis": "基金合同载明交易型开放式指数证券投资基金联接基金",
            "classification_timestamp": "2026-12-12T00:00:00+08:00",
            "selected_rule_pack": "ETF_FEEDER_RULES",
        },
    }
    res = classify_product.audit_product(product, product["product_classification"], registry=registry)
    errors = [f for f in res["findings"] if f["severity"] == "ERROR"]
    ok = removed and not errors and "product_type_l2" not in res
    return ok, "决策入口停用=%s；审计 findings=%d；错误=%d" % (removed, len(res["findings"]), len(errors)), {
        "findings": res["findings"]}


# ------------------------------------------------ BT11 v1.1 档案缺新字段
def bt11():
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="flt-bt11-"))
    log = mig.migrate_file(TESTS / "fixtures" / "case-001-nested-trust.json", tmp, "1.1",
                           "1.2.1", "2026-12-12T10:00:00+08:00", force=True)
    doc = json.loads(Path(log["target_file"]).read_text(encoding="utf-8"))
    ok = (doc["schema_version"] == "1.2.1" and log["counts"]["pending_confirmation"] > 0
          and "retrieval_plan" in doc["x_migration"]["not_migratable"]
          and all(a.get("amount_detail") for a in doc["assets"]))
    return ok, "迁移成功，待确认 %d 项，无法迁移 %d 项" % (
        log["counts"]["pending_confirmation"], log["counts"]["not_migratable"]), {"log": log["counts"]}


# ------------------------------- BT12 UNDISCLOSED 被误归入已识别未折算
def bt12():
    d = category_only()
    d["category_assets"][0]["lookthrough_status"] = "UNDISCLOSED"
    cov = core.compute_coverage(d)
    tampered = copy.deepcopy(cov)
    tampered.update({"undisclosed_amount": 0.0, "undisclosed_ratio": 0.0,
                     "identified_unresolved_amount": 600000000.0,
                     "identified_unresolved_ratio": 0.6})
    d["coverage"] = tampered
    v21, f21 = verdict(d, "V21")
    ok = v21 == "FAIL"
    return ok, "注入错误归类后 V21=%s" % v21, {"findings": [x["message"] for x in f21]}


# ------------------------------------------ BT13 批量审计（不再批量分类）
def bt13():
    registry = classify_product.load_registry()

    def payload(pid, name, l2, pack):
        return {"product_id": pid, "product_name": name,
                "product_classification": {
                    "product_type_l1": "PUBLIC_MUTUAL_FUND", "product_type_l2": l2,
                    "product_attributes": [], "classification_status": "CONFIRMED",
                    "classification_confidence": 0.9, "classification_evidence": ["EV-9001"],
                    "classification_basis": "基金合同载明法律形式",
                    "classification_timestamp": "2026-12-12T00:00:00+08:00",
                    "selected_rule_pack": pack}}

    batch = [
        payload("P1", "华夏沪深300ETF联接A", "ETF_FEEDER_FUND", "ETF_FEEDER_RULES"),
        payload("P2", "某货币市场基金", "MONEY_MARKET_FUND", "MONEY_MARKET_FUND_RULES"),
    ]
    res = classify_product.classify_batch([batch[0], "非法条目", batch[1]], registry)
    ok_batch = (res["mode"] == "AUDIT" and res["total"] == 2 and len(res["errors"]) == 1
                and res["errors"][0]["index"] == 1
                and all("product_type_l2" not in r for r in res["results"]))
    arr, arr_mode = classify_product.extract_items([batch[0]])
    one, one_mode = classify_product.extract_items(batch[0])
    empty, empty_mode = classify_product.extract_items([])
    try:
        classify_product.extract_items("字符串")
        bad_rejected = False
    except TypeError:
        bad_rejected = True
    ok = (ok_batch and arr_mode == "ARRAY" and one_mode == "SINGLE"
          and empty_mode == "ARRAY" and empty == [] and bad_rejected)
    return ok, "批量审计 %d 项；单条失败隔离=%d；空数组=%s；非法输入拒绝=%s" % (
        res["total"], len(res["errors"]), empty_mode, bad_rejected), {
        "errors": res["errors"], "modes": [arr_mode, one_mode, empty_mode]}


CASES = (
    ("BT01", "资产总额超过净资产的杠杆产品", "E01/E04", bt01),
    ("BT02", "没有嵌套载体的 ETF 合法空数组", "E02", bt02),
    ("BT03", "只有类别级披露的基金完成金额勾稽", "E03", bt03),
    ("BT04", "类别级资产 UNDISCLOSED 进入未披露分区", "E06", bt04),
    ("BT05", "已知主体但金额无法折算进入 identified_unresolved", "E06/E10", bt05),
    ("BT06", "同一资产同时出现在类别汇总与逐笔明细", "E03", bt06),
    ("BT07", "直接持有与多层嵌套混合的产品", "E05/E11", bt07),
    ("BT08", "单笔金额被实质性篡改", "E07", bt08),
    ("BT09", "类别资产关联潜在风险", "E05/A06", bt09),
    ("BT10", "ETF 联接基金同时命中多个分类关键词", "E09", bt10),
    ("BT11", "v1.1 历史档案缺少新字段", "E08", bt11),
    ("BT12", "未披露资产被错误归入已识别未折算", "E06", bt12),
    ("BT13", "批量分类：数组、单条失败隔离、空数组与非法输入", "E12", bt13),
)


def main():
    for cid, purpose, defect, fn in CASES:
        try:
            ok, actual, detail = fn()
        except Exception as exc:  # noqa: BLE001
            ok, actual, detail = False, "EXCEPTION: %s" % exc, {}
        record(cid, purpose, defect, "PASS", actual, ok, detail)

    report = {
        "suite": "FLT v1.2.1 boundary tests",
        "total": len(records),
        "passed": sum(1 for r in records if r["ok"]),
        "failed": sum(1 for r in records if not r["ok"]),
        "tests": records,
    }
    (TESTS / "boundary-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                     encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
    for r in records:
        if not r["ok"]:
            print("FAIL", r["id"], r["purpose"], "|", r["actual"])
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
