#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立检查 FLT 标准调查档案的交付物完整性、跨文件一致性与 MANIFEST 哈希。"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from pathlib import Path

REQUIRED = [
    "01_原始资料/dossier.json",
    "02_结构化持仓/holdings.json",
    "02_结构化持仓/holdings.csv",
    "02_结构化持仓/asset_relationships.json",
    "02_结构化持仓/exposure_summary.json",
    "02_结构化持仓/asset-graph.mmd",
    "03_证据索引/evidence_index.json",
    "03_证据索引/evidence_index.csv",
    "03_证据索引/evidence-register.csv",
    "03_证据索引/source_manifest.json",
    "03_证据索引/retrieval_plan.json",
    "04_调查报告/report.json",
    "04_调查报告/report.md",
    "05_验证记录/verification.json",
    "05_验证记录/validation_results.json",
    "05_验证记录/test_results.json",
    "06_历史比较/history.json",
    "06_历史比较/comparison.json",
    "MANIFEST.json",
]


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            h.update(chunk)
    return h.hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", required=True)
    args = ap.parse_args()
    root = Path(args.dir)
    issues = []
    if not root.exists():
        print(json.dumps({"status": "FAIL", "issues": ["目录不存在"]}, ensure_ascii=False, indent=2))
        return 2
    for rel in REQUIRED:
        if not (root / rel).exists():
            issues.append({"code": "MISSING", "path": rel})
    if issues:
        print(json.dumps({"status": "FAIL", "issues": issues}, ensure_ascii=False, indent=2))
        return 1

    manifest = load(root / "MANIFEST.json")
    listed = {x["path"]: x for x in manifest.get("files", [])}
    for rel, item in listed.items():
        p = root / rel
        if not p.exists():
            issues.append({"code": "MANIFEST_FILE_MISSING", "path": rel})
            continue
        actual = sha256(p)
        if actual.lower() != str(item.get("sha256", "")).lower():
            issues.append({"code": "HASH_MISMATCH", "path": rel,
                           "expected": item.get("sha256"), "actual": actual})
    disk_files = {str(p.relative_to(root)).replace("\\", "/") for p in root.rglob("*")
                  if p.is_file() and p.name != "MANIFEST.json"}
    for rel in sorted(disk_files - set(listed)):
        issues.append({"code": "UNLISTED_FILE", "path": rel})

    holdings = load(root / "02_结构化持仓" / "holdings.json")
    assets = holdings.get("holdings", [])
    with (root / "02_结构化持仓" / "holdings.csv").open("r", encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    if len(assets) != len(rows):
        issues.append({"code": "HOLDINGS_COUNT_MISMATCH", "json": len(assets), "csv": len(rows)})
    ids_json = {a.get("asset_id") for a in assets}
    ids_csv = {r.get("asset_id") for r in rows}
    if ids_json != ids_csv:
        issues.append({"code": "HOLDINGS_ID_MISMATCH",
                       "missing_in_csv": sorted(ids_json - ids_csv),
                       "missing_in_json": sorted(ids_csv - ids_json)})

    exposure = load(root / "02_结构化持仓" / "exposure_summary.json")
    report = load(root / "04_调查报告" / "report.json")
    if report.get("coverage") != exposure.get("coverage"):
        issues.append({"code": "REPORT_COVERAGE_MISMATCH"})

    validation = load(root / "05_验证记录" / "validation_results.json")
    if validation.get("summary", {}).get("gate") not in ("PASSED", "FAILED"):
        issues.append({"code": "VALIDATION_SUMMARY_INVALID"})

    rp = load(root / "03_证据索引" / "retrieval_plan.json")
    if not rp.get("plan_id") or not rp.get("searches"):
        issues.append({"code": "RETRIEVAL_PLAN_EMPTY_OR_MISSING"})
    if rp.get("prepared_before_search") is not True:
        issues.append({"code": "RETRIEVAL_PLAN_NOT_BEFORE_SEARCH"})

    source = load(root / "03_证据索引" / "source_manifest.json")
    ev = load(root / "03_证据索引" / "evidence_index.json")
    if source.get("source_count") != ev.get("count"):
        issues.append({"code": "SOURCE_EVIDENCE_COUNT_MISMATCH",
                       "source": source.get("source_count"), "evidence": ev.get("count")})
    for item in source.get("sources", []):
        if item.get("archive_status") == "COPIED":
            copy = root / item["local_copy"]
            if not copy.exists():
                issues.append({"code": "ARCHIVE_COPY_MISSING", "evidence_id": item.get("evidence_id")})
            elif item.get("sha256") and sha256(copy) != item["sha256"]:
                issues.append({"code": "ARCHIVE_HASH_MISMATCH", "evidence_id": item.get("evidence_id")})

    summary = {
        "status": "PASS" if not issues else "FAIL",
        "investigation": str(root),
        "required_files": len(REQUIRED),
        "manifest_files": len(listed),
        "holdings_json": len(assets),
        "holdings_csv": len(rows),
        "evidence_count": ev.get("count"),
        "issues": issues,
        "manifest_sha256": sha256(root / "MANIFEST.json"),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    sys.exit(main())
