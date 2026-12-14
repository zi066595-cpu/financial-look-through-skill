#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 净值日期语义迁移（不推断历史日期）。

适用场景：旧档案只有 unit_nav，没有净值日期。迁移只做一件确定性的事：
- 建立 x_extensions.market_data 命名空间；
- 把旧 unit_nav 放入 nav_snapshots，nav_date 留空并标记 DATE_NOT_VERIFIED；
- 绝不按文件修改时间、报告期或调查日补日期；
- 保留原档案，输出新文件，记录迁移前后 SHA-256。
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

CST = timezone(timedelta(hours=8))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def migrate(dossier, timestamp=None):
    out = copy.deepcopy(dossier)
    product = (out.get("products") or [{}])[0]
    ext = out.setdefault("x_extensions", {})
    actions = []

    if isinstance(ext.get("market_data"), dict) and ext["market_data"].get("nav_snapshots"):
        return out, {"status": "ALREADY_MIGRATED", "actions": [], "before_sha256": None, "after_sha256": None}

    unit_nav = product.get("unit_nav")
    legacy_nav_source = "products[0].unit_nav"
    legacy_share_class = product.get("share_class") or "PRODUCT_UNIT_NAV"
    # 兼容早期“档案快照”式文件：净值放在根级 nav_b，没有日期字段。
    if unit_nav is None and out.get("nav_b") is not None:
        unit_nav = out.get("nav_b")
        legacy_nav_source = "nav_b"
        legacy_share_class = "B"
    report_date = product.get("report_date") or out.get("report_date")
    market_data = {
        "holding_date": report_date,
        "nav_as_of": None,
        "publication_date": product.get("publication_date"),
        "retrieval_date": None,
        "last_updated_at": timestamp or datetime.now(CST).strftime("%Y-%m-%dT%H:%M:%S+08:00"),
        "nav_snapshots": [],
        "migration_note": "由 v1.2.4 档案迁移；净值日期未取得，标记 DATE_NOT_VERIFIED，不按文件时间或持仓日补齐。",
    }
    if unit_nav is not None:
        market_data["nav_snapshots"].append({
            "share_class": legacy_share_class,
            "nav": unit_nav,
            "nav_date": None,
            "date_status": "DATE_NOT_VERIFIED",
            "source_evidence_ids": product.get("evidence_ids") or [],
            "migration_source": legacy_nav_source,
        })
        actions.append({
            "action": "move_without_date",
            "from": legacy_nav_source,
            "to": "x_extensions.market_data.nav_snapshots[0].nav",
            "detail": "%s=%s；净值日期未取得，标 DATE_NOT_VERIFIED" % (legacy_nav_source, unit_nav),
        })
    else:
        actions.append({
            "action": "no_nav",
            "from": "products[0].unit_nav",
            "to": "x_extensions.market_data",
            "detail": "档案无 unit_nav；仅建立日期命名空间",
        })

    ext["market_data"] = market_data
    actions.append({
        "action": "set",
        "path": "x_extensions.market_data.holding_date",
        "detail": "holding_date=%s（取自原 report_date，仅表示持仓基准日，不是净值日期）" % report_date,
    })

    migration = {
        "from_version": dossier.get("skill_version") or "1.2.4",
        "to_version": "1.2.5",
        "migrated_at": market_data["last_updated_at"],
        "date_semantics": "holding_date / nav_date / publication_date / retrieval_date / last_updated_at",
        "unverified_nav_count": sum(1 for s in market_data["nav_snapshots"] if not s.get("nav_date")),
    }
    ext["market_data"]["migration"] = migration
    return out, {"status": "MIGRATED", "actions": actions,
                 "unverified_nav_count": migration["unverified_nav_count"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description="FLT 净值日期语义迁移")
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True, help="输出文件路径（不得覆盖源档案）")
    parser.add_argument("--timestamp", default=None)
    args = parser.parse_args(argv)

    src = Path(args.input)
    target = Path(args.out)
    if src.resolve() == target.resolve():
        print(json.dumps({"error": "输出路径不得与源档案相同"}, ensure_ascii=False), file=sys.stderr)
        return 2
    dossier = json.loads(src.read_text(encoding="utf-8"))
    migrated, result = migrate(dossier, args.timestamp)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(migrated, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result.update({
        "source_file": str(src),
        "target_file": str(target),
        "source_sha256": sha256(src),
        "target_sha256": sha256(target),
    })
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())