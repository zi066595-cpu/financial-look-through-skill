#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""跨平台一致性 diff（v1.2.1 / E07）。

比较对象：产品身份、逐笔资产、类别级资产、发行人、债券代码、持仓金额、币种、
金额时点、资产关系、穿透层级与状态、证据来源、风险标签、未披露/无法穿透状态。

金额按逐资产比较，组合总额只作辅助；容差同时考虑披露精度、归一化精度、
币种折算与舍入误差，实质性差异必须单独标记。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

STATUS_ORDER = ["CONSISTENT", "MINOR_DIFFERENCE", "MATERIAL_DIFFERENCE",
                "STRUCTURAL_DIFFERENCE", "INSUFFICIENT_DATA"]

DEFAULT_TOLERANCE = {
    "abs": 1.0,            # 元：披露到元位的舍入
    "minor_rel": 0.001,    # 0.1%：归一化/折算舍入
    "material_rel": 0.005,  # 0.5%：实质性差异门槛
}


def load(path):
    p = Path(path)
    if p.is_dir():
        p = p / "01_原始资料" / "dossier.json"
    return json.loads(p.read_text(encoding="utf-8"))


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _amount(obj):
    if isinstance(obj.get("amount_detail"), dict) and obj["amount_detail"]:
        detail = obj["amount_detail"]
        value = _num(detail.get("amount_value"))
        if value is None:
            return None
        unit = detail.get("amount_unit") or "YUAN"
        multiplier = {"YUAN": 1, "WAN_YUAN": 10000, "YI_YUAN": 100000000}.get(unit)
        if multiplier is None:
            return None
        value *= multiplier
        currency = detail.get("currency") or obj.get("currency") or "CNY"
        if currency != "CNY":
            rate = _num(detail.get("fx_rate_to_cny"))
            if rate is None:
                return None
            value *= rate
        return round(value, 2)
    value = _num(obj.get("amount_normalized_cny"))
    if value is not None:
        return value
    raw = _num(obj.get("amount"))
    if raw is None:
        return None
    unit = obj.get("amount_unit") or "YUAN"
    multiplier = {"YUAN": 1, "WAN_YUAN": 10000, "YI_YUAN": 100000000}.get(unit)
    return round(raw * multiplier, 2) if multiplier else None


def _amount_date(obj):
    detail = obj.get("amount_detail") or {}
    return detail.get("valuation_date") or obj.get("asset_valuation_date") or obj.get("report_date")


def _identity(obj, fallback):
    code = obj.get("bond_code")
    if code:
        return "BOND:%s" % str(code).upper()
    for key in ("asset_name_standard", "asset_name_raw", "category_name"):
        if obj.get(key):
            return "%s:%s" % (obj.get("asset_class") or obj.get("category_type") or "", obj[key].strip())
    return fallback


def _asset_map(dossier):
    rows = {}
    for asset in dossier.get("assets", []):
        rows[asset.get("asset_id") or _identity(asset, "?")] = {
            "kind": "ASSET",
            "asset_id": asset.get("asset_id"),
            "identity": _identity(asset, asset.get("asset_id") or "?"),
            "asset_class": asset.get("asset_class"),
            "issuer_name": asset.get("issuer_name"),
            "bond_code": asset.get("bond_code"),
            "amount": _amount(asset),
            "currency": (asset.get("amount_detail") or {}).get("currency") or asset.get("currency"),
            "amount_date": _amount_date(asset),
            "lookthrough_status": asset.get("look_through_status"),
            "disclosure_scope": asset.get("disclosure_scope_detail") or asset.get("view_type"),
            "evidence": sorted(asset.get("evidence_ids") or []),
            "risk_tags": sorted(asset.get("risk_attributes") or asset.get("risk_tags") or []),
            "depth": None,
            "salary": None,
        }
    return rows


