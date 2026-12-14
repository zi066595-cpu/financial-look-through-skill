#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT 产品分类审计器（v2.0，决策能力已移除）。

本脚本不再判断产品类型、不再给出置信度、不再选择规则包。
它的唯一职责是：检查 AI 已经写入档案的分类结论是否完整、合法、自洽。

旧版 `classify()` 保留为兼容入口，但调用即抛 DecisionRemovedError。
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_REGISTRY = ROOT / "product-type-registry.json"
PACK_INDEX = ROOT / "rule_packs" / "RULE-PACK-INDEX.json"
AUDIT_VERSION = "2.0"
DECISION_CAPABILITY = "REMOVED"
DECISION_REMOVED_REASON = (
    "v1.2.2 及以前 classify_product.classify() 会依据 official_type、候选唯一性或文件名线索"
    "生成 CONFIRMED/PROBABLE 并选择规则包。该能力违反“AI 是金融判断唯一主体”，已于本版本移除。"
)

# 仅用于校验，不用于推断。
DEFAULT_STATUS_VALUES = ["CONFIRMED", "PROBABLE", "SUSPECTED", "AMBIGUOUS", "CONFLICTED", "UNKNOWN", "UNAVAILABLE"]
REQUIRED_FIELDS = ["product_type_l1", "product_type_l2", "classification_status", "classification_basis"]


class DecisionRemovedError(RuntimeError):
    """旧决策入口已停用。"""


def load_registry(path=None):
    return json.loads(Path(path or DEFAULT_REGISTRY).read_text(encoding="utf-8"))


def load_pack_index(path=None):
    p = Path(path or PACK_INDEX)
    if not p.exists():
        return {"packs": []}
    return json.loads(p.read_text(encoding="utf-8"))


def _status_values():
    """优先从 product_classification.schema.json 读取枚举，避免审计器自带第二套口径。"""
    schema = ROOT / "schemas" / "product_classification.schema.json"
    try:
        data = json.loads(schema.read_text(encoding="utf-8"))
        enum = ((data.get("properties") or {}).get("classification_status") or {}).get("enum")
        if enum:
            return list(enum)
    except (OSError, json.JSONDecodeError):
        pass
    return DEFAULT_STATUS_VALUES


def _entry(registry, type_id):
    for e in registry.get("product_types", []):
        if e.get("type_id") == type_id:
            return e
    return None


def _entry_by_l2(registry, l2):
    for e in registry.get("product_types", []):
        if e.get("l2") == l2 or e.get("type_id") == l2:
            return e
    return None


def _pairs(registry):
    return {(e.get("l1"), e.get("l2")) for e in registry.get("product_types", [])}


def _pack_ids(index):
    return {p.get("pack_id"): p for p in index.get("packs", [])}


def _f(code, message, target_id="", severity="ERROR", field=""):
    return {"code": code, "severity": severity, "target_id": target_id, "field": field, "message": message}


