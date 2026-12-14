#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 资管载体清单聚合与一致性检查。

只做确定性统计：
- 载体总数 = 逐项清单去重后的数量；
- 管理人总数单独统计，不当作载体数；
- 法律形式分类数量由逐项清单重新聚合，不读取报告里的旧数字；
- 同一载体多个标签、同一管理人多个载体、未确认法律形式分别处理；
- 规则包是否存在按 RULE-PACK-INDEX.json 检查，但不替 AI 选择规则包。

用法：
    python scripts/check_carriers.py --dossier dossier.json --out carriers-check.json
    python scripts/check_carriers.py --register carriers.json --out carriers-check.json
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

RULE_INDEX = Path(__file__).resolve().parent.parent / "rule_packs" / "RULE-PACK-INDEX.json"


def norm(value):
    text = unicodedata.normalize("NFKC", str(value or "")).lower()
    return re.sub(r"[\s\-—_·•（）()\[\]【】“”\"'、，,。.:：/]+", "", text)


def check_register(register):
    items = register.get("items") if isinstance(register, dict) else None
    items = items if isinstance(items, list) else []
    summary = (register or {}).get("summary") or {}
    messages = []

    ids = Counter()
    identities = Counter()
    managers = set()
    categories = Counter()
    legal_forms = Counter()
    statuses = Counter()
    amount_total = 0.0
    amount_seen = False

    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            messages.append("第 %d 个载体不是对象，已跳过。" % (idx + 1))
            continue
        cid = str(item.get("carrier_id") or "").strip()
        if cid:
            ids[cid] += 1
        else:
            messages.append("第 %d 个载体缺少 carrier_id。" % (idx + 1))
        name = item.get("carrier_name_raw") or item.get("carrier_name") or ""
        manager = item.get("manager_name") or ""
        if manager:
            managers.add(norm(manager))
        if name and manager:
            identities[(norm(manager), norm(name))] += 1
        category = str(item.get("carrier_category") or "UNKNOWN").upper()
        categories[category] += 1
        legal_form = str(item.get("legal_form") or "UNKNOWN").upper()
        legal_forms[legal_form] += 1
        status = str(item.get("legal_form_status") or "UNKNOWN").upper()
        statuses[status] += 1
        amount = item.get("amount")
        if isinstance(amount, (int, float)) and not isinstance(amount, bool):
            amount_total += float(amount)
            amount_seen = True

    duplicates = [cid for cid, count in ids.items() if count > 1]
    duplicate_identities = ["%s / %s" % key for key, count in identities.items() if count > 1]
    if duplicates:
        messages.append("载体编号重复：%s。" % "、".join(duplicates))
    if duplicate_identities:
        messages.append("同一管理人+同一名称重复登记：%s。" % "；".join(duplicate_identities))

    total = len(items)
    if summary.get("carrier_total") is not None and int(summary["carrier_total"]) != total:
        messages.append("汇总载体总数 %s 与逐项清单 %d 不一致。" % (summary["carrier_total"], total))
    category_sum = sum(categories.values())
    if category_sum != total:
        messages.append("分类数量合计 %d 与载体总数 %d 不一致。" % (category_sum, total))
    for category, count in (summary.get("category_counts") or {}).items():
        if int(count) != categories.get(str(category).upper(), 0):
            messages.append("分类 %s 汇总 %s 与逐项 %d 不一致。" %
                            (category, count, categories.get(str(category).upper(), 0)))
    if summary.get("manager_total") is not None and int(summary["manager_total"]) != len(managers):
        messages.append("管理人总数汇总 %s 与去重后 %d 不一致。" %
                        (summary["manager_total"], len(managers)))
    if summary.get("manager_total") is not None and int(summary["manager_total"]) == total and len(managers) < total:
        messages.append("管理人数被当成载体数：%d 个载体只有 %d 个管理人。" % (total, len(managers)))
    if amount_seen and summary.get("total_amount") is not None:
        if abs(float(summary["total_amount"]) - amount_total) > 0.01:
            messages.append("载体金额合计 %s 与逐项合计 %.2f 不一致。" %
                            (summary["total_amount"], amount_total))

    pack_ids = set()
    try:
        index = json.loads(RULE_INDEX.read_text(encoding="utf-8"))
        pack_ids = {p.get("pack_id") for p in (index.get("packs") or []) if p.get("pack_id")}
    except (OSError, json.JSONDecodeError):
        messages.append("规则包索引不可读取，未执行规则包存在性检查。")
    missing_packs = []
    for item in items:
        if not isinstance(item, dict):
            continue
        for pack in item.get("rule_packs") or []:
            if pack_ids and pack not in pack_ids:
                missing_packs.append("%s（%s）" % (pack, item.get("carrier_id") or "?"))
    if missing_packs:
        messages.append("引用不存在的规则包：%s。" % "、".join(sorted(set(missing_packs))))

    result = {
        "carrier_total": total,
        "manager_total": len(managers),
        "category_counts": dict(sorted(categories.items())),
        "legal_form_counts": dict(sorted(legal_forms.items())),
        "legal_form_status_counts": dict(sorted(statuses.items())),
        "duplicate_carrier_ids": duplicates,
        "duplicate_identities": duplicate_identities,
        "amount_total": round(amount_total, 2) if amount_seen else None,
        "rule_pack_count": len(pack_ids),
        "missing_rule_packs": sorted(set(missing_packs)),
        "consistency": "PASS" if not messages else "FAIL",
        "messages": messages,
    }
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="FLT 载体清单聚合与一致性检查")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dossier")
    group.add_argument("--register")
    parser.add_argument("--out")
    args = parser.parse_args(argv)

    data = json.loads(Path(args.dossier or args.register).read_text(encoding="utf-8"))
    register = ((data.get("x_extensions") or {}).get("carriers") or {}) if args.dossier else data
    result = check_register(register)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["consistency"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())