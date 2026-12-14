#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""历史调查档案迁移（v1.1 → v1.2.1，v1.2.0 → v1.2.1）。

原则：
- 原档案只读，绝不覆盖；输出到新的目录，文件名与源文件不同；
- 只做确定性转换；可推导字段标记 AUTO_DERIVED；
- 无法确认的字段标记 PENDING_CONFIRMATION；
- 迁移无法代替重新调查的内容标记 NOT_MIGRATABLE（如检索计划、双平台执行记录）；
- 生成迁移日志、迁移差异报告与前后 SHA-256。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core

TARGET = "1.2.2"
TARGETS = ("1.2.1", "1.2.2")
SUPPORTED = {"1.1", "1.1.0", "1.2", "1.2.0"}
CST = timezone(timedelta(hours=8))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _unit_multiplier(unit):
    return {"YUAN": 1, "WAN_YUAN": 10000, "YI_YUAN": 100000000}.get(unit)


class Migration:
    def __init__(self, source_version, target_version=TARGET):
        self.source_version = source_version
        self.target_version = target_version
        self.actions = []
        self.pending = []
        self.not_migratable = []
        self.auto_migrated = []
        self.auto_derived = []

    def note(self, action, path, detail, category):
        row = {"action": action, "path": path, "detail": detail, "category": category}
        self.actions.append(row)
        if category == "AUTO_MIGRATED":
            self.auto_migrated.append(path)
        elif category == "AUTO_DERIVED":
            self.auto_derived.append(path)
        elif category == "PENDING_CONFIRMATION":
            self.pending.append({"path": path, "detail": detail})
        elif category == "NOT_MIGRATABLE":
            self.not_migratable.append({"path": path, "detail": detail})

    # ---------------------------------------------------------------- 缺口登记
    def add_gap(self, out, scope, target_id, description, reason_code="UNAVAILABLE"):
        """登记迁移缺口；只记录未决，不生成金融事实。"""
        gaps = out.setdefault("gaps", [])
        used = []
        for g in gaps:
            gid = str(g.get("gap_id") or "")
            if gid.startswith("GAP-") and gid[4:].isdigit():
                used.append(int(gid[4:]))
        gap = {
            "gap_id": "GAP-%04d" % ((max(used) + 1) if used else 1),
            "scope": scope,
            "target_id": target_id,
            "description": description,
            "reason_code": reason_code,
            "status": "OPEN",
        }
        gaps.append(gap)
        return gap

    # ---------------------------------------------------------------- 字段级
    def amount_detail(self, obj, amount_type, source_id, period, path, basis="MARKET_VALUE",
                      unit=None, currency=None, status=None):
        value = obj.get("amount") if obj.get("amount") is not None else obj.get("net_assets")
        if obj.get("category_amount") is not None:
            value = obj.get("category_amount")
        if obj.get("exposure_amount") is not None:
            value = obj.get("exposure_amount")
        if value is None:
            confidence = "UNQUANTIFIED_AMOUNT"
        else:
            confidence = status or "CONFIRMED_AMOUNT"
        detail = {
            "amount_value": value,
            "currency": currency or obj.get("currency") or "CNY",
            "amount_type": amount_type,
            "amount_unit": unit or obj.get("amount_unit") or "YUAN",
            "valuation_basis": basis,
            "valuation_date": obj.get("report_date") or period,
            "reporting_period": obj.get("report_date") or period,
            "source_id": source_id or "UNKNOWN",
            "evidence_id": source_id or "UNKNOWN",
            "confidence_status": confidence,
            "calculation_method": "MIGRATED_FROM_%s" % self.source_version.replace(".", "_"),
        }
        if value is None:
            detail["amount_value_unknown_reason"] = "历史档案未提供可折算金额，迁移不补齐"
        self.note("derive", path, "由历史字段生成 amount_detail", "AUTO_DERIVED")
        return detail

    def migrate(self, dossier):
        out = copy.deepcopy(dossier)
        period = out.get("as_of_date") or ((out.get("products") or [{}])[0].get("report_date"))
        out["schema_version"] = self.target_version
        out["skill_version"] = self.target_version
        self.note("set", "schema_version", "%s → %s" % (dossier.get("schema_version"), self.target_version),
                  "AUTO_MIGRATED")
        self.note("set", "skill_version", "%s → %s" % (dossier.get("skill_version"), self.target_version),
                  "AUTO_MIGRATED")

        product = (out.get("products") or [{}])[0]
        pid = product.get("product_id", "PRD-0000")

        # 产品：净资产/总资产明细
        if product.get("net_assets_detail") is None and product.get("net_assets") is not None:
            product["net_assets_detail"] = self.amount_detail(
                product, "PRODUCT_NET_ASSETS", (product.get("evidence_ids") or ["UNKNOWN"])[0],
                product.get("report_date") or period, "%s.net_assets_detail" % pid,
                basis="NAV", unit="YUAN", currency=product.get("currency", "CNY"))
        if product.get("total_assets_detail") is None and product.get("total_assets") is not None:
            product["total_assets_detail"] = self.amount_detail(
                product, "OTHER_DISCLOSED_AMOUNT", (product.get("evidence_ids") or ["UNKNOWN"])[0],
                product.get("report_date") or period, "%s.total_assets_detail" % pid,
                unit="YUAN", currency=product.get("currency", "CNY"))

        # 时效状态：由报告期末与基准日确定性推导
        if not product.get("freshness_status"):
            policy = core._load_freshness_policy()
            ptype = ((out.get("product_classification") or {}).get("product_type_l2")
                     or product.get("product_type"))
            thresholds = policy.get("product_types", {}).get(ptype, policy.get("default", {}))
            days = core.days_between(product.get("report_date"), out.get("as_of_date"))
            product["freshness_status"] = core._freshness_for_days(days, thresholds)
            product["freshness_days"] = days
            self.note("derive", "%s.freshness_status" % pid,
                      "按报告期末与 as_of_date 差 %s 天推导为 %s" % (days, product["freshness_status"]),
                      "AUTO_DERIVED")

        # 资产：金额明细、视图、份额语义
        for asset in out.get("assets", []):
            aid = asset.get("asset_id", "?")
            if asset.get("amount_detail") is None:
                amount_type = core._default_amount_type(asset, "asset")
                asset["amount_detail"] = self.amount_detail(
                    asset, amount_type, asset.get("source_evidence_id"),
                    asset.get("report_date") or period, "%s.amount_detail" % aid,
                    basis=core._default_valuation_basis(asset, "asset"))
            if not asset.get("view_type"):
                asset["view_type"] = "POST_LOOKTHROUGH"
                self.note("derive", "%s.view_type" % aid,
                          "历史档案无视图字段，按最终敞口视图迁移，需人工确认", "PENDING_CONFIRMATION")
            if asset.get("share_scope") is None:
                carrier_ids = {a.get("asset_id") for a in out.get("assets", [])
                               if a.get("node_type") in core.CARRIER_TYPES}
                parents = [r.get("from_node") for r in out.get("relationships", [])
                           if r.get("to_node") == aid and r.get("relation_type") in ("INVESTS_IN", "HOLDS")]
                nested = [p for p in parents if p in carrier_ids]
                asset["share_scope"] = "NESTED_CARRIER" if nested else "TOP_LEVEL_DIRECT"
                self.note("derive", "%s.share_scope" % aid,
                          "按持有关系推导份额语义（上级为载体的记 NESTED_CARRIER）", "AUTO_DERIVED")
            if asset.get("share_scope") == "NESTED_CARRIER" and not asset.get("share_status"):
                self.note("missing", "%s.share_status" % aid,
                          "嵌套载体未提供份额证据，迁移不推定份额比例", "PENDING_CONFIRMATION")

        # 风险：金额明细
        for risk in out.get("risks", []):
            rid = risk.get("risk_id", "?")
            if risk.get("amount_detail") is None:
                risk["amount_detail"] = self.amount_detail(
                    risk, "CALCULATED_EXPOSURE", (risk.get("evidence_ids") or ["UNKNOWN"])[0],
                    risk.get("as_of_date") or period, "%s.amount_detail" % rid,
                    basis="GROSS_EXPOSURE")
                if risk.get("exposure_amount") is None:
                    risk["unquantified_reason"] = "历史档案未提供金额，迁移不推算"

        # 容器
        for key, default in (("category_assets", []), ("bond_masters", []), ("gaps", []),
                             ("history", []), ("runs", []), ("capabilities", []),
                             ("limitations", []), ("deliverables", None),
                             ("entities", []), ("relationships", []), ("evidence", []),
                             ("risks", []), ("verifications", []), ("verification_summary", {})):
            if key not in out:
                if default is not None:
                    out[key] = default
                    self.note("add", key, "历史档案缺少该容器，初始化为空", "AUTO_MIGRATED")
                else:
                    self.note("skip", key, "历史档案无交付物清单，保持缺失", "PENDING_CONFIRMATION")

        out.setdefault("exposure_view", "POST_LOOKTHROUGH")
        self.note("set", "exposure_view", "统一为 POST_LOOKTHROUGH", "AUTO_DERIVED")

        # 产品分类与规则路由：迁移不得创造金融事实（v2.0 决策能力已移除）
        if out.get("product_classification"):
            self.note("preserve", "product_classification",
                      "历史档案已有分类，原样保留（来源：%s）"
                      % ("MIGRATION_DERIVED_LEGACY"
                         if (out.get("product_classification") or {}).get("migration_derived")
                         else "ORIGINAL"),
                      "PRESERVED")
        else:
            out.pop("product_classification", None)
            self.add_gap(out, scope="PRODUCT", target_id=pid,
                         description="历史档案缺少产品分类；迁移不推导，需 AI 依据原始资料重新识别产品法律形式与经济实质。",
                         reason_code="UNAVAILABLE")
            self.note("missing", "product_classification",
                      "历史档案无分类；保持未决，迁移不推导", "PENDING_CONFIRMATION")
        if out.get("routing_trace"):
            self.note("preserve", "routing_trace", "历史档案已有路由记录，原样保留", "PRESERVED")
        else:
            out.pop("routing_trace", None)
            self.note("missing", "routing_trace",
                      "历史档案无路由记录；迁移不生成，需 AI 选择规则包", "PENDING_CONFIRMATION")

        # 检索计划与双平台记录：迁移不能代替重新调查
        if not out.get("retrieval_plan"):
            out["retrieval_plan"] = {
                "plan_id": "MIGRATED-%s" % (out.get("dossier_id") or "DOSSIER"),
                "migration_status": "NOT_MIGRATABLE",
                "product_identity": product.get("product_name"),
                "expected_disclosures": [],
                "official_sources": [],
                "target_report_periods": [product.get("report_date")] if product.get("report_date") else [],
                "carriers_to_lookthrough": [],
                "expected_underlying_types": [],
                "searches": [],
                "failures": [],
                "incomplete_items": [],
                "unresolved_items": [],
                "prepared_at": None,
                "prepared_before_search": False,
                "note": "历史档案无检索计划；迁移不伪造检索记录，需重新调查后补齐",
            }
            self.note("missing", "retrieval_plan",
                      "历史版本无检索计划字段；不得伪造，需重新调查", "NOT_MIGRATABLE")
        if not out.get("cross_platform"):
            self.note("missing", "cross_platform",
                      "历史档案无双平台执行记录；不得用静态适配器替代", "NOT_MIGRATABLE")

        out["investigation_date"] = out.get("investigation_date") or out.get("as_of_date")
        out["data_effective_date"] = out.get("data_effective_date") or product.get("report_date")
        self.note("derive", "investigation_date/data_effective_date",
                  "以历史基准日与报告期末迁移", "AUTO_DERIVED")

        coverage = core.compute_coverage(out)
        out["coverage"] = coverage
        self.note("derive", "coverage", "按 v1.2.1 口径重算覆盖率（含杠杆与五分区）", "AUTO_DERIVED")

        out["x_migration"] = {
            "from_version": self.source_version,
            "to_version": self.target_version,
            "migration_version": "1.2.2",
            "migrated_at": None,
            "pending_confirmation": [p["path"] for p in self.pending],
            "not_migratable": [p["path"] for p in self.not_migratable],
            "auto_derived": sorted(set(self.auto_derived)),
            "auto_migrated": sorted(set(self.auto_migrated)),
        }
        return out