def _category_map(dossier):
    rows = {}
    for cat in dossier.get("category_assets", []):
        cid = cat.get("category_id") or "?"
        rows[cid] = {
            "kind": "CATEGORY",
            "asset_id": cid,
            "identity": cat.get("category_name") or cid,
            "category_type": cat.get("category_type"),
            "amount": _amount({"amount_detail": cat.get("amount_detail"),
                               "amount_normalized_cny": cat.get("category_amount"),
                               "currency": cat.get("currency", "CNY")}),
            "currency": cat.get("currency", "CNY"),
            "amount_date": (cat.get("amount_detail") or {}).get("valuation_date"),
            "lookthrough_status": cat.get("lookthrough_status"),
            "disclosure_scope": cat.get("disclosure_scope"),
            "evidence": sorted([cat.get("evidence_id")] if cat.get("evidence_id") else []),
            "risk_tags": sorted(cat.get("risk_tags") or []),
            "included": sorted(cat.get("included_asset_ids") or []),
        }
    return rows


def _depths(dossier):
    parents, children = {}, {}
    for rel in dossier.get("relationships", []):
        if rel.get("relation_type") in ("INVESTS_IN", "HOLDS", "CONTAINS_ASSET"):
            children.setdefault(rel.get("from_node"), []).append(rel.get("to_node"))
            parents.setdefault(rel.get("to_node"), []).append(rel.get("from_node"))
    root = dossier.get("subject_product_id")
    depths = {}

    def walk(node, depth, seen):
        depths[node] = depth
        for kid in children.get(node, []):
            if kid in seen:
                continue
            walk(kid, depth + 1, seen | {kid})

    if root:
        walk(root, 0, {root})
    return depths


def _context(dossier):
    product = (dossier.get("products") or [{}])[0]
    return {
        "product_name": product.get("product_name"),
        "registration_code": product.get("registration_code"),
        "product_type": product.get("product_type"),
        "report_date": product.get("report_date"),
        "currency": product.get("currency"),
        "amount_unit": (product.get("net_assets_detail") or {}).get("amount_unit"),
        "skill_version": dossier.get("skill_version"),
        "schema_version": dossier.get("schema_version"),
        "sources": sorted({e.get("source_name") for e in dossier.get("evidence", []) if e.get("source_name")}),
        "investigation_scope": dossier.get("investigation_scope")
        or (dossier.get("retrieval_plan") or {}).get("search_scope"),
    }


def facts(dossier):
    """结构化事实快照：用于 runs 记录（保留 v1.2.0 的聚合字段以兼容旧档案）。"""
    product = (dossier.get("products") or [{}])[0]
    assets = dossier.get("assets", [])
    depths = _depths(dossier)
    return {
        "product_identity": {"name": product.get("product_name"), "code": product.get("registration_code"),
                             "type": product.get("product_type"), "report_date": product.get("report_date")},
        "holdings_count": len(assets),
        "holdings_amount": round(sum((_amount(a) or 0.0) for a in assets), 2),
        "asset_types": sorted({a.get("asset_class") for a in assets}),
        "issuers": sorted({a.get("issuer_name") for a in assets if a.get("issuer_name")}),
        "relationships": sorted("%s|%s|%s" % (r.get("from_node"), r.get("relation_type"), r.get("to_node"))
                                for r in dossier.get("relationships", [])),
        "lookthrough_status": sorted({a.get("look_through_status") for a in assets}),
        "evidence_refs": sorted({e.get("evidence_id") for e in dossier.get("evidence", [])}),
        "risks": sorted("%s|%.2f|%s" % (r.get("category"),
                                        float(r.get("exposure_amount") or 0),
                                        r.get("confidence")) for r in dossier.get("risks", [])),
        "unresolved": sorted(g.get("gap_id") for g in dossier.get("gaps", [])),
        "assets": {aid: {"asset_class": row["asset_class"], "issuer": row["issuer_name"],
                         "bond_code": row["bond_code"], "amount": row["amount"],
                         "currency": row["currency"], "amount_date": row["amount_date"],
                         "lookthrough_status": row["lookthrough_status"],
                         "evidence": row["evidence"], "risk_tags": row["risk_tags"],
                         "depth": depths.get(aid)}
                   for aid, row in _asset_map(dossier).items()},
        "category_assets": {cid: {"category_type": row["category_type"], "amount": row["amount"],
                                  "lookthrough_status": row["lookthrough_status"],
                                  "risk_tags": row["risk_tags"]}
                            for cid, row in _category_map(dossier).items()},
    }


