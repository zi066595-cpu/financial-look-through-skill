#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 金融语义与中文化回归测试。

覆盖四组：
A. 费用口径：统一基数 / 不同份额基数 / 产品层+份额层混合 / 分摊已验证与未验证 /
   缺失基数 / 缺失份额净值 / 底层费用未知 / 费前费后收益率 / 重复扣费 / 期间平均 vs 期末。
B. 载体清单：7 项逐项计数 / 同一管理人多个载体 / 多法律形式 / 期货资管 /
   规则包缺失 / 重复载体 / 分类合计不一致 / 法律形式未知。
C. 日期语义：同日 / 持仓早于净值 / 多快照 / 缺净值日期 / 不同份额 / 覆盖 / 收益率日期错配。
D. 中文化与机器接口：SKILL 可读 / 枚举未翻译 / JSON 键未破坏 / Schema 校验 /
   规则包加载 / 无案例硬编码 / 报告与档案一致性。

全部费用、载体、日期数据均为 SYNTHETIC_TEST_DATA，不代表任何真实产品调查结论。
运行：python tests/run_v125_semantics_tests.py
输出：tests/v125-semantics-test-report.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import calc_fees  # noqa: E402
import check_carriers  # noqa: E402
import check_report_consistency as rcc  # noqa: E402
import classify_product  # noqa: E402
import flt_core as core  # noqa: E402
import route_rules  # noqa: E402
import validate_dates  # noqa: E402

DATA_LABEL = "SYNTHETIC_TEST_DATA"
checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "result": "PASS" if ok else "FAIL", "detail": str(detail)})


def has(messages, needle):
    return any(needle in str(m) for m in messages)


def codes(findings):
    return {f.get("code") for f in findings}


def fees_dossier(fees, net_assets=100_000_000):
    return {
        "data_label": DATA_LABEL,
        "dossier_id": "SYNTH-FEES",
        "products": [{"product_id": "SYNTH-P", "net_assets": net_assets}],
        "x_extensions": {"fees": fees},
    }


def uniform_fees():
    return {
        "data_label": DATA_LABEL,
        "product_level": [
            {"item": "MGMT", "rate": 0.0015, "rate_basis": "PRODUCT_NET_ASSETS", "status": "DISCLOSED"},
            {"item": "CUSTODY", "rate": 0.0002, "rate_basis": "PRODUCT_NET_ASSETS", "status": "DISCLOSED"},
        ],
        "point_in_time": {
            "as_of": "2025-12-31",
            "product_net_assets": 100_000_000,
            "items": [
                {"item": "MGMT", "base_amount": 100_000_000, "rate": 0.0015,
                 "annual_amount": 150_000, "rate_basis": "PRODUCT_NET_ASSETS"},
                {"item": "CUSTODY", "base_amount": 100_000_000, "rate": 0.0002,
                 "annual_amount": 20_000, "rate_basis": "PRODUCT_NET_ASSETS"},
            ],
            "known_amount_total_per_year": 170_000,
            "product_level_burden_pct": 0.0017,
        },
        "period_actual": {
            "period_start": "2025-01-01", "period_end": "2025-12-31",
            "actual_expense_amount": 80_000, "average_net_assets": 100_000_000,
            "status": "COMPUTED",
        },
        "allocation": {"method_status": "VERIFIED", "evidence_ids": ["EV-SYNTH-1"]},
        "yield_analysis": {
            "disclosed_yield": 0.03, "yield_type": "AFTER_FEES",
            "period_start": "2025-01-01", "period_end": "2025-12-31",
            "days": 364, "share_class": "A",
        },
    }


# ---------------------------------------------------------------- A. 费用口径
f = uniform_fees()
r = calc_fees.compute_fees(f, 100_000_000)
check("A01 统一基数产品层名义费率按基数分组", "0.001700" in " ".join(r["contract_nominal"]["notes"]),
      r["contract_nominal"]["notes"])
check("A02 时点折算金额复算", r["point_in_time"]["known_amount_total_per_year"] == 170000.0,
      r["point_in_time"]["known_amount_total_per_year"])
check("A03 时点折算费率=金额/产品净资产", abs(r["point_in_time"]["product_level_burden_pct"] - 0.0017) < 1e-9,
      r["point_in_time"]["product_level_burden_pct"])
