#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.0 缺陷修复测试：金额、份额、债券主档、视图、五分区、类别级、时效、检索计划。"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import flt_core as core

BASE = json.loads((TESTS / "fixtures" / "case-006-v12-platform.json").read_text(encoding="utf-8"))
records = []


def fresh():
    return copy.deepcopy(BASE)


def refresh_cov(d):
    d["coverage"] = core.compute_coverage(d)
    return d


def asset(d, aid):
    return next(a for a in d["assets"] if a["asset_id"] == aid)


def risk(d, rid):
    return next(r for r in d["risks"] if r["risk_id"] == rid)


def master(d, bm_id):
    return next(m for m in d["bond_masters"] if m["bond_master_id"] == bm_id)


def run(suite, tid, desc, fn, mutate=None, expect=(), structure=False, allow_na=False):
    d = fresh()
    if mutate:
        mutate(d)
    try:
        if structure:
            findings = core.validate_structure(d)
            status = "STRUCTURE"
        else:
            result = fn(d)
            findings, status = result[0], result[1]
    except Exception as exc:  # 测试自身错误必须暴露
        records.append({"suite": suite, "id": tid, "description": desc, "status": "TEST_ERROR",
                        "error": repr(exc), "ok": False})
        return
    codes = [f.get("code") for f in findings]
    errors = [f for f in findings if f.get("severity") == "ERROR"]
    if expect:
        ok = all(code in codes for code in expect)
    else:
        ok = not errors
    if allow_na and status == "NOT_APPLICABLE":
        ok = True
    records.append({"suite": suite, "id": tid, "description": desc, "status": status,
                    "codes": codes, "expected": list(expect), "ok": bool(ok)})


def sole_proof():
    return {
        "sole_investor_evidence": "信托合同与委托人清单显示唯一委托人",
        "carrier_structure": "单一资金信托，无其他份额持有人",
        "other_investors": False,
        "other_assets": False,
        "liabilities_or_subordination": "无优先级/劣后级，无对外负债",
        "nav_reconciliation": "信托净资产与产品持有金额一致",
        "scope": "仅适用于该信托计划本报告期",
        "invalidation_conditions": "出现新委托人、其他资产或负债时失效",
    }


def single_proof():
    return {
        "single_asset_or_project": "信托仅对应一笔融资项目",
        "amount_reconciliation": "信托规模与贷款本金核对一致",
        "no_material_other_assets_or_liabilities": "管理报告未列示其他重大资产或负债",
        "source_sufficiency": "信托合同、管理报告、放款凭证齐全",
        "no_conflict": "与其他披露无冲突",
        "scope": "仅本报告期",
        "invalidation_conditions": "新增资产、负债或份额变化时失效",
    }


def valid_category(cid="CAT-0001", amount=100000000, ratio=0.1, ctype="BANK_DEPOSIT",
                   status="IDENTIFIED", disclosure="CATEGORY_ONLY"):
    return {
        "category_id": cid,
        "category_type": ctype,
        "category_name": "银行存款（类别级）",
        "category_amount": amount,
        "category_ratio": ratio,
        "reporting_period": "2026-09-30",
        "disclosure_level": disclosure,
        "source_id": "EV-0007",
        "evidence_id": "EV-0007",
        "lookthrough_status": status,
        "per_instrument_status": "UNAVAILABLE",
        "amount_detail": {
            "amount_value": amount, "currency": "CNY", "amount_type": "CASH_BALANCE",
            "amount_unit": "YUAN", "valuation_basis": "CASH_VALUE",
            "valuation_date": "2026-09-30", "reporting_period": "2026-09-30",
            "source_id": "EV-0007", "evidence_id": "EV-0007",
            "confidence_status": "CONFIRMED_AMOUNT", "calculation_method": "CATEGORY_DISCLOSURE",
        },
    }

# ---------------------------------------------------------------- 金额 V17

run("amount", "A01", "基准金额勾稽应通过", core.check_v17)
run("amount", "A02", "风险金额明细缺失", core.check_v17,
    lambda d: risk(d, "RSK-0001").pop("amount_detail"), ["F023"])
