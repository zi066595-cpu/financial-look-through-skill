#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""B+1 兼容扩展校验器测试（独立于既有 9 套 Python 测试）。"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import validate_b1_extensions as b1  # noqa: E402

RESULTS = []


def base():
    return {
        "dossier_id": "FLT-2026-9001",
        "schema_version": "1.2.2",
        "skill_version": "1.2.2",
        "evidence": [{"evidence_id": "EV-0001", "source_name": "测试来源"}],
        "gaps": [],
        "x_extensions": {
            "extension_version": "B+1",
            "investigation": {
                "task_type": "FULL_LOOKTHROUGH",
                "investigation_level": "L2",
                "level_basis": "用户要求完整穿透",
                "requested_scope": ["身份", "持仓", "嵌套载体"],
                "investigation_plan": ["锁身份", "读原始披露", "逐层穿透"],
                "completed_scope": ["身份", "持仓"],
                "unresolved_items": [],
                "unresolved_reasons": [],
            },
            "semantics": {
                "overlap_register": [{
                    "register_id": "OVL-0001",
                    "target_id": "CAT-0001",
                    "overlap_status": "OVERLAP_UNRESOLVED",
                    "counted": False,
                    "allocated_to": [],
                    "amount_value": 100.0,
                    "currency": "CNY",
                    "basis": "类别汇总与逐笔明细范围不明",
                    "evidence_ids": ["EV-0001"],
                }],
                "residual_register": [{
                    "register_id": "RES-0001",
                    "target_id": "COVERAGE",
                    "residual_status": "UNALLOCATED_DISCLOSURE_RESIDUAL",
                    "amount_value": 100.0,
                    "currency": "CNY",
                    "amount_status": "UNALLOCATED",
                    "confidence_status": "ESTIMATED_AMOUNT",
                    "allocated_to": [],
                    "basis": "差额无法精确分配",
                    "evidence_ids": ["EV-0001"],
                }],
                "fact_comparison": [{
                    "comparison_id": "CMP-0001",
                    "fact_type": "HOLDING_AMOUNT",
                    "left": {"value": 100.0, "source_id": "EV-0001", "evidence_ids": ["EV-0001"],
                             "currency": "CNY", "amount_unit": "YUAN", "accounting_basis": "MARKET_VALUE",
                             "valuation_date": "2026-09-30", "as_of_date": "2026-09-30",
                             "disclosure_scope": "TOP_N_DETAIL"},
                    "right": {"value": 100.0, "source_id": "EV-0001", "evidence_ids": ["EV-0001"],
                              "currency": "CNY", "amount_unit": "YUAN", "accounting_basis": "MARKET_VALUE",
                              "valuation_date": "2026-09-30", "as_of_date": "2026-09-30",
                              "disclosure_scope": "TOP_N_DETAIL"},
                    "result": "MATCH",
                    "criteria": {"same_fact_type": True, "same_period": True, "same_currency": True,
                                 "same_unit": True, "same_accounting_basis": True, "same_valuation_date": True},
                    "tolerance": 0.5,
                    "tolerance_basis": "金额四舍五入到 0.01 元",
                    "basis": "同口径同日期",
                    "evidence_ids": ["EV-0001"],
                }],
                "taxonomy": {
                    "extension_id": "ASSET_SECURITIZATION",
                    "l1": "ASSET_SECURITIZATION",
                    "l2_values": ["ABS", "ABN", "OTHER_ASSET_SECURITIZATION"],
                    "jurisdiction": "CN",
                    "legal_form_basis": "交易所资产支持专项计划 / 银行间 ABN",
                    "economic_substance_basis": "以基础资产现金流分层偿付",
                    "rule_pack": "ABS_RULES",
                    "historical_compatibility": "历史 STRUCTURED_PRODUCT 原值保留，不被自动改写",
                },
            },
            "verification_context": {
                "generator": {"platform": "test", "model": "gen-model", "run_id": "RUN-0001"},
                "verifier": {"platform": "test", "model": "gen-model", "run_id": "RUN-0001"},
                "same_model": True,
                "same_session": True,
                "independent_agent": False,
                "original_evidence_read": True,
                "isolation_level": "SAME_CONTEXT_SELF_CHECK",
                "expected_checks": 10,
                "actual_checks": 10,
                "verifier_started_from_raw_evidence": True,
            },
            "verification_findings": [{
                "finding_id": "VF-0001",
                "code": "GENERATOR_OMISSION",
                "fact_type": "HOLDING_AMOUNT",
                "target_id": "AST-0001",
                "stage": "VERIFICATION",
                "evidence_ids": ["EV-0001"],
                "expected_checks": 10,
                "actual_checks": 9,
                "verifier_scope": "逐笔持仓与原文对照",
                "original_evidence_read": True,
                "same_session": True,
                "same_model": True,
                "independent_agent": False,
                "isolation_level": "SAME_CONTEXT_SELF_CHECK",
                "attribution_status": "UNRESOLVED",
                "resolution": "OPEN",
                "basis": "原文出现第 11 项，生成器只列 10 项",
            }],
        },
    }


