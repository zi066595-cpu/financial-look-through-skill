#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D07 自动交付与档案重建测试：生成、删除派生文件、重建、哈希比较、负向检查。"""
from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build_investigation as builder

DOSSIER = TESTS / "fixtures" / "case-006-v12-platform.json"
OUT = TESTS / "reports" / "rebuild-test"
SLUG = "REBUILD_TEST_2026-12-12"
records = []


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(262144), b""):
            h.update(chunk)
    return h.hexdigest()


def run_deliverables(inv):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_deliverables.py"), "--dir", str(inv)],
                       capture_output=True, text=True, encoding="utf-8")
    summary = json.loads(r.stdout)
    if isinstance(summary.get("investigation"), str):
        summary["investigation"] = _rel(inv)
    return r.returncode, summary


def _rel(path):
    try:
        return path.relative_to(TESTS).as_posix()
    except ValueError:
        return path.name


def _clean(text):
    text = str(text)
    for path, token in ((str(ROOT), "<FLT_ROOT>"), (str(TESTS), "<FLT_TESTS>")):
        text = text.replace(path, token).replace(path.replace("\\", "\\\\"), token)
    return text


def record(tid, desc, ok, detail):
    records.append({"id": tid, "description": desc, "ok": bool(ok), "detail": detail})


if OUT.exists():
    shutil.rmtree(OUT)

inv, result, missing = builder.build(DOSSIER, OUT, SLUG)
record("B01", "从单一 dossier 自动生成完整档案", inv.exists() and result["summary"]["gate"] == "PASSED",
       {"investigation": _rel(inv), "gate": result["summary"]["gate"]})
rc, summary = run_deliverables(inv)
record("B02", "19 项必需交付物检查", rc == 0 and summary["status"] == "PASS", summary)

before = {str(p.relative_to(inv)).replace("\\", "/"): sha(p) for p in inv.rglob("*")
          if p.is_file() and p.name != "MANIFEST.json"}
record("B03", "首次生成文件数量", len(before) >= 29, {"count": len(before)})

for sub in ("02_结构化持仓", "03_证据索引", "04_调查报告", "05_验证记录", "06_历史比较"):
    shutil.rmtree(inv / sub)
shutil.rmtree(inv / "MANIFEST.json", ignore_errors=True)
record("B04", "删除全部派生文件并保留原始 dossier",
       (inv / "01_原始资料" / "dossier.json").exists(), {"remaining": sorted(p.name for p in inv.rglob("*") if p.is_file())})

inv2, result2, missing2 = builder.build(DOSSIER, OUT, SLUG)
after = {str(p.relative_to(inv2)).replace("\\", "/"): sha(p) for p in inv2.rglob("*")
         if p.is_file() and p.name != "MANIFEST.json"}
same = before == after
record("B05", "重建后逐文件哈希一致", same,
       {"before_count": len(before), "after_count": len(after),
        "diff": sorted(set(before) ^ set(after))[:10]})
rc2, summary2 = run_deliverables(inv2)
record("B06", "重建档案交付物检查", rc2 == 0 and summary2["status"] == "PASS", summary2)

report_md = inv2 / "04_调查报告" / "report.md"
report_md.unlink()
rc3, summary3 = run_deliverables(inv2)
record("B07", "缺少 report.md 必须失败", rc3 != 0 and summary3["status"] == "FAIL",
       {"issues": summary3.get("issues", [])[:3]})
rc4, _ = run_deliverables(inv2)
record("B08", "缺失状态下不得误报 PASS", rc4 != 0, {"returncode": rc4})

builder.build(DOSSIER, OUT, SLUG)
rc5, summary5 = run_deliverables(inv2)
record("B09", "重新生成恢复完整性", rc5 == 0, {"status": summary5.get("status")})

holdings_csv = inv2 / "02_结构化持仓" / "holdings.csv"
original = holdings_csv.read_text(encoding="utf-8")
holdings_csv.write_text(original.replace("AST-0007", "AST-XXXX", 1), encoding="utf-8")
rc6, summary6 = run_deliverables(inv2)
codes = [x.get("code") for x in summary6.get("issues", [])]
record("B10", "CSV 篡改必须触发哈希或一致性错误",
       rc6 != 0 and ("HASH_MISMATCH" in codes or "HOLDINGS_ID_MISMATCH" in codes),
       {"codes": codes})

builder.build(DOSSIER, OUT, SLUG)
report_json = inv2 / "04_调查报告" / "report.json"
report = json.loads(report_json.read_text(encoding="utf-8"))
report["coverage"]["penetrated_amount"] = 0
report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
rc7, summary7 = run_deliverables(inv2)
codes7 = [x.get("code") for x in summary7.get("issues", [])]
record("B11", "报告与 exposure_summary 覆盖率不一致必须失败",
       rc7 != 0 and "REPORT_COVERAGE_MISMATCH" in codes7, {"codes": codes7})

builder.build(DOSSIER, OUT, SLUG)
manifest = json.loads((inv2 / "MANIFEST.json").read_text(encoding="utf-8"))
required_present = all((inv2 / x).exists() for x in [
    "01_原始资料/dossier.json", "02_结构化持仓/holdings.json", "02_结构化持仓/holdings.csv",
    "02_结构化持仓/asset_relationships.json", "02_结构化持仓/exposure_summary.json",
    "02_结构化持仓/asset-graph.mmd", "03_证据索引/evidence_index.json",
    "03_证据索引/evidence_index.csv", "03_证据索引/evidence-register.csv",
    "03_证据索引/source_manifest.json", "03_证据索引/retrieval_plan.json",
    "04_调查报告/report.json", "04_调查报告/report.md", "05_验证记录/verification.json",
    "05_验证记录/validation_results.json", "05_验证记录/test_results.json",
    "06_历史比较/history.json", "06_历史比较/comparison.json", "MANIFEST.json"])
record("B12", "承诺 19 项交付物全部存在", required_present and len(manifest.get("files", [])) >= 19,
       {"manifest_files": len(manifest.get("files", []))})

# 冷启动：不依赖当前工作目录，仅用绝对路径重新调用
out_cold = TESTS / "reports" / "rebuild-cold"
if out_cold.exists():
    shutil.rmtree(out_cold)
r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_investigation.py"),
                    "--dossier", str(DOSSIER), "--out", str(out_cold), "--slug", "COLD_TEST"],
                   capture_output=True, text=True, encoding="utf-8", cwd=str(TESTS))
record("B13", "冷启动子进程生成档案", r.returncode == 0 and "PASSED" in r.stdout,
       {"stdout": _clean(r.stdout[-500:]), "stderr": _clean(r.stderr[-300:])})

report = {
    "suite": "FLT v1.2.0 automated delivery / rebuild tests",
    "total": len(records),
    "passed": sum(1 for x in records if x["ok"]),
    "failed": sum(1 for x in records if not x["ok"]),
    "tests": records,
}
(TESTS / "rebuild-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                               encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for x in records:
    if not x["ok"]:
        print("FAIL", x["id"], x["description"], json.dumps(x["detail"], ensure_ascii=False)[:600])
sys.exit(0 if report["failed"] == 0 else 1)