check("A04 期间实际费用率单独计算", abs(r["period_actual"]["period_expense_ratio"] - 0.0008) < 1e-12,
      r["period_actual"]["period_expense_ratio"])
check("A05 时点折算率≠期间实际费率", r["point_in_time"]["product_level_burden_pct"] != r["period_actual"]["period_expense_ratio"])
check("A06 期间天数按日期差", r["period_actual"]["days"] == 364, r["period_actual"]["days"])

f2 = uniform_fees()
f2["class_level"] = [
    {"item": "SALES_B", "rate": 0.0025, "rate_basis": "CLASS_NET_ASSETS",
     "share_class": "B", "status": "DISCLOSED"},
]
f2["point_in_time"]["items"].append(
    {"item": "SALES_B", "base_amount": 10_000_000, "rate": 0.0025,
     "annual_amount": 25_000, "rate_basis": "CLASS_NET_ASSETS"})
f2["point_in_time"]["known_amount_total_per_year"] = 195_000
f2["point_in_time"]["product_level_burden_pct"] = 0.00195
r2 = calc_fees.compute_fees(f2, 100_000_000)
check("A07 不同份额基数分别成金额后合计", r2["point_in_time"]["known_amount_total_per_year"] == 195000.0,
      r2["point_in_time"]["known_amount_total_per_year"])
check("A08 B 份额条件性名义合计=0.42%",
      abs(r2["class_conditional"]["B"]["conditional_nominal_rate"] - 0.0042) < 1e-12,
      r2["class_conditional"].get("B"))
check("A09 分摊已验证时份额负担可标 VERIFIED",
      r2["class_conditional"]["B"]["status"] == "VERIFIED", r2["class_conditional"]["B"]["status"])

f3 = uniform_fees()
f3["product_level"].append(
    {"item": "PLATFORM_FEE", "rate": 0.0001, "rate_basis": "HOLDING_MARKET_VALUE", "status": "DISCLOSED"})
r3 = calc_fees.compute_fees(f3, 100_000_000)
check("A10 产品层多基数不合并为单一费率",
      has(r3["warnings"], "多个计费基数"), r3["warnings"])

f4 = uniform_fees()
f4["allocation"] = {"method_status": "NOT_VERIFIED"}
f4["class_level"] = [{"item": "SALES_B", "rate": 0.0025, "rate_basis": "CLASS_NET_ASSETS",
                      "share_class": "B", "status": "DISCLOSED"}]
r4 = calc_fees.compute_fees(f4, 100_000_000)
check("A11 分摊未验证时输出警告", has(r4["warnings"], "分摊方式 NOT_VERIFIED"), r4["warnings"])
check("A12 分摊未验证时份额负担仍为条件性",
      r4["class_conditional"]["B"]["status"] == "CONDITIONAL_ON_ALLOCATION_ASSUMPTION",
      r4["class_conditional"]["B"]["status"])

f5 = uniform_fees()
f5["product_level"][0].pop("rate_basis")
r5 = calc_fees.compute_fees(f5, 100_000_000)
check("A13 缺计费基数报错且状态 PARTIAL",
      r5["status"] == "PARTIAL" and has(r5["warnings"], "计费基数"), (r5["status"], r5["warnings"]))

f6 = uniform_fees()
f6["point_in_time"]["items"] = [
    {"item": "MGMT", "rate": 0.0015, "rate_basis": "PRODUCT_NET_ASSETS"}]
f6["point_in_time"]["known_amount_total_per_year"] = None
f6["point_in_time"]["product_level_burden_pct"] = None
r6 = calc_fees.compute_fees(f6, 100_000_000)
check("A14 缺失费用基数不计入合计", has(r6["warnings"], "缺少基数或金额") and
      r6["point_in_time"]["status"] == "NOT_COMPUTABLE",
      (r6["point_in_time"]["status"], r6["warnings"]))

f7 = uniform_fees()
f7["underlying_level"] = [{"carrier": "某底层资管计划", "rate": None, "status": "NOT_DISCLOSED"}]
f7["total_expense_ratio"] = {"value": 0.004, "status": "COMPUTED"}
r7 = calc_fees.compute_fees(f7, 100_000_000)
check("A15 底层费用未知时全口径 NOT_COMPUTABLE",
      r7["total_expense_ratio"]["status"] == "NOT_COMPUTABLE", r7["total_expense_ratio"])