def _amount_status(delta, base, tolerance):
    if delta is None:
        return "INSUFFICIENT_DATA"
    limit = max(tolerance["abs"], abs(base) * tolerance["minor_rel"])
    if abs(delta) <= limit:
        return "CONSISTENT"
    if abs(delta) <= max(tolerance["abs"], abs(base) * tolerance["material_rel"]):
        return "MINOR_DIFFERENCE"
    return "MATERIAL_DIFFERENCE"


def compare(left, right, tolerance=None):
    tolerance = dict(DEFAULT_TOLERANCE, **(tolerance or {}))
    lc, rc = _context(left), _context(right)
    diff = []
    context_violations = []

    for field in ("report_date", "currency", "amount_unit", "skill_version"):
        a, b = lc.get(field), rc.get(field)
        if a and b and a != b:
            context_violations.append({"field": field, "left": a, "right": b,
                                       "reason": "控制条件不一致，不能直接比较"})
    for field in ("product_name", "registration_code", "product_type"):
        a, b = lc.get(field), rc.get(field)
        if a and b and a != b:
            diff.append({"scope": "PRODUCT", "object": "product", "field": field,
                         "left": a, "right": b, "status": "STRUCTURAL_DIFFERENCE"})

    left_assets, right_assets = _asset_map(left), _asset_map(right)
    left_cats, right_cats = _category_map(left), _category_map(right)
    left_depths, right_depths = _depths(left), _depths(right)

    for key in sorted(set(left_assets) | set(right_assets)):
        la, ra = left_assets.get(key), right_assets.get(key)
        if la is None or ra is None:
            present, missing = ("RIGHT", "LEFT") if la is None else ("LEFT", "RIGHT")
            diff.append({"scope": "ASSET", "object": key, "field": "existence",
                         "left": bool(la), "right": bool(ra),
                         "status": "STRUCTURAL_DIFFERENCE",
                         "detail": "资产仅存在于 %s" % present})
            continue
        if la["identity"] != ra["identity"]:
            diff.append({"scope": "ASSET", "object": key, "field": "identity",
                         "left": la["identity"], "right": ra["identity"],
                         "status": "STRUCTURAL_DIFFERENCE"})
        for field in ("asset_class", "issuer_name", "bond_code", "currency"):
            a, b = la.get(field), ra.get(field)
            if a != b:
                diff.append({"scope": "ASSET", "object": key, "field": field,
                             "left": a, "right": b, "status": "STRUCTURAL_DIFFERENCE"})
        for field in ("lookthrough_status", "disclosure_scope"):
            a, b = la.get(field), ra.get(field)
            if a != b:
                diff.append({"scope": "ASSET", "object": key, "field": field,
                             "left": a, "right": b, "status": "STRUCTURAL_DIFFERENCE"})
        a, b = la.get("amount"), ra.get("amount")
        if a is None or b is None:
            if a != b:
                diff.append({"scope": "ASSET", "object": key, "field": "amount",
                             "left": a, "right": b, "status": "INSUFFICIENT_DATA"})
        else:
            delta = b - a
            status = _amount_status(delta, a, tolerance)
            if status != "CONSISTENT":
                diff.append({"scope": "ASSET", "object": key, "field": "amount",
                             "left": a, "right": b, "delta": round(delta, 2),
                             "delta_ratio": round(delta / a, 6) if a else None,
                             "status": status})
        if la.get("amount_date") and ra.get("amount_date") and la["amount_date"] != ra["amount_date"]:
            diff.append({"scope": "ASSET", "object": key, "field": "amount_date",
                         "left": la["amount_date"], "right": ra["amount_date"],
                         "status": "STRUCTURAL_DIFFERENCE"})
        if la.get("evidence") != ra.get("evidence"):
            missing = set(la["evidence"]) - set(ra["evidence"])
            status = "MATERIAL_DIFFERENCE" if missing else "MINOR_DIFFERENCE"
            diff.append({"scope": "ASSET", "object": key, "field": "evidence_ids",
                         "left": la["evidence"], "right": ra["evidence"], "status": status})
        if la.get("risk_tags") != ra.get("risk_tags"):
            diff.append({"scope": "ASSET", "object": key, "field": "risk_tags",
                         "left": la["risk_tags"], "right": ra["risk_tags"],
                         "status": "MATERIAL_DIFFERENCE"})
        ld, rd = left_depths.get(key), right_depths.get(key)
        if ld is not None and rd is not None and ld != rd:
            diff.append({"scope": "ASSET", "object": key, "field": "lookthrough_depth",
                         "left": ld, "right": rd, "status": "STRUCTURAL_DIFFERENCE"})

    for key in sorted(set(left_cats) | set(right_cats)):
        lc_row, rc_row = left_cats.get(key), right_cats.get(key)
        if lc_row is None or rc_row is None:
            diff.append({"scope": "CATEGORY", "object": key, "field": "existence",
                         "left": bool(lc_row), "right": bool(rc_row),
                         "status": "STRUCTURAL_DIFFERENCE"})
            continue
        for field in ("identity", "category_type", "lookthrough_status", "disclosure_scope"):
            a, b = lc_row.get(field), rc_row.get(field)
            if a != b:
                diff.append({"scope": "CATEGORY", "object": key, "field": field,
                             "left": a, "right": b, "status": "STRUCTURAL_DIFFERENCE"})
        a, b = lc_row.get("amount"), rc_row.get("amount")
        if a is not None and b is not None:
            status = _amount_status(b - a, a, tolerance)
            if status != "CONSISTENT":
                diff.append({"scope": "CATEGORY", "object": key, "field": "amount",
                             "left": a, "right": b, "delta": round(b - a, 2), "status": status})
        elif a != b:
            diff.append({"scope": "CATEGORY", "object": key, "field": "amount",
                         "left": a, "right": b, "status": "INSUFFICIENT_DATA"})
        if lc_row.get("risk_tags") != rc_row.get("risk_tags"):
            diff.append({"scope": "CATEGORY", "object": key, "field": "risk_tags",
                         "left": lc_row["risk_tags"], "right": rc_row["risk_tags"],
                         "status": "MATERIAL_DIFFERENCE"})
        if lc_row.get("included") != rc_row.get("included"):
            diff.append({"scope": "CATEGORY", "object": key, "field": "included_asset_ids",
                         "left": lc_row["included"], "right": rc_row["included"],
                         "status": "STRUCTURAL_DIFFERENCE"})

    lrel = sorted("%s|%s|%s" % (r.get("from_node"), r.get("relation_type"), r.get("to_node"))
                  for r in left.get("relationships", []))
    rrel = sorted("%s|%s|%s" % (r.get("from_node"), r.get("relation_type"), r.get("to_node"))
                  for r in right.get("relationships", []))
    if lrel != rrel:
        diff.append({"scope": "GRAPH", "object": "relationships", "field": "relationships",
                     "left": lrel, "right": rrel, "status": "STRUCTURAL_DIFFERENCE"})

    lev = left.get("evidence") or []
    rev = right.get("evidence") or []
    if sorted(e.get("evidence_id") for e in lev) != sorted(e.get("evidence_id") for e in rev):
        missing = {e.get("evidence_id") for e in lev} - {e.get("evidence_id") for e in rev}
        diff.append({"scope": "EVIDENCE", "object": "evidence", "field": "evidence_refs",
                     "left": sorted(e.get("evidence_id") for e in lev),
                     "right": sorted(e.get("evidence_id") for e in rev),
                     "status": "MATERIAL_DIFFERENCE" if missing else "MINOR_DIFFERENCE"})

    lrisk = {r.get("risk_id"): r for r in left.get("risks", [])}
    rrisk = {r.get("risk_id"): r for r in right.get("risks", [])}
    for rid in sorted(set(lrisk) | set(rrisk)):
        a, b = lrisk.get(rid), rrisk.get(rid)
        if a is None or b is None:
            diff.append({"scope": "RISK", "object": rid, "field": "existence",
                         "left": bool(a), "right": bool(b), "status": "MATERIAL_DIFFERENCE"})
            continue
        for field in ("category", "confidence", "status", "exclusion_basis"):
            if a.get(field) != b.get(field):
                diff.append({"scope": "RISK", "object": rid, "field": field,
                             "left": a.get(field), "right": b.get(field),
                             "status": "MATERIAL_DIFFERENCE"})
        amt_a, amt_b = _num(a.get("exposure_amount")), _num(b.get("exposure_amount"))
        if amt_a is None and amt_b is None:
            pass
        elif amt_a is None or amt_b is None:
            diff.append({"scope": "RISK", "object": rid, "field": "exposure_amount",
                         "left": amt_a, "right": amt_b, "status": "INSUFFICIENT_DATA"})
        else:
            status = _amount_status(amt_b - amt_a, amt_a, tolerance)
            if status != "CONSISTENT":
                diff.append({"scope": "RISK", "object": rid, "field": "exposure_amount",
                             "left": amt_a, "right": amt_b, "delta": round(amt_b - amt_a, 2),
                             "status": status})
        if sorted(a.get("risk_attributes") or []) != sorted(b.get("risk_attributes") or []):
            diff.append({"scope": "RISK", "object": rid, "field": "risk_attributes",
                         "left": a.get("risk_attributes"), "right": b.get("risk_attributes"),
                         "status": "MATERIAL_DIFFERENCE"})
        if sorted(a.get("evidence_ids") or []) != sorted(b.get("evidence_ids") or []):
            missing = set(a.get("evidence_ids") or []) - set(b.get("evidence_ids") or [])
            diff.append({"scope": "RISK", "object": rid, "field": "evidence_ids",
                         "left": a.get("evidence_ids"), "right": b.get("evidence_ids"),
                         "status": "MATERIAL_DIFFERENCE" if missing else "MINOR_DIFFERENCE"})

    lgaps = sorted(str(g.get("gap_id")) for g in left.get("gaps", []))
    rgaps = sorted(str(g.get("gap_id")) for g in right.get("gaps", []))
    if lgaps != rgaps:
        diff.append({"scope": "GAP", "object": "gaps", "field": "unresolved_items",
                     "left": lgaps, "right": rgaps, "status": "MATERIAL_DIFFERENCE"})

    statuses = {row["status"] for row in diff}
    if context_violations:
        conclusion = "INSUFFICIENT_DATA"
    elif not diff:
        conclusion = "CONSISTENT"
    else:
        for status in reversed(STATUS_ORDER):
            if status in statuses:
                conclusion = status
                break
        else:
            conclusion = "CONSISTENT"

    by_status = {status: sum(1 for row in diff if row["status"] == status) for status in STATUS_ORDER}
    runs = []
    for label, dossier, ctx in (("LEFT", left, lc), ("RIGHT", right, rc)):
        runs.append({
            "platform": (dossier.get("producer") or {}).get("platform", label),
            "model": (dossier.get("producer") or {}).get("model", "unknown"),
            "run_id": dossier.get("dossier_id", label),
            "context": ctx,
            "facts": facts(dossier),
        })

    return {
        "comparison_id": "CP-%s-%s" % (left.get("dossier_id", "L"), right.get("dossier_id", "R")),
        "artifact_id": left.get("subject_product_id"),
        "control_conditions": {
            "same_product": lc.get("registration_code") == rc.get("registration_code"),
            "same_report_period": lc.get("report_date") == rc.get("report_date"),
            "same_currency": lc.get("currency") == rc.get("currency"),
            "same_amount_unit": lc.get("amount_unit") == rc.get("amount_unit"),
            "same_skill_version": lc.get("skill_version") == rc.get("skill_version"),
            "violations": context_violations,
        },
        "tolerance": tolerance,
        "runs": runs,
        "diff": diff,
        "by_status": by_status,
        "conclusion": conclusion,
        "allowed_text_differences": ["自然语言报告措辞", "段落顺序", "非关键说明文字"],
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--left", required=True)
    ap.add_argument("--right", required=True)
    ap.add_argument("--out")
    ap.add_argument("--strict", action="store_true", help="MINOR_DIFFERENCE 也视为退出码 1")
    args = ap.parse_args()
    result = compare(load(args.left), load(args.right))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if result["conclusion"] == "CONSISTENT":
        return 0
    if result["conclusion"] == "MINOR_DIFFERENCE" and not args.strict:
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
