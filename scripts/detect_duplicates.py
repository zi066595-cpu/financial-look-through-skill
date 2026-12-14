#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""重复敞口候选检测（v2.0，确认权归 AI）。

程序只产生“重复候选”，并附带期间、估值日、资产标识与持有路径。
是否构成重复计量必须由 AI 依据证据确认；脚本不得写入 CONFIRMED_DUPLICATE。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core

CANDIDATE = "CANDIDATE"
AI_CONFIRMED = "AI_CONFIRMED_DUPLICATE"
AI_EXCLUDED = "AI_EXCLUDED_DUPLICATE"
UNDETERMINED = "UNDETERMINED"
VALID_DECISIONS = {AI_CONFIRMED, AI_EXCLUDED, UNDETERMINED}


def _asset_map(dossier):
    return {a.get("asset_id"): a for a in dossier.get("assets") or [] if isinstance(a, dict)}


def _context(asset):
    return {
        "asset_name": asset.get("asset_name") or asset.get("name"),
        "report_period": asset.get("report_date") or asset.get("report_period"),
        "valuation_date": asset.get("valuation_date") or asset.get("valuation_basis_date"),
        "valuation_basis": asset.get("valuation_basis"),
        "currency": asset.get("currency"),
        "identifiers": {k: asset.get(k) for k in ("bond_code", "stock_code", "fund_code", "isin", "cusip")
                        if asset.get(k)},
        "holding_path": asset.get("holding_path") or asset.get("path_ids") or [],
        "evidence_ids": asset.get("evidence_ids") or [],
    }


def _decisions(dossier):
    """AI 写入的重复判定；键为 (parent, canonical_key)。"""
    out = {}
    for item in dossier.get("duplicate_decisions") or []:
        if not isinstance(item, dict):
            continue
        decision = item.get("decision")
        if decision not in VALID_DECISIONS:
            continue
        key = (item.get("parent") or "", item.get("canonical_key") or "")
        out[key] = item
    return out


def build_report(dossier):
    graph = core.Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    assets = _asset_map(dossier)
    decisions = _decisions(dossier)

    candidates = []
    for row in core.detect_duplicate_rows(dossier):
        key = (row.get("parent") or "", row.get("canonical_key") or "")
        decision = decisions.get(key)
        ids = row.get("asset_ids") or []
        ctx = [_context(assets.get(aid) or {}) for aid in ids]
        periods = {c.get("report_period") for c in ctx if c.get("report_period")}
        valuations = {c.get("valuation_date") for c in ctx if c.get("valuation_date")}
        cross_period = len(periods) > 1 or len(valuations) > 1
        candidates.append({
            "candidate_id": "DUP-%04d" % (len(candidates) + 1),
            "type": row.get("type") or "DUPLICATE_ROW",
            "parent": row.get("parent"),
            "asset_ids": ids,
            "canonical_key": row.get("canonical_key"),
            "context": ctx,
            "period_comparison": "CROSS_PERIOD" if cross_period else "SAME_PERIOD",
            "candidate_status": (decision or {}).get("decision") or CANDIDATE,
            "decided_by": "AI" if decision else None,
            "decision_basis": (decision or {}).get("basis"),
            "decision_evidence_ids": (decision or {}).get("evidence_ids") or [],
            "requires_ai_confirmation": not bool(decision),
            "counted_as_duplicate": bool(decision and decision.get("decision") == AI_CONFIRMED and not cross_period),
        })

    multi = []
    for item in core.multi_path_assets(graph, paths):
        multi.append({
            "canonical_key": item["canonical_key"],
            "asset_name": item["name"],
            "path_count": item["path_count"],
            "paths": item["paths"],
            "candidate_status": CANDIDATE,
            "requires_ai_confirmation": True,
        })

    leaf_sum = 0.0
    for path in paths:
        exposure, _shares = graph.path_exposure(path)
        if exposure is not None:
            leaf_sum += exposure
    all_node_sum = sum(n["amount_cny"] for n in graph.nodes.values()
                       if n["kind"] == "asset" and n["amount_cny"] is not None)

    summary = {
        "candidates": len(candidates),
        CANDIDATE: sum(1 for c in candidates if c["candidate_status"] == CANDIDATE),
        AI_CONFIRMED: sum(1 for c in candidates if c["candidate_status"] == AI_CONFIRMED),
        AI_EXCLUDED: sum(1 for c in candidates if c["candidate_status"] == AI_EXCLUDED),
        UNDETERMINED: sum(1 for c in candidates if c["candidate_status"] == UNDETERMINED),
        "cross_period_pairs": sum(1 for c in candidates if c["period_comparison"] == "CROSS_PERIOD"),
        "algorithmic_confirmations": 0,
    }

    return {
        "mode": "CANDIDATE_DETECTION",
        "decision_capability": "AI_ONLY",
        "dossier_id": dossier.get("dossier_id"),
        "duplicate_candidates": candidates,
        "duplicates": candidates,
        "multi_path_assets": multi,
        "summary": summary,
        "reconciliation": {
            "all_node_sum": round(all_node_sum, 2),
            "leaf_sum": round(leaf_sum, 2),
            "double_count_delta": round(all_node_sum - leaf_sum, 2),
            "note": "差额含载体重复，仅作对照；未经 AI 确认不得计入重复金额。",
        },
        "findings": core.check_v11(dossier)[0],
    }


def main():
    parser = argparse.ArgumentParser(description="FLT 重复敞口候选检测（确认权归 AI）")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--out")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    result = build_report(dossier)
    if args.out:
        core.dump_json(result, args.out)
    if not args.quiet:
        s = result["summary"]
        print("重复敞口候选检测：%s" % result["dossier_id"])
        print("  候选 %d；AI 确认 %d；AI 排除 %d；未决 %d；跨期对 %d" % (
            s["candidates"], s[AI_CONFIRMED], s[AI_EXCLUDED], s[UNDETERMINED], s["cross_period_pairs"]))
        print("  多路径资产：%d（仅候选，需 AI 确认）" % len(result["multi_path_assets"]))
        print("  全节点合计 %.2f / 叶子合计 %.2f / 差额 %.2f（差额含载体重复，仅作对照）" % (
            result["reconciliation"]["all_node_sum"], result["reconciliation"]["leaf_sum"],
            result["reconciliation"]["double_count_delta"]))
        for item in result["findings"]:
            print("  [%s][%s] %s" % (item["severity"], item["code"], item["message"]))
    return 1 if core.error_findings(result["findings"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
