#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT B+1 兼容扩展校验器（v1.2.2 / B1-COMPAT-02）。

职责边界：
- 只校验 AI 已写入的 `x_extensions` 结构、枚举、证据引用和语义自洽性；
- 不生成金融事实、不判断产品类型、不选择规则包、不计算穿透结论；
- 旧档案没有 B+1 扩展时，默认按“历史兼容”处理（warning），只有 --require 才报错。

覆盖 SC-01 ~ SC-09：
  SC-01 OVERLAP_UNRESOLVED
  SC-02 UNALLOCATED_DISCLOSURE_RESIDUAL
  SC-03 MATCH / MISMATCH / UNCOMPARABLE
  SC-04 ~ SC-07 GENERATOR_ERROR / GENERATOR_OMISSION / VERIFIER_ERROR / VERIFIER_OMISSION
  SC-08 ASSET_SECURITIZATION / ABS / ABN 兼容分类
  SC-09 调查深度与范围落盘
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

EXT_VERSION = "B+1"
EVIDENCE_PATTERN = re.compile(r"^EV-[0-9]{4}$")
CURRENCY_PATTERN = re.compile(r"^[A-Z]{3}$")

INVESTIGATION_LEVELS = ["L1", "L2", "L3"]
TASK_TYPES = ["FACT_LOOKUP", "QUICK_SCAN", "FULL_LOOKTHROUGH", "DEEP_AUDIT", "DOSSIER_REVIEW"]
OVERLAP_STATUSES = ["CONFIRMED_OVERLAP", "SUSPECTED_OVERLAP", "OVERLAP_UNRESOLVED", "NO_OVERLAP"]
RESIDUAL_STATUSES = [
    "UNALLOCATED_DISCLOSURE_RESIDUAL",
    "AMOUNT_NOT_PRECISELY_IDENTIFIABLE",
    "RESIDUAL_UNDISCLOSED",
]
RESIDUAL_AMOUNT_STATUSES = ["UNALLOCATED", "UNQUANTIFIED", "NOT_ALLOCATED", "ESTIMATED"]
CONFIDENCE_STATUSES = ["CONFIRMED_AMOUNT", "ESTIMATED_AMOUNT", "UPPER_BOUND_AMOUNT", "UNQUANTIFIED_AMOUNT"]
FACT_TYPES = [
    "PRODUCT_IDENTITY", "LEGAL_FORM", "ECONOMIC_SUBSTANCE", "HOLDING_AMOUNT",
    "ISSUER", "DEBTOR", "GUARANTOR", "VALUATION", "DISCLOSURE_SCOPE",
    "ACCOUNTING_BASIS", "RISK_ATTRIBUTE", "PERIOD_CHANGE", "OTHER",
]
COMPARISON_RESULTS = ["MATCH", "MISMATCH", "UNCOMPARABLE"]
VERIFICATION_CODES = ["GENERATOR_ERROR", "GENERATOR_OMISSION", "VERIFIER_ERROR", "VERIFIER_OMISSION"]
ISOLATION_LEVELS = [
    "SAME_CONTEXT_SELF_CHECK",
    "FRESH_CONTEXT_RECHECK",
    "INDEPENDENT_MODEL_VERIFICATION",
    "INDEPENDENT_AGENT_VERIFICATION",
    "HUMAN_EXPERT_REVIEW",
]
ATTRIBUTION_STATUSES = ["CONFIRMED", "PROBABLE", "UNRESOLVED"]
RESOLUTION_STATUSES = ["OPEN", "RESOLVED", "PARTIAL"]
SECURITIZATION_L2 = ["ABS", "ABN", "OTHER_ASSET_SECURITIZATION"]


def _finding(code, message, target_id="", severity="ERROR", field=""):
    return {"code": code, "severity": severity, "target_id": target_id, "field": field, "message": message}


def _is_num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _nonempty_str(value):
    return isinstance(value, str) and bool(value.strip())


def _list(value):
    return value if isinstance(value, list) else []


def _evidence_ids(dossier):
    return {e.get("evidence_id") for e in dossier.get("evidence") or [] if isinstance(e, dict)}


