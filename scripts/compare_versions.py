#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""比较两个 FLT dossier 的结构、金额、状态、风险与覆盖率差异。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def load(path):
    p = Path(path)
    if p.is_dir():
        p = p / "01_原始资料" / "dossier.json"
    return json.loads(p.read_text(encoding="utf-8"))


def asset_map(d):
    return {a.get("asset_id"): a for a in d.get("assets", [])}


def risk_map(d):
    return {r.get("risk_id"): r for r in d.get("risks", [])}


def compare(old, new):
    diffs = []
    if old.get("subject_product_id") != new.get("subject_product_id"):
        diffs.append({"scope": "PRODUCT", "field": "subject_product_id",
                      "old": old.get("subject_product_id"), "new": new.get("subject_product_id"),
                      "reason": "调查对象不同，不可直接比较"})
        return {"status": "INCOMPARABLE", "differences": diffs}
    op = (old.get("products") or [{}])[0]
    np = (new.get("products") or [{}])[0]
    for field in ("product_name", "registration_code", "product_type", "manager_name", "issuer_name",
                  "report_date", "net_assets", "disclosure_scope"):
        if op.get(field) != np.get(field):
            diffs.append({"scope": "PRODUCT", "field": field, "old": op.get(field),
                          "new": np.get(field), "reason": "产品身份/报告期变化"})
    oa, na = asset_map(old), asset_map(new)
    for aid in sorted(set(oa) | set(na)):
        a, b = oa.get(aid), na.get(aid)
        if not a:
            diffs.append({"scope": "ASSET", "id": aid, "field": "added", "old": None,
                          "new": b.get("asset_name_raw"), "reason": "新增资产/拆分"})
        elif not b:
            diffs.append({"scope": "ASSET", "id": aid, "field": "removed", "old": a.get("asset_name_raw"),
                          "new": None, "reason": "资产移除/合并"})
        else:
            for field in ("amount", "amount_unit", "currency", "asset_class", "view_type",
                          "look_through_status", "share_status", "parent_ownership_share",
                          "underlying_asset_allocation", "bond_master_id"):
                if a.get(field) != b.get(field):
                    diffs.append({"scope": "ASSET", "id": aid, "field": field,
                                  "old": a.get(field), "new": b.get(field),
                                  "reason": "字段变化，需核对证据与规则版本"})
    orr, nrr = risk_map(old), risk_map(new)
    for rid in sorted(set(orr) | set(nrr)):
        a, b = orr.get(rid), nrr.get(rid)
        if not a or not b:
            diffs.append({"scope": "RISK", "id": rid, "field": "added/removed",
                          "old": a.get("exposure_amount") if a else None,
                          "new": b.get("exposure_amount") if b else None})
            continue
        for field in ("category", "exposure_amount", "exposure_ratio", "confidence"):
            if a.get(field) != b.get(field):
                diffs.append({"scope": "RISK", "id": rid, "field": field,
                              "old": a.get(field), "new": b.get(field),
                              "reason": "金额/分类/置信度变化"})
    oc, nc = old.get("coverage") or {}, new.get("coverage") or {}
    for field in ("total_accountable", "penetrated_amount", "identified_unresolved_amount",
                  "unpenetrable_amount", "undisclosed_amount", "unidentified_amount",
                  "identified_amount"):
        if oc.get(field) != nc.get(field):
            diffs.append({"scope": "COVERAGE", "field": field, "old": oc.get(field),
                          "new": nc.get(field), "reason": "分区或分母变化"})
    if old.get("schema_version") != new.get("schema_version"):
        diffs.append({"scope": "DOSSIER", "field": "schema_version", "old": old.get("schema_version"),
                      "new": new.get("schema_version"), "reason": "Schema 升级"})
    status = "SAME" if not diffs else "DIFFERENT"
    return {"status": status, "differences": diffs,
            "summary": {"old_schema": old.get("schema_version"), "new_schema": new.get("schema_version"),
                        "old_assets": len(oa), "new_assets": len(na),
                        "differences": len(diffs)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out")
    args = ap.parse_args()
    result = compare(load(args.old), load(args.new))
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