f7b = uniform_fees()
f7b["underlying_level"] = [{"carrier": "某底层基金", "rate": 0.001, "status": "INDUSTRY_ESTIMATE"}]
r7b = calc_fees.compute_fees(f7b, 100_000_000)
check("A16 仅行业估算时全口径标 ESTIMATED", r7b["total_expense_ratio"]["status"] == "ESTIMATED",
      r7b["total_expense_ratio"])

f8 = uniform_fees()
f8["yield_analysis"] = {"disclosed_yield": 0.0123, "yield_type": "AFTER_FEES", "net_yield_after_fee": 0.0081,
                        "period_start": "2025-07-01", "period_end": "2025-09-30", "days": 91, "share_class": "B"}
r8 = calc_fees.compute_fees(f8, 100_000_000)
check("A17 费后收益率再次扣费被拒绝",
      r8["status"] == "PARTIAL" and has(r8["warnings"], "再次扣费"), (r8["status"], r8["warnings"]))
check("A18 费后收益率登记防重复扣费规则",
      r8["yield_analysis"]["double_deduction_guard"]["applied"] is True)
check("A19 费后收益率不做净收益比较", r8["yield_analysis"]["net_yield_after_fee"] is None,
      r8["yield_analysis"]["net_yield_after_fee"])

f9 = uniform_fees()
f9["yield_analysis"] = {"disclosed_yield": 0.03, "yield_type": "BEFORE_FEES", "period_start": "2025-01-01",
                        "period_end": "2025-12-31", "days": 364, "share_class": "A"}
r9 = calc_fees.compute_fees(f9, 100_000_000)
check("A20 费前收益率还原为估算值", r9["yield_analysis"]["status"] == "ESTIMATED" and
      abs(r9["yield_analysis"]["net_yield_after_fee"] - 0.0283) < 1e-9, r9["yield_analysis"])

f10 = uniform_fees()
f10["yield_analysis"] = {"disclosed_yield": 0.0123, "yield_type": "UNKNOWN", "share_class": "B"}
r10 = calc_fees.compute_fees(f10, 100_000_000)
check("A21 收益率口径未知时不扣费", r10["yield_analysis"]["status"] == "YIELD_BASIS_UNKNOWN",
      r10["yield_analysis"])

f11 = uniform_fees()
f11["period_actual"] = {"period_start": "2025-01-01", "period_end": "2025-12-31",
                        "actual_expense_amount": 80_000, "average_net_assets": None, "status": "COMPUTED"}
r11 = calc_fees.compute_fees(f11, 100_000_000)
check("A22 缺平均净资产时期间费率 NOT_COMPUTABLE", r11["period_actual"]["status"] == "NOT_COMPUTABLE",
      r11["period_actual"])

f12 = uniform_fees()
f12["period_actual"] = {"period_start": "2025-01-01", "period_end": "2025-12-31",
                        "actual_expense_amount": 80_000, "average_net_assets": 100_000_000,
                        "basis_used": "PERIOD_END_NET_ASSETS", "status": "COMPUTED"}
r12 = calc_fees.compute_fees(f12, 100_000_000)
check("A23 期末基数冒充期间平均被拒绝",
      r12["period_actual"]["status"] == "NOT_COMPUTABLE" and r12["period_actual"]["actual_expense_amount"] is None,
      r12["period_actual"])

f13 = uniform_fees()
f13["period_actual"] = {"period_start": "2025-01-01", "period_end": "2025-01-02",
                        "day_count_convention": "INCLUSIVE", "day_count_basis": "ACT/365",
                        "daily_bases": [{"base_amount": 100_000_000, "rate": 0.00165},
                                        {"base_amount": 100_000_000, "rate": 0.00165}],
                        "average_net_assets": 100_000_000, "status": "COMPUTED"}
r13 = calc_fees.compute_fees(f13, 100_000_000)
check("A24 每日计提基数复算期间实际金额", abs(r13["period_actual"]["actual_expense_amount"] - 904.11) < 0.01,
      r13["period_actual"]["actual_expense_amount"])

