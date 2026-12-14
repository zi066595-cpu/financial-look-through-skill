#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT v1.2.5 费用确定性计算器（不判断产品结构，不替代 AI 选择分析路径）。

输入是 AI 已核对并写入档案的费用结构（x_extensions.fees），本工具只做：
- 数据类型、枚举、计费基数与日期校验；
- 分项金额复算（基数 × 费率）；
- 时点折算费率、期间实际费用率、期间实际费用金额的分别输出；
- 分摊方式未验证时，只输出条件性份额负担，不输出“已核实实际费用”；
- 费前/费后收益率口径保护，阻止对费后收益率重复扣费；
- 全口径费用无法取得底层数据时输出 NOT_COMPUTABLE。

用法：
    python scripts/calc_fees.py --dossier dossier.json --out fees-calc.json
    python scripts/calc_fees.py --spec fees.json --out fees-calc.json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ALLOWED_BASES = {
    "PRODUCT_NET_ASSETS", "CLASS_NET_ASSETS", "PRODUCT_TOTAL_ASSETS",
    "HOLDING_MARKET_VALUE", "OTHER_DISCLOSED_BASIS",
}
ALLOWED_STATUS = {
    "DISCLOSED", "NOT_DISCLOSED", "NOT_RETRIEVED", "CALCULATED_FROM_UNDERLYING",
    "INDUSTRY_ESTIMATE", "UNCONFIRMABLE", "NOT_VERIFIED", "NOT_COMPUTABLE",
}
UNKNOWN_STATUS = {"NOT_DISCLOSED", "NOT_RETRIEVED", "NOT_VERIFIED", "UNCONFIRMABLE", "NOT_COMPUTABLE"}
ALLOCATION_STATUS = {"VERIFIED", "NOT_VERIFIED", "NOT_DISCLOSED", "CONDITIONAL"}
DAY_COUNT = {"ACT/365": 365.0, "ACT/360": 360.0, "ACT/366": 366.0, "30/360": 360.0}


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _date(value):
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        return None


def _days(start, end, convention=None):
    a, b = _date(start), _date(end)
    if not a or not b:
        return None
    days = (b - a).days
    if str(convention or "").upper() in ("INCLUSIVE", "CALENDAR_DAYS_INCLUSIVE", "ACT/ACT_INCLUSIVE"):
        days += 1
    return days


def _item_label(item, fallback):
    return str(item.get("item") or item.get("item_id") or item.get("carrier") or fallback)


def _round(value, digits=10):
    return None if value is None else round(float(value), digits)


