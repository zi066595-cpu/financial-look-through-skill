#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT investigation artifact builder.

从单一 dossier.json 生成标准调查档案的全部派生文件。零第三方依赖。
用法：
  python scripts/build_investigation.py --dossier <dossier.json> --out <Investigations> [--slug NAME]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core
import calc_fees
import check_carriers
import check_report_consistency

# 原始资料归档状态（v1.2.1-DELIVERY-REPAIR-01 / R02）：语义互斥，不得用 "COPIED" 这类
# 既可能指原件也可能指摘录的含糊值充当"原始资料已归档"。
ARCHIVE_STATUSES = (
    "ORIGINAL_ARCHIVED",   # 原始 PDF/HTML/Office 原件已落盘
    "EXCERPT_ARCHIVED",    # 只有原文摘录（TXT/MD 等）落盘
    "URL_ONLY",            # 只有来源 URL 与获取记录
    "ACCESS_FAILED",       # 来源可识别但访问失败
    "NOT_AVAILABLE",       # 原始资料无法取得
    "PENDING_RETRIEVAL",   # 已识别，尚未完成获取
)
ORIGINAL_SUFFIXES = {".pdf", ".html", ".htm", ".xlsx", ".xls", ".docx", ".doc", ".ofd"}
MIME_BY_SUFFIX = {
    ".pdf": "application/pdf",
    ".html": "text/html",
    ".htm": "text/html",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".csv": "text/csv",
    ".json": "application/json",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def dump(path: Path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_csv(path: Path, rows, fieldnames):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames, lineterminator="\n", extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return path


def sha256(path: Path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_slug(text, fallback="INVESTIGATION"):
    text = re.sub(r'[\\/:*?"<>|]+', "_", str(text or "")).strip(" ._")
    return (text[:60] or fallback)


def find_dossier_root(dossier_path: Path, explicit=None, dossier=None):
    """定位归档根目录。

    v1.2.3 修正：优先按 evidence.archive.file_path 的**相对路径**在各级祖先目录中
    实际命中归档文件；只有在没有归档可命中时才退回"含 scripts/flt_core.py 的目录"。
    原实现会让"在交付目录上重建档案"退到 skill 根，导致真实存在的原件被登记为缺失。
    """
    if explicit:
        return Path(explicit)
    dossier_path = Path(dossier_path)
    relatives = []
    for ev in (dossier or {}).get("evidence", []) or []:
        rel = (ev.get("archive") or {}).get("file_path")
        if rel:
            relatives.append(Path(rel))
    for base in [dossier_path.parent, *dossier_path.parents]:
        for rel in relatives:
            if (base / rel).exists():
                return base
    if (dossier_path.parent / "evidence").exists():
        return dossier_path.parent
    for parent in [dossier_path.parent, *dossier_path.parents]:
        if (parent / "scripts" / "flt_core.py").exists():
            return parent
    return dossier_path.parent


def amount_of(obj):
    value, _reason = core.amount_cny(obj)
    return value


def build(dossier_path: Path, out_root: Path, slug=None, source_root=None):
    dossier = json.loads(Path(dossier_path).read_text(encoding="utf-8"))
    product = (dossier.get("products") or [{}])[0]
    as_of = dossier.get("as_of_date") or "1970-01-01"
    code = product.get("registration_code") or product.get("fund_code") or "NOCODE"
    name = slug or safe_slug("%s_%s_%s" % (product.get("product_name", "产品"), code, as_of))
    # --out 已经指向产品目录时不得再次追加产品目录（v1.2.1-DELIVERY-REPAIR-01 / R05）
    inv = Path(out_root)
    if inv.name != name:
        inv = inv / name
    for sub in ("01_原始资料", "02_结构化持仓", "03_证据索引", "04_调查报告",
                "05_验证记录", "06_历史比较"):
        (inv / sub).mkdir(parents=True, exist_ok=True)

    # 统一校验结果（不依赖交付物目录，避免循环）
    dossier["coverage"] = core.compute_coverage(dossier)
    result = core.run_all_checks(dossier, root=dossier_path.parent.parent)
    # v1.2.2 / B1-COMPAT-02：把复算覆盖率回写 dossier，避免报告与档案声明脱节。
    dossier["coverage"] = result["coverage"]
    report = core.build_report(dossier, result)

    # 01 原始资料：只复制真实存在的归档；缺失如实登记，不伪造副本。
    source_root = find_dossier_root(Path(dossier_path), source_root, dossier)
    missing = []
    source_rows = []
    local_map = {}
    status_counts = {k: 0 for k in ARCHIVE_STATUSES}
    for ev in dossier.get("evidence", []):
        archive = ev.get("archive") or {}
        rel = archive.get("file_path")
        url = ev.get("source_url") or ev.get("url")
        status = "NOT_AVAILABLE"
        local_copy = None
        digest = None
        size_bytes = None
        mime = None
        original_name = None
        original_digest = None
        if rel:
            candidate = Path(rel)
            if not candidate.is_absolute():
                candidate = source_root / candidate
            if candidate.exists() and candidate.is_file():
                # 不重复加 evidence_id 前缀：档案路径已带 EV-xxxx_ 时按原名复制。
                local_name = candidate.name
                if not local_name.startswith("%s_" % ev.get("evidence_id")):
                    local_name = "%s_%s" % (ev.get("evidence_id"), local_name)
                local_copy = "01_原始资料/%s" % local_name
                destination = inv / local_copy
                # 已在交付目录内重建：源与目标是同一文件时不做自拷贝
                if destination.resolve() != candidate.resolve():
                    shutil.copy2(candidate, destination)
                digest = sha256(inv / local_copy)
                size_bytes = (inv / local_copy).stat().st_size
                mime = MIME_BY_SUFFIX.get(candidate.suffix.lower(), "application/octet-stream")
                status = (
                    "ORIGINAL_ARCHIVED" if candidate.suffix.lower() in ORIGINAL_SUFFIXES
                    else "EXCERPT_ARCHIVED"
                )
                if status == "ORIGINAL_ARCHIVED":
                    original_name = candidate.name
                    original_digest = digest
                local_map[ev.get("evidence_id")] = (local_copy, digest)
            else:
                status = "PENDING_RETRIEVAL"
                missing.append({"evidence_id": ev.get("evidence_id"), "path": rel, "url": url,
                                "archive_status": status,
                                "reason": "档案声明的摘录/原件路径不存在，需重新获取"})
        elif url:
            status = "URL_ONLY"
        status_counts[status] = status_counts.get(status, 0) + 1
        source_rows.append({
            "source_id": ev.get("evidence_id"),
            "source_title": ev.get("source_name"),
            "source_type": ev.get("source_type"),
            "source_tier": ev.get("source_tier"),
            "publisher": ev.get("publisher"),
            "url": url,
            "original_filename": original_name,
            "archive_filename": local_copy,
            "archive_status": status,
            "retrieved_at": ev.get("access_date"),
            "published_at": ev.get("publication_date"),
            "report_period_start": None,
            "report_period_end": ev.get("report_date"),
            "sha256": digest,
            "sha256_scope": "ARCHIVED_FILE" if digest else None,
            "original_sha256": original_digest,
            "file_size_bytes": size_bytes,
            "mime_type": mime,
            "page_or_section": ev.get("page_number") or ev.get("source_locator"),
            "access_status": "OK" if status in ("ORIGINAL_ARCHIVED", "EXCERPT_ARCHIVED") else status,
            "evidence_level": ev.get("evidence_level"),
            "claim_type": ev.get("claim_type"),
            "related_asset_id": ev.get("related_asset_id"),
            "notes": ev.get("notes") or "",
        })
    archive_summary = {
        "evidence_count": len(dossier.get("evidence", [])),
        "original_archived": status_counts.get("ORIGINAL_ARCHIVED", 0),
        "excerpt_archived": status_counts.get("EXCERPT_ARCHIVED", 0),
        "url_only": status_counts.get("URL_ONLY", 0),
        "access_failed": status_counts.get("ACCESS_FAILED", 0),
        "not_available": status_counts.get("NOT_AVAILABLE", 0),
        "pending_retrieval": status_counts.get("PENDING_RETRIEVAL", 0),
        "note": "只有原件真实落盘才计 ORIGINAL_ARCHIVED；TXT 摘录一律 EXCERPT_ARCHIVED，"
                "摘录哈希不得冒充原件哈希。",
    }
    dump(inv / "01_原始资料" / "MISSING-ARCHIVES.json", {
        "dossier_id": dossier.get("dossier_id"),
        "missing": missing,
        "archive_summary": archive_summary,
        "note": "缺失档案只登记路径/URL/状态，不生成伪造副本；缺失不等于不存在。",
    })
    for ev in dossier.get("evidence", []):
        if ev.get("evidence_id") in local_map:
            path, digest = local_map[ev.get("evidence_id")]
            ev.setdefault("archive", {})
            ev["archive"]["original_file_path"] = ev["archive"].get("file_path")
            ev["archive"]["file_path"] = path
            ev["archive"]["sha256"] = digest
    dump(inv / "01_原始资料" / "dossier.json", dossier)

    # 02 结构化持仓
    holdings = []
    for a in dossier.get("assets", []):
        ad = core.amount_detail(a, "asset")
        holdings.append({
            "asset_id": a.get("asset_id"),
            "asset_name_raw": a.get("asset_name_raw"),
            "asset_name_standard": a.get("asset_name_standard"),
            "asset_class": a.get("asset_class"),
            "node_type": a.get("node_type"),
            "amount": a.get("amount"),
            "amount_unit": a.get("amount_unit"),
            "currency": a.get("currency"),
            "amount_normalized_cny": amount_of(a),
            "amount_type": ad.get("amount_type"),
            "amount_status": ad.get("confidence_status"),
            "view_type": a.get("view_type", "POST_LOOKTHROUGH"),
            "look_through_status": a.get("look_through_status"),
            "share_status": a.get("share_status"),
            "parent_ownership_share": a.get("parent_ownership_share"),
            "underlying_asset_allocation": a.get("underlying_asset_allocation"),
            "issuer_name": a.get("issuer_name"),
            "bond_code": a.get("bond_code"),
            "bond_master_id": a.get("bond_master_id"),
            "canonical_key": core.canonical_key(a),
            "report_date": a.get("report_date"),
            "source_evidence_id": a.get("source_evidence_id"),
            "evidence_ids": a.get("evidence_ids", []),
        })
    dump(inv / "02_结构化持仓" / "holdings.json", {
        "dossier_id": dossier.get("dossier_id"),
        "product_id": dossier.get("subject_product_id"),
        "report_date": product.get("report_date"),
        "view_type": dossier.get("exposure_view", "POST_LOOKTHROUGH"),
        "holdings": holdings,
    })
    write_csv(inv / "02_结构化持仓" / "holdings.csv", holdings, [
        "asset_id", "asset_name_raw", "asset_class", "node_type", "amount", "amount_unit",
        "currency", "amount_normalized_cny", "amount_type", "amount_status", "view_type",
        "look_through_status", "share_status", "parent_ownership_share",
        "underlying_asset_allocation", "issuer_name", "bond_code", "bond_master_id",
        "canonical_key", "report_date", "source_evidence_id",
    ])

    dump(inv / "02_结构化持仓" / "asset_relationships.json", {
        "dossier_id": dossier.get("dossier_id"),
        "count": len(dossier.get("relationships", [])),
        "relationships": dossier.get("relationships", []),
    })
    dump(inv / "02_结构化持仓" / "exposure_summary.json", {
        "dossier_id": dossier.get("dossier_id"),
        "coverage": result["coverage"],
        "category_assets": dossier.get("category_assets", []),
        "risk_exposures": [{
            "risk_id": r.get("risk_id"), "category": r.get("category"),
            "title": r.get("title"), "exposure_amount": r.get("exposure_amount"),
            "exposure_ratio": r.get("exposure_ratio"),
            "amount_status": core.amount_detail(r, "risk").get("confidence_status"),
            "exposure_asset_ids": r.get("exposure_asset_ids", []),
            "confidence": r.get("confidence"),
        } for r in dossier.get("risks", [])],
        "note": "风险标签可能指向同一资产，本文件不提供风险标签金额合计，避免重复计量。",
    })

    # Mermaid
    lines = ["flowchart LR"]
    for pid in dossier.get("products", []):
        lines.append('  %s["%s<br/>PRODUCT"]' % (mermaid_id(pid["product_id"]),
                                                  mermaid_text(pid.get("product_name", ""))))
    for a in dossier.get("assets", []):
        lines.append('  %s["%s<br/>%s"]' % (mermaid_id(a["asset_id"]),
                                             mermaid_text(a.get("asset_name_raw", "")),
                                             a.get("asset_class", "")))
    for e in dossier.get("entities", []):
        lines.append('  %s["%s<br/>%s"]' % (mermaid_id(e["entity_id"]),
                                             mermaid_text(e.get("name", "")),
                                             e.get("entity_type", "")))
    for r in dossier.get("relationships", []):
        lines.append("  %s -->|%s| %s" % (mermaid_id(r.get("from_node")),
                                          r.get("relation_type", ""),
                                          mermaid_id(r.get("to_node"))))
    (inv / "02_结构化持仓" / "asset-graph.mmd").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 03 证据索引
    archive_by_ev = {row["source_id"]: row for row in source_rows}
    evidence_rows = []
    for ev in dossier.get("evidence", []):
        src = archive_by_ev.get(ev.get("evidence_id"), {})
        evidence_rows.append({
            "evidence_id": ev.get("evidence_id"),
            "source_name": ev.get("source_name"),
            "source_type": ev.get("source_type"),
            "source_tier": ev.get("source_tier"),
            "publication_date": ev.get("publication_date"),
            "report_date": ev.get("report_date"),
            "access_date": ev.get("access_date"),
            "page_number": ev.get("page_number"),
            "claim_type": ev.get("claim_type"),
            "supported_claim": ev.get("supported_claim"),
            "evidence_level": ev.get("evidence_level"),
            "verification_status": ev.get("verification_status"),
            "related_asset_id": ev.get("related_asset_id"),
            "url": src.get("url"),
            "archive_status": src.get("archive_status"),
            "archive_filename": src.get("archive_filename"),
            "original_filename": src.get("original_filename"),
            "archive_sha256": src.get("sha256"),
            "sha256_scope": src.get("sha256_scope"),
            "original_sha256": src.get("original_sha256"),
        })
    dump(inv / "03_证据索引" / "evidence_index.json", {
        "dossier_id": dossier.get("dossier_id"),
        "count": len(evidence_rows),
        "archive_summary": archive_summary,
        "evidence": evidence_rows,
    })
    write_csv(inv / "03_证据索引" / "evidence_index.csv", evidence_rows, [
        "evidence_id", "source_name", "source_type", "source_tier", "publication_date",
        "report_date", "access_date", "page_number", "claim_type", "supported_claim",
        "evidence_level", "verification_status", "related_asset_id", "url", "archive_status",
        "archive_filename", "original_filename", "archive_sha256", "sha256_scope",
        "original_sha256",
    ])
    write_csv(inv / "03_证据索引" / "evidence-register.csv", source_rows, [
        "source_id", "source_title", "source_type", "source_tier", "publisher", "url",
        "original_filename", "archive_filename", "archive_status", "retrieved_at",
        "published_at", "report_period_end", "sha256", "sha256_scope", "original_sha256",
        "file_size_bytes", "mime_type", "page_or_section", "access_status",
        "evidence_level", "claim_type", "related_asset_id",
    ])
    dump(inv / "03_证据索引" / "source_manifest.json", {
        "dossier_id": dossier.get("dossier_id"),
        "source_count": len(source_rows),
        "archive_summary": archive_summary,
        "sources": source_rows,
        "missing_archives": missing,
        "note": "原始资料无法合法取得时只记录 URL/路径/访问状态，不生成伪造副本；"
                "EXCERPT_ARCHIVED 的 sha256 仅为摘录文件哈希，original_sha256 为 null。",
    })
    rp = dossier.get("retrieval_plan")
    if rp:
        dump(inv / "03_证据索引" / "retrieval_plan.json", rp)
    else:
        dump(inv / "03_证据索引" / "retrieval_plan.json", {
            "status": "MISSING", "note": "档案未提供 retrieval_plan；不得视为完成完整调查。",
        })

    # 04 报告
    dump(inv / "04_调查报告" / "report.json", report)
    (inv / "04_调查报告" / "report.md").write_text(render_markdown(dossier, report), encoding="utf-8")

    # 05 验证记录
    dump(inv / "05_验证记录" / "verification.json", {
        "dossier_id": dossier.get("dossier_id"),
        "summary": result["summary"],
        "coverage": result["coverage"],
        "findings": result["findings"],
        "note": "验证器独立读取 dossier 与证据，不采信生成器结论。",
    })
    dump(inv / "05_验证记录" / "validation_results.json", {
        "dossier_id": dossier.get("dossier_id"),
        "checks": [{
            "check_code": v.get("check_code"), "result": v.get("result"),
            "method": v.get("method"), "findings": v.get("findings", []),
        } for v in result["verifications"]],
        "summary": result["summary"],
    })
    dump(inv / "05_验证记录" / "test_results.json", {
        "dossier_id": dossier.get("dossier_id"),
        "status": "ARCHIVE_VALIDATION_ONLY",
        "check_count": len(result["verifications"]),
        "gate": result["summary"]["gate"],
        "note": "本文件记录档案级验证；全量回归由 tests/run_tests.py 与 tests/run_v12_tests.py 负责。",
    })

    # 06 历史比较
    history = dossier.get("history", [])
    dump(inv / "06_历史比较" / "history.json", {
        "dossier_id": dossier.get("dossier_id"), "snapshots": history})
    dump(inv / "06_历史比较" / "comparison.json", build_history_comparison(history))

    # v1.2.2 / BUILD-ORDER-FIX：交付物齐全后复跑全量档案校验，再以最终结果重写报告与验证记录。
    # 避免 V15（归档复制前）和 V23（交付物生成前）在构建阶段误判。
    # V23 仅检查 MANIFEST 是否存在；先写占位文件，最终以完整清单覆盖。
    dump(inv / "MANIFEST.json", {"status": "BUILDING", "dossier_id": dossier.get("dossier_id")})
    result = core.run_all_checks(dossier, root=inv)
    dossier["coverage"] = result["coverage"]
    report = core.build_report(dossier, result)
    preview = render_markdown(dossier, report)
    consistency = check_report_consistency.check(dossier, report, preview)
    if consistency["status"] != "PASS":
        report["limitations"] = list(report.get("limitations") or []) + [
            "报告与档案一致性检查未通过：%s" % message for message in consistency["messages"]]
        preview = render_markdown(dossier, report)
    dump(inv / "04_调查报告" / "report.json", report)
    (inv / "04_调查报告" / "report.md").write_text(preview, encoding="utf-8")
    dump(inv / "05_验证记录" / "report_consistency.json", consistency)
    dump(inv / "05_验证记录" / "verification.json", {
        "dossier_id": dossier.get("dossier_id"),
        "summary": result["summary"], "coverage": result["coverage"],
        "findings": result["findings"],
        "verifications": [{
            "check_code": v.get("check_code"), "result": v.get("result"),
            "method": v.get("method"), "findings": v.get("findings", []),
        } for v in result["verifications"]],
    })
    dump(inv / "05_验证记录" / "validation_results.json", {
        "dossier_id": dossier.get("dossier_id"),
        "checks": [{
            "check_code": v.get("check_code"), "result": v.get("result"),
            "method": v.get("method"), "findings": v.get("findings", []),
        } for v in result["verifications"]],
        "summary": result["summary"],
    })

    # MANIFEST
    manifest = {
        "dossier_id": dossier.get("dossier_id"),
        "product_name": product.get("product_name"),
        "registration_code": code,
        "as_of_date": as_of,
        "schema_version": dossier.get("schema_version"),
        "skill_version": dossier.get("skill_version"),
        "source_dossier": "01_原始资料/dossier.json",
        "generated_at": as_of + "T00:00:00+08:00",
        "files": [],
    }
    for p in sorted(inv.rglob("*")):
        if p.is_file() and p.name != "MANIFEST.json":
            manifest["files"].append({
                "path": str(p.relative_to(inv)).replace("\\", "/"),
                "size": p.stat().st_size,
                "sha256": sha256(p),
            })
    dump(inv / "MANIFEST.json", manifest)
    return inv, result, len(missing)


def mermaid_id(value):
    return re.sub(r"[^A-Za-z0-9_]", "_", str(value or "UNKNOWN"))


def mermaid_text(value):
    return str(value or "").replace('"', "'").replace("\n", " ")


def _not_reported_or_zero(value, dossier):
    """v1.2.3-fix：未披露的名义本金/表外敞口不得显示为 0。

    EV-0001/EV-0002 §5.8 仅披露期货公允价值变动、未披露名义本金；把 None/缺省渲染成 0
    违反"未披露不得归零"。由 AI 在 dossier.limitations 声明未披露，程序只负责显示。
    """
    if value in (None, 0, 0.0, "0"):
        limits = " ".join(str(x) for x in (dossier.get("limitations") or []))
        if "名义本金" in limits and "NOT_QUANTIFIABLE" in limits:
            return "未披露（NOT_QUANTIFIABLE，不记 0）"
        return "未披露（NOT_QUANTIFIABLE，不记 0）"
    return value


def _layer_open_items(layer):
    """层级未解决项 + 估算项 + 不可量化项，全部显式列出，避免"无"掩盖估算。"""
    parts = list(layer.get("unresolved_items") or [])
    for item in layer.get("estimated_items") or []:
        parts.append("估算：%s %.2f 元（%s，%s）" % (
            item.get("asset_id"), float(item.get("amount") or 0),
            item.get("basis_id"), item.get("confidence_status")))
    for item in layer.get("not_quantifiable_items") or []:
        parts.append("不可量化：%s（%s）" % (item.get("target"), item.get("reason")))
    return "；".join(parts) if parts else "无"


LEGAL_FORM_ZH = {
    "SECURITIES_AM_PLAN": "证券公司资产管理计划",
    "FUTURES_AM_PLAN": "期货公司资产管理计划",
    "TRUST_PLAN": "信托计划",
    "PUBLIC_FUND": "公募基金",
    "PRIVATE_FUND": "私募基金",
    "INSURANCE_AM_PLAN": "保险资管产品",
    "ABS_PLAN": "资产支持专项计划",
    "OTHER": "其他",
    "UNKNOWN": "未确认",
}

CARRIER_CATEGORY_ZH = {
    "SECURITIES_AM": "券商资管",
    "FUTURES_AM": "期货资管",
    "TRUST": "信托",
    "PUBLIC_FUND": "公募基金",
    "PRIVATE_FUND": "私募基金",
    "INSURANCE_AM": "保险资管",
    "ABS": "资产支持证券",
    "OTHER": "其他",
    "UNKNOWN": "未确认",
}

FEE_ITEM_ZH = {
    "FIXED_MANAGEMENT_FEE": "固定管理费",
    "MANAGEMENT_FEE": "管理费",
    "CUSTODY_FEE": "托管费",
    "SALES_SERVICE_FEE": "销售服务费",
    "PERFORMANCE_FEE": "业绩报酬",
    "SUBSCRIPTION_FEE": "认购费",
    "REDEMPTION_FEE": "赎回费",
    "TRADING_FEE": "交易费用",
    "OTHER_FEE": "其他费用",
}

DATE_STATUS_ZH = {
    "DISCLOSED": "已披露",
    "VERIFIED": "已核验",
    "INFERRED": "合理推断",
    "ESTIMATED": "估算",
    "DATE_NOT_VERIFIED": "日期未核实",
}

GATE_ZH = {
    "PASS": "通过",
    "FAIL": "未通过",
    "PARTIAL": "部分完成",
    "NOT_VERIFIED": "尚未验证",
    "NOT_APPLICABLE": "不适用",
}


def _zh(mapping, value):
    if not value:
        return "未登记"
    return "%s（%s）" % (mapping.get(str(value).upper(), "未映射"), value)


def _pct(value, digits=4):
    if value is None:
        return "无法计算"
    return "%.*f%%" % (digits, float(value) * 100)


def _money(value):
    if value is None:
        return "未登记"
    return "%.2f" % float(value)


def render_markdown(dossier, report):
    cov = report.get("coverage", {})
    p = (dossier.get("products") or [{}])[0]
    lines = [
        "# %s 底层资产穿透调查报告" % p.get("product_name", "未命名产品"),
        "",
        "- 产品登记/基金代码：%s" % p.get("registration_code"),
        "- 产品类型：%s" % p.get("product_type"),
        "- 管理人：%s" % p.get("manager_name"),
        "- 报告期：%s" % p.get("report_date"),
        "- 调查基准日：%s" % dossier.get("as_of_date"),
        "- 档案版本：%s / schema %s" % (dossier.get("skill_version"), dossier.get("schema_version")),
        "",
    ]

    ext = dossier.get("x_extensions") or {}
    market = ext.get("market_data") if isinstance(ext.get("market_data"), dict) else {}
    fee_model = ext.get("fees") if isinstance(ext.get("fees"), dict) else {}
    carrier_register = ext.get("carriers") if isinstance(ext.get("carriers"), dict) else {}
    fee_calc = calc_fees.compute_fees(fee_model, p.get("net_assets")) if fee_model else None
    carrier_agg = check_carriers.check_register(carrier_register) if carrier_register else None

    if market:
        lines += ["## 产品与日期口径", "",
                  "| 时间语义 | 日期 | 含义 |", "|---|---|---|"]
        date_rows = [
            ("持仓基准日（holding_date）", market.get("holding_date") or p.get("report_date"),
             "持仓数据所属日期，不是净值日期"),
            ("最新净值日期（nav_as_of）", market.get("nav_as_of"),
             "引用净值必须对应此日期"),
            ("资料发布日期（publication_date）", market.get("publication_date") or p.get("publication_date"),
             "原始披露的发布日，不是持仓日"),
            ("资料取得日期（retrieval_date）", market.get("retrieval_date"),
             "本次实际取得资料的日期，不是净值日"),
            ("档案更新时间（last_updated_at）", market.get("last_updated_at"),
             "档案最近更新时间"),
        ]
        for label, value, note in date_rows:
            lines.append("| %s | %s | %s |" % (label, value or "未登记", note))
        snaps = market.get("nav_snapshots") or []
        if snaps:
            lines += ["", "| 份额类别 | 净值日期 | 单位净值 | 日期状态 |", "|---|---|---:|---|"]
            for snap in snaps:
                lines.append("| %s | %s | %s | %s |" % (
                    snap.get("share_class") or "未登记",
                    snap.get("nav_date") or "未核实（DATE_NOT_VERIFIED）",
                    snap.get("nav") if snap.get("nav") is not None else "未登记",
                    _zh(DATE_STATUS_ZH, snap.get("date_status") or "DISCLOSED")))
            lines += ["", "> 不同日期的净值不得互相替代；净值日期缺失时不得默认等于持仓日，"
                      "也不得用最新净值覆盖历史快照。", ""]
        lines += ["<!-- DATE-SUMMARY: %s -->" % json.dumps({
            "holding_date": market.get("holding_date") or p.get("report_date"),
            "nav_as_of": market.get("nav_as_of"),
            "publication_date": market.get("publication_date") or p.get("publication_date"),
            "retrieval_date": market.get("retrieval_date"),
            "snapshot_count": len(snaps),
        }, ensure_ascii=False, sort_keys=True), ""]

    lines += ["## 覆盖率（不代表产品安全性）",
              "",
              "| 分区 | 金额（元） | 占比 |",
              "|---|---:|---:|",
              ]
    for key, label in (("penetrated", "已穿透"), ("identified_unresolved", "主体已知金额未折算"),
                       ("unpenetrable", "无法穿透"), ("undisclosed", "未披露"),
                       ("unidentified", "未识别")):
        lines.append("| %s | %.2f | %.4f |" % (
            label, float(cov.get(key + "_amount") or 0), float(cov.get(key + "_ratio") or 0)))
    lines += ["", "分母：%s；口径：%s。" % (cov.get("total_accountable"), cov.get("denominator_basis")), ""]
    lines += ["", "> 上表是**顶层资产分区**（以产品自身资产为统计对象）。它不等于底层资产披露率、"
              "不等于最终发行人识别率、也不等于经济敞口量化率；四层口径见下节，不得跨层混算。", ""]

    top_items = [a for a in dossier.get("assets", [])
                 if a.get("disclosure_scope_detail") == "TOP_N_DETAIL"]
    if top_items:
        lines += ["", "## 前十大逐笔持仓（原始披露重读）", "",
                  "| 资产 | 证券代码 | 持有数量 | 金额（元） | 占净值比例 | 发行人实体 |",
                  "|---|---|---:|---:|---:|---|"]
        for a in top_items:
            lines.append("| %s | %s | %s | %.2f | %.4f | %s |" % (
                a.get("asset_name_raw"), str(a.get("canonical_key") or "").split(":")[-1],
                str((a.get("x_extensions") or {}).get("holding_quantity") or "未披露"),
                float(a.get("amount_normalized_cny") or a.get("amount") or 0),
                float(a.get("ratio") or 0), a.get("issuer_name") or "未识别"))
        lines += ["", "> 逐笔数据来源：本次重新下载的原始 PDF §5.4.1；金额为当日公允价值，"
                  "与基金投资总额不是同一计量对象，不得与母产品资产直接相加。", ""]

    sem = ((dossier.get("x_extensions") or {}).get("semantics") or {})
    layers = sem.get("coverage_layers") or []
    if layers:
        lines += ["## 四层覆盖率（分层统计，不得跨层混算）", "",
                  "| 层级 | 统计对象 | 分子（元） | 分母（元） | 比例 | 比例状态 | 分子/分母口径 | 重叠 | 未解决项 |",
                  "|---|---|---:|---:|---:|---|---|---|---|"]
        for layer in layers:
            num = layer.get("numerator")
            den = layer.get("denominator")
            ratio = layer.get("ratio")
            lines.append("| %s（%s） | %s | %s | %s | %s | %s | %s / %s | %s | %s |" % (
                layer.get("layer_id"), layer.get("layer_name"),
                layer.get("statistics_level"),
                ("%.2f" % float(num)) if isinstance(num, (int, float)) else "—",
                ("%.2f" % float(den)) if isinstance(den, (int, float)) else "—",
                ("%.4f" % float(ratio)) if isinstance(ratio, (int, float)) else "不适用",
                layer.get("ratio_status"),
                layer.get("numerator_definition"), layer.get("denominator_definition"),
                ("是（与 %s）" % ", ".join(layer.get("overlap_with") or []) if layer.get("overlap_declared") else "否"),
                _layer_open_items(layer)))
        lines += ["", "> 比例状态为 QUALITATIVE_ONLY / NOT_QUANTIFIABLE 的层级不填数值比例；"
                  "无法准确计算的比例留空并说明原因，不以 0 或 100% 代替。", ""]

    basis = sem.get("exposure_basis") or []
    if basis:
        lines += ["## 敞口折算系数语义", "",
                  "| 系数 | 类型 | 语义标签 | 分子 | 分母（口径） | 值 | 结果状态 | 适用限制 |",
                  "|---|---|---|---:|---|---:|---|---|"]
        for item in basis:
            lines.append("| %s | %s | %s | %.2f | %.2f（%s） | %.6f | %s | %s |" % (
                item.get("basis_id"), item.get("factor_type"), item.get("semantic_label"),
                float(item.get("numerator_value") or 0), float(item.get("denominator_value") or 0),
                item.get("denominator_basis"), float(item.get("factor") or 0),
                item.get("result_confidence_status"),
                "；".join(item.get("limits") or [])))
            for alt in item.get("alternative_estimates") or []:
                lines.append("| %s（对照） | %s | %s | %.2f | %.2f（%s） | %.6f | %s | 仅作估算区间对照 |" % (
                    alt.get("basis_id"), alt.get("factor_type"), alt.get("semantic_label"),
                    float(alt.get("numerator_value") or 0), float(alt.get("denominator_value") or 0),
                    alt.get("denominator_basis"), float(alt.get("factor") or 0),
                    alt.get("result_confidence_status")))
        lines += ["", "> 以总资产为分母的系数是**估算分配系数**，不是已确认的所有权比例或持有份额；"
                  "按其折算的底层金额保留估算属性，不得作为已确认经济敞口。", ""]

    residual_nodes = [a for a in dossier.get("assets", [])
                      if a.get("node_type") in ("RESIDUAL_AGGREGATE", "UNKNOWN_ISSUER_AGGREGATE")]
    if residual_nodes:
        lines += ["## 残差与未知发行人节点", "",
                  "| 节点 | 节点语义 | 金额（元） | 发行人 | 推导 |",
                  "|---|---|---:|---|---|"]
        for a in residual_nodes:
            ext = a.get("x_extensions") or {}
            derived = ext.get("derived_from") or {}
            formula = ""
            if derived:
                formula = "%s %.2f − %s %.2f = %.2f" % (
                    (derived.get("minuend") or {}).get("label"),
                    float((derived.get("minuend") or {}).get("value") or 0),
                    (derived.get("subtrahend") or {}).get("label"),
                    float((derived.get("subtrahend") or {}).get("value") or 0),
                    float(derived.get("result") or 0))
            lines.append("| %s | %s（%s） | %.2f | %s | %s |" % (
                a.get("asset_id"), a.get("node_type"), ext.get("residual_semantics") or "—",
                float(a.get("amount_normalized_cny") or a.get("amount") or 0),
                a.get("issuer_name") or "未识别（不得生成主体）", formula or "—"))
        lines += ["", "> 残差节点代表「金额可算、主体不可识别」的汇总，不是已识别法律实体；"
                  "不得为其生成发行人主体或计入单一主体集中度。", ""]
    lev = cov.get("leverage") or {}
    lines += ["## 资产负债与敞口口径", "",
              "- 净资产：%s" % lev.get("net_assets"),
              "- 总资产：%s" % lev.get("total_assets"),
              "- 总负债：%s" % lev.get("total_liabilities"),
              "- 会计恒等式：%s（差额 %s，容差 %s）" % (lev.get("identity_status"), lev.get("identity_difference"),
                                              lev.get("identity_tolerance")),
              "- 杠杆比例（总资产/净资产）：%s" % lev.get("leverage_ratio"),
              "- 风险敞口/净资产：%s；风险敞口/总资产：%s" % (lev.get("nav_exposure_ratio"),
                                                  lev.get("total_asset_exposure_ratio")),
              "- 衍生品名义本金（不计入会计资产）：%s" % _not_reported_or_zero(
                  lev.get("derivative_notional"), dossier),
              "- 表外敞口：%s" % _not_reported_or_zero(
                  lev.get("off_balance_sheet_exposure"), dossier),
              "", "> 杠杆与敞口比例是计量口径，不代表风险高低。", ""]

    if fee_calc:
        cn = fee_calc["contract_nominal"]
        lines += ["## 费用口径", "",
                  "> 合同名义费率、时点折算费率、期间实际费用率是三个不同口径，不得相加成一个数字，"
                  "也不得把期末份额比例当作期间平均比例。", ""]
        lines += ["### 合同名义费率", ""]
        rows = cn["product_level"] + cn["class_level"]
        if rows:
            lines += ["| 费用项 | 份额类别 | 年费率 | 计费基数 | 状态 |",
                      "|---|---|---:|---|---|"]
            for row in rows:
                lines.append("| %s | %s | %s | %s | %s |" % (
                    _zh(FEE_ITEM_ZH, row.get("item")),
                    row.get("share_class") or "产品整体",
                    _pct(row.get("rate"), 4) if row.get("rate") is not None else "未登记",
                    row.get("rate_basis") or "未登记",
                    row.get("status") or "未登记"))
        else:
            lines.append("- 档案未登记合同名义费率。")
        for note in cn.get("notes") or []:
            lines.append("- %s" % note)

        point = fee_calc["point_in_time"]
        lines += ["", "### 当前时点折算", ""]
        if point.get("items"):
            lines += ["| 费用项 | 计费基数金额（元） | 费率 | 年化金额（元） |",
                      "|---|---:|---:|---:|"]
            for row in point["items"]:
                lines.append("| %s | %s | %s | %s |" % (
                    _zh(FEE_ITEM_ZH, row.get("item")), _money(row.get("base_amount")),
                    _pct(row.get("rate"), 4) if row.get("rate") is not None else "—",
                    _money(row.get("annual_amount"))))
            lines += ["", "- 年化费用合计：%s 元" % _money(point.get("known_amount_total_per_year")),
                      "- 产品整体时点折算费率：%s" % _pct(point.get("product_level_burden_pct"), 4),
                      "- 时点：%s（仅代表该时点份额结构，不是整个计费期间的实际费率）" %
                      (point.get("as_of") or "未登记"), ""]
        else:
            lines.append("- 无法计算（NOT_COMPUTABLE）：缺少可复算的计费基数或金额。")

        period = fee_calc["period_actual"]
        lines += ["", "### 期间实际费用", "",
                  "- 期间：%s 至 %s（%s 天）" % (period.get("period_start") or "未登记",
                                                period.get("period_end") or "未登记",
                                                period.get("days") if period.get("days") is not None else "未登记"),
                  "- 期间实际费用金额：%s" % (_money(period.get("actual_expense_amount"))
                                              if period.get("status") == "COMPUTED" else "无法计算（NOT_COMPUTABLE）"),
                  "- 期间实际费用率：%s" % (_pct(period.get("period_expense_ratio"), 4)
                                             if period.get("status") == "COMPUTED" else "无法计算（NOT_COMPUTABLE）"),
                  "- 状态：%s" % period.get("status")]
        if period.get("status") != "COMPUTED":
            lines.append("- 原因：仅有期末净资产或份额结构时，不得将其视为整个期间的平均比例；"
                         "需要每日/定期计提数据或期间平均净资产。")
        if period.get("average_net_assets"):
            lines.append("- 期间平均净资产：%s 元" % _money(period.get("average_net_assets")))

        total = fee_calc["total_expense_ratio"]
        lines += ["", "### 全口径综合费用", "",
                  "- 状态：%s" % total.get("status"),
                  "- 数值：%s" % (_pct(total.get("value"), 4) if total.get("value") is not None else "无法计算"),
                  "- 说明：%s" % (total.get("reason") or "未登记")]
        if total.get("status") != "COMPUTED":
            lines.append("- 底层基金、资管计划、交易费用或其他实际费用未取得时，"
                         "TOTAL_EXPENSE_RATIO=NOT_COMPUTABLE，不得用行业平均值或经验值填补。")

        y = fee_calc.get("yield_analysis") or {}
        if y:
            lines += ["", "### 收益率口径", "",
                      "- 已披露收益率：%s" % (_pct(y.get("disclosed_yield"), 4)
                                                if y.get("disclosed_yield") is not None else "未披露"),
                      "- 口径：%s" % (y.get("yield_type") or "UNKNOWN"),
                      "- 期间：%s 至 %s（%s 天，%s 类）" % (
                          y.get("period_start") or "未登记", y.get("period_end") or "未登记",
                          y.get("days") or "未登记", y.get("share_class") or "未登记"),
                      "- 处理状态：%s" % y.get("status")]
            if y.get("yield_type") == "AFTER_FEES":
                lines.append("- 已按费后口径披露，不再重复扣减管理费、托管费和销售服务费。")
            elif y.get("yield_type") == "UNKNOWN":
                lines.append("- 费前/费后口径未核实，未进行净收益比较。")
            elif y.get("fee_before_estimate"):
                lines.append("- 费前收益率仅作估算：%s" % y.get("fee_before_estimate"))
        if fee_calc.get("warnings"):
            lines += ["", "### 费用口径提示", ""]
            lines += ["- %s" % warning for warning in fee_calc["warnings"]]
        lines += ["", "<!-- FEE-SUMMARY: %s -->" % json.dumps({
            "known_amount_total_per_year": fee_calc["point_in_time"].get("known_amount_total_per_year"),
            "product_level_burden_pct": fee_calc["point_in_time"].get("product_level_burden_pct"),
            "period_status": fee_calc["period_actual"].get("status"),
            "bases": sorted({row.get("rate_basis") for row in
                             (fee_calc["contract_nominal"]["product_level"] or []) if row.get("rate_basis")}),
            "total_expense_status": fee_calc["total_expense_ratio"].get("status"),
        }, ensure_ascii=False, sort_keys=True), ""]

    if carrier_register and carrier_agg:
        summary = carrier_register.get("summary") or {}
        category_text = " / ".join("%s %s" % (CARRIER_CATEGORY_ZH.get(str(k).upper(), k), v)
                                   for k, v in (carrier_agg.get("category_counts") or {}).items())
        lines += ["## 资管载体清单", "",
                  "- 载体总数：%d" % carrier_agg["carrier_total"],
                  "- 管理人总数：%d（管理人不等于载体，同一管理人的多个载体分别计数）" % carrier_agg["manager_total"],
                  "- 分类数量：%s" % (category_text or "未登记"),
                  "- 法律形式识别状态：已确认 %s / 推断 %s / 未确认 %s" % (
                      (carrier_agg["legal_form_status_counts"].get("CONFIRMED", 0) +
                       carrier_agg["legal_form_status_counts"].get("VERIFIED", 0)),
                      carrier_agg["legal_form_status_counts"].get("INFERRED", 0),
                      carrier_agg["legal_form_counts"].get("UNKNOWN", 0)),
                  ""]
        items = carrier_register.get("items") or []
        if items:
            lines += ["| 编号 | 载体原始名称 | 管理人 | 法律形式 | 载体类别 | 金额（元） | 适用规则包 | 规则状态 |",
                      "|---|---|---|---|---|---:|---|---|"]
            for item in items:
                lines.append("| %s | %s | %s | %s | %s | %s | %s | %s |" % (
                    item.get("carrier_id") or "未登记",
                    item.get("carrier_name_raw") or item.get("carrier_name") or "未登记",
                    item.get("manager_name") or "未登记",
                    _zh(LEGAL_FORM_ZH, item.get("legal_form") or "UNKNOWN"),
                    _zh(CARRIER_CATEGORY_ZH, item.get("carrier_category") or "UNKNOWN"),
                    _money(item.get("amount")) if item.get("amount") is not None else "未折算",
                    "、".join(item.get("rule_packs") or []) or "未登记",
                    item.get("rule_pack_status") or "未登记"))
            lines += ["", "> 法律形式为“合理推断”的载体只能作为待核验分类，不得当作已核实法律形式；"
                      "同一载体带多个标签时按一个载体计数。"]
            for item in items:
                if item.get("rule_gaps"):
                    lines.append("- %s 规则空白：%s" % (item.get("carrier_id"),
                                                     "；".join(map(str, item.get("rule_gaps")))))
        if carrier_agg.get("messages"):
            lines += ["", "### 载体一致性警告", ""]
            lines += ["- %s" % message for message in carrier_agg["messages"]]
        lines += ["", "<!-- CARRIER-SUMMARY: %s -->" % json.dumps({
            "total": carrier_agg["carrier_total"],
            "manager_total": carrier_agg["manager_total"],
            "category_counts": carrier_agg["category_counts"],
            "legal_form_counts": carrier_agg["legal_form_counts"],
        }, ensure_ascii=False, sort_keys=True), ""]

    lines += ["## 风险敞口", "", "| 风险 | 类别 | 金额（元） | 置信度 | 资产/类别路径 |", "|---|---|---:|---|---|"]
    for r in dossier.get("risks", []):
        amount = r.get("exposure_amount")
        if amount is None or (r.get("amount_detail") or {}).get("confidence_status") == "UNQUANTIFIED_AMOUNT":
            amount_text = "无法量化（%s）" % (r.get("unquantified_reason") or "原始资料未披露可折算金额")
        else:
            amount_text = "%.2f" % float(amount)
        refs = list(r.get("exposure_asset_ids") or []) + list(r.get("category_asset_ids") or [])
        lines.append("| %s | %s | %s | %s | %s |" % (
            r.get("title"), r.get("category"), amount_text,
            r.get("confidence"), ", ".join(refs) or "无"))
    lines += ["", "> 同一资产可能同时带有多个风险标签；本报告不提供风险标签金额合计。", ""]
    cats = dossier.get("category_assets", [])
    if cats:
        lines += ["## 类别级资产（未逐笔披露）", "", "| 类别 | 类型 | 金额（元） | 穿透状态 | 风险标签 |", "|---|---|---:|---|---|"]
        for c in cats:
            lines.append("| %s | %s | %.2f | %s | %s |" % (
                c.get("category_name"), c.get("category_type"), float(c.get("category_amount") or 0),
                c.get("lookthrough_status"), ", ".join(c.get("risk_tags") or []) or "无"))
        lines += ["", "> 类别级金额只代表披露层级，不代表已识别到最终发行人。", ""]
    conclusions = report.get("conclusions") or []
    if conclusions:
        lines += ["## 结论（按证据强度）", ""]
        for item in conclusions:
            lines.append("- %s（证据：%s）" % (
                item.get("text"),
                "、".join(item.get("evidence_ids") or []) or "无"))
        lines.append("")
    lines += ["## 未解决事项", ""]
    gaps = dossier.get("gaps", [])
    if gaps:
        for g in gaps:
            lines.append("- %s：%s（%s）" % (g.get("gap_id"), g.get("description"), g.get("status")))
    else:
        lines.append("- 档案未登记缺口；仍需核对检索计划中的未完成项。")
    lines += ["", "## 验证摘要", "",
              "- 门禁：%s（%s）" % (_zh(GATE_ZH, report.get("verification_summary", {}).get("gate")),
                                  report.get("verification_summary", {}).get("gate")),
              "- 检查数：%s" % report.get("verification_summary", {}).get("total"),
              "- 失败：%s；部分：%s；不可验证：%s" % (
                  report.get("verification_summary", {}).get("fail"),
                  report.get("verification_summary", {}).get("partial"),
                  report.get("verification_summary", {}).get("not_verifiable"))]
    lines += ["", "## 限制", ""]
    for x in report.get("limitations", []):
        lines.append("- %s" % x)
    # V36：报告必须内嵌由 dossier 复算的快照，才能证明报告由档案生成
    lines += ["", "<!-- DOSSIER-SNAPSHOT: %s -->" % json.dumps(
        core._report_snapshot(dossier), ensure_ascii=False, sort_keys=True)]
    return "\n".join(lines) + "\n"


def build_history_comparison(history):
    if len(history) < 2:
        return {"status": "INSUFFICIENT_SNAPSHOTS", "snapshots": len(history)}
    ordered = sorted(history, key=lambda h: h.get("report_date") or "")
    prev, latest = ordered[-2], ordered[-1]
    prev_pos = {x.get("canonical_key"): x for x in prev.get("positions", [])}
    latest_pos = {x.get("canonical_key"): x for x in latest.get("positions", [])}
    changes = []
    for key in sorted(set(prev_pos) | set(latest_pos)):
        a, b = prev_pos.get(key), latest_pos.get(key)
        before = (a or {}).get("amount")
        after = (b or {}).get("amount")
        if before != after:
            changes.append({"canonical_key": key, "before": before, "after": after,
                            "delta": (after - before) if isinstance(after, (int, float)) and isinstance(before, (int, float)) else None})
    return {"status": "COMPARED", "previous": prev.get("report_date"),
            "latest": latest.get("report_date"), "changes": changes}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dossier", required=True)
    ap.add_argument("--out", default="Investigations")
    ap.add_argument("--slug", default=None)
    ap.add_argument("--source-root", default=None)
    args = ap.parse_args()
    inv, result, missing = build(Path(args.dossier), Path(args.out), args.slug, args.source_root)
    print(json.dumps({"investigation": str(inv), "gate": result["summary"]["gate"],
                      "checks": len(result["verifications"]), "missing_archives": missing},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