check("A25 计算器不返回单一综合费率字段",
      "comprehensive_rate" not in r and "combined_rate" not in r)

# ---------------------------------------------------------------- B. 载体清单
def carrier_items():
    return [
        {"carrier_id": "C1", "carrier_name_raw": "国泰君安君享添盈2号", "manager_name": "上海国泰君安证券资产管理有限公司",
         "manager_type": "SECURITIES_AM", "legal_form": "SECURITIES_AM_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-1"], "carrier_category": "SECURITIES_AM", "amount": 153_209_236.74,
         "rule_packs": ["SECURITIES_AM_RULES"], "rule_pack_status": "RULE_COMPLETE"},
        {"carrier_id": "C2", "carrier_name_raw": "粤财信托·工信安盈1号", "manager_name": "粤财信托",
         "manager_type": "TRUST", "legal_form": "TRUST_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-2"], "carrier_category": "TRUST", "amount": 67_570_484.90,
         "rule_packs": ["TRUST_RULES"], "rule_pack_status": "RULE_COMPLETE"},
        {"carrier_id": "C3", "carrier_name_raw": "华宝信托-多策略优泰5号", "manager_name": "华宝信托",
         "manager_type": "TRUST", "legal_form": "TRUST_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-3"], "carrier_category": "TRUST", "amount": 50_146_427.18,
         "rule_packs": ["TRUST_RULES"], "rule_pack_status": "RULE_COMPLETE"},
        {"carrier_id": "C4", "carrier_name_raw": "华宝信托-多策略优泰7号", "manager_name": "华宝信托",
         "manager_type": "TRUST", "legal_form": "TRUST_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-4"], "carrier_category": "TRUST", "amount": 16_821_248.59,
         "rule_packs": ["TRUST_RULES"], "rule_pack_status": "RULE_COMPLETE"},
        {"carrier_id": "C5", "carrier_name_raw": "国泰君安期货君泽5号", "manager_name": "国泰君安期货有限公司",
         "manager_type": "FUTURES", "legal_form": "FUTURES_AM_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-5"], "carrier_category": "FUTURES_AM", "amount": 10_811_182.81,
         "rule_packs": ["SECURITIES_AM_RULES", "GENERIC_RULES"], "rule_pack_status": "RULE_PARTIAL",
         "rule_gaps": ["无独立期货资管规则包", "期货资管监管规则未覆盖"]},
        {"carrier_id": "C6", "carrier_name_raw": "中信建投稳利工享7号", "manager_name": "中信建投证券",
         "manager_type": "SECURITIES_AM", "legal_form": "SECURITIES_AM_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-6"], "carrier_category": "SECURITIES_AM", "amount": 10_096_675.54,
         "rule_packs": ["SECURITIES_AM_RULES"], "rule_pack_status": "RULE_COMPLETE"},
        {"carrier_id": "C7", "carrier_name_raw": "中信建投稳利工享10号", "manager_name": "中信建投证券",
         "manager_type": "SECURITIES_AM", "legal_form": "SECURITIES_AM_PLAN", "legal_form_status": "CONFIRMED",
         "legal_form_evidence_ids": ["EV-7"], "carrier_category": "SECURITIES_AM", "amount": 4_012_200.08,
         "rule_packs": ["SECURITIES_AM_RULES"], "rule_pack_status": "RULE_COMPLETE"},
    ]


def carrier_register(items=None):
    items = items if items is not None else carrier_items()
    return {
        "data_label": DATA_LABEL,
        "items": items,
        "summary": {
            "carrier_total": len(items),
            "manager_total": 5,
            "category_counts": {"SECURITIES_AM": 3, "TRUST": 3, "FUTURES_AM": 1},
            "confirmed_count": 7, "inferred_count": 0, "unknown_count": 0,
            "total_amount": 312_667_455.84,
        },
    }


reg = carrier_register()
agg = check_carriers.check_register(reg)
check("B01 七个载体逐项计数", agg["carrier_total"] == 7, agg["carrier_total"])
check("B02 分类数量 3/3/1 且合计=7",
      agg["category_counts"] == {"SECURITIES_AM": 3, "TRUST": 3, "FUTURES_AM": 1} and
      sum(agg["category_counts"].values()) == agg["carrier_total"], agg["category_counts"])
