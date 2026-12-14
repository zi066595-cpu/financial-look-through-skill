#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT 规则包加载与选择审计器（v2.0，路由决策能力已移除）。

本脚本不再根据节点类型、资产名称或上层产品推断规则包。
规则包由 AI 选择并写入档案；脚本只按 AI 指定的 pack_id 加载、检查、回报。

旧版 `node_pack()` / `build_trace()` 保留为兼容入口，调用即抛 DecisionRemovedError。
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = ROOT / "product-type-registry.json"
PACKS_DIR = ROOT / "rule_packs"
PACK_INDEX_PATH = PACKS_DIR / "RULE-PACK-INDEX.json"
AUDIT_VERSION = "2.0"
DECISION_CAPABILITY = "REMOVED"
DECISION_REMOVED_REASON = (
    "v1.2.2 及以前 route_rules.node_pack() 按 node_type 硬编码映射规则包，build_trace() 自行生成路由轨迹。"
    "该能力替代了 AI 对嵌套载体的重新识别，已于本版本移除。"
)

try:  # 载体节点词表保持单源，避免第二套定义
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import flt_core as _core
    CARRIER_TYPES = set(_core.CARRIER_TYPES)
except Exception:  # pragma: no cover
    CARRIER_TYPES = {"PRODUCT", "TRUST", "FUND", "AMC", "ETF", "REIT", "ASSET_POOL"}

# 普通证券不需要单独选包：由产品包跨产品调用债券/主体专项规则。
SECURITY_TYPES = {"BOND", "STOCK", "CASH", "DEPOSIT", "REPO", "FUTURES", "OPTION", "OTHER_SECURITY"}


class DecisionRemovedError(RuntimeError):
    """旧路由决策入口已停用。"""


def load_registry(path=None):
    return json.loads(Path(path or REGISTRY_PATH).read_text(encoding="utf-8"))


def load_pack_index(path=None):
    p = Path(path or PACK_INDEX_PATH)
    if not p.exists():
        return {"packs": []}
    return json.loads(p.read_text(encoding="utf-8"))


def _index_map(index):
    return {p.get("pack_id"): p for p in index.get("packs", [])}


def load_pack(pack_id):
    """按 pack_id 加载规则包；只报告事实，不做适用性判断。"""
    d = PACKS_DIR / str(pack_id)
    manifest_path = d / "rule_manifest.json"
    rules_path = d / "RULES.md"
    out = {"pack_id": pack_id, "path": str(d.relative_to(ROOT)).replace("\\", "/"),
           "exists": manifest_path.exists(), "manifest": None, "version": None,
           "status": None, "applies_to": [], "dependencies": [],
           "rules_sha256": None, "rules_bytes": None}
    if rules_path.exists():
        data = rules_path.read_bytes()
        out["rules_sha256"] = hashlib.sha256(data).hexdigest()
        out["rules_bytes"] = len(data)
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        out["manifest"] = manifest
        out["version"] = manifest.get("rule_pack_version")
        out["status"] = manifest.get("rule_pack_status")
        out["applies_to"] = manifest.get("applicable_product_types") or []
        out["dependencies"] = manifest.get("dependencies") or []
    return out


def _f(code, message, target_id="", severity="ERROR", field=""):
    return {"code": code, "severity": severity, "target_id": target_id, "field": field, "message": message}


def _declared_packs(container, keys=("selected_rule_pack", "rule_pack", "rule_packs", "selected_rule_packs")):
    packs = []
    for key in keys:
        value = container.get(key)
        if isinstance(value, str) and value:
            packs.append(value)
        elif isinstance(value, list):
            packs.extend([v for v in value if isinstance(v, str) and v])
    return list(dict.fromkeys(packs))


