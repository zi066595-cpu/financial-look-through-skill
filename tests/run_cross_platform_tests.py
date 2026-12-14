#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台一致性 diff 契约测试（v1.2.1 / E07）。

覆盖：产品身份、逐笔金额、身份字段、关系、穿透层级与状态、证据来源、风险标签、
类别级金额、控制条件（报告期/币种）以及“组合总额不变但单笔被篡改”的核心场景。

夹具为合成/复制档案，只验证 diff 引擎行为，不代表真实双平台执行。
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import diff_cross_platform as diff

BASE = json.loads((TESTS / "fixtures" / "case-006-v12-platform.json").read_text(encoding="utf-8"))
records = []


def left():
    d = copy.deepcopy(BASE)
    d["producer"] = {"platform": "OPENAI", "model": "synthetic-run"}
    return d


def right():
    d = copy.deepcopy(BASE)
    d["producer"] = {"platform": "CLAUDE", "model": "synthetic-run"}
    return d


def asset(d, aid):
    return next(a for a in d["assets"] if a["asset_id"] == aid)


def set_amount(d, aid, value):
    detail = asset(d, aid).setdefault("amount_detail", {})
    detail["amount_value"] = value


def case(tid, desc, mutate, expected, check_object=None):
    l, r = left(), right()
    if mutate:
        mutate(r)
    result = diff.compare(l, r)
    ok = result["conclusion"] == expected
    if ok and check_object:
        ok = any(row.get("object") == check_object for row in result["diff"])
    records.append({"id": tid, "description": desc, "ok": ok, "expected": expected,
                    "actual": result["conclusion"], "diff": result["diff"]})


# 原有 12 项契约（结论词汇按 v1.2.1 五态规范更新，判定依据随 E07 细化）
case("X01", "同一事实的两个平台运行应一致", None, "CONSISTENT")
case("X02", "平台/模型/run_id 差异不应造成事实 diff",
     lambda d: d.update({"dossier_id": "SYN-RUN-2"}), "CONSISTENT")
case("X03", "产品名称差异应发现", lambda d: d["products"][0].update({"product_name": "其他产品"}),
     "STRUCTURAL_DIFFERENCE")
case("X04", "登记编码差异应发现", lambda d: d["products"][0].update({"registration_code": "OTHER"}),
     "STRUCTURAL_DIFFERENCE")
case("X05", "报告期差异属于控制条件不一致，不得归因于模型",
     lambda d: d["products"][0].update({"report_date": "2026-06-30"}), "INSUFFICIENT_DATA")
case("X06", "持仓数量差异应发现", lambda d: d["assets"].pop(), "STRUCTURAL_DIFFERENCE")
case("X07", "持仓金额超过 1% 差异应发现",
     lambda d: set_amount(d, "AST-0003", 260000000), "MATERIAL_DIFFERENCE", "AST-0003")
case("X08", "风险敞口金额差异应发现",
     lambda d: d["risks"][0].update({"exposure_amount": 210000000}), "MATERIAL_DIFFERENCE")
case("X09", "证据记录被删除应发现",
     lambda d: d["evidence"].pop(), "MATERIAL_DIFFERENCE")
case("X10", "穿透状态差异应发现",
     lambda d: asset(d, "AST-0003").update({"look_through_status": "PARTIAL"}),
     "STRUCTURAL_DIFFERENCE")
case("X11", "资产关系差异应发现",
     lambda d: d["relationships"].pop(), "STRUCTURAL_DIFFERENCE")
case("X12", "未解决事项差异应发现",
     lambda d: d["gaps"].append({"gap_id": "GAP-X", "description": "新增缺口"}),
     "MATERIAL_DIFFERENCE")

# 新增：E07 逐资产与结构化差异
case("X13", "单笔金额 0.05% 舍入差异不得判为重大差异",
     lambda d: set_amount(d, "AST-0003", 200100000), "CONSISTENT")
case("X14", "单笔金额 2% 篡改必须定位到具体资产",
     lambda d: set_amount(d, "AST-0004", 153000000), "MATERIAL_DIFFERENCE", "AST-0004")


def shift_between_assets(d):
    set_amount(d, "AST-0003", 220000000)
    set_amount(d, "AST-0004", 130000000)


case("X15", "组合总额不变但单笔金额互换必须被发现", shift_between_assets,
     "MATERIAL_DIFFERENCE", "AST-0003")