def audit_product(product, classification=None, registry=None, index=None):
    """审计单个产品的分类字段。只读输入，不产出分类结论。

    classification 显式传入档案级 product_classification；缺省时才读产品自身字段。
    """
    registry = registry or load_registry()
    index = index if index is not None else load_pack_index()
    status_values = _status_values()
    pid = product.get("product_id") or ""
    findings = []
    cls = classification if classification is not None else product.get("product_classification")

    if cls in (None, {}, []):
        findings.append(_f("CLASSIFICATION_MISSING",
                           "档案未提供 product_classification；迁移与校验均不得代为生成，需 AI 重新调查后写入。",
                           pid, "ERROR", "product_classification"))
        return {"product_id": pid, "product_name": product.get("product_name"),
                "classification_present": False, "findings": findings}

    if not isinstance(cls, dict):
        findings.append(_f("CLASSIFICATION_NOT_OBJECT",
                           "product_classification 必须是对象，实际为 %s。" % type(cls).__name__,
                           pid, "ERROR", "product_classification"))
        return {"product_id": pid, "product_name": product.get("product_name"),
                "classification_present": True, "findings": findings}

    for field in REQUIRED_FIELDS:
        if cls.get(field) in (None, "", [], {}):
            findings.append(_f("CLASSIFICATION_FIELD_MISSING",
                               "分类字段 %s 缺失；不得由校验器补齐。" % field,
                               pid, "ERROR", field))

    l1, l2 = cls.get("product_type_l1"), cls.get("product_type_l2")
    if l1 and not any(e.get("l1") == l1 for e in registry.get("product_types", [])):
        findings.append(_f("TAXONOMY_L1_UNKNOWN", "product_type_l1=%s 不在词表内。" % l1, pid, "ERROR", "product_type_l1"))
    if l2 and not any(e.get("l2") == l2 for e in registry.get("product_types", [])):
        findings.append(_f("TAXONOMY_L2_UNKNOWN", "product_type_l2=%s 不在词表内。" % l2, pid, "ERROR", "product_type_l2"))
    if l1 and l2 and (l1, l2) not in _pairs(registry):
        findings.append(_f("TAXONOMY_PAIR_MISMATCH",
                           "组合 (%s, %s) 不是词表中的合法层级组合。" % (l1, l2),
                           pid, "ERROR", "product_type_l1/l2"))

    status = cls.get("classification_status")
    if status and status not in status_values:
        findings.append(_f("CLASSIFICATION_STATUS_INVALID",
                           "classification_status=%s 不在允许值 %s 内。" % (status, status_values),
                           pid, "ERROR", "classification_status"))
    evidence = cls.get("classification_evidence") or product.get("evidence_ids") or []
    if status == "CONFIRMED" and not evidence:
        findings.append(_f("CONFIRMED_WITHOUT_EVIDENCE",
                           "分类标为 CONFIRMED 但没有任何证据 ID；确认必须有证据支撑。",
                           pid, "ERROR", "classification_evidence"))
    if status in ("CONFIRMED", "PROBABLE") and not (cls.get("classification_basis") or "").strip():
        findings.append(_f("CLASSIFICATION_BASIS_EMPTY",
                           "已给出分类结论但缺少 classification_basis，无法追溯判断依据。",
                           pid, "ERROR", "classification_basis"))

    if cls.get("migration_derived") is True:
        findings.append(_f("CLASSIFICATION_MACHINE_DERIVED",
                           "该分类标记为迁移推导（migration_derived）。机器推导的分类不得作为正式金融事实，需 AI 重新确认或降级为未决。",
                           pid, "ERROR", "migration_derived"))

    packs = []
    if cls.get("selected_rule_pack"):
        packs.append(cls["selected_rule_pack"])
    for extra in cls.get("selected_rule_packs") or []:
        if extra not in packs:
            packs.append(extra)
    if not packs and status in ("CONFIRMED", "PROBABLE"):
        findings.append(_f("RULE_PACK_NOT_SELECTED",
                           "分类已有结论但未声明 selected_rule_pack；规则包必须由 AI 选择并留痕。",
                           pid, "ERROR", "selected_rule_pack"))
    known = _pack_ids(index)
    entry = _entry_by_l2(registry, l2) if l2 else None
    default_pack = (entry or {}).get("rule_pack")
    for pack in packs:
        meta = known.get(pack)
        if known and not meta:
            findings.append(_f("RULE_PACK_UNKNOWN", "selected_rule_pack=%s 不存在于规则包索引。" % pack,
                               pid, "ERROR", "selected_rule_pack"))
            continue
        if meta and meta.get("status") == "NOT_IMPLEMENTED":
            findings.append(_f("RULE_PACK_NOT_IMPLEMENTED", "规则包 %s 状态为 NOT_IMPLEMENTED。" % pack,
                               pid, "ERROR", "selected_rule_pack"))
        applies = set(meta.get("applies_to") or []) if meta else set()
        if applies and l2 and l2 not in applies and l1 not in applies:
            findings.append(_f("RULE_PACK_NOT_LISTED_FOR_TYPE",
                               "规则包 %s 的适用范围未列出 (%s, %s)；如确需组合使用，必须写明 pack_selection_basis。" % (pack, l1, l2),
                               pid, "WARNING", "selected_rule_pack"))
    if default_pack and packs and default_pack not in packs:
        findings.append(_f("RULE_PACK_DEVIATES_FROM_DEFAULT",
                           "AI 选择了 %s，而词表默认包为 %s；允许偏离，但需 pack_selection_basis 说明。" % (",".join(packs), default_pack),
                           pid, "INFO", "selected_rule_pack"))
    if len(packs) > 1 and not (cls.get("pack_selection_basis") or "").strip():
        findings.append(_f("MULTI_PACK_WITHOUT_BASIS",
                           "声明了多个规则包但未说明组合依据。", pid, "ERROR", "pack_selection_basis"))

    return {"product_id": pid, "product_name": product.get("product_name"),
            "classification_present": True, "declared_packs": packs, "findings": findings}