def _check_evidence(ids, known, findings, target_id, field):
    if not isinstance(ids, list) or not ids:
        findings.append(_finding("B1_EVIDENCE_MISSING", "缺少 evidence_ids，无法追溯。", target_id, "ERROR", field))
        return
    for eid in ids:
        if not isinstance(eid, str) or not EVIDENCE_PATTERN.match(eid):
            findings.append(_finding("B1_EVIDENCE_FORMAT", "证据 ID 非法：%r" % (eid,), target_id, "ERROR", field))
        elif eid not in known:
            findings.append(_finding("B1_EVIDENCE_UNKNOWN", "证据 ID %s 不在 dossier.evidence 中。" % eid,
                                     target_id, "ERROR", field))


def _check_investigation(inv, dossier, findings, require):
    if inv is None:
        if require:
            findings.append(_finding("B1_INVESTIGATION_MISSING",
                                     "缺少 x_extensions.investigation；新档案必须落盘调查深度与范围。",
                                     dossier.get("dossier_id", "?"), "ERROR", "x_extensions.investigation"))
        else:
            findings.append(_finding("B1_INVESTIGATION_ABSENT",
                                     "历史档案无 investigation 扩展；不强制补齐，但不得声称已记录调查深度。",
                                     dossier.get("dossier_id", "?"), "WARNING", "x_extensions.investigation"))
        return
    if not isinstance(inv, dict):
        findings.append(_finding("B1_INVESTIGATION_TYPE", "investigation 必须是对象。",
                                 dossier.get("dossier_id", "?"), "ERROR", "x_extensions.investigation"))
        return
    required = ["task_type", "investigation_level", "level_basis", "requested_scope",
                "investigation_plan", "completed_scope", "unresolved_items", "unresolved_reasons"]
    for field in required:
        if field not in inv:
            findings.append(_finding("B1_INVESTIGATION_FIELD", "investigation 缺少字段 %s。" % field,
                                     dossier.get("dossier_id", "?"), "ERROR", "investigation.%s" % field))
    if inv.get("task_type") not in TASK_TYPES:
        findings.append(_finding("B1_TASK_TYPE", "task_type=%r 不在允许值内。" % inv.get("task_type"),
                                 dossier.get("dossier_id", "?"), "ERROR", "investigation.task_type"))
    if inv.get("investigation_level") not in INVESTIGATION_LEVELS:
        findings.append(_finding("B1_INVESTIGATION_LEVEL",
                                 "investigation_level=%r 不在 L1/L2/L3 内。" % inv.get("investigation_level"),
                                 dossier.get("dossier_id", "?"), "ERROR", "investigation.investigation_level"))
    for field in ("requested_scope", "investigation_plan", "completed_scope",
                  "unresolved_items", "unresolved_reasons"):
        if field in inv and not isinstance(inv.get(field), list):
            findings.append(_finding("B1_INVESTIGATION_LIST", "%s 必须是数组。" % field,
                                     dossier.get("dossier_id", "?"), "ERROR", "investigation.%s" % field))
    unresolved = _list(inv.get("unresolved_items"))
    reasons = _list(inv.get("unresolved_reasons"))
    if unresolved and not reasons:
        findings.append(_finding("B1_UNRESOLVED_WITHOUT_REASON",
                                 "存在 unresolved_items 但未给出 unresolved_reasons。",
                                 dossier.get("dossier_id", "?"), "ERROR", "investigation.unresolved_reasons"))
    if len(unresolved) and len(reasons) and len(unresolved) != len(reasons):
        findings.append(_finding("B1_UNRESOLVED_REASON_COUNT",
                                 "unresolved_items 与 unresolved_reasons 数量不一致（%d vs %d）。"
                                 % (len(unresolved), len(reasons)),
                                 dossier.get("dossier_id", "?"), "ERROR", "investigation.unresolved_reasons"))
    # 未完成事项必须同时登记 gap；允许 description 包含 item 文本，或 target_id 指向同一对象。
    gaps = dossier.get("gaps") or []
    gap_text = json.dumps(gaps, ensure_ascii=False)
    for item in unresolved:
        text = item if isinstance(item, str) else (item.get("item") if isinstance(item, dict) else str(item))
        if text and text not in gap_text:
            findings.append(_finding("B1_UNRESOLVED_NOT_IN_GAPS",
                                     "未完成事项未在 gaps[] 登记：%s" % text,
                                     dossier.get("dossier_id", "?"), "ERROR", "investigation.unresolved_items"))
    if inv.get("investigation_level") == "L3" and inv.get("task_type") not in ("DEEP_AUDIT", "DOSSIER_REVIEW"):
        findings.append(_finding("B1_LEVEL_TASK_MISMATCH",
                                 "L3 只能对应 DEEP_AUDIT 或 DOSSIER_REVIEW，不能把深度当作质量标签。",
                                 dossier.get("dossier_id", "?"), "WARNING", "investigation.task_type"))


