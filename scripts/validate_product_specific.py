#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT product-specific verifier.

基金：资产组合/前十大/债券/份额/净值披露边界。
ETF：实际持仓 vs 指数成份 vs PCF vs 现金替代，联接关系。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def _sum(items, key):
    total = 0.0
    for x in items or []:
        v = x.get(key) if isinstance(x, dict) else None
        if isinstance(v, (int, float)):
            total += float(v)
    return total


def check_fund(profile, label, net_assets=None):
    checks = []
    if not isinstance(profile, dict):
        return [{"id": "PS-FUND-PROFILE", "status": "FAIL", "message": "%s 缺少 fund_profile" % label}]
    allocation = profile.get("asset_allocation") or []
    top10 = profile.get("top10_stocks") or []
    top5 = profile.get("top5_bonds") or []
    nav = profile.get("nav") if profile.get("nav") is not None else net_assets
    if allocation:
        amt = _sum(allocation, "amount")
        ratio = _sum(allocation, "ratio")
        if isinstance(nav, (int, float)) and nav > 0 and amt > nav * 1.01:
            checks.append({"id": "PS-FUND-ALLOC-AMOUNT", "status": "FAIL",
                           "message": "资产组合金额合计超过净值", "actual": amt, "nav": nav})
        if ratio > 1.01:
            checks.append({"id": "PS-FUND-ALLOC-RATIO", "status": "FAIL",
                           "message": "资产类别比例合计超过 100%", "actual": ratio})
        if ratio == 0 and any(x.get("ratio") is not None for x in allocation):
            checks.append({"id": "PS-FUND-ALLOC-RATIO-MISSING", "status": "PARTIAL",
                           "message": "部分资产类别比例缺失"})
    else:
        checks.append({"id": "PS-FUND-ALLOC", "status": "PARTIAL", "message": "未披露资产组合"})
    if len(top10) > 10:
        checks.append({"id": "PS-FUND-TOP10-COUNT", "status": "FAIL", "message": "前十大股票超过 10 条"})
    if len(top5) > 5:
        checks.append({"id": "PS-FUND-TOP5-COUNT", "status": "FAIL", "message": "前五大债券超过 5 条"})
    for name, rows in (("TOP10", top10), ("TOP5", top5)):
        if rows:
            ratio = _sum(rows, "ratio")
            if ratio > 1.01:
                checks.append({"id": "PS-FUND-%s-RATIO" % name, "status": "FAIL",
                               "message": "%s 权重合计超过 100%%" % name, "actual": ratio})
    level = profile.get("holding_disclosure_level")
    if level == "FULL_PORTFOLIO" and not allocation:
        checks.append({"id": "PS-FUND-FULL-CLAIM", "status": "FAIL",
                       "message": "声称完整组合但无资产组合明细"})
    if profile.get("fund_code") and (len(str(profile["fund_code"])) != 6):
        checks.append({"id": "PS-FUND-CODE", "status": "WARN", "message": "基金代码不是 6 位"})
    if nav is not None and profile.get("units") is not None and profile["units"] <= 0:
        checks.append({"id": "PS-FUND-UNITS", "status": "FAIL", "message": "基金份额必须为正"})
    if not checks:
        checks.append({"id": "PS-FUND", "status": "PASS", "message": "基金专项检查通过"})
    return checks


def check_etf(profile, label, dossier=None):
    checks = []
    if not isinstance(profile, dict):
        return [{"id": "PS-ETF-PROFILE", "status": "FAIL", "message": "%s 缺少 etf_profile" % label}]
    actual = profile.get("actual_holdings") or []
    index = profile.get("index_constituents") or []
    pcf = profile.get("pcf") or {}
    cash = profile.get("cash_substitution") or []
    if not actual and index:
        checks.append({"id": "PS-ETF-ACTUAL-MISSING", "status": "FAIL",
                       "message": "有指数成份但无 ETF 实际持仓，禁止以指数冒充实际持仓"})
    if not actual and pcf:
        checks.append({"id": "PS-ETF-PCF-AS-ACTUAL", "status": "FAIL",
                       "message": "只有 PCF 没有实际持仓，禁止以 PCF 冒充报告期持仓"})
    if actual:
        wa = _sum(actual, "weight")
        if wa > 1.01:
            checks.append({"id": "PS-ETF-ACTUAL-WEIGHT", "status": "FAIL",
                           "message": "实际持仓权重合计超过 100%", "actual": wa})
    if actual and index:
        a = {str(x.get("code") or x.get("name")): x for x in actual}
        i = {str(x.get("code") or x.get("name")): x for x in index}
        missing = sorted(set(i) - set(a))
        extra = sorted(set(a) - set(i))
        diffs = []
        for k in sorted(set(a) & set(i)):
            wa, wi = a[k].get("weight"), i[k].get("weight")
            if isinstance(wa, (int, float)) and isinstance(wi, (int, float)) and abs(float(wa) - float(wi)) > 0.0005:
                diffs.append({"key": k, "actual": wa, "index": wi})
        if missing or extra:
            checks.append({"id": "PS-ETF-CONSTITUENT-DIFF", "status": "PARTIAL",
                           "message": "实际持仓与指数成份不一致（必须保留差异，不得替代）",
                           "missing_from_actual": missing[:20], "extra_in_actual": extra[:20]})
        if diffs:
            checks.append({"id": "PS-ETF-WEIGHT-DIFF", "status": "PARTIAL",
                           "message": "实际权重与指数理论权重存在差异", "differences": diffs[:20]})
    pcf_date = profile.get("pcf_date")
    report_date = profile.get("holding_report_date")
    if pcf_date and report_date and str(pcf_date) != str(report_date):
        checks.append({"id": "PS-ETF-PCF-DATE", "status": "INFO",
                       "message": "PCF 日与持仓报告期不同，不得混用", "pcf_date": pcf_date,
                       "holding_report_date": report_date})
    cash_ratio = _sum(cash, "weight")
    if cash_ratio > 0.2:
        checks.append({"id": "PS-ETF-CASH-SUB", "status": "PARTIAL",
                       "message": "现金替代权重较高，需单独披露", "weight": cash_ratio})
    if actual and profile.get("replication_method") not in ("FULL_REPLICATION", "SAMPLING_REPLICATION",
                                                             "SYNTHETIC_REPLICATION"):
        checks.append({"id": "PS-ETF-REPLICATION", "status": "PARTIAL", "message": "复制方式未知或非法"})
    feeder = profile.get("feeder_relationship")
    if feeder:
        target = feeder.get("target_etf")
        if not target:
            checks.append({"id": "PS-ETF-FEEDER-TARGET", "status": "FAIL", "message": "联接关系缺少目标 ETF"})
        ratio = feeder.get("holding_ratio")
        if not isinstance(ratio, (int, float)) or ratio < 0 or ratio > 1:
            checks.append({"id": "PS-ETF-FEEDER-RATIO", "status": "FAIL", "message": "目标 ETF 持有比例非法"})
        if dossier is not None and target:
            targets = [a for a in dossier.get("assets", [])
                       if a.get("asset_id") == target or a.get("fund_code") == target]
            if not targets:
                checks.append({"id": "PS-ETF-FEEDER-TARGET-NODE", "status": "FAIL",
                               "message": "目标 ETF 未作为资产节点登记"})
            elif not any(a.get("etf_profile") for a in targets):
                checks.append({"id": "PS-ETF-FEEDER-TARGET-PROFILE", "status": "PARTIAL",
                               "message": "目标 ETF 缺少专项档案"})
    if not checks:
        checks.append({"id": "PS-ETF", "status": "PASS", "message": "ETF 专项检查通过"})
    return checks


