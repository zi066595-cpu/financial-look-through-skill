#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""V29–V38 金融语义规则测试（v1.2.1-FINANCIAL-SEMANTICS-REPAIR）

覆盖：会计口径、金额精度、持仓状态、载体份额、关系边、证据指针、报告一致性、
敞口/分区分离、重复计量、向后兼容、幂等性。
用法：python tests/run_semantics_tests.py
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import flt_core as core  # noqa: E402

# 语义测试依赖一份历史调查归档。安装包不内置该归档（约 10MB），
# 因此按以下顺序查找：环境变量 FLT_SEMANTICS_ARCHIVE、包内夹具目录、
# 项目根同级目录。均不存在时明确跳过，不把缺少夹具伪装成通过。
_candidates = []
if os.environ.get("FLT_SEMANTICS_ARCHIVE"):
    _candidates.append(Path(os.environ["FLT_SEMANTICS_ARCHIVE"]))
_candidates.extend([
    TESTS / "fixtures" / "AI-INVESTIGATION-ARCHIVE",
    ROOT.parent / "AI-INVESTIGATION-ARCHIVE",
])
REPAIRED = next((p for p in _candidates if p.is_dir()), None)

_corrected_candidates = []
if os.environ.get("FLT_SEMANTICS_ARCHIVE_CORRECTED"):
    _corrected_candidates.append(Path(os.environ["FLT_SEMANTICS_ARCHIVE_CORRECTED"]))
_corrected_candidates.extend([
    TESTS / "fixtures" / "AI-INVESTIGATION-ARCHIVE-corrected",
    ROOT.parent / "AI-INVESTIGATION-ARCHIVE-corrected",
])
CORRECTED = next((p for p in _corrected_candidates if p.is_dir()), None)

if REPAIRED is None or CORRECTED is None:
    print("SKIP run_semantics_tests：未找到语义测试归档（repaired/corrected），"
          "请设置 FLT_SEMANTICS_ARCHIVE 与 FLT_SEMANTICS_ARCHIVE_CORRECTED。")
    raise SystemExit(0)
LEGACY = TESTS / "fixtures" / "case-001-nested-trust.json"

base = json.loads((REPAIRED / "01_原始资料" / "dossier.json").read_text(encoding="utf-8"))
root_dir = str(REPAIRED)
records = []


def case(cid, purpose, fn):
    ok, detail = fn()
    records.append({"id": cid, "purpose": purpose, "ok": bool(ok), "detail": detail})


def mutated(fn):
    d = copy.deepcopy(base)
    fn(d)
    return d


def result_of(dossier, code, root=None):
    res = core.run_all_checks(dossier, root=root)
    for v in res["verifications"]:
        if v["check_code"] == code:
            return v
    raise AssertionError("no check " + code)


def s01():
    v = result_of(base, "V29", root_dir)
    return v["result"] == "PASS", v["result"]


def s02():
    def m(d):
        d["products"][0]["total_assets_detail"]["amount_type"] = "OTHER_DISCLOSED_AMOUNT"
    v = result_of(mutated(m), "V29", root_dir)
    return v["result"] == "FAIL" and any(f["code"] == "F035" for f in v["findings"]), v["result"]


def s03():
    def m(d):
        d["products"][0]["total_assets_detail"].pop("precision_records")
    v = result_of(mutated(m), "V29", root_dir)
    return v["result"] == "FAIL", v["result"]


def s04():
    def m(d):
        d["products"][0]["total_liabilities_detail"]["confidence_status"] = "DISCLOSED"
        d["products"][0]["total_liabilities_detail"].pop("liability_status", None)
    v = result_of(mutated(m), "V29", root_dir)
    return v["result"] == "FAIL", v["result"]


def s05():
    def m(d):
        d["coverage"]["denominator_basis"] = "PRODUCT_NET_ASSETS"
        d["coverage"]["undisclosed_amount"] = 110107028.50
    v = result_of(mutated(m), "V30", root_dir)
    return v["result"] == "FAIL", v["result"]


def s06():
    def m(d):
        for a in d["assets"]:
            a.pop("holding_status", None)
    v = result_of(mutated(m), "V32", root_dir)
    return v["result"] == "FAIL", v["result"]


def s07():
    def m(d):
        for a in d["assets"]:
            if a["asset_id"] == "AST-0011":
                a["x_extensions"]["partition_eligible"] = True
    v = result_of(mutated(m), "V32", root_dir)
    res = core.run_all_checks(mutated(m), root=root_dir)
    return (v["result"] == "PASS" and res["coverage"]["known_amount"] > 176361281.31), \
        "known=%.2f" % res["coverage"]["known_amount"]


def s08():
    def m(d):
        for a in d["assets"]:
            if a["asset_id"] == "AST-0011":
                a["holding_status"] = "DISCLOSED_REFERENCE_ONLY"
        for r in d["risks"]:
            if r["risk_id"] == "RSK-0010":
                r["exposure_asset_ids"] = ["AST-0011"]
    v = result_of(mutated(m), "V32", root_dir)
    return v["result"] == "FAIL", v["result"]


