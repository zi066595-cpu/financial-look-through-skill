# -*- coding: utf-8 -*-
"""派生交付物一致性测试（DETERMINISTIC_PROGRAM_TEST）。

只检查结构与数值一致性，不判断任何金融语义。
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ARCH = os.path.join(ROOT, "investigation_corrected", "AI-INVESTIGATION-ARCHIVE")
DOSSIER = os.path.join(ARCH, "01_原始资料", "dossier.json")

records = []


def case(cid, name, ok, detail=""):
    records.append({"id": cid, "name": name, "ok": bool(ok), "detail": str(detail)})


def main():
    d = json.load(open(DOSSIER, encoding="utf-8"))
    md = open(os.path.join(ARCH, "04_调查报告", "report.md"), encoding="utf-8").read()
    rj = json.load(open(os.path.join(ARCH, "04_调查报告", "report.json"), encoding="utf-8"))
    ei = json.load(open(os.path.join(ARCH, "03_证据索引", "evidence_index.json"), encoding="utf-8"))

    case("A01", "report.md 不含占位/废弃金额（99,999,999.99 / 180,591,672.87）",
         "99,999,999.99" not in md and "180,591,672.87" not in md,
         [x for x in ("99,999,999.99", "180,591,672.87") if x in md])

    tl = d["products"][0]["total_liabilities_detail"]["amount_interval"]
    case("A02", "report.md 总负债同时给出点估计与区间",
         "126,588,938.68" in md and "{:,.2f}".format(tl[0]) in md and "{:,.2f}".format(tl[1]) in md,
         tl)

    case("A03", "report.json 会计区间与 dossier 一致",
         rj["accounting"]["total_liabilities_interval"] == tl
         and rj["accounting"]["total_assets_interval"] == d["products"][0]["total_assets_detail"]["amount_interval"],
         rj["accounting"]["total_liabilities_interval"])

    claims_ok = all(e.get("claims") for e in d["evidence"])
    case("A04", "31 条证据均有逐 claim 映射", len(d["evidence"]) == 31 and claims_ok,
         sum(1 for e in d["evidence"] if e.get("claims")))

    pubs = {e.get("publisher") for e in d["evidence"]}
    case("A05", "publisher 非批量同值", len(pubs) > 3, len(pubs))

    case("A06", "evidence_index 条数与 dossier 一致且含 span",
         ei["count"] == 31 and all((e.get("entity_spans") is not None) for e in ei["evidence"]),
         ei["count"])

    rc = rj["relation_coverage"]
    case("A07", "关系边覆盖统计自洽（21+12+0=33）",
         rc["independently_verified"] + rc["evidence_supported_only"] + rc["no_evidence"] == rc["total"] == 33,
         rc)

    rep = {"suite": "FLT v1.2.1 artifact consistency (DETERMINISTIC_PROGRAM_TEST)",
           "total": len(records), "passed": sum(1 for r in records if r["ok"]),
           "failed": sum(1 for r in records if not r["ok"]), "tests": records}
    json.dump(rep, open(os.path.join(ROOT, "skill", "FLT-v1.2.1-DELIVERY-REPAIR-01",
                                     "tests", "artifact-test-report.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)
    print(json.dumps({k: rep[k] for k in ("suite", "total", "passed", "failed")}, ensure_ascii=False, indent=2))
    for r in records:
        print("%s %-52s %s" % ("PASS" if r["ok"] else "FAIL", r["name"], r["detail"]))
    sys.exit(0 if rep["failed"] == 0 else 1)


if __name__ == "__main__":
    main()
