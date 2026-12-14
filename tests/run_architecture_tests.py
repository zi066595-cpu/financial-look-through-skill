#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""架构边界测试（v2.0）：证明程序无法代行金融判断。

覆盖：
- 旧决策入口（classify/node_pack/build_trace）必须抛 DecisionRemovedError
- 分类审计只报缺、不补值
- 路由审计不映射、不继承、不生成 trace
- 规则包索引完整、哈希一致
- 行业不做实体推断
- 重复只产生候选
- 迁移不创造分类事实
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))

import calculate_exposure  # noqa: E402
import classify_product  # noqa: E402
import detect_duplicates  # noqa: E402
import migrate_dossier as mig  # noqa: E402
import route_rules  # noqa: E402

EXAMPLE = ROOT / "examples" / "minimal-etf" / "dossier.json"
RESULTS = []


def check(tid, desc, fn):
    try:
        ok, detail, evidence = fn()
    except Exception as exc:  # 断言组异常视为失败，但不中断其他组
        ok, detail, evidence = False, "%s: %s" % (type(exc).__name__, exc), {}
    RESULTS.append({"id": tid, "desc": desc, "passed": bool(ok), "detail": detail, "evidence": evidence})
    print("[%s] %s %s - %s" % ("PASS" if ok else "FAIL", tid, desc, detail))


def base():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def product_with(**cls):
    d = base()
    d.pop("product_classification", None)
    d["products"] = [{"product_id": "PRD-0001", "product_name": "测试产品"}]
    d["product_classification"] = cls
    return d


def valid_cls(**over):
    cls = {
        "product_type_l1": "PUBLIC_MUTUAL_FUND",
        "product_type_l2": "ETF",
        "product_attributes": ["PHYSICAL_REPLICATION"],
        "classification_status": "CONFIRMED",
        "classification_confidence": 0.9,
        "classification_evidence": ["EV-0001"],
        "classification_basis": "基金合同载明交易型开放式指数证券投资基金",
        "classification_timestamp": "2026-12-12T00:00:00+08:00",
        "selected_rule_pack": "ETF_RULES",
    }
    cls.update(over)
    return cls


def codes(result):
    return [f["code"] for f in result.get("findings", [])]


# ---------------------------------------------------------------- 旧入口停用
def a01():
    try:
        classify_product.classify({"product_id": "X"})
        return False, "classify() 仍可调用", {}
    except classify_product.DecisionRemovedError:
        return True, "classify() 抛 DecisionRemovedError", {}


def a02():
    try:
        route_rules.node_pack({"node_type": "TRUST"})
        return False, "node_pack() 仍可调用", {}
    except route_rules.DecisionRemovedError:
        return True, "node_pack() 抛 DecisionRemovedError", {}


def a03():
    try:
        route_rules.build_trace({})
        return False, "build_trace() 仍可调用", {}
    except route_rules.DecisionRemovedError:
        return True, "build_trace() 抛 DecisionRemovedError", {}


# ---------------------------------------------------------------- 分类审计
def a04():
    d = base()
    d.pop("product_classification", None)
    res = classify_product.audit_dossier(d)
    ok = "CLASSIFICATION_MISSING" in codes(res) and "product_type_l2" not in json.dumps(res, ensure_ascii=False)
    return ok, "缺分类只报 CLASSIFICATION_MISSING，未产出类型", {"codes": codes(res)}


def a05():
    d = base()
    d["product_classification"] = valid_cls(classification_evidence=[])
    d["products"] = [{"product_id": "PRD-0001", "product_name": "测试产品"}]
    res = classify_product.audit_dossier(d)
    return "CONFIRMED_WITHOUT_EVIDENCE" in codes(res), "CONFIRMED 无证据被拦下", {"codes": codes(res)}


def a06():
    d = base()
    d["product_classification"] = valid_cls(migration_derived=True)
    d["products"] = [{"product_id": "PRD-0001", "product_name": "测试产品"}]
    res = classify_product.audit_dossier(d)
    return "CLASSIFICATION_MACHINE_DERIVED" in codes(res), "迁移推导分类被拦下", {"codes": codes(res)}


def a07():
    d = base()
    d["product_classification"] = valid_cls(selected_rule_pack="NOT_A_PACK")
    d["products"] = [{"product_id": "PRD-0001", "product_name": "测试产品"}]
    res = classify_product.audit_dossier(d)
    return "RULE_PACK_UNKNOWN" in codes(res), "不存在的规则包被拦下", {"codes": codes(res)}


def a08():
    d = base()
    d["product_classification"] = valid_cls(
        selected_rule_packs=["ETF_RULES", "PUBLIC_FUND_RULES"], pack_selection_basis="")
    d["products"] = [{"product_id": "PRD-0001", "product_name": "测试产品"}]
    res = classify_product.audit_dossier(d)
    return "MULTI_PACK_WITHOUT_BASIS" in codes(res), "多包未写依据被拦下", {"codes": codes(res)}


# ---------------------------------------------------------------- 路由审计
def a09():
    d = product_with(**valid_cls())
    d.pop("routing_trace", None)
    d["assets"] = [{"asset_id": "AST-0001", "asset_name": "某信托计划", "node_type": "TRUST",
                    "evidence_ids": ["EV-0002"]}]
    d["relationships"] = []
    res = route_rules.audit_selection(d)
    ok = "NESTED_PACK_NOT_REIDENTIFIED" in codes(res) and res["generic_auto_assigned"] == 0
    return ok, "嵌套载体未选包被拦下，未自动分配 GENERIC", {"codes": codes(res)}