def find_dossier(path):
    p = Path(path)
    if p.is_file():
        return p
    for candidate in (p / "01_原始资料" / "dossier.json", p / "dossier.json"):
        if candidate.exists():
            return candidate
    raise FileNotFoundError("未找到 dossier.json：%s" % p)


def migrate_file(src, out_dir, from_version=None, to_version=TARGET, timestamp=None, force=False):
    src = find_dossier(src)
    original = json.loads(src.read_text(encoding="utf-8"))
    source_version = from_version or str(original.get("schema_version", "1.1.0"))
    if source_version not in SUPPORTED:
        raise ValueError("不支持的源版本：%s（支持 %s）" % (source_version, ", ".join(sorted(SUPPORTED))))
    if to_version not in TARGETS:
        raise ValueError("目标版本必须是 %s 之一" % " / ".join(TARGETS))

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    dossier_id = original.get("dossier_id") or "DOSSIER"
    target = out_dir / ("%s__migrated_to_%s.json" % (dossier_id, to_version))
    if target.exists() and not force:
        raise FileExistsError("目标档案已存在，拒绝覆盖：%s" % target)

    mig = Migration(source_version, to_version)
    migrated = mig.migrate(original)
    stamp = timestamp or datetime.now(CST).strftime("%Y-%m-%dT%H:%M:%S+08:00")
    migrated["x_migration"]["migrated_at"] = stamp

    target.write_text(json.dumps(migrated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    result = core.run_all_checks(migrated)
    summary = result["summary"]
    failed = [v["check_code"] for v in result["verifications"] if v["result"] == "FAIL"]
    log = {
        "migration_id": "MIG-%s-%s" % (dossier_id, to_version),
        "source_file": str(src),
        "source_schema_version": source_version,
        "target_schema_version": to_version,
        "migration_version": "1.2.2",
        "migrated_at": stamp,
        "source_sha256": sha256(src),
        "migrated_sha256": sha256(target),
        "target_file": str(target),
        "counts": {
            "actions": len(mig.actions),
            "auto_migrated": len(set(mig.auto_migrated)),
            "auto_derived": len(set(mig.auto_derived)),
            "pending_confirmation": len(mig.pending),
            "not_migratable": len(mig.not_migratable),
        },
        "actions": mig.actions,
        "pending_confirmation": mig.pending,
        "not_migratable": mig.not_migratable,
        "validation_after_migration": {
            "gate": summary.get("gate"),
            "total": summary.get("total"),
            "fail": summary.get("fail"),
            "partial": summary.get("partial"),
            "not_verifiable": summary.get("not_verifiable"),
            "failed_checks": failed,
            "structure_findings": [f.get("code") for f in result["structure_findings"]],
            "notes": "迁移不保证通过验证；未迁移的检索计划与双平台记录必须重新调查补齐。",
        },
    }
    (out_dir / "migration-log.json").write_text(json.dumps(log, ensure_ascii=False, indent=2) + "\n",
                                                encoding="utf-8")

    lines = ["# 迁移差异报告", "",
             "- 源档案：`%s`" % src,
             "- 目标档案：`%s`" % target,
             "- 源版本 → 目标版本：%s → %s" % (source_version, to_version),
             "- 源 SHA-256：`%s`" % log["source_sha256"],
             "- 目标 SHA-256：`%s`" % log["migrated_sha256"],
             "- 迁移时间：%s" % stamp, "",
             "## 迁移分类统计", "",
             "| 类别 | 数量 |", "|---|---|"]
    counts = {"auto_migrated": len(set(mig.auto_migrated)),
              "auto_derived": len(set(mig.auto_derived)),
              "pending_confirmation": len(mig.pending),
              "not_migratable": len(mig.not_migratable)}
    for key, label in (("auto_migrated", "自动迁移"), ("auto_derived", "自动推导"),
                       ("pending_confirmation", "待确认"), ("not_migratable", "无法迁移")):
        lines.append("| %s | %d |" % (label, counts[key]))
    lines += ["", "## 待确认清单", ""]
    lines += ["- `%s`：%s" % (p["path"], p["detail"]) for p in mig.pending] or ["- 无"]
    lines += ["", "## 无法迁移清单", ""]
    lines += ["- `%s`：%s" % (p["path"], p["detail"]) for p in mig.not_migratable] or ["- 无"]
    lines += ["", "## 迁移后验证", "",
              "- 门禁：%s" % summary.get("gate"),
              "- 检查项：%s，FAIL %s，PARTIAL %s" % (summary.get("total"), summary.get("fail"),
                                                   summary.get("partial")),
              "- FAIL 检查：%s" % (", ".join(log["validation_after_migration"]["failed_checks"]) or "无"),
              "",
              "> 迁移只保留原始事实并做确定性转换，不代替重新调查。"]
    (out_dir / "migration-diff.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "MIGRATION-SHA256.txt").write_text(
        "%s  %s\n%s  %s\n" % (log["source_sha256"], src, log["migrated_sha256"], target), encoding="utf-8")
    return log


def main():
    ap = argparse.ArgumentParser(description="FLT 历史档案迁移")
    ap.add_argument("--input", required=True, help="dossier.json 或档案目录")
    ap.add_argument("--out", required=True, help="输出目录（不得与源文件同目录覆盖）")
    ap.add_argument("--from", dest="from_version", default=None)
    ap.add_argument("--to", dest="to_version", default=TARGET)
    ap.add_argument("--timestamp", default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    try:
        log = migrate_file(args.input, args.out, args.from_version, args.to_version,
                           args.timestamp, args.force)
    except (OSError, ValueError, FileExistsError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    print(json.dumps({"migration_id": log["migration_id"],
                      "target_file": log["target_file"],
                      "source_sha256": log["source_sha256"],
                      "migrated_sha256": log["migrated_sha256"],
                      "counts": log["counts"],
                      "validation_gate": log["validation_after_migration"]["gate"]},
                     ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