def s09():
    def m(d):
        for a in d["assets"]:
            if a["asset_id"] == "AST-0001":
                a["parent_ownership_share"] = None
                a["share_status"] = "SHARE_UNAVAILABLE"
                d["assets"].append({
                    "asset_id": "AST-9001", "asset_name_raw": "底层贷款", "asset_class": "D02",
                    "node_type": "LOAN", "parent_product_id": "PRD-0001",
                    "amount": 25000000.0, "amount_unit": "YUAN", "currency": "CNY",
                    "ratio": None, "report_date": "2026-06-30",
                    "look_through_status": "IDENTIFIED", "evidence_ids": ["EV-0005"],
                })
                d["relationships"].append({
                    "relationship_id": "REL-9001", "relation_type": "INVESTS_IN",
                    "from_node": "AST-0001", "to_node": "AST-9001",
                    "from_node_type": "TRUST", "to_node_type": "LOAN",
                    "amount": 25000000.0, "evidence_ids": ["EV-0005"], "status": "PARTIAL",
                })
    v = result_of(mutated(m), "V33", root_dir)
    return v["result"] == "FAIL", v["result"]


def s10():
    def m(d):
        d["relationships"] = [r for r in d["relationships"]
                              if not (r["from_node"] == "AST-0001" and r["relation_type"] == "OWED_BY")]
    v = result_of(mutated(m), "V34", root_dir)
    return v["result"] == "FAIL" and any("LOOKTHROUGH_RELATION_INCOMPLETE" in f["message"]
                                         for f in v["findings"]), v["result"]


def s11():
    def m(d):
        for r in d["relationships"]:
            if r["relation_type"] == "OWED_BY":
                r["to_node"] = "ENT-0013"  # ISSUER，不是 DEBTOR
                break
    v = result_of(mutated(m), "V34", root_dir)
    return v["result"] == "FAIL", v["result"]


def s12():
    def m(d):
        for e in d["evidence"]:
            if e["evidence_id"] == "EV-0009":
                e["related_asset_id"] = "AST-0010"
    v = result_of(mutated(m), "V35", root_dir)
    return v["result"] == "FAIL", v["result"]


def s13():
    def m(d):
        p = Path(root_dir) / "04_调查报告" / "report.md"
        text = p.read_text(encoding="utf-8")
        p.write_text(text.replace("126,588,938.68", "99,999,999.99"), encoding="utf-8")
    m({})
    v = result_of(base, "V36", root_dir)
    # 报告文本被改但快照未变 → 快照仍匹配；因此再用数据侧改动验证
    def m2(d):
        d["products"][0]["total_liabilities"] = 126588938.68 + 1
    v2 = result_of(mutated(m2), "V36", root_dir)
    return v2["result"] == "FAIL", "text_change=%s data_change=%s" % (v["result"], v2["result"])


def s14():
    def m(d):
        for r in d["risks"]:
            if r["risk_id"] == "RSK-0004":
                r["x_extensions"].pop("partition_reuse_declared", None)
    v = result_of(mutated(m), "V37", root_dir)
    return v["result"] == "FAIL", v["result"]


def s15():
    def m(d):
        d["assets"].append({
            "asset_id": "AST-9002", "asset_name_raw": "兴合J472底层信托贷款", "asset_class": "D02",
            "node_type": "LOAN", "parent_product_id": "PRD-0001",
            "amount": 25000000.0, "amount_unit": "YUAN", "currency": "CNY",
            "ratio": None, "report_date": "2026-06-30",
            "look_through_status": "IDENTIFIED", "evidence_ids": ["EV-0005"],
        })
        d["relationships"].append({
            "relationship_id": "REL-9002", "relation_type": "INVESTS_IN",
            "from_node": "AST-0001", "to_node": "AST-9002",
            "from_node_type": "TRUST", "to_node_type": "LOAN",
            "amount": 25000000.0, "evidence_ids": ["EV-0005"], "status": "PARTIAL",
        })
        for r in d["risks"]:
            if r["risk_id"] == "RSK-0010":
                r["exposure_asset_ids"] = ["AST-0001", "AST-9002"]
    v = result_of(mutated(m), "V38", root_dir)
    return v["result"] == "FAIL", v["result"]


def s16():
    legacy = json.loads(LEGACY.read_text(encoding="utf-8"))
    v = result_of(legacy, "V29")
    return v["result"] == "NOT_APPLICABLE", v["result"]


def s17():
    first = (REPAIRED / "01_原始资料" / "dossier.json").read_bytes()
    import subprocess
    subprocess.run([sys.executable, str(REPAIRED.parents[1] / "repair_scripts" / "repair_dossier.py")],
                   check=True, capture_output=True)
    second = (REPAIRED / "01_原始资料" / "dossier.json").read_bytes()
    return first == second, "idempotent=%s" % (first == second)