case("X16", "发行人身份变化必须发现",
     lambda d: asset(d, "AST-0003").update({"issuer_name": "另一家置业公司"}),
     "STRUCTURAL_DIFFERENCE", "AST-0003")
case("X17", "债券代码变化必须发现",
     lambda d: asset(d, "AST-0004").update({"bond_code": "102600099"}),
     "STRUCTURAL_DIFFERENCE", "AST-0004")
case("X18", "风险标签变化必须发现",
     lambda d: asset(d, "AST-0004").update({"risk_attributes": ["LGFV_EXPOSURE"],
                                            "risk_attribute_basis": "ISSUER_OFFICIAL_DISCLOSURE"}),
     "MATERIAL_DIFFERENCE", "AST-0004")
case("X19", "风险记录的证据来源变化必须发现",
     lambda d: d["risks"][0].update({"evidence_ids": ["EV-0001"]}),
     "CONSISTENT" if False else "MATERIAL_DIFFERENCE")
case("X20", "币种不一致属于控制条件问题",
     lambda d: d["products"][0].update({"currency": "USD"}), "INSUFFICIENT_DATA")


def add_category(d):
    d["category_assets"] = [{
        "category_id": "CAT-9001", "category_type": "MEDIUM_TERM_NOTE",
        "category_name": "中期票据（类别级）", "category_amount": 120000000,
        "category_ratio": 0.12, "reporting_period": "2026-09-30",
        "disclosure_level": "CATEGORY_ONLY", "source_id": "EV-0006", "evidence_id": "EV-0006",
        "lookthrough_status": "IDENTIFIED",
        "amount_detail": {"amount_value": 120000000, "currency": "CNY",
                          "amount_type": "HOLDING_MARKET_VALUE", "amount_unit": "YUAN",
                          "valuation_basis": "MARKET_VALUE", "valuation_date": "2026-09-30",
                          "reporting_period": "2026-09-30", "source_id": "EV-0006",
                          "evidence_id": "EV-0006", "confidence_status": "CONFIRMED_AMOUNT",
                          "calculation_method": "CATEGORY_DISCLOSURE"},
    }]


def tamper_category(d):
    add_category(d)
    d["category_assets"][0]["category_amount"] = 150000000
    d["category_assets"][0]["amount_detail"]["amount_value"] = 150000000


_case_l, _case_r = left(), right()
add_category(_case_l)
tamper_category(_case_r)
_res = diff.compare(_case_l, _case_r)
records.append({"id": "X21", "description": "类别级金额实质性篡改必须定位到类别对象",
                "ok": _res["conclusion"] == "MATERIAL_DIFFERENCE"
                      and any(r.get("object") == "CAT-9001" for r in _res["diff"]),
                "expected": "MATERIAL_DIFFERENCE", "actual": _res["conclusion"], "diff": _res["diff"]})


def deepen(d):
    d["relationships"].append({"relationship_id": "REL-X", "relation_type": "HOLDS",
                               "from_node": "AST-0001", "to_node": "AST-0014",
                               "report_date": "2026-09-30", "status": "FULL", "evidence_ids": []})
    d["assets"].append({**copy.deepcopy(asset(d, "AST-0003")), "asset_id": "AST-0014",
                        "asset_name_raw": "底层资产X"})


case("X22", "穿透层级变化必须发现", deepen, "STRUCTURAL_DIFFERENCE")
case("X23", "一侧金额无法量化时不得判为一致",
     lambda d: asset(d, "AST-0003").update({"amount_detail": {
         **asset(d, "AST-0003")["amount_detail"], "amount_value": None,
         "confidence_status": "UNQUANTIFIED_AMOUNT"}}), "INSUFFICIENT_DATA")
case("X24", "金额时点不一致必须发现",
     lambda d: asset(d, "AST-0004")["amount_detail"].update({"valuation_date": "2026-06-30"}),
     "STRUCTURAL_DIFFERENCE")

report = {
    "suite": "FLT v1.2.1 cross-platform per-asset diff contract tests",
    "data_quality_flag": "SYNTHETIC_CONTRACT_TEST_NOT_REAL_PLATFORM_RUN",
    "total": len(records),
    "passed": sum(1 for r in records if r["ok"]),
    "failed": sum(1 for r in records if not r["ok"]),
    "tests": records,
}
(TESTS / "cross-platform-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                       encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in records:
    if not r["ok"]:
        print("FAIL", r["id"], r["description"], r["actual"], r["diff"])
sys.exit(0 if report["failed"] == 0 else 1)