def _check_overlap(register, known, findings, dossier_id):
    if register is None:
        return
    if not isinstance(register, list):
        findings.append(_finding("B1_OVERLAP_TYPE", "semantics.overlap_register 必须是数组。",
                                 dossier_id, "ERROR", "semantics.overlap_register"))
        return
    for item in register:
        if not isinstance(item, dict):
            findings.append(_finding("B1_OVERLAP_ITEM", "overlap_register 条目必须是对象。", dossier_id,
                                     "ERROR", "semantics.overlap_register"))
            continue
        rid = item.get("register_id") or "?"
        for field in ("register_id", "target_id", "overlap_status", "evidence_ids", "basis"):
            if field not in item:
                findings.append(_finding("B1_OVERLAP_FIELD", "重叠记录缺少 %s。" % field, rid,
                                         "ERROR", "overlap_register.%s" % field))
        if item.get("overlap_status") not in OVERLAP_STATUSES:
            findings.append(_finding("B1_OVERLAP_STATUS", "overlap_status=%r 非法。" % item.get("overlap_status"),
                                     rid, "ERROR", "overlap_status"))
        if item.get("overlap_status") == "OVERLAP_UNRESOLVED":
            if item.get("counted") is True or item.get("sum_applied") is True:
                findings.append(_finding("B1_OVERLAP_COUNTED", "OVERLAP_UNRESOLVED 不得计入合计。", rid,
                                         "ERROR", "counted"))
            if item.get("allocated_to"):
                findings.append(_finding("B1_OVERLAP_ALLOCATED", "OVERLAP_UNRESOLVED 不得分配给已知主体或资产。",
                                         rid, "ERROR", "allocated_to"))
        if item.get("overlap_status") in ("CONFIRMED_OVERLAP", "SUSPECTED_OVERLAP") and item.get("counted") is True \
                and not _nonempty_str(item.get("resolution_basis")):
            findings.append(_finding("B1_OVERLAP_RESOLUTION_BASIS",
                                     "重叠已计入合计但未给出 resolution_basis。", rid, "ERROR", "resolution_basis"))
        if item.get("amount_value") is not None and not _is_num(item.get("amount_value")):
            findings.append(_finding("B1_OVERLAP_AMOUNT", "amount_value 必须是数值或 null。", rid,
                                     "ERROR", "amount_value"))
        cur = item.get("currency")
        if cur is not None and not CURRENCY_PATTERN.match(str(cur)):
            findings.append(_finding("B1_OVERLAP_CURRENCY", "currency 非法：%r" % cur, rid,
                                     "ERROR", "currency"))
        _check_evidence(item.get("evidence_ids"), known, findings, rid, "overlap_register.evidence_ids")


