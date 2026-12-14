#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 9 个产品专项测试夹具。

注意：这些是 SYNTHETIC_CONTRACT_FIXTURE，不是真实基金/ETF 产品档案，
只用于验证专项规则和验证器行为，不得计入真实产品验收。
"""
from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent / "fixtures" / "product-profiles"
OUT.mkdir(parents=True, exist_ok=True)


def base(did, code, name, l2, net=1_000_000_000):
    return {
        "dossier_id": did,
        "schema_version": "1.2.0",
        "data_quality_flag": "SYNTHETIC_CONTRACT_FIXTURE_NOT_REAL",
        "as_of_date": "2026-12-12",
        "subject_product_id": "PRD-" + did,
        "producer": {"platform": "SYNTHETIC", "model": "CONTRACT_TEST"},
        "products": [{
            "product_id": "PRD-" + did, "product_name": name, "product_type": l2,
            "report_date": "2026-09-30", "net_assets": net, "disclosure_scope": "FULL_PORTFOLIO",
            "freshness_status": "CURRENT",
        }],
        "product_classification": {
            "product_type_l1": "PUBLIC_MUTUAL_FUND", "product_type_l2": l2,
            "classification_status": "CONFIRMED", "classification_confidence": 0.9,
            "classification_evidence": ["EV-SYN-1"], "classification_basis": "合成夹具，仅测试规则",
        },
        "assets": [],
    }


def alloc(rows):
    return [{"name": n, "amount": a, "ratio": r} for n, a, r in rows]


def fund_profile(code, nav, units, allocation, top10=(), top5=(), level="TOP10"):
    return {
        "fund_code": code, "manager": "合成基金管理人", "custodian": "合成托管人",
        "nav": nav, "units": units, "holding_disclosure_level": level,
        "asset_allocation": alloc(allocation),
        "top10_stocks": [{"code": c, "name": n, "amount": a, "ratio": r} for c, n, a, r in top10],
        "top5_bonds": [{"code": c, "name": n, "amount": a, "ratio": r} for c, n, a, r in top5],
        "report_date": "2026-09-30", "source_id": "EV-SYN-1", "evidence_id": "EV-SYN-1",
    }


# 1 equity
d = base("SYN-EQUITY-001", "000001", "合成股票型基金", "EQUITY_FUND")
d["fund_profile"] = fund_profile(
    "000001", 1_000_000_000, 500_000_000,
    [("股票", 900_000_000, 0.90), ("现金", 90_000_000, 0.09)],
    top10=[("600000", "合成银行", 200_000_000, 0.20), ("000002", "合成地产", 100_000_000, 0.10)],
)
(OUT / "synthetic-equity-fund.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 2 bond
d = base("SYN-BOND-001", "110001", "合成债券型基金", "BOND_FUND")
d["fund_profile"] = fund_profile(
    "110001", 1_000_000_000, 400_000_000,
    [("债券", 850_000_000, 0.85), ("现金", 140_000_000, 0.14)],
    top5=[("102600001", "合成城投债", 200_000_000, 0.20), ("102600002", "合成公司债", 150_000_000, 0.15),
          ("102600003", "合成中期票据", 100_000_000, 0.10), ("102600004", "合成短融", 80_000_000, 0.08),
          ("102600005", "合成金融债", 70_000_000, 0.07)],
)
(OUT / "synthetic-bond-fund.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 3 money
d = base("SYN-MMF-001", "000002", "合成货币市场基金", "MONEY_MARKET_FUND")
d["fund_profile"] = fund_profile(
    "000002", 1_000_000_000, 1_000_000_000,
    [("银行存款", 600_000_000, 0.60), ("同业存单", 250_000_000, 0.25), ("债券", 140_000_000, 0.14)],
)
(OUT / "synthetic-money-market-fund.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 4 index
d = base("SYN-INDEX-001", "160001", "合成指数基金", "INDEX_FUND")
d["fund_profile"] = fund_profile(
    "160001", 1_000_000_000, 500_000_000,
    [("股票", 950_000_000, 0.95), ("现金", 40_000_000, 0.04)],
    top10=[("600%03d" % i, "合成成份%d" % i, 60_000_000, 0.06) for i in range(1, 11)],
)
(OUT / "synthetic-index-fund.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 5 ETF physical
d = base("SYN-ETF-PHYS-001", "510001", "合成沪深300ETF", "ETF")
etf = {
    "fund_code": "510001", "tracked_index": "沪深300", "index_provider": "合成指数公司",
    "replication_method": "FULL_REPLICATION", "pcf_date": "2026-10-08",
    "holding_report_date": "2026-09-30", "creation_redemption_unit": 1000000,
    "actual_holdings": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.10} for i in range(1, 6)],
    "index_constituents": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.10 + (0.001 if i == 1 else 0)}
                           for i in range(1, 6)],
    "pcf": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.10} for i in range(1, 6)],
    "cash_substitution": [{"code": "CASH", "name": "现金替代", "weight": 0.02}],
    "tracking_error": 0.0012,
}
d["etf_profile"] = etf
(OUT / "synthetic-etf-physical.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 6 ETF sampling
d = base("SYN-ETF-SAMPLE-001", "510002", "合成抽样复制ETF", "ETF")
d["etf_profile"] = {
    "fund_code": "510002", "tracked_index": "中证500", "index_provider": "合成指数公司",
    "replication_method": "SAMPLING_REPLICATION", "pcf_date": "2026-10-08",
    "holding_report_date": "2026-09-30", "creation_redemption_unit": 1000000,
    "actual_holdings": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.15} for i in range(1, 5)],
    "index_constituents": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.10} for i in range(1, 7)],
    "pcf": [{"code": "600%03d" % i, "name": "成份%d" % i, "weight": 0.10} for i in range(1, 7)],
    "cash_substitution": [{"code": "CASH", "name": "现金替代", "weight": 0.25}],
    "tracking_error": 0.0035,
}
(OUT / "synthetic-etf-sampling.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 7 ETF feeder
d = base("SYN-ETF-FEEDER-001", "510003", "合成ETF联接基金", "ETF_FEEDER_FUND")
d["fund_profile"] = fund_profile(
    "510003", 500_000_000, 400_000_000,
    [("目标ETF", 450_000_000, 0.90), ("现金", 40_000_000, 0.08)],
)
d["etf_profile"] = {
    "feeder_relationship": {"target_etf": "AST-TARGET-ETF", "holding_ratio": 0.90},
    "pcf_date": None, "holding_report_date": "2026-09-30",
}
d["assets"] = [{
    "asset_id": "AST-TARGET-ETF", "node_type": "ETF", "fund_code": "510300",
    "asset_name": "合成目标ETF", "amount": 450_000_000,
    "etf_profile": {
        "fund_code": "510300", "tracked_index": "沪深300", "replication_method": "FULL_REPLICATION",
        "holding_report_date": "2026-09-30", "pcf_date": "2026-10-08",
        "actual_holdings": [{"code": "600001", "name": "成份1", "weight": 0.20}],
        "index_constituents": [{"code": "600001", "name": "成份1", "weight": 0.20}],
        "pcf": [{"code": "600001", "name": "成份1", "weight": 0.20}],
        "cash_substitution": [],
    },
}]
(OUT / "synthetic-etf-feeder.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 8 FOF
d = base("SYN-FOF-001", "160002", "合成FOF", "FOF", net=800_000_000)
d["fund_profile"] = fund_profile(
    "160002", 800_000_000, 600_000_000,
    [("基金投资", 760_000_000, 0.95), ("现金", 20_000_000, 0.025)],
)
d["assets"] = [
    {"asset_id": "AST-CHILD-1", "node_type": "FUND", "fund_code": "000001", "asset_name": "合成子基金一",
     "amount": 500_000_000, "fund_profile": fund_profile("000001", 1_000_000_000, 500_000_000,
                                                        [("股票", 900_000_000, 0.90)])},
    {"asset_id": "AST-CHILD-2", "node_type": "ETF", "fund_code": "510001", "asset_name": "合成子ETF",
     "amount": 200_000_000, "etf_profile": {"fund_code": "510001", "replication_method": "FULL_REPLICATION",
                                            "holding_report_date": "2026-09-30", "pcf_date": "2026-10-08",
                                            "actual_holdings": [{"code": "600001", "name": "成份1", "weight": 0.2}],
                                            "index_constituents": [{"code": "600001", "name": "成份1", "weight": 0.2}],
                                            "pcf": [{"code": "600001", "name": "成份1", "weight": 0.2}],
                                            "cash_substitution": []}},
]
(OUT / "synthetic-fof.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# 9 REIT
d = base("SYN-REIT-001", "508001", "合成基础设施REIT", "REIT_FUND", net=2_000_000_000)
d["reit_profile"] = {
    "fund_code": "508001", "property_type": "产业园区", "property_count": 2,
    "valuation_amount": 2_500_000_000, "net_assets": 2_000_000_000,
    "occupancy_rate": 0.92, "distribution_rate": 0.95, "report_date": "2026-09-30",
}
(OUT / "synthetic-reit.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

print("generated", len(list(OUT.glob("*.json"))), "fixtures to", OUT)
