#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 日期语义校验器。

校验五类时间语义不得互相替代：
- holding_date        持仓所属日期
- nav_date            净值所属日期
- publication_date    原始资料公开发布日期
- retrieval_date      实际取得资料的日期
- last_updated_at     档案最近更新时间

用法：
    python scripts/validate_dates.py --dossier dossier.json --out dates-check.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from pathlib import Path


def _date(value):
    text = str(value or "")
    if len(text) > 10 and ("T" in text or " " in text):
        text = text[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def validate_dates(dossier):
    product = (dossier.get("products") or [{}])[0]
    ext = dossier.get("x_extensions") or {}
    md = ext.get("market_data") if isinstance(ext.get("market_data"), dict) else {}
    detail = product.get("unit_nav_detail") if isinstance(product.get("unit_nav_detail"), dict) else {}
    fees = ext.get("fees") if isinstance(ext.get("fees"), dict) else {}

    checks = []

    def add(code, ok, message, severity="ERROR", level="DATE_SEMANTICS"):
        checks.append({"code": code, "ok": bool(ok), "severity": severity,
                       "level": level, "message": message})

    if not md and not detail:
        return {"status": "NOT_APPLICABLE", "dates": {}, "snapshots": [], "checks": checks,
                "messages": ["档案未登记 market_data / unit_nav_detail，日期语义校验不适用。"]}

    holding = md.get("holding_date") or product.get("report_date")
    add("HOLDING_DATE_PRESENT", bool(holding),
        "持仓基准日已登记：%s" % holding if holding else "缺少持仓基准日。")
    if md.get("holding_date") and product.get("report_date") and md["holding_date"] != product["report_date"]:
        add("HOLDING_MATCHES_REPORT_DATE", False,
            "holding_date=%s 与产品报告期 report_date=%s 不一致。" %
            (md["holding_date"], product["report_date"]))

    snapshots = md.get("nav_snapshots") if isinstance(md.get("nav_snapshots"), list) else []
    if not snapshots and detail:
        snapshots = [detail]
    normalized = []
    seen = {}
    missing_dates = 0
    for idx, snap in enumerate(snapshots):
        if not isinstance(snap, dict):
            add("SNAPSHOT_OBJECT", False, "第 %d 个净值快照不是对象。" % (idx + 1))
            continue
        share_class = str(snap.get("share_class") or "UNSPECIFIED")
        nav = _num(snap.get("nav"))
        nav_date = snap.get("nav_date")
        row = {"share_class": share_class, "nav": nav, "nav_date": nav_date,
               "date_status": snap.get("date_status")}
        normalized.append(row)
        if not nav_date:
            missing_dates += 1
            add("NAV_DATE_PRESENT", False,
                "%s 类净值 %s 缺少 nav_date；应标记 DATE_NOT_VERIFIED，不得默认等于持仓日。" %
                (share_class, nav), severity="ERROR")
            continue
        if not _date(nav_date):
            add("NAV_DATE_FORMAT", False, "%s 类净值日期非法：%s" % (share_class, nav_date))
            continue
        if nav is None:
            add("NAV_VALUE_PRESENT", False, "%s 类 %s 净值缺失。" % (share_class, nav_date))
        key = (share_class, nav_date)
        if key in seen and nav is not None and abs(seen[key] - nav) > 1e-9:
            add("NAV_SNAPSHOT_OVERWRITE", False,
                "%s 类 %s 的净值被覆盖：%s → %s。" % (share_class, nav_date, seen[key], nav))
        elif nav is not None:
            seen[key] = nav
    if snapshots and missing_dates == 0:
        add("NAV_DATE_PRESENT", True, "全部净值快照均有独立净值日期。")

    nav_as_of = md.get("nav_as_of")
    if snapshots:
        add("NAV_AS_OF_PRESENT", bool(nav_as_of),
            "最新净值日期 nav_as_of=%s。" % nav_as_of if nav_as_of else "缺少 nav_as_of。")
        valid_dates = [s["nav_date"] for s in normalized if _date(s.get("nav_date"))]
        if nav_as_of and valid_dates and max(valid_dates) != nav_as_of:
            add("NAV_AS_OF_MATCHES_LATEST", False,
                "nav_as_of=%s 不是快照最新日期 %s。" % (nav_as_of, max(valid_dates)))

    publication = md.get("publication_date") or product.get("publication_date")
    # 发布日期与持仓日期不要求先后（说明书/合同常在持仓基准日之前发布），只要求分别登记。
    retrieval = md.get("retrieval_date")
    if retrieval and publication and _date(retrieval) and _date(publication) and retrieval < publication:
        add("RETRIEVAL_GE_PUBLICATION", False,
            "资料取得日 %s 早于发布日期 %s。" % (retrieval, publication), severity="WARN")
    last_updated = md.get("last_updated_at")
    if last_updated and retrieval:
        last_date = str(last_updated)[:10]
        if _date(last_date) and _date(retrieval) and last_date < retrieval:
            add("LAST_UPDATED_GE_RETRIEVAL", False,
                "档案更新时间 %s 早于资料取得日 %s。" % (last_updated, retrieval), severity="WARN")

    # 收益率期间与净值日期匹配：期末必须有同一份额类别的净值。
    y = fees.get("yield_analysis") if isinstance(fees.get("yield_analysis"), dict) else {}
    if y:
        share_class = str(y.get("share_class") or "UNSPECIFIED")
        period_end = y.get("period_end")
        same_class_dates = [s["nav_date"] for s in normalized
                            if str(s.get("share_class") or "") == share_class and s.get("nav_date")]
        if period_end and same_class_dates and period_end not in same_class_dates:
            add("YIELD_PERIOD_HAS_NAV", False,
                "收益率期末 %s 没有 %s 类净值快照；不得用其他日期净值计算该期间收益率。" %
                (period_end, share_class))
        ytype = str(y.get("yield_type") or "UNKNOWN").upper()
        add("YIELD_TYPE_DECLARED", ytype in ("BEFORE_FEES", "AFTER_FEES", "UNKNOWN"),
            "收益率口径：%s。" % ytype, severity="ERROR" if ytype not in
            ("BEFORE_FEES", "AFTER_FEES", "UNKNOWN") else "INFO")

    errors = [c for c in checks if not c["ok"] and c["severity"] == "ERROR"]
    warns = [c for c in checks if not c["ok"] and c["severity"] == "WARN"]
    status = "FAIL" if errors else ("PARTIAL" if warns else "PASS")
    return {
        "status": status,
        "dates": {
            "holding_date": holding,
            "nav_as_of": nav_as_of,
            "publication_date": publication,
            "retrieval_date": retrieval,
            "last_updated_at": last_updated,
        },
        "snapshots": normalized,
        "checks": checks,
        "messages": [c["message"] for c in checks if not c["ok"]],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="FLT 日期语义校验")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    result = validate_dates(dossier)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["status"] in ("PASS", "NOT_APPLICABLE") else 1


if __name__ == "__main__":
    sys.exit(main())