def audit_selection(dossier, index=None, pack_loader=load_pack, audit_all=False):
    """审计 AI 的规则包选择与程序加载结果。不产生任何规则包选择。"""
    index = index if index is not None else load_pack_index()
    known = _index_map(index)
    findings = []
    nodes = []

    classification = dossier.get("product_classification") or {}
    root_packs = _declared_packs(classification)
    root_id = dossier.get("subject_product_id") or "SUBJECT"
    # 根规则包缺失的判定放在解析 AI 路由记录之后，避免把 AI 已声明的包误报为缺失。
    trace_selected_root = False

    trace = dossier.get("routing_trace")
    trace_attributed = False
    trace_packs = {}
    if isinstance(trace, dict) and trace.get("migration_derived"):
        findings.append(_f("ROUTING_TRACE_MACHINE_GENERATED",
                           "routing_trace 标记为迁移推导，不得作为 AI 推理记录使用。", root_id, "ERROR", "routing_trace"))
    elif trace:
        entries = trace if isinstance(trace, list) else [trace]
        missing = [e for e in entries if isinstance(e, dict) and e.get("selected_by") != "AI"]
        if missing:
            findings.append(_f("ROUTING_TRACE_NOT_ATTRIBUTED",
                               "%d 条路由记录未标注 selected_by=AI，不能证明规则包由 AI 选择；按历史未归属记录处理。" % len(missing),
                               root_id, "WARNING", "routing_trace"))
        else:
            trace_attributed = True
            for e in entries:
                if not isinstance(e, dict):
                    continue
                if e.get("selection_basis") in (None, ""):
                    findings.append(_f("ROUTING_TRACE_WITHOUT_BASIS",
                                       "路由记录 %s 缺少 selection_basis。" % e.get("node_id"), root_id, "WARNING", "routing_trace"))
                pack = e.get("selected_rule_pack") or e.get("rule_pack")
                node_id = e.get("node_id")
                if pack and node_id:
                    trace_packs.setdefault(node_id, []).append(pack)
            if not root_packs and trace_packs.get(root_id):
                root_packs = list(dict.fromkeys(trace_packs[root_id]))
                trace_selected_root = True

    if not root_packs:
        sev = "ERROR" if classification.get("classification_status") in ("CONFIRMED", "PROBABLE") else "WARNING"
        findings.append(_f("ROOT_PACK_NOT_SELECTED",
                           "产品层未声明 selected_rule_pack；规则包必须由 AI 选择，脚本不得代选。",
                           root_id, sev, "selected_rule_pack"))
    if len(root_packs) > 1 and not (classification.get("pack_selection_basis") or "").strip():
        findings.append(_f("MULTI_PACK_WITHOUT_BASIS",
                           "声明了多个规则包但缺少 pack_selection_basis。", root_id, "ERROR", "pack_selection_basis"))
    for pack in root_packs:
        nodes.append({"node_id": root_id, "node_type": "PRODUCT", "declared_pack": pack,
                      "pack_source": "AI_TRACE" if trace_selected_root else "AI_DECLARED",
                      "basis": classification.get("pack_selection_basis")})

    parent_pack = root_packs[0] if root_packs else None
    for asset in dossier.get("assets") or []:
        if not isinstance(asset, dict):
            continue
        aid = asset.get("asset_id") or "?"
        ntype = (asset.get("node_type") or "").upper()
        packs = _declared_packs(asset)
        packs.extend(p for p in trace_packs.get(aid, []) if p not in packs)
        is_carrier = ntype in CARRIER_TYPES or bool(asset.get("children_ids"))
        for pack in packs:
            nodes.append({"node_id": aid, "node_type": ntype, "declared_pack": pack,
                          "pack_source": "AI_TRACE" if pack in trace_packs.get(aid, []) else "AI_DECLARED",
                          "basis": asset.get("pack_selection_basis") or asset.get("routing_reason")})
        if is_carrier and not packs:
            severity = "ERROR" if (trace_attributed or not trace) else "WARNING"
            findings.append(_f("NESTED_PACK_NOT_REIDENTIFIED",
                               "嵌套载体 %s(%s) 未声明适用规则包；每个新载体必须由 AI 重新识别，不得继承上层。%s"
                               % (aid, ntype, "" if severity == "ERROR" else "（历史路由记录未归属 AI，按待补记处理）"),
                               aid, severity, "rule_pack"))
        if packs and parent_pack and parent_pack in packs and asset.get("pack_reidentified") is not True:
            findings.append(_f("NESTED_PACK_INHERITED",
                               "%s 直接沿用上层规则包 %s 且未标记 pack_reidentified=true。" % (aid, parent_pack),
                               aid, "ERROR", "rule_pack"))
        if not packs and not is_carrier and ntype and ntype not in SECURITY_TYPES:
            findings.append(_f("UNKNOWN_NODE_TYPE_NO_DECISION",
                               "节点类型 %s 不在已知载体/证券词表内，且 AI 未给出规则包判断。" % ntype,
                               aid, "WARNING", "node_type"))

    declared = []
    for n in nodes:
        if n["declared_pack"] not in declared:
            declared.append(n["declared_pack"])
    if audit_all:
        declared = sorted(known)

    packs_report = []
    for pack in declared:
        loaded = pack_loader(pack)
        meta = known.get(pack) or {}
        item = {"pack_id": pack, "exists": loaded.get("exists"),
                "version": loaded.get("version"), "status": loaded.get("status"),
                "applies_to": loaded.get("applies_to"), "dependencies": loaded.get("dependencies"),
                "rules_sha256": loaded.get("rules_sha256"), "rules_bytes": loaded.get("rules_bytes"),
                "index_status": meta.get("status"), "index_version": meta.get("version"),
                "dependency_missing": [], "integrity": "UNCHECKED"}
        if not loaded.get("exists"):
            findings.append(_f("RULE_PACK_MISSING", "规则包 %s 不存在或缺少 rule_manifest.json。" % pack, pack, "ERROR", "rule_pack"))
            item["integrity"] = "MISSING"
        else:
            if meta and meta.get("version") and loaded.get("version") and meta["version"] != loaded["version"]:
                findings.append(_f("PACK_INDEX_VERSION_MISMATCH",
                                   "索引版本 %s 与包清单版本 %s 不一致（%s）。" % (meta["version"], loaded["version"], pack),
                                   pack, "ERROR", "rule_pack_version"))
            expected_hash = meta.get("rules_sha256")
            if expected_hash and loaded.get("rules_sha256") and expected_hash != loaded["rules_sha256"]:
                findings.append(_f("PACK_RULES_HASH_MISMATCH", "规则包 %s 的 RULES.md 哈希与索引不一致。" % pack,
                                   pack, "ERROR", "rules_sha256"))
                item["integrity"] = "HASH_MISMATCH"
            elif expected_hash:
                item["integrity"] = "OK"
            if loaded.get("status") == "NOT_IMPLEMENTED":
                findings.append(_f("RULE_PACK_NOT_IMPLEMENTED", "规则包 %s 状态为 NOT_IMPLEMENTED。" % pack, pack, "ERROR", "rule_pack"))
            for dep in loaded.get("dependencies") or []:
                if known and dep not in known and dep not in ("UNIFIED_ASSET_MODEL", "CORE_VERIFIER"):
                    item["dependency_missing"].append(dep)
                    findings.append(_f("PACK_DEPENDENCY_MISSING",
                                       "规则包 %s 依赖 %s，但索引中不存在。" % (pack, dep), pack, "WARNING", "dependencies"))
        packs_report.append(item)

    multi_pack = len(declared) > 1
    errors = [f for f in findings if f["severity"] == "ERROR"]
    return {
        "mode": "AUDIT",
        "audit_version": AUDIT_VERSION,
        "decision_capability": DECISION_CAPABILITY,
        "decision_removed_reason": DECISION_REMOVED_REASON,
        "dossier_id": dossier.get("dossier_id"),
        "summary": {"declared_packs": len(declared), "multi_pack_used": multi_pack,
                    "errors": len(errors), "warnings": sum(1 for f in findings if f["severity"] == "WARNING")},
        "root": {"node_id": root_id, "declared_packs": root_packs, "trace_attributed_to_ai": trace_attributed},
        "nodes": nodes,
        "packs": packs_report,
        "generic_auto_assigned": 0,
        "findings": findings,
    }


