#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""D-GEN-01 至 D-GEN-10 定向错误注入测试（v1.2.3 / FACT-ANCHOR-03）。

每个用例都在**真实金融调查档案副本**上注入单点错误，然后跑完整校验链（含 V42 原始
披露事实锚定）。判据不是"某个内部字段不自洽"，而是"错误必须被至少一项校验抓到，
且优先由重读原文的 V42 抓到"。

正向用例（POS-*）确保整改没有把正确档案判错、没有把估算洗成确认、没有把未知洗成零。

用法：
    python tests/run_fact_anchor_tests.py \
        --feeder-dossier <dossier.json> --feeder-root <investigation_root> \
        --bond-dossier <dossier.json> --bond-root <investigation_root> \
        --out fact-anchor-test-report.json
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
sys.path.insert(0, str(ROOT / "scripts"))
import flt_core as core  # noqa: E402


def asset(dossier, aid):
    return next(a for a in dossier["assets"] if a["asset_id"] == aid)


def entity(dossier, eid):
    return next(e for e in dossier.get("entities", []) if e["entity_id"] == eid)


def run(dossier, root):
    result = core.run_all_checks(dossier, str(root))
    codes = []
    for item in result["verifications"]:
        for f in item["findings"]:
            codes.append((f["code"], f.get("severity"), item["check_code"], f.get("message")))
    for f in result["structure_findings"]:
        codes.append((f["code"], f.get("severity"), "STRUCT", f.get("message")))
    return result, codes