run("amount", "A03", "风险明细值与 exposure_amount 不一致", core.check_v17,
    lambda d: risk(d, "RSK-0001")["amount_detail"].update({"amount_value": 190000000}), ["F023"])
run("amount", "A04", "风险金额类型错误", core.check_v17,
    lambda d: risk(d, "RSK-0001")["amount_detail"].update({"amount_type": "PRODUCT_NET_ASSETS"}), ["F023"])
run("amount", "A05", "上界金额不得标 CONFIRMED", core.check_v17,
    lambda d: (risk(d, "RSK-0001")["amount_detail"].update({"confidence_status": "UPPER_BOUND_AMOUNT"}),
               risk(d, "RSK-0001").update({"confidence": "CONFIRMED"})), ["F023"])
run("amount", "A06", "风险无资产路径", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_asset_ids": []}), ["F023"])
run("amount", "A07", "风险比例与金额/分母不符", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_ratio": 0.25}), ["F023"])
run("amount", "A08", "风险金额超出 1% 实质偏差", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_amount": 203000000}), ["F023"])
run("amount", "A09", "舍入差异应只告警不应误判实质错误", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_amount": 200150000}), ["F023"])
run("amount", "A10", "资产报告期与当前持仓混用", core.check_v17,
    lambda d: (asset(d, "AST-0007").update({"report_date": "2026-06-30"}),
               asset(d, "AST-0007")["amount_detail"].update({"reporting_period": "2026-06-30"})), ["F023"])
run("amount", "A11", "风险币种缺少汇率", core.check_v17,
    lambda d: risk(d, "RSK-0001")["amount_detail"].update({"currency": "USD"}), ["F023"])
run("amount", "A12", "以亿元表示的等值金额应通过", core.check_v17,
    lambda d: risk(d, "RSK-0001")["amount_detail"].update({"amount_value": 2, "amount_unit": "YI_YUAN"}))
run("amount", "A13", "债券资产使用现金金额类型", core.check_v17,
    lambda d: asset(d, "AST-0003")["amount_detail"].update({"amount_type": "CASH_BALANCE"}), ["F023"])
run("amount", "A14", "资产金额明细缺失", core.check_v17,
    lambda d: asset(d, "AST-0007").pop("amount_detail"), ["F023"])
run("amount", "A15", "资产明细金额被篡改导致路径勾稽失败", core.check_v17,
    lambda d: asset(d, "AST-0007")["amount_detail"].update({"amount_value": 170000000}), ["F023"])
run("amount", "A16", "残差金额无证据", core.check_v17,
    lambda d: (risk(d, "RSK-0001").update({"exposure_asset_ids": []}),
               risk(d, "RSK-0001")["amount_detail"].update({"amount_type": "RESIDUAL_UNDISCLOSED"}),
               risk(d, "RSK-0001").update({"evidence_ids": []})), ["F023"])
run("amount", "A17", "合法残差金额应通过", core.check_v17,
    lambda d: (risk(d, "RSK-0001").update({"exposure_asset_ids": [], "category": "R11"}),
               risk(d, "RSK-0001")["amount_detail"].update({"amount_type": "RESIDUAL_UNDISCLOSED",
                                                            "calculation_method": "NAV_RESIDUAL"})))
run("amount", "A18", "风险同时包含载体与底层资产", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_asset_ids": ["AST-0001", "AST-0007"]}), ["F023"])
run("amount", "A19", "风险引用不存在资产", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"exposure_asset_ids": ["AST-9999"]}), ["F023"])
run("amount", "A20", "风险分母登记错误", core.check_v17,
    lambda d: risk(d, "RSK-0001").update({"ratio_denominator_value": 2000000000}), ["F023"])
run("amount", "A21", "推定份额路径不得形成 CONFIRMED 风险", core.check_v17,
    lambda d: (asset(d, "AST-0001").update({"share_status": "SOLE_INVESTOR_PRESUMPTION",
                                            "share_presumption": sole_proof()})), ["F023"])
run("amount", "A22", "同一资产多个风险标签不得被误判为重复金额", core.check_v17,
    lambda d: d["risks"].append({**copy.deepcopy(risk(d, "RSK-0001")), "risk_id": "RSK-0003",
                                 "category": "R03", "title": "流动性风险"}))

# ---------------------------------------------------------------- 份额 V18

run("share", "S01", "基准份额状态应通过", core.check_v18)
# S02/S17 预期修正（v1.2.1 / E11）：AST-0001、AST-0002 由产品直接持有（顶层直接持有），
# 其敞口由 持有金额/载体净资产 决定，不再要求提供嵌套份额证明；原预期要求 F024 属于被 E11 认定的缺陷行为。
run("share", "S02", "顶层直接持有载体不要求嵌套份额证明", core.check_v18,
    lambda d: asset(d, "AST-0001").pop("share_status"))
run("share", "S02b", "嵌套载体缺少份额状态仍须报错", core.check_v18,
    lambda d: asset(d, "AST-0007").update({"node_type": "TRUST", "carrier_net_assets": 50000000,
                                            "share_status": None}), ["F024"])
run("share", "S03", "VERIFIED_SHARE 缺少数值", core.check_v18,
    lambda d: asset(d, "AST-0001").pop("parent_ownership_share"), ["F024"])
run("share", "S04", "份额超过 100%", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"parent_ownership_share": 1.2}), ["F024"])
run("share", "S05", "单一投资人推定证据缺项", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SOLE_INVESTOR_PRESUMPTION",
                                            "share_presumption": {"sole_investor_evidence": "唯一委托人"}}),
    ["F024"])
