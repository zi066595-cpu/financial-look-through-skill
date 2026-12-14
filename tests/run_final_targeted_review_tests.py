#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT-V124-FINAL-TARGETED-REVIEW-01 定点复核测试。

覆盖四类问题：
  T1 覆盖率：分母为 0 / 缺失时不得输出 100%，不得当 0；
  T2 费用：计费基数不同不得直接相加，金额须复算；
  T3 调用链：classify()/node_pack()/build_trace() 仍是审计器入口，脚本无调用；
  T4 文档：规范文本与校验器口径一致。

运行：python tests/run_final_targeted_review_tests.py
输出：tests/final-targeted-review-report.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flt_core as core  # noqa: E402
import classify_product  # noqa: E402
import route_rules  # noqa: E402

checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "result": "PASS" if ok else "FAIL", "detail": detail})


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


# ---------------------------------------------------------------- T1 覆盖率

EMPTY = {
    "dossier_id": "T1-EMPTY", "subject_product_id": "P1", "mode": "full",
    "products": [{"product_id": "P1", "product_name": "T", "disclosure_scope": "FULL_PORTFOLIO"}],
    "assets": [], "category_assets": [], "liabilities": [],
}
cov = core.compute_coverage(EMPTY)
ratios = {k: cov.get(k) for k in
          ("identified_ratio", "penetrated_ratio", "identified_unresolved_ratio",
           "unpenetrable_ratio", "undisclosed_ratio", "unidentified_ratio")}
check("T1-1 零分母不输出任何比例", all(v is None for v in ratios.values()), str(ratios))
check("T1-2 零分母不输出 100%", all(v != 1.0 for v in ratios.values()), str(ratios))

res = core.run_all_checks(EMPTY, ".", False)
check("T1-3 空档案被门禁拦截", res["summary"]["gate"] == "FAILED", res["summary"]["gate"])

# 分母缺失（scope=TOP10 且未披露总额）同样不得给比例
TOP10 = dict(EMPTY, dossier_id="T1-TOP10",
             products=[{"product_id": "P1", "product_name": "T", "disclosure_scope": "TOP10"}])
cov2 = core.compute_coverage(TOP10)
check("T1-4 分母缺失时比例为 null",
      cov2.get("penetrated_ratio") is None and cov2.get("identified_ratio") is None,
      str({k: cov2.get(k) for k in ("denominator_basis", "penetrated_ratio")}))

# V44：0/0 却声明 COMPUTED + ratio=1.0 必须被拦
LAYER_BASE = {
    "statistics_level": "金额", "numerator_definition": "已识别金额",
    "denominator_definition": "产品总资产", "denominator_basis": "PRODUCT_TOTAL_ASSETS",
    "amount_basis": "市值", "as_of_date": "2026-09-30", "overlap_declared": False,
}
bad_layer = dict(LAYER_BASE, layer_id="L1_PRODUCT_ASSETS", numerator=0, denominator=0,
                 ratio=1.0, ratio_status="COMPUTED")
rest = [dict(LAYER_BASE, layer_id=layer_id, ratio_status="NOT_QUANTIFIABLE",
             not_quantifiable_reasons=["测试用：底层未披露"])
        for layer_id in ("L2_UNDERLYING_DISCLOSURE", "L3_ISSUER_IDENTIFICATION",
                         "L4_ECONOMIC_EXPOSURE")]
bad_dossier = dict(EMPTY, dossier_id="T1-V44",
                   x_extensions={"semantics": {"coverage_layers": [bad_layer] + rest}})
f44, r44, _m, _d = core.check_v44(bad_dossier)
codes = {x.get("code") for x in f44}
check("T1-5 V44 拦截 0/0 声明可计算", "F050_RATIO_INPUT" in codes, ",".join(sorted(codes)))
check("T1-6 V44 判定为 FAIL", r44 == "FAIL", r44)

# 不可计算却填 ratio 也必须被拦
forced = dict(bad_layer, ratio=0.42, ratio_status="NOT_QUANTIFIABLE",
              not_quantifiable_reasons=["测试"])