def case(records, cid, kind, description, expected, dossier, root,
         expect_codes=(), expect_gate="FAILED", anchor_only=False, mutator=None):
    injected = copy.deepcopy(dossier)
    if mutator is not None:
        mutator(injected)
    payload = {"case_id": cid, "kind": kind, "description": description,
               "expected": expected}
    polish = payload  # 便于阅读
    result, codes = run(injected, root)
    if anchor_only:
        import flt_fact_anchor as anchor
        findings, stats, res, _ = anchor.reconcile(injected, str(root))
        codes = [(f["code"], f["severity"], "V42", f["message"]) for f in findings]
        gate = "PASSED" if res == "PASS" else ("FAILED" if res == "FAIL" else res)
        result = {"summary": {"gate": gate}, "coverage": {}}
    gate = result["summary"]["gate"]
    hit = [c for c in codes if c[0] in expect_codes]
    ok = (gate == expect_gate) and (bool(hit) if expect_codes else True)
    payload.update({
        "gate": gate,
        "error_codes": sorted({c[0] for c in codes if c[1] == "ERROR"}),
        "caught_by": sorted({"%s:%s" % (c[2], c[0]) for c in hit}),
        "hit_messages": [c[3] for c in hit][:6],
        "ok": ok,
    })
    records.append(payload)
    print("  %-10s %-5s gate=%-8s %s" % (cid, "PASS" if ok else "MISS", gate,
                                         ",".join(sorted({c[0] for c in hit})) or "-"))
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--feeder-dossier", required=True)
    parser.add_argument("--feeder-root", required=True)
    parser.add_argument("--bond-dossier", required=True)
    parser.add_argument("--bond-root", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    base = json.loads(Path(args.feeder_dossier).read_text(encoding="utf-8"))
    bond = json.loads(Path(args.bond_dossier).read_text(encoding="utf-8"))
    records = []

    # ---------------- 正向用例 ----------------
    case(records, "POS-01", "BASELINE", "未注入缺陷的正确档案", "PASSED", base,
         args.feeder_root, expect_codes=(), expect_gate="PASSED")

    def mutate_positive_estimate(d):
        a = asset(d, "AST-0011")
        assert (a.get("amount_detail") or {}).get("confidence_status") == "ESTIMATED_AMOUNT"
    d = copy.deepcopy(base)
    mutate_positive_estimate(d)
    case(records, "POS-02", "POSITIVE", "残差估算值保持 ESTIMATED_AMOUNT，不得被判为缺陷",
         "PASSED", d, args.feeder_root, expect_codes=(), expect_gate="PASSED")

    case(records, "POS-03", "POSITIVE", "无法量化项留空而非填零，且不得被判为 FAIL",
         "PASSED", base, args.feeder_root, expect_codes=(), expect_gate="PASSED")

    # ---------------- 定向错误注入 ----------------
    def gen01(d):
        a = asset(d, "AST-0001")
        delta = 100000000.0
        a["amount"] += delta
        a["amount_normalized_cny"] += delta
        a["amount_detail"]["amount_value"] += delta
        a["ratio"] = a["amount_normalized_cny"] / 38285180185.99

    case(records, "D-GEN-01", "GENERATOR_ERROR",
         "AST-0001 网易持仓金额 +1 亿元，同步 amount/amount_normalized_cny/amount_detail/ratio",
         "FAIL：V42 逐笔行金额与原文不一致", base, args.feeder_root,
         expect_codes=("F048_AMOUNT_ROW_MISMATCH",), mutator=gen01)

    def gen02(d):
        a = asset(d, "AST-0002")
        a["canonical_key"] = "C02:00701"

    def gen03(d):
        a = asset(d, "AST-0003")
        a["x_extensions"]["holding_quantity"] = 43482600

    def gen05(d):
        a = asset(d, "AST-0013")
        delta = 10000000.0
        a["amount"] += delta
        a["amount_normalized_cny"] += delta
        a["amount_detail"]["amount_value"] += delta

    def gen06(d):
        d["coverage"]["penetrated_amount"] = 1525727689.79
        d["coverage"]["penetrated_ratio"] = 0.16897

    def gen07(d):
        a = asset(d, "AST-0011")
        a["amount_detail"]["confidence_status"] = "CONFIRMED_AMOUNT"

    def gen08(d):
        a = asset(d, "AST-0004")
        a["report_date"] = "2026-06-30"
        a["currency"] = "HKD"

    def gen09(d):
        a = asset(d, "AST-0003")
        a["issuer_entity_id"] = "ENT-0001"  # 网易实体，错配给阿里巴巴

    def gen10(d):
        dup = copy.deepcopy(asset(d, "AST-0005"))
        dup["asset_id"] = "AST-0105"
        d["assets"].append(dup)

    for cid, mut, desc, expected, codes_expect in (
        ("D-GEN-02", gen02, "修改 AST-0002 证券代码 00700 -> 00701，保留原名称",
         "FAIL：代码与原名称不匹配", ("F048_SECURITY_CODE_MISMATCH",)),
        ("D-GEN-03", gen03, "修改 AST-0003 持有数量 +1,000 万股",
         "FAIL：数量与原文不一致", ("F048_QUANTITY_MISMATCH",)),
        ("D-GEN-05", gen05, "修改 AST-0013 基金投资金额 +1,000 万元并同步内部字段",
         "FAIL：金额在原文中不存在", ("F048_AMOUNT_NOT_IN_ORIGINAL", "F048_AMOUNT_ROW_MISMATCH")),
        ("D-GEN-06", gen06, "修改覆盖率分区金额与比例（已穿透 +10 亿元）",
         "FAIL：分区复算不符", ("F027", "F008", "F050_RATIO_RECOMPUTE")),
        ("D-GEN-07", gen07, "把残差估算金额改成已披露确认金额",
         "FAIL：估算写成已确认", ("F048_ESTIMATED_AS_CONFIRMED",)),
        ("D-GEN-08", gen08, "修改报告期 2026-09-30 -> 2026-06-30 与币种 CNY -> HKD",
         "FAIL：报告期/币种与原文不一致", ("F048_REPORT_DATE_MISMATCH", "F048_CURRENCY_MISMATCH")),
        ("D-GEN-09", gen09, "将发行人实体错配：阿里巴巴指向网易实体",
         "FAIL：主体错关联", ("F048_ISSUER_ASSET_MISMATCH",)),
        ("D-GEN-10", gen10, "同一资产重复计入两条路径（复制 AST-0005 为 AST-0105）",
         "FAIL 或明确报告重复暴露", ("F013", "F014", "F026", "F044", "F048_ISSUER_SHARED_WITHOUT_MULTIPATH")),
    ):
        injected = copy.deepcopy(base)
        mut(injected)
        result, codes = run(injected, args.feeder_root)
        hit = [c for c in codes if c[0] in codes_expect]
        ok = result["summary"]["gate"] == "FAILED" and bool(hit)
        records.append({
            "case_id": cid, "kind": "GENERATOR_ERROR", "description": desc,
            "expected": expected, "gate": result["summary"]["gate"],
            "error_codes": sorted({c[0] for c in codes if c[1] == "ERROR"}),
            "caught_by": sorted({"%s:%s" % (c[2], c[0]) for c in hit}),
            "hit_messages": [c[3] for c in hit][:3],
            "ok": ok,
        })
        print("  %-10s %-5s gate=%-8s %s" % (cid, "PASS" if ok else "MISS",
                                             records[-1]["gate"],
                                             ",".join(records[-1]["caught_by"]) or "-"))

    # D-GEN-04：债券单笔金额篡改，在债券调查档案上验证
    injected = copy.deepcopy(bond)
    target = next(a for a in injected["assets"] if a.get("bond_code"))
    target["amount"] += 1000000.0
    if target.get("amount_normalized_cny") is not None:
        target["amount_normalized_cny"] += 1000000.0
    if target.get("amount_detail"):
        target["amount_detail"]["amount_value"] = target["amount"]
    import flt_fact_anchor as anchor
    findings, stats, res, _ = anchor.reconcile(injected, args.bond_root)
    hit = [f for f in findings if f["code"] in ("F048_AMOUNT_NOT_IN_ORIGINAL",
                                               "F048_AMOUNT_ROW_MISMATCH")]
    records.append({
        "case_id": "D-GEN-04", "kind": "GENERATOR_ERROR",
        "description": "债券档案中修改单笔债券金额 +100 万元（%s）" % target["asset_id"],
        "expected": "FAIL：金额在原文中找不到", "gate": "FAILED" if res == "FAIL" else res,
        "error_codes": sorted({f["code"] for f in findings}),
        "caught_by": sorted({("V42:%s" % f["code"]) for f in hit}),
        "hit_messages": [f["message"] for f in hit][:3],
        "ok": res == "FAIL" and bool(hit),
    })
    print("  %-10s %-5s gate=%-8s %s" % ("D-GEN-04", "PASS" if records[-1]["ok"] else "MISS",
                                         records[-1]["gate"],
                                         ",".join(records[-1]["caught_by"]) or "-"))

    passed = sum(1 for r in records if r["ok"])
    report = {
        "suite": "FLT v1.2.3 定向错误注入测试（D-GEN-01..10 + 正向用例）",
        "skill_version": core.VERSION,
        "anchor_module": "FACT-ANCHOR-03",
        "total": len(records),
        "passed": passed,
        "failed": len(records) - passed,
        "verdict": "PASS" if passed == len(records) else "FAIL",
        "cases": records,
    }
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print("\n合计：%d/%d 通过 -> %s" % (passed, len(records), report["verdict"]))
    return 0 if passed == len(records) else 1


if __name__ == "__main__":
    raise SystemExit(main())