def _check_residual(register, known, findings, dossier_id):
    if register is None:
        return
    if not isinstance(register, list):
        findings.append(_finding("B1_RESIDUAL_TYPE", "semantics.residual_register 必须是数组。",
                                 dossier_id, "ERROR", "semantics.residual_register"))
        return
    for item in register:
        if not isinstance(item, dict):
            findings.append(_finding("B1_RESIDUAL_ITEM", "residual_register 条目必须是对象。", dossier_id,
                                     "ERROR", "semantics.residual_register"))
            continue
        rid = item.get("register_id") or "?"
        for field in ("register_id", "target_id", "residual_status", "amount_value", "currency", "evidence_ids", "basis"):
            if field not in item:
                findings.append(_finding("B1_RESIDUAL_FIELD", "残差记录缺少 %s。" % field, rid,
                                         "ERROR", "residual_register.%s" % field))
        status = item.get("residual_status")
        if status not in RESIDUAL_STATUSES:
            findings.append(_finding("B1_RESIDUAL_STATUS", "residual_status=%r 非法。" % status, rid,
                                     "ERROR", "residual_status"))
        if status == "UNALLOCATED_DISCLOSURE_RESIDUAL":
            if item.get("allocated_to"):
                findings.append(_finding("B1_RESIDUAL_ALLOCATED",
                                         "UNALLOCATED_DISCLOSURE_RESIDUAL 不得分配给已知资产或主体。",
                                         rid, "ERROR", "allocated_to"))
            if item.get("amount_status") not in RESIDUAL_AMOUNT_STATUSES:
                findings.append(_finding("B1_RESIDUAL_AMOUNT_STATUS",
                                         "未分配残差必须声明 amount_status ∈ %s。" % RESIDUAL_AMOUNT_STATUSES,
                                         rid, "ERROR", "amount_status"))
            if item.get("confidence_status") == "CONFIRMED_AMOUNT":
                findings.append(_finding("B1_RESIDUAL_CONFIRMED",
                                         "未分配残差不得标记 CONFIRMED_AMOUNT。", rid,
                                         "ERROR", "confidence_status"))
        if status == "AMOUNT_NOT_PRECISELY_IDENTIFIABLE":
            if item.get("amount_value") is not None and item.get("confidence_status") == "CONFIRMED_AMOUNT":
                findings.append(_finding("B1_RESIDUAL_PRECISE",
                                         "不可精确识别残差不得同时给出精确金额与 CONFIRMED_AMOUNT。",
                                         rid, "ERROR", "amount_value/confidence_status"))
        if item.get("amount_value") is not None and not _is_num(item.get("amount_value")):
            findings.append(_finding("B1_RESIDUAL_AMOUNT", "amount_value 必须是数值或 null。", rid,
                                     "ERROR", "amount_value"))
        if not CURRENCY_PATTERN.match(str(item.get("currency"))):
            findings.append(_finding("B1_RESIDUAL_CURRENCY", "currency 非法：%r" % item.get("currency"), rid,
                                     "ERROR", "currency"))
        _check_evidence(item.get("evidence_ids"), known, findings, rid, "residual_register.evidence_ids")


def _check_side(side, known, findings, cid, label):
    if not isinstance(side, dict):
        findings.append(_finding("B1_COMPARISON_SIDE", "%s 必须是对象。" % label, cid, "ERROR", label))
        return
    for field in ("value", "source_id", "evidence_ids"):
        if field not in side:
            findings.append(_finding("B1_COMPARISON_SIDE_FIELD", "%s 缺少 %s。" % (label, field), cid,
                                     "ERROR", "%s.%s" % (label, field)))
    _check_evidence(side.get("evidence_ids"), known, findings, cid, "%s.evidence_ids" % label)
    if side.get("currency") is not None and not CURRENCY_PATTERN.match(str(side.get("currency"))):
        findings.append(_finding("B1_COMPARISON_CURRENCY", "%s.currency 非法。" % label, cid,
                                 "ERROR", "%s.currency" % label))


