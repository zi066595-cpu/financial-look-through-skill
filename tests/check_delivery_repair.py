#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""交付修正回归检查（v1.2.1-DELIVERY-REPAIR-01）。

覆盖本次六项修正的可机械验证部分：
  R02 归档状态：六态枚举、URL 非空、摘录不冒充原件
  R05 目录结构：四份档案统一、无同名嵌套、MANIFEST 路径可解析、内部相对路径有效
  R06 事实不变：与修正前档案逐项对比产品金额、资产、类别、风险、覆盖率
  R01 架构：SKILL.md 不含"必须先跑分类/路由脚本"的强制指令

用法：python tests/check_delivery_repair.py [--baseline <旧Investigations目录>] [--out <json>]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INV = ROOT / "Investigations"
PRODUCTS = [
    "REAL-ETF-511220-2026Q3",
    "REAL-BOND-217022-2026Q3",
    "REAL-BANKWEALTH-XINGYIN139-2026Q2",
    "REAL-BANKWEALTH-YJ3-2026Q3",
]
BASELINE_MAP = {
    "REAL-ETF-511220-2026Q3": "REAL-ETF-511220-2026Q3",
    "REAL-BOND-217022-2026Q3": "REAL-BONDFUND-217022-2026Q3",
    "REAL-BANKWEALTH-XINGYIN139-2026Q2": "REAL-BANKWEALTH-XY139-2026Q2",
    "REAL-BANKWEALTH-YJ3-2026Q3": "REAL-BANKWEALTH-YJ3-2026Q3/REAL-BANKWEALTH-YJ3-2026Q3",
}
STATUSES = {"ORIGINAL_ARCHIVED", "EXCERPT_ARCHIVED", "URL_ONLY", "ACCESS_FAILED",
            "NOT_AVAILABLE", "PENDING_RETRIEVAL"}
SUBDIRS = ["01_原始资料", "02_结构化持仓", "03_证据索引", "04_调查报告", "05_验证记录"]

records = []


def rec(check, target, ok, detail=""):
    records.append({"check": check, "target": target, "result": "PASS" if ok else "FAIL",
                    "detail": detail})
    return ok


def facts(dossier):
    products = [{
        "product_id": p.get("product_id"), "net_assets": p.get("net_assets"),
        "total_assets": p.get("total_assets"), "total_liabilities": p.get("total_liabilities"),
    } for p in dossier.get("products", [])]
    assets = sorted([(a.get("asset_id"), a.get("amount"), a.get("asset_class"),
                      a.get("look_through_status")) for a in dossier.get("assets", [])])
    cats = sorted([(c.get("category_id"), c.get("category_amount"), c.get("lookthrough_status"))
                   for c in dossier.get("category_assets", [])])
    risks = sorted([(r.get("risk_id"), r.get("exposure_amount"), r.get("confidence"),
                     r.get("confidence_status")) for r in dossier.get("risks", [])])
    cov = dossier.get("coverage") or {}
    cov_key = {k: cov.get(k) for k in ("denominator_basis", "penetrated_amount",
                                       "identified_unresolved_amount", "unpenetrable_amount",
                                       "undisclosed_amount", "unidentified_amount")}
    return {"products": products, "assets": assets, "cats": cats, "risks": risks, "coverage": cov_key}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--baseline", default=None, help="修正前 Investigations 根目录（可选）")
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    # R01：不得把脚本写成强制前置
    rec("R01", "SKILL.md 无强制分类脚本前置",
        "python scripts/classify_product.py --input dossier.json --out product_classification.json"
        not in skill)
    rec("R01", "SKILL.md 声明 AI 主导分类", "AI 做分类" in skill or "分类由 AI 完成" in skill)
    rec("R01", "SKILL.md 声明动态再识别", "重新识别" in skill and "rule_packs/" in skill)

    for name in PRODUCTS:
        inv = INV / name
        rec("R05", name + "/存在", inv.is_dir())
        if not inv.is_dir():
            continue
        rec("R05", name + "/无同名嵌套", not (inv / name).exists(),
            "产品目录下不应再出现同名目录")
        for sub in SUBDIRS + ["MANIFEST.json"]:
            rec("R05", "%s/%s" % (name, sub), (inv / sub).exists())
        manifest = json.loads((inv / "MANIFEST.json").read_text(encoding="utf-8"))
        bad = [f["path"] for f in manifest["files"] if not (inv / f["path"]).exists()]
        rec("R05", name + "/MANIFEST 路径可解析", not bad, str(bad[:3]))
        dossier = json.loads((inv / "01_原始资料/dossier.json").read_text(encoding="utf-8"))
        bad_ev = [e["evidence_id"] for e in dossier.get("evidence", [])
                  if not (inv / ((e.get("archive") or {}).get("file_path") or "")).exists()]
        rec("R05", name + "/dossier 证据路径可解析", not bad_ev, str(bad_ev[:3]))

        sm = json.loads((inv / "03_证据索引/source_manifest.json").read_text(encoding="utf-8"))
        sources = sm["sources"]
        rec("R02", name + "/archive_status 合法",
            all(s["archive_status"] in STATUSES for s in sources),
            str(sorted({s["archive_status"] for s in sources})))
        rec("R02", name + "/URL 非空", all(s.get("url") for s in sources),
            str([s["source_id"] for s in sources if not s.get("url")]))
        rec("R02", name + "/摘录不冒充原件",
            all((s.get("original_filename") is None and s.get("original_sha256") is None)
                if s["archive_status"] == "EXCERPT_ARCHIVED" else True for s in sources))
        rec("R02", name + "/summary 计数一致",
            sm["archive_summary"]["evidence_count"] == len(sources),
            json.dumps(sm["archive_summary"], ensure_ascii=False))
        idx = json.loads((inv / "03_证据索引/evidence_index.json").read_text(encoding="utf-8"))
        rec("R02", name + "/evidence_index 归档字段", all(
            "archive_status" in e and "sha256_scope" in e for e in idx["evidence"]))
        rec("R02", name + "/evidence_index 覆盖全部证据",
            idx["count"] == len(dossier.get("evidence", [])))

        if args.baseline:
            base_inv = Path(args.baseline) / BASELINE_MAP[name]
            base_dossier = json.loads(
                (base_inv / "01_原始资料/dossier.json").read_text(encoding="utf-8"))
            before, after = facts(base_dossier), facts(dossier)
            for key in ("products", "assets", "cats", "risks", "coverage"):
                rec("R06", "%s/%s 事实不变" % (name, key), before[key] == after[key],
                    "" if before[key] == after[key] else "差异见报告")

    failed = [r for r in records if r["result"] == "FAIL"]
    payload = {
        "suite": "FLT v1.2.1 delivery repair regression",
        "generated_at": "2026-12-12",
        "total_checks": len(records),
        "passed": len(records) - len(failed),
        "failed": len(failed),
        "checks": records,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(json.dumps({k: payload[k] for k in ("total_checks", "passed", "failed")},
                     ensure_ascii=False, indent=2))
    for r in failed:
        print("FAIL", r["check"], r["target"], r["detail"][:120])
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