def audit_dossier(dossier, registry=None, index=None):
    registry = registry or load_registry()
    index = index if index is not None else load_pack_index()
    products = dossier.get("products") or []
    cls = dossier.get("product_classification")
    results = [audit_product(p, cls, registry, index) for p in products if isinstance(p, dict)]
    flat = [f for r in results for f in r["findings"]]
    errors = [f for f in flat if f["severity"] == "ERROR"]
    warnings = [f for f in flat if f["severity"] == "WARNING"]
    return {
        "mode": "AUDIT",
        "audit_version": AUDIT_VERSION,
        "decision_capability": DECISION_CAPABILITY,
        "decision_removed_reason": DECISION_REMOVED_REASON,
        "registry_version": registry.get("registry_version"),
        "dossier_id": dossier.get("dossier_id"),
        "summary": {"products": len(results), "passed": sum(1 for r in results if not any(f["severity"] == "ERROR" for f in r["findings"])),
                    "errors": len(errors), "warnings": len(warnings)},
        "products": results,
        "findings": flat,
    }


def classify(product, registry=None):  # noqa: ARG001 - 兼容入口，保留签名
    """DEPRECATED：旧分类决策入口，已停用。"""
    raise DecisionRemovedError(
        "classify() 已于 FLT v2.0 审计器移除：本 Skill 不允许程序生成产品分类结论。"
        "请改用 audit_product()/audit_dossier() 审计 AI 已写入的分类字段。"
    )


def classify_batch(items, registry=None):
    """兼容入口：批量审计，不返回分类结论。"""
    registry = registry or load_registry()
    index = load_pack_index()
    results, errors = [], []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append({"index": i, "error": "产品条目必须是对象"})
            continue
        results.append(audit_product(item, None, registry, index))
    return {"mode": "AUDIT", "decision_capability": DECISION_CAPABILITY,
            "total": len(results), "results": results, "errors": errors}


def extract_items(data):
    if isinstance(data, list):
        return data, "ARRAY"
    if isinstance(data, dict):
        if isinstance(data.get("products"), list):
            return data["products"], "DOSSIER"
        if isinstance(data.get("items"), list):
            return data["items"], "BATCH"
        return [data], "SINGLE"
    raise TypeError("输入必须是产品对象、产品数组或含 products 数组的档案")


def main():
    ap = argparse.ArgumentParser(description="FLT 产品分类审计（只校验，不分类）")
    ap.add_argument("--input", required=True)
    ap.add_argument("--registry", default=str(DEFAULT_REGISTRY))
    ap.add_argument("--pack-index", default=str(PACK_INDEX))
    ap.add_argument("--out")
    ap.add_argument("--lenient", action="store_true", help="即使存在 ERROR 也返回 0")
    args = ap.parse_args()
    try:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": "输入不可读：%s" % exc}, ensure_ascii=False, indent=2))
        return 2
    registry = load_registry(args.registry)
    index = load_pack_index(args.pack_index)
    try:
        items, mode = extract_items(data)
    except TypeError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 2
    if mode == "ARRAY" and not items:
        print(json.dumps({"error": "空数组：没有可审计的产品"}, ensure_ascii=False, indent=2))
        return 2
    if isinstance(data, dict) and isinstance(data.get("products"), list):
        result = audit_dossier(data, registry, index)
    elif len(items) == 1:
        result = audit_product(items[0], items[0].get("product_classification"), registry, index)
        result = {"mode": "AUDIT", "audit_version": AUDIT_VERSION,
                  "decision_capability": DECISION_CAPABILITY,
                  "decision_removed_reason": DECISION_REMOVED_REASON,
                  "summary": {"products": 1,
                              "passed": 0 if any(f["severity"] == "ERROR" for f in result["findings"]) else 1,
                              "errors": sum(1 for f in result["findings"] if f["severity"] == "ERROR"),
                              "warnings": sum(1 for f in result["findings"] if f["severity"] == "WARNING")},
                  "products": [result], "findings": result["findings"]}
    else:
        result = classify_batch(items, registry)
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    print(text)
    if args.lenient:
        return 0
    return 1 if any(f["severity"] == "ERROR" for f in result.get("findings", [])) else 0


if __name__ == "__main__":
    raise SystemExit(main())