def _check_comparisons(items, known, findings, dossier_id):
    if items is None:
        return
    if not isinstance(items, list):
        findings.append(_finding("B1_COMPARISON_TYPE", "semantics.fact_comparison 必须是数组。",
                                 dossier_id, "ERROR", "semantics.fact_comparison"))
        return
    for item in items:
        if not isinstance(item, dict):
            findings.append(_finding("B1_COMPARISON_ITEM", "fact_comparison 条目必须是对象。", dossier_id,
                                     "ERROR", "semantics.fact_comparison"))
            continue
        cid = item.get("comparison_id") or "?"
        for field in ("comparison_id", "fact_type", "left", "right", "result", "criteria", "basis", "evidence_ids"):
            if field not in item:
                findings.append(_finding("B1_COMPARISON_FIELD", "事实比对缺少 %s。" % field, cid,
                                         "ERROR", "fact_comparison.%s" % field))
        if item.get("fact_type") not in FACT_TYPES:
            findings.append(_finding("B1_COMPARISON_FACT_TYPE", "fact_type=%r 非法。" % item.get("fact_type"),
                                     cid, "ERROR", "fact_type"))
        result = item.get("result")
        if result not in COMPARISON_RESULTS:
            findings.append(_finding("B1_COMPARISON_RESULT", "result=%r 非法。" % result, cid,
                                     "ERROR", "result"))
        criteria = item.get("criteria") if isinstance(item.get("criteria"), dict) else {}
        required_criteria = ["same_fact_type", "same_period", "same_currency", "same_unit",
                             "same_accounting_basis", "same_valuation_date"]
        for key in required_criteria:
            if key not in criteria:
                findings.append(_finding("B1_COMPARISON_CRITERIA", "criteria 缺少 %s。" % key, cid,
                                         "ERROR", "criteria.%s" % key))
        if result == "MATCH":
            if not all(criteria.get(k) is True for k in required_criteria):
                findings.append(_finding("B1_MATCH_CRITERIA",
                                         "MATCH 必须逐项满足口径一致；不得只因数字相同判 MATCH。",
                                         cid, "ERROR", "criteria"))
            if not _nonempty_str(item.get("tolerance_basis")) and item.get("tolerance") is None:
                findings.append(_finding("B1_MATCH_TOLERANCE", "MATCH 未声明容差或容差依据。", cid,
                                         "ERROR", "tolerance_basis"))
        if result == "MISMATCH" and not (_nonempty_str(item.get("mismatch_reason")) or item.get("difference") is not None):
            findings.append(_finding("B1_MISMATCH_REASON", "MISMATCH 必须给出差异值或差异原因。", cid,
                                     "ERROR", "mismatch_reason"))
        if result == "UNCOMPARABLE":
            if not _nonempty_str(item.get("uncomparable_reason")):
                findings.append(_finding("B1_UNCOMPARABLE_REASON", "UNCOMPARABLE 必须说明不可比原因。",
                                         cid, "ERROR", "uncomparable_reason"))
            if not any(criteria.get(k) is False for k in required_criteria):
                findings.append(_finding("B1_UNCOMPARABLE_CRITERIA",
                                         "UNCOMPARABLE 至少应有一项口径不一致，否则应判 MATCH/MISMATCH。",
                                         cid, "ERROR", "criteria"))
        _check_side(item.get("left"), known, findings, cid, "left")
        _check_side(item.get("right"), known, findings, cid, "right")
        _check_evidence(item.get("evidence_ids"), known, findings, cid, "fact_comparison.evidence_ids")