def a10():
    d = product_with(**valid_cls())
    d.pop("routing_trace", None)
    d["assets"] = [{"asset_id": "AST-0001", "asset_name": "某信托计划", "node_type": "TRUST",
                    "rule_pack": "ETF_RULES", "evidence_ids": ["EV-0002"]}]
    d["relationships"] = []
    res = route_rules.audit_selection(d)
    return "NESTED_PACK_INHERITED" in codes(res), "沿用上层包被拦下", {"codes": codes(res)}


def a11():
    d = product_with(**valid_cls())
    d["routing_trace"] = [{
        "route_id": "RT-0001", "node_id": "PRD-0001", "node_type": "PRODUCT",
        "selected_rule_pack": "ETF_RULES", "selected_by": "AI",
        "selection_basis": "法律形式为 ETF", "execution_status": "EXECUTED"}]
    d["assets"] = [{"asset_id": "AST-0001", "asset_name": "某ETF", "node_type": "ETF",
                    "rule_pack": "ETF_RULES", "pack_reidentified": True, "evidence_ids": ["EV-0002"]}]
    d["relationships"] = []
    res = route_rules.audit_selection(d)
    ok = res["root"]["trace_attributed_to_ai"] and "ROUTING_TRACE_NOT_ATTRIBUTED" not in codes(res)
    return ok, "AI 归属的路由记录被接受", {"root": res["root"], "codes": codes(res)}


def a12():
    res = route_rules.audit_selection({"subject_product_id": "X", "assets": []}, audit_all=True)
    packs = res["packs"]
    ok = len(packs) >= 17 and all(p["exists"] and p["integrity"] == "OK" for p in packs)
    return ok, "%d 个规则包全部可加载且哈希一致" % len(packs), {"packs": len(packs)}


# ---------------------------------------------------------------- 敞口与重复
def a13():
    d = base()
    entity_id = "ENT-0001"
    d["entities"] = [{"entity_id": entity_id, "entity_name": "某城投", "entity_type": "ISSUER",
                      "issuer_sector": "LGFV", "evidence_ids": ["EV-0001"]}]
    for a in d.get("assets", []):
        a.pop("issuer_sector", None)
        a.pop("issuer_sector_status", None)
    d["relationships"] = [{"from_node": d["assets"][0]["asset_id"], "to_node": entity_id,
                           "relation_type": "ISSUED_BY", "evidence_ids": ["EV-0001"]}]
    res = calculate_exposure.build_exposure(d)
    ok = (not hasattr(calculate_exposure, "_sector_of")) and res["by_issuer_sector"] == {}
    return ok, "推断函数已删除；实体行业未进入敞口行业桶", {
        "by_sector": res["by_issuer_sector"], "has_sector_of": hasattr(calculate_exposure, "_sector_of")}


def a14():
    d = base()
    res = detect_duplicates.build_report(d)
    ok = res["summary"]["algorithmic_confirmations"] == 0 and res["decision_capability"] == "AI_ONLY"
    return ok, "重复只产生候选，算法确认数=0", {"summary": res["summary"]}


# ---------------------------------------------------------------- 迁移
def a15():
    tmp = Path(tempfile.mkdtemp(prefix="flt-a15-"))
    src = tmp / "legacy.json"
    d = base()
    d.pop("product_classification", None)
    d.pop("routing_trace", None)
    d["schema_version"] = "1.2.0"
    d["skill_version"] = "1.2.0"
    src.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    log = mig.migrate_file(src, tmp / "out", "1.2.0", "1.2.2", "2026-12-13T00:00:00+08:00", force=True)
    doc = json.loads(Path(log["target_file"]).read_text(encoding="utf-8"))
    ok = ("product_classification" not in doc and "routing_trace" not in doc
          and any(g.get("scope") == "PRODUCT" and g.get("reason_code") == "UNAVAILABLE"
                  for g in doc.get("gaps", [])))
    return ok, "迁移未生成分类/路由，已登记 PRODUCT gap", {"counts": log["counts"]}


CHECKS = [
    ("A01", "classify() 决策入口已停用", a01),
    ("A02", "node_pack() 决策入口已停用", a02),
    ("A03", "build_trace() 决策入口已停用", a03),
    ("A04", "缺分类只报缺不产出类型", a04),
    ("A05", "CONFIRMED 必须有证据", a05),
    ("A06", "迁移推导分类被识别", a06),
    ("A07", "不存在的规则包被识别", a07),
    ("A08", "多包组合必须写依据", a08),
    ("A09", "嵌套载体必须重新选包", a09),
    ("A10", "禁止继承上层规则包", a10),
    ("A11", "AI 归属的路由记录被接受", a11),
    ("A12", "17 个规则包索引完整", a12),
    ("A13", "行业不做实体推断", a13),
    ("A14", "重复确认权归 AI", a14),
    ("A15", "迁移不创造金融事实", a15),
]

for tid, desc, fn in CHECKS:
    check(tid, desc, fn)

passed = sum(1 for r in RESULTS if r["passed"])
report = {"suite": "FLT v1.2.2 architecture boundary (AI-LED-CORE-OPT-01)",
          "total": len(RESULTS), "passed": passed, "failed": len(RESULTS) - passed,
          "compromised": passed < len(RESULTS), "results": RESULTS}
(TESTS / "architecture-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                     encoding="utf-8")
print("%d/%d 断言组通过" % (passed, len(RESULTS)))
sys.exit(0 if passed == len(RESULTS) else 1)