check("B03 管理人数量单独统计=5", agg["manager_total"] == 5, agg["manager_total"])
check("B04 同一管理人多个载体不合并", agg["category_counts"]["SECURITIES_AM"] == 3)
check("B05 载体金额合计复算", abs(agg["amount_total"] - 312_667_455.84) < 0.02, agg["amount_total"])
check("B06 规则包均存在", agg["missing_rule_packs"] == [], agg["missing_rule_packs"])
check("B07 载体清单一致性 PASS", agg["consistency"] == "PASS", agg["messages"])

d_car = {"data_label": DATA_LABEL, "dossier_id": "SYNTH-CAR", "products": [{"product_id": "P"}],
         "x_extensions": {"carriers": reg}}
f_car, s_car, _, _ = core.check_v48(d_car)
check("B08 V48 对合法七载体清单 PASS", s_car == "PASS" and not f_car, (s_car, codes(f_car)))

dup = carrier_items() + [dict(carrier_items()[0])]
reg_dup = carrier_register(dup)
reg_dup["summary"]["carrier_total"] = 8
agg_dup = check_carriers.check_register(reg_dup)
check("B09 重复载体被识别", bool(agg_dup["duplicate_carrier_ids"]) and bool(agg_dup["duplicate_identities"]),
      (agg_dup["duplicate_carrier_ids"], agg_dup["duplicate_identities"]))
check("B10 重复载体导致一致性 FAIL", agg_dup["consistency"] == "FAIL", agg_dup["messages"])
d_dup = {"dossier_id": "SYNTH-CAR-DUP", "products": [{"product_id": "P"}],
         "x_extensions": {"carriers": reg_dup}}
_, s_dup, _, _ = core.check_v48(d_dup)
check("B11 V48 拦截重复载体", s_dup == "FAIL", s_dup)

reg_sum = carrier_register()
reg_sum["summary"]["category_counts"] = {"SECURITIES_AM": 4, "TRUST": 3, "FUTURES_AM": 1}
agg_sum = check_carriers.check_register(reg_sum)
check("B12 分类合计 8≠7 被识别", agg_sum["consistency"] == "FAIL" and has(agg_sum["messages"], "不一致"),
      agg_sum["messages"])
d_sum = {"dossier_id": "SYNTH-CAR-SUM", "products": [{"product_id": "P"}],
         "x_extensions": {"carriers": reg_sum}}
_, s_sum, _, _ = core.check_v48(d_sum)
check("B13 V48 拦截分类数量不一致", s_sum == "FAIL", s_sum)

reg_pack = carrier_register()
reg_pack["items"][4]["rule_packs"] = ["FUTURES_AM_RULES"]
agg_pack = check_carriers.check_register(reg_pack)
check("B14 不存在的规则包被识别", any("FUTURES_AM_RULES" in x for x in agg_pack["missing_rule_packs"]),
      agg_pack["missing_rule_packs"])
d_pack = {"dossier_id": "SYNTH-CAR-PACK", "products": [{"product_id": "P"}],
          "x_extensions": {"carriers": reg_pack}}
f_pack, s_pack, _, _ = core.check_v48(d_pack)
check("B15 V48 报 F055_RULE_PACK_NOT_FOUND", "F055_RULE_PACK_NOT_FOUND" in codes(f_pack), codes(f_pack))

reg_fut = carrier_register()
reg_fut["items"][4]["rule_packs"] = ["SECURITIES_AM_RULES"]
reg_fut["items"][4]["rule_gaps"] = []
d_fut = {"dossier_id": "SYNTH-CAR-FUT", "products": [{"product_id": "P"}],
         "x_extensions": {"carriers": reg_fut}}
f_fut, s_fut, _, _ = core.check_v48(d_fut)
check("B16 期货资管直接套用证券规则被拦截",
      "F056_FUTURES_EQUIVALENCE" in codes(f_fut) and "F056_FUTURES_GAP_UNDECLARED" in codes(f_fut),
      codes(f_fut))