# CORRECTED 归档路径已在文件头部按环境变量/夹具目录解析。
base2 = json.loads((CORRECTED / "01_原始资料" / "dossier.json").read_text(encoding="utf-8"))
root2 = str(CORRECTED)


def mutated2(fn):
    d = copy.deepcopy(base2)
    fn(d)
    return d


def s18():
    v = result_of(base2, "V39", root2)
    return v["result"] == "PASS", v["result"]


def s19_strip_span(d):
    for e in d["evidence"]:
        if e["evidence_id"] == "EV-0006":
            e["entity_spans"] = {}


def s19():
    v = result_of(mutated2(s19_strip_span), "V39", root2)
    return v["result"] == "FAIL" and any(f["code"] == "F045" for f in v["findings"]), v["result"]


def s20_batch_publisher(d):
    for e in d["evidence"]:
        e["publisher"] = "中国邮政储蓄银行"


def s20():
    v = result_of(mutated2(s20_batch_publisher), "V39", root2)
    return v["result"] == "FAIL", v["result"]


def s21_netting(d):
    d.setdefault("x_extensions", {})["residual_netting_applied"] = True


def s21():
    v = result_of(mutated2(s21_netting), "V40", root2)
    return v["result"] == "FAIL" and any(f["code"] == "F046" for f in v["findings"]), v["result"]


def s22_mix_bucket(d):
    d["coverage"]["undisclosed_composition"] = {
        "category_disclosed_amount": 6104294.32, "unallocated_bond_residual": 175000000.0}


def s22():
    v = result_of(mutated2(s22_mix_bucket), "V40", root2)
    return v["result"] == "FAIL", v["result"]


def s23_drop_interval(d):
    d["products"][0]["total_liabilities_detail"].pop("amount_interval", None)


def s23():
    v = result_of(mutated2(s23_drop_interval), "V41", root2)
    return v["result"] == "FAIL" and any(f["code"] == "F047" for f in v["findings"]), v["result"]


def s24_lev_disclosed(d):
    d["products"][0]["leverage_detail"]["status"] = "DISCLOSED"


def s24():
    v = result_of(mutated2(s24_lev_disclosed), "V41", root2)
    return v["result"] == "FAIL", v["result"]


def s25():
    legacy = json.loads(LEGACY.read_text(encoding="utf-8"))
    got = [result_of(legacy, c)["result"] for c in ("V39", "V40", "V41")]
    return all(g == "NOT_APPLICABLE" for g in got), ",".join(got)


for cid, purpose, fn in (
        ("S01", "修复版 dossier V29 通过", s01),
        ("S02", "估算总资产改用披露类 amount_type → V29 FAIL", s02),
        ("S03", "反算但无精度区间 → V29 FAIL", s03),
        ("S04", "派生总负债伪装披露 → V29 FAIL", s04),
        ("S05", "净资产残差命名为未披露资产 → V30 FAIL", s05),
        ("S06", "资产缺 holding_status → V32 FAIL", s06),
        ("S07", "面额口径证券并入分区 → 已知额虚增", s07),
        ("S08", "参考证券计入风险敞口 → V32 FAIL", s08),
        ("S09", "份额不可得却填底层金额 → V33 FAIL", s09),
        ("S10", "移除 OWED_BY → V34 报 LOOKTHROUGH_RELATION_INCOMPLETE", s10),
        ("S11", "OWED_BY 指向非 DEBTOR → V34 FAIL", s11),
        ("S12", "证据指针错指 → V35 FAIL", s12),
        ("S13", "dossier 变更后报告快照失效 → V36 FAIL", s13),
        ("S14", "分区金额直接当敞口且未声明 → V37 FAIL", s14),
        ("S15", "同一风险同时计入载体与底层 → V38 FAIL", s15),
        ("S16", "1.1.0 历史档案 → V29 NOT_APPLICABLE（向后兼容）", s16),
        ("S17", "重复构建幂等", s17),
        ("S18", "补正档案 V39 证据—主体映射通过", s18),
        ("S19", "多主体文件缺 span → V39 FAIL", s19),
        ("S20", "publisher 批量同构 → V39 FAIL", s20),
        ("S21", "面额与市值残差互抵 → V40 FAIL", s21),
        ("S22", "未披露构成与残差不一致 → V40 FAIL", s22),
        ("S23", "派生总负债缺区间 → V41 FAIL", s23),
        ("S24", "派生杠杆标为披露值 → V41 FAIL", s24),
        ("S25", "1.1.0 历史档案 → V39–V41 NOT_APPLICABLE", s25),
):
    case(cid, purpose, fn)

report = {
    "suite": "FLT v1.2.1 financial-semantics tests (V29-V41)",
    "total": len(records),
    "passed": sum(1 for r in records if r["ok"]),
    "failed": sum(1 for r in records if not r["ok"]),
    "tests": records,
}
(TESTS / "semantics-test-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in records:
    print("%s %-52s %s" % ("PASS" if r["ok"] else "FAIL", r["purpose"], r["detail"]))
sys.exit(0 if report["failed"] == 0 else 1)
