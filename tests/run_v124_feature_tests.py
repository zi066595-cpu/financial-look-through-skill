#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v1.2.4 结构与版本一致性检查（不测 AI 语义，只测文件与枚举保护）。

运行：python tests/run_v124_feature_tests.py
输出：tests/v124-feature-test-report.json
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REFS = [
    "references/financial-analysis.md",
    "references/fee-and-terms.md",
    "references/coverage-semantics.md",
    "references/evidence-status-zh.md",
    "references/verification-levels.md",
]
EVIDENCE_STATES = [
    "DISCLOSED", "VERIFIED", "RECOMPUTABLE", "REASONABLE_INFERENCE", "ESTIMATED",
    "NOT_DISCLOSED", "UNIDENTIFIED", "UNQUANTIFIED", "CONFLICTED", "NOT_VERIFIED",
    "NOT_COMPUTABLE",
]
STATUS_CODES = [
    "PASS", "PARTIAL", "FAIL", "NOT_VERIFIED", "NOT_DISCLOSED", "UNDISCLOSED",
    "UNIDENTIFIED", "UNQUANTIFIED", "UNRESOLVED", "NOT_COMPUTABLE", "STOP",
    "PENETRATED", "PROBABLE", "CONFIRMED",
]
METHODS = [
    "SAME_CONTEXT_SELF_CHECK", "INDEPENDENT_PROGRAM_RECHECK",
    "INDEPENDENT_SOURCE_CROSSCHECK", "FRESH_CONTEXT_RECHECK",
    "INDEPENDENT_MODEL_VERIFICATION", "INDEPENDENT_ENVIRONMENT_RECHECK",
    "INDEPENDENT_AGENT_VERIFICATION", "HUMAN_EXPERT_REVIEW",
]

checks = []


def check(name, ok, detail=""):
    checks.append({"name": name, "result": "PASS" if ok else "FAIL", "detail": detail})


def read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


skill = read("SKILL.md")
version = read("VERSION").strip()
readme = read("README.md")
vjson = json.loads(read("VERSION.json"))

check("VERSION=1.2.5", version == "1.2.5", version)
check("frontmatter version=1.2.5", re.search(r"(?m)^version:\s*1\.2\.5$", skill) is not None)
check("frontmatter revision=FIN-ANALYSIS-ZH-01", "revision: FIN-ANALYSIS-ZH-01" in skill)
check("README skill_version=1.2.5", "`1.2.5`" in readme and "FIN-ANALYSIS-ZH-01" in readme)
check("VERSION.json version", vjson.get("version") == "1.2.5", str(vjson.get("version")))
check("VERSION.json revision", vjson.get("revision") == "FIN-ANALYSIS-ZH-01", str(vjson.get("revision")))

for rel in REFS:
    check("存在 " + rel, (ROOT / rel).exists())

for state in EVIDENCE_STATES:
    check("证据状态 " + state, state in read("references/evidence-status-zh.md"))
for code in STATUS_CODES:
    check("状态码 " + code, code in read("references/evidence-status-zh.md"))
for method in METHODS:
    check("验证方式 " + method, method in read("references/verification-levels.md"))

for section in ["7.13", "7.14", "7.15", "7.16", "7.17", "6.1"]:
    check("SKILL.md 章节 " + section, ("### " + section) in skill)

# 新引用必须被 SKILL.md 的按需加载表点名
for rel in REFS:
    check("SKILL.md 引用 " + rel, rel in skill)

# 绝对路径扫描（只扫发布面文本，排除 tests/ 与 Investigations 历史证据）
bad = []
scan_dirs = ["references", "templates", "adapters", "scripts", "schemas", "rule_packs", "coverage_matrix", "examples"]
scan_files = ["SKILL.md", "README.md", "DESIGN.md", "CHANGELOG.md", "VERSION", "VERSION.json", "SHA256SUMS.txt"]
targets = [ROOT / f for f in scan_files]
for d in scan_dirs:
    targets.extend((ROOT / d).rglob("*"))
for p in targets:
    if not p.is_file() or p.suffix.lower() not in {".md", ".json", ".py", ".txt", ".csv"}:
        continue
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        continue
    # 扫描器自身含检测正则，属误报；排除该文件
    if p.name == "audit_package.py":
        continue
    if re.search(r"[A-Z]:\\\\|/Users/|/home/|/opt/", text):
        bad.append(str(p.relative_to(ROOT)))
check("无开发机绝对路径", not bad, ", ".join(bad[:5]))

# 机器枚举保护：Schema 不应被改成中文
schema_text = ""
for p in (ROOT / "schemas").glob("*.json"):
    schema_text += p.read_text(encoding="utf-8")
check("Schema 未中文化枚举", "未披露" not in schema_text and "已核验" not in schema_text)

# 覆盖矩阵 JSON 可解析且含新能力
matrix = json.loads(read("coverage_matrix/product-coverage-matrix.json"))
check("覆盖矩阵含 v1_2_4_capabilities", "v1_2_4_capabilities" in matrix)

passed = sum(1 for c in checks if c["result"] == "PASS")
report = {
    "suite": "v124_feature_structure",
    "total": len(checks),
    "passed": passed,
    "failed": len(checks) - passed,
    "checks": checks,
}
(ROOT / "tests" / "v124-feature-test-report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8"
)
# 测试报告不留在发布面，复制到交付报告目录由归档流程处理
print(json.dumps({"status": "PASS" if passed == len(checks) else "FAIL",
                  "total": len(checks), "passed": passed}, ensure_ascii=False))
if passed != len(checks):
    for c in checks:
        if c["result"] == "FAIL":
            print("FAIL:", c["name"], c["detail"])
sys.exit(0 if passed == len(checks) else 1)