def compute_fees(fees, net_assets=None):
    """按档案费用结构计算；返回结构固定，状态与数值分开。"""
    warnings = []
    result = {
        "status": "COMPUTED",
        "contract_nominal": {"product_level": [], "class_level": [], "notes": []},
        "point_in_time": {
            "as_of": None, "items": [], "known_amount_total_per_year": None,
            "product_level_burden_pct": None, "status": "NOT_COMPUTABLE",
        },
        "period_actual": {
            "status": "NOT_COMPUTABLE", "period_start": None, "period_end": None,
            "days": None, "actual_expense_amount": None, "average_net_assets": None,
            "period_expense_ratio": None, "basis_used": None, "day_count_convention": None,
        },
        "class_conditional": {},
        "total_expense_ratio": {"value": None, "status": "NOT_COMPUTABLE", "reason": None},
        "yield_analysis": {},
        "warnings": warnings,
    }
    if not isinstance(fees, dict) or not fees:
        result["status"] = "NOT_COMPUTABLE"
        warnings.append("未提供费用结构，无法计算。")
        return result

    point = fees.get("point_in_time") or {}
    product_net_assets = _num(point.get("product_net_assets")) or _num(net_assets)

    # 1. 合同名义费率：按基数分组，不跨基数相加。
    grouped = {}
    for group in ("product_level", "class_level"):
        for idx, item in enumerate(fees.get(group) or []):
            if not isinstance(item, dict):
                continue
            label = _item_label(item, "%s[%d]" % (group, idx))
            rate = _num(item.get("rate"))
            basis = str(item.get("rate_basis") or "").upper()
            status = str(item.get("status") or "").upper()
            row = {
                "item": label, "rate": rate, "rate_basis": basis or None,
                "share_class": item.get("share_class"),
                "status": status or None,
            }
            if rate is None:
                warnings.append("费用项 %s 没有名义费率。" % label)
                continue
            if basis not in ALLOWED_BASES:
                warnings.append("费用项 %s 的计费基数 %s 非法或缺失。" % (label, basis or "空"))
                result["status"] = "PARTIAL"
                continue
            if status and status not in ALLOWED_STATUS:
                warnings.append("费用项 %s 的状态 %s 非法。" % (label, status))
            item_group = "product_level" if group == "product_level" else "class_level"
            result["contract_nominal"][item_group].append(row)
            if item_group == "product_level":
                grouped.setdefault(basis, []).append(rate)
            else:
                key = (basis, item.get("share_class") or "UNSPECIFIED")
                grouped.setdefault(key, []).append(rate)

    for key, rates in grouped.items():
        if isinstance(key, tuple):
            result["contract_nominal"]["notes"].append(
                "%s / %s 类名义费率合计 %.6f（仅同类基数、同份额类别可加总）" %
                (key[0], key[1], sum(rates)))
        else:
            result["contract_nominal"]["notes"].append(
                "%s 口径产品层名义费率合计 %.6f（仅同一基数可加总）" % (key, sum(rates)))

    # 2. 时点折算：逐项 基数 × 费率，或使用档案已给年化金额。
    point_items = []
    total = 0.0
    has_amount = False
    for idx, item in enumerate(point.get("items") or []):
        if not isinstance(item, dict):
            continue
        label = _item_label(item, "items[%d]" % idx)
        base = _num(item.get("base_amount"))
        rate = _num(item.get("rate"))
        annual = _num(item.get("annual_amount"))
        if annual is None and base is not None and rate is not None:
            annual = base * rate
        if annual is None:
            warnings.append("时点费用项 %s 缺少基数或金额，未计入合计。" % label)
            continue
        if base is not None and rate is not None and abs(base * rate - annual) > max(0.02, abs(annual) * 1e-6):
            warnings.append("时点费用项 %s 复算不符：%.2f × %.8f = %.2f，档案写 %.2f。" %
                            (label, base, rate, base * rate, annual))
            result["status"] = "PARTIAL"
        point_items.append({
            "item": label, "base_amount": base, "rate": rate,
            "annual_amount": round(annual, 2),
        })
        total += annual
        has_amount = True
    result["point_in_time"]["as_of"] = point.get("as_of")
    result["point_in_time"]["items"] = point_items
    if has_amount:
        result["point_in_time"]["known_amount_total_per_year"] = round(total, 2)
        result["point_in_time"]["status"] = "COMPUTED"
        if product_net_assets:
            result["point_in_time"]["product_level_burden_pct"] = _round(total / product_net_assets)
        else:
            warnings.append("缺少产品净资产，无法计算产品整体时点折算费率。")
            result["point_in_time"]["status"] = "PARTIAL"

    # 3. 期间实际费用：优先每日计提基数，其次平均净资产 + 实际金额。
    period = fees.get("period_actual") or {}
    period_out = result["period_actual"]
    if period:
        period_out["period_start"] = period.get("period_start")
        period_out["period_end"] = period.get("period_end")
        period_out["days"] = _days(period.get("period_start"), period.get("period_end"),
                                   period.get("day_count_convention"))
        period_out["basis_used"] = period.get("basis_used")
        period_out["day_count_convention"] = period.get("day_count_convention") or "EXCLUSIVE_DATE_DIFF"
        daily = period.get("daily_bases") or []
        day_count = DAY_COUNT.get(str(period.get("day_count_basis") or "ACT/365"), 365.0)
        actual = _num(period.get("actual_expense_amount"))
        average = _num(period.get("average_net_assets"))
        if daily:
            computed = 0.0
            complete = True
            for idx, row in enumerate(daily):
                base = _num((row or {}).get("base_amount"))
                rate = _num((row or {}).get("rate"))
                if base is None or rate is None:
                    complete = False
                    continue
                computed += base * rate / day_count
            if complete:
                actual = computed
                period_out["actual_expense_amount"] = round(actual, 2)
                period_out["basis_used"] = "DAILY_ACCRUAL"
                result["contract_nominal"]["notes"].append(
                    "期间实际费用按每日计提基数复算，day_count=%s。" % period.get("day_count_basis"))
            else:
                warnings.append("每日计提基数不完整，期间实际费用未计算。")
                period_out["status"] = "PARTIAL"
        elif actual is not None:
            period_out["actual_expense_amount"] = round(actual, 2)
        if average is not None:
            period_out["average_net_assets"] = average
        if actual is not None and average:
            period_out["period_expense_ratio"] = _round(actual / average)
            period_out["status"] = "COMPUTED"
        elif period.get("status") == "COMPUTED":
            warnings.append("期间实际费用标记为已计算，但缺少每日基数或平均净资产，不能成立。")
            period_out["status"] = "NOT_COMPUTABLE"
        elif period_out["status"] != "PARTIAL":
            period_out["status"] = "NOT_COMPUTABLE"
        if period.get("basis_used") in ("PERIOD_END_NET_ASSETS", "PERIOD_END_SHARE_RATIO"):
            warnings.append("期间实际费用使用了期末基数 %s；期末值不能代表期间平均。" %
                            period.get("basis_used"))
            period_out["status"] = "NOT_COMPUTABLE"
            period_out["actual_expense_amount"] = None
            period_out["period_expense_ratio"] = None

    # 4. 份额条件性负担：仅在分摊假设成立时展示，不称为已核实。
    allocation = fees.get("allocation") or {}
    allocation_status = str(allocation.get("method_status") or "NOT_VERIFIED").upper()
    if allocation_status not in ALLOCATION_STATUS:
        warnings.append("分摊状态 %s 非法，按 NOT_VERIFIED 处理。" % allocation_status)
        allocation_status = "NOT_VERIFIED"
    if allocation_status != "VERIFIED":
        warnings.append("共同费用分摊方式 %s；份额层费用负担只能作为条件性折算，"
                        "不得称为已核实实际费用。" % allocation_status)
    product_rates_by_basis = {}
    for row in result["contract_nominal"]["product_level"]:
        product_rates_by_basis.setdefault(row["rate_basis"], 0.0)
        product_rates_by_basis[row["rate_basis"]] += row["rate"] or 0.0
    if len(product_rates_by_basis) > 1:
        warnings.append("产品层费用存在多个计费基数，不能合并成一个“产品整体费率”。")
    for row in result["contract_nominal"]["class_level"]:
        share_class = row.get("share_class") or "UNSPECIFIED"
        entry = result["class_conditional"].setdefault(share_class, {
            "class_specific_rates": [], "conditional_nominal_rate": None,
            "status": "CONDITIONAL_ON_ALLOCATION_ASSUMPTION" if allocation_status != "VERIFIED" else "VERIFIED",
        })
        entry["class_specific_rates"].append({
            "item": row["item"], "rate": row["rate"], "rate_basis": row["rate_basis"],
        })
    for share_class, entry in result["class_conditional"].items():
        if len(product_rates_by_basis) == 1:
            product_rate = sum(product_rates_by_basis.values())
            class_rate = sum(r["rate"] for r in entry["class_specific_rates"] if r["rate"])
            entry["conditional_nominal_rate"] = _round(product_rate + class_rate)
            entry["assumption"] = "共同费用按份额净值同比例承担（未核实）"
        else:
            warnings.append("%s 类无法给出单一条件性费率：产品层费用基数不唯一。" % share_class)

    # 5. 全口径费用率：底层未知即 NOT_COMPUTABLE。
    underlying = fees.get("underlying_level") or []
    unknown_underlying = [
        _item_label(u, "underlying[%d]" % i) for i, u in enumerate(underlying)
        if str((u or {}).get("status") or "").upper() in UNKNOWN_STATUS
    ]
    estimated_underlying = [
        _item_label(u, "underlying[%d]" % i) for i, u in enumerate(underlying)
        if str((u or {}).get("status") or "").upper() == "INDUSTRY_ESTIMATE"
    ]
    total_cfg = fees.get("total_expense_ratio") or {}
    if unknown_underlying:
        result["total_expense_ratio"]["status"] = "NOT_COMPUTABLE"
        result["total_expense_ratio"]["reason"] = "底层费用未知：%s" % "、".join(unknown_underlying)
    elif estimated_underlying:
        result["total_expense_ratio"]["status"] = "ESTIMATED"
        result["total_expense_ratio"]["reason"] = "含行业估算：%s" % "、".join(estimated_underlying)
    elif total_cfg.get("value") is not None:
        result["total_expense_ratio"]["value"] = total_cfg.get("value")
        result["total_expense_ratio"]["status"] = "COMPUTED"
    else:
        result["total_expense_ratio"]["status"] = "NOT_COMPUTABLE"
        result["total_expense_ratio"]["reason"] = "档案未提供可复算的全口径费用数据"

    # 6. 收益率口径保护。
    y = fees.get("yield_analysis") or {}
    if y:
        ytype = str(y.get("yield_type") or "UNKNOWN").upper()
        out = {
            "disclosed_yield": y.get("disclosed_yield"),
            "yield_type": ytype,
            "period_start": y.get("period_start"),
            "period_end": y.get("period_end"),
            "days": y.get("days"),
            "share_class": y.get("share_class"),
            "net_yield_after_fee": None,
            "fee_before_estimate": None,
            "status": "DISCLOSED_AS_IS",
        }
        if ytype == "AFTER_FEES":
            out["double_deduction_guard"] = {
                "applied": True,
                "rule": "已披露费后收益率不得再次扣减管理费、托管费、销售服务费",
            }
            if y.get("net_yield_after_fee") is not None:
                warnings.append("费后收益率被再次扣费，已拒绝采用该净收益率。")
                result["status"] = "PARTIAL"
        elif ytype == "BEFORE_FEES":
            if result["point_in_time"]["product_level_burden_pct"] is None:
                out["status"] = "NOT_COMPUTABLE"
                warnings.append("费前收益率无法还原为费后：缺少产品整体费用负担。")
            else:
                out["net_yield_after_fee"] = _round(
                    float(y.get("disclosed_yield") or 0) - result["point_in_time"]["product_level_burden_pct"])
                out["status"] = "ESTIMATED"
                warnings.append("费后收益率为估算值：以产品整体时点折算费率扣减，未使用期间实际费用。")
        else:
            out["status"] = "YIELD_BASIS_UNKNOWN"
            warnings.append("收益率费前/费后口径未核实，未进行任何费用扣减或净收益比较。")
        result["yield_analysis"] = out

    if result["status"] == "COMPUTED" and any("复算不符" in w or "非法" in w for w in warnings):
        result["status"] = "PARTIAL"
    return result


def load_input(args):
    path = Path(args.dossier or args.spec)
    data = json.loads(path.read_text(encoding="utf-8"))
    if args.dossier:
        product = (data.get("products") or [{}])[0]
        fees = ((data.get("x_extensions") or {}).get("fees") or {})
        return fees, product.get("net_assets")
    return data, data.get("product_net_assets")


def main(argv=None):
    parser = argparse.ArgumentParser(description="FLT 费用确定性计算器")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dossier", help="dossier.json 路径")
    group.add_argument("--spec", help="独立费用结构 JSON 路径")
    parser.add_argument("--out", help="输出 JSON 路径")
    args = parser.parse_args(argv)

    fees, net_assets = load_input(args)
    result = compute_fees(fees, net_assets)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["status"] in ("COMPUTED", "PARTIAL") else 1


if __name__ == "__main__":
    sys.exit(main())