def case(name, mutator, expect_error, require=False):
    doc = base()
    mutator(doc)
    result = b1.validate(doc, require=require)
    errors = [f for f in result["findings"] if f["severity"] == "ERROR"]
    ok = (len(errors) > 0) == expect_error
    RESULTS.append({"name": name, "ok": ok, "errors": len(errors),
                    "expected_error": expect_error,
                    "codes": [f["code"] for f in errors]})
    return ok


def main():
    case("B1-01 完整扩展通过", lambda d: None, False)
    case("B1-02 历史档案无扩展兼容", lambda d: d.pop("x_extensions"), False)
    case("B1-03 require 下无扩展报错", lambda d: d.pop("x_extensions"), True, require=True)
    case("B1-04 调查深度缺字段", lambda d: d["x_extensions"]["investigation"].pop("completed_scope"), True)
    case("B1-05 未完成项无原因", lambda d: d["x_extensions"]["investigation"].update(
        {"unresolved_items": ["第二层未穿透"], "unresolved_reasons": []}), True)
    case("B1-06 重叠未决却计入", lambda d: d["x_extensions"]["semantics"]["overlap_register"][0].update(
        {"counted": True}), True)
    case("B1-07 残差被分配", lambda d: d["x_extensions"]["semantics"]["residual_register"][0].update(
        {"allocated_to": ["AST-0001"]}), True)
    case("B1-08 MATCH 但口径不一致", lambda d: d["x_extensions"]["semantics"]["fact_comparison"][0]["criteria"].update(
        {"same_currency": False}), True)
    case("B1-09 UNCOMPARABLE 无原因", lambda d: d["x_extensions"]["semantics"]["fact_comparison"][0].update(
        {"result": "UNCOMPARABLE", "uncomparable_reason": ""}), True)
    case("B1-10 生成器错误未读原文", lambda d: d["x_extensions"]["verification_findings"][0].update(
        {"original_evidence_read": False}), True)
    case("B1-11 假独立 Agent", lambda d: d["x_extensions"]["verification_findings"][0].update(
        {"independent_agent": True, "isolation_level": "INDEPENDENT_AGENT_VERIFICATION",
         "isolation_evidence": ""}), True)
    case("B1-12 同会话却标独立", lambda d: d["x_extensions"]["verification_context"].update(
        {"same_session": True, "independent_agent": True,
         "isolation_level": "INDEPENDENT_AGENT_VERIFICATION", "isolation_evidence": "无"}), True)
    case("B1-13 分类扩展缺 ABN", lambda d: d["x_extensions"]["semantics"]["taxonomy"].update(
        {"l2_values": ["ABS"]}), True)
    case("B1-14 证据 ID 不存在", lambda d: d["x_extensions"]["semantics"]["overlap_register"][0].update(
        {"evidence_ids": ["EV-9999"]}), True)
    passed = sum(1 for r in RESULTS if r["ok"])
    report = {
        "suite": "FLT B+1 extension compatibility tests",
        "status": "PASS" if passed == len(RESULTS) else "FAIL",
        "total": len(RESULTS),
        "passed": passed,
        "failed": len(RESULTS) - passed,
        "cases": RESULTS,
    }
    out = ROOT / "tests" / "b1-test-report.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("status", "total", "passed", "failed")},
                     ensure_ascii=False, indent=2))
    for r in RESULTS:
        print("%-38s %s errors=%d codes=%s" % (r["name"], "PASS" if r["ok"] else "FAIL",
                                               r["errors"], ",".join(r["codes"])))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