run("share", "S06", "单一投资人推定证据完整应通过", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SOLE_INVESTOR_PRESUMPTION",
                                            "share_presumption": sole_proof()}))
run("share", "S07", "单一投资人但存在其他投资人应拒绝", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SOLE_INVESTOR_PRESUMPTION",
                                            "share_presumption": {**sole_proof(), "other_investors": True}}),
    ["F024"])
run("share", "S08", "单一资产通道推定完整应通过", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SINGLE_ASSET_CONDUIT_PRESUMPTION",
                                            "share_presumption": single_proof(),
                                            "share_evidence_ids": ["EV-0003"]}))
run("share", "S09", "单一资产通道推定缺冲突结论", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SINGLE_ASSET_CONDUIT_PRESUMPTION",
                                            "share_presumption": {**single_proof(), "no_conflict": False},
                                            "share_evidence_ids": ["EV-0003"]}), ["F024"])
run("share", "S10", "单一资产通道推定缺证据", core.check_v18,
    lambda d: (asset(d, "AST-0001").update({"share_status": "SINGLE_ASSET_CONDUIT_PRESUMPTION",
                                            "share_presumption": single_proof()}),
               asset(d, "AST-0001").pop("share_evidence_ids", None)), ["F024"])
run("share", "S11", "份额不可得应保持无数值份额", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_UNAVAILABLE",
                                            "parent_ownership_share": None}))
run("share", "S12", "份额不可得却给出数值", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_UNAVAILABLE",
                                            "parent_ownership_share": 1.0}), ["F024"])
run("share", "S13", "份额冲突不得标 PASS", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_CONFLICTED",
                                            "verification_status": "PASS"}), ["F024"])
run("share", "S14", "底层配置比例与金额/载体总资产不符", core.check_v18,
    lambda d: asset(d, "AST-0007").update({"underlying_asset_allocation": 0.5}), ["F024"])
run("share", "S15", "底层配置比例超过 1", core.check_v18,
    lambda d: asset(d, "AST-0007").update({"underlying_asset_allocation": 1.2}), ["F024"])
run("share", "S16", "VERIFIED_SHARE 缺少份额证据", core.check_v18,
    lambda d: asset(d, "AST-0002").pop("share_evidence_ids"), ["F024"])
# S17 预期修正（v1.2.1 / E11）：多个顶层直接持有载体同样不要求嵌套份额证明。
run("share", "S17", "多个顶层直接持有载体无份额状态仍合法", core.check_v18,
    lambda d: [asset(d, x).pop("share_status") for x in ("AST-0001", "AST-0002")])