def _check_verification_context(ctx, findings, dossier_id):
    if ctx is None:
        return
    if not isinstance(ctx, dict):
        findings.append(_finding("B1_VERIFICATION_CONTEXT_TYPE", "verification_context 必须是对象。",
                                 dossier_id, "ERROR", "verification_context"))
        return
    for field in ("generator", "verifier", "same_model", "same_session", "independent_agent",
                  "original_evidence_read", "isolation_level", "expected_checks", "actual_checks",
                  "verifier_started_from_raw_evidence"):
        if field not in ctx:
            findings.append(_finding("B1_VERIFICATION_CONTEXT_FIELD", "verification_context 缺少 %s。" % field,
                                     dossier_id, "ERROR", "verification_context.%s" % field))
    for role in ("generator", "verifier"):
        obj = ctx.get(role)
        if not isinstance(obj, dict):
            findings.append(_finding("B1_VERIFICATION_ACTOR", "%s 必须是对象。" % role, dossier_id,
                                     "ERROR", "verification_context.%s" % role))
            continue
        for field in ("platform", "model", "run_id"):
            if not _nonempty_str(obj.get(field)):
                findings.append(_finding("B1_VERIFICATION_ACTOR_FIELD", "%s 缺少 %s。" % (role, field),
                                         dossier_id, "ERROR", "verification_context.%s.%s" % (role, field)))
    level = ctx.get("isolation_level")
    if level not in ISOLATION_LEVELS:
        findings.append(_finding("B1_ISOLATION_LEVEL", "isolation_level=%r 非法。" % level, dossier_id,
                                 "ERROR", "verification_context.isolation_level"))
    if ctx.get("same_session") is True and ctx.get("independent_agent") is True:
        findings.append(_finding("B1_SESSION_INDEPENDENCE_CONFLICT",
                                 "same_session=true 与 independent_agent=true 自相矛盾。",
                                 dossier_id, "ERROR", "verification_context"))
    if ctx.get("same_session") is True and level == "INDEPENDENT_AGENT_VERIFICATION":
        findings.append(_finding("B1_SESSION_LEVEL_CONFLICT",
                                 "同一会话不得标记为 INDEPENDENT_AGENT_VERIFICATION。",
                                 dossier_id, "ERROR", "verification_context.isolation_level"))
    if ctx.get("independent_agent") is True:
        if level != "INDEPENDENT_AGENT_VERIFICATION":
            findings.append(_finding("B1_INDEPENDENT_LEVEL", "独立 Agent 必须对应 INDEPENDENT_AGENT_VERIFICATION。",
                                     dossier_id, "ERROR", "verification_context.isolation_level"))
        if not _nonempty_str(ctx.get("isolation_evidence")):
            findings.append(_finding("B1_ISOLATION_EVIDENCE_MISSING",
                                     "声称独立 Agent 但未提供隔离证据（任务上下文/权限/输入隔离）。",
                                     dossier_id, "ERROR", "verification_context.isolation_evidence"))
    if ctx.get("original_evidence_read") is not True and ctx.get("verifier_started_from_raw_evidence") is True:
        findings.append(_finding("B1_ORIGINAL_EVIDENCE_CONFLICT",
                                 "verifier_started_from_raw_evidence=true 但 original_evidence_read 非 true。",
                                 dossier_id, "ERROR", "verification_context"))
    exp, act = ctx.get("expected_checks"), ctx.get("actual_checks")
    if not isinstance(exp, int) or not isinstance(act, int):
        findings.append(_finding("B1_CHECK_COUNT_TYPE", "expected_checks/actual_checks 必须是整数。",
                                 dossier_id, "ERROR", "verification_context"))
    elif act > exp:
        findings.append(_finding("B1_CHECK_COUNT_RANGE", "actual_checks 不得大于 expected_checks。",
                                 dossier_id, "ERROR", "verification_context.actual_checks"))


