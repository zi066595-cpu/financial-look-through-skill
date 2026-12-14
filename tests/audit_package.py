#!/usr/bin/env python3
"""FLT 包完整性审计（第一轮自检的可复跑脚本）。

检查：必需文件、JSON 可解析、schema $id 唯一、适配器等级、fixture 基础字段、
证据归档路径存在、文本中无本机绝对路径。

用法：
    python tests/audit_package.py
    python tests/audit_package.py --out tests/audit-report.json
"""
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"

REQUIRED = [
    "SKILL.md", "DESIGN.md", "README.md", "CHANGELOG.md", "VERSION",
    "references/architecture.md", "references/source-priority.md",
    "references/asset-taxonomy.md", "references/look-through-rules.md",
    "references/risk-classification.md", "references/evidence-rules.md",
    "references/verification-rules.md", "references/report-specification.md",
    "references/archive-and-interop.md",
    "schemas/dossier.schema.json", "schemas/product.schema.json",
    "schemas/asset.schema.json", "schemas/entity.schema.json",
    "schemas/relationship.schema.json", "schemas/evidence.schema.json",
    "schemas/risk.schema.json", "schemas/verification.schema.json",
    "schemas/report.schema.json",
    "scripts/flt_core.py", "scripts/run_verification.py",
    "scripts/calculate_exposure.py", "scripts/detect_duplicates.py",
    "scripts/validate_holdings.py", "scripts/validate_evidence.py",
    "scripts/build_asset_graph.py", "scripts/make_manifest.py",
    "templates/quick-scan.md", "templates/full-analysis.md",
    "templates/deep-audit.md", "templates/evidence-register.csv",
    "tests/run_tests.py", "tests/finalize_fixtures.py",
    "adapters/openai/ADAPTER.md", "adapters/openai/adapter.json",
    "adapters/gemini/ADAPTER.md", "adapters/gemini/adapter.json",
    "adapters/claude/ADAPTER.md", "adapters/claude/adapter.json",
    "adapters/glm/ADAPTER.md", "adapters/glm/adapter.json",
    "adapters/kimi/ADAPTER.md", "adapters/kimi/adapter.json",
    "adapters/deepseek-harness/ADAPTER.md", "adapters/deepseek-harness/adapter.json",
    "adapters/generic/ADAPTER.md", "adapters/generic/adapter.json",
]

ADAPTER_LEVELS = {"openai": {"A", "B"}, "gemini": {"A", "B"}, "claude": {"A"},
                  "glm": {"B", "C"}, "kimi": {"B"}, "deepseek-harness": {"A"},
                  "generic": {"C"}}


def load(path):
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out")
    args = parser.parse_args()

    checks = []

    def add(name, ok, detail=""):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    missing = [item for item in REQUIRED if not (ROOT / item).exists()]
    add("required_files", not missing, "缺失：%s" % missing if missing else "全部存在")

    json_paths = sorted(ROOT.rglob("*.json"))
    bad_json = []
    for path in json_paths:
        try:
            load(path)
        except Exception as exc:
            bad_json.append("%s: %s" % (path.relative_to(ROOT), exc))
    add("json_parse", not bad_json, "共 %d 个 JSON；失败 %d" % (len(json_paths), len(bad_json)))

    schema_ids, schema_bad = [], []
    for path in sorted((ROOT / "schemas").glob("*.json")):
        schema = load(path)
        sid = schema.get("$id", "")
        schema_ids.append(sid)
        if not sid.startswith("urn:flt:schema:") or not schema.get("$schema"):
            schema_bad.append(str(path.relative_to(ROOT)))
    add("schema_ids", len(set(schema_ids)) == 9 and not schema_bad,
        "唯一 $id %d 个；异常 %s" % (len(set(schema_ids)), schema_bad or "无"))

    adapters = []
    adapter_bad = []
    for name, allowed in ADAPTER_LEVELS.items():
        meta_path = ROOT / "adapters" / name / "adapter.json"
        meta = load(meta_path)
        adapters.append((name, meta.get("capability_level")))
        if meta.get("adapter_id") != name or meta.get("capability_level") not in allowed:
            adapter_bad.append("%s: id=%s level=%s" % (name, meta.get("adapter_id"),
                                                       meta.get("capability_level")))
    add("adapters", not adapter_bad, "7 个适配器；异常 %s" % (adapter_bad or "无"))

    fixtures = sorted((TESTS / "fixtures").glob("case-*.json"))
    fixture_bad = []
    for path in fixtures:
        dossier = load(path)
        if not str(dossier.get("dossier_id", "")).startswith("FLT-"):
            fixture_bad.append("%s: dossier_id" % path.name)
        if not dossier.get("products"):
            fixture_bad.append("%s: products" % path.name)
        for evidence in dossier.get("evidence", []):
            archive = (evidence.get("archive") or {}).get("file_path")
            if archive and not (TESTS / "fixtures" / archive).exists():
                fixture_bad.append("%s: %s 归档不存在" % (path.name, evidence.get("evidence_id")))
    add("fixtures", len(fixtures) == 5 and not fixture_bad,
        "案例 %d 个；异常 %s" % (len(fixtures), fixture_bad or "无"))

    text_suffixes = {".md", ".json", ".py", ".csv", ".txt"}
    local_path_hits = []
    pattern = re.compile(r"[A-Za-z]:\\Users|/Users/|/home/")
    for path in ROOT.rglob("*"):
        if path.is_file() and path.suffix in text_suffixes \
                and path.name not in ("test-report.json", "audit_package.py"):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                continue
            if pattern.search(text):
                local_path_hits.append(str(path.relative_to(ROOT)))
    add("no_local_absolute_paths", not local_path_hits, "命中：%s" % (local_path_hits or "无"))

    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    add("version", version == "1.1.0", "VERSION=%s" % version)

    passed = sum(1 for item in checks if item["ok"])
    report = {
        "audit": "flt-package-integrity",
        "generated_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "version": version,
        "total": len(checks),
        "passed": passed,
        "ok": passed == len(checks),
        "checks": checks,
        "json_files": len(json_paths),
        "fixtures": len(fixtures),
        "adapters": adapters,
    }
    for item in checks:
        print("%s %-28s %s" % ("PASS" if item["ok"] else "FAIL", item["check"], item["detail"]))
    print("结果：%d/%d 通过" % (passed, len(checks)))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, ensure_ascii=False, indent=2)
        print("报告已写入：%s" % args.out)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