run("share", "S18", "顶层直接持有标记为份额不可得应告警", core.check_v18,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_UNAVAILABLE",
                                            "parent_ownership_share": None}))

# ---------------------------------------------------------------- 债券主档 V20? V19

run("bond", "B01", "基准债券主档应通过", core.check_v19)
run("bond", "B02", "债券资产缺少主档引用", core.check_v19,
    lambda d: asset(d, "AST-0007").pop("bond_master_id"), ["F025"])
run("bond", "B03", "引用不存在主档", core.check_v19,
    lambda d: asset(d, "AST-0007").update({"bond_master_id": "BM-9999"}), ["F025"])
run("bond", "B04", "债券代码与主档不一致", core.check_v19,
    lambda d: asset(d, "AST-0007").update({"bond_code": "999999"}), ["F025"])
run("bond", "B05", "发行人名称与主档不一致", core.check_v19,
    lambda d: asset(d, "AST-0007").update({"issuer_name": "某其他公司"}), ["F025"])
run("bond", "B06", "多候选映射不得确认", core.check_v19,
    lambda d: (master(d, "BM-0004").update({"mapping_status": "MULTIPLE_CANDIDATES"}),
               asset(d, "AST-0007").update({"bond_master_id": "BM-0004"})), ["F025"])
run("bond", "B07", "仅简称模糊匹配不得确认", core.check_v19,
    lambda d: master(d, "BM-0004").update({"mapping_method": "FUZZY_NAME",
                                            "mapping_status": "UNIQUE_MAPPING"}), ["F025"])
run("bond", "B08", "主档携带风险属性", core.check_v19,
    lambda d: master(d, "BM-0001").update({"issuer_sector": "REAL_ESTATE"}), ["F025"])
run("bond", "B09", "发行人更名缺少变更证据", core.check_v19,
    lambda d: master(d, "BM-0001").update({"issuer_former_names": ["旧名称"]}), ["F025"])
run("bond", "B10", "同一代码映射多个发行人", core.check_v19,
    lambda d: master(d, "BM-0002").update({"bond_code": master(d, "BM-0001")["bond_code"],
                                            "issuer_id": "ENT-0003", "issuer_name": "某装备制造集团有限公司"}),
    ["F025"])
run("bond", "B11", "主档证据不足 E2", core.check_v19,
    lambda d: (d["evidence"].append({**copy.deepcopy(next(e for e in d["evidence"] if e["evidence_id"] == "EV-0008")),
                                     "evidence_id": "EV-1001", "evidence_level": "E3"}),
               master(d, "BM-0001").update({"evidence_id": "EV-1001"})), ["F025"])
run("bond", "B12", "历史发行人状态不得确认", core.check_v19,
    lambda d: (master(d, "BM-0004").update({"mapping_status": "HISTORICAL_ISSUER"}),
               asset(d, "AST-0007").update({"bond_master_id": "BM-0004"})), ["F025"])
run("bond", "B13", "主档不可用状态不得确认", core.check_v19,
    lambda d: (master(d, "BM-0004").update({"mapping_status": "UNAVAILABLE"}),
               asset(d, "AST-0007").update({"bond_master_id": "BM-0004"})), ["F025"])
run("bond", "B14", "代码大小写不敏感应通过", core.check_v19,
    lambda d: asset(d, "AST-0007").update({"bond_code": "102600001"}))
run("bond", "B15", "多候选被当作确认使用", core.check_v19,
    lambda d: master(d, "BM-0004").update({"mapping_status": "MULTIPLE_CANDIDATES",
                                            "used_as_confirmed": True}), ["F025"])
run("bond", "B16", "官方唯一映射应通过", core.check_v19)
run("bond", "B17", "代码相同但发行人不同的主档并存", core.check_v19,
    lambda d: master(d, "BM-0002").update({"bond_code": "102600001", "issuer_id": "ENT-0004",
                                            "issuer_name": "某其他主体"}), ["F025"])

# ---------------------------------------------------------------- 视图 V20