reg_unk = carrier_register()
reg_unk["items"][1]["legal_form"] = "UNKNOWN"
reg_unk["items"][1]["legal_form_status"] = "UNKNOWN"
reg_unk["items"][1]["unknown_reason"] = "未取得信托合同，仅有代销页名称"
reg_unk["items"][1]["legal_form_evidence_ids"] = []
reg_unk["summary"]["confirmed_count"] = 6
reg_unk["summary"]["unknown_count"] = 1
d_unk = {"dossier_id": "SYNTH-CAR-UNK", "products": [{"product_id": "P"}],
         "x_extensions": {"carriers": reg_unk}}
f_unk, s_unk, _, _ = core.check_v48(d_unk)
check("B17 法律形式 UNKNOWN 可保留且有原因", s_unk == "PASS", (s_unk, codes(f_unk)))
reg_unk2 = carrier_register()
reg_unk2["items"][1]["legal_form"] = "UNKNOWN"
reg_unk2["items"][1]["legal_form_status"] = "UNKNOWN"
reg_unk2["items"][1].pop("unknown_reason", None)
reg_unk2["summary"]["confirmed_count"] = 6
reg_unk2["summary"]["unknown_count"] = 1
_, s_unk2, _, _ = core.check_v48({"dossier_id": "x", "products": [{"product_id": "P"}],
                                  "x_extensions": {"carriers": reg_unk2}})
check("B18 UNKNOWN 未写原因被拦截", s_unk2 == "FAIL", s_unk2)

reg_noev = carrier_register()
reg_noev["items"][0]["legal_form_evidence_ids"] = []
_, s_noev, _, _ = core.check_v48({"dossier_id": "x", "products": [{"product_id": "P"}],
                                  "x_extensions": {"carriers": reg_noev}})
check("B19 已确认法律形式无证据被拦截", s_noev == "FAIL", s_noev)

# ---------------------------------------------------------------- C. 日期语义
def market_dossier(**over):
    md = {
        "holding_date": "2026-09-30",
        "nav_as_of": "2026-12-10",
        "publication_date": "2026-10-23",
        "retrieval_date": "2026-12-14",
        "last_updated_at": "2026-12-14T18:00:00+08:00",
        "nav_snapshots": [
            {"share_class": "A", "nav_date": "2026-09-30", "nav": 1.0209},
            {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214},
            {"share_class": "B", "nav_date": "2026-12-10", "nav": 1.0223},
        ],
    }
    md.update(over)
    return {"data_label": DATA_LABEL, "dossier_id": "SYNTH-DATE",
            "products": [{"product_id": "P", "report_date": "2026-09-30"}],
            "x_extensions": {"market_data": md}}


d_date = market_dossier()
v = validate_dates.validate_dates(d_date)
check("C01 持仓日与净值日分列时 PASS", v["status"] == "PASS", (v["status"], v["messages"]))
check("C02 nav_as_of 等于快照最新日期", v["dates"]["nav_as_of"] == "2026-12-10", v["dates"])
f47, s47, _, _ = core.check_v47(d_date)
check("C03 V47 对分列日期 PASS", s47 == "PASS" and not f47, (s47, codes(f47)))

d_pub = market_dossier(publication_date="2026-08-28")
v_pub = validate_dates.validate_dates(d_pub)
check("C04 说明书早于持仓日不算日期错误", v_pub["status"] == "PASS", (v_pub["status"], v_pub["messages"]))