f44b, _r, _m, _d = core.check_v44(dict(bad_dossier,
                                       x_extensions={"semantics": {"coverage_layers": [forced] + rest}}))
check("T1-7 V44 拦截不可计算却填比例",
      "F050_FORCED_RATIO" in {x.get("code") for x in f44b},
      ",".join(sorted({x.get("code") for x in f44b})))

# ---------------------------------------------------------------- T2 费用

NAV = 378771708.29
B_NAV = 73734013.11
fixed = 0.0015 * NAV
custody = 0.0002 * NAV
sales = 0.0025 * B_NAV
total = fixed + custody + sales
check("T2-1 固定管理费复算", abs(fixed - 568157.56) < 0.01, "%.2f" % fixed)
check("T2-2 托管费复算", abs(custody - 75754.34) < 0.01, "%.2f" % custody)
check("T2-3 B 类销售服务费复算", abs(sales - 184335.03) < 0.01, "%.2f" % sales)
check("T2-4 年化合计复算", abs(total - 828246.93) < 0.01, "%.2f" % total)
product_burden = total / NAV
check("T2-5 产品整体负担 0.2187%", abs(product_burden - 0.002187) < 5e-6, "%.6f" % product_burden)
check("T2-6 B 类合计 0.42% ≠ 产品整体口径",
      abs((0.0017 + 0.0025) - product_burden) > 0.001,
      "B=0.004200 vs 产品=%.6f" % product_burden)
period_fee = 0.0042 * 92 / 365
check("T2-7 期间费用折算", abs(period_fee - 0.0010586) < 1e-5, "%.6f" % period_fee)

fee_ref = read("references/fee-and-terms.md")
check("T2-8 文档记录三种计提基数",
      "产品资产净值" in fee_ref and "该类份额资产净值" in fee_ref)
check("T2-9 文档不再出现“产品层 0.42%”", "产品层 0.42%" not in fee_ref)
check("T2-10 文档禁止基数不同直接相加",
      "不同基数的费率不得直接相加" in fee_ref or "基数不同的费率不得直接相加" in fee_ref)
check("T2-11 文档记录净值为费后口径", "费后" in fee_ref and "不得再用 1.23% 减 0.42%" in fee_ref)
check("T2-12 文档含多份额对账规则", "多份额对账" in fee_ref or "多份额产品" in fee_ref)
check("T2-13 文档保留未解释残差状态", "UNEXPLAINED" in fee_ref)
check("T2-14 A 类费率未被当作 0", "不得按 0 处理" in fee_ref)

# ---------------------------------------------------------------- T3 调用链

REMOVED = (classify_product.DecisionRemovedError, route_rules.DecisionRemovedError)
for fn, label in ((classify_product.classify, "classify()"),
                  (route_rules.node_pack, "node_pack()"),
                  (route_rules.build_trace, "build_trace()")):
    try:
        fn({"node_type": "TRUST"})
        check("T3 %s 已停用" % label, False, "仍可调用")
    except REMOVED:
        check("T3 %s 已停用" % label, True, "DecisionRemovedError")

check("T3 审计入口存在",
      all(callable(getattr(classify_product, n, None)) for n in ("audit_product", "audit_dossier"))
      and all(callable(getattr(route_rules, n, None)) for n in ("audit_selection", "load_pack")),
      "audit_product/audit_dossier/audit_selection/load_pack")

# 生产脚本不得调用三个决策入口（用 AST 只统计真实 Call，忽略文档字符串与函数定义）
import ast  # noqa: E402

DECISION_NAMES = {"classify", "node_pack", "build_trace"}
calls = []
for p in (ROOT / "scripts").glob("*.py"):
    try:
        tree = ast.parse(p.read_text(encoding="utf-8", errors="ignore"))
    except SyntaxError:
        continue
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else None)
        if name in DECISION_NAMES:
            calls.append("%s:%d(%s)" % (p.name, node.lineno, name))
check("T3 生产脚本无决策入口调用", not calls, ",".join(calls[:5]))

dyn = []
for p in (ROOT / "scripts").glob("*.py"):
    text = p.read_text(encoding="utf-8", errors="ignore")
    for name in ("classify", "node_pack", "build_trace"):
        if re.search(r"getattr\([^)]*['\"]%s['\"]" % name, text) or re.search(
                r"importlib[^\n]*%s" % name, text):
            dyn.append("%s:%s" % (p.name, name))