def _check_findings(items, known, findings, dossier_id):
    if items is None:
        return
    if not isinstance(items, list):
        findings.append(_finding("B1_FINDINGS_TYPE", "verification_findings 必须是数组。",
                                 dossier_id, "ERROR", "verification_findings"))
        return
    for item in items:
        if not isinstance(item, dict):
            findings.append(_finding("B1_FINDING_ITEM", "verification_findings 条目必须是对象。",
                                     dossier_id, "ERROR", "verification_findings"))
            continue
        fid = item.get("finding_id") or "?"
        required = ["finding_id", "code", "fact_type", "target_id", "stage", "evidence_ids",
                    "expected_checks", "actual_checks", "verifier_scope", "original_evidence_read",
                    "same_session", "same_model", "independent_agent", "isolation_level",
                    "attribution_status", "resolution", "basis"]
        for field in required:
            if field not in item:
                findings.append(_finding("B1_FINDING_FIELD", "验证发现缺少 %s。" % field, fid,
                                         "ERROR", "verification_findings.%s" % field))
        code = item.get("code")
        if code not in VERIFICATION_CODES:
            findings.append(_finding("B1_FINDING_CODE", "code=%r 非法。" % code, fid,
                                     "ERROR", "verification_findings.code"))
        if item.get("fact_type") not in FACT_TYPES:
            findings.append(_finding("B1_FINDING_FACT_TYPE", "fact_type=%r 非法。" % item.get("fact_type"),
                                     fid, "ERROR", "verification_findings.fact_type"))
        if item.get("attribution_status") not in ATTRIBUTION_STATUSES:
            findings.append(_finding("B1_FINDING_ATTRIBUTION", "attribution_status=%r 非法。"
                                     % item.get("attribution_status"), fid,
                                     "ERROR", "verification_findings.attribution_status"))
        if item.get("resolution") not in RESOLUTION_STATUSES:
            findings.append(_finding("B1_FINDING_RESOLUTION", "resolution=%r 非法。"
                                     % item.get("resolution"), fid,
                                     "ERROR", "verification_findings.resolution"))
        if str(code).startswith("GENERATOR_") and item.get("original_evidence_read") is not True:
            findings.append(_finding("B1_GENERATOR_FINDING_WITHOUT_RAW_READ",
                                     "生成器错误/遗漏必须由验证器重读原始证据后才能认定。",
                                     fid, "ERROR", "verification_findings.original_evidence_read"))
        if str(code).startswith("VERIFIER_") and not _nonempty_str(item.get("verifier_scope")):
            findings.append(_finding("B1_VERIFIER_SCOPE_MISSING",
                                     "验证器错误/遗漏必须记录验证器检查范围。",
                                     fid, "ERROR", "verification_findings.verifier_scope"))
        level = item.get("isolation_level")
        if level not in ISOLATION_LEVELS:
            findings.append(_finding("B1_FINDING_ISOLATION", "isolation_level=%r 非法。" % level, fid,
                                     "ERROR", "verification_findings.isolation_level"))
        if item.get("same_session") is True and item.get("independent_agent") is True:
            findings.append(_finding("B1_FINDING_SESSION_CONFLICT",
                                     "同一会话不得同时声明独立 Agent。", fid,
                                     "ERROR", "verification_findings"))
        if item.get("independent_agent") is True:
            if level != "INDEPENDENT_AGENT_VERIFICATION":
                findings.append(_finding("B1_FINDING_INDEPENDENT_LEVEL",
                                         "independent_agent=true 必须对应 INDEPENDENT_AGENT_VERIFICATION。",
                                         fid, "ERROR", "verification_findings.isolation_level"))
            if not _nonempty_str(item.get("isolation_evidence")):
                findings.append(_finding("B1_FINDING_ISOLATION_EVIDENCE",
                                         "声称独立 Agent 但未提供隔离证据。", fid,
                                         "ERROR", "verification_findings.isolation_evidence"))
        exp, act = item.get("expected_checks"), item.get("actual_checks")
        if not isinstance(exp, int) or not isinstance(act, int):
            findings.append(_finding("B1_FINDING_COUNT_TYPE", "expected_checks/actual_checks 必须是整数。",
                                     fid, "ERROR", "verification_findings"))
        elif act > exp:
            findings.append(_finding("B1_FINDING_COUNT_RANGE", "actual_checks 不得大于 expected_checks。",
                                     fid, "ERROR", "verification_findings.actual_checks"))
        _check_evidence(item.get("evidence_ids"), known, findings, fid, "verification_findings.evidence_ids")