def clone_asset(d, src_id, new_id, view, parent="PRD-0001"):
    a = copy.deepcopy(asset(d, src_id))
    a["asset_id"] = new_id
    a["view_type"] = view
    d["assets"].append(a)
    d["relationships"].append({
        "relationship_id": "REL-X%s" % new_id, "relation_type": "INVESTS_IN",
        "from_node": parent, "to_node": new_id, "report_date": "2026-09-30",
        "status": "FULL", "evidence_ids": ["EV-0007"],
    })


run("view", "V01", "基准视图应通过", core.check_v20)
run("view", "V02", "穿透前后同键重复", core.check_v20,
    lambda d: clone_asset(d, "AST-0007", "AST-0091", "PRE_LOOKTHROUGH", "AST-0001"), ["F026"])
run("view", "V03", "直接持有与穿透后重复", core.check_v20,
    lambda d: clone_asset(d, "AST-0007", "AST-0092", "DIRECT_HOLDINGS", "AST-0001"), ["F026"])
run("view", "V04", "聚合视图与逐笔重复", core.check_v20,
    lambda d: clone_asset(d, "AST-0007", "AST-0093", "AGGREGATED_HOLDINGS", "AST-0001"), ["F026"])
run("view", "V05", "历史快照进入当前资产图", core.check_v20,
    lambda d: clone_asset(d, "AST-0007", "AST-0094", "HISTORICAL_SNAPSHOT"), ["F026"])
run("view", "V06", "历史快照报告期不一致", core.check_v20,
    lambda d: (clone_asset(d, "AST-0007", "AST-0095", "HISTORICAL_SNAPSHOT"),
               asset(d, "AST-0095").update({"report_date": "2025-06-30"})), ["F026"])
run("view", "V07", "经济敞口 ID 在穿透前后重复", core.check_v20,
    lambda d: (asset(d, "AST-0007").update({"economic_exposure_id": "ECON-1"}),
               clone_asset(d, "AST-0007", "AST-0096", "PRE_LOOKTHROUGH", "AST-0001"),
               asset(d, "AST-0096").update({"economic_exposure_id": "ECON-1"})), ["F026"])
run("view", "V08", "同一发行人不同债券不应判重复", core.check_v20)
run("view", "V09", "多路径持有且已登记合并组应通过", core.check_v20)
run("view", "V10", "多路径缺少合并组", core.check_v20,
    lambda d: asset(d, "AST-0007").pop("multi_path_group_id"), ["F026"])
run("view", "V11", "资产缺少 view_type", core.check_v20,
    lambda d: asset(d, "AST-0001").pop("view_type"), ["F026"])
run("view", "V12", "最终敞口视图非法", core.check_v20,
    lambda d: d.update({"exposure_view": "PRE_LOOKTHROUGH"}), ["F026"])
run("view", "V13", "同键同层重复且无合并组", core.check_v20,
    lambda d: (clone_asset(d, "AST-0007", "AST-0097", "POST_LOOKTHROUGH", "AST-0001"),
               asset(d, "AST-0097").pop("multi_path_group_id")), ["F026"])
run("view", "V14", "两个不同债券同发行人应通过", core.check_v20)
run("view", "V15", "仅聚合视图不重复", core.check_v20,
    lambda d: (asset(d, "AST-0007").update({"view_type": "AGGREGATED_HOLDINGS"}),
               asset(d, "AST-0011").update({"view_type": "AGGREGATED_HOLDINGS"})))
run("view", "V16", "历史快照同报告期仍不得进入当前图", core.check_v20,
    lambda d: clone_asset(d, "AST-0007", "AST-0098", "HISTORICAL_SNAPSHOT"), ["F026"])

# ---------------------------------------------------------------- 五分区 V21

def cov(d):
    d["coverage"] = core.compute_coverage(d)
    return d


def use_cov(d):
    return core.check_v21(d, d["coverage"])


def cov_bad(**kw):
    def mutate(d):
        d["coverage"].update(kw)
    return mutate


def cov_recompute_then(**kw):
    def mutate(d):
        refresh_cov(d)
        d["coverage"].update(kw)
    return mutate