def check_reit(profile, label):
    if not isinstance(profile, dict):
        return [{"id": "PS-REIT-INTERFACE", "status": "PARTIAL",
                 "message": "%s 未提供 reit_profile；REIT 规则包仅接口态，不得宣称正式支持" % label}]
    checks = []
    if not profile.get("property_type"):
        checks.append({"id": "PS-REIT-PROPERTY", "status": "FAIL", "message": "缺少基础设施类型"})
    if profile.get("valuation_amount") is None:
        checks.append({"id": "PS-REIT-VALUATION", "status": "PARTIAL", "message": "缺少评估值"})
    if profile.get("net_assets") is None:
        checks.append({"id": "PS-REIT-NAV", "status": "PARTIAL", "message": "缺少基金净资产"})
    checks.append({"id": "PS-REIT-INTERFACE-ONLY", "status": "PARTIAL",
                    "message": "REIT 规则包为 INTERFACE_ONLY，结论仅供接口验证"})
    return checks


def verify(dossier):
    checks = []
    product = (dossier.get("products") or [{}])[0]
    cls = dossier.get("product_classification") or {}
    ptype = cls.get("product_type_l2") or product.get("product_type")
    if ptype in ("EQUITY_FUND", "HYBRID_FUND", "BOND_FUND", "MONEY_MARKET_FUND",
                 "INDEX_FUND", "FOF", "PUBLIC_FUND", "OTHER_PUBLIC_FUND", "COMMODITY_FUND",
                 "ETF_FEEDER_FUND"):
        checks.extend(check_fund(dossier.get("fund_profile") or product.get("fund_profile"), "PRODUCT",
                                 product.get("net_assets")))
    if ptype == "ETF":
        checks.extend(check_etf(dossier.get("etf_profile") or product.get("etf_profile"), "PRODUCT", dossier))
    if ptype == "ETF_FEEDER_FUND" and (dossier.get("etf_profile") or product.get("etf_profile")):
        checks.extend(check_etf(dossier.get("etf_profile") or product.get("etf_profile"), "PRODUCT", dossier))
    for asset in dossier.get("assets", []):
        if asset.get("fund_profile"):
            checks.extend(check_fund(asset["fund_profile"], asset.get("asset_id"),
                                     asset.get("carrier_net_assets")))
        if asset.get("etf_profile"):
            checks.extend(check_etf(asset["etf_profile"], asset.get("asset_id"), dossier))
    if ptype == "REIT_FUND":
        checks.extend(check_reit(dossier.get("reit_profile") or product.get("reit_profile"), "PRODUCT"))
    if ptype == "FOF":
        fund_assets = [a for a in dossier.get("assets", [])
                       if a.get("node_type") in ("FUND", "ETF") and not a.get("fund_profile") and not a.get("etf_profile")]
        if fund_assets:
            checks.append({"id": "PS-FOF-CHILD-PROFILE", "status": "PARTIAL",
                           "message": "FOF 子基金缺少专项档案或底层关系",
                           "assets": [a.get("asset_id") for a in fund_assets]})
    status = "FAIL" if any(c["status"] == "FAIL" for c in checks) else (
        "PARTIAL" if any(c["status"] in ("PARTIAL", "WARN") for c in checks) else "PASS")
    return {"status": status, "checks": checks}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dossier", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()
    d = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    result = verify(d)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["status"] != "FAIL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
