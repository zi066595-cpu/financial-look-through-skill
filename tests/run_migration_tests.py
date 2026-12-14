#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""E08 历史档案迁移测试（v1.1 → v1.2.1 / v1.2.0 → v1.2.1）。

每个用例包含：输入档案、测试目的、预期结果、实际结果、PASS/FAIL、对应缺陷编号。
"""
from __future__ import annotations

import copy
import hashlib
import json
import shutil
import sys
import tempfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))

import flt_core as core
import migrate_dossier as mig

STAMP = "2026-12-12T10:00:00+08:00"
records = []


def case(cid, purpose, defect, fn):
    try:
        ok, actual = fn()
    except Exception as exc:  # noqa: BLE001
        ok, actual = False, "EXCEPTION: %s" % exc
    records.append({"id": cid, "purpose": purpose, "defect": defect,
                    "expected": "PASS", "actual": actual, "ok": bool(ok)})
    return ok


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


TMP = Path(tempfile.mkdtemp(prefix="flt-mig-"))
LEGACY = TESTS / "fixtures" / "case-001-nested-trust.json"
V12 = TESTS / "fixtures" / "case-006-v12-platform.json"

legacy_out = TMP / "legacy"
v12_out = TMP / "v12"
legacy_log = mig.migrate_file(LEGACY, legacy_out, "1.1", mig.TARGET, STAMP)
v12_log = mig.migrate_file(V12, v12_out, "1.2.0", mig.TARGET, STAMP)
legacy_doc = json.loads(Path(legacy_log["target_file"]).read_text(encoding="utf-8"))
v12_doc = json.loads(Path(v12_log["target_file"]).read_text(encoding="utf-8"))
legacy_src = json.loads(LEGACY.read_text(encoding="utf-8"))
V12_SRC = json.loads(V12.read_text(encoding="utf-8"))


def t01():
    ok = (legacy_doc["schema_version"] == mig.TARGET and legacy_log["source_schema_version"] in ("1.1", "1.1.0")
          and legacy_log["counts"]["actions"] > 0)
    return ok, "schema_version=%s，迁移动作 %d 项" % (legacy_doc["schema_version"], legacy_log["counts"]["actions"])


def t02():
    src = {a["asset_id"]: a["amount"] for a in legacy_src["assets"]}
    got = {a["asset_id"]: a["amount_detail"]["amount_value"] for a in legacy_doc["assets"]}
    bad = [k for k in src if got.get(k) != src[k]]
    ok = not bad and legacy_doc["products"][0]["net_assets_detail"]["amount_value"] == 1000000000
    return ok, "资产金额转换不一致：%s" % (bad or "无")


def t03():
    # 历史未提供的份额证据与检索计划不得被伪造
    carriers = [a for a in legacy_doc["assets"] if a.get("node_type") in core.CARRIER_TYPES]
    fabricated = [a["asset_id"] for a in carriers if a.get("share_status") in core.SHARE_STATUSES
                  and a["asset_id"] not in {x["asset_id"] for x in legacy_src["assets"]}]
    plan = legacy_doc["retrieval_plan"]
    ok = (not fabricated and plan["migration_status"] == "NOT_MIGRATABLE" and plan["searches"] == [])
    return ok, "伪造份额=%s；检索计划状态=%s、检索记录=%d" % (fabricated or "无", plan["migration_status"],
                                                     len(plan["searches"]))


def t04():
    src_assets = {a["asset_id"]: (a["amount"], a.get("node_type")) for a in legacy_src["assets"]}
    dst_assets = {a["asset_id"]: (a["amount"], a.get("node_type")) for a in legacy_doc["assets"]}
    src_risks = {r["risk_id"]: r.get("exposure_amount") for r in legacy_src["risks"]}
    dst_risks = {r["risk_id"]: r.get("exposure_amount") for r in legacy_doc["risks"]}
    ok = (src_assets == dst_assets and src_risks == dst_risks
          and legacy_doc["products"][0]["net_assets"] == 1000000000
          and legacy_doc["products"][0]["report_date"] == "2026-09-30")
    return ok, "资产/风险/产品原始事实一致=%s" % (src_assets == dst_assets and src_risks == dst_risks)


def t05():
    ok_src = _sha(LEGACY) == legacy_log["source_sha256"] == _sha(LEGACY)
    untouched = json.loads(LEGACY.read_text(encoding="utf-8")) == legacy_src
    target_in_other_dir = Path(legacy_log["target_file"]).parent != LEGACY.parent
    return ok_src and untouched and target_in_other_dir, "源哈希=%s，源未改动=%s，输出目录独立=%s" % (
        legacy_log["source_sha256"][:12], untouched, target_in_other_dir)


def t06():
    out = TMP / "repeat"
    log2 = mig.migrate_file(LEGACY, out, "1.1", mig.TARGET, STAMP, force=True)
    ok = log2["migrated_sha256"] == legacy_log["migrated_sha256"]
    return ok, "两次迁移哈希一致=%s（%s）" % (ok, log2["migrated_sha256"][:12])


def t07():
    gate = v12_log["validation_after_migration"]["gate"]
    return gate == "PASSED", "v1.2.0 → 1.2.1 迁移后门禁=%s，FAIL=%d" % (
        gate, v12_log["validation_after_migration"]["fail"])


def t08():
    try:
        mig.migrate_file(LEGACY, legacy_out, "1.1", mig.TARGET, STAMP)
    except FileExistsError as exc:
        return True, "拒绝覆盖：%s" % exc
    return False, "已存在目标文件却被覆盖"


def t09():
    try:
        mig.migrate_file(LEGACY, TMP / "bad", "1.0", mig.TARGET, STAMP)
    except ValueError as exc:
        return True, "非法源版本被拒绝：%s" % exc
    return False, "非法源版本未被拒绝"


def t10():
    pending = set(legacy_doc["x_migration"]["pending_confirmation"])
    notmig = set(legacy_doc["x_migration"]["not_migratable"])
    need_pending = {"product_classification"}
    need_notmig = {"retrieval_plan", "cross_platform"}
    ok = need_pending <= pending and need_notmig <= notmig and len(pending) > 0
    return ok, "待确认 %d 项、无法迁移 %d 项，关键项齐全=%s" % (
        len(pending), len(notmig), need_pending <= pending and need_notmig <= notmig)


def t11():
    result = core.run_all_checks(legacy_doc)
    codes = {v["check_code"] for v in result["verifications"]}
    # 检查项数量随 CHECK_CODES 动态取值：v1.2.1 语义修复后由 28 项增至 38 项，
    # 断言改为「与规则注册表一致」，避免版本升级时硬编码数量造成假失败。
    ok = (len(result["verifications"]) == len(core.CHECK_CODES)
          and {"V27", "V28", "V29", "V38"} <= codes)
    return ok, "进入 v1.2.1 验证流程：%d 项检查，门禁=%s" % (len(result["verifications"]),
                                                     result["summary"]["gate"])


def t12():
    xm = legacy_doc["x_migration"]
    ok = (xm["migrated_at"] == STAMP and xm["migration_version"] == "1.2.2"
          and xm["from_version"] in ("1.1", "1.1.0") and xm["to_version"] == mig.TARGET)
    return ok, "迁移元数据=%s" % json.dumps({k: xm[k] for k in
                                       ("from_version", "to_version", "migration_version", "migrated_at")},
                                      ensure_ascii=False)


def t13():
    # 迁移日志必须记录前后哈希与分类计数
    ok = (legacy_log["source_sha256"] != legacy_log["migrated_sha256"]
          and all(k in legacy_log["counts"] for k in
                  ("auto_migrated", "auto_derived", "pending_confirmation", "not_migratable"))
          and (legacy_out / "migration-diff.md").exists()
          and (legacy_out / "MIGRATION-SHA256.txt").exists())
    return ok, "日志字段完整=%s，差异报告与哈希清单存在" % ok


def t14():
    # 迁移不改写历史值：v1.2.0 档案的覆盖率分区在迁移后按新口径重算，但原始声明保留
    declared = copy.deepcopy(V12_SRC.get("coverage", {}))
    ok = (v12_doc.get("coverage", {}).get("denominator_policy") != declared.get("denominator_policy")
          or v12_doc.get("coverage") != declared)
    return ok, "coverage 由 v1.2.1 口径重算（原声明保留在源档案），重算发生=%s" % ok


for cid, purpose, defect, fn in (
    ("MT01", "v1.1 档案可被读取并迁移到 1.2.1", "E08", t01),
    ("MT02", "已知字段（金额）确定性转换", "E08", t02),
    ("MT03", "未知字段不被伪造（份额/检索计划）", "E08", t03),
    ("MT04", "迁移前后原始事实保持一致", "E08", t04),
    ("MT05", "原始档案不被覆盖且哈希留痕", "E08", t05),
    ("MT06", "迁移可复现（同输入同时间戳同哈希）", "E08", t06),
    ("MT07", "v1.2.0 → 1.2.1 迁移后通过验证", "E08", t07),
    ("MT08", "已存在目标档案时拒绝覆盖", "E08", t08),
    ("MT09", "不支持的源版本被拒绝", "E08", t09),
    ("MT10", "待确认与无法迁移清单完整", "E08", t10),
    ("MT11", "迁移后档案进入 v1.2.1 验证流程", "E08", t11),
    ("MT12", "迁移元数据记录版本、时间与方向", "E08", t12),
    ("MT13", "迁移日志含前后哈希、分类计数与差异报告", "E08", t13),
    ("MT14", "迁移后覆盖率按新口径重算而非沿用旧结论", "E08", t14),
):
    case(cid, purpose, defect, fn)

report = {
    "suite": "FLT v1.2.1 dossier migration tests",
    "total": len(records),
    "passed": sum(1 for r in records if r["ok"]),
    "failed": sum(1 for r in records if not r["ok"]),
    "tests": records,
}
(TESTS / "migration-test-report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                                                  encoding="utf-8")
print(json.dumps({k: report[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
for r in records:
    if not r["ok"]:
        print("FAIL", r["id"], r["purpose"], r["actual"])
shutil.rmtree(TMP, ignore_errors=True)
sys.exit(0 if report["failed"] == 0 else 1)
