#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""资产关系图构建：节点、边、深度、环、Mermaid 输出。"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flt_core as core


def mermaid_id(node_id):
    return node_id.replace("-", "_")


def label(text):
    return (text or "").replace('"', "'").replace("\n", " ")


def to_mermaid(dossier, graph, paths):
    lines = ["graph TD"]
    styles = {
        "PRODUCT": ("#dbeafe", "#1e3a8a"),
        "CATEGORY": ("#fef9c3", "#a16207"),
        "TRUST": ("#fef3c7", "#92400e"),
        "FUND": ("#dcfce7", "#166534"),
        "AMC": ("#ede9fe", "#5b21b6"),
        "BOND": ("#fee2e2", "#991b1b"),
        "ISSUER": ("#f3f4f6", "#374151"),
        "DEBTOR": ("#f3f4f6", "#374151"),
        "ENTITY": ("#f3f4f6", "#374151"),
        "DEPOSIT": ("#e0f2fe", "#075985"),
        "CASH": ("#e0f2fe", "#075985"),
        "OTHER": ("#f5f5f4", "#44403c"),
        "UNKNOWN": ("#f5f5f4", "#44403c"),
    }
    for nid, node in graph.nodes.items():
        kind = node["type"]
        fill, stroke = styles.get(kind, ("#ffffff", "#333333"))
        prefix = {"product": "产品", "asset": kind, "category": "类别",
                  "entity": node["obj"].get("entity_type", "主体")}[node["kind"]]
        lines.append('    %s["%s<br/>%s"]' % (mermaid_id(nid), prefix, label(node["name"])))
        lines.append("    style %s fill:%s,stroke:%s,stroke-width:1px" % (mermaid_id(nid), fill, stroke))
    for rel in dossier.get("relationships", []):
        frm, to = rel.get("from_node"), rel.get("to_node")
        if frm not in graph.nodes or to not in graph.nodes:
            continue
        rtype = rel.get("relation_type")
        if rtype in ("INVESTS_IN", "HOLDS"):
            arrow = "-->"
        elif rtype in ("ISSUED_BY", "OWED_BY", "GUARANTEED_BY", "CONTROLLED_BY"):
            arrow = "-.->"
        else:
            arrow = "~~~"
        amount = rel.get("amount")
        ratio = rel.get("ratio")
        edge_label = rtype
        if isinstance(amount, (int, float)):
            edge_label += " %.2f" % amount
        if isinstance(ratio, (int, float)):
            edge_label += " (%.1f%%)" % (ratio * 100)
        lines.append('    %s %s|"%s"| %s' % (mermaid_id(frm), arrow, edge_label, mermaid_id(to)))
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="FLT 资产关系图（V10）")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--out", help="Mermaid 输出路径（.mmd）")
    parser.add_argument("--json-out", help="图结构 JSON 输出路径")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    try:
        dossier = core.load_json(args.dossier)
    except (OSError, json.JSONDecodeError) as exc:
        print("输入错误：%s" % exc, file=sys.stderr)
        return 2

    graph = core.Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, cycles = graph.enumerate_paths(root)
    findings = core.check_v10(dossier)[0]
    depths = Counter(len(p) - 1 for p in paths)
    orphan = [nid for nid, node in graph.nodes.items()
              if node["kind"] == "asset" and nid not in graph.parents]

    structure = {
        "dossier_id": dossier.get("dossier_id"),
        "summary": graph.summary(),
        "path_count": len(paths),
        "max_depth": max([len(p) - 1 for p in paths], default=0),
        "depth_distribution": dict(sorted(depths.items())),
        "cycles": cycles,
        "orphan_assets": orphan,
        "nodes": [{"id": n["id"], "kind": n["kind"], "type": n["type"], "name": n["name"]}
                  for n in graph.nodes.values()],
        "edges": [{"id": e.get("relationship_id"), "from": e.get("from_node"),
                   "to": e.get("to_node"), "type": e.get("relation_type"),
                   "status": e.get("status")} for e in graph.edges],
        "findings": findings,
    }
    mermaid = to_mermaid(dossier, graph, paths)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        with open(args.out, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(mermaid)
    if args.json_out:
        core.dump_json(structure, args.json_out)
    if args.quiet:
        return 1 if core.error_findings(findings) else 0

    print("资产关系图：%s" % dossier.get("dossier_id"))
    print("  节点 %d，边 %d，路径 %d，最大深度 %d" % (
        structure["summary"]["nodes"], structure["summary"]["edges"],
        structure["path_count"], structure["max_depth"]))
    if cycles:
        print("  循环：%d 处" % len(cycles))
    if orphan:
        print("  孤立资产：%s" % ", ".join(orphan))
    for item in findings:
        print("  [%s][%s] %s" % (item["severity"], item["code"], item["message"]))
    if not args.out:
        print("\n" + mermaid)
    return 1 if core.error_findings(findings) else 0


if __name__ == "__main__":
    raise SystemExit(main())