run("partition", "P01", "基准五分区应闭合", use_cov)
run("partition", "P02", "分区金额被篡改不闭合", use_cov,
    cov_bad(penetrated_amount=870000000), ["F027"])
run("partition", "P03", "缺少 identified_unresolved 字段", use_cov,
    lambda d: d["coverage"].pop("identified_unresolved_amount"), ["F027"])
run("partition", "P04", "分区金额为负", use_cov,
    cov_bad(undisclosed_amount=-1), ["F027"])
run("partition", "P05", "identified_amount 不等于三层之和", use_cov,
    cov_bad(identified_amount=990000000), ["F027"])
run("partition", "P06", "类别级金额未进入 identified_unresolved",
    use_cov,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               refresh_cov(d),
               d["coverage"].update({"identified_unresolved_amount": 0.0})), ["F027"])
run("partition", "P07", "存在未知金额但未披露", use_cov,
    cov_bad(unknown_top_level_count=1, unidentified_amount=0), ["F027"])
run("partition", "P08", "五分区比例合计不为 1", use_cov,
    cov_bad(penetrated_ratio=1.06), ["F027"])
run("partition", "P09", "份额不可得应进入 identified_unresolved", use_cov,
    lambda d: asset(d, "AST-0001").update({"share_status": "SHARE_UNAVAILABLE",
                                            "parent_ownership_share": None}))
run("partition", "P10", "H 类资产在 v1.2 应进入 unidentified", use_cov)
run("partition", "P11", "分母不可核算时仍应给出五分区语义", use_cov,
    lambda d: d["products"][0].update({"net_assets": None, "disclosure_scope": "TOP10"}))
run("partition", "P12", "类别金额超过净资产", use_cov,
    lambda d: (d["products"][0].update({"net_assets": 900000000}),
               d.update({"category_assets": [valid_category(amount=100000000, ratio=0.111111)]}),
               refresh_cov(d),
               d["coverage"].update({"total_accountable": 900000000})), ["F027"])
run("partition", "P13", "unidentified 金额为负", use_cov,
    cov_bad(unidentified_amount=-5), ["F027"])
run("partition", "P14", "类别级汇总金额字段缺失", use_cov,
    lambda d: d["coverage"].pop("category_level_amount"), ["F027"])
run("partition", "P15", "v1.1 档案不强制五分区字段", use_cov,
    lambda d: d.update({"schema_version": "1.1.0"}))

# ---------------------------------------------------------------- 类别级 V22

run("category", "C01", "无类别级资产应通过", core.check_v22)
run("category", "C02", "合法类别级资产应通过", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category()]}))
run("category", "C03", "类别级缺少 category_type", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("category_type")), ["F028"])
run("category", "C04", "类别级类型非法", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(ctype="NOT_A_TYPE")]}), ["F028"])
run("category", "C05", "类别金额为零", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(amount=0)]}), ["F028"])
run("category", "C06", "类别比例与金额/净资产不符", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(ratio=0.2)]}), ["F028"])
run("category", "C07", "类别声称 FULL 但无逐笔主体", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(status="FULL")]}), ["F028"])
run("category", "C08", "类别金额超过净资产", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(amount=1200000000, ratio=1.2)]}), ["F028"])
run("category", "C09", "类别 ID 重复", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(), valid_category()]}), ["F028"])
run("category", "C10", "类别披露层级非法", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(disclosure="BAD")]}), ["F028"])
run("category", "C11", "类别金额与 amount_detail 不一致", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0]["amount_detail"].update({"amount_value": 90000000})), ["F028"])
run("category", "C12", "类别金额明细缺失", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("amount_detail")), ["F028"])
run("category", "C13", "类别缺少披露层级", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("disclosure_level")), ["F028"])
run("category", "C14", "类别缺少来源证据", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("evidence_id")), ["F028"])
run("category", "C15", "类别状态非法", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(status="BAD_STATUS")]}), ["F028"])
run("category", "C16", "未知类别类型应拒绝", core.check_v22,
    lambda d: d.update({"category_assets": [valid_category(ctype="UNKNOWN")]}), ["F028"])