def node_pack(node, registry=None):  # noqa: ARG001 - 兼容入口
    """DEPRECATED：旧节点路由决策入口，已停用。"""
    raise DecisionRemovedError(
        "node_pack() 已于 FLT v2.0 审计器移除：嵌套载体类型必须由 AI 重新识别，脚本不得映射规则包。"
    )


def build_trace(dossier, classification=None, registry=None, pack_loader=load_pack):  # noqa: ARG001
    """DEPRECATED：旧路由轨迹生成入口，已停用。"""
    raise DecisionRemovedError(
        "build_trace() 已于 FLT v2.0 审计器移除：程序不得生成 routing_trace；请用 audit_selection() 审计 AI 写入的轨迹。"
    )


def main():
    ap = argparse.ArgumentParser(description="FLT 规则包加载与选择审计（不路由）")
    ap.add_argument("--dossier")
    ap.add_argument("--classification")
    ap.add_argument("--pack", help="只加载并报告单个规则包")
    ap.add_argument("--all-packs", action="store_true")
    ap.add_argument("--index", default=str(PACK_INDEX_PATH))
    ap.add_argument("--out")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--lenient", action="store_true")
    args = ap.parse_args()

    index = load_pack_index(args.index)
    if args.pack:
        loaded = load_pack(args.pack)
        result = {"mode": "LOAD", "decision_capability": DECISION_CAPABILITY,
                  "pack_id": args.pack, "exists": loaded["exists"], "version": loaded["version"],
                  "status": loaded["status"], "applies_to": loaded["applies_to"],
                  "dependencies": loaded["dependencies"], "rules_sha256": loaded["rules_sha256"],
                  "rules_bytes": loaded["rules_bytes"]}
    elif args.dossier:
        try:
            dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(json.dumps({"error": "输入不可读：%s" % exc}, ensure_ascii=False, indent=2))
            return 2
        result = audit_selection(dossier, index, audit_all=args.all_packs)
    elif args.classification:
        try:
            cls = json.loads(Path(args.classification).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(json.dumps({"error": "输入不可读：%s" % exc}, ensure_ascii=False, indent=2))
            return 2
        result = audit_selection({"subject_product_id": "PRD-0001", "product_classification": cls,
                                  "assets": [], "entities": []}, index, audit_all=args.all_packs)
    else:
        print(json.dumps({"error": "需要 --dossier、--classification 或 --pack"}, ensure_ascii=False, indent=2))
        return 2

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf-8")
    if not args.quiet:
        print(text)
    if args.lenient:
        return 0
    return 1 if any(f["severity"] == "ERROR" for f in result.get("findings", [])) else 0


if __name__ == "__main__":
    raise SystemExit(main())