d_same = market_dossier(holding_date="2026-09-30", nav_as_of="2026-09-30",
                        nav_snapshots=[{"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214}],
                        publication_date="2026-08-28")
v_same = validate_dates.validate_dates(d_same)
check("C05 持仓日=净值日合法", v_same["status"] == "PASS", (v_same["status"], v_same["messages"]))

d_miss = market_dossier(nav_snapshots=[{"share_class": "B", "nav": 1.0214}])
v_miss = validate_dates.validate_dates(d_miss)
check("C06 缺净值日期 FAIL", v_miss["status"] == "FAIL", (v_miss["status"], v_miss["messages"]))
f_miss, s_miss, _, _ = core.check_v47(d_miss)
check("C07 V47 报 F053_NAV_DATE_MISSING", "F053_NAV_DATE_MISSING" in codes(f_miss), codes(f_miss))

d_over = market_dossier(nav_snapshots=[
    {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214},
    {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0223},
])
v_over = validate_dates.validate_dates(d_over)
check("C08 同日净值被覆盖 FAIL", v_over["status"] == "FAIL" and
      any(c["code"] == "NAV_SNAPSHOT_OVERWRITE" and not c["ok"] for c in v_over["checks"]),
      v_over["messages"])
f_over, s_over, _, _ = core.check_v47(d_over)
check("C09 V47 报 F054_NAV_OVERWRITE", "F054_NAV_OVERWRITE" in codes(f_over), codes(f_over))

d_asof = market_dossier(nav_as_of="2026-09-30")
v_asof = validate_dates.validate_dates(d_asof)
check("C10 nav_as_of 非最新日期 FAIL", v_asof["status"] == "FAIL", v_asof["messages"])

d_def = market_dossier(nav_snapshots=[
    {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214, "date_status": "DATE_NOT_VERIFIED"}])
f_def, _, _, _ = core.check_v47(d_def)
check("C11 未知日期被写成持仓日被拦截", "F054_NAV_DATE_DEFAULTED" in codes(f_def), codes(f_def))

d_y = market_dossier()
d_y["x_extensions"]["fees"] = {"yield_analysis": {"share_class": "B", "period_end": "2026-12-31",
                                                  "yield_type": "AFTER_FEES"}}
v_y = validate_dates.validate_dates(d_y)
check("C12 收益率期末无同类净值 FAIL", v_y["status"] == "FAIL" and
      any(c["code"] == "YIELD_PERIOD_HAS_NAV" and not c["ok"] for c in v_y["checks"]), v_y["messages"])

d_cls = market_dossier(nav_snapshots=[
    {"share_class": "A", "nav_date": "2026-09-30", "nav": 1.0209},
    {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214}], nav_as_of="2026-09-30")
v_cls = validate_dates.validate_dates(d_cls)
check("C13 不同份额类别同日净值不冲突", v_cls["status"] == "PASS", v_cls["messages"])

# ---------------------------------------------------------------- D. 中文化与机器接口
skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
check("D01 SKILL 新增 §6.2 时间语义", "### 6.2 时间语义与净值快照" in skill)
check("D02 SKILL 新增 §6.3 费用口径", "### 6.3 费用口径" in skill)
check("D03 SKILL 新增 §6.4 载体清单", "### 6.4 资管载体清单与法律形式" in skill)
check("D04 SKILL 声明默认简体中文", "默认使用自然、准确的简体中文" in skill)
check("D05 SKILL 保留机器接口边界", "JSON 键名、Schema 属性" in skill)
check("D06 SKILL 版本为 1.2.5", re.search(r"(?m)^version:\s*1\.2\.5$", skill) is not None)
check("D07 SKILL 检查范围 V01–V49", "V01–V49" in skill and "V01–V46" not in skill)

schema_text = ""
for p in (ROOT / "schemas").glob("*.json"):
    schema_text += p.read_text(encoding="utf-8")
check("D08 Schema 未被中文化", "已披露" not in schema_text and "尚未验证" not in schema_text)
json.loads((ROOT / "schemas" / "dossier.schema.json").read_text(encoding="utf-8"))
check("D09 dossier.schema.json 可解析", True)
for p in (ROOT / "schemas").glob("*.json"):
    json.loads(p.read_text(encoding="utf-8"))
check("D10 全部 Schema 可解析", True)

index = json.loads((ROOT / "rule_packs" / "RULE-PACK-INDEX.json").read_text(encoding="utf-8"))
pack_ids = {p["pack_id"] for p in index["packs"]}
check("D11 规则包索引可加载 17 个", len(pack_ids) == 17, len(pack_ids))
check("D12 未虚构期货资管规则包", "FUTURES_AM_RULES" not in pack_ids)

for rel in ["references/fee-and-terms.md", "references/verification-rules.md", "references/evidence-status-zh.md"]:
    text = (ROOT / rel).read_text(encoding="utf-8")
    check("D13 中文参考文档可读：" + rel, "未披露" in text or "费用" in text)

status_zh = (ROOT / "references" / "evidence-status-zh.md").read_text(encoding="utf-8")
for en, zh in [("DISCLOSED", "已披露"), ("VERIFIED", "已核验"), ("INFERRED", "合理推断"),
               ("NOT_VERIFIED", "尚未验证"), ("NOT_COMPUTABLE", "无法计算"),
               ("CONFLICT", "存在冲突"), ("PARTIAL", "部分完成"),
               ("PUBLIC_DISCLOSURE_BOUNDARY", "已到达公开披露边界")]:
    check("D14 术语映射 %s→%s" % (en, zh), en in status_zh and zh in status_zh)

for pat in ["0.2187", "0.0042", "25G5771B", "2026-09-30", "2026-12-10", "73734013", "378771708"]:
    hit = [p.name for p in (ROOT / "scripts").glob("*.py") if pat in p.read_text(encoding="utf-8")]
    check("D15 脚本未硬编码 %s" % pat, not hit, hit)

def raises_decision_removed(fn):
    try:
        fn()
    except Exception as exc:  # noqa: BLE001
        return type(exc).__name__ == "DecisionRemovedError"
    return False


check("D16 分类决策入口已移除", raises_decision_removed(lambda: classify_product.classify({})))
check("D17 路由决策入口已移除", raises_decision_removed(lambda: route_rules.node_pack({})))
check("D18 CHECK_CODES 共 49 项", len(core.CHECK_CODES) == 49, len(core.CHECK_CODES))
check("D19 V47–V49 已注册", all(c in core.CHECK_CODES for c in ("V47", "V48", "V49")))
check("D20 flt_core.VERSION=1.2.5", core.VERSION == "1.2.5", core.VERSION)
check("D21 VERSION 文件=1.2.5", (ROOT / "VERSION").read_text(encoding="utf-8").strip() == "1.2.5")

# 报告与档案一致性
d_rc = market_dossier()
d_rc["products"][0]["net_assets"] = 100_000_000
d_rc["x_extensions"]["carriers"] = carrier_register()
d_rc["x_extensions"]["fees"] = uniform_fees()
report_md = """
# 测试报告

持仓日期 2026-09-30；净值日期 2026-12-10。

<!-- CARRIER-SUMMARY: {"total": 7, "category_counts": {"SECURITIES_AM": 3, "TRUST": 3, "FUTURES_AM": 1}} -->
<!-- FEE-SUMMARY: {"known_amount_total_per_year": 170000, "product_level_burden_pct": 0.0017, "period_status": "COMPUTED", "bases": ["PRODUCT_NET_ASSETS"]} -->
"""
rc = rcc.check(d_rc, None, report_md)
check("D22 报告与档案一致时 PASS", rc["status"] == "PASS", rc["messages"])
bad_md = report_md.replace('"known_amount_total_per_year": 170000', '"known_amount_total_per_year": 999999')
rc_bad = rcc.check(d_rc, None, bad_md)
check("D23 报告费用合计不符时 FAIL", rc_bad["status"] == "FAIL" and
      any(c["code"] == "RC04_FEE_AMOUNT" and not c["ok"] for c in rc_bad["checks"]), rc_bad["messages"])
no_date_md = report_md.replace("2026-12-10", "近期")
rc_date = rcc.check(d_rc, None, no_date_md)
check("D24 报告缺净值日期时 FAIL", rc_date["status"] == "FAIL", rc_date["messages"])

builder = (ROOT / "scripts" / "build_investigation.py").read_text(encoding="utf-8")
check("D25 构建器含中文费用章节", "费用口径" in builder)
check("D26 构建器写一致性记录", "report_consistency.json" in builder)
check("D27 构建器含载体清单章节", "资管载体清单" in builder)
check("D28 构建器含日期口径章节", "产品与日期口径" in builder)

# ---------------------------------------------------------------- 汇总
passed = sum(1 for c in checks if c["result"] == "PASS")
report = {
    "suite": "v125_financial_semantics_and_chinese",
    "data_label": DATA_LABEL,
    "total": len(checks),
    "passed": passed,
    "failed": len(checks) - passed,
    "checks": checks,
}
(ROOT / "tests" / "v125-semantics-test-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({"status": "PASS" if passed == len(checks) else "FAIL",
                  "total": len(checks), "passed": passed}, ensure_ascii=False))
if passed != len(checks):
    for c in checks:
        if c["result"] == "FAIL":
            print("FAIL:", c["name"], c["detail"])
sys.exit(0 if passed == len(checks) else 1)