#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""证据校验：字段、等级、页码、归档、哈希、日期。"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core


def main():
    parser = argparse.ArgumentParser(description="FLT 证据校验（V12/V15）")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--root", help="归档文件根目录（默认 dossier 所在目录）")
    parser.add_argument("--require-archive-files", action="store_true")
    parser.add_argument("--out")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    root = args.root or str(Path(args.dossier).resolve().parent)
    findings = []
    results = {}
    for code, func in (("V02", core.check_v02), ("V12", core.check_v12),
                       ("V15", lambda d: core.check_v15(d, root, args.require_archive_files))):
        item_findings, result, method, values = func(dossier)
        findings.extend(item_findings)
        results[code] = {"result": result, "method": method, "findings": item_findings}

    evidence = dossier.get("evidence", [])
    levels = Counter(e.get("evidence_level") for e in evidence)
    tiers = Counter(e.get("source_tier") for e in evidence)
    claims = Counter(e.get("claim_type") for e in evidence)

    result = {
        "dossier_id": dossier.get("dossier_id"),
        "checks": results,
        "counts": {
            "total": len(evidence),
            "by_level": dict(sorted(levels.items())),
            "by_tier": dict(sorted(tiers.items())),
            "by_claim_type": dict(sorted(claims.items())),
            "archived": len([e for e in evidence if e.get("archive")]),
            "conflict": len([e for e in evidence if e.get("verification_status") == "CONFLICT"]),
            "voided": len([e for e in evidence if e.get("status") == "VOIDED"]),
        },
        "findings": findings,
    }
    if args.out:
        core.dump_json(result, args.out)
    if not args.quiet:
        print("证据校验：%s" % dossier.get("dossier_id"))
        print("  证据 %d 条；等级 %s；归档 %d 条" % (
            len(evidence), dict(levels), result["counts"]["archived"]))
        print("  V02=%s V12=%s V15=%s" % tuple(results[c]["result"] for c in ("V02", "V12", "V15")))
        for item in findings:
            print("  [%s][%s] %s" % (item["severity"], item["code"], item["message"]))
    return 1 if core.error_findings(findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