def _check_taxonomy(tax, dossier, findings):
    if tax is None:
        return
    if not isinstance(tax, dict):
        findings.append(_finding("B1_TAXONOMY_TYPE", "semantics.taxonomy 必须是对象。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy"))
        return
    required = ["extension_id", "l1", "l2_values", "jurisdiction", "legal_form_basis",
                "economic_substance_basis", "rule_pack", "historical_compatibility"]
    for field in required:
        if field not in tax:
            findings.append(_finding("B1_TAXONOMY_FIELD", "分类扩展缺少 %s。" % field,
                                     dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.%s" % field))
    if tax.get("extension_id") != "ASSET_SECURITIZATION":
        findings.append(_finding("B1_TAXONOMY_ID", "extension_id 必须为 ASSET_SECURITIZATION。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.extension_id"))
    if tax.get("l1") != "ASSET_SECURITIZATION":
        findings.append(_finding("B1_TAXONOMY_L1", "资产证券化一级分类必须为 ASSET_SECURITIZATION。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.l1"))
    l2 = tax.get("l2_values")
    if not isinstance(l2, list) or not set(l2).issuperset({"ABS", "ABN"}):
        findings.append(_finding("B1_TAXONOMY_L2", "l2_values 必须同时包含 ABS 与 ABN。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.l2_values"))
    if tax.get("rule_pack") != "ABS_RULES":
        findings.append(_finding("B1_TAXONOMY_RULE_PACK", "资产证券化扩展必须指向 ABS_RULES。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.rule_pack"))
    if "STRUCTURED_PRODUCT" not in str(tax.get("historical_compatibility") or ""):
        findings.append(_finding("B1_TAXONOMY_COMPAT",
                                 "必须说明历史 STRUCTURED_PRODUCT 不被自动改写。",
                                 dossier.get("dossier_id", "?"), "ERROR", "semantics.taxonomy.historical_compatibility"))


def validate(dossier, require=False):
    findings = []
    ext = dossier.get("x_extensions") or {}
    known = _evidence_ids(dossier)
    dossier_id = dossier.get("dossier_id", "?")
    if not isinstance(ext, dict):
        return {"status": "FAIL", "findings": [_finding("B1_EXTENSION_TYPE", "x_extensions 必须是对象。",
                                                        dossier_id, "ERROR", "x_extensions")],
                "summary": {"errors": 1, "warnings": 0}}
    if not ext:
        findings.append(_finding("B1_EXTENSION_ABSENT",
                                 "档案没有 x_extensions；历史档案默认兼容，但不得据此声称 B+1 已完成。",
                                 dossier_id, "WARNING" if not require else "ERROR", "x_extensions"))
        return _result(findings, dossier_id, require)
    version = ext.get("extension_version")
    if version != EXT_VERSION:
        findings.append(_finding("B1_EXTENSION_VERSION",
                                 "extension_version=%r；应为 B+1。" % version, dossier_id,
                                 "ERROR" if require else "WARNING", "x_extensions.extension_version"))
    _check_investigation(ext.get("investigation"), dossier, findings, require)
    sem = ext.get("semantics") or {}
    if sem and not isinstance(sem, dict):
        findings.append(_finding("B1_SEMANTICS_TYPE", "semantics 必须是对象。", dossier_id,
                                 "ERROR", "x_extensions.semantics"))
        sem = {}
    _check_overlap(sem.get("overlap_register"), known, findings, dossier_id)
    _check_residual(sem.get("residual_register"), known, findings, dossier_id)
    _check_comparisons(sem.get("fact_comparison"), known, findings, dossier_id)
    _check_taxonomy(sem.get("taxonomy"), dossier, findings)
    _check_verification_context(ext.get("verification_context"), findings, dossier_id)
    _check_findings(ext.get("verification_findings"), known, findings, dossier_id)
    return _result(findings, dossier_id, require)


def _result(findings, dossier_id, require):
    errors = [f for f in findings if f["severity"] == "ERROR"]
    warnings = [f for f in findings if f["severity"] == "WARNING"]
    status = "FAIL" if errors else ("PASS" if not (require and not findings) else "PASS")
    return {
        "mode": "B1_EXTENSION_AUDIT",
        "extension_version": EXT_VERSION,
        "dossier_id": dossier_id,
        "status": status,
        "summary": {"errors": len(errors), "warnings": len(warnings), "findings": len(findings)},
        "findings": findings,
    }


def main():
    ap = argparse.ArgumentParser(description="FLT B+1 兼容扩展校验（只校验，不生成金融结论）")
    ap.add_argument("--dossier", required=True)
    ap.add_argument("--out")
    ap.add_argument("--require", action="store_true", help="新档案必须包含完整 B+1 扩展")
    ap.add_argument("--lenient", action="store_true")
    args = ap.parse_args()
    try:
        dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": "输入不可读：%s" % exc}, ensure_ascii=False, indent=2))
        return 2
    result = validate(dossier, require=args.require)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.lenient:
        return 0
    return 1 if result["summary"]["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