run("category", "C17", "类别 FULL 但有逐笔 ID 应通过", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category(status="FULL")]}),
               d["category_assets"][0].update({"instrument_ids": ["AST-0005"]})))
run("category", "C18", "类别金额为不可解析字符串", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].update({"category_amount": "abc"})), ["F028"])
run("category", "C19", "类别比例缺失应报错", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("category_ratio")), ["F028"])
run("category", "C20", "类别级报告期缺失", core.check_v22,
    lambda d: (d.update({"category_assets": [valid_category()]}),
               d["category_assets"][0].pop("reporting_period")), ["F028"])

# ---------------------------------------------------------------- 时效 V24

run("freshness", "F01", "基准时效应通过", core.check_v24)
run("freshness", "F02", "过期报告应识别 STALE", core.check_v24,
    lambda d: (d["products"][0].update({"report_date": "2024-01-01"}),
               d["products"][0].update({"freshness_status": "CURRENT"})), ["F030"])
run("freshness", "F03", "时效声明与策略重算不一致", core.check_v24,
    lambda d: d["products"][0].update({"freshness_status": "RECENT"}), ["F030"])
run("freshness", "F04", "SUPERSEDED 缺少替代资料", core.check_v24,
    lambda d: d["products"][0].update({"freshness_status": "SUPERSEDED"}), ["F030"])
run("freshness", "F05", "报告期不可解析", core.check_v24,
    lambda d: d["products"][0].update({"report_date": "NOT_A_DATE"}), ["F030"])
run("freshness", "F06", "货币基金 100 天应为 AGING", core.check_v24,
    lambda d: (d["product_classification"].update({"product_type_l2": "MONEY_MARKET_FUND"}),
               d["products"][0].update({"report_date": "2026-08-01", "freshness_status": "CURRENT"})), ["F030"])
run("freshness", "F07", "ETF 100 天应为 RECENT", core.check_v24,
    lambda d: (d["product_classification"].update({"product_type_l2": "ETF"}),
               d["products"][0].update({"report_date": "2026-08-01", "freshness_status": "RECENT"})))
run("freshness", "F08", "过期季度报告证据不得支撑 CONFIRMED", core.check_v24,
    lambda d: next(e for e in d["evidence"] if e["evidence_id"] == "EV-0007").update(
        {"document_type": "QUARTERLY_REPORT", "report_date": "2024-01-01", "freshness_status": "CURRENT"}), ["F030"])
run("freshness", "F09", "PCF 40 天应为 AGING", core.check_v24,
    lambda d: next(e for e in d["evidence"] if e["evidence_id"] == "EV-0007").update(
        {"document_type": "PCF", "report_date": "2026-11-02", "freshness_status": "AGING"}))
run("freshness", "F10", "募集说明书 5 年仍可为 CURRENT", core.check_v24,
    lambda d: next(e for e in d["evidence"] if e["evidence_id"] == "EV-0008").update(
        {"document_type": "PROSPECTUS", "report_date": "2021-01-01", "freshness_status": "CURRENT"}))
run("freshness", "F11", "年报 400 天应为 RECENT", core.check_v24,
    lambda d: next(e for e in d["evidence"] if e["evidence_id"] == "EV-0007").update(
        {"document_type": "ANNUAL_REPORT", "report_date": "2025-11-01", "freshness_status": "RECENT"}))
run("freshness", "F12", "产品报告期缺失应 UNKNOWN", core.check_v24,
    lambda d: d["products"][0].pop("report_date"), ["F030"])
run("freshness", "F13", "未来报告期应被时效检查拒绝", core.check_v24,
    lambda d: (d["products"][0].update({"report_date": "2027-01-01"}),),
    ["F030"])
run("freshness", "F14", "历史快照 500 天应保留历史属性", core.check_v24,
    lambda d: d.update({"history": [{"report_date": "2025-01-01", "positions": []}]}))
run("freshness", "F15", "银行理财 400 天应为 STALE", core.check_v24,
    lambda d: (d["products"][0].update({"report_date": "2025-11-01", "freshness_status": "STALE"}),
               d["risks"][0].update({"confidence": "CONFIRMED"})), ["F030"])