check("T3 无动态导入决策入口", not dyn, ",".join(dyn))

# AI 写入决策后，档案处理链路仍可用：审计 + 覆盖率 + 报告
AI_DOSSIER = {
    "dossier_id": "T3-AI", "subject_product_id": "P1", "mode": "full",
    "schema_version": "1.2", "skill_version": core.VERSION, "as_of_date": "2026-09-30",
    "producer": {"agent": "test"}, "entities": [], "relationships": [],
    "products": [{"product_id": "P1", "product_name": "T", "product_type_l1": "BANK_WEALTH",
                  "product_type_l2": "FIXED_INCOME", "classification_status": "CONFIRMED",
                  "classification_basis": "测试", "classification_evidence": ["EV-1"],
                  "selected_rule_pack": "BANK_WEALTH_RULES",
                  "disclosure_scope": "FULL_PORTFOLIO", "net_assets": 100.0}],
    "assets": [{"asset_id": "A1", "product_id": "P1", "asset_name": "债券", "asset_type": "BOND",
                "amount": 100.0, "amount_basis": "市值", "as_of_date": "2026-09-30",
                "evidence_ids": ["EV-1"]}],
    "category_assets": [], "liabilities": [],
}
cov3 = core.compute_coverage(AI_DOSSIER)
check("T3 AI 决策档案可算覆盖率", cov3.get("denominator_basis") in
      ("DISCLOSED_PORTFOLIO", "PRODUCT_NET_ASSETS", "PRODUCT_TOTAL_ASSETS"),
      str(cov3.get("denominator_basis")))
rep = core.build_report(AI_DOSSIER, core.run_all_checks(AI_DOSSIER, ".", False))
check("T3 AI 决策档案可生成报告", isinstance(rep, dict) and bool(rep), "build_report")

# ---------------------------------------------------------------- T4 文档一致

covdoc = read("references/coverage-semantics.md")
BAD = '"numerator": 0, "denominator": 0, "pct": 1.0'
idx_bad = covdoc.find(BAD)
idx_err = covdoc.find("### 6.2 错误示例")
check("T4-1 0/0=100% 只出现在“错误示例”段",
      idx_bad == -1 or (idx_err != -1 and idx_bad > idx_err),
      "bad@%d err@%d" % (idx_bad, idx_err))
check("T4-1b 规范明确禁止该写法", "错在四处" in covdoc and "全为 `null`" in covdoc)
check("T4-2 规范写入分母为零规则", "分母为零或缺失" in covdoc)
check("T4-3 规范区分总体与子集", "总体覆盖率" in covdoc and "子集覆盖率" in covdoc)
check("T4-4 规范说明 L4 可量化≠已穿透", "可量化 ≠ 已穿透" in covdoc)
check("T4-5 规范说明经济敞口分母二选一", "净资产或总资产" in covdoc)
check("T4-6 规范与校验器同口径", "F050_RATIO_INPUT" in covdoc and "F050_FORCED_RATIO" in covdoc)

skill = read("SKILL.md")
check("T4-7 SKILL 写入零分母硬规则", "分母为 0 或缺失时不得输出 100%" in skill)
check("T4-8 SKILL 写入集中度≠覆盖率", "集中度不是覆盖率" in skill)
check("T4-9 SKILL 写入计提基数规则", "计提基数是必查项" in skill)

passed = sum(1 for c in checks if c["result"] == "PASS")
report = {
    "suite": "final_targeted_review",
    "task": "FLT-V124-FINAL-TARGETED-REVIEW-01",
    "total": len(checks),
    "passed": passed,
    "failed": len(checks) - passed,
    "checks": checks,
}
(ROOT / "tests" / "final-targeted-review-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: report[k] for k in ("total", "passed", "failed")}, ensure_ascii=False))
for c in checks:
    if c["result"] != "PASS":
        print("  FAIL %s | %s" % (c["name"], c["detail"]))
raise SystemExit(0 if report["failed"] == 0 else 1)