run("freshness", "F16", "时效状态非法", core.check_v24,
    lambda d: d["products"][0].update({"freshness_status": "NOT_A_STATUS"}), ["F030"])

# ---------------------------------------------------------------- 检索 V25

run("retrieval", "R01", "基准检索计划应通过", core.check_v25)
run("retrieval", "R02", "缺少 retrieval_plan", core.check_v25,
    lambda d: d.pop("retrieval_plan"), ["F031"])
run("retrieval", "R03", "官方来源为空", core.check_v25,
    lambda d: d["retrieval_plan"].update({"official_sources": []}), ["F031"])
run("retrieval", "R04", "应披露资料为空", core.check_v25,
    lambda d: d["retrieval_plan"].update({"expected_disclosures": []}), ["F031"])
run("retrieval", "R05", "检索计划未在检索前形成", core.check_v25,
    lambda d: d["retrieval_plan"].update({"prepared_before_search": False}), ["F031"])
run("retrieval", "R06", "检索状态非法", core.check_v25,
    lambda d: d["retrieval_plan"]["searches"][0].update({"status": "ERROR"}), ["F031"])
run("retrieval", "R07", "检索失败未记录错误", core.check_v25,
    lambda d: d["retrieval_plan"]["searches"][0].update({"status": "FAILED", "error": None}), ["F031"])
run("retrieval", "R08", "搜索无结果却记录错误", core.check_v25,
    lambda d: d["retrieval_plan"]["searches"][0].update({"status": "NO_RESULT", "error": "404"}), ["F031"])
run("retrieval", "R09", "没有任何成功检索", core.check_v25,
    lambda d: [s.update({"status": "NO_RESULT"}) for s in d["retrieval_plan"]["searches"]], ["F031"])
run("retrieval", "R10", "失败清单包含非失败状态", core.check_v25,
    lambda d: d["retrieval_plan"].update({"failures": [{"status": "NOT_FOUND"}]}), ["F031"])
run("retrieval", "R11", "未解决检索项未登记缺口", core.check_v25,
    lambda d: d["retrieval_plan"].update({"unresolved_items": [{"item": "缺失报告", "target_id": "AST-9999"}]}),
    ["F031"])
run("retrieval", "R12", "检索列表为空", core.check_v25,
    lambda d: d["retrieval_plan"].update({"searches": []}), ["F031"])
run("retrieval", "R13", "缺少 plan_id", core.check_v25,
    lambda d: d["retrieval_plan"].pop("plan_id"), ["F031"])
run("retrieval", "R14", "缺少 prepared_at", core.check_v25,
    lambda d: d["retrieval_plan"].pop("prepared_at"), ["F031"])
run("retrieval", "R15", "空 JSON 冒充计划", core.check_v25,
    lambda d: d.update({"retrieval_plan": {}}), ["F031"])
run("retrieval", "R16", "成功检索未登记证据", core.check_v25,
    lambda d: d["retrieval_plan"]["searches"][0].pop("evidence_id"), ["F031"])
run("retrieval", "R17", "未检索任何官方来源", core.check_v25,
    lambda d: [s.update({"source": "无关站点"}) for s in d["retrieval_plan"]["searches"]], ["F031"])

# ---------------------------------------------------------------- 输出

suite_summary = {}
for r in records:
    s = suite_summary.setdefault(r["suite"], {"total": 0, "passed": 0, "failed": 0})
    s["total"] += 1
    s["passed" if r["ok"] else "failed"] += 1
failed = [r for r in records if not r["ok"]]
report = {
    "suite": "FLT v1.2.0 defect repair tests",
    "total": len(records),
    "passed": len(records) - len(failed),
    "failed": len(failed),
    "by_suite": suite_summary,
    "tests": records,
}
(TESTS / "v12-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed", "by_suite")},
                 ensure_ascii=False, indent=2))
for r in failed[:15]:
    print("FAIL", r.get("suite"), r.get("id"), r.get("description"), "got", r.get("codes"), "expected",
          r.get("expected"), r.get("error", ""))
sys.exit(0 if not failed else 1)
