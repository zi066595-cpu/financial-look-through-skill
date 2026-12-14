#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FLT core library (Financial Look-through).

零第三方依赖，Python 3.9+。所有函数是确定性的：不联网、不读系统时间，
时间基准一律来自 dossier.as_of_date，保证测试可复算。
"""

from __future__ import annotations

import hashlib
import difflib
import json
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from datetime import date
from pathlib import Path

VERSION = "1.2.5"
SCHEMA_VERSION = "1.2.2"

# ---------------------------------------------------------------- 枚举常量

PRODUCT_TYPES = [
    # 兼容 v1.1.0 的简写
    "BANK_WEALTH", "TRUST_PLAN", "PUBLIC_FUND", "BOND_FUND", "PRIVATE_FUND",
    "INSURANCE_AMC", "BROKER_AMC", "FUND_ACCOUNT", "OTHER_AMC",
    # L1
    "BANK_WEALTH_MANAGEMENT", "PUBLIC_MUTUAL_FUND", "TRUST_PRODUCT",
    "SECURITIES_ASSET_MANAGEMENT", "INSURANCE_ASSET_MANAGEMENT", "REIT",
    "BOND", "STOCK", "CASH_AND_DEPOSIT", "STRUCTURED_PRODUCT",
    "OTHER_FINANCIAL_PRODUCT",
    # L2：银行理财
    "FIXED_INCOME_WEALTH", "EQUITY_WEALTH", "HYBRID_WEALTH",
    "CASH_MANAGEMENT_WEALTH", "CLOSED_END_WEALTH", "OPEN_END_WEALTH",
    "MINIMUM_HOLDING_WEALTH",
    # L2：公募基金
    "EQUITY_FUND", "HYBRID_FUND", "MONEY_MARKET_FUND", "INDEX_FUND", "ETF",
    "ETF_FEEDER_FUND", "FOF", "QDII_FUND", "COMMODITY_FUND",
    "OTHER_PUBLIC_FUND", "REIT_FUND",
]

NODE_TYPES = [
    "PRODUCT", "TRUST", "FUND", "AMC", "BOND", "ISSUER", "DEBTOR", "ENTITY",
    "DEPOSIT", "CASH", "OTHER", "UNKNOWN", "ETF", "INDEX", "REIT",
    "CATEGORY", "ASSET_POOL", "SPV", "FUND_MANAGER", "CUSTODIAN",
    "RESIDUAL_AGGREGATE", "UNKNOWN_ISSUER_AGGREGATE",   # v1.2.3 FACT-ANCHOR-03 语义扩展
]

CARRIER_TYPES = {"PRODUCT", "TRUST", "FUND", "AMC", "ETF", "REIT", "ASSET_POOL"}

RELATION_TYPES = [
    "INVESTS_IN", "HOLDS", "ISSUED_BY", "OWED_BY", "MANAGED_BY",
    "GUARANTEED_BY", "CONTROLLED_BY", "RELATED_TO",
    "CUSTODIED_BY", "TRACKS_INDEX", "CONTAINS_ASSET", "FEEDS_INTO",
    "UNDERLYING_OF", "RELATED_PARTY_OF",
]

LOOK_THROUGH_STATUSES = [
    "NOT_STARTED", "IDENTIFIED", "PARTIAL", "FULL", "UNDISCLOSED", "UNAVAILABLE",
    "AMBIGUOUS", "CONFLICTED", "STALE", "NOT_APPLICABLE", "IDENTIFIED_UNRESOLVED",
]

VERIFICATION_STATUSES = [
    "UNVERIFIED", "PASS", "FAIL", "PARTIAL", "NOT_VERIFIABLE", "CONFLICT",
]

VERIFICATION_RESULTS = ["PASS", "FAIL", "PARTIAL", "NOT_VERIFIABLE", "CONFLICT", "NOT_APPLICABLE"]

CLAIM_TYPES = [
    "PRODUCT_IDENTITY", "PRODUCT_STRATEGY", "HOLDING_AMOUNT", "HOLDING_RATIO",
    "BOND_IDENTITY", "ISSUER_IDENTITY", "GUARANTOR_RELATION",
    "CHENGTOU_CLASSIFICATION", "REAL_ESTATE_CLASSIFICATION",
    "LOOK_THROUGH_RELATION", "RISK_CONCLUSION", "MARKET_CONTEXT", "OTHER",
]

EVIDENCE_LEVELS = ["E1", "E2", "E3", "E4", "E5"]

SOURCE_TIERS = ["P0", "P1", "P2", "P3", "P4", "P5"]

RISK_CATEGORIES = [f"R{i:02d}" for i in range(1, 13)]

CHECK_CODES = [f"V{i:02d}" for i in range(1, 50)]

ASSET_CLASSES = [
    "A01", "A02", "A03", "A04", "A99",
    "B01", "B02", "B03", "B04", "B05", "B06", "B07", "B08", "B09", "B10", "B99",
    "C01", "C02", "C03", "C04", "C05", "C99",
    "D01", "D02", "D03", "D04", "D05", "D06", "D07", "D08", "D99",
    "E01", "E02", "E03", "E04", "E05", "E06", "E07", "E08", "E99",
    "F01", "F02", "F03", "F04", "F99",
    "G01", "G02", "G03", "G99", "H00", "H01", "H99",
]

ISSUER_SECTORS = [
    "LOCAL_GOVERNMENT", "GOVERNMENT_FINANCING_PLATFORM", "REAL_ESTATE",
    "FINANCIAL_INSTITUTION", "INDUSTRIAL_CORPORATE", "UTILITY_INFRASTRUCTURE",
    "SOVEREIGN_SUPRANATIONAL", "OTHER", "UNKNOWN",
]

DISCLOSURE_SCOPES = ["FULL_PORTFOLIO", "TOP10", "TOP5", "PARTIAL", "AGGREGATE_ONLY", "UNKNOWN"]

DENOMINATOR_BASES = ["DISCLOSED_PORTFOLIO", "PRODUCT_NET_ASSETS", "PRODUCT_TOTAL_ASSETS", "NOT_COMPUTABLE"]

AMOUNT_TYPES = [
    "PRODUCT_NET_ASSETS", "PRODUCT_TOTAL_ASSETS", "PRODUCT_TOTAL_LIABILITIES",
    "HOLDING_MARKET_VALUE", "CARRIER_NET_ASSETS",
    "CARRIER_HOLDING_MARKET_VALUE", "TRUST_LOAN_PRINCIPAL", "DEBT_BALANCE",
    "BOND_PAR_VALUE", "BOND_VALUATION", "RECEIVABLE_AMOUNT", "FUND_UNITS",
    "ASSET_POOL_BALANCE", "OUTSTANDING_BALANCE", "CASH_BALANCE",
    "CALCULATED_EXPOSURE", "RESIDUAL_UNDISCLOSED", "OTHER_DISCLOSED_AMOUNT",
]

# v1.2.1-FINANCIAL-SEMANTICS-REPAIR（V32）：持仓状态必须与「披露出现过」分离。
# DISCLOSED_REFERENCE_ONLY：仅在关联交易/承销/线索类披露中出现，未证明产品持有；
# HOLDING_STATUS_UNCONFIRMED：有部分线索，不足以确认；
# CONFIRMED_HOLDING：有报告期末持仓类披露直接支持；
# FORMER_HOLDING：曾持有、期末已退出；
# HOLDING_STATUS_UNKNOWN：证据不足且无法归类。
HOLDING_STATUSES = [
    "DISCLOSED_REFERENCE_ONLY", "HOLDING_STATUS_UNCONFIRMED", "CONFIRMED_HOLDING",
    "FORMER_HOLDING", "HOLDING_STATUS_UNKNOWN",
]

# 金额来源口径（V31）：披露值 / 派生值 / 估算值不得混用
AMOUNT_ORIGINS = [
    "DISCLOSED", "DERIVED", "DERIVED_ESTIMATE", "ESTIMATED", "UPPER_BOUND", "UNQUANTIFIED",
]

AMOUNT_UNITS = ["YUAN", "WAN_YUAN", "YI_YUAN"]

AMOUNT_STATUSES = [
    "CONFIRMED_AMOUNT", "ESTIMATED_AMOUNT", "UPPER_BOUND_AMOUNT",
    "UNQUANTIFIED_AMOUNT",
]

VIEW_TYPES = [
    "DIRECT_HOLDINGS", "PRE_LOOKTHROUGH", "POST_LOOKTHROUGH",
    "AGGREGATED_HOLDINGS", "CATEGORY_AGGREGATION", "HISTORICAL_SNAPSHOT",
]

SHARE_STATUSES = [
    "VERIFIED_SHARE", "SOLE_INVESTOR_PRESUMPTION", "SINGLE_ASSET_CONDUIT_PRESUMPTION",
    "SHARE_UNAVAILABLE", "SHARE_CONFLICTED",
]

# v1.2.1：顶层直接持有与嵌套载体份额语义分离
SHARE_SCOPES = ["TOP_LEVEL_DIRECT", "NESTED_CARRIER", "NOT_APPLICABLE"]

# v1.2.1：披露范围（类别汇总 / 逐笔明细 / 前 N 大 / 部分 / 重叠）
ASSET_DISCOPE_TYPES = [
    "FULL_DETAIL", "CATEGORY_AGGREGATE", "TOP_N_DETAIL", "PARTIAL_DETAIL",
    "OVERLAPPING_DISCLOSURE", "OVERLAP_UNRESOLVED", "UNKNOWN",
]
ASSET_DISCLOSURE_SCOPES = ASSET_DISCOPE_TYPES

# 类别汇总与逐笔明细的范围关系
OVERLAP_STATUSES = [
    "NO_OVERLAP", "CONTAINS_ITEMIZED", "CONTAINED_BY_CATEGORY",
    "PARTIAL_OVERLAP", "OVERLAP_UNRESOLVED", "NOT_APPLICABLE",
]

# 无嵌套载体的合法理由（空数组必须附带理由）
NO_CARRIER_REASONS = ["NO_NESTING", "DIRECT_ASSET_HOLDING", "INDEX_DIRECT", "OTHER"]

RISK_CONFIDENCES = ["CONFIRMED", "PROBABLE", "SUSPECTED", "UNKNOWN", "EXCLUDED"]

# 风险属性与资产类别分离：属性只能由证据确认，不得由 asset_class 自动推导
RISK_ATTRIBUTES = [
    "LGFV_EXPOSURE", "REAL_ESTATE_EXPOSURE", "LOW_RATING_CREDIT",
    "REGIONAL_CONCENTRATION", "INDUSTRY_CONCENTRATION", "LIQUIDITY_RISK",
    "MATURITY_MISMATCH",
]

# 会计口径
BALANCE_IDENTITY_STATUSES = ["BALANCED", "UNBALANCED", "NOT_COMPUTABLE", "NOT_DISCLOSED"]

FRESHNESS_STATUSES = [
    "CURRENT", "RECENT", "AGING", "STALE", "SUPERSEDED", "UNKNOWN_FRESHNESS",
]

CLASSIFICATION_STATUSES = ["CONFIRMED", "PROBABLE", "AMBIGUOUS", "CONFLICTED", "UNAVAILABLE"]
RULE_PACK_STATUSES = ["IMPLEMENTED", "PARTIAL", "INTERFACE_ONLY", "NOT_IMPLEMENTED"]
BOND_MAPPING_STATUSES = [
    "UNIQUE_MAPPING", "MULTIPLE_CANDIDATES", "CODE_CONFLICT", "NAME_CHANGED",
    "ISSUER_RENAMED", "HISTORICAL_ISSUER", "UNAVAILABLE",
]
SEARCH_STATUSES = ["FOUND", "NO_RESULT", "FAILED", "BLOCKED", "NOT_APPLICABLE"]

CATEGORY_TYPES = [
    "BANK_DEPOSIT", "NCD", "TREASURY_BOND", "LOCAL_GOVERNMENT_BOND",
    "FINANCIAL_BOND", "TIER2_CAPITAL_BOND", "PERPETUAL_BOND", "ENTERPRISE_BOND",
    "CORPORATE_BOND", "MEDIUM_TERM_NOTE", "SHORT_TERM_NOTE", "TRUST_LOAN",
    "ENTRUSTED_LOAN", "RECEIVABLE", "CONSUMER_LOAN_POOL", "MORTGAGE_LOAN_POOL",
    "STOCK", "ETF", "PUBLIC_FUND", "REIT", "OTHER_CATEGORY",
]

DISCLOSURE_LEVELS = ["FULL_PORTFOLIO", "TOP10", "TOP5", "PARTIAL", "AGGREGATE_ONLY", "CATEGORY_ONLY", "UNKNOWN"]

DELIVERABLE_REQUIRED = [
    "02_结构化持仓/holdings.json",
    "02_结构化持仓/holdings.csv",
    "02_结构化持仓/asset_relationships.json",
    "02_结构化持仓/exposure_summary.json",
    "02_结构化持仓/asset-graph.mmd",
    "03_证据索引/evidence_index.json",
    "03_证据索引/evidence_index.csv",
    "03_证据索引/evidence-register.csv",
    "03_证据索引/source_manifest.json",
    "03_证据索引/retrieval_plan.json",
    "04_调查报告/report.json",
    "04_调查报告/report.md",
    "05_验证记录/verification.json",
    "05_验证记录/validation_results.json",
    "MANIFEST.json",
]

SEVERITY_DEFAULT = {
    "F001": "ERROR", "F002": "ERROR", "F003": "ERROR", "F004": "ERROR",
    "F005": "ERROR", "F006": "ERROR", "F007": "WARN", "F008": "ERROR",
    "F009": "WARN", "F010": "ERROR", "F011": "ERROR", "F012": "ERROR",
    "F013": "ERROR", "F014": "ERROR", "F015": "ERROR", "F016": "ERROR",
    "F017": "ERROR", "F018": "ERROR", "F019": "ERROR", "F020": "ERROR",
    "F021": "WARN", "F022": "ERROR", "F023": "ERROR", "F024": "ERROR",
    "F025": "ERROR", "F026": "ERROR", "F027": "ERROR", "F028": "ERROR",
    "F029": "ERROR", "F030": "ERROR", "F031": "ERROR", "F032": "ERROR",
    "F033": "ERROR", "F034": "ERROR",
    # v1.2.1-FINANCIAL-SEMANTICS-REPAIR：V29–V38
    "F035": "ERROR", "F036": "ERROR", "F037": "ERROR", "F038": "ERROR",
    "F039": "ERROR", "F040": "ERROR", "F041": "ERROR", "F042": "ERROR",
    "F043": "ERROR", "F044": "ERROR",
    # v1.2.1-FINAL-REPORT-RECONCILIATION：V39–V41（仅补正证据映射、残差口径、区间传播）
    "F045": "ERROR", "F046": "ERROR", "F047": "ERROR",
    # v1.2.5-FINANCIAL-SEMANTICS-AND-CHINESE-OPTIMIZATION：V47–V49
    # F053–F054 日期语义；F055–F056 载体清单与法律形式；F057–F060 费用口径。
    "F053": "ERROR", "F054": "ERROR",
    "F055": "ERROR", "F056": "ERROR",
    "F057": "ERROR", "F058": "ERROR", "F059": "ERROR", "F060": "ERROR",
    # 仅告警：取得日早于发布日、推断法律形式未写依据，均可能是可解释的编辑状态，
    # 但必须在报告中显式披露，不得静默通过。
    "F053_RETRIEVAL_BEFORE_PUBLICATION": "WARN",
    "F053_LAST_UPDATED_BEFORE_RETRIEVAL": "WARN",
    "F055_LEGAL_FORM_NO_BASIS": "WARN",
    "F060_DOUBLE_DEDUCTION_GUARD_MISSING": "WARN",
}

CHECK_OF = {
    "F001": "V04", "F002": "V04", "F003": "V05", "F004": "V14", "F005": "V11",
    "F006": "V10", "F007": "V10", "F008": "V04", "F009": "V02", "F010": "V01",
    "F011": "V03", "F012": "V06", "F013": "V07", "F014": "V10", "F015": "V12",
    "F016": "V12", "F017": "V15", "F018": "V08", "F019": "V09", "F020": "V12",
    "F021": "V13", "F022": "V02", "F023": "V17", "F024": "V18", "F025": "V19",
    "F026": "V20", "F027": "V21", "F028": "V22", "F029": "V23", "F030": "V24",
    "F031": "V25", "F032": "V26", "F033": "V27", "F034": "V28",
    "F035": "V29", "F036": "V30", "F037": "V31", "F038": "V32",
    "F039": "V33", "F040": "V34", "F041": "V35", "F042": "V36",
    "F043": "V37", "F044": "V38",
    "F045": "V39", "F046": "V40", "F047": "V41",
    "F048": "V42", "F049": "V43", "F050": "V44", "F051": "V45", "F052": "V46",
    "F053": "V47", "F054": "V47",
    "F055": "V48", "F056": "V48",
    "F057": "V49", "F058": "V49", "F059": "V49", "F060": "V49",
}

CHECK_METHOD = {
    "V01": "登记编码/管理人/成立日交叉核对，名称相似度分列",
    "V02": "报告期、发布日、访问日三链核对；以 as_of_date 计算时效",
    "V03": "资产原始名称在证据原文中归一化子串定位",
    "V04": "金额单位换算、外币折算、逐项与合计复算",
    "V05": "披露比例与 金额/分母 独立重算，误差 ≤0.5pp",
    "V06": "债券代码格式、ISIN 校验位、OCR 易错字符、原文核对",
    "V07": "发行人/担保人分离核对，关系与主体名称一致",
    "V08": "城投四维证据计数（D1–D4），每维 ≥E2",
    "V09": "房地产主营构成/行业分类证据核对",
    "V10": "节点—关系闭合、载体状态、环检测、深度上限",
    "V11": "canonical_key 跨层/同层重复检测与多路径核算",
    "V12": "证据引用、充分性矩阵、页码与归档齐全性",
    "V13": "缺口登记完整性、分区恒等式",
    "V14": "分母口径、比率复算、前十大分母禁令、跨期混算",
    "V15": "归档 SHA-256 重算与清单完整性",
    "V16": "跨期快照对齐、单位/口径一致、变动复算",
    "V17": "风险敞口沿资产路径逐层复算；金额类型/币种/报告期/金额状态勾稽；F023",
    "V18": "载体份额状态、上下界与推定证据完整性；父持有比例与底层配置比例分离；F024",
    "V19": "债券代码—发行人官方主档映射、候选唯一性与更名沿革；F025",
    "V20": "DIRECT/PRE/POST/AGGREGATED 视图隔离、经济敞口重复与多路径合并；F026",
    "V21": "五分区互斥、同分母、同口径、恒等式与未知金额披露；F027",
    "V22": "CATEGORY_LEVEL 类别级资产与逐笔资产边界、金额与状态；F028",
    "V23": "承诺交付物完整性、派生文件可重建性与 MANIFEST 哈希；F029",
    "V24": "按产品类型/资料类型/披露周期的时效判定与历史快照隔离；F030",
    "V25": "retrieval_plan 完整性、检索失败与资料不存在的区分；F031",
    "V26": "跨平台结构 diff、关键事实/金额/证据一致性；F032",
    "V27": "调查时点、报告期、估值日、资料发布/获取日分离与交叉核对；F033",
    "V28": "资产类别与风险属性分离、风险确认状态证据充分性；F034",
    "V29": "资产负债恒等式来源核验：披露值/派生值/估算值分离，派生闭环不得充当勾稽证据；F035",
    "V30": "资产/负债/净资产语义区分：净资产不得作资产分母，负债不得计入资产，残差不得命名为未披露资产；F036",
    "V31": "金额来源与精度属性：amount_type 与 confidence_status 一致性、四舍五入比例反算区间、派生金额标注；F037",
    "V32": "关联交易披露与持仓状态区分：holding_status 必填、面额与市值口径隔离、参考证券不得计入持仓；F038",
    "V33": "载体权益比例与穿透折算：无份额证据不得按 100% 折算或计入敞口；F039",
    "V34": "载体至债务人/发行人关系边完整性：主体节点必须有证据支持的入边，OWED_BY 需债务证据；F040",
    "V35": "证据指针语义：related_asset_id 必须被该资产引用、页码/表位/原文齐备、哈希可复核；F041",
    "V36": "报告与 dossier 一致性：报告关键数字/状态/关系必须回溯 dossier 且标注派生属性；F042",
    "V37": "风险敞口与资产分区语义一致性：分区金额不得直接充当风险敞口，敞口不得超过经济权益；F043",
    "V38": "载体与底层资产重复计量：母产品份额、载体底层、债务人债权同时出现时的层级互斥；F044",
    "V39": "证据—主体映射：一条证据不得指向互相矛盾的主体；多主体文件必须有 span；发布主体角色不得批量同构；F045",
    "V40": "残差口径：面额不得与市值残差互抵，残差必须标 UNALLOCATED_DISCLOSURE_RESIDUAL / AMOUNT_NOT_PRECISELY_IDENTIFIABLE；F046",
    "V41": "区间传播：上游金额为估算/派生时，下游负债与比率必须携带区间端点，且不得以精确值展示；F047",
    "V42": "原始披露事实锚定：重读归档原文，逐笔金额/数量/代码/币种/报告期存在性、邻域绑定、行合计与残差复算；F048",
    "V43": "事实比对登记：逐笔资产必须有原始披露—报告比对记录，MATCH 必须六项口径一致且有容差依据；F049",
    "V44": "覆盖率分层：产品层/底层披露层/发行人层/敞口层分别给分子分母口径来源与重叠声明，不得跨层混算；F050",
    "V45": "敞口系数语义：实际份额/净资产口径估算/总资产分配系数/模型估算四类分离，估算系数折算金额不得标为已确认；F051",
    "V46": "残差节点语义：汇总残差与未知发行人资产不得表达为已识别法律实体，不得生成发行人主体边；F052",
    "V47": "日期语义：持仓日、净值日、发布日、取得日、档案更新日分列；净值不得缺日期、不得互相覆盖、不得默认等于持仓日；F053/F054",
    "V48": "载体清单：逐项载体去重计数、分类合计等于总数、管理人数与载体数分列、法律形式有证据、规则包存在且适用边界已声明；F055/F056",
    "V49": "费用口径：计费基数、合同名义费率、时点折算费率、期间实际费用、分摊证据、费前费后收益率与重复扣费；F057–F060",
}

CLASS_NAMES = {
    "A": "现金及等价物", "B": "债券", "C": "权益类", "D": "资管产品及载体",
    "E": "非标债权与另类", "F": "商品及衍生品", "G": "其他资产", "H": "未识别",
}

UNIT_MULTIPLIER = {"YUAN": 1, "WAN_YUAN": 10000, "YI_YUAN": 100000000}

MIN_EVIDENCE_FOR_CLAIM = {
    "PRODUCT_IDENTITY": {"E1", "E2"},
    "PRODUCT_STRATEGY": {"E1", "E2"},
    "HOLDING_AMOUNT": {"E1", "E2"},
    "HOLDING_RATIO": {"E1", "E2"},
    "BOND_IDENTITY": {"E1", "E2"},
    "ISSUER_IDENTITY": {"E1", "E2"},
    "GUARANTOR_RELATION": {"E1", "E2"},
    "CHENGTOU_CLASSIFICATION": {"E1", "E2"},
    "REAL_ESTATE_CLASSIFICATION": {"E1", "E2"},
    "LOOK_THROUGH_RELATION": {"E1", "E2"},
    "RISK_CONCLUSION": {"E1", "E2", "E3"},
    "MARKET_CONTEXT": {"E1", "E2", "E3", "E4"},
    "OTHER": {"E1", "E2", "E3", "E4", "E5"},
}

# ---------------------------------------------------------------- 基础工具


def load_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def dump_json(obj, path=None):
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)
    if path:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text + "\n")
    return text


def norm_text(value):
    """归一化：NFKC、去空白、去常见标点、小写。用于名称比对，不用于展示。"""
    text = unicodedata.normalize("NFKC", value or "")
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[，。、；：（）()\[\]【】《》\"'“”‘’·\-—–_/]", "", text)
    return text.lower()


def parse_date(value):
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def days_between(a, b):
    da, db = parse_date(a), parse_date(b)
    if not da or not db:
        return None
    return (db - da).days


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 256), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finding(code, message, target_type="", target_id="", location="", severity=None,
            check=None, **extra):
    """统一的 finding 构造器。extra 允许携带 claimed/recomputed/original/detail 等
    证据字段（v1.2.3 起 V42–V46 需要给出"声明值 / 原文值 / 差额"，便于第三方复核）。"""
    item = {
        "code": code,
        "severity": severity or SEVERITY_DEFAULT.get(code, "ERROR"),
        "message": message,
        "target_type": target_type,
        "target_id": target_id,
        "location": location,
        "check": check or CHECK_OF.get(code, ""),
    }
    for key, value in extra.items():
        if value is not None:
            item[key] = value
    return item


def error_findings(findings):
    return [f for f in findings if f["severity"] == "ERROR"]


def isin_check_digit_ok(code):
    """校验 ISIN 校验位（Luhn 变体）。"""
    if not isinstance(code, str) or len(code) != 12:
        return False
    expanded = ""
    for ch in code.upper():
        if ch.isdigit():
            expanded += ch
        elif "A" <= ch <= "Z":
            expanded += str(ord(ch) - 55)
        else:
            return False
    total = 0
    for i, ch in enumerate(reversed(expanded)):
        digit = int(ch)
        if i % 2 == 1:
            digit *= 2
            if digit > 9:
                digit -= 9
        total += digit
    return total % 10 == 0


def _default_amount_type(obj, kind="asset"):
    if kind == "risk":
        return "CALCULATED_EXPOSURE"
    cls = (obj.get("asset_class") or "").upper()
    node = (obj.get("node_type") or "").upper()
    if cls.startswith("A"):
        return "CASH_BALANCE"
    if cls.startswith("B"):
        return "BOND_VALUATION"
    if cls.startswith("E01"):
        return "TRUST_LOAN_PRINCIPAL"
    if cls.startswith("E02"):
        return "RECEIVABLE_AMOUNT"
    if cls.startswith("E03"):
        return "ASSET_POOL_BALANCE"
    if cls.startswith("E"):
        return "DEBT_BALANCE"
    if cls.startswith("D"):
        return "HOLDING_MARKET_VALUE"
    if node in ("TRUST", "FUND", "ETF", "REIT", "AMC", "PRODUCT"):
        return "HOLDING_MARKET_VALUE"
    return "OTHER_DISCLOSED_AMOUNT"


def _default_valuation_basis(obj, kind="asset"):
    if kind == "risk":
        return "GROSS_EXPOSURE"
    cls = (obj.get("asset_class") or "").upper()
    if cls.startswith("A"):
        return "CASH_VALUE"
    if cls.startswith("E"):
        return "AMORTIZED_COST"
    if cls.startswith("B"):
        return "MARKET_VALUE"
    return "MARKET_VALUE"


def amount_detail(obj, kind="asset"):
    """返回统一金额明细。v1.1.0 对象按旧字段派生，v1.2.0 对象必须显式提供。"""
    declared = obj.get("amount_detail")
    if isinstance(declared, dict) and declared:
        detail = dict(declared)
        detail.setdefault("amount_value", obj.get("amount" if kind == "asset" else "exposure_amount"))
        detail.setdefault("currency", obj.get("currency", "CNY"))
        detail.setdefault("amount_unit", obj.get("amount_unit", "YUAN"))
        detail.setdefault("amount_type", _default_amount_type(obj, kind))
        detail.setdefault("valuation_basis", _default_valuation_basis(obj, kind))
        detail.setdefault("valuation_date", obj.get("report_date") or obj.get("as_of_date"))
        detail.setdefault("reporting_period", obj.get("report_date") or obj.get("as_of_date"))
        detail.setdefault("source_id", obj.get("source_evidence_id") or (obj.get("evidence_ids") or ["UNKNOWN"])[0])
        detail.setdefault("evidence_id", obj.get("source_evidence_id") or (obj.get("evidence_ids") or ["UNKNOWN"])[0])
        detail.setdefault("confidence_status", obj.get("amount_status") or "CONFIRMED_AMOUNT")
        detail.setdefault("calculation_method", "DIRECT_DISCLOSURE")
        detail["_explicit"] = True
        return detail
    value = obj.get("amount" if kind == "asset" else "exposure_amount")
    status = obj.get("amount_status")
    if not status:
        if value is None:
            status = "UNQUANTIFIED_AMOUNT"
        elif obj.get("verification_status") == "PARTIAL":
            status = "ESTIMATED_AMOUNT"
        else:
            status = "CONFIRMED_AMOUNT"
    return {
        "amount_value": value,
        "currency": obj.get("currency", "CNY"),
        "amount_type": _default_amount_type(obj, kind),
        "amount_unit": obj.get("amount_unit", "YUAN"),
        "valuation_basis": _default_valuation_basis(obj, kind),
        "valuation_date": obj.get("report_date") or obj.get("as_of_date"),
        "reporting_period": obj.get("report_date") or obj.get("as_of_date"),
        "source_id": obj.get("source_evidence_id") or (obj.get("evidence_ids") or ["UNKNOWN"])[0],
        "evidence_id": obj.get("source_evidence_id") or (obj.get("evidence_ids") or ["UNKNOWN"])[0],
        "confidence_status": status,
        "calculation_method": "LEGACY_DERIVATION",
        "_explicit": False,
    }


def amount_detail_to_cny(detail):
    value = detail.get("amount_value")
    if value is None:
        # v1.2.1：已识别但金额无法可靠折算时，允许显式“无法量化”，与“漏填金额”区分。
        if detail.get("confidence_status") == "UNQUANTIFIED_AMOUNT" or detail.get("amount_value_unknown_reason"):
            return None, "AMOUNT_UNQUANTIFIED"
        return None, "AMOUNT_MISSING"
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None, "AMOUNT_NOT_NUMERIC"
    if value < 0:
        return None, "AMOUNT_NEGATIVE"
    unit = detail.get("amount_unit") or "YUAN"
    if unit not in UNIT_MULTIPLIER:
        return None, "UNIT_UNKNOWN"
    result = float(value) * UNIT_MULTIPLIER[unit]
    currency = detail.get("currency") or "CNY"
    if currency != "CNY":
        rate = detail.get("fx_rate_to_cny")
        if not isinstance(rate, (int, float)) or rate <= 0:
            return None, "FX_MISSING"
        result *= float(rate)
    return round(result, 2), None


def is_v12_dossier(dossier):
    try:
        return tuple(int(x) for x in str(dossier.get("schema_version", "1.1.0")).split(".")[:2]) >= (1, 2)
    except (TypeError, ValueError):
        return False


def asset_view(asset):
    return asset.get("view_type") or "POST_LOOKTHROUGH"


def amount_cny(asset):
    """返回 (标准化人民币金额, 原因)。原因非空表示不可核算。"""
    detail = asset.get("amount_detail")
    if isinstance(detail, dict) and detail:
        value = detail.get("amount_value")
        unit = detail.get("amount_unit") or asset.get("amount_unit")
        normalized, reason = amount_detail_to_cny(detail)
        if reason:
            return normalized, reason
        declared = asset.get("amount_normalized_cny")
        if isinstance(declared, (int, float)) and abs(float(declared) - normalized) > 1.0:
            return normalized, "NORMALIZED_MISMATCH"
        return normalized, None
    value = asset.get("amount")
    if value is None:
        return None, "AMOUNT_MISSING"
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None, "AMOUNT_NOT_NUMERIC"
    if value < 0:
        return None, "AMOUNT_NEGATIVE"
    unit = asset.get("amount_unit")
    if unit not in UNIT_MULTIPLIER:
        return None, "UNIT_UNKNOWN"
    result = float(value) * UNIT_MULTIPLIER[unit]
    currency = asset.get("currency", "CNY")
    if currency != "CNY":
        rate = asset.get("fx_rate_to_cny")
        if not isinstance(rate, (int, float)) or rate <= 0:
            return None, "FX_MISSING"
        result *= float(rate)
    declared = asset.get("amount_normalized_cny")
    if isinstance(declared, (int, float)) and abs(float(declared) - result) > 1.0:
        return result, "NORMALIZED_MISMATCH"
    return round(result, 2), None


def canonical_key(asset):
    cls = asset.get("asset_class", "")
    code = asset.get("bond_code")
    if cls.startswith("B") and code:
        return "BOND:" + str(code).upper()
    name = asset.get("asset_name_standard") or asset.get("asset_name_raw") or ""
    return "%s:%s" % (cls, norm_text(name))


def group_of_class(asset_class):
    return asset_class[0] if asset_class else "H"


CATEGORY_CLASS_HINT = {
    "BANK_DEPOSIT": "A01", "NCD": "B04", "TREASURY_BOND": "B01",
    "LOCAL_GOVERNMENT_BOND": "B02", "FINANCIAL_BOND": "B04", "TIER2_CAPITAL_BOND": "B04",
    "PERPETUAL_BOND": "B04", "ENTERPRISE_BOND": "B05", "CORPORATE_BOND": "B05",
    "MEDIUM_TERM_NOTE": "B05", "SHORT_TERM_NOTE": "B05", "TRUST_LOAN": "E01",
    "ENTRUSTED_LOAN": "E02", "RECEIVABLE": "E03", "CONSUMER_LOAN_POOL": "E03",
    "MORTGAGE_LOAN_POOL": "E03", "STOCK": "C01", "ETF": "D01", "PUBLIC_FUND": "D01",
    "REIT": "D01", "OTHER_CATEGORY": "H99",
}


def category_class_hint(category_type, category_name=None):
    """类别级资产在报告层归组时使用的资产大类占位码（不参与逐笔计量）。"""
    name = category_name or ""
    if category_type == "OTHER_CATEGORY":
        if "资产支持" in name or "ABS" in name.upper():
            return "B08"
        if "委外" in name or "信托" in name or "资管" in name:
            return "D02"
        return "H99"
    if category_type in CATEGORY_CLASS_HINT:
        return CATEGORY_CLASS_HINT[category_type]
    if not category_type:
        return "H99"
    if category_type.startswith("B") or category_type.endswith("_BOND") or "NOTE" in category_type:
        return "B05"
    if category_type.startswith("A"):
        return "A01"
    if category_type.startswith("E"):
        return "E03"
    return "H99"


# ---------------------------------------------------------------- 图


class Graph:
    def __init__(self, dossier):
        self.dossier = dossier
        self.nodes = {}
        self.children = {}
        self.parents = {}
        self.edges = []
        self.by_id = {}
        self._build()

    def _add_node(self, node_id, kind, node_type, name, obj, amount=None, nav=None):
        self.nodes[node_id] = {
            "id": node_id,
            "kind": kind,
            "type": node_type,
            "name": name,
            "obj": obj,
            "amount_cny": amount,
            "nav": nav,
        }

    def _build(self):
        for product in self.dossier.get("products", []):
            self._add_node(
                product["product_id"], "product", "PRODUCT",
                product.get("product_name", ""), product,
            )
        for asset in self.dossier.get("assets", []):
            value, _reason = amount_cny(asset)
            self._add_node(
                asset["asset_id"], "asset", asset.get("node_type", "OTHER"),
                asset.get("asset_name_raw", ""), asset, amount=value,
                nav=asset.get("carrier_net_assets"),
            )
        for entity in self.dossier.get("entities", []):
            self._add_node(
                entity["entity_id"], "entity", entity.get("entity_type", "ENTITY"),
                entity.get("name", ""), entity,
            )
        # v1.2.1 / E05：类别级资产是统一资产模型中的合法对象（CATEGORY 节点）
        for cat in self.dossier.get("category_assets", []):
            cid = cat.get("category_id")
            if not cid:
                continue
            value, _reason = _category_amount_cny(cat)
            self._add_node(cid, "category", "CATEGORY", cat.get("category_name", ""), cat, amount=value)
            for aid in cat.get("included_asset_ids") or []:
                if aid not in self.nodes:
                    continue
                self.children.setdefault(cid, [])
                self.parents.setdefault(aid, [])
                if aid not in self.children[cid]:
                    self.children[cid].append(aid)
                    self.parents[aid].append(cid)
        for rel in self.dossier.get("relationships", []):
            frm, to = rel.get("from_node"), rel.get("to_node")
            if frm not in self.nodes or to not in self.nodes:
                continue
            self.edges.append(rel)
            if rel.get("relation_type") in ("INVESTS_IN", "HOLDS"):
                self.children.setdefault(frm, [])
                self.parents.setdefault(to, [])
                if to not in self.children[frm]:
                    self.children[frm].append(to)
                    self.parents[to].append(frm)

    def targets(self, node_id, relation_type):
        return [
            rel["to_node"] for rel in self.edges
            if rel.get("from_node") == node_id and rel.get("relation_type") == relation_type
        ]

    def roots(self):
        return [p["product_id"] for p in self.dossier.get("products", [])]

    def enumerate_paths(self, root, max_depth=8, max_paths=2000):
        paths, cycles = [], []
        stack = [(root, [root])]
        while stack and len(paths) < max_paths:
            node, path = stack.pop()
            kids = self.children.get(node, [])
            if not kids:
                paths.append(path)
                continue
            if len(path) - 1 >= max_depth:
                paths.append(path)
                continue
            for kid in kids:
                if kid in path:
                    cycles.append(path + [kid])
                    continue
                stack.append((kid, path + [kid]))
        paths.sort(key=lambda p: (len(p), p))
        return paths, cycles

    def path_exposure(self, path, require_post=True):
        if len(path) < 2:
            return None, []
        terminal = self.nodes.get(path[-1])
        if terminal and terminal["kind"] == "asset":
            if require_post and asset_view(terminal["obj"]) in ("PRE_LOOKTHROUGH", "HISTORICAL_SNAPSHOT"):
                return None, []
        exposure = self.nodes[path[1]]["amount_cny"]
        shares = []
        for i in range(1, len(path) - 1):
            parent, child = path[i], path[i + 1]
            parent_obj = self.nodes[parent]["obj"]
            nav = self.nodes[parent].get("nav")
            child_amount = self.nodes[child]["amount_cny"]
            if exposure is None or child_amount is None:
                return None, shares
            share_status = parent_obj.get("share_status")
            if share_status in ("SHARE_UNAVAILABLE", "SHARE_CONFLICTED"):
                return None, shares
            share = parent_obj.get("parent_ownership_share")
            if share is None:
                share = (parent_obj.get("x_extensions") or {}).get("parent_ownership_share")
            if share is None:
                if is_v12_dossier(self.dossier) and parent_obj.get("node_type") in CARRIER_TYPES:
                    return None, shares
                if nav is None or nav == 0:
                    return None, shares
                share = exposure / nav
            if not isinstance(share, (int, float)) or share < 0 or share > 1.000001:
                return None, shares
            shares.append(float(share))
            exposure = float(share) * child_amount
        return exposure, shares

    def classify_leaf(self, node_id):
        node = self.nodes.get(node_id)
        if not node:
            return "UNDISCLOSED", "unpenetrable"
        if node["kind"] != "asset":
            return "CONFLICTED", "unpenetrable"
        asset = node["obj"]
        cls = asset.get("asset_class", "H99")
        status = asset.get("look_through_status")
        if status in ("IDENTIFIED_UNRESOLVED", "PARTIAL"):
            return status, "identified_unresolved"
        if cls.startswith("H"):
            return "UNDISCLOSED", ("unidentified" if is_v12_dossier(self.dossier) else "undisclosed")
        if node["type"] in CARRIER_TYPES:
            if is_v12_dossier(self.dossier) and asset.get("subject_identified"):
                return "UNDISCLOSED", "identified_unresolved"
            return "UNDISCLOSED", "unpenetrable"
        if status in ("UNDISCLOSED", "UNAVAILABLE", "AMBIGUOUS", "CONFLICTED"):
            return status, "unpenetrable"
        if cls.startswith("A") or cls.startswith("G"):
            return "FULL", "penetrated"
        if cls.startswith("B"):
            targets = self.targets(node_id, "ISSUED_BY")
            ambiguous = any(self.nodes[t]["obj"].get("status") == "AMBIGUOUS" for t in targets)
            return ("FULL", "penetrated") if targets and not ambiguous else ("UNDISCLOSED", "unpenetrable")
        if cls.startswith("E"):
            targets = self.targets(node_id, "OWED_BY")
            return ("FULL", "penetrated") if targets else ("UNDISCLOSED", "unpenetrable")
        if cls.startswith("C") or cls.startswith("F"):
            targets = self.targets(node_id, "ISSUED_BY") or self.targets(node_id, "CONTROLLED_BY")
            return ("FULL", "penetrated") if targets else ("UNDISCLOSED", "unpenetrable")
        if cls.startswith("D"):
            return "UNDISCLOSED", "unpenetrable"
        return "UNDISCLOSED", "unpenetrable"

    def cycle_paths(self, root):
        _paths, cycles = self.enumerate_paths(root)
        return cycles

    def depth_of(self, path):
        return max(0, len(path) - 1)

    def summary(self):
        return {
            "nodes": len(self.nodes),
            "edges": len(self.edges),
            "children_edges": sum(len(v) for v in self.children.values()),
        }


# ---------------------------------------------------------------- 结构校验


def _require(obj, fields, target_type, target_id, findings, location_prefix=""):
    """只检查字段是否存在；可空字段（null）是合法值，由后续检查判断。"""
    for field in fields:
        if field not in obj:
            findings.append(finding(
                "F016", "缺少必填字段 %s" % field, target_type, target_id,
                location_prefix + field,
            ))


def _enum(obj, field, allowed, target_type, target_id, findings):
    value = obj.get(field)
    if value is not None and value not in allowed:
        findings.append(finding(
            "F016", "枚举值非法：%s=%r" % (field, value), target_type, target_id, field,
        ))


def _unique_ids(items, id_field, target_type, findings, prefix="E"):
    seen = {}
    for item in items:
        ident = item.get(id_field)
        if not ident:
            continue
        if ident in seen:
            findings.append(finding(
                "F010", "ID 重复：%s" % ident, target_type, ident, id_field,
            ))
        seen[ident] = True


def _validate_amount_fields(detail, target_type, target_id, findings):
    if not isinstance(detail, dict) or not detail:
        findings.append(finding("F023", "缺少 amount_detail 统一金额明细", target_type, target_id, "amount_detail"))
        return
    for field in ("amount_value", "currency", "amount_type", "amount_unit", "valuation_basis",
                  "valuation_date", "reporting_period", "source_id", "evidence_id",
                  "confidence_status", "calculation_method"):
        if field not in detail:
            findings.append(finding("F023", "amount_detail 缺少字段 %s" % field, target_type, target_id,
                                    "amount_detail.%s" % field))
    if detail.get("amount_type") not in AMOUNT_TYPES:
        findings.append(finding("F023", "未知金额类型 %s" % detail.get("amount_type"), target_type,
                                target_id, "amount_detail.amount_type"))
    if detail.get("amount_unit") not in AMOUNT_UNITS:
        findings.append(finding("F023", "未知金额单位 %s" % detail.get("amount_unit"), target_type,
                                target_id, "amount_detail.amount_unit"))
    if detail.get("confidence_status") not in AMOUNT_STATUSES:
        findings.append(finding("F023", "未知金额状态 %s" % detail.get("confidence_status"), target_type,
                                target_id, "amount_detail.confidence_status"))
    value = detail.get("amount_value")
    if value is not None and (not isinstance(value, (int, float)) or isinstance(value, bool)):
        findings.append(finding("F023", "amount_value 非数值", target_type, target_id,
                                "amount_detail.amount_value"))


def _validate_amount_detail(obj, target_type, target_id, findings, kind="asset"):
    detail = obj.get("amount_detail")
    _validate_amount_fields(detail, target_type, target_id, findings)
    if isinstance(detail, dict) and detail.get("valuation_date") and obj.get("report_date") and \
            str(detail["valuation_date"]) != str(obj["report_date"]):
        findings.append(finding("F023", "金额估值日与报告期不一致", target_type, target_id,
                                "amount_detail.valuation_date", severity="WARN"))


def validate_structure(dossier):
    f = []
    _require(dossier, [
        "dossier_id", "schema_version", "skill_version", "subject_product_id", "mode",
        "as_of_date", "producer", "products", "entities", "assets", "relationships",
        "evidence", "risks", "verifications", "verification_summary", "coverage",
        "gaps", "history", "runs", "capabilities", "limitations",
    ], "DOSSIER", dossier.get("dossier_id", "?"), f)

    _unique_ids(dossier.get("products", []), "product_id", "PRODUCT", f)
    _unique_ids(dossier.get("assets", []), "asset_id", "ASSET", f)
    _unique_ids(dossier.get("entities", []), "entity_id", "ENTITY", f)
    _unique_ids(dossier.get("evidence", []), "evidence_id", "EVIDENCE", f)
    _unique_ids(dossier.get("relationships", []), "relationship_id", "RELATIONSHIP", f)
    _unique_ids(dossier.get("risks", []), "risk_id", "RISK", f)
    _unique_ids(dossier.get("verifications", []), "verification_id", "VERIFICATION", f)
    _unique_ids(dossier.get("gaps", []), "gap_id", "GAP", f)
    _unique_ids(dossier.get("bond_masters", []), "bond_master_id", "BOND_MASTER", f)
    _unique_ids(dossier.get("category_assets", []), "category_id", "CATEGORY_ASSET", f)

    products = dossier.get("products", [])
    if not products:
        f.append(finding("F010", "档案缺少产品节点", "DOSSIER",
                         dossier.get("dossier_id", "?"), "products"))
    for product in products:
        _require(product, [
            "product_id", "product_name", "product_type", "manager_name", "issuer_name",
            "registration_code", "code_type", "risk_level_raw", "risk_level_standard",
            "operation_mode", "investment_strategy", "report_date", "currency",
            "disclosure_scope", "identity_confidence", "evidence_ids",
        ], "PRODUCT", product.get("product_id", "?"), f)
        _enum(product, "product_type", PRODUCT_TYPES, "PRODUCT", product.get("product_id", "?"), f)
        _enum(product, "disclosure_scope", DISCLOSURE_SCOPES, "PRODUCT", product.get("product_id", "?"), f)
        _enum(product, "identity_confidence", ["CONFIRMED", "PROBABLE", "UNCONFIRMED", "AMBIGUOUS"],
              "PRODUCT", product.get("product_id", "?"), f)
        _enum(product, "freshness_status", FRESHNESS_STATUSES, "PRODUCT",
              product.get("product_id", "?"), f)
        if is_v12_dossier(dossier):
            _require(product, ["net_assets_detail"], "PRODUCT", product.get("product_id", "?"), f)
            if isinstance(product.get("net_assets_detail"), dict):
                _validate_amount_fields(product["net_assets_detail"], "PRODUCT",
                                        product.get("product_id", "?"), f)

    if is_v12_dossier(dossier):
        _require(dossier, [
            "product_classification", "routing_trace", "retrieval_plan",
        ], "DOSSIER", dossier.get("dossier_id", "?"), f)
        classification = dossier.get("product_classification") or {}
        _require(classification, [
            "product_type_l1", "product_type_l2", "product_attributes",
            "classification_status", "classification_confidence", "classification_evidence",
            "classification_basis", "classification_timestamp",
        ], "PRODUCT_CLASSIFICATION", dossier.get("dossier_id", "?"), f)
        _enum(classification, "classification_status", CLASSIFICATION_STATUSES,
              "PRODUCT_CLASSIFICATION", dossier.get("dossier_id", "?"), f)

    for cat in dossier.get("category_assets", []):
        _require(cat, [
            "category_id", "category_type", "category_name", "category_amount",
            "category_ratio", "reporting_period", "disclosure_level", "source_id",
            "evidence_id", "lookthrough_status",
        ], "CATEGORY_ASSET", cat.get("category_id", "?"), f)
        _enum(cat, "lookthrough_status", LOOK_THROUGH_STATUSES, "CATEGORY_ASSET",
              cat.get("category_id", "?"), f)
        _enum(cat, "category_type", CATEGORY_TYPES, "CATEGORY_ASSET",
              cat.get("category_id", "?"), f)
        _enum(cat, "disclosure_level", DISCLOSURE_LEVELS, "CATEGORY_ASSET",
              cat.get("category_id", "?"), f)
        _enum(cat, "disclosure_scope", ASSET_DISCLOSURE_SCOPES, "CATEGORY_ASSET",
              cat.get("category_id", "?"), f)
        _enum(cat, "overlap_status", OVERLAP_STATUSES, "CATEGORY_ASSET",
              cat.get("category_id", "?"), f)
        if cat.get("included_asset_ids") is not None and not isinstance(cat.get("included_asset_ids"), list):
            f.append(finding("F028", "included_asset_ids 必须是数组", "CATEGORY_ASSET",
                             cat.get("category_id", "?"), "included_asset_ids"))
        if is_v12_dossier(dossier):
            _require(cat, ["amount_detail"], "CATEGORY_ASSET", cat.get("category_id", "?"), f)
            _validate_amount_detail(cat, "CATEGORY_ASSET", cat.get("category_id", "?"), f, kind="asset")

    for bm in dossier.get("bond_masters", []):
        _require(bm, [
            "bond_master_id", "bond_code", "bond_short_name", "bond_full_name",
            "issuer_id", "issuer_name", "issuer_type", "exchange", "market",
            "issue_date", "maturity_date", "bond_type", "source_id", "evidence_id",
            "mapping_status", "verification_date",
        ], "BOND_MASTER", bm.get("bond_master_id", "?"), f)
        _enum(bm, "mapping_status", BOND_MAPPING_STATUSES, "BOND_MASTER",
              bm.get("bond_master_id", "?"), f)

    for asset in dossier.get("assets", []):
        _require(asset, [
            "asset_id", "asset_name_raw", "asset_class", "node_type", "amount", "amount_unit",
            "currency", "report_date", "source_evidence_id", "page_number",
            "extraction_method", "look_through_status", "verification_status", "evidence_ids",
        ], "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "asset_class", ASSET_CLASSES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "node_type", NODE_TYPES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "look_through_status", LOOK_THROUGH_STATUSES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "verification_status", VERIFICATION_STATUSES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "issuer_sector", ISSUER_SECTORS, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "view_type", VIEW_TYPES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "share_status", SHARE_STATUSES, "ASSET", asset.get("asset_id", "?"), f)
        _enum(asset, "share_scope", SHARE_SCOPES, "ASSET", asset.get("asset_id", "?"), f)
        # 资产级披露范围使用独立字段，避免与产品级 disclosure_scope 口径混用
        _enum(asset, "disclosure_scope_detail", ASSET_DISCOPE_TYPES, "ASSET",
              asset.get("asset_id", "?"), f)
        if is_v12_dossier(dossier):
            _require(asset, ["amount_detail", "view_type"], "ASSET", asset.get("asset_id", "?"), f)
            _validate_amount_detail(asset, "ASSET", asset.get("asset_id", "?"), f, kind="asset")

    for entity in dossier.get("entities", []):
        _require(entity, ["entity_id", "name", "entity_type", "status", "evidence_ids"],
                 "ENTITY", entity.get("entity_id", "?"), f)
        _enum(entity, "entity_type", ["ISSUER", "DEBTOR", "ENTITY"], "ENTITY", entity.get("entity_id", "?"), f)
        _enum(entity, "issuer_sector", ISSUER_SECTORS, "ENTITY", entity.get("entity_id", "?"), f)

    for rel in dossier.get("relationships", []):
        _require(rel, ["relationship_id", "relation_type", "from_node", "to_node",
                       "report_date", "status", "evidence_ids"],
                 "RELATIONSHIP", rel.get("relationship_id", "?"), f)
        _enum(rel, "relation_type", RELATION_TYPES, "RELATIONSHIP", rel.get("relationship_id", "?"), f)
        _enum(rel, "status", LOOK_THROUGH_STATUSES, "RELATIONSHIP", rel.get("relationship_id", "?"), f)

    for ev in dossier.get("evidence", []):
        _require(ev, [
            "evidence_id", "source_name", "source_type", "source_tier", "publication_date",
            "report_date", "access_date", "page_number", "original_text", "related_asset_id",
            "supported_claim", "claim_type", "evidence_level", "verification_status",
        ], "EVIDENCE", ev.get("evidence_id", "?"), f)
        _enum(ev, "claim_type", CLAIM_TYPES, "EVIDENCE", ev.get("evidence_id", "?"), f)
        _enum(ev, "evidence_level", EVIDENCE_LEVELS, "EVIDENCE", ev.get("evidence_id", "?"), f)
        _enum(ev, "source_tier", SOURCE_TIERS, "EVIDENCE", ev.get("evidence_id", "?"), f)

    for risk in dossier.get("risks", []):
        _require(risk, ["risk_id", "category", "title", "exposure_asset_ids", "exposure_amount",
                        "confidence", "evidence_ids", "as_of_date", "status"],
                 "RISK", risk.get("risk_id", "?"), f)
        _enum(risk, "category", RISK_CATEGORIES, "RISK", risk.get("risk_id", "?"), f)
        if is_v12_dossier(dossier):
            _require(risk, ["amount_detail"], "RISK", risk.get("risk_id", "?"), f)
            _validate_amount_detail(risk, "RISK", risk.get("risk_id", "?"), f, kind="risk")

    for gap in dossier.get("gaps", []):
        _require(gap, ["gap_id", "scope", "target_id", "description", "reason_code", "status"],
                 "GAP", gap.get("gap_id", "?"), f)

    # 引用完整性
    ids = set()
    ids.update(p.get("product_id") for p in dossier.get("products", []))
    ids.update(a.get("asset_id") for a in dossier.get("assets", []))
    ids.update(e.get("entity_id") for e in dossier.get("entities", []))
    ids.update(c.get("category_id") for c in dossier.get("category_assets", []))
    evidence_ids = {e.get("evidence_id") for e in dossier.get("evidence", [])}

    for product in dossier.get("products", []):
        for eid in product.get("evidence_ids", []):
            if eid not in evidence_ids:
                f.append(finding("F016", "引用了不存在的证据 %s" % eid, "PRODUCT",
                                 product.get("product_id", "?"), "evidence_ids"))

    for asset in dossier.get("assets", []):
        for eid in asset.get("evidence_ids", []):
            if eid not in evidence_ids:
                f.append(finding("F016", "引用了不存在的证据 %s" % eid, "ASSET",
                                 asset.get("asset_id", "?"), "evidence_ids"))
        src = asset.get("source_evidence_id")
        if src and src not in evidence_ids:
            f.append(finding("F016", "source_evidence_id 不存在 %s" % src, "ASSET",
                             asset.get("asset_id", "?"), "source_evidence_id"))

    for rel in dossier.get("relationships", []):
        if rel.get("from_node") not in ids or rel.get("to_node") not in ids:
            f.append(finding("F014", "关系端点不存在：%s → %s" % (rel.get("from_node"), rel.get("to_node")),
                             "RELATIONSHIP", rel.get("relationship_id", "?"), "nodes"))
        for eid in rel.get("evidence_ids", []):
            if eid not in evidence_ids:
                f.append(finding("F016", "引用了不存在的证据 %s" % eid, "RELATIONSHIP",
                                 rel.get("relationship_id", "?"), "evidence_ids"))

    for risk in dossier.get("risks", []):
        for eid in risk.get("evidence_ids", []):
            if eid not in evidence_ids:
                f.append(finding("F016", "引用了不存在的证据 %s" % eid, "RISK",
                                 risk.get("risk_id", "?"), "evidence_ids"))
        for aid in risk.get("exposure_asset_ids", []):
            if aid not in ids:
                f.append(finding("F016", "风险敞口资产不存在 %s" % aid, "RISK",
                                 risk.get("risk_id", "?"), "exposure_asset_ids"))
        for cid in risk.get("category_asset_ids", []) or []:
            if cid not in ids:
                f.append(finding("F016", "风险引用的类别级资产不存在 %s" % cid, "RISK",
                                 risk.get("risk_id", "?"), "category_asset_ids"))
        if risk.get("category_asset_ids"):
            _enum(risk, "confidence", RISK_CONFIDENCES, "RISK", risk.get("risk_id", "?"), f)
        if risk.get("risk_attributes") is not None:
            if not isinstance(risk.get("risk_attributes"), list):
                f.append(finding("F034", "risk_attributes 必须是数组", "RISK",
                                 risk.get("risk_id", "?"), "risk_attributes"))
            else:
                for tag in risk["risk_attributes"]:
                    if tag not in RISK_ATTRIBUTES:
                        f.append(finding("F034", "非法风险属性 %s" % tag, "RISK",
                                         risk.get("risk_id", "?"), "risk_attributes"))

    return f


# ---------------------------------------------------------------- V01–V16

def check_v01(dossier):
    f, method = [], CHECK_METHOD["V01"]
    products = dossier.get("products", [])
    product = products[0] if products else {}
    code = product.get("registration_code")
    if not code:
        return [finding("F010", "登记编码缺失，身份无法锁定", "PRODUCT",
                        product.get("product_id", "?"), "registration_code", severity="WARN")], "NOT_VERIFIABLE", method, {}
    seen = {}
    for item in products:
        value = item.get("registration_code")
        if value in seen:
            f.append(finding("F010", "登记编码重复：%s" % value, "PRODUCT",
                             item.get("product_id", "?"), "registration_code"))
        seen[value] = True
    # 名称高度相似但编码不同：必须分列，禁止合并
    for i in range(len(products)):
        for j in range(i + 1, len(products)):
            left, right = products[i], products[j]
            ratio = difflib.SequenceMatcher(
                None, norm_text(left.get("product_name", "")),
                norm_text(right.get("product_name", ""))).ratio()
            if ratio >= 0.85 and left.get("registration_code") != right.get("registration_code"):
                f.append(finding("F010", "产品名称相似度 %.0f%% 但登记编码不同（%s / %s），已分列，禁止合并" %
                                 (ratio * 100, left.get("registration_code"),
                                  right.get("registration_code")),
                                 "PRODUCT", left.get("product_id", "?"), "product_name",
                                 severity="WARN"))
    if product.get("identity_confidence") in ("UNCONFIRMED", "AMBIGUOUS"):
        f.append(finding("F010", "产品身份未确认（%s）" % product.get("identity_confidence"),
                         "PRODUCT", product.get("product_id", "?"), "identity_confidence"))
    return f, ("FAIL" if error_findings(f) else "PASS"), method, {"registration_code": code}


def check_v02(dossier):
    f, method = [], CHECK_METHOD["V02"]
    as_of = dossier.get("as_of_date")
    product = (dossier.get("products") or [{}])[0]
    report_date = product.get("report_date")
    if days_between(report_date, as_of) is None:
        f.append(finding("F022", "缺少可解析的报告期或基准日", "PRODUCT",
                         product.get("product_id", "?"), "report_date"))
    elif days_between(report_date, as_of) < 0:
        f.append(finding("F022", "报告期晚于调查基准日", "PRODUCT",
                         product.get("product_id", "?"), "report_date"))
    elif is_v12_dossier(dossier):
        policy = _load_freshness_policy()
        ptype = (dossier.get("product_classification") or {}).get("product_type_l2") or product.get("product_type")
        thresholds = policy.get("product_types", {}).get(ptype, policy.get("default", {}))
        if days_between(report_date, as_of) > thresholds.get("aging", 365):
            f.append(finding("F009", "数据超过 %s 时效上限：%d 天（策略 %s）" %
                             (ptype, days_between(report_date, as_of), thresholds.get("aging", 365)),
                             "PRODUCT", product.get("product_id", "?"), "report_date", severity="WARN"))
    elif days_between(report_date, as_of) > 270:
        f.append(finding("F009", "数据过期 %d 天（>270）" % days_between(report_date, as_of),
                         "PRODUCT", product.get("product_id", "?"), "report_date",
                         severity="WARN"))

    for ev in dossier.get("evidence", []):
        pub, acc = ev.get("publication_date"), ev.get("access_date")
        if pub and acc and days_between(pub, acc) is not None and days_between(pub, acc) < 0:
            f.append(finding("F022", "访问日早于发布日", "EVIDENCE",
                             ev.get("evidence_id", "?"), "access_date"))
        if ev.get("report_date") and as_of and days_between(ev.get("report_date"), as_of) is not None \
                and days_between(ev.get("report_date"), as_of) < 0:
            f.append(finding("F022", "证据报告期晚于基准日", "EVIDENCE",
                             ev.get("evidence_id", "?"), "report_date"))

    root = dossier.get("subject_product_id")
    top_ids = set((Graph(dossier).children.get(root) or []))
    for asset in dossier.get("assets", []):
        adate = asset.get("report_date")
        if adate and report_date and adate != report_date:
            if asset.get("asset_id") in top_ids:
                f.append(finding("F022", "直接持仓报告期与产品不一致：%s vs %s" % (adate, report_date),
                                 "ASSET", asset.get("asset_id", "?"), "report_date"))
            else:
                delta = days_between(adate, report_date)
                if delta is not None and abs(delta) > 45:
                    f.append(finding("F022", "嵌套资产报告期相差 %s 天" % abs(delta),
                                     "ASSET", asset.get("asset_id", "?"), "report_date",
                                     severity="WARN"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v03(dossier):
    f, method = [], CHECK_METHOD["V03"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    for asset in dossier.get("assets", []):
        raw = asset.get("asset_name_raw") or ""
        candidates = list(asset.get("evidence_ids") or [])
        src = asset.get("source_evidence_id")
        if src and src not in candidates:
            candidates.append(src)
        found = False
        for eid in candidates:
            ev = evidence_by_id.get(eid)
            if not ev:
                continue
            if norm_text(raw) and norm_text(raw) in norm_text(ev.get("original_text", "")):
                found = True
                break
        if not found:
            f.append(finding("F011", "资产名称未在证据原文中定位：%s" % raw, "ASSET",
                             asset.get("asset_id", "?"), "asset_name_raw"))
    return f, ("FAIL" if f else "PASS"), method, {}


def _top_level_ids(dossier, graph=None):
    graph = graph or Graph(dossier)
    root = dossier.get("subject_product_id")
    return list(graph.children.get(root, []))


def check_v04(dossier):
    f, method = [], CHECK_METHOD["V04"]
    graph = Graph(dossier)
    product = (dossier.get("products") or [{}])[0]
    bs = balance_sheet(product)
    units = portfolio_units(dossier, graph)
    scope = product.get("disclosure_scope")
    net = bs["net_assets"]
    total_assets = bs["total_assets"]

    for row in units["itemized"]:
        aid = row["asset_id"]
        obj = graph.nodes[aid]["obj"]
        declared = obj.get("amount_normalized_cny")
        if row["reason"] == "NORMALIZED_MISMATCH":
            f.append(finding("F001", "标准化金额与原始值/单位不符：%s" % aid, "ASSET", aid,
                             "amount_normalized_cny"))
            if declared is not None and abs(float(declared) - float(row["amount"])) > 1.0:
                f.append(finding("F001", "声明金额与重算不一致：%s" % aid, "ASSET", aid,
                                 "amount_normalized_cny"))
            continue
        if row["reason"] == "FX_MISSING":
            f.append(finding("F001", "外币资产缺少汇率：%s" % aid, "ASSET", aid, "fx_rate_to_cny"))
            continue
        if row["reason"] == "AMOUNT_UNQUANTIFIED":
            f.append(finding("F002", "资产金额标记为无法量化，不参与合计：%s" % aid, "ASSET", aid,
                             "amount_detail.amount_value"))
            continue
        if row["reason"]:
            f.append(finding("F002", "金额不可核算（%s）：%s" % (row["reason"], aid), "ASSET", aid, "amount"))
            continue
        if declared is not None and abs(float(declared) - float(row["amount"])) > 1.0:
            f.append(finding("F001", "声明金额与重算不一致：%s" % aid, "ASSET", aid,
                             "amount_normalized_cny"))

    # 会计恒等式：仅在原始披露提供足够字段时核验，缺失不补齐
    identity = bs["identity"]
    if identity["status"] == "UNBALANCED":
        f.append(finding("F008", "资产负债不平衡：总资产 %.2f ≠ 总负债 %.2f + 净资产 %.2f（差额 %.2f，容差 %.2f）" %
                         (identity["calculated_values"]["total_assets"],
                          identity["calculated_values"]["total_liabilities"],
                          identity["calculated_values"]["net_assets"],
                          identity["difference"], identity["tolerance"]),
                         "PRODUCT", product.get("product_id", "?"), "balance_sheet"))
    if bs["net_assets_basis"] == "CONFLICT_DETAIL_VS_FIELD":
        f.append(finding("F001", "净资产明细与 net_assets 字段不一致", "PRODUCT",
                         product.get("product_id", "?"), "net_assets_detail"))

    known_total = units["known_total"]
    for issue in units["overlap_issues"]:
        f.append(finding("F008", "披露范围重叠无法确认：%s" % issue["detail"], "CATEGORY_ASSET",
                         issue.get("category_id") or issue.get("asset_id") or "?", "overlap_status"))
    if units["double_count"]:
        f.append(finding("F008", "同一逐笔资产被多个类别汇总重复计入", "CATEGORY_ASSET",
                         "category_assets", "included_asset_ids"))

    base = total_assets if total_assets is not None else net
    if scope == "FULL_PORTFOLIO" and isinstance(base, (int, float)) and base > 0 \
            and units["computable"] and not units["unknown_itemized"] and not units["unknown_category"]:
        diff = abs(known_total - float(base)) / float(base)
        if diff > 0.01:
            f.append(finding("F008", "直接持仓与类别汇总合计 %.2f 与%s %.2f 相差 %.2f%%（容差 1%%）" %
                             (known_total, "总资产" if total_assets is not None else "净资产",
                              float(base), diff * 100),
                             "PRODUCT", product.get("product_id", "?"),
                             "total_assets" if total_assets is not None else "net_assets"))
    elif isinstance(total_assets, (int, float)) and total_assets > 0 and units["computable"]:
        if known_total > total_assets * 1.005:
            f.append(finding("F008", "披露资产合计 %.2f 超过总资产 %.2f，且无法用杠杆解释" %
                             (known_total, float(total_assets)), "PRODUCT",
                             product.get("product_id", "?"), "total_assets"))
    elif isinstance(net, (int, float)) and net > 0 and units["computable"] \
            and known_total > net * 1.005 and total_assets is None:
        # 未披露总资产时不得把超过净资产的金额截断或判为未知资产，只能标记杠杆未核验
        f.append(finding("F008", "资产合计 %.2f 超过净资产 %.2f（%.2f%%），但未披露总资产与总负债，杠杆无法按会计恒等式核验" %
                         (known_total, float(net), known_total / float(net) * 100), "PRODUCT",
                         product.get("product_id", "?"), "total_assets", severity="WARN"))

    # 载体：子资产合计 vs 载体净资产
    for aid, kids in graph.children.items():
        node = graph.nodes.get(aid)
        if not node or node["kind"] != "asset":
            continue
        if node["type"] not in CARRIER_TYPES:
            continue
        child_sum, missing, unquantified = 0.0, 0, 0
        for kid in kids:
            kn = graph.nodes.get(kid)
            if kn and kn["kind"] == "asset":
                value, reason = amount_cny(kn["obj"])
                if reason == "AMOUNT_UNQUANTIFIED":
                    # E10：主体已识别但金额无法折算，属合法状态，不得当作“缺字段”。
                    unquantified += 1
                    continue
                if reason and reason != "NORMALIZED_MISMATCH":
                    missing += 1
                else:
                    child_sum += value or 0.0
        nav = node.get("nav")
        if unquantified:
            f.append(finding("F002", "载体子资产金额无法量化 %d 项：%s" % (unquantified, aid),
                             "ASSET", aid, "children", severity="WARN"))
        if missing:
            f.append(finding("F002", "载体子资产金额缺失 %d 项：%s" % (missing, aid),
                             "ASSET", aid, "children"))
        if isinstance(nav, (int, float)) and nav > 0 and not missing:
            diff = abs(child_sum - float(nav)) / float(nav)
            if diff > 0.01:
                f.append(finding("F008", "载体子资产合计 %.2f 与净资产 %.2f 相差 %.1f%%" %
                                 (child_sum, nav, diff * 100), "ASSET", aid, "carrier_net_assets"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "top_sum": units["itemized_total"],
        "category_sum": units["category_total"],
        "known_total": known_total,
        "balance_sheet": {
            "net_assets": bs["net_assets"], "total_assets": bs["total_assets"],
            "total_liabilities": bs["total_liabilities"],
            "identity_status": identity["status"], "identity_difference": identity["difference"],
            "nav_exposure_ratio": bs["nav_exposure_ratio"],
        },
    }


def check_v05(dossier):
    f, method = [], CHECK_METHOD["V05"]
    graph = Graph(dossier)
    product = (dossier.get("products") or [{}])[0]
    net = product.get("net_assets")
    top_ids = _top_level_ids(dossier, graph)
    ratio_sum = 0.0
    for asset in dossier.get("assets", []):
        ratio = asset.get("ratio")
        if ratio is None:
            continue
        if not isinstance(ratio, (int, float)) or ratio < 0 or ratio > 1:
            f.append(finding("F003", "比例超出 0–1：%s" % ratio, "ASSET",
                             asset.get("asset_id", "?"), "ratio"))
            continue
        basis = asset.get("ratio_basis")
        if asset.get("asset_id") in top_ids:
            denominator = net if isinstance(net, (int, float)) else None
        else:
            parents = graph.parents.get(asset.get("asset_id"), [])
            denominator = graph.nodes[parents[0]]["nav"] if parents else None
        value, reason = amount_cny(asset)
        if denominator and value is not None:
            diff = abs(float(ratio) - value / float(denominator))
            if diff > 0.005:
                f.append(finding("F003", "比例与重算不符：披露 %.4f，重算 %.4f" %
                                 (float(ratio), value / float(denominator)), "ASSET",
                                 asset.get("asset_id", "?"), "ratio"))
        if basis == "UNKNOWN":
            f.append(finding("F003", "比例口径未声明", "ASSET",
                             asset.get("asset_id", "?"), "ratio_basis", severity="WARN"))
        if asset.get("asset_id") in top_ids:
            ratio_sum += float(ratio)
    if ratio_sum > 1.01:
        f.append(finding("F003", "直接持仓比例合计 %.4f 超过 1" % ratio_sum, "PRODUCT",
                         product.get("product_id", "?"), "ratio"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {"ratio_sum": ratio_sum}


def check_v06(dossier):
    f, method = [], CHECK_METHOD["V06"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    for asset in dossier.get("assets", []):
        cls = asset.get("asset_class", "")
        if not cls.startswith("B"):
            continue
        code = asset.get("bond_code")
        if not code:
            f.append(finding("F012", "债券缺少代码，无法核对", "ASSET",
                             asset.get("asset_id", "?"), "bond_code", severity="WARN"))
            continue
        code_str = str(code).upper()
        code_type = asset.get("bond_code_type", "OTHER")
        if code_type == "ISIN" or (len(code_str) == 12 and any(c.isalpha() for c in code_str)):
            if not isin_check_digit_ok(code_str):
                f.append(finding("F012", "ISIN 校验位错误：%s" % code_str, "ASSET",
                                 asset.get("asset_id", "?"), "bond_code"))
        elif code_type in ("CN_EXCHANGE", "CN_INTERBANK"):
            if not re.fullmatch(r"\d{5,9}", code_str):
                f.append(finding("F012", "境内债券代码格式非法或含 OCR 易错字符：%s" % code_str,
                                 "ASSET", asset.get("asset_id", "?"), "bond_code"))
        matched = False
        for eid in asset.get("evidence_ids", []):
            ev = evidence_by_id.get(eid)
            if ev and code_str.lower() in (ev.get("original_text") or "").lower():
                matched = True
                break
        if not matched:
            f.append(finding("F012", "债券代码未出现在证据原文：%s" % code_str, "ASSET",
                             asset.get("asset_id", "?"), "bond_code"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v07(dossier):
    f, method = [], CHECK_METHOD["V07"]
    graph = Graph(dossier)
    entity_names = {e["entity_id"]: e.get("name", "") for e in dossier.get("entities", [])}
    for asset in dossier.get("assets", []):
        aid = asset.get("asset_id")
        guarantor = asset.get("guarantor_name")
        if guarantor:
            targets = graph.targets(aid, "GUARANTEED_BY")
            names = [entity_names.get(t, "") for t in targets]
            if not targets:
                f.append(finding("F013", "记录了担保人但缺少 GUARANTEED_BY 关系：%s" % guarantor,
                                 "ASSET", aid, "guarantor_name"))
            elif norm_text(guarantor) not in [norm_text(n) for n in names]:
                f.append(finding("F013", "担保关系指向的主体与担保人名称不符：%s" % guarantor,
                                 "ASSET", aid, "guarantor_entity_id"))
        issuer = asset.get("issuer_name")
        gid = asset.get("guarantor_entity_id")
        iid = asset.get("issuer_entity_id")
        if gid and iid and gid == iid:
            f.append(finding("F013", "发行人实体与担保人实体相同，疑似混淆", "ASSET", aid,
                             "guarantor_entity_id"))
        if issuer:
            targets = graph.targets(aid, "ISSUED_BY")
            if targets and norm_text(issuer) not in [norm_text(entity_names.get(t, "")) for t in targets]:
                f.append(finding("F013", "发行人名称与 ISSUED_BY 主体不一致：%s" % issuer,
                                 "ASSET", aid, "issuer_name"))
    for entity in dossier.get("entities", []):
        if entity.get("entity_type") == "ISSUER" and entity.get("status") == "AMBIGUOUS":
            f.append(finding("F010", "发行人存在多个候选（AMBIGUOUS）：%s" % entity.get("name"),
                             "ENTITY", entity.get("entity_id", "?"), "status", check="V07"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def _dimension_ok(dossier, dimension, evidence_by_id):
    met = dimension.get("met") is True
    if not met:
        return False
    levels = []
    for eid in dimension.get("evidence_ids", []):
        ev = evidence_by_id.get(eid)
        if ev:
            levels.append(ev.get("evidence_level"))
    return bool(levels) and all(level in ("E1", "E2") for level in levels)


def check_v08(dossier):
    f, method = [], CHECK_METHOD["V08"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    for risk in dossier.get("risks", []):
        if risk.get("category") != "R01":
            continue
        dims = risk.get("classification_dimensions") or []
        ok_dims = [d for d in dims if d.get("dimension") in ("D1", "D2", "D3", "D4")
                   and _dimension_ok(dossier, d, evidence_by_id)]
        count = len(ok_dims)
        has_core = any(d.get("dimension") in ("D1", "D2") for d in ok_dims)
        # v1.2.1-FINANCIAL-SEMANTICS-REPAIR（V37 配套）：主体属性置信度与敞口金额置信度分离。
        # 城投属性可以是 CONFIRMED，而敞口金额为 UNQUANTIFIED；二者不得互相覆盖。
        attr_conf = risk.get("attribute_confidence") or risk.get("confidence")
        if attr_conf == "CONFIRMED" and (count < 2 or not has_core):
            f.append(finding("F018", "城投认定证据不足：满足维度 %d 个，含核心维度=%s" %
                             (count, has_core), "RISK", risk.get("risk_id", "?"),
                             "classification_dimensions"))
        elif attr_conf == "PROBABLE" and count < 2:
            f.append(finding("F018", "城投 PROBABLE 但有效维度不足 2 个", "RISK",
                             risk.get("risk_id", "?"), "classification_dimensions",
                             severity="WARN"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v09(dossier):
    f, method = [], CHECK_METHOD["V09"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    for risk in dossier.get("risks", []):
        if risk.get("category") != "R02":
            continue
        dims = risk.get("classification_dimensions") or []
        ok = [d for d in dims if d.get("dimension") in ("REVENUE_SHARE", "D2")
              and _dimension_ok(dossier, d, evidence_by_id)]
        if risk.get("confidence") == "CONFIRMED" and not ok:
            f.append(finding("F019", "房地产认定缺少营收占比或行业分类证据", "RISK",
                             risk.get("risk_id", "?"), "classification_dimensions"))
    return f, ("FAIL" if error_findings(f) else "PASS"), method, {}


def check_v10(dossier):
    f, method = [], CHECK_METHOD["V10"]
    graph = Graph(dossier)
    ids = set(graph.nodes)
    via_relation = {}
    for rel in dossier.get("relationships", []):
        via_relation[rel.get("relationship_id")] = rel
        if rel.get("from_node") not in ids or rel.get("to_node") not in ids:
            f.append(finding("F014", "关系端点不存在：%s → %s" %
                             (rel.get("from_node"), rel.get("to_node")),
                             "RELATIONSHIP", rel.get("relationship_id", "?"), "nodes"))
            continue
        if not rel.get("evidence_ids"):
            f.append(finding("F014", "关系缺少证据", "RELATIONSHIP",
                             rel.get("relationship_id", "?"), "evidence_ids"))
    root = dossier.get("subject_product_id")
    if root not in ids:
        f.append(finding("F014", "根产品节点不存在：%s" % root, "DOSSIER",
                         dossier.get("dossier_id", "?"), "subject_product_id"))
        return f, "FAIL", method, {}

    paths, cycles = graph.enumerate_paths(root)
    if cycles:
        for cycle in cycles[:5]:
            f.append(finding("F006", "检测到循环引用：%s" % " → ".join(cycle),
                             "DOSSIER", dossier.get("dossier_id", "?"), "relationships"))
    max_depth = 0
    for path in paths:
        max_depth = max(max_depth, len(path) - 1)
    if max_depth > 8:
        f.append(finding("F007", "穿透深度 %d 超过上限 8" % max_depth, "DOSSIER",
                         dossier.get("dossier_id", "?"), "relationships", severity="WARN"))
    if len(paths) >= 2000:
        f.append(finding("F007", "路径数达到上限 2000", "DOSSIER",
                         dossier.get("dossier_id", "?"), "relationships", severity="WARN"))

    # 载体必须继续穿透或明确状态
    for aid, node in graph.nodes.items():
        if node["kind"] != "asset" or node["type"] not in CARRIER_TYPES:
            continue
        kids = [k for k in graph.children.get(aid, []) if graph.nodes[k]["kind"] == "asset"]
        status = node["obj"].get("look_through_status")
        if not kids and status == "FULL":
            f.append(finding("F014", "载体声明 FULL 但无下级资产：%s" % aid, "ASSET", aid,
                             "look_through_status"))
        if not kids and status not in ("UNDISCLOSED", "UNAVAILABLE", "PARTIAL", "AMBIGUOUS",
                                       "CONFLICTED", "NOT_APPLICABLE"):
            f.append(finding("F014", "载体无下级资产且状态不明：%s（%s）" % (aid, status),
                             "ASSET", aid, "look_through_status"))
    # 孤儿持仓（没有任何入边且不是其他产品的根）
    for aid, node in graph.nodes.items():
        if node["kind"] != "asset":
            continue
        if aid not in graph.parents:
            f.append(finding("F014", "孤立资产（无上级关系）：%s" % aid, "ASSET", aid, "relationships"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "max_depth": max_depth, "path_count": len(paths), "cycles": cycles,
    }


def detect_duplicate_rows(dossier):
    """同父节点下同一 canonical_key 出现多次 → 重复行。"""
    graph = Graph(dossier)
    issues = []
    for parent, kids in graph.children.items():
        seen = {}
        for kid in kids:
            node = graph.nodes.get(kid)
            if not node or node["kind"] != "asset":
                continue
            key = canonical_key(node["obj"])
            if key in seen:
                issues.append({
                    "type": "DUPLICATE_ROW",
                    "parent": parent,
                    "asset_ids": [seen[key], kid],
                    "canonical_key": key,
                })
            else:
                seen[key] = kid
    return issues


def multi_path_assets(graph, paths):
    by_key = {}
    for path in paths:
        if len(path) < 2:
            continue
        leaf = path[-1]
        node = graph.nodes.get(leaf)
        if not node or node["kind"] != "asset":
            continue
        key = canonical_key(node["obj"])
        if graph.children.get(leaf):
            continue
        by_key.setdefault(key, []).append(path)
    result = []
    for key, plist in by_key.items():
        if len(plist) > 1:
            result.append({
                "canonical_key": key,
                "path_count": len(plist),
                "paths": plist,
                "name": graph.nodes[plist[0][-1]]["name"],
            })
    return result


def check_v11(dossier):
    f, method = [], CHECK_METHOD["V11"]
    graph = Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    duplicates = detect_duplicate_rows(dossier)
    for dup in duplicates:
        f.append(finding("F005", "同一父节点下重复列示同一资产：%s" % dup["canonical_key"],
                         "ASSET", dup["parent"], "children"))
    multi = multi_path_assets(graph, paths)
    naive_all = 0.0
    for node in graph.nodes.values():
        if node["kind"] == "asset" and node["amount_cny"] is not None:
            naive_all += node["amount_cny"]
    leaf_sum = 0.0
    for path in paths:
        exposure, _shares = graph.path_exposure(path)
        if exposure is not None:
            leaf_sum += exposure
    # 同键跨层：同一 key 既在祖先又在后代
    by_key = {}
    for path in paths:
        for i, nid in enumerate(path):
            node = graph.nodes.get(nid)
            if node and node["kind"] == "asset" and not graph.children.get(nid):
                by_key.setdefault(canonical_key(node["obj"]), []).append((nid, i))
    for key, occurrences in by_key.items():
        ids = {nid for nid, _ in occurrences}
        depths = {d for _, d in occurrences}
        if len(depths) > 1 and len(ids) == 1:
            f.append(finding("F005", "同一资产在不同深度重复出现：%s" % key, "ASSET",
                             list(ids)[0], "relationships"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "duplicates": duplicates, "multi_path": multi,
        "all_node_sum": round(naive_all, 2), "leaf_sum": round(leaf_sum, 2),
        "double_count_delta": round(naive_all - leaf_sum, 2),
    }


def evidence_claim_ok(dossier, evidence, claim_type):
    allowed = MIN_EVIDENCE_FOR_CLAIM.get(claim_type, {"E1", "E2", "E3", "E4", "E5"})
    level = evidence.get("evidence_level")
    if claim_type == "RISK_CONCLUSION" and level == "E3":
        # 单独 E3 不足；需要至少两条相互独立的 E3
        e3 = [e for e in dossier.get("evidence", [])
              if e.get("claim_type") == "RISK_CONCLUSION" and e.get("evidence_level") == "E3"
              and e.get("source_name") != evidence.get("source_name")]
        return len(e3) >= 2
    return level in allowed


def check_v12(dossier):
    f, method = [], CHECK_METHOD["V12"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    generic_claims = {"支持该结论", "见报告", "同上", "相关证据", "支撑上述结论"}
    for ev in dossier.get("evidence", []):
        eid = ev.get("evidence_id")
        text = (ev.get("original_text") or "").strip()
        if len(text) < 4:
            f.append(finding("F016", "原文片段过短或缺失", "EVIDENCE", eid, "original_text"))
        if ev.get("supported_claim", "").strip() in generic_claims or len(ev.get("supported_claim", "").strip()) < 6:
            f.append(finding("F016", "supported_claim 过于笼统", "EVIDENCE", eid, "supported_claim"))
        if ev.get("status") == "VOIDED":
            f.append(finding("F016", "引用了已作废证据", "EVIDENCE", eid, "status"))
        level = ev.get("evidence_level")
        claim = ev.get("claim_type")
        if not evidence_claim_ok(dossier, ev, claim):
            f.append(finding("F015", "证据等级 %s 不足以支撑 %s" % (level, claim),
                             "EVIDENCE", eid, "evidence_level"))
        if level in ("E1", "E2"):
            if claim in ("HOLDING_AMOUNT", "HOLDING_RATIO") and not ev.get("page_number"):
                f.append(finding("F016", "E1/E2 持仓证据缺少页码", "EVIDENCE", eid, "page_number"))
            if not ev.get("archive"):
                f.append(finding("F016", "E1/E2 证据缺少归档副本", "EVIDENCE", eid, "archive"))
        if ev.get("link_status") == "DEAD" and not ev.get("archive"):
            f.append(finding("F016", "证据链接失效且无归档：%s" % eid, "EVIDENCE", eid, "link_status"))
        if level in ("E4", "E5") and ev.get("claim_type") in (
                "RISK_CONCLUSION", "CHENGTOU_CLASSIFICATION", "REAL_ESTATE_CLASSIFICATION",
                "HOLDING_AMOUNT", "HOLDING_RATIO"):
            f.append(finding("F015", "%s 证据不得单独支撑 %s" % (level, ev.get("claim_type")),
                             "EVIDENCE", eid, "evidence_level"))
    for asset in dossier.get("assets", []):
        for eid in asset.get("evidence_ids", []):
            if eid not in evidence_by_id:
                f.append(finding("F016", "资产引用不存在的证据 %s" % eid, "ASSET",
                                 asset.get("asset_id", "?"), "evidence_ids"))
    for rel in dossier.get("relationships", []):
        for eid in rel.get("evidence_ids", []):
            if eid not in evidence_by_id:
                f.append(finding("F016", "关系引用不存在的证据 %s" % eid, "RELATIONSHIP",
                                 rel.get("relationship_id", "?"), "evidence_ids"))
    for risk in dossier.get("risks", []):
        for eid in risk.get("evidence_ids", []):
            if eid not in evidence_by_id:
                f.append(finding("F016", "风险引用不存在的证据 %s" % eid, "RISK",
                                 risk.get("risk_id", "?"), "evidence_ids"))
    conflicts = [e.get("evidence_id") for e in dossier.get("evidence", [])
                 if e.get("verification_status") == "CONFLICT"]
    result = "FAIL" if error_findings(f) else ("CONFLICT" if conflicts else ("PARTIAL" if f else "PASS"))
    return f, result, method, {"conflicts": conflicts}


def check_v13(dossier, coverage=None, graph=None):
    f, method = [], CHECK_METHOD["V13"]
    if graph is None:
        graph = Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    for asset in dossier.get("assets", []):
        status = asset.get("look_through_status")
        cls = asset.get("asset_class", "")
        if cls.startswith("H") or status in ("UNDISCLOSED", "UNAVAILABLE"):
            gap_targets = [g.get("target_id") for g in dossier.get("gaps", [])]
            if asset.get("asset_id") not in gap_targets:
                f.append(finding("F016", "未登记信息缺口：%s" % asset.get("asset_id"),
                                 "ASSET", asset.get("asset_id", "?"), "gaps"))
    if coverage is None:
        coverage = compute_coverage(dossier, graph)
    cov = coverage
    if cov.get("total_accountable") is not None:
        total = cov["total_accountable"]
        parts = (cov["penetrated_amount"] + cov["identified_unresolved_amount"] +
                 cov["unpenetrable_amount"] + cov["undisclosed_amount"] + cov["unidentified_amount"])
        if abs(parts - total) > max(1.0, total * 0.005):
            f.append(finding("F002", "五分区不闭合：已穿透+已识别未折算+无法穿透+未披露+未识别=%.2f，总额=%.2f" %
                             (parts, total), "COVERAGE", "coverage", "amounts"))
        identified = (cov["penetrated_amount"] + cov["identified_unresolved_amount"] +
                      cov["unpenetrable_amount"])
        if abs(identified - cov["identified_amount"]) > max(1.0, total * 0.005):
            f.append(finding("F002", "已识别金额与分区不一致", "COVERAGE", "coverage",
                             "identified_amount"))
    scope = (dossier.get("products") or [{}])[0].get("disclosure_scope")
    if scope in ("TOP10", "TOP5", "PARTIAL") and cov.get("denominator_basis") == "DISCLOSED_PORTFOLIO":
        f.append(finding("F004", "部分披露不得用披露合计作分母", "COVERAGE", "coverage",
                         "denominator_basis"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def _category_amount_cny(cat):
    if isinstance(cat.get("amount_detail"), dict) and cat["amount_detail"]:
        return amount_detail_to_cny(cat["amount_detail"])
    value = cat.get("category_amount")
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return None, "AMOUNT_NOT_NUMERIC"
    unit = cat.get("amount_unit", "YUAN")
    if unit not in UNIT_MULTIPLIER:
        return None, "UNIT_UNKNOWN"
    result = float(value) * UNIT_MULTIPLIER[unit]
    return round(result, 2), None


def _num(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _detail_cny(detail):
    if not isinstance(detail, dict) or not detail:
        return None, "DETAIL_MISSING"
    return amount_detail_to_cny(detail)


def balance_sheet(product):
    """资产负债与杠杆核算（v1.2.1 / E01）。

    严格区分净资产、总资产、总负债与总敞口；会计恒等式仅在原始披露提供
    足够字段时核验，缺失字段不补齐、不猜测。
    """
    detail_na = product.get("net_assets_detail") if isinstance(product.get("net_assets_detail"), dict) else {}
    detail_ta = product.get("total_assets_detail") if isinstance(product.get("total_assets_detail"), dict) else {}
    detail_tl = product.get("total_liabilities_detail") if isinstance(product.get("total_liabilities_detail"), dict) else {}
    bs_raw = product.get("balance_sheet") if isinstance(product.get("balance_sheet"), dict) else {}

    net_assets = _num(product.get("net_assets"))
    net_basis = "DECLARED_FIELD"
    if net_assets is None:
        net_assets, reason = _detail_cny(detail_na)
        net_basis = "DETAIL" if net_assets is not None else "NOT_AVAILABLE:%s" % reason
    elif detail_na:
        derived, reason = _detail_cny(detail_na)
        if derived is not None and abs(derived - net_assets) > 1.0:
            net_basis = "CONFLICT_DETAIL_VS_FIELD"
        else:
            net_basis = "DECLARED_FIELD_AND_DETAIL"

    total_assets = _num(product.get("total_assets"))
    ta_basis = "DECLARED_FIELD"
    if total_assets is None:
        total_assets, reason = _detail_cny(detail_ta)
        ta_basis = "DETAIL" if total_assets is not None else "NOT_AVAILABLE:%s" % reason

    total_liabilities = _num(product.get("total_liabilities"))
    tl_basis = "DECLARED_FIELD"
    if total_liabilities is None:
        total_liabilities, reason = _detail_cny(detail_tl)
        tl_basis = "DETAIL" if total_liabilities is not None else "NOT_AVAILABLE:%s" % reason

    derived = []
    if total_liabilities is None and total_assets is not None and net_assets is not None:
        total_liabilities = round(total_assets - net_assets, 2)
        tl_basis = "DERIVED_TOTAL_ASSETS_MINUS_NET_ASSETS"
        derived.append("total_liabilities")
    if total_assets is None and total_liabilities is not None and net_assets is not None:
        total_assets = round(net_assets + total_liabilities, 2)
        ta_basis = "DERIVED_NET_ASSETS_PLUS_TOTAL_LIABILITIES"
        derived.append("total_assets")

    # v1.2.1-FINANCIAL-SEMANTICS-REPAIR（V29/V31）：
    # 金额来源属性必须显式记录。由四舍五入披露比例反算出来的总资产是 ESTIMATED，
    # 由「总资产 − 净资产」倒算出来的总负债是 DERIVED_ESTIMATE，二者都不得当作披露值；
    # 当负债由同一对数值倒推时，会计恒等式为构造性成立，不构成勾稽证据。
    total_assets_status = (detail_ta.get("confidence_status") if detail_ta else None) \
        or ("DISCLOSED" if ta_basis.startswith("DECLARED") else None)
    total_liabilities_status = (detail_tl.get("confidence_status") if detail_tl else None) \
        or ("DISCLOSED" if tl_basis.startswith("DECLARED") else None)
    if total_liabilities is not None and tl_basis.startswith("DERIVED"):
        total_liabilities_status = "DERIVED_ESTIMATE"
    if total_assets is not None and ta_basis.startswith("DERIVED"):
        total_assets_status = "DERIVED_ESTIMATE"
    if total_assets_status is None and total_assets is not None:
        total_assets_status = "DISCLOSED"
    if total_liabilities_status is None and total_liabilities is not None:
        total_liabilities_status = "DISCLOSED"

    # 负债即使已物化进 dossier 字段，只要其来源属性为派生，恒等式仍属构造性闭合
    liabilities_constructed = ("total_liabilities" in derived
                               or detail_tl.get("amount_origin") == "DERIVED"
                               or detail_tl.get("liability_status") == "DERIVED_ESTIMATE")

    identity = {
        "status": "NOT_COMPUTABLE",
        "difference": None,
        "tolerance": None,
        "formula": "TOTAL_ASSETS = TOTAL_LIABILITIES + NET_ASSET_VALUE",
        "derived_fields": derived,
        "calculated_at": product.get("report_date"),
    }
    if total_assets is not None and total_liabilities is not None and net_assets is not None:
        diff = round(total_assets - (total_liabilities + net_assets), 2)
        tolerance = round(max(1.0, abs(total_assets) * 0.005), 2)
        identity.update({
            "status": "BALANCED" if abs(diff) <= tolerance else "UNBALANCED",
            "difference": diff,
            "tolerance": tolerance,
            "calculated_values": {"total_assets": total_assets,
                                  "total_liabilities": total_liabilities,
                                  "net_assets": net_assets},
            # 负债若由「总资产 − 净资产」倒算，恒等式必然成立，属构造性闭合
            "derivation_loop": liabilities_constructed,
            "evidential_value": ("NONE_CIRCULAR" if liabilities_constructed else "CONSISTENCY_CHECK"),
        })
    elif total_assets is None and net_assets is not None:
        identity.update({"status": "NOT_DISCLOSED",
                         "missing": ["total_assets", "total_liabilities"]})

    # 衍生品名义本金不是会计资产，单独记录，禁止并入总资产分母
    gross_exposure = _num(bs_raw.get("gross_exposure"))
    derivative_notional = _num(bs_raw.get("derivative_notional")) or sum(
        _num(a.get("notional_amount")) or 0.0 for a in product.get("derivatives") or []
        if isinstance(a, dict))
    off_balance = _num(bs_raw.get("off_balance_sheet_exposure")) or 0.0

    base_assets = total_assets if total_assets is not None else net_assets
    base_basis = ("PRODUCT_TOTAL_ASSETS" if total_assets is not None
                  else ("PRODUCT_NET_ASSETS" if net_assets is not None else "NOT_COMPUTABLE"))
    exposure = gross_exposure
    if exposure is None:
        exposure = base_assets

    nav_ratio = (exposure / net_assets) if (exposure is not None and net_assets) else None
    ta_ratio = (exposure / total_assets) if (exposure is not None and total_assets) else None
    leverage = (total_assets / net_assets) if (total_assets is not None and net_assets) else None

    return {
        "net_assets": net_assets,
        "net_assets_basis": net_basis,
        "net_assets_status": "DISCLOSED" if net_assets is not None else None,
        "total_assets": total_assets,
        "total_assets_basis": ta_basis,
        "total_assets_status": total_assets_status,
        "total_liabilities": total_liabilities,
        "total_liabilities_basis": tl_basis,
        "total_liabilities_status": total_liabilities_status,
        "gross_exposure": exposure,
        "derivative_notional": derivative_notional,
        "off_balance_sheet_exposure": off_balance,
        "accounting_asset_base": base_assets,
        "accounting_asset_base_basis": base_basis,
        "identity": identity,
        "leverage_ratio": round(leverage, 6) if leverage is not None else None,
        "nav_exposure_ratio": round(nav_ratio, 6) if nav_ratio is not None else None,
        "total_asset_exposure_ratio": round(ta_ratio, 6) if ta_ratio is not None else None,
        "leverage_status": (
            "NOT_DISCLOSED" if total_assets is None
            else ("ESTIMATED" if total_assets_status in ("ESTIMATED_AMOUNT", "DERIVED_ESTIMATE") else "DISCLOSED")
        ),
    }


def portfolio_units(dossier, graph=None):
    """把逐笔资产与类别级资产解析为互不重复的计量单元（E03 / 补充指令二）。

    规则：
    - 类别汇总声明包含某些逐笔资产（included_asset_ids）时，只按类别金额计量一次；
    - 汇总关系不明（OVERLAP_UNRESOLVED）时不求和、不擅自删除任何一组，整体标记不可核算；
    - 逐笔资产不得同时作为独立单元与其所属类别单元被计入。
    """
    graph = graph or Graph(dossier)
    top_ids = _top_level_ids(dossier, graph)
    asset_by_id = {a.get("asset_id"): a for a in dossier.get("assets", [])}
    issues = []

    itemized = []
    for aid in top_ids:
        node = graph.nodes.get(aid)
        if not node or node["kind"] != "asset":
            continue
        asset = node["obj"]
        value, reason = amount_cny(asset)
        detail = asset.get("amount_detail") if isinstance(asset.get("amount_detail"), dict) else {}
        unquantified = (value is None and detail.get("confidence_status") == "UNQUANTIFIED_AMOUNT")
        itemized.append({
            "asset_id": aid,
            "amount": value,
            "reason": reason,
            "comparable": reason in (None, "NORMALIZED_MISMATCH"),
            "unquantified": unquantified,
            "covered_by": asset.get("counted_in_category_id") or asset.get("category_id"),
            # v1.2.1-FINANCIAL-SEMANTICS-REPAIR（V32/V36）：
            # 由 AI 在档案中显式声明「不可参与金额分区合计」的资产（例如仅披露面额、
            # 市值不可量化且面额口径与市值口径不可加的证券）。Python 只执行声明，
            # 不自行判断金融语义；声明必须附带 basis 与证据，由 V32 核验。
            "partition_eligible": (asset.get("x_extensions") or {}).get(
                "partition_eligible", True) is not False,
            "partition_exclusion_basis": (asset.get("x_extensions") or {}).get(
                "partition_exclusion_basis"),
        })
    itemized_ids = {row["asset_id"] for row in itemized}
    covered = {}
    category_rows = []

    for cat in dossier.get("category_assets", []):
        cid = cat.get("category_id")
        value, reason = _category_amount_cny(cat)
        status = cat.get("lookthrough_status")
        overlap = cat.get("overlap_status") or ("NOT_APPLICABLE" if not cat.get("included_asset_ids")
                                               else "CONTAINS_ITEMIZED")
        included = [x for x in (cat.get("included_asset_ids") or [])]
        if cat.get("included_asset_scope") == "UNKNOWN" or overlap == "OVERLAP_UNRESOLVED":
            overlap = "OVERLAP_UNRESOLVED"
        if included:
            outside = [x for x in included if x not in itemized_ids]
            if outside:
                issues.append({
                    "code": "OVERLAP_UNRESOLVED", "category_id": cid,
                    "detail": "类别汇总包含非顶层逐笔资产：%s，无法确认是否与本层逐笔重复" % ",".join(outside),
                })
                overlap = "OVERLAP_UNRESOLVED"
            if cat.get("included_asset_scope") == "UNKNOWN":
                overlap = "OVERLAP_UNRESOLVED"
        if overlap in ("CONTAINS_ITEMIZED", "PARTIAL_OVERLAP") and not included:
            issues.append({
                "code": "OVERLAP_UNRESOLVED", "category_id": cid,
                "detail": "类别声明与逐笔明细存在重叠，但未登记 included_asset_ids",
            })
            overlap = "OVERLAP_UNRESOLVED"

        if included and overlap in ("NO_OVERLAP", "NOT_APPLICABLE"):
            issues.append({
                "code": "OVERLAP_UNRESOLVED", "category_id": cid,
                "detail": "类别声明无重叠，但登记了 included_asset_ids，范围关系自相矛盾",
            })
            overlap = "OVERLAP_UNRESOLVED"

        if status == "UNDISCLOSED":
            bucket = "undisclosed"
        elif status in ("UNAVAILABLE", "AMBIGUOUS", "CONFLICTED", "STALE"):
            bucket = "unpenetrable"
        elif status == "FULL" and cat.get("instrument_ids"):
            bucket = "penetrated"
        else:
            bucket = "identified_unresolved"

        counted = overlap != "OVERLAP_UNRESOLVED"
        category_rows.append({
            "category_id": cid,
            "category_name": cat.get("category_name"),
            "category_type": cat.get("category_type"),
            "amount": value,
            "comparable": reason is None,
            "bucket": bucket,
            "overlap_status": overlap,
            "included_asset_ids": included,
            "counted": counted,
            "disclosure_scope": cat.get("disclosure_scope") or "CATEGORY_AGGREGATE",
        })
        if counted:
            for aid in included:
                if aid in itemized_ids:
                    if aid in covered and covered[aid] != cid:
                        issues.append({
                            "code": "DOUBLE_COUNT", "asset_id": aid,
                            "detail": "同一逐笔资产同时被多个类别汇总计入：%s" % cid,
                        })
                    covered[aid] = cid

    # 逐笔资产自报被类别覆盖，但类别未登记该资产，同样属于重叠不明
    for row in itemized:
        if row["covered_by"] and row["asset_id"] not in covered:
            issues.append({
                "code": "OVERLAP_UNRESOLVED", "asset_id": row["asset_id"],
                "detail": "逐笔资产声明计入类别 %s，但该类别未登记 included_asset_ids" % row["covered_by"],
            })

    itemized_total = sum((r["amount"] or 0.0) for r in itemized
                         if r["comparable"] and r["asset_id"] not in covered
                         and r.get("partition_eligible", True))
    itemized_all_total = sum((r["amount"] or 0.0) for r in itemized
                             if r["comparable"] and r.get("partition_eligible", True))
    category_total = sum((r["amount"] or 0.0) for r in category_rows if r["comparable"] and r["counted"])
    category_all_total = sum((r["amount"] or 0.0) for r in category_rows if r["comparable"])

    overlap_unresolved = any(i["code"] == "OVERLAP_UNRESOLVED" for i in issues)
    double_count = any(i["code"] == "DOUBLE_COUNT" for i in issues)
    return {
        "itemized": itemized,
        "category_rows": category_rows,
        "covered_asset_ids": sorted(covered),
        "covered_by": covered,
        "itemized_total": round(itemized_total, 2),
        "itemized_all_total": round(itemized_all_total, 2),
        "category_total": round(category_total, 2),
        "category_all_total": round(category_all_total, 2),
        "known_total": round(itemized_total + category_total, 2),
        "unknown_itemized": sum(1 for r in itemized if not r["comparable"] and not r.get("unquantified")),
        "unquantified_itemized": sum(1 for r in itemized if r.get("unquantified")),
        "unquantified_itemized_amount": sum((r["amount"] or 0.0) for r in itemized
                                            if r.get("unquantified") and r["amount"] is not None),
        "partition_excluded": [{"asset_id": r["asset_id"], "amount": r["amount"],
                                "basis": r.get("partition_exclusion_basis")}
                               for r in itemized if not r.get("partition_eligible", True)],
        "partition_excluded_amount": sum((r["amount"] or 0.0) for r in itemized
                                        if not r.get("partition_eligible", True)
                                        and r["amount"] is not None),
        "unknown_category": sum(1 for r in category_rows if not r["comparable"]),
        "overlap_issues": issues,
        "overlap_unresolved": overlap_unresolved,
        "double_count": double_count,
        "computable": not overlap_unresolved and not double_count,
    }


def _path_share_gap(graph, path):
    for nid in path[1:-1]:
        obj = graph.nodes[nid]["obj"]
        if obj.get("share_status") in ("SHARE_UNAVAILABLE", "SHARE_CONFLICTED"):
            return True
        if is_v12_dossier(graph.dossier) and obj.get("node_type") in CARRIER_TYPES:
            if obj.get("parent_ownership_share") is None:
                return True
    return False


def _allocate_residual(buckets, residual, units):
    """把分母与已核算金额之间的差额归入正确分区（E06）。

    存在"主体已识别但金额不可折算"的资产时，差额优先计入 identified_unresolved；
    否则才计入 undisclosed。差额不得被丢弃，否则五分区不闭合。
    """
    if residual <= 0:
        return
    # 主体已知但金额无法折算的资产，把差额归入 identified_unresolved；
    # 仅缺市值、已声明不参与分区合计的证券不改变差额归属，差额仍属未披露明细。
    if units.get("unquantified_itemized") and not units.get("partition_excluded_amount"):
        buckets["identified_unresolved"] += residual
    else:
        buckets["undisclosed"] += residual


def compute_coverage(dossier, graph=None):
    graph = graph or Graph(dossier)
    root = dossier.get("subject_product_id")
    product = (dossier.get("products") or [{}])[0]
    scope = product.get("disclosure_scope", "UNKNOWN")
    bs = balance_sheet(product)
    units = portfolio_units(dossier, graph)
    net = bs["net_assets"]
    paths, _cycles = graph.enumerate_paths(root)

    buckets = {
        "penetrated": 0.0, "identified_unresolved": 0.0, "unpenetrable": 0.0,
        "undisclosed": 0.0, "unidentified": 0.0,
    }
    top_covered = {}
    unresolved_top = set()
    unknown_paths = []
    excluded_assets = []
    covered_ids = set(units["covered_asset_ids"])

    for path in paths:
        if len(path) < 2:
            continue
        leaf = path[-1]
        node = graph.nodes.get(leaf)
        if not node or node["kind"] != "asset":
            unknown_paths.append(path)
            unresolved_top.add(path[1])
            continue
        if asset_view(node["obj"]) in ("PRE_LOOKTHROUGH", "HISTORICAL_SNAPSHOT"):
            # 穿透前载体/历史快照是中间证据，不作为当前最终敞口。
            continue
        exposure, _shares = graph.path_exposure(path)
        status, bucket = graph.classify_leaf(leaf)
        if (node["obj"].get("x_extensions") or {}).get("partition_eligible") is False:
            # 已确认持仓但金额口径不可与市值口径合计（如仅披露面额）：
            # 单列记录，不进入分区金额，避免与残差重复计量。
            excluded_assets.append({
                "asset_id": leaf,
                "amount": exposure,
                "basis": (node["obj"].get("x_extensions") or {}).get("partition_exclusion_basis"),
            })
            continue
        if _path_share_gap(graph, path):
            bucket = "identified_unresolved"
        if exposure is None:
            unknown_paths.append(path)
            unresolved_top.add(path[1])
            continue
        if path[1] in covered_ids:
            # 该逐笔资产已被类别汇总计入，逐笔仅作明细，不再重复计量。
            top_covered[path[1]] = top_covered.get(path[1], 0.0) + exposure
            continue
        buckets[bucket] += exposure
        top_covered[path[1]] = top_covered.get(path[1], 0.0) + exposure

    for row in units["category_rows"]:
        if row["counted"] and row["comparable"]:
            buckets[row["bucket"]] += row["amount"] or 0.0

    # 无终点的路径（循环、载体断链、份额不可得）不会进入任何分区：
    # 若主体已知但金额无法折算，按顶层持有金额进入 identified_unresolved；
    # 否则保守计入无法穿透，保证分区恒等式闭合。
    unassigned = 0.0
    for row in units["itemized"]:
        aid, value = row["asset_id"], row["amount"]
        if not row["comparable"] or aid in covered_ids:
            continue
        if not row.get("partition_eligible", True):
            continue
        covered = top_covered.get(aid, 0.0)
        gap = value - covered
        if gap > max(1.0, value * 0.005):
            if aid in unresolved_top:
                buckets["identified_unresolved"] += gap
            else:
                buckets["unpenetrable"] += gap
            unassigned += gap

    known_total = units["known_total"]
    total_assets = bs["total_assets"]
    net_assets = bs["net_assets"]
    leverage_note = None

    residual = 0.0
    if not units["computable"]:
        denominator = None
        basis = "NOT_COMPUTABLE"
        label = "OVERLAP_UNRESOLVED" if units["overlap_unresolved"] else "DOUBLE_COUNT_DETECTED"
    elif scope == "FULL_PORTFOLIO":
        if units["unknown_itemized"] or units["unknown_category"]:
            denominator = None
            basis = "NOT_COMPUTABLE"
            label = "FULL_PORTFOLIO_UNKNOWN_AMOUNT"
        else:
            denominator = known_total
            basis = "DISCLOSED_PORTFOLIO"
            label = "FULL_PORTFOLIO"
            if total_assets is not None and abs(known_total - total_assets) > max(1.0, total_assets * 0.01):
                leverage_note = "披露组合合计与总资产相差超过 1%"
            if total_assets is not None and is_v121_dossier(dossier):
                # v1.2.1 / E01+A01：披露总资产时，覆盖率以会计总资产为分母，
                # 组合合计与总资产的差额单独记录，不从分母中挤压杠杆资产。
                denominator = total_assets
                basis = "PRODUCT_TOTAL_ASSETS"
                label = "COVERAGE_OF_TOTAL_ASSETS"
                residual = max(0.0, denominator - known_total)
                _allocate_residual(buckets, residual, units)
                if known_total > total_assets * 1.005:
                    leverage_note = "披露资产合计超过总资产"
    elif total_assets is not None and is_v121_dossier(dossier):
        # v1.2.1：资产穿透覆盖率以总资产为分母，杠杆产品的债券市值可以超过净资产。
        denominator = total_assets
        basis = "PRODUCT_TOTAL_ASSETS"
        label = "COVERAGE_OF_TOTAL_ASSETS"
        residual = max(0.0, denominator - known_total)
        _allocate_residual(buckets, residual, units)
        if known_total > total_assets * 1.005:
            leverage_note = "披露资产合计超过总资产"
    elif isinstance(net_assets, (int, float)) and net_assets > 0:
        if known_total > net_assets * 1.005:
            # 合法杠杆但未披露总资产：不得截断、不得把杠杆部分当未知资产。
            denominator = known_total
            basis = "DISCLOSED_PORTFOLIO"
            label = "COVERAGE_OF_LEVERAGED_PORTFOLIO"
            leverage_note = "资产合计超过净资产但未披露总资产，杠杆无法按会计恒等式核验"
        else:
            denominator = net_assets
            basis = "PRODUCT_NET_ASSETS"
            label = "COVERAGE_OF_NET_ASSETS"
            residual = max(0.0, denominator - known_total)
            _allocate_residual(buckets, residual, units)
    else:
        denominator = None
        basis = "NOT_COMPUTABLE"
        label = "NOT_COMPUTABLE"

    if denominator is None:
        total = None
        ratios = {k: None for k in
                  ("identified_ratio", "penetrated_ratio", "identified_unresolved_ratio",
                   "unpenetrable_ratio", "undisclosed_ratio", "unidentified_ratio")}
    else:
        total = denominator
        ratios = {
            "identified_ratio": (buckets["penetrated"] + buckets["identified_unresolved"] +
                                 buckets["unpenetrable"]) / total if total else None,
            "penetrated_ratio": buckets["penetrated"] / total if total else None,
            "identified_unresolved_ratio": buckets["identified_unresolved"] / total if total else None,
            "unpenetrable_ratio": buckets["unpenetrable"] / total if total else None,
            "undisclosed_ratio": buckets["undisclosed"] / total if total else None,
            "unidentified_ratio": buckets["unidentified"] / total if total else None,
        }
    identified = buckets["penetrated"] + buckets["identified_unresolved"] + buckets["unpenetrable"]

    cat_bucket_amounts = {k: 0.0 for k in
                          ("penetrated", "identified_unresolved", "unpenetrable",
                           "undisclosed", "unidentified")}
    for row in units["category_rows"]:
        if row["counted"] and row["comparable"]:
            cat_bucket_amounts[row["bucket"]] += row["amount"] or 0.0

    exposure_base = bs["gross_exposure"]
    leverage = {
        "net_assets": net_assets,
        "total_assets": total_assets,
        "total_liabilities": bs["total_liabilities"],
        "gross_exposure": exposure_base,
        "derivative_notional": bs["derivative_notional"],
        "off_balance_sheet_exposure": bs["off_balance_sheet_exposure"],
        "leverage_ratio": bs["leverage_ratio"],
        "nav_exposure_ratio": bs["nav_exposure_ratio"],
        "total_asset_exposure_ratio": bs["total_asset_exposure_ratio"],
        "identity_status": bs["identity"]["status"],
        "identity_difference": bs["identity"]["difference"],
        "identity_tolerance": bs["identity"]["tolerance"],
        "leverage_status": bs["leverage_status"],
        "note": leverage_note,
    }

    return {
        "denominator_basis": basis,
        # v1.2.1-FINANCIAL-SEMANTICS-REPAIR（V30/V31）：分母来源属性必须随分区一起披露，
        # 由四舍五入比例反算的总资产只能标 ESTIMATED，其上的分区闭合属构造性闭合。
        "denominator_status": (
            "NOT_COMPUTABLE" if denominator is None
            else ("ESTIMATED" if bs.get("total_assets_status") in ("ESTIMATED_AMOUNT", "DERIVED_ESTIMATE")
                  and basis == "PRODUCT_TOTAL_ASSETS" else
                  ("DERIVED" if basis == "DISCLOSED_PORTFOLIO" else "DISCLOSED"))
        ),
        "closure_status": ("ARITHMETIC_IDENTITY" if denominator is not None else "NOT_APPLICABLE"),
        "closure_evidential_value": (
            "NONE_BY_CONSTRUCTION" if (denominator is not None and residual > 0) else "N/A"),
        "partition_eligible_total": round(units["known_total"], 2),
        "partition_excluded": units.get("partition_excluded", []),
        "partition_excluded_amount": round(units.get("partition_excluded_amount", 0.0), 2),
        "disclosure_scope": scope,
        "coverage_label": label,
        "total_accountable": round(total, 2) if total is not None else None,
        "penetrated_amount": round(buckets["penetrated"], 2),
        "identified_unresolved_amount": round(buckets["identified_unresolved"], 2),
        "unpenetrable_amount": round(buckets["unpenetrable"], 2),
        "undisclosed_amount": round(buckets["undisclosed"], 2),
        "unidentified_amount": round(buckets["unidentified"], 2),
        "identified_amount": round(identified, 2),
        "category_level_amount": round(units["category_total"], 2),
        "category_undisclosed_amount": round(sum((r["amount"] or 0.0) for r in units["category_rows"]
                                                 if r["bucket"] == "undisclosed" and r["counted"]), 2),
        "category_bucket_amounts": {k: round(v, 2) for k, v in cat_bucket_amounts.items()},
        "known_amount": round(units["known_total"], 2),
        "itemized_amount": round(units["itemized_total"], 2),
        "identified_ratio": _round4(ratios["identified_ratio"]),
        "penetrated_ratio": _round4(ratios["penetrated_ratio"]),
        "identified_unresolved_ratio": _round4(ratios["identified_unresolved_ratio"]),
        "unpenetrable_ratio": _round4(ratios["unpenetrable_ratio"]),
        "undisclosed_ratio": _round4(ratios["undisclosed_ratio"]),
        "unidentified_ratio": _round4(ratios["unidentified_ratio"]),
        "residual_undisclosed": round(residual, 2),
        "unassigned_amount": round(unassigned, 2),
        "unknown_paths": len(unknown_paths),
        "unknown_top_level_count": units["unknown_itemized"],
        "unknown_category_count": units["unknown_category"],
        "leverage": leverage,
        "overlap": {
            "status": ("OVERLAP_UNRESOLVED" if units["overlap_unresolved"]
                       else ("DOUBLE_COUNT" if units["double_count"] else "RESOLVED")),
            "issues": units["overlap_issues"],
            "covered_asset_ids": units["covered_asset_ids"],
        },
        "partition_semantics": "penetrated / identified_unresolved / unpenetrable / undisclosed / unidentified",
        "calculation_notes": "由 calculate/coverage 复算；资产负债口径分离（总资产/总负债/净资产/总敞口）；"
                             "类别级资产按 lookthrough_status 进入对应分区，UNDISCLOSED 不得计入 identified_unresolved；"
                             "类别汇总包含逐笔明细时只计量一次；份额不可得或主体已知金额无法折算计入 identified_unresolved；"
                             "无终点且主体未知差额计入 unpenetrable；非全量披露的残差计入 undisclosed。",
        "calculated_at": dossier.get("as_of_date"),
    }


def _round4(value):
    return None if value is None else round(float(value), 4)


def check_v14(dossier, coverage=None):
    f, method = [], CHECK_METHOD["V14"]
    cov = coverage or compute_coverage(dossier)
    product = (dossier.get("products") or [{}])[0]
    scope = product.get("disclosure_scope")
    declared = dossier.get("coverage") or {}
    if scope in ("TOP10", "TOP5", "PARTIAL") and declared.get("denominator_basis") == "DISCLOSED_PORTFOLIO":
        f.append(finding("F004", "部分披露使用披露合计作分母", "COVERAGE", "coverage",
                         "denominator_basis"))
    if cov.get("denominator_basis") == "NOT_COMPUTABLE":
        if cov.get("penetrated_ratio") is not None:
            f.append(finding("F003", "分母不可核算却给出比例", "COVERAGE", "coverage",
                             "penetrated_ratio"))
    for key in ("identified_ratio", "penetrated_ratio", "identified_unresolved_ratio",
                "unpenetrable_ratio", "undisclosed_ratio", "unidentified_ratio"):
        if declared.get(key) is not None and cov.get(key) is not None:
            if abs(float(declared[key]) - float(cov[key])) > 0.005:
                f.append(finding("F003", "档案比例与重算不符：%s 声明 %.4f，重算 %.4f" %
                                 (key, float(declared[key]), float(cov[key])),
                                 "COVERAGE", "coverage", key))
    if declared.get("identified_unresolved_amount") is not None and cov.get("identified_unresolved_amount") is not None:
        if abs(float(declared["identified_unresolved_amount"]) -
               float(cov["identified_unresolved_amount"])) > max(1.0, float(cov.get("total_accountable") or 1) * 0.005):
            f.append(finding("F003", "identified_unresolved 金额与重算不符", "COVERAGE", "coverage",
                             "identified_unresolved_amount"))
    if declared.get("total_accountable") is not None and cov.get("total_accountable") is not None:
        if abs(float(declared["total_accountable"]) - float(cov["total_accountable"])) > 1.0:
            f.append(finding("F003", "档案分母与重算不符", "COVERAGE", "coverage",
                             "total_accountable"))
    ratios = [cov.get(k) for k in ("penetrated_ratio", "identified_unresolved_ratio",
                                    "unpenetrable_ratio", "undisclosed_ratio", "unidentified_ratio")]
    if all(v is not None for v in ratios):
        total_ratio = sum(float(v) for v in ratios)
        if abs(total_ratio - 1.0) > 0.01:
            f.append(finding("F003", "五个分区比例合计 %.4f，不等于 1" % total_ratio,
                             "COVERAGE", "coverage", "ratios"))
    # 跨期混算：直接持仓报告期不一致已在 V02 报错；这里检查是否同分母
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "recomputed": cov,
    }


def check_v15(dossier, root=None, require_archive_files=False):
    f, method = [], CHECK_METHOD["V15"]
    root_path = Path(root) if root else None
    for ev in dossier.get("evidence", []):
        eid = ev.get("evidence_id")
        archive = ev.get("archive")
        if not archive:
            if ev.get("evidence_level") in ("E1", "E2"):
                f.append(finding("F016", "E1/E2 证据无归档：%s" % eid, "EVIDENCE", eid, "archive"))
            continue
        digest = (archive.get("sha256") or "").lower()
        if not re.fullmatch(r"[a-f0-9]{64}", digest):
            f.append(finding("F017", "SHA-256 格式非法：%s" % eid, "EVIDENCE", eid, "archive.sha256"))
            continue
        file_path = archive.get("file_path")
        if not file_path:
            f.append(finding("F016", "归档缺少文件路径：%s" % eid, "EVIDENCE", eid, "archive.file_path"))
            continue
        resolved = Path(file_path)
        if root_path and not resolved.is_absolute():
            resolved = root_path / file_path
        if not resolved.exists():
            severity = "ERROR" if require_archive_files else "WARN"
            f.append(finding("F016", "归档文件不存在：%s" % resolved, "EVIDENCE", eid,
                             "archive.file_path", severity=severity))
            continue
        actual = sha256_file(resolved)
        if actual != digest:
            f.append(finding("F017", "SHA-256 不符：%s（档案 %s…，实际 %s…）" %
                             (eid, digest[:12], actual[:12]), "EVIDENCE", eid, "archive.sha256"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v16(dossier):
    f, method = [], CHECK_METHOD["V16"]
    history = dossier.get("history") or []
    if not history:
        return [], "NOT_VERIFIABLE", method, {"history_count": 0}
    if len(history) < 2:
        return [], "NOT_VERIFIABLE", method, {"history_count": len(history),
                                               "notes": "仅一期快照，无法做跨期比较"}
    dates = [h.get("report_date") for h in history]
    for value in dates:
        if not parse_date(value):
            f.append(finding("F022", "历史报告期非法：%s" % value, "DOSSIER",
                             dossier.get("dossier_id", "?"), "history.report_date"))
    if len(set(dates)) != len(dates):
        f.append(finding("F022", "历史报告期重复", "DOSSIER",
                         dossier.get("dossier_id", "?"), "history.report_date"))
    as_of = dossier.get("as_of_date")
    for h in history:
        delta = days_between(h.get("report_date"), as_of)
        if delta is not None and delta > 270:
            f.append(finding("F009", "历史快照过期 %d 天：%s" % (delta, h.get("report_date")),
                             "DOSSIER", dossier.get("dossier_id", "?"), "history",
                             severity="WARN"))
    # 同键跨期单位/口径一致性（金额为元，比例 0–1）
    for h in history:
        for pos in h.get("positions", []):
            amount = pos.get("amount")
            if amount is not None and amount > 1e13:
                f.append(finding("F001", "历史持仓金额数量级异常（疑似单位错误）：%s" %
                                 pos.get("canonical_key"), "DOSSIER",
                                 dossier.get("dossier_id", "?"), "history.positions.amount"))
            ratio = pos.get("ratio")
            if ratio is not None and ratio > 1:
                f.append(finding("F003", "历史比例 >1，疑似百分数写法：%s" % pos.get("canonical_key"),
                                 "DOSSIER", dossier.get("dossier_id", "?"), "history.positions.ratio"))
    # 变动摘要复算
    if len(history) >= 2:
        latest = max(history, key=lambda h: h.get("report_date") or "")
        previous = sorted(history, key=lambda h: h.get("report_date") or "")[-2]
        cur = {p.get("canonical_key"): p for p in latest.get("positions", [])}
        prev = {p.get("canonical_key"): p for p in previous.get("positions", [])}
        added = [k for k in cur if k not in prev]
        removed = [k for k in prev if k not in cur]
        detail = {"added": added, "removed": removed, "latest": latest.get("report_date"),
                  "previous": previous.get("report_date")}
    else:
        detail = {}
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, detail


# ---------------------------------------------------------------- v1.2.0 新增验证


def _close(actual, expected, rel=0.01, abs_tol=1.0):
    if actual is None or expected is None:
        return False
    try:
        return abs(float(actual) - float(expected)) <= max(abs_tol, abs(float(expected)) * rel)
    except (TypeError, ValueError):
        return False


def _risk_paths(graph, paths, asset_ids):
    selected = []
    for path in paths:
        if path and path[-1] in asset_ids:
            selected.append(path)
    return selected


def _path_uses_presumption(graph, path):
    for nid in path[1:-1]:
        obj = graph.nodes[nid]["obj"]
        if obj.get("share_status") in ("SOLE_INVESTOR_PRESUMPTION", "SINGLE_ASSET_CONDUIT_PRESUMPTION"):
            return True
    return False


def check_v17(dossier):
    f, method = [], CHECK_METHOD["V17"]
    graph = Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    product = (dossier.get("products") or [{}])[0]
    v12 = is_v12_dossier(dossier)
    if v12:
        pd = product.get("net_assets_detail") or {}
        _validate_amount_fields(pd, "PRODUCT", product.get("product_id", "?"), f)
        pcny, preason = amount_detail_to_cny(pd)
        if preason:
            f.append(finding("F023", "产品净资产不可核算：%s" % preason, "PRODUCT",
                             product.get("product_id", "?"), "net_assets_detail"))
        elif product.get("net_assets") is not None and not _close(pcny, product["net_assets"]):
            f.append(finding("F023", "净资产明细 %.2f 与 net_assets %.2f 不一致" %
                             (pcny, float(product["net_assets"])), "PRODUCT",
                             product.get("product_id", "?"), "net_assets"))
        if pd.get("amount_type") != "PRODUCT_NET_ASSETS":
            f.append(finding("F023", "净资产金额类型必须为 PRODUCT_NET_ASSETS", "PRODUCT",
                             product.get("product_id", "?"), "net_assets_detail.amount_type"))
        for asset in dossier.get("assets", []):
            ad = amount_detail(asset, "asset")
            if not ad.get("_explicit"):
                f.append(finding("F023", "v1.2 资产缺少显式 amount_detail", "ASSET",
                                 asset.get("asset_id", "?"), "amount_detail"))
                continue
            cls = asset.get("asset_class", "")
            exp_types = None
            if cls.startswith("B"):
                exp_types = {"BOND_VALUATION", "BOND_PAR_VALUE"}
            elif cls.startswith("A"):
                exp_types = {"CASH_BALANCE"}
            elif cls.startswith("E01"):
                exp_types = {"TRUST_LOAN_PRINCIPAL"}
            elif cls.startswith("E02"):
                exp_types = {"RECEIVABLE_AMOUNT"}
            elif cls.startswith("E03"):
                exp_types = {"ASSET_POOL_BALANCE"}
            if exp_types and ad.get("amount_type") not in exp_types:
                f.append(finding("F023", "资产金额类型与资产类别不匹配：%s" % ad.get("amount_type"),
                                 "ASSET", asset.get("asset_id", "?"), "amount_detail.amount_type"))
    for risk in dossier.get("risks", []):
        rid = risk.get("risk_id", "?")
        amount = risk.get("exposure_amount")
        detail = amount_detail(risk, "risk")
        if v12 and not detail.get("_explicit"):
            f.append(finding("F023", "v1.2 风险金额缺少显式 amount_detail", "RISK", rid, "amount_detail"))
        if detail.get("amount_type") not in ("CALCULATED_EXPOSURE", "RESIDUAL_UNDISCLOSED",
                                             "OTHER_DISCLOSED_AMOUNT"):
            f.append(finding("F023", "风险敞口金额类型非法：%s" % detail.get("amount_type"),
                             "RISK", rid, "amount_detail.amount_type"))

        unquantified = detail.get("confidence_status") == "UNQUANTIFIED_AMOUNT"
        if unquantified:
            # E10：主体或资产已识别但金额无法可靠折算时，允许记录风险事实，不得伪造成零或 100%
            if detail.get("amount_value") is not None:
                f.append(finding("F023", "UNQUANTIFIED_AMOUNT 的 amount_value 必须为 null", "RISK", rid,
                                 "amount_detail.amount_value"))
            if amount is not None:
                f.append(finding("F023", "无法量化金额不得填写 exposure_amount", "RISK", rid,
                                 "exposure_amount"))
            if not (risk.get("unquantified_reason") or detail.get("amount_value_unknown_reason")):
                f.append(finding("F023", "无法量化金额缺少原因说明", "RISK", rid, "unquantified_reason"))
            if risk.get("confidence") == "CONFIRMED":
                f.append(finding("F023", "金额无法量化时不得标记 CONFIRMED 风险敞口", "RISK", rid,
                                 "confidence"))
        else:
            detail_cny, reason = amount_detail_to_cny(detail)
            if reason:
                f.append(finding("F023", "风险金额不可核算：%s" % reason, "RISK", rid,
                                 "amount_detail.amount_value"))
            elif amount is not None and not _close(detail_cny, amount):
                f.append(finding("F023", "amount_detail 折算 %.2f 与 exposure_amount %.2f 不一致" %
                                 (detail_cny, float(amount)), "RISK", rid, "exposure_amount"))

        category_ids = {c.get("category_id") for c in dossier.get("category_assets", [])}
        cat_refs = [c for c in (risk.get("category_asset_ids") or []) if c]
        ids = [a for a in (risk.get("exposure_asset_ids") or []) if a in graph.nodes]
        for cid in cat_refs:
            if cid not in category_ids:
                f.append(finding("F023", "风险引用不存在的类别级资产 %s" % cid, "RISK", rid,
                                 "category_asset_ids"))

        if cat_refs and not ids:
            # 类别级风险：类别已知、最终发行人未知，金额可追溯至类别对象
            cat_rows = {r["category_id"]: r for r in portfolio_units(dossier, graph)["category_rows"]}
            recomputed, resolved = 0.0, 0
            for cid in cat_refs:
                row = cat_rows.get(cid)
                if not row:
                    continue
                if row["amount"] is None:
                    if not unquantified:
                        f.append(finding("F023", "类别金额不可核算但风险未声明无法量化：%s" % cid, "RISK",
                                         rid, "amount_detail"))
                    continue
                recomputed += row["amount"]
                resolved += 1
            if resolved and not unquantified and amount is not None and not _close(recomputed, amount):
                f.append(finding("F023", "类别级风险金额 %.2f 与类别金额复算 %.2f 不一致" %
                                 (float(amount), recomputed), "RISK", rid, "exposure_amount"))
            if risk.get("confidence") == "CONFIRMED":
                f.append(finding("F023", "仅引用类别级资产不得标记 CONFIRMED 风险", "RISK", rid,
                                 "confidence"))
            if risk.get("exposure_confirmed") is True:
                f.append(finding("F023", "类别级风险不得声明敞口已确认", "RISK", rid, "exposure_confirmed"))
            if not unquantified and amount is None and resolved:
                f.append(finding("F023", "类别级风险缺少敞口金额且未声明无法量化", "RISK", rid,
                                 "exposure_amount"))
            continue

        if cat_refs and ids:
            f.append(finding("F023", "风险同时引用类别汇总与逐笔资产，存在重复计量风险", "RISK", rid,
                             "category_asset_ids"))

        if not ids:
            if risk.get("category") not in ("R11", "R12"):
                f.append(finding("F023", "风险敞口无任何资产路径", "RISK", rid, "exposure_asset_ids"))
            elif detail.get("amount_type") not in ("RESIDUAL_UNDISCLOSED", "OTHER_DISCLOSED_AMOUNT"):
                f.append(finding("F023", "无资产路径的风险金额必须是 residual/other 类型", "RISK", rid,
                                 "amount_detail.amount_type"))
            else:
                # 残差金额允许无资产，但必须有证据和计算说明。
                if not risk.get("evidence_ids"):
                    f.append(finding("F023", "残差金额缺少证据", "RISK", rid, "evidence_ids"))
                if detail.get("calculation_method") in (None, "", "NONE"):
                    f.append(finding("F023", "残差金额缺少计算方法", "RISK", rid,
                                     "amount_detail.calculation_method"))
            continue
        # 同一风险不能同时选择祖先载体和其后代资产，否则会重复相加。
        ancestor_conflict = False
        for aid in ids:
            for other in ids:
                if aid != other and other in graph.children.get(aid, []):
                    ancestor_conflict = True
        if ancestor_conflict:
            f.append(finding("F023", "风险敞口同时包含载体与其底层资产，存在重复计量", "RISK", rid,
                             "exposure_asset_ids"))
        selected_paths = _risk_paths(graph, paths, set(ids))
        if not selected_paths:
            f.append(finding("F023", "风险敞口无法追溯到资产路径", "RISK", rid, "exposure_asset_ids"))
            continue
        recomputed = 0.0
        resolved = 0
        for path in selected_paths:
            exposure, _shares = graph.path_exposure(path)
            if exposure is not None:
                recomputed += exposure
                resolved += 1
        if resolved == 0:
            if not unquantified:
                f.append(finding("F023", "风险敞口路径均无法折算", "RISK", rid, "exposure_asset_ids"))
            continue
        if amount is not None and not _close(recomputed, amount):
            f.append(finding("F023", "风险金额 %.2f 与路径复算 %.2f 偏差超过 1%%" %
                             (float(amount), recomputed), "RISK", rid, "exposure_amount"))
        elif amount is not None and not _close(recomputed, amount, rel=0.0005, abs_tol=1.0):
            f.append(finding("F023", "风险金额与路径复算存在舍入差异：%.2f vs %.2f" %
                             (float(amount), recomputed), "RISK", rid, "exposure_amount",
                             severity="WARN"))
        ratio = risk.get("exposure_ratio")
        denom = risk.get("ratio_denominator_value")
        if denom is None and risk.get("ratio_denominator") in ("PRODUCT_NET_ASSETS", "NET_ASSETS"):
            denom = product.get("net_assets")
        if denom is None and risk.get("ratio_denominator") == "TOTAL_ASSETS":
            denom = balance_sheet(product)["total_assets"]
        if ratio is not None and isinstance(denom, (int, float)) and denom > 0 and amount is not None:
            expected_ratio = float(amount) / float(denom)
            if abs(float(ratio) - expected_ratio) > 0.005:
                f.append(finding("F023", "风险比例 %.4f 与金额/分母 %.4f 不一致" %
                                 (float(ratio), expected_ratio), "RISK", rid, "exposure_ratio"))
        if detail.get("confidence_status") in ("ESTIMATED_AMOUNT", "UPPER_BOUND_AMOUNT"):
            if risk.get("confidence") == "CONFIRMED":
                f.append(finding("F023", "非确认金额不得标记为 CONFIRMED 风险", "RISK", rid,
                                 "confidence"))
        if risk.get("confidence") == "CONFIRMED" and any(_path_uses_presumption(graph, p) for p in selected_paths):
            f.append(finding("F023", "基于份额推定的敞口不得标记为 CONFIRMED", "RISK", rid, "confidence"))
        if v12 and risk.get("uses_current_holdings", True):
            for aid in ids:
                ad = amount_detail(graph.nodes[aid]["obj"], "asset")
                if ad.get("reporting_period") and product.get("report_date") and \
                        str(ad["reporting_period"]) != str(product["report_date"]):
                    f.append(finding("F023", "风险引用非当前报告期资产 %s" % aid, "RISK", rid,
                                     "exposure_asset_ids"))
                    break
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}




def _presumption_ok(asset, kind):
    p = asset.get("share_presumption") or {}
    if kind == "sole":
        required = ("sole_investor_evidence", "carrier_structure", "liabilities_or_subordination",
                    "nav_reconciliation", "scope", "invalidation_conditions")
        missing = [x for x in required if p.get(x) in (None, "", [], {}) or p.get(x) is False]
        other_investors = p.get("other_investors")
        other_assets = p.get("other_assets")
        if other_investors is True or other_assets is True:
            missing.append("other_investors_are_present")
        return (not missing), missing
    required = ("single_asset_or_project", "amount_reconciliation",
                "no_material_other_assets_or_liabilities", "source_sufficiency",
                "no_conflict", "scope", "invalidation_conditions")
    missing = [x for x in required if p.get(x) in (None, "", [], {}) or p.get(x) is False]
    return (not missing), missing


def check_v18(dossier):
    f, method = [], CHECK_METHOD["V18"]
    graph = Graph(dossier)
    v12 = is_v12_dossier(dossier)
    for asset in dossier.get("assets", []):
        aid = asset.get("asset_id", "?")
        parents = [p for p in graph.parents.get(aid, []) if graph.nodes.get(p, {}).get("kind") in ("product", "asset")]
        nested_parents = [p for p in parents if graph.nodes[p]["kind"] == "asset"]
        status = asset.get("share_status")
        share = asset.get("parent_ownership_share")
        is_carrier = asset.get("node_type") in CARRIER_TYPES or asset.get("carrier_net_assets") is not None
        share_scope = asset.get("share_scope")
        if share_scope is None:
            share_scope = "NESTED_CARRIER" if nested_parents else (
                "TOP_LEVEL_DIRECT" if parents else "NOT_APPLICABLE")
        if share_scope == "TOP_LEVEL_DIRECT" and nested_parents:
            f.append(finding("F024", "声明顶层直接持有，但存在上层载体持有", "ASSET", aid, "share_scope"))
        if share_scope == "NESTED_CARRIER" and not nested_parents:
            f.append(finding("F024", "声明嵌套载体份额，但没有上层载体", "ASSET", aid, "share_scope"))
        if share_scope == "TOP_LEVEL_DIRECT" and status == "SHARE_UNAVAILABLE":
            f.append(finding("F024", "顶层直接持有不适用 SHARE_UNAVAILABLE：直接持有比例与嵌套份额语义不同",
                             "ASSET", aid, "share_status", severity="WARN"))
        if share_scope == "TOP_LEVEL_DIRECT" and asset.get("underlying_asset_allocation") is not None:
            f.append(finding("F024", "顶层直接持有比例不得解释为底层资产分配比例", "ASSET", aid,
                             "underlying_asset_allocation"))
        # E11：只有被嵌套载体持有的资产才需要份额证明
        if v12 and nested_parents and is_carrier and status not in SHARE_STATUSES:
            f.append(finding("F024", "被载体持有的资产缺少 share_status", "ASSET", aid, "share_status"))
        if status in ("VERIFIED_SHARE",):
            if not isinstance(share, (int, float)) or share < 0 or share > 1.000001:
                f.append(finding("F024", "VERIFIED_SHARE 必须有 0–1 的 parent_ownership_share", "ASSET",
                                 aid, "parent_ownership_share"))
            elif parents:
                parent_nav = None
                for p in parents:
                    parent_nav = graph.nodes[p].get("nav")
                    break
                if isinstance(parent_nav, (int, float)) and parent_nav > 0 and asset.get("amount") is not None:
                    implied = float(asset.get("amount")) / parent_nav if asset.get("amount_unit") == "YUAN" else None
                    if implied is not None and abs(float(share) - implied) > 0.01:
                        f.append(finding("F024", "声明份额与 持有金额/载体净资产 不一致", "ASSET", aid,
                                         "parent_ownership_share"))
            if not asset.get("share_evidence_ids"):
                f.append(finding("F024", "VERIFIED_SHARE 缺少份额证据", "ASSET", aid, "share_evidence_ids"))
        if status == "SOLE_INVESTOR_PRESUMPTION":
            ok, fields = _presumption_ok(asset, "sole")
            if not ok:
                f.append(finding("F024", "单一投资人推定证据不完整：%s" % ",".join(fields), "ASSET", aid,
                                 "share_presumption"))
            if share is not None and share > 1.0:
                f.append(finding("F024", "推定份额超过 100%", "ASSET", aid, "parent_ownership_share"))
        if status == "SINGLE_ASSET_CONDUIT_PRESUMPTION":
            ok, fields = _presumption_ok(asset, "single")
            if not ok:
                f.append(finding("F024", "单一资产通道推定证据不完整：%s" % ",".join(fields), "ASSET", aid,
                                 "share_presumption"))
            if not asset.get("share_evidence_ids"):
                f.append(finding("F024", "单一资产通道推定缺少证据", "ASSET", aid, "share_evidence_ids"))
        if status in ("SHARE_UNAVAILABLE", "SHARE_CONFLICTED"):
            if isinstance(share, (int, float)) and share > 0:
                f.append(finding("F024", "份额不可得/冲突时不得给出数值份额", "ASSET", aid,
                                 "parent_ownership_share"))
        if status == "SHARE_CONFLICTED" and asset.get("verification_status") == "PASS":
            f.append(finding("F024", "份额冲突的资产不得标记 PASS", "ASSET", aid, "verification_status"))
        allocation = asset.get("underlying_asset_allocation")
        if allocation is not None:
            if not isinstance(allocation, (int, float)) or allocation < 0 or allocation > 1.000001:
                f.append(finding("F024", "underlying_asset_allocation 必须在 0–1", "ASSET", aid,
                                 "underlying_asset_allocation"))
            carrier_total = asset.get("carrier_total_assets")
            if parents:
                carrier_total = carrier_total or graph.nodes[parents[0]].get("nav")
            if isinstance(carrier_total, (int, float)) and carrier_total > 0 and asset.get("amount") is not None:
                expected = float(asset.get("amount")) / carrier_total
                if abs(float(allocation) - expected) > 0.01:
                    f.append(finding("F024", "底层配置比例与 资产金额/载体总资产 不一致", "ASSET", aid,
                                     "underlying_asset_allocation"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v19(dossier):
    f, method = [], CHECK_METHOD["V19"]
    v12 = is_v12_dossier(dossier)
    masters = dossier.get("bond_masters", [])
    by_id = {m.get("bond_master_id"): m for m in masters}
    code_issuers = {}
    for m in masters:
        code = str(m.get("bond_code") or "").upper()
        issuer = m.get("issuer_id") or m.get("issuer_name")
        if code and issuer:
            code_issuers.setdefault(code, set()).add(issuer)
        if m.get("issuer_sector") is not None or m.get("risk_category") is not None:
            f.append(finding("F025", "债券主档只能证明身份，不得携带发行人风险属性", "BOND_MASTER",
                             m.get("bond_master_id", "?"), "issuer_sector"))
        if m.get("mapping_status") == "MULTIPLE_CANDIDATES" and m.get("used_as_confirmed"):
            f.append(finding("F025", "多候选映射不得作为已确认发行人", "BOND_MASTER",
                             m.get("bond_master_id", "?"), "mapping_status"))
        if m.get("issuer_former_names") and not m.get("issuer_change_evidence_id"):
            f.append(finding("F025", "发行人更名缺少变更证据", "BOND_MASTER",
                             m.get("bond_master_id", "?"), "issuer_former_names"))
        ev_id = m.get("evidence_id")
        ev = next((e for e in dossier.get("evidence", []) if e.get("evidence_id") == ev_id), None)
        if ev and ev.get("evidence_level") not in ("E1", "E2"):
            f.append(finding("F025", "债券主档证据不足 E2", "BOND_MASTER",
                             m.get("bond_master_id", "?"), "evidence_id"))
    for code, issuers in code_issuers.items():
        if len(issuers) > 1:
            f.append(finding("F025", "同一债券代码映射到多个发行人：%s" % code, "BOND_MASTER",
                             code, "issuer_id"))
    for asset in dossier.get("assets", []):
        if not (asset.get("asset_class", "").startswith("B")):
            continue
        aid = asset.get("asset_id", "?")
        bm_id = asset.get("bond_master_id")
        if bm_id:
            bm = by_id.get(bm_id)
            if not bm:
                f.append(finding("F025", "引用了不存在的债券主档 %s" % bm_id, "ASSET", aid, "bond_master_id"))
                continue
            if asset.get("bond_code") and str(asset["bond_code"]).upper() != str(bm.get("bond_code") or "").upper():
                f.append(finding("F025", "资产债券代码与主档不一致", "ASSET", aid, "bond_code"))
            if asset.get("issuer_name") and bm.get("issuer_name") and \
                    norm_text(asset["issuer_name"]) != norm_text(bm["issuer_name"]):
                f.append(finding("F025", "资产发行人名称与主档不一致", "ASSET", aid, "issuer_name"))
            if bm.get("mapping_status") != "UNIQUE_MAPPING":
                f.append(finding("F025", "非唯一映射不得视为已确认发行人", "ASSET", aid, "bond_master_id"))
            if bm.get("mapping_method") == "FUZZY_NAME" and bm.get("mapping_status") == "UNIQUE_MAPPING":
                f.append(finding("F025", "仅凭简称模糊匹配不得确认发行人", "ASSET", aid, "bond_master_id"))
        elif v12 and asset.get("look_through_status") == "FULL":
            f.append(finding("F025", "v1.2 已穿透债券缺少 BOND_MASTER 映射", "ASSET", aid, "bond_master_id",
                             severity="WARN"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v20(dossier):
    f, method = [], CHECK_METHOD["V20"]
    graph = Graph(dossier)
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    reachable = set()
    for path in paths:
        reachable.update(path)
    by_key = {}
    by_economic = {}
    for aid, node in graph.nodes.items():
        if node["kind"] != "asset" or aid not in reachable:
            continue
        obj = node["obj"]
        key = canonical_key(obj)
        by_key.setdefault(key, []).append(obj)
        eid = obj.get("economic_exposure_id")
        if eid:
            by_economic.setdefault(eid, []).append(obj)
        if asset_view(obj) == "HISTORICAL_SNAPSHOT":
            f.append(finding("F026", "历史快照不得进入当前资产图", "ASSET", aid, "view_type"))
    for key, items in by_key.items():
        views = {asset_view(x) for x in items}
        if "PRE_LOOKTHROUGH" in views and "POST_LOOKTHROUGH" in views:
            f.append(finding("F026", "同一经济资产同时存在穿透前/后视图：%s" % key, "ASSET",
                             key, "view_type"))
        if "DIRECT_HOLDINGS" in views and "POST_LOOKTHROUGH" in views:
            f.append(finding("F026", "直接持有与穿透后视图重复：%s" % key, "ASSET", key, "view_type"))
        if "AGGREGATED_HOLDINGS" in views and "POST_LOOKTHROUGH" in views:
            f.append(finding("F026", "聚合视图与逐笔视图重复：%s" % key, "ASSET", key, "view_type"))
        if len(items) > 1:
            paths_for = [p for p in paths if p[-1] in {x.get("asset_id") for x in items}]
            if len(paths_for) > 1:
                for x in items:
                    if not x.get("multi_path_group_id"):
                        f.append(finding("F026", "同一资产多路径持有但未登记合并组", "ASSET",
                                         x.get("asset_id", "?"), "multi_path_group_id", severity="WARN"))
                        break
    for eid, items in by_economic.items():
        views = {asset_view(x) for x in items}
        if len(items) > 1 and ("PRE_LOOKTHROUGH" in views or "HISTORICAL_SNAPSHOT" in views):
            f.append(finding("F026", "经济敞口 %s 在多个视图重复" % eid, "ASSET", eid, "economic_exposure_id"))
    product = (dossier.get("products") or [{}])[0]
    if v12 := is_v12_dossier(dossier):
        for asset in dossier.get("assets", []):
            if asset.get("view_type") not in VIEW_TYPES:
                f.append(finding("F026", "资产缺少合法 view_type", "ASSET", asset.get("asset_id", "?"), "view_type"))
            if asset.get("view_type") == "HISTORICAL_SNAPSHOT" and \
                    str(asset.get("report_date")) != str(product.get("report_date")):
                f.append(finding("F026", "历史快照报告期与当前产品不一致", "ASSET",
                                 asset.get("asset_id", "?"), "report_date"))
        if dossier.get("exposure_view") not in (None, "POST_LOOKTHROUGH", "AGGREGATED_HOLDINGS"):
            f.append(finding("F026", "最终敞口视图必须是 POST/AGGREGATED", "DOSSIER",
                             dossier.get("dossier_id", "?"), "exposure_view"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def is_v121_dossier(dossier):
    try:
        return tuple(int(x) for x in str(dossier.get("schema_version", "1.1.0")).split(".")[:3]) >= (1, 2, 1)
    except (TypeError, ValueError):
        return False


def check_v21(dossier, coverage=None):
    f, method = [], CHECK_METHOD["V21"]
    cov = coverage or compute_coverage(dossier)
    declared = dossier.get("coverage") or {}
    v12 = is_v12_dossier(dossier)
    if v12:
        for key in ("identified_unresolved_amount", "unidentified_amount", "category_level_amount"):
            if key not in declared:
                f.append(finding("F027", "v1.2 覆盖率缺少五分区字段 %s" % key, "COVERAGE", "coverage", key))
    if is_v121_dossier(dossier):
        for key in ("leverage", "overlap", "category_undisclosed_amount"):
            if key not in declared:
                f.append(finding("F027", "v1.2.1 覆盖率缺少口径字段 %s" % key, "COVERAGE", "coverage", key))
    amounts = [cov.get(k) or 0.0 for k in
               ("penetrated_amount", "identified_unresolved_amount", "unpenetrable_amount",
                "undisclosed_amount", "unidentified_amount")]
    if any(float(x) < -1e-6 for x in amounts):
        f.append(finding("F027", "分区金额为负", "COVERAGE", "coverage", "amounts"))
    total = cov.get("total_accountable")
    if total is not None:
        if abs(sum(amounts) - float(total)) > max(1.0, float(total) * 0.005):
            f.append(finding("F027", "五分区金额不闭合：合计 %.2f，分母 %.2f" %
                             (sum(amounts), float(total)), "COVERAGE", "coverage", "amounts"))
        identified = amounts[0] + amounts[1] + amounts[2]
        if abs(identified - float(cov.get("identified_amount") or 0)) > max(1.0, float(total) * 0.005):
            f.append(finding("F027", "identified_amount 不等于三层已识别金额之和", "COVERAGE",
                             "coverage", "identified_amount"))
        ratios = [cov.get(k) for k in ("penetrated_ratio", "identified_unresolved_ratio",
                                        "unpenetrable_ratio", "undisclosed_ratio", "unidentified_ratio")]
        if all(v is not None for v in ratios) and abs(sum(float(v) for v in ratios) - 1.0) > 0.01:
            f.append(finding("F027", "五分区比例合计不等于 1", "COVERAGE", "coverage", "ratios"))

    # E06：类别级资产必须按其 lookthrough_status 进入对应分区，UNDISCLOSED 不得混入 identified_unresolved
    if v12:
        cat_buckets = cov.get("category_bucket_amounts") or {}
        cat_undisclosed = float(cat_buckets.get("undisclosed") or 0.0)
        cat_total = float(cov.get("category_level_amount") or 0.0)
        cat_in_identified = float(cat_buckets.get("identified_unresolved") or 0.0)
        if cat_total > 0:
            covered = sum(float(cat_buckets.get(k) or 0.0) for k in
                          ("penetrated", "identified_unresolved", "unpenetrable", "undisclosed", "unidentified"))
            if covered < cat_total - max(1.0, cat_total * 0.005):
                f.append(finding("F027", "类别级金额未完整进入五分区：%.2f / %.2f" % (covered, cat_total),
                                 "COVERAGE", "coverage", "category_level_amount"))
        if cat_undisclosed > 0:
            if float(cov.get("undisclosed_amount") or 0.0) < cat_undisclosed - 1.0:
                f.append(finding("F027", "类别级 UNDISCLOSED 金额未计入未披露分区", "COVERAGE",
                                 "coverage", "undisclosed_amount"))
            if declared.get("undisclosed_ratio") is not None and float(declared["undisclosed_ratio"]) <= 0:
                f.append(finding("F027", "存在未披露资产但 undisclosed_ratio 为 0", "COVERAGE",
                                 "coverage", "undisclosed_ratio"))
            if declared.get("undisclosed_amount") is not None and float(declared["undisclosed_amount"]) <= 0:
                f.append(finding("F027", "存在未披露资产但 undisclosed_amount 为 0", "COVERAGE",
                                 "coverage", "undisclosed_amount"))
            if declared.get("identified_unresolved_amount") is not None and \
                    float(declared["identified_unresolved_amount"]) < cat_undisclosed - 1.0 and \
                    float(declared["undisclosed_amount"] or 0.0) <= 0:
                f.append(finding("F027", "未披露类别金额被归入已识别未折算分区", "COVERAGE",
                                 "coverage", "identified_unresolved_amount"))
        if cov.get("unknown_top_level_count") or cov.get("unknown_category_count"):
            if cov.get("unidentified_amount") in (None, 0):
                f.append(finding("F027", "存在未知金额但未单独披露", "COVERAGE", "coverage",
                                 "unidentified_amount", severity="WARN"))

    # 声明值与复算值分离：声明被篡改必须被发现，而不是只看复算结果自洽
    if total is not None and declared.get("total_accountable") is not None:
        tolerance = max(1.0, float(total) * 0.005)
        for key in ("penetrated_amount", "identified_unresolved_amount", "unpenetrable_amount",
                    "undisclosed_amount", "unidentified_amount"):
            if declared.get(key) is not None and abs(float(declared[key]) - float(cov.get(key) or 0.0)) > tolerance:
                f.append(finding("F027", "声明分区金额与复算不符：%s 声明 %.2f，复算 %.2f" %
                                 (key, float(declared[key]), float(cov.get(key) or 0.0)),
                                 "COVERAGE", "coverage", key))
    lev = cov.get("leverage") or {}
    if lev.get("identity_status") == "UNBALANCED":
        f.append(finding("F027", "资产负债恒等式不成立，覆盖率分母不可信", "COVERAGE", "coverage",
                         "leverage.identity_status"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v22(dossier):
    f, method = [], CHECK_METHOD["V22"]
    product = (dossier.get("products") or [{}])[0]
    bs = balance_sheet(product)
    net = bs["net_assets"]
    total_assets = bs["total_assets"]
    asset_base = bs["accounting_asset_base"]
    categories = dossier.get("category_assets", [])
    asset_ids = {a.get("asset_id") for a in dossier.get("assets", [])}
    seen = set()
    cat_total = 0.0
    cat_net_ratio = 0.0
    for cat in categories:
        cid = cat.get("category_id", "?")
        for field in ("category_id", "category_type", "category_name", "category_amount",
                      "category_ratio", "reporting_period", "disclosure_level", "source_id",
                      "evidence_id", "lookthrough_status", "amount_detail"):
            if field not in cat:
                f.append(finding("F028", "类别级资产缺少字段 %s" % field, "CATEGORY_ASSET", cid, field))
        if cat.get("category_type") not in CATEGORY_TYPES:
            f.append(finding("F028", "未知类别类型 %s" % cat.get("category_type"), "CATEGORY_ASSET",
                             cid, "category_type"))
        if cat.get("disclosure_level") not in DISCLOSURE_LEVELS:
            f.append(finding("F028", "未知披露层级 %s" % cat.get("disclosure_level"), "CATEGORY_ASSET",
                             cid, "disclosure_level"))
        if cat.get("lookthrough_status") not in LOOK_THROUGH_STATUSES:
            f.append(finding("F028", "未知穿透状态 %s" % cat.get("lookthrough_status"), "CATEGORY_ASSET",
                             cid, "lookthrough_status"))
        if cat.get("disclosure_scope") not in (None,) + tuple(ASSET_DISCLOSURE_SCOPES):
            f.append(finding("F028", "未知披露范围 %s" % cat.get("disclosure_scope"), "CATEGORY_ASSET",
                             cid, "disclosure_scope"))
        if cat.get("overlap_status") not in (None,) + tuple(OVERLAP_STATUSES):
            f.append(finding("F028", "未知重叠状态 %s" % cat.get("overlap_status"), "CATEGORY_ASSET",
                             cid, "overlap_status"))
        included = cat.get("included_asset_ids")
        if included is not None:
            if not isinstance(included, list):
                f.append(finding("F028", "included_asset_ids 必须是数组", "CATEGORY_ASSET", cid,
                                 "included_asset_ids"))
            else:
                for aid in included:
                    if aid not in asset_ids:
                        f.append(finding("F028", "类别汇总包含不存在的逐笔资产 %s" % aid, "CATEGORY_ASSET",
                                         cid, "included_asset_ids"))
                if cat.get("overlap_status") in (None, "NO_OVERLAP") and included:
                    f.append(finding("F028", "登记了 included_asset_ids 却声明 NO_OVERLAP", "CATEGORY_ASSET",
                                     cid, "overlap_status"))
        if cat.get("risk_tags"):
            if not isinstance(cat["risk_tags"], list):
                f.append(finding("F028", "risk_tags 必须是数组", "CATEGORY_ASSET", cid, "risk_tags"))
            else:
                for tag in cat["risk_tags"]:
                    if tag not in RISK_ATTRIBUTES and not str(tag).startswith("R"):
                        f.append(finding("F028", "未知风险属性标签 %s" % tag, "CATEGORY_ASSET", cid,
                                         "risk_tags"))
        if cid in seen:
            f.append(finding("F028", "类别级资产 ID 重复", "CATEGORY_ASSET", cid, "category_id"))
        seen.add(cid)
        value, reason = _category_amount_cny(cat)
        if reason:
            f.append(finding("F028", "类别金额不可核算：%s" % reason, "CATEGORY_ASSET", cid, "category_amount"))
            continue
        detail = cat.get("amount_detail") or {}
        if detail and detail.get("amount_value") is not None and not _close(detail["amount_value"], cat.get("category_amount")):
            f.append(finding("F028", "类别金额与 amount_detail 不一致", "CATEGORY_ASSET", cid,
                             "amount_detail.amount_value"))
        cat_total += value or 0.0
        if value is None or value <= 0:
            f.append(finding("F028", "类别金额必须为正", "CATEGORY_ASSET", cid, "category_amount"))
        ratio = cat.get("category_ratio")
        ratio_base = cat.get("ratio_denominator") or "NET_ASSETS"
        denominator = total_assets if (ratio_base == "TOTAL_ASSETS" and total_assets) else net
        if ratio is not None and isinstance(denominator, (int, float)) and denominator > 0:
            if abs(float(ratio) - value / float(denominator)) > 0.005:
                f.append(finding("F028", "类别比例与 金额/%s 不一致" %
                                 ("总资产" if denominator is total_assets else "净资产"),
                                 "CATEGORY_ASSET", cid, "category_ratio"))
        if isinstance(net, (int, float)) and net > 0:
            cat_net_ratio += (value or 0.0) / float(net)
        if cat.get("lookthrough_status") == "FULL" and not cat.get("instrument_ids"):
            f.append(finding("F028", "类别级资产不得冒充逐笔 FULL", "CATEGORY_ASSET", cid,
                             "lookthrough_status"))
        if cat.get("lookthrough_status") == "FULL" and not cat.get("per_instrument_status"):
            f.append(finding("F028", "类别声明 FULL 但未登记逐笔可得性", "CATEGORY_ASSET", cid,
                             "per_instrument_status", severity="WARN"))

    # E04：类别金额上限按产品核算口径判断，不得一律用净资产截断合法杠杆
    if isinstance(asset_base, (int, float)) and asset_base > 0 and cat_total > asset_base * 1.005:
        f.append(finding("F028", "类别级金额 %.2f 超过可核算资产基数 %.2f，且无法解释" % (cat_total, asset_base),
                         "CATEGORY_ASSET", "category_assets", "category_amount"))
    elif isinstance(net, (int, float)) and net > 0 and cat_total > net * 1.005 and total_assets is None:
        f.append(finding("F028", "类别级金额 %.2f 超过净资产 %.2f，但未披露总资产/总负债，杠杆无法核验" %
                         (cat_total, net), "CATEGORY_ASSET", "category_assets", "category_amount"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "category_total": round(cat_total, 2),
        "asset_base": asset_base,
        "net_ratio": round(cat_net_ratio, 4),
    }


def check_v23(dossier, root=None):
    f, method = [], CHECK_METHOD["V23"]
    deliverables = dossier.get("deliverables")
    root_path = Path(root) if root else None
    if deliverables:
        for item in deliverables:
            rel = item.get("path") if isinstance(item, dict) else str(item)
            digest = item.get("sha256") if isinstance(item, dict) else None
            if not rel:
                f.append(finding("F029", "交付物条目缺少路径", "DOSSIER", dossier.get("dossier_id", "?"),
                                 "deliverables"))
                continue
            p = Path(rel)
            if root_path and not p.is_absolute():
                p = root_path / p
            if not p.exists():
                f.append(finding("F029", "承诺交付物不存在：%s" % rel, "DOSSIER",
                                 dossier.get("dossier_id", "?"), "deliverables"))
                continue
            if digest:
                actual = hashlib.sha256(p.read_bytes()).hexdigest()
                if actual.lower() != str(digest).lower():
                    f.append(finding("F029", "交付物哈希不符：%s" % rel, "DOSSIER",
                                     dossier.get("dossier_id", "?"), "deliverables"))
    elif is_v12_dossier(dossier) and root_path:
        for rel in DELIVERABLE_REQUIRED:
            if not (root_path / rel).exists():
                f.append(finding("F029", "缺少必要交付物：%s" % rel, "DOSSIER",
                                 dossier.get("dossier_id", "?"), rel))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def _load_freshness_policy():
    path = Path(__file__).resolve().parent.parent / "references" / "freshness-policy.json"
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"product_types": {}, "document_types": {}, "default": {"current": 120, "recent": 270, "aging": 365}}


def _freshness_for_days(days, thresholds):
    if days is None:
        return "UNKNOWN_FRESHNESS"
    if days <= thresholds.get("current", 120):
        return "CURRENT"
    if days <= thresholds.get("recent", 270):
        return "RECENT"
    if days <= thresholds.get("aging", 365):
        return "AGING"
    return "STALE"


def _days_between(start, end):
    return days_between(start, end)


def check_v24(dossier):
    f, method = [], CHECK_METHOD["V24"]
    policy = _load_freshness_policy()
    product = (dossier.get("products") or [{}])[0]
    as_of = dossier.get("as_of_date")
    classification = dossier.get("product_classification") or {}
    ptype = classification.get("product_type_l2") or product.get("product_type")
    thresholds = policy.get("product_types", {}).get(ptype, policy.get("default", {}))
    days = _days_between(product.get("report_date"), as_of)
    computed = _freshness_for_days(days, thresholds)
    if days is None:
        f.append(finding("F030", "产品报告期不可解析，无法判断时效", "PRODUCT",
                         product.get("product_id", "?"), "report_date"))
    elif days < 0:
        f.append(finding("F030", "产品报告期晚于调查基准日，时效判断无效", "PRODUCT",
                         product.get("product_id", "?"), "report_date"))
    declared = product.get("freshness_status")
    if is_v12_dossier(dossier) and declared is None:
        f.append(finding("F030", "v1.2 产品缺少 freshness_status", "PRODUCT",
                         product.get("product_id", "?"), "freshness_status"))
    if declared and computed != "UNKNOWN_FRESHNESS" and declared != computed:
        f.append(finding("F030", "时效声明 %s 与按策略重算 %s 不一致" % (declared, computed),
                         "PRODUCT", product.get("product_id", "?"), "freshness_status"))
    if computed == "STALE" and any(r.get("confidence") == "CONFIRMED" for r in dossier.get("risks", [])):
        f.append(finding("F030", "过期产品报告不得支撑当前 CONFIRMED 风险结论", "PRODUCT",
                         product.get("product_id", "?"), "report_date"))
    if declared == "SUPERSEDED" and not product.get("superseded_by"):
        f.append(finding("F030", "SUPERSEDED 缺少替代资料", "PRODUCT",
                         product.get("product_id", "?"), "superseded_by"))
    for ev in dossier.get("evidence", []):
        if ev.get("evidence_level") not in ("E1", "E2"):
            continue
        doc_type = ev.get("document_type") or ev.get("source_type")
        eth = policy.get("document_types", {}).get(doc_type)
        if not eth:
            eth = thresholds
        edays = _days_between(ev.get("report_date") or ev.get("publication_date"), as_of)
        ecomp = _freshness_for_days(edays, eth)
        edecl = ev.get("freshness_status")
        if edecl and ecomp != "UNKNOWN_FRESHNESS" and edecl != ecomp:
            f.append(finding("F030", "证据时效声明 %s 与重算 %s 不一致" % (edecl, ecomp),
                             "EVIDENCE", ev.get("evidence_id", "?"), "freshness_status"))
        if ecomp == "STALE" and ev.get("claim_type") in ("HOLDING_AMOUNT", "HOLDING_RATIO", "RISK_CONCLUSION") \
                and any(r.get("confidence") == "CONFIRMED" for r in dossier.get("risks", [])):
            f.append(finding("F030", "过期证据不得支撑当前 CONFIRMED 结论", "EVIDENCE",
                             ev.get("evidence_id", "?"), "report_date"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "product_age_days": days, "product_freshness": computed,
    }


def check_v25(dossier):
    f, method = [], CHECK_METHOD["V25"]
    if not is_v12_dossier(dossier):
        return f, "NOT_APPLICABLE", method, {"reason": "legacy schema"}
    plan = dossier.get("retrieval_plan")
    if not isinstance(plan, dict):
        f.append(finding("F031", "缺少 retrieval_plan", "DOSSIER", dossier.get("dossier_id", "?"),
                         "retrieval_plan"))
        return f, "FAIL", method, {}
    required = ("plan_id", "product_identity", "expected_disclosures", "official_sources",
                "target_report_periods", "carriers_to_lookthrough", "expected_underlying_types",
                "searches", "failures", "incomplete_items", "unresolved_items",
                "prepared_at", "prepared_before_search")
    for key in required:
        if key not in plan:
            f.append(finding("F031", "retrieval_plan 缺少字段 %s" % key, "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.%s" % key))
    if plan.get("prepared_before_search") is not True:
        f.append(finding("F031", "检索计划必须形成于检索之前", "DOSSIER",
                         dossier.get("dossier_id", "?"), "retrieval_plan.prepared_before_search"))
    for key in ("expected_disclosures", "official_sources", "target_report_periods", "searches"):
        if not plan.get(key):
            f.append(finding("F031", "retrieval_plan.%s 为空" % key, "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.%s" % key))

    searches = plan.get("searches") or []
    found = 0
    for s in searches:
        if s.get("status") not in SEARCH_STATUSES:
            f.append(finding("F031", "检索状态非法：%s" % s.get("status"), "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.searches.status"))
        if s.get("status") == "FOUND":
            found += 1
            if not s.get("evidence_id"):
                f.append(finding("F031", "检索成功但未登记证据", "DOSSIER",
                                 dossier.get("dossier_id", "?"), "retrieval_plan.searches.evidence_id"))
        if s.get("status") == "FAILED" and not s.get("error"):
            f.append(finding("F031", "检索失败未记录错误", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.searches.error"))
        if s.get("status") == "NO_RESULT" and s.get("error"):
            f.append(finding("F031", "搜索无结果不得记为访问失败", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.searches.status"))
    if not found:
        f.append(finding("F031", "没有任何检索成功记录", "DOSSIER", dossier.get("dossier_id", "?"),
                         "retrieval_plan.searches"))

    # E02：无嵌套载体是合法结论，但必须是“调查后确认”的空集合，而不是漏检
    carriers = plan.get("carriers_to_lookthrough")
    if not isinstance(carriers, list):
        f.append(finding("F031", "carriers_to_lookthrough 必须是数组（无嵌套时为 []）", "DOSSIER",
                         dossier.get("dossier_id", "?"), "retrieval_plan.carriers_to_lookthrough"))
        carriers = None
    if carriers == []:
        reason = plan.get("no_carrier_reason")
        if reason not in NO_CARRIER_REASONS:
            f.append(finding("F031", "无嵌套载体的空数组必须声明合法 no_carrier_reason（%s）" %
                             "/".join(NO_CARRIER_REASONS), "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.no_carrier_reason"))
        if not (plan.get("no_carrier_evidence_ids") or plan.get("no_carrier_basis")):
            f.append(finding("F031", "空载体清单缺少检索依据（no_carrier_evidence_ids / no_carrier_basis）",
                             "DOSSIER", dossier.get("dossier_id", "?"),
                             "retrieval_plan.no_carrier_evidence_ids"))
        reason = plan.get("no_carrier_reason")
        product = (dossier.get("products") or [{}])[0]
        structurally_nested = product.get("product_type") in ("FOF", "ETF_FEEDER_FUND")
        graph = Graph(dossier)
        nested_assets = [a for a in dossier.get("assets", [])
                         if a.get("node_type") in CARRIER_TYPES
                         and graph.nodes.get(a.get("asset_id"), {}).get("kind") == "asset"]
        nested_categories = [c for c in dossier.get("category_assets", [])
                             if c.get("category_type") in ("ETF", "PUBLIC_FUND", "REIT")]
        if nested_assets or nested_categories:
            f.append(finding("F031", "档案中存在嵌套载体（%d 个资产 / %d 个类别），却声明无嵌套载体" %
                             (len(nested_assets), len(nested_categories)), "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.carriers_to_lookthrough"))
        if structurally_nested and reason in ("NO_NESTING", "INDEX_DIRECT"):
            f.append(finding("F031", "产品结构（%s）与 no_carrier_reason=%s 矛盾" %
                             (product.get("product_type"), reason), "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.no_carrier_reason"))
        if plan.get("unresolved_items") or any(s.get("status") in ("FAILED", "BLOCKED") for s in searches):
            f.append(finding("F031", "存在未完成检索却声明无嵌套载体", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.carriers_to_lookthrough"))
    elif carriers:
        if plan.get("no_carrier_reason"):
            f.append(finding("F031", "存在待穿透载体时不得声明 no_carrier_reason", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.no_carrier_reason"))
        if not plan.get("expected_underlying_types"):
            f.append(finding("F031", "retrieval_plan.expected_underlying_types 为空", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.expected_underlying_types"))
    elif not plan.get("expected_underlying_types"):
        f.append(finding("F031", "retrieval_plan.expected_underlying_types 为空", "DOSSIER",
                         dossier.get("dossier_id", "?"), "retrieval_plan.expected_underlying_types"))

    official_names = {s.get("name") for s in (plan.get("official_sources") or []) if isinstance(s, dict)}
    searched_sources = {s.get("source") for s in searches}
    if official_names and not (official_names & searched_sources):
        f.append(finding("F031", "未检索任何登记的官方来源", "DOSSIER",
                         dossier.get("dossier_id", "?"), "retrieval_plan.official_sources"))
    failures = plan.get("failures") or []
    for x in failures:
        if x.get("status") not in ("FAILED", "BLOCKED"):
            f.append(finding("F031", "失败清单包含非失败状态", "DOSSIER",
                             dossier.get("dossier_id", "?"), "retrieval_plan.failures"))
    if plan.get("unresolved_items"):
        gap_targets = {g.get("target_id") for g in dossier.get("gaps", [])}
        for item in plan["unresolved_items"]:
            if isinstance(item, dict) and item.get("target_id") and item["target_id"] not in gap_targets:
                f.append(finding("F031", "未解决检索项未登记缺口：%s" % item["target_id"], "DOSSIER",
                                 dossier.get("dossier_id", "?"), "retrieval_plan.unresolved_items",
                                 severity="WARN"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v26(dossier):
    f, method = [], CHECK_METHOD["V26"]
    cp = dossier.get("cross_platform")
    if not cp:
        return f, "NOT_APPLICABLE", method, {"reason": "no cross-platform execution record"}
    runs = cp.get("runs") or []
    if len(runs) < 2:
        f.append(finding("F032", "跨平台验证至少需要两个真实执行记录", "DOSSIER",
                         dossier.get("dossier_id", "?"), "cross_platform.runs"))
        return f, "FAIL", method, {"runs": len(runs)}
    platforms = {r.get("platform") for r in runs}
    if len(platforms) < 2:
        f.append(finding("F032", "跨平台记录来自同一平台", "DOSSIER", dossier.get("dossier_id", "?"),
                         "cross_platform.runs"))
    facts = ("product_identity", "holdings_count", "holdings_amount", "asset_types", "issuers",
             "relationships", "lookthrough_status", "evidence_refs", "risks", "unresolved")
    diffs = []
    for fact in facts:
        vals = [r.get("facts", {}).get(fact) for r in runs]
        if fact in ("holdings_amount", "holdings_count"):
            nums = [float(v) for v in vals if isinstance(v, (int, float))]
            if nums and (max(nums) - min(nums)) > max(1.0, max(nums) * 0.01):
                diffs.append({"field": fact, "values": vals, "severity": "ERROR"})
        elif any(v is not None for v in vals):
            normalized = [json.dumps(v, ensure_ascii=False, sort_keys=True) if v is not None else None for v in vals]
            if len(set(normalized)) > 1:
                diffs.append({"field": fact, "values": vals, "severity": "ERROR"})
    for d in diffs:
        f.append(finding("F032", "跨平台关键事实不一致：%s" % d["field"], "DOSSIER",
                         dossier.get("dossier_id", "?"), "cross_platform.facts", severity=d["severity"]))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {
        "runs": len(runs), "diffs": diffs,
    }


def _date_lt(a, b):
    da, db = parse_date(a), parse_date(b)
    if not da or not db:
        return False
    return da < db


def check_v27(dossier):
    """V27 时点管理：调查时点、报告期、估值日、资料发布/获取日必须分离。"""
    f, method = [], CHECK_METHOD["V27"]
    product = (dossier.get("products") or [{}])[0]
    as_of = dossier.get("as_of_date")
    investigation = dossier.get("investigation_date")
    report_date = product.get("report_date")
    report_start = product.get("report_period_start")
    data_effective = product.get("data_effective_date") or dossier.get("data_effective_date")

    if investigation and as_of and investigation != as_of:
        f.append(finding("F033", "调查日期 %s 与档案基准日 %s 不一致" % (investigation, as_of),
                         "DOSSIER", dossier.get("dossier_id", "?"), "investigation_date"))
    if data_effective and as_of and _date_lt(as_of, data_effective):
        f.append(finding("F033", "数据生效日晚于调查基准日：%s > %s" % (data_effective, as_of),
                         "DOSSIER", dossier.get("dossier_id", "?"), "data_effective_date"))
    if report_start and report_date and _date_lt(report_date, report_start):
        f.append(finding("F033", "报告期起止日倒置：%s > %s" % (report_start, report_date),
                         "PRODUCT", product.get("product_id", "?"), "report_period_start"))
    publication = product.get("publication_date")
    if publication and report_date and _date_lt(publication, report_date):
        f.append(finding("F033", "资料发布日早于报告期末：%s < %s" % (publication, report_date),
                         "PRODUCT", product.get("product_id", "?"), "publication_date"))

    for ev in dossier.get("evidence", []):
        eid = ev.get("evidence_id", "?")
        pub = ev.get("publication_date") or ev.get("source_publish_date")
        access = ev.get("access_date") or ev.get("source_access_date")
        ev_report = ev.get("report_date")
        if pub and access and _date_lt(access, pub):
            f.append(finding("F033", "资料获取日早于发布日：%s" % eid, "EVIDENCE", eid, "access_date"))
        if as_of and access and _date_lt(as_of, access):
            f.append(finding("F033", "资料获取日晚于调查基准日：%s" % eid, "EVIDENCE", eid, "access_date"))
        if ev_report and pub and _date_lt(pub, ev_report):
            f.append(finding("F033", "证据发布日早于其报告期末：%s" % eid, "EVIDENCE", eid,
                             "publication_date"))

    if is_v12_dossier(dossier):
        for asset in dossier.get("assets", []):
            aid = asset.get("asset_id", "?")
            detail = asset.get("amount_detail") or {}
            valuation = detail.get("valuation_date") or asset.get("asset_valuation_date")
            period = detail.get("reporting_period") or asset.get("report_date")
            if asset_view(asset) in ("HISTORICAL_SNAPSHOT", "PRE_LOOKTHROUGH"):
                continue
            if valuation and report_date and str(valuation) != str(report_date):
                if not asset.get("period_mismatch_acknowledged"):
                    f.append(finding("F033", "资产估值日 %s 与产品报告期末 %s 不一致且未说明" %
                                     (valuation, report_date), "ASSET", aid,
                                     "amount_detail.valuation_date"))
            if period and report_date and str(period) != str(report_date):
                if not asset.get("period_mismatch_acknowledged"):
                    f.append(finding("F033", "资产报告期 %s 与产品报告期 %s 混用" % (period, report_date),
                                     "ASSET", aid, "amount_detail.reporting_period"))
            if not valuation:
                f.append(finding("F033", "资产缺少估值日，金额时点不明", "ASSET", aid,
                                 "amount_detail.valuation_date", severity="WARN"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v28(dossier):
    """V28 资产类别与风险属性分离：类别不得自动升级为风险结论。"""
    f, method = [], CHECK_METHOD["V28"]
    graph = Graph(dossier)
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    category_ids = {c.get("category_id") for c in dossier.get("category_assets", [])}
    for asset in dossier.get("assets", []):
        tags = asset.get("risk_attributes") or asset.get("risk_tags") or []
        if not isinstance(tags, list):
            f.append(finding("F034", "资产风险属性必须是数组", "ASSET", asset.get("asset_id", "?"),
                             "risk_attributes"))
            continue
        for tag in tags:
            if tag not in RISK_ATTRIBUTES:
                f.append(finding("F034", "非法风险属性 %s（资产类别不得直接作为风险标签）" % tag,
                                 "ASSET", asset.get("asset_id", "?"), "risk_attributes"))
        if tags and asset.get("risk_attribute_basis") in (None, "", "ASSET_CLASS_ONLY"):
            f.append(finding("F034", "风险属性缺少独立证据依据，疑似由资产类别推导", "ASSET",
                             asset.get("asset_id", "?"), "risk_attribute_basis"))
    for cat in dossier.get("category_assets", []):
        tags = cat.get("risk_tags") or []
        if not isinstance(tags, list):
            f.append(finding("F034", "类别风险标签必须是数组", "CATEGORY_ASSET", cat.get("category_id", "?"),
                             "risk_tags"))
            continue
        for tag in tags:
            if tag not in RISK_ATTRIBUTES and not str(tag).startswith("R"):
                f.append(finding("F034", "非法类别风险标签 %s" % tag, "CATEGORY_ASSET",
                                 cat.get("category_id", "?"), "risk_tags"))
        if cat.get("risk_confirmed") is True and not cat.get("instrument_ids"):
            f.append(finding("F034", "类别级资产不得直接声明风险已确认", "CATEGORY_ASSET",
                             cat.get("category_id", "?"), "risk_confirmed"))
    for risk in dossier.get("risks", []):
        rid = risk.get("risk_id", "?")
        attrs = risk.get("risk_attributes") or []
        if not isinstance(attrs, list):
            f.append(finding("F034", "风险属性必须是数组", "RISK", rid, "risk_attributes"))
            attrs = []
        for tag in attrs:
            if tag not in RISK_ATTRIBUTES:
                f.append(finding("F034", "风险属性非法：%s" % tag, "RISK", rid, "risk_attributes"))
        if risk.get("attribute_basis") == "ASSET_CLASS_ONLY":
            f.append(finding("F034", "风险属性仅由资产类别推导，不得作为风险结论", "RISK", rid,
                             "attribute_basis"))
        if risk.get("confidence") not in RISK_CONFIDENCES:
            f.append(finding("F034", "未知风险确认状态 %s" % risk.get("confidence"), "RISK", rid, "confidence"))
        if risk.get("confidence") == "EXCLUDED" and not risk.get("exclusion_basis"):
            f.append(finding("F034", "风险排除缺少排除依据", "RISK", rid, "exclusion_basis"))
        if risk.get("confidence") == "CONFIRMED":
            claims = {(evidence_by_id.get(e) or {}).get("claim_type") for e in risk.get("evidence_ids", [])}
            if claims and claims <= {"HOLDING_AMOUNT", "HOLDING_RATIO"}:
                f.append(finding("F034", "仅有持仓金额证据不得支撑 CONFIRMED 风险属性", "RISK", rid,
                                 "evidence_ids"))
            cat_only = [a for a in (risk.get("category_asset_ids") or []) if a in category_ids]
            if cat_only and not (risk.get("exposure_asset_ids") or []):
                f.append(finding("F034", "仅凭类别级资产不得确认风险属性", "RISK", rid, "category_asset_ids"))
        if attrs and risk.get("confidence") in ("UNKNOWN", "SUSPECTED", "PROBABLE"):
            # 未确认属性必须保留不确定性，不得在报告中写成已确认敞口
            if risk.get("exposure_confirmed") is True:
                f.append(finding("F034", "未确认风险属性被标记为已确认敞口", "RISK", rid,
                                 "exposure_confirmed"))
    for asset in dossier.get("assets", []):
        for tag in asset.get("risk_tags") or []:
            if tag.startswith("R") and tag not in RISK_CATEGORIES:
                f.append(finding("F034", "未知风险类别标签 %s" % tag, "ASSET", asset.get("asset_id", "?"),
                                 "risk_tags"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


# ---------------------------------------------------------------- 汇总与报告


SEMANTIC_EXT_CHECK_CODES = {"V44", "V45", "V46"}


def _semantic_ext_enabled(dossier):
    """V44–V46 依赖 B+1 扩展的语义登记（覆盖率分层/系数语义/残差节点）。

    旧档案没有这些登记即为 LEGACY_COMPATIBLE，返回 NOT_APPLICABLE，不得视为通过。
    """
    ext = dossier.get("x_extensions") or {}
    if str(ext.get("extension_version") or "").startswith("B+1"):
        return True
    if ext.get("remediation"):
        return True
    semantics = ext.get("semantics") or {}
    return bool(semantics.get("coverage_layers") or semantics.get("exposure_basis"))


SEMANTIC_CHECK_CODES = {"V29", "V30", "V31", "V32", "V33", "V34", "V35", "V36", "V37", "V38",
                        "V39", "V40", "V41"}


def _semantic_rules_enabled(dossier):
    """V29–V38 仅对「修复版语义模型」档案生效。

    判定依据是 dossier 显式声明修复版本（dossier_revision）或会计边界扩展；
    v1.0/v1.1 历史档案、以及经 MT 迁移脚本升级到 1.2.1 但未声明修复版本的档案，
    返回 NOT_APPLICABLE 并在 verification 中记录 skipped_reason，
    不得视为通过；交付档案必须声明修复版本（见 report-specification.md §8）。
    """
    revision = str(dossier.get("dossier_revision") or "")
    if revision:
        return True
    ext = dossier.get("x_extensions") or {}
    return bool(ext.get("accounting_boundary") or ext.get("partition_crosswalk"))


def check_v29(dossier):
    """V29 会计口径一致性：披露值 / 派生值 / 估算值必须分离，派生闭环不得充当勾稽证据。"""
    f, method = [], CHECK_METHOD["V29"]
    product = (dossier.get("products") or [{}])[0]
    bs = balance_sheet(product)
    ta_d = product.get("total_assets_detail") if isinstance(product.get("total_assets_detail"), dict) else {}
    tl_d = product.get("total_liabilities_detail") if isinstance(product.get("total_liabilities_detail"), dict) else {}

    for field, detail, label in (("total_assets", ta_d, "总资产"), ("total_liabilities", tl_d, "总负债")):
        value = product.get(field)
        if value is None:
            continue
        if not detail:
            f.append(finding("F035", "%s 有数值但缺少 amount_detail，金额来源不可追溯" % label,
                             "PRODUCT", product.get("product_id", "?"), field))
            continue
        if not detail.get("amount_type"):
            f.append(finding("F035", "%s 缺少 amount_type" % label, "PRODUCT",
                             product.get("product_id", "?"), field + ".amount_type"))
        if not detail.get("confidence_status"):
            f.append(finding("F035", "%s 缺少 confidence_status" % label, "PRODUCT",
                             product.get("product_id", "?"), field + ".confidence_status"))

    # 估算值伪装成披露值
    if ta_d.get("confidence_status") == "ESTIMATED_AMOUNT":
        if str(ta_d.get("amount_type", "")).endswith("DISCLOSED_AMOUNT"):
            f.append(finding("F035", "总资产为估算值，却使用披露类 amount_type=%s" % ta_d.get("amount_type"),
                             "PRODUCT", product.get("product_id", "?"), "total_assets_detail.amount_type"))
        if not ta_d.get("calculation_method"):
            f.append(finding("F035", "估算总资产缺少计算方式", "PRODUCT",
                             product.get("product_id", "?"), "total_assets_detail.calculation_method"))
        if ta_d.get("calculation_method") and "DIVIDED_BY" in str(ta_d.get("calculation_method")):
            prec = ta_d.get("precision_records") or {}
            if not prec.get("disclosed_ratio") or prec.get("ratio_decimals") is None:
                f.append(finding("F035", "由披露比例反算但未登记原始比例与小数位，精度不可复核",
                                 "PRODUCT", product.get("product_id", "?"),
                                 "total_assets_detail.precision_records"))
            if prec.get("disclosed_ratio") and not prec.get("total_assets_interval"):
                f.append(finding("F035", "由四舍五入比例反算但未给出总资产可能区间", "PRODUCT",
                                 product.get("product_id", "?"),
                                 "total_assets_detail.precision_records.total_assets_interval"))

    if tl_d.get("confidence_status") == "DERIVED_ESTIMATE" and not tl_d.get("liability_status"):
        f.append(finding("F035", "派生总负债未声明 liability_status", "PRODUCT",
                         product.get("product_id", "?"), "total_liabilities_detail.liability_status"))
    if str(tl_d.get("calculation_method") or "").startswith("TOTAL_ASSETS_MINUS_NET_ASSETS") \
            and tl_d.get("confidence_status") not in ("DERIVED_ESTIMATE", "ESTIMATED_AMOUNT"):
        f.append(finding("F035", "总负债由总资产减净资产倒算，却被标注为 %s（派生值伪装披露值）"
                         % tl_d.get("confidence_status"), "PRODUCT",
                         product.get("product_id", "?"), "total_liabilities_detail.confidence_status"))

    identity = bs["identity"]
    if identity.get("derivation_loop") and identity.get("evidential_value") != "NONE_CIRCULAR":
        f.append(finding("F035", "总负债由总资产倒算，恒等式为构造性闭合，却被当作勾稽证据",
                         "PRODUCT", product.get("product_id", "?"), "balance_sheet.identity"))
    if bs.get("total_assets_status") in ("ESTIMATED_AMOUNT", "DERIVED_ESTIMATE") \
            and bs.get("leverage_status") == "DISCLOSED":
        f.append(finding("F035", "总资产为估算值，杠杆状态却标为 DISCLOSED", "PRODUCT",
                         product.get("product_id", "?"), "leverage_status"))

    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    values = {"claimed_value": {"total_assets": bs.get("total_assets"),
                                "total_liabilities": bs.get("total_liabilities"),
                                "net_assets": bs.get("net_assets")},
              "recomputed_value": {"identity_status": identity.get("status"),
                                   "derivation_loop": identity.get("derivation_loop")}}
    return f, result, method, values


def check_v30(dossier):
    """V30 资产/负债/净资产语义区分：净资产是权益，不能充当资产分母或资产总额。"""
    f, method = [], CHECK_METHOD["V30"]
    product = (dossier.get("products") or [{}])[0]
    bs = balance_sheet(product)
    coverage = dossier.get("coverage") or {}
    net = bs.get("net_assets")
    total = bs.get("total_assets")

    if coverage.get("denominator_basis") == "PRODUCT_NET_ASSETS" and \
            (_num(coverage.get("undisclosed_amount")) or 0) > 0:
        f.append(finding("F036", "以净资产为分母的残差被标记为未披露资产：净资产是权益金额，"
                                 "不能与资产项相减后命名为未披露资产", "COVERAGE", "coverage",
                         "denominator_basis"))
    if total is not None and net is not None and total < net:
        f.append(finding("F036", "总资产小于净资产，会计口径倒置", "PRODUCT",
                         product.get("product_id", "?"), "total_assets"))
    for asset in dossier.get("assets", []):
        amount = _num(asset.get("amount_normalized_cny")) or _num(asset.get("amount"))
        if amount is None:
            continue
        for label, ref in (("净资产", net), ("总资产", total)):
            if ref and abs(amount - ref) < 0.01:
                f.append(finding("F036", "资产 %s 金额等于产品%s，疑似把会计总量当作单项资产"
                                 % (asset.get("asset_id", "?"), label), "ASSET",
                                 asset.get("asset_id", "?"), "amount"))
    for risk in dossier.get("risks", []):
        if str(risk.get("exposure_basis", "")).upper() in ("NET_ASSET_VALUE", "NAV", "NET_ASSETS"):
            f.append(finding("F036", "风险敞口以净资产为基数直接量化", "RISK",
                             risk.get("risk_id", "?"), "exposure_basis"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {"claimed_value": coverage.get("denominator_basis"),
                               "recomputed_value": bs.get("accounting_asset_base_basis")}


def check_v31(dossier):
    """V31 金额来源与精度属性：amount_type / confidence_status / 精度记录必须自洽。"""
    f, method = [], CHECK_METHOD["V31"]
    for asset in dossier.get("assets", []):
        aid = asset.get("asset_id", "?")
        detail = asset.get("amount_detail") if isinstance(asset.get("amount_detail"), dict) else {}
        status = detail.get("confidence_status")
        if status and status not in AMOUNT_STATUSES:
            f.append(finding("F037", "非法金额状态 %s" % status, "ASSET", aid,
                             "amount_detail.confidence_status"))
        atype = detail.get("amount_type") or asset.get("amount_type")
        if atype and atype not in AMOUNT_TYPES:
            f.append(finding("F037", "非法金额类型 %s" % atype, "ASSET", aid,
                             "amount_detail.amount_type"))
        if status == "ESTIMATED_AMOUNT" and not detail.get("calculation_method"):
            f.append(finding("F037", "估算金额缺少计算方式", "ASSET", aid,
                             "amount_detail.calculation_method"))
        if atype in ("BOND_PAR_VALUE", "TRUST_LOAN_PRINCIPAL", "DEBT_BALANCE") and \
                detail.get("valuation_basis") not in ("PRINCIPAL",):
            f.append(finding("F037", "面额/本金类金额的 valuation_basis 必须为 PRINCIPAL，实际 %s"
                             % detail.get("valuation_basis"), "ASSET", aid,
                             "amount_detail.valuation_basis"))
        ext = asset.get("x_extensions") or {}
        if ext.get("partition_eligible") is False:
            if not ext.get("partition_exclusion_basis"):
                f.append(finding("F037", "声明不参与分区合计但未给出排除依据", "ASSET", aid,
                                 "x_extensions.partition_exclusion_basis"))
            if ext.get("market_value_status") not in ("UNQUANTIFIED", "DISCLOSED", "ESTIMATED"):
                f.append(finding("F037", "面额口径资产未声明市值状态（UNQUANTIFIED/DISCLOSED/ESTIMATED）",
                                 "ASSET", aid, "x_extensions.market_value_status"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v32(dossier):
    """V32 关联交易披露 vs 实际持仓：holding_status 必填，参考证券不得计入持仓或敞口。"""
    f, method = [], CHECK_METHOD["V32"]
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    risk_asset_ids = set()
    for risk in dossier.get("risks", []):
        risk_asset_ids.update(risk.get("exposure_asset_ids") or [])
    holding_kw = ("报告期末投资", "报告期末持有", "持仓", "资产规模", "面额")
    for asset in dossier.get("assets", []):
        aid = asset.get("asset_id", "?")
        status = asset.get("holding_status")
        if not status:
            f.append(finding("F038", "资产缺少 holding_status，无法区分参考披露与实际持仓", "ASSET",
                             aid, "holding_status"))
            continue
        if status not in HOLDING_STATUSES:
            f.append(finding("F038", "非法持仓状态 %s" % status, "ASSET", aid, "holding_status"))
            continue
        evs = [evidence_by_id.get(e) or {} for e in asset.get("evidence_ids", [])]
        texts = " ".join((e.get("original_text") or "") for e in evs)
        if status == "CONFIRMED_HOLDING":
            if not any(k in texts for k in holding_kw):
                f.append(finding("F038", "标记为 CONFIRMED_HOLDING 但证据原文无持仓类表述", "ASSET",
                                 aid, "evidence_ids"))
            if not any((e.get("claim_type") or "") in
                       ("HOLDING_AMOUNT", "HOLDING_RATIO", "LOOK_THROUGH_RELATION") for e in evs):
                f.append(finding("F038", "CONFIRMED_HOLDING 缺少持仓金额/比例类证据", "ASSET", aid,
                                 "evidence_ids"))
        detail = asset.get("amount_detail") or {}
        if detail.get("amount_type") == "BOND_PAR_VALUE" and status == "CONFIRMED_HOLDING":
            ext = asset.get("x_extensions") or {}
            if ext.get("market_value_status") is None:
                f.append(finding("F038", "面额口径确认持仓未声明市值状态，易被误当持仓市值", "ASSET",
                                 aid, "x_extensions.market_value_status"))
        if status in ("DISCLOSED_REFERENCE_ONLY", "FORMER_HOLDING") and \
                (asset.get("x_extensions") or {}).get("partition_eligible") is not False:
            f.append(finding("F038", "参考/历史持仓进入了金额分区合计", "ASSET", aid,
                             "x_extensions.partition_eligible"))
        if status != "CONFIRMED_HOLDING" and aid in risk_asset_ids:
            f.append(finding("F038", "未确认持仓的证券被计入风险敞口", "ASSET", aid, "holding_status"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v33(dossier):
    """V33 载体权益比例与穿透折算：无份额证据不得按 100% 折算。"""
    f, method = [], CHECK_METHOD["V33"]
    graph = Graph(dossier)
    for asset in dossier.get("assets", []):
        if asset.get("node_type") not in CARRIER_TYPES or asset.get("node_type") == "PRODUCT":
            continue
        aid = asset.get("asset_id", "?")
        share = asset.get("parent_ownership_share")
        share_status = asset.get("share_status")
        if share is None and share_status == "VERIFIED_SHARE":
            f.append(finding("F039", "声明份额已核验但缺少持股比例", "ASSET", aid,
                             "parent_ownership_share"))
        if share is None:
            kids = [k for k in graph.children.get(aid, []) if graph.nodes.get(k, {}).get("kind") == "asset"]
            presumption_ok = share_status in ("SOLE_INVESTOR_PRESUMPTION",
                                              "SINGLE_ASSET_CONDUIT_PRESUMPTION") and \
                bool((asset.get("x_extensions") or {}).get("presumption_basis"))
            for kid in kids:
                kam = _num(graph.nodes[kid]["obj"].get("amount"))
                if kam and not presumption_ok:
                    f.append(finding("F039", "载体份额未取得却给底层资产填列金额（等同 100% 推定）",
                                     "ASSET", kid, "amount"))
            if share_status not in ("SHARE_UNAVAILABLE", "SHARE_CONFLICTED", None,
                                    "SOLE_INVESTOR_PRESUMPTION",
                                    "SINGLE_ASSET_CONDUIT_PRESUMPTION"):
                f.append(finding("F039", "份额不可得但 share_status=%s，与事实不符" % share_status,
                                 "ASSET", aid, "share_status"))
        if share_status in ("SOLE_INVESTOR_PRESUMPTION", "SINGLE_ASSET_CONDUIT_PRESUMPTION"):
            if not (asset.get("x_extensions") or {}).get("presumption_basis"):
                f.append(finding("F039", "使用份额推定但未登记推定依据", "ASSET", aid,
                                 "x_extensions.presumption_basis"))
    for risk in dossier.get("risks", []):
        basis = str((risk.get("amount_detail") or {}).get("exposure_basis")
                    or risk.get("exposure_basis") or "")
        if basis in ("CARRIER_HOLDING_FULL_PASSTHROUGH", "FULL_PASSTHROUGH", "100%_PASSTHROUGH"):
            f.append(finding("F039", "风险敞口按载体持有额 100% 穿透，且未取得份额证据", "RISK",
                             risk.get("risk_id", "?"), "exposure_basis"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v34(dossier):
    """V34 关系边完整性：债务人/发行人节点必须有证据支持的入边，OWED_BY 需债务证据。"""
    f, method = [], CHECK_METHOD["V34"]
    graph = Graph(dossier)
    evidence_by_id = {e.get("evidence_id"): e for e in dossier.get("evidence", [])}
    inbound = {}
    seen = {}
    for rel in dossier.get("relationships", []):
        key = (rel.get("relation_type"), rel.get("from_node"), rel.get("to_node"))
        if key in seen:
            f.append(finding("F040", "重复关系边 %s %s→%s" % key, "RELATIONSHIP",
                             rel.get("relationship_id", "?"), "relationships"))
        seen[key] = True
        inbound.setdefault(rel.get("to_node"), []).append(rel)
        if not rel.get("evidence_ids"):
            f.append(finding("F040", "关系边缺少证据：%s %s→%s" % key, "RELATIONSHIP",
                             rel.get("relationship_id", "?"), "evidence_ids"))
        if rel.get("relation_type") == "OWED_BY":
            target = graph.nodes.get(rel.get("to_node"))
            if not target or target["kind"] != "entity" or \
                    target["obj"].get("entity_type") != "DEBTOR":
                f.append(finding("F040", "OWED_BY 的目标必须是 DEBTOR 主体：%s" % rel.get("to_node"),
                                 "RELATIONSHIP", rel.get("relationship_id", "?"), "to_node"))
            claims = {(evidence_by_id.get(e) or {}).get("claim_type") for e in rel.get("evidence_ids", [])}
            if not claims & {"LOOK_THROUGH_RELATION", "HOLDING_AMOUNT", "ISSUER_IDENTITY", "OTHER"}:
                f.append(finding("F040", "OWED_BY 缺少债务关系类证据", "RELATIONSHIP",
                                 rel.get("relationship_id", "?"), "evidence_ids"))
    for ent in dossier.get("entities", []):
        if ent.get("entity_type") not in ("DEBTOR", "ISSUER"):
            continue
        if not inbound.get(ent.get("entity_id")):
            f.append(finding("F040", "主体 %s（%s）无任何入边，穿透路径不成立：LOOKTHROUGH_RELATION_INCOMPLETE"
                             % (ent.get("entity_id"), ent.get("name")), "ENTITY",
                             ent.get("entity_id", "?"), "relationships"))
    root_id = dossier.get("subject_product_id") or \
        ((dossier.get("products") or [{}])[0].get("product_id"))
    for cycle in graph.cycle_paths(root_id):
        f.append(finding("F040", "关系图存在循环：%s" % "→".join(cycle), "DOSSIER",
                         dossier.get("dossier_id", "?"), "relationships"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v35(dossier):
    """V35 证据指针语义：指针必须指向实际引用该证据的资产，页码/原文齐备。"""
    f, method = [], CHECK_METHOD["V35"]
    asset_by_id = {a.get("asset_id"): a for a in dossier.get("assets", [])}
    entity_ids = {e.get("entity_id") for e in dossier.get("entities", [])}
    product_by_id = {p.get("product_id"): p for p in dossier.get("products", [])}
    for ev in dossier.get("evidence", []):
        eid = ev.get("evidence_id", "?")
        targets = []
        if ev.get("related_asset_id"):
            targets.append(ev["related_asset_id"])
        for key in ("related_asset_ids", "related_entity_ids"):
            for item in ev.get(key) or []:
                targets.append(item)
        if not targets:
            continue
        for target in targets:
            if target in asset_by_id:
                if eid not in (asset_by_id[target].get("evidence_ids") or []):
                    f.append(finding("F041", "证据 %s 指向 %s，但该资产未引用此证据（指针错指）"
                                     % (eid, target), "EVIDENCE", eid, "related_asset_id"))
            elif target in entity_ids:
                ent = next(e for e in dossier["entities"] if e.get("entity_id") == target)
                if eid not in (ent.get("evidence_ids") or []):
                    f.append(finding("F041", "证据 %s 指向主体 %s，但该主体未引用此证据" % (eid, target),
                                     "EVIDENCE", eid, "related_entity_ids"))
            elif target in product_by_id:
                pids = product_by_id[target].get("evidence_ids")
                if pids is not None and eid not in pids:
                    f.append(finding("F041", "证据 %s 指向产品 %s，但产品未引用此证据" % (eid, target),
                                     "EVIDENCE", eid, "related_asset_id"))
            else:
                f.append(finding("F041", "证据 %s 指向不存在的节点 %s" % (eid, target), "EVIDENCE",
                                 eid, "related_asset_id"))
        if not (ev.get("original_text") or "").strip():
            f.append(finding("F041", "证据缺少原文摘录", "EVIDENCE", eid, "original_text"))
        if ev.get("claim_type") in ("HOLDING_AMOUNT", "HOLDING_RATIO") and not ev.get("page_number"):
            f.append(finding("F041", "持仓类证据缺少页码", "EVIDENCE", eid, "page_number"))
        archive = ev.get("archive") or {}
        if archive.get("sha256") and len(str(archive.get("sha256"))) != 64:
            f.append(finding("F041", "证据归档哈希格式非法", "EVIDENCE", eid, "archive.sha256"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def _report_snapshot(dossier):
    product = (dossier.get("products") or [{}])[0]
    bs = balance_sheet(product)
    coverage = compute_coverage(dossier, Graph(dossier))
    return {
        "net_assets": bs.get("net_assets"),
        "share_units": product.get("share_units"),
        "unit_nav": product.get("unit_nav"),
        "total_assets": bs.get("total_assets"),
        "total_liabilities": bs.get("total_liabilities"),
        "total_assets_status": bs.get("total_assets_status"),
        "total_liabilities_status": bs.get("total_liabilities_status"),
        "identity_status": bs["identity"].get("status"),
        "identity_evidential_value": bs["identity"].get("evidential_value"),
        "asset_count": len(dossier.get("assets", [])),
        "penetrated_amount": coverage.get("penetrated_amount"),
        "identified_unresolved_amount": coverage.get("identified_unresolved_amount"),
        "undisclosed_amount": coverage.get("undisclosed_amount"),
        "denominator_basis": coverage.get("denominator_basis"),
        "denominator_status": coverage.get("denominator_status"),
        "penetrated_ratio": coverage.get("penetrated_ratio"),
        "identified_unresolved_ratio": coverage.get("identified_unresolved_ratio"),
        "undisclosed_ratio": coverage.get("undisclosed_ratio"),
        "relationship_count": len(dossier.get("relationships", [])),
        "risk_count": len(dossier.get("risks", [])),
        "gap_count": len(dossier.get("gaps", [])),
    }


def check_v36(dossier, root=None):
    """V36 报告与 dossier 一致性：报告快照必须与 dossier 复算结果逐项相等。"""
    f, method = [], CHECK_METHOD["V36"]
    rel = (dossier.get("x_extensions") or {}).get("report_md_path") or "04_调查报告/report.md"
    path = os.path.join(root, rel) if root else None
    if not path or not os.path.exists(path):
        f.append(finding("F042", "找不到报告文件 %s，无法执行一致性核对" % rel, "DOSSIER",
                         dossier.get("dossier_id", "?"), rel, severity="WARN"))
        return f, "NOT_VERIFIABLE", method, {}
    text = open(path, "r", encoding="utf-8").read()
    match = re.search(r"<!--\s*DOSSIER-SNAPSHOT:\s*(\{.*?\})\s*-->", text, re.S)
    if not match:
        f.append(finding("F042", "报告未嵌入 DOSSIER-SNAPSHOT，无法证明报告由 dossier 生成",
                         "DOSSIER", dossier.get("dossier_id", "?"), rel))
        return f, "FAIL", method, {}
    try:
        embedded = json.loads(match.group(1))
    except Exception as exc:  # pragma: no cover
        f.append(finding("F042", "报告快照无法解析：%s" % exc, "DOSSIER",
                         dossier.get("dossier_id", "?"), rel))
        return f, "FAIL", method, {}
    current = _report_snapshot(dossier)
    for key, value in current.items():
        if key not in embedded:
            f.append(finding("F042", "报告快照缺少字段 %s" % key, "DOSSIER",
                             dossier.get("dossier_id", "?"), rel))
            continue
        old = embedded[key]
        if isinstance(value, float) or isinstance(old, float):
            if value is None or old is None:
                same = value == old
            else:
                same = abs(float(value) - float(old)) < 0.01
        else:
            same = value == old
        if not same:
            f.append(finding("F042", "报告与 dossier 不一致：%s 报告=%s dossier=%s"
                             % (key, old, value), "DOSSIER", dossier.get("dossier_id", "?"), rel))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {"claimed_value": embedded, "recomputed_value": current}


def check_v37(dossier):
    """V37 风险敞口与资产分区语义：分区金额不得直接充当风险敞口。"""
    f, method = [], CHECK_METHOD["V37"]
    graph = Graph(dossier)
    coverage = compute_coverage(dossier, graph)
    product = (dossier.get("products") or [{}])[0]
    net = _num(product.get("net_assets"))
    asset_by_id = {a.get("asset_id"): a for a in dossier.get("assets", [])}
    partition_amounts = {coverage.get(k) for k in
                         ("penetrated_amount", "identified_unresolved_amount",
                          "undisclosed_amount", "unpenetrable_amount")}
    for risk in dossier.get("risks", []):
        rid = risk.get("risk_id", "?")
        amount = _num(risk.get("exposure_amount"))
        detail = risk.get("amount_detail") or {}
        status = detail.get("confidence_status")
        if status == "UNQUANTIFIED_AMOUNT" and amount not in (None, 0):
            f.append(finding("F043", "风险金额标为不可量化却填了数值", "RISK", rid, "exposure_amount"))
        if amount not in (None, 0) and amount in partition_amounts and \
                not (risk.get("x_extensions") or {}).get("partition_reuse_declared"):
            f.append(finding("F043", "风险敞口金额与资产分区金额完全相同且未声明复用关系，"
                                     "疑把分区金额直接当风险敞口", "RISK", rid, "exposure_amount"))
        ids = risk.get("exposure_asset_ids") or []
        if ids and amount not in (None, 0):
            upper = 0.0
            for aid in ids:
                paths = [p for p in graph.enumerate_paths(product.get("product_id"))[0] if p[-1] == aid]
                best = 0.0
                for p in paths:
                    exposure, _ = graph.path_exposure(p)
                    best = max(best, exposure or 0.0)
                if not paths:
                    best = _num((asset_by_id.get(aid) or {}).get("amount")) or 0.0
                upper += best
            if upper > 0 and amount > upper * 1.005:
                f.append(finding("F043", "风险敞口 %.2f 超过关联资产经济权益上界 %.2f" % (amount, upper),
                                 "RISK", rid, "exposure_amount"))
        if net and amount not in (None, 0):
            if abs(amount - net) < 0.01:
                f.append(finding("F043", "风险敞口等于产品净资产，疑口径混用", "RISK", rid,
                                 "exposure_amount"))
        if str(detail.get("amount_type") or "") == "PRODUCT_NET_ASSETS":
            f.append(finding("F043", "风险敞口使用净资产作为金额类型", "RISK", rid,
                             "amount_detail.amount_type"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v38(dossier):
    """V38 载体与底层资产重复计量：同一经济风险不得在多层级同时求和。"""
    f, method = [], CHECK_METHOD["V38"]
    graph = Graph(dossier)
    for risk in dossier.get("risks", []):
        ids = risk.get("exposure_asset_ids") or []
        for aid in ids:
            obj = (graph.nodes.get(aid) or {}).get("obj") or {}
            if obj.get("node_type") in CARRIER_TYPES - {"PRODUCT"}:
                kids = [k for k in graph.children.get(aid, []) if k in ids]
                if kids:
                    f.append(finding("F044", "同一风险同时计入载体 %s 与其底层 %s，构成重复计量"
                                     % (aid, ",".join(kids)), "RISK", risk.get("risk_id", "?"),
                                     "exposure_asset_ids"))
    groups = {}
    for risk in dossier.get("risks", []):
        group = (risk.get("x_extensions") or {}).get("additive_group")
        if not group:
            continue
        groups.setdefault(group, []).append(risk)
    for group, items in groups.items():
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                a = set(items[i].get("exposure_asset_ids") or [])
                b = set(items[j].get("exposure_asset_ids") or [])
                if a & b:
                    f.append(finding("F044", "同组可加风险 %s/%s 共享资产 %s"
                                     % (items[i].get("risk_id"), items[j].get("risk_id"),
                                        ",".join(sorted(a & b))), "RISK",
                                     items[i].get("risk_id", "?"), "additive_group"))
    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v39(dossier):
    """V39 证据—主体映射：一条证据不得指向互相矛盾的主体；多主体文件必须有 span。

    Python 只检查「AI 已写下的映射是否自相矛盾、是否缺少定位」，不推断谁是谁的主体。
    """
    f, method = [], CHECK_METHOD["V39"]
    evidence = dossier.get("evidence", [])
    ids = [e.get("evidence_id") for e in evidence]
    dup = {i for i in ids if ids.count(i) > 1}
    for i in sorted(dup):
        f.append(finding("F045", "evidence_id 重复：%s" % i, "EVIDENCE", i, "evidence_id"))

    known = {x.get("entity_id") for x in dossier.get("entities", [])}
    known |= {a.get("asset_id") for a in dossier.get("assets", [])}

    for e in evidence:
        eid = e.get("evidence_id", "?")
        ents = e.get("related_entity_ids") or []
        assets = e.get("related_asset_ids") or []
        spans = e.get("entity_spans") or {}
        # 单目标字段必须属于多目标集合
        single_e = e.get("related_entity_id")
        if single_e and ents and single_e not in ents:
            f.append(finding("F045", "%s 的 related_entity_id=%s 不在 related_entity_ids 中"
                             % (eid, single_e), "EVIDENCE", eid, "related_entity_id"))
        single_a = e.get("related_asset_id")
        if single_a and assets and single_a not in assets and single_a not in ents:
            f.append(finding("F045", "%s 的 related_asset_id=%s 不在多目标集合中"
                             % (eid, single_a), "EVIDENCE", eid, "related_asset_id"))
        # 多主体/多资产文件必须给出定位（1 主体 + 1 资产为 1:1，不强制 span）
        multi_e = [x for x in ents if x in known]
        multi_a = [x for x in assets if x in known]
        missing = []
        if len(multi_e) > 1:
            missing += [x for x in multi_e if x not in spans]
        if len(multi_a) > 1:
            missing += [x for x in multi_a if x not in spans]
        if missing:
            f.append(finding("F045", "%s 支持多主体文件但缺少 span：%s"
                             % (eid, ",".join(missing)),
                             "EVIDENCE", eid, "entity_spans"))
        # 指向不存在的主体
        for x in ents:
            if known and x not in known:
                f.append(finding("F045", "%s 指向未知实体 %s" % (eid, x),
                                 "EVIDENCE", eid, "related_entity_ids"))

    # 发布主体不得批量同构：来源站点多于 1 个却只有一个 publisher
    hosts, publishers = set(), set()
    for e in evidence:
        url = e.get("source_url") or ""
        if "//" in url:
            hosts.add(url.split("//", 1)[1].split("/", 1)[0])
        if e.get("publisher"):
            publishers.add(e["publisher"])
    if len(hosts) > 1 and len(publishers) == 1:
        f.append(finding("F045", "来源站点 %d 个但 publisher 只有 1 个（%s），疑似批量填写"
                         % (len(hosts), list(publishers)[0]), "DOSSIER",
                         dossier.get("dossier_id", "?"), "evidence.publisher"))

    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v40(dossier):
    """V40 残差口径：面额不得与市值残差互抵，残差必须声明其不可精确拆分属性。"""
    f, method = [], CHECK_METHOD["V40"]
    cov = dossier.get("coverage") or {}
    excluded = cov.get("partition_excluded_amount") or 0
    residual = cov.get("residual_undisclosed")
    undisclosed = cov.get("undisclosed_amount")
    comp = cov.get("undisclosed_composition") or {}

    if excluded and residual is not None:
        if not cov.get("residual_semantics"):
            f.append(finding("F046", "存在分区外面额 %s 与残差 %s，但未声明 residual_semantics"
                             % (excluded, residual), "COVERAGE", "coverage", "residual_semantics"))
        if cov.get("residual_amount_status") != "AMOUNT_NOT_PRECISELY_IDENTIFIABLE":
            f.append(finding("F046", "残差未标记 AMOUNT_NOT_PRECISELY_IDENTIFIABLE",
                             "COVERAGE", "coverage", "residual_amount_status"))
        if comp:
            total = (comp.get("category_disclosed_amount") or 0) + (comp.get("unallocated_bond_residual") or 0)
            if undisclosed is not None and abs(total - undisclosed) > 1.0:
                f.append(finding("F046", "未披露构成 %s 与 undisclosed_amount %s 不一致"
                                 % (round(total, 2), undisclosed), "COVERAGE", "coverage",
                                 "undisclosed_composition"))
        # 面额抵减痕迹：残差恰好等于（某个更大数 − 面额合计）
        for g in dossier.get("gaps", []):
            sup = g.get("superseded_value")
            if sup and excluded and abs((residual + excluded) - (sup + excluded)) < 1.0 and sup < residual:
                pass  # superseded 值已废弃，允许保留审计痕迹
        if (dossier.get("x_extensions") or {}).get("residual_netting_applied"):
            f.append(finding("F046", "残差计算使用面额与市值互抵", "DOSSIER",
                             dossier.get("dossier_id", "?"), "residual_netting_applied"))

    # 面额口径资产不得进入分区
    for a in dossier.get("assets", []):
        det = a.get("amount_detail") or {}
        if det.get("amount_type") == "BOND_PAR_VALUE":
            if (a.get("x_extensions") or {}).get("partition_eligible") is not False:
                f.append(finding("F046", "面额口径资产 %s 仍标记可计入分区" % a.get("asset_id"),
                                 "ASSET", a.get("asset_id", "?"), "partition_eligible"))
            if (a.get("x_extensions") or {}).get("market_value_status") != "UNQUANTIFIED":
                f.append(finding("F046", "面额口径资产 %s 市值状态应为 UNQUANTIFIED"
                                 % a.get("asset_id"), "ASSET", a.get("asset_id", "?"),
                                 "market_value_status"))

    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v41(dossier):
    """V41 区间传播：上游估算/派生时，下游负债与以总资产为基础的比例必须携带区间。"""
    f, method = [], CHECK_METHOD["V41"]
    for prod in dossier.get("products", []):
        ta_det = prod.get("total_assets_detail") or {}
        ta_status = ta_det.get("confidence_status")
        tl_det = prod.get("total_liabilities_detail") or {}
        ta = prod.get("total_assets")
        nav = prod.get("net_assets")

        estimated = ta_status in ("ESTIMATED_AMOUNT", "DERIVED_ESTIMATE")
        if estimated:
            if not ta_det.get("amount_interval"):
                f.append(finding("F047", "总资产为估算值但缺少 amount_interval",
                                 "PRODUCT", prod.get("product_id", "?"), "total_assets_detail"))
            elif ta_det.get("interval_endpoints") not in (
                    "CLOSED", "LEFT_OPEN_RIGHT_CLOSED", "LEFT_CLOSED_RIGHT_OPEN", "OPEN"):
                f.append(finding("F047", "总资产区间未标端点开闭属性", "PRODUCT",
                                 prod.get("product_id", "?"), "interval_endpoints"))

        tl = prod.get("total_liabilities")
        if tl is not None and estimated and nav:
            if not tl_det.get("amount_interval"):
                f.append(finding("F047", "总负债由估算总资产派生但缺少区间", "PRODUCT",
                                 prod.get("product_id", "?"), "total_liabilities_detail"))
            else:
                lo, hi = tl_det["amount_interval"]
                if not (lo <= tl <= hi):
                    f.append(finding("F047", "总负债点估计 %.2f 落在自身区间 [%.2f,%.2f] 之外"
                                     % (tl, lo, hi), "PRODUCT", prod.get("product_id", "?"),
                                     "total_liabilities"))
                if abs((round(lo + nav, 2)) - (ta_det.get("amount_interval") or [None, None])[0]) > 0.01 and \
                        ta_det.get("amount_interval"):
                    f.append(finding("F047", "负债区间下限未与总资产区间下限对齐", "PRODUCT",
                                     prod.get("product_id", "?"), "amount_interval"))
            if ta and tl > ta:
                f.append(finding("F047", "总负债大于总资产", "PRODUCT",
                                 prod.get("product_id", "?"), "total_liabilities"))
            ratios = tl_det.get("derived_ratios") or {}
            if not ratios.get("leverage_total_assets_over_net_assets"):
                f.append(finding("F047", "以总资产/净资产为基础的杠杆未给出区间", "PRODUCT",
                                 prod.get("product_id", "?"), "derived_ratios"))

        lev_det = prod.get("leverage_detail") or {}
        if lev_det.get("range") and prod.get("leverage") is not None and ta and nav:
            lo, hi = lev_det["range"]
            val = ta / nav
            if not (lo - 1e-6 <= val <= hi + 1e-6):
                f.append(finding("F047", "杠杆点估计 %.6f 不在区间 [%.6f,%.6f] 内"
                                 % (val, lo, hi), "PRODUCT", prod.get("product_id", "?"),
                                 "leverage_detail"))
            if lev_det.get("status") not in ("ESTIMATED", "DERIVED_ESTIMATE"):
                f.append(finding("F047", "杠杆为派生值但状态为 %s" % lev_det.get("status"),
                                 "PRODUCT", prod.get("product_id", "?"), "leverage_detail"))

    result = "FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")
    return f, result, method, {}


def check_v42(dossier, root=None):
    """V42 原始披露事实锚定：重读归档原文，不信任 dossier 内部自洽。"""
    f, method = [], CHECK_METHOD["V42"]
    try:
        import flt_fact_anchor as anchor
    except Exception as exc:  # pragma: no cover
        return [finding("F048_MODULE_UNAVAILABLE", "事实锚定模块不可用：%r" % (exc,),
                        "DOSSIER", dossier.get("dossier_id", "?"), "scripts/flt_fact_anchor.py")], \
            "FAIL", method, {}
    findings, stats, result, _index = anchor.reconcile(dossier, root)
    for item in findings:
        item.setdefault("check", "V42")
    return findings, result, method, {"fact_anchor": stats}


def check_v43(dossier):
    """V43 事实比对登记一致性。"""
    f, method = [], CHECK_METHOD["V43"]
    try:
        import flt_fact_anchor as anchor
    except Exception as exc:  # pragma: no cover
        return [finding("F049_MODULE_UNAVAILABLE", "事实锚定模块不可用：%r" % (exc,),
                        "DOSSIER", dossier.get("dossier_id", "?"), "scripts/flt_fact_anchor.py")], \
            "FAIL", method, {}
    findings, result = anchor.reconcile_register(dossier)
    # 历史档案（无 B+1 扩展声明）不强制登记，降为 WARN；新档案为 ERROR
    ext = dossier.get("x_extensions") or {}
    legacy = not (ext.get("extension_version") or "").startswith("B+1")
    if legacy:
        for item in findings:
            item["severity"] = "WARN"
        result = "PARTIAL" if findings else "NOT_APPLICABLE"
    for item in findings:
        item.setdefault("check", "V43")
    return findings, result, method, {}



COVERAGE_LAYERS = ("L1_PRODUCT_ASSETS", "L2_UNDERLYING_DISCLOSURE",
                   "L3_ISSUER_IDENTIFICATION", "L4_ECONOMIC_EXPOSURE")
LAYER_RATIO_STATUS = ("COMPUTED", "PARTIAL_COMPUTED", "QUALITATIVE_ONLY", "NOT_QUANTIFIABLE")
EXPOSURE_FACTOR_TYPES = ("ACTUAL_OWNERSHIP_SHARE", "NAV_BASIS_ESTIMATE",
                         "TOTAL_ASSET_ALLOCATION", "MODEL_ESTIMATE")
RESIDUAL_NODE_TYPES = ("RESIDUAL_AGGREGATE", "UNKNOWN_ISSUER_AGGREGATE")


def _coverage_layers(dossier):
    ext = dossier.get("x_extensions") or {}
    semantics = ext.get("semantics") or {}
    return semantics.get("coverage_layers") or []


def check_v44(dossier):
    """V44 覆盖率分层：四层各自给分子/分母/口径/日期/来源/重叠声明，不得跨层混算。"""
    f, method = [], CHECK_METHOD["V44"]
    layers = _coverage_layers(dossier)
    if not layers:
        f.append(finding("F050_LAYERS_ABSENT",
                         "未登记覆盖率分层（x_extensions.semantics.coverage_layers）；"
                         "单层产品资产覆盖率不得代替底层资产与发行人识别覆盖率",
                         "COVERAGE", "coverage_layers", "x_extensions.semantics.coverage_layers"))
        return f, "FAIL", method, {}
    by_id = {str(item.get("layer_id")): item for item in layers}
    for layer_id in COVERAGE_LAYERS:
        if layer_id not in by_id:
            f.append(finding("F050_LAYER_MISSING", "缺少覆盖率层级 %s" % layer_id,
                             "COVERAGE", layer_id, "coverage_layers"))
    required = ("layer_id", "statistics_level", "numerator_definition",
                "denominator_definition", "denominator_basis", "amount_basis",
                "as_of_date", "ratio_status", "overlap_declared")
    for item in layers:
        lid = str(item.get("layer_id"))
        for field in required:
            if item.get(field) in (None, ""):
                f.append(finding("F050_LAYER_FIELD", "层级 %s 缺少 %s" % (lid, field),
                                 "COVERAGE", lid, field))
        status = item.get("ratio_status")
        if status not in LAYER_RATIO_STATUS:
            f.append(finding("F050_RATIO_STATUS", "层级 %s 的 ratio_status 非法：%s" % (lid, status),
                             "COVERAGE", lid, "ratio_status"))
            continue
        num, den, ratio = item.get("numerator"), item.get("denominator"), item.get("ratio")
        if status in ("COMPUTED", "PARTIAL_COMPUTED"):
            if not isinstance(num, (int, float)) or not isinstance(den, (int, float)) or not den:
                f.append(finding("F050_RATIO_INPUT", "层级 %s 声明可计算但分子/分母缺失" % lid,
                                 "COVERAGE", lid, "numerator/denominator"))
                continue
            recomputed = float(num) / float(den)
            if not isinstance(ratio, (int, float)):
                f.append(finding("F050_RATIO_MISSING", "层级 %s 声明可计算但未给出 ratio" % lid,
                                 "COVERAGE", lid, "ratio"))
            elif abs(float(ratio) - recomputed) > 1e-4:
                f.append(finding("F050_RATIO_RECOMPUTE",
                                 "层级 %s 比例 %.6f 与复算 %.6f 不符" % (lid, float(ratio), recomputed),
                                 "COVERAGE", lid, "ratio",
                                 claimed=float(ratio), recomputed=recomputed))
            if recomputed > 1.0001:
                f.append(finding("F050_RATIO_OVER_ONE", "层级 %s 比例大于 100%%：%.6f" % (lid, recomputed),
                                 "COVERAGE", lid, "ratio"))
        else:
            if isinstance(ratio, (int, float)):
                f.append(finding("F050_FORCED_RATIO",
                                 "层级 %s 状态为 %s 却填写了数值比例 %.6f；无法准确计算应留空并说明"
                                 % (lid, status, float(ratio)), "COVERAGE", lid, "ratio"))
            if not item.get("not_quantifiable_reasons"):
                f.append(finding("F050_NOT_QUANTIFIABLE_REASON",
                                 "层级 %s 不可量化但未说明原因清单" % lid,
                                 "COVERAGE", lid, "not_quantifiable_reasons"))
        if item.get("overlap_declared") and not item.get("overlap_with"):
            f.append(finding("F050_OVERLAP_UNDECLARED",
                             "层级 %s 声明存在重叠但未给出 overlap_with" % lid,
                             "COVERAGE", lid, "overlap_with"))
        if item.get("unresolved_items") and status == "COMPUTED" and isinstance(ratio, (int, float)) \
                and float(ratio) >= 0.9999:
            f.append(finding("F050_UNRESOLVED_BUT_FULL",
                             "层级 %s 仍列有未解决项，却报 100%% 覆盖；未披露资产不得显示为已完全识别"
                             % lid, "COVERAGE", lid, "ratio"))

    l1, l2 = by_id.get("L1_PRODUCT_ASSETS") or {}, by_id.get("L2_UNDERLYING_DISCLOSURE") or {}
    l3 = by_id.get("L3_ISSUER_IDENTIFICATION") or {}
    def _same_denominator(a, b):
        return (a.get("denominator_basis") == b.get("denominator_basis")
                and norm_text(a.get("denominator_definition")) == norm_text(b.get("denominator_definition")))

    for upper, lower, code in ((l2, l1, "L2"), (l3, l2, "L3")):
        hi, lo = upper.get("ratio"), lower.get("ratio")
        if _same_denominator(upper, lower) and isinstance(hi, (int, float)) \
                and isinstance(lo, (int, float)) and hi > lo + 1e-4:
            f.append(finding("F050_LAYER_INVERSION",
                             "层级 %s 比例 %.4f 高于其上一层 %.4f；下层识别率不得超过上层已识别资产占比"
                             % (upper.get("layer_id"), float(hi), float(lo)),
                             "COVERAGE", upper.get("layer_id", code), "ratio"))
    if isinstance(l3.get("ratio"), (int, float)) and isinstance(l1.get("ratio"), (int, float)) \
            and abs(float(l3["ratio"]) - float(l1["ratio"])) < 1e-9 and not l3.get("layer_substitution_basis"):
        f.append(finding("F050_LAYER_SUBSTITUTION",
                         "发行人识别覆盖率与产品资产识别覆盖率完全相同且未说明依据；"
                         "发行人覆盖率不得被产品资产覆盖率替代", "COVERAGE", "L3", "ratio"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v45(dossier):
    """V45 敞口系数语义：实际份额 / 净资产估算 / 总资产分配 / 模型估算四类分离。"""
    f, method = [], CHECK_METHOD["V45"]
    ext = dossier.get("x_extensions") or {}
    semantics = ext.get("semantics") or {}
    basis_list = semantics.get("exposure_basis") or []
    basis_by_asset = {}
    for item in basis_list:
        targets = list(item.get("applies_to_asset_ids") or [])
        if item.get("target_asset_id"):
            targets.append(item.get("target_asset_id"))
        for tid in targets:
            basis_by_asset.setdefault(tid, []).append(item)

    for asset in dossier.get("assets", []) or []:
        share = asset.get("parent_ownership_share")
        if share is None:
            share = (asset.get("x_extensions") or {}).get("parent_ownership_share")
        aid = asset.get("asset_id", "?")
        if share is None:
            continue
        entries = basis_by_asset.get(aid) or []
        if not entries:
            f.append(finding("F051_UNREGISTERED_FACTOR",
                             "资产 %s 使用折算系数 %.6f 但未登记系数语义与分母口径" % (aid, float(share)),
                             "ASSET", aid, "parent_ownership_share", claimed=float(share)))
            continue
        entry = entries[0]
        ftype = entry.get("factor_type")
        if ftype not in EXPOSURE_FACTOR_TYPES:
            f.append(finding("F051_FACTOR_TYPE", "资产 %s 系数类型非法：%s" % (aid, ftype),
                             "ASSET", aid, "factor_type"))
            continue
        num, den, factor = entry.get("numerator_value"), entry.get("denominator_value"), entry.get("factor")
        if not isinstance(num, (int, float)) or not isinstance(den, (int, float)) or not den:
            f.append(finding("F051_FACTOR_INPUT", "资产 %s 系数缺少分子/分母原始值" % aid,
                             "ASSET", aid, "numerator_value/denominator_value"))
        else:
            recomputed = float(num) / float(den)
            if not isinstance(factor, (int, float)):
                f.append(finding("F051_FACTOR_MISSING", "资产 %s 未给出系数值" % aid,
                                 "ASSET", aid, "factor"))
            elif abs(float(factor) - recomputed) > 1e-4:
                f.append(finding("F051_FACTOR_RECOMPUTE",
                                 "资产 %s 系数 %.6f 与 分子/分母 复算 %.6f 不符" % (aid, float(factor), recomputed),
                                 "ASSET", aid, "factor", claimed=float(factor), recomputed=recomputed))
            if abs(float(factor) - float(share)) > 1e-4:
                f.append(finding("F051_FACTOR_VS_FIELD",
                                 "资产 %s 字段 parent_ownership_share=%.6f 与登记系数 %.6f 不一致"
                                 % (aid, float(share), float(factor)), "ASSET", aid,
                                 "parent_ownership_share"))
        if ftype == "TOTAL_ASSET_ALLOCATION":
            if entry.get("denominator_basis") != "TARGET_TOTAL_ASSETS":
                f.append(finding("F051_DENOMINATOR_BASIS",
                                 "资产 %s 标为总资产分配系数，但分母口径为 %s" %
                                 (aid, entry.get("denominator_basis")), "ASSET", aid,
                                 "denominator_basis"))
            if entry.get("semantic_label") in ("ACTUAL_OWNERSHIP", "CONFIRMED_SHARE"):
                f.append(finding("F051_ESTIMATE_AS_ACTUAL",
                                 "资产 %s 的系数以总资产为分母，却标为已确认所有权/持有份额" % aid,
                                 "ASSET", aid, "semantic_label"))
            if entry.get("result_confidence_status") == "CONFIRMED_AMOUNT":
                f.append(finding("F051_RESULT_CONFIRMED",
                                 "资产 %s 按总资产分配系数折算的金额被标为已确认金额" % aid,
                                 "ASSET", aid, "result_confidence_status"))
            if not entry.get("limits"):
                f.append(finding("F051_LIMITS_ABSENT",
                                 "资产 %s 的估算系数未披露适用限制（如不代表实际风险承担比例）" % aid,
                                 "ASSET", aid, "limits"))
        if ftype == "ACTUAL_OWNERSHIP_SHARE" and not entry.get("share_evidence_ids"):
            f.append(finding("F051_SHARE_EVIDENCE",
                             "资产 %s 声称实际持有份额，但缺少份额证据" % aid,
                             "ASSET", aid, "share_evidence_ids"))

    for asset in dossier.get("assets", []) or []:
        ext_a = asset.get("x_extensions") or {}
        derived = ext_a.get("derived_via_basis_id")
        if not derived:
            continue
        entry = next((b for b in basis_list if b.get("basis_id") == derived), None)
        if not entry:
            f.append(finding("F051_BASIS_UNKNOWN", "资产 %s 引用了不存在的系数 %s" %
                             (asset.get("asset_id"), derived), "ASSET", asset.get("asset_id", "?"),
                             "derived_via_basis_id"))
            continue
        if entry.get("factor_type") in ("TOTAL_ASSET_ALLOCATION", "NAV_BASIS_ESTIMATE", "MODEL_ESTIMATE"):
            status = (asset.get("amount_detail") or {}).get("confidence_status")
            if status == "CONFIRMED_AMOUNT":
                f.append(finding("F051_DERIVED_CONFIRMED",
                                 "资产 %s 经估算系数折算，金额却标为已确认（ESTIMATED_AMOUNT 才是合法状态）"
                                 % asset.get("asset_id"), "ASSET", asset.get("asset_id", "?"),
                                 "amount_detail.confidence_status"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v46(dossier):
    """V46 残差节点语义：汇总残差/未知发行人不得表达为已识别法律实体。"""
    f, method = [], CHECK_METHOD["V46"]
    graph = Graph(dossier)
    for asset in dossier.get("assets", []) or []:
        aid = asset.get("asset_id", "?")
        ntype = asset.get("node_type")
        ext = asset.get("x_extensions") or {}
        is_residual_ext = bool(ext.get("residual_semantics")) or \
            "RESIDUAL" in str(asset.get("canonical_key") or "").upper()
        if ntype in RESIDUAL_NODE_TYPES:
            if asset.get("issuer_entity_id"):
                f.append(finding("F052_RESIDUAL_HAS_ENTITY",
                                 "残差节点 %s 指向发行人实体 %s；残差不是已识别法律实体" %
                                 (aid, asset.get("issuer_entity_id")), "ASSET", aid, "issuer_entity_id"))
            if asset.get("issuer_name"):
                f.append(finding("F052_RESIDUAL_HAS_ISSUER",
                                 "残差节点 %s 填写了发行人名称 %s" % (aid, asset.get("issuer_name")),
                                 "ASSET", aid, "issuer_name"))
            if not (ext.get("residual_register_id") or ext.get("residual_semantics")):
                f.append(finding("F052_RESIDUAL_NO_REGISTER",
                                 "残差节点 %s 未登记残差语义/残差登记号" % aid, "ASSET", aid,
                                 "x_extensions.residual_semantics"))
            if not ext.get("derived_from"):
                f.append(finding("F052_RESIDUAL_NO_BASIS",
                                 "残差节点 %s 未声明推导依据（由哪个合计减哪个合计得出）" % aid,
                                 "ASSET", aid, "x_extensions.derived_from"))
        if is_residual_ext and ntype not in RESIDUAL_NODE_TYPES:
            f.append(finding("F052_RESIDUAL_AS_ENTITY",
                             "资产 %s 带有残差语义（%s）却以 node_type=%s 表达，等同把未知发行人残差伪装成实体"
                             % (aid, ext.get("residual_semantics"), ntype), "ASSET", aid, "node_type"))
    for rel in dossier.get("relationships", []) or []:
        target = rel.get("to_node_id") or rel.get("to_id")
        node = graph.nodes.get(target)
        if not node or node["kind"] != "asset":
            continue
        obj = node["obj"]
        if obj.get("node_type") in RESIDUAL_NODE_TYPES and \
                str(rel.get("relation_type") or "").upper() in ("ISSUED_BY", "OWED_BY", "GUARANTEED_BY"):
            f.append(finding("F052_RESIDUAL_EDGE",
                             "关系 %s 把残差节点 %s 指到主体；残差不得生成发行人/债务人边" %
                             (rel.get("relationship_id"), target), "RELATIONSHIP",
                             rel.get("relationship_id", "?"), "to_node_id"))
    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


# ---------------------------------------------------------------- v1.2.5 语义校验
# V47–V49 只读取 x_extensions 的 v1.2.5 命名空间，不改变核心 Schema。
# 历史档案缺少命名空间时返回 NOT_APPLICABLE（兼容状态），不得视为通过。

V125_FEE_BASES = [
    "PRODUCT_NET_ASSETS", "CLASS_NET_ASSETS", "PRODUCT_TOTAL_ASSETS",
    "HOLDING_MARKET_VALUE", "OTHER_DISCLOSED_BASIS",
]

V125_LEGAL_FORMS = [
    "SECURITIES_AM_PLAN", "FUTURES_AM_PLAN", "TRUST_PLAN", "PUBLIC_FUND",
    "PRIVATE_FUND", "INSURANCE_AM_PLAN", "ABS_PLAN", "OTHER", "UNKNOWN",
]

V125_CARRIER_CATEGORIES = [
    "SECURITIES_AM", "FUTURES_AM", "TRUST", "PUBLIC_FUND", "PRIVATE_FUND",
    "INSURANCE_AM", "ABS", "OTHER", "UNKNOWN",
]

V125_LEGAL_FORM_STATUSES = ["CONFIRMED", "VERIFIED", "INFERRED", "PROBABLE", "ESTIMATED", "UNKNOWN"]

V125_ALLOCATION_STATUSES = ["VERIFIED", "NOT_VERIFIED", "NOT_DISCLOSED", "CONDITIONAL"]

V125_YIELD_TYPES = ["BEFORE_FEES", "AFTER_FEES", "UNKNOWN"]

V125_FEE_STATUSES = [
    "DISCLOSED", "NOT_DISCLOSED", "NOT_RETRIEVED", "CALCULATED_FROM_UNDERLYING",
    "INDUSTRY_ESTIMATE", "UNCONFIRMABLE", "NOT_VERIFIED", "NOT_COMPUTABLE",
]


def _v125_ext(dossier, name):
    ext = dossier.get("x_extensions") or {}
    value = ext.get(name)
    return value if isinstance(value, dict) else {}


def _v125_items(container, key="items"):
    value = container.get(key)
    return value if isinstance(value, list) else []


def _v125_days(start, end):
    return days_between(start, end)


def _v125_period_days(container):
    """期间天数：默认按起止日期的自然日差；声明 INCLUSIVE 时首尾均计入。"""
    days = _v125_days(container.get("period_start"), container.get("period_end"))
    if days is None:
        return None
    convention = str(container.get("day_count_convention") or "").upper()
    if convention in ("INCLUSIVE", "CALENDAR_DAYS_INCLUSIVE", "ACT/ACT_INCLUSIVE"):
        days += 1
    return days


def _v125_pack_index():
    """读取规则包索引；只用于检查规则包是否存在，不替 AI 选择规则包。"""
    path = Path(__file__).resolve().parent.parent / "rule_packs" / "RULE-PACK-INDEX.json"
    try:
        data = load_json(path)
    except (OSError, json.JSONDecodeError):
        return {}
    return {p.get("pack_id"): p for p in (data.get("packs") or []) if p.get("pack_id")}


def check_v47(dossier):
    """V47 日期语义：持仓日、净值日、发布日、取得日、档案更新日分列。

    规则：
    - 净值必须有独立日期；缺失不得默认等于持仓日，应标 DATE_NOT_VERIFIED；
    - 同一份额类别同一日期不得出现两个不同净值（历史快照不得被覆盖）；
    - nav_as_of 必须等于快照中的最新日期；
    - 持仓日、发布日、取得日、更新时间不得互相替代。
    """
    f, method = [], CHECK_METHOD["V47"]
    md = _v125_ext(dossier, "market_data")
    product = (dossier.get("products") or [{}])[0]
    detail = product.get("unit_nav_detail") if isinstance(product.get("unit_nav_detail"), dict) else {}

    if not md and not detail:
        return [], "NOT_APPLICABLE", method, {"skipped_reason": "MARKET_DATA_ABSENT"}

    pid = product.get("product_id", "?")
    holding = md.get("holding_date")
    if not holding:
        f.append(finding("F053_HOLDING_DATE_MISSING",
                         "档案未登记独立的持仓基准日（holding_date）；不得用净值日期、报告发布日或调查日代替",
                         "PRODUCT", pid, "x_extensions.market_data.holding_date"))
        holding = product.get("report_date")
    elif not parse_date(holding):
        f.append(finding("F053_DATE_FORMAT", "holding_date 不是合法日期：%s" % holding,
                         "PRODUCT", pid, "x_extensions.market_data.holding_date"))
    if md.get("holding_date") and product.get("report_date") and \
            md["holding_date"] != product["report_date"]:
        f.append(finding("F053_HOLDING_MISMATCH",
                         "产品报告期 %s 与持仓基准日 %s 不一致；两者必须来自同一份持仓披露" %
                         (product.get("report_date"), md["holding_date"]),
                         "PRODUCT", pid, "report_date"))

    snapshots = _v125_items(md, "nav_snapshots")
    if detail and not snapshots:
        snapshots = [detail]
    seen = {}
    nav_dates = []
    for idx, snap in enumerate(snapshots):
        loc = "x_extensions.market_data.nav_snapshots[%d]" % idx
        share_class = str(snap.get("share_class") or "UNSPECIFIED")
        nav_date = snap.get("nav_date")
        nav = _num(snap.get("nav"))
        date_status = str(snap.get("date_status") or "").upper()
        if not nav_date:
            f.append(finding("F053_NAV_DATE_MISSING",
                             "净值快照缺少 nav_date（%s 类，净值 %s）；不得默认等于持仓日，"
                             "无法确认时应标记 DATE_NOT_VERIFIED 并停止收益率与费用期间计算" %
                             (share_class, nav), "PRODUCT", pid, loc + ".nav_date"))
            continue
        if not parse_date(nav_date):
            f.append(finding("F053_DATE_FORMAT", "净值日期不是合法日期：%s" % nav_date,
                             "PRODUCT", pid, loc + ".nav_date"))
            continue
        nav_dates.append(nav_date)
        if nav is None:
            f.append(finding("F053_NAV_VALUE_MISSING", "净值快照缺少数值（%s 类，%s）" %
                             (share_class, nav_date), "PRODUCT", pid, loc + ".nav"))
            continue
        if holding and nav_date == holding and date_status == "DATE_NOT_VERIFIED":
            f.append(finding("F054_NAV_DATE_DEFAULTED",
                             "净值 %s 的日期未核实，却被写成持仓日 %s；不得用持仓日补齐未知净值日期" %
                             (nav, holding), "PRODUCT", pid, loc + ".nav_date"))
        key = (share_class, nav_date)
        if key in seen and abs(seen[key] - nav) > 1e-9:
            f.append(finding("F054_NAV_OVERWRITE",
                             "%s 类 %s 的净值出现两个值：%s 与 %s；历史快照不得被覆盖" %
                             (share_class, nav_date, seen[key], nav),
                             "PRODUCT", pid, loc + ".nav"))
        seen[key] = nav

    nav_as_of = md.get("nav_as_of")
    if snapshots and not nav_as_of:
        f.append(finding("F053_NAV_AS_OF_MISSING",
                         "存在净值快照但未声明 nav_as_of（最新净值日期）；报告引用净值时必须显示对应日期",
                         "PRODUCT", pid, "x_extensions.market_data.nav_as_of"))
    elif nav_as_of:
        if not parse_date(nav_as_of):
            f.append(finding("F053_DATE_FORMAT", "nav_as_of 不是合法日期：%s" % nav_as_of,
                             "PRODUCT", pid, "x_extensions.market_data.nav_as_of"))
        elif nav_dates and max(nav_dates) != nav_as_of:
            f.append(finding("F053_NAV_AS_OF_MISMATCH",
                             "nav_as_of=%s 与快照最新日期 %s 不一致；不得用旧净值冒充最新净值" %
                             (nav_as_of, max(nav_dates)), "PRODUCT", pid,
                             "x_extensions.market_data.nav_as_of"))

    publication = md.get("publication_date") or product.get("publication_date")
    # 发布日期与持仓日期是两套语义，不要求先后：说明书/合同常在持仓基准日之前发布。
    # 只有“取得日早于发布日”与“更新时间早于取得日”属于时间链异常。
    retrieval = md.get("retrieval_date")
    if retrieval and publication and parse_date(retrieval) and parse_date(publication):
        if retrieval < publication:
            f.append(finding("F053_RETRIEVAL_BEFORE_PUBLICATION",
                             "资料取得日 %s 早于发布日期 %s；两者不得混用" % (retrieval, publication),
                             "PRODUCT", pid, "x_extensions.market_data.retrieval_date"))
    last_updated = md.get("last_updated_at")
    if last_updated and retrieval:
        last_date = str(last_updated)[:10]
        if parse_date(last_date) and parse_date(retrieval) and last_date < retrieval:
            f.append(finding("F053_LAST_UPDATED_BEFORE_RETRIEVAL",
                             "档案更新时间 %s 早于资料取得日 %s" % (last_updated, retrieval),
                             "PRODUCT", pid, "x_extensions.market_data.last_updated_at"))

    if detail:
        if detail.get("nav") is not None and not detail.get("nav_date"):
            f.append(finding("F054_UNIT_NAV_NO_DATE",
                             "unit_nav=%s 缺少 nav_date；产品单位净值必须与净值日期同时登记" %
                             detail.get("nav"), "PRODUCT", pid, "products[0].unit_nav_detail.nav_date"))
        if detail.get("nav_date") and detail.get("nav") is not None:
            latest = max(nav_dates) if nav_dates else None
            if latest and detail["nav_date"] == latest:
                expected = seen.get((str(detail.get("share_class") or "UNSPECIFIED"),
                                     detail["nav_date"]))
                if expected is not None and abs(expected - float(detail["nav"])) > 1e-9:
                    f.append(finding("F054_NAV_OVERWRITE",
                                     "unit_nav_detail 的净值 %s 与同日快照 %s 不一致" %
                                     (detail["nav"], expected), "PRODUCT", pid,
                                     "products[0].unit_nav_detail.nav"))

    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v48(dossier):
    """V48 载体清单：逐项去重计数、分类合计、管理人数、法律形式证据与规则包边界。"""
    f, method = [], CHECK_METHOD["V48"]
    register = _v125_ext(dossier, "carriers")
    if not register:
        return [], "NOT_APPLICABLE", method, {"skipped_reason": "CARRIER_REGISTER_ABSENT"}

    items = _v125_items(register)
    if not items:
        f.append(finding("F055_CARRIER_REGISTER_EMPTY",
                         "载体清单为空；存在嵌套载体时必须逐项登记，不能用总数替代清单",
                         "DOSSIER", dossier.get("dossier_id", "?"), "x_extensions.carriers.items"))

    pack_index = _v125_pack_index()
    ids, names = set(), {}
    cat_actual, lf_actual = Counter(), Counter()
    managers = set()
    inferred = confirmed = unknown = 0
    amount_sum, amount_known = 0.0, False

    for idx, item in enumerate(items):
        loc = "x_extensions.carriers.items[%d]" % idx
        cid = item.get("carrier_id")
        name = item.get("carrier_name_raw") or item.get("carrier_name")
        manager = item.get("manager_name")
        if not cid:
            f.append(finding("F055_CARRIER_ID_MISSING", "第 %d 个载体缺少 carrier_id" % (idx + 1),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".carrier_id"))
        elif cid in ids:
            f.append(finding("F055_CARRIER_ID_DUPLICATE", "载体编号重复：%s；同一载体不得重复登记" % cid,
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".carrier_id"))
        else:
            ids.add(cid)
        if not name:
            f.append(finding("F055_CARRIER_NAME_MISSING", "第 %d 个载体缺少原始名称" % (idx + 1),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".carrier_name_raw"))
        if not manager:
            f.append(finding("F055_MANAGER_MISSING", "载体 %s 缺少管理人" % (cid or idx + 1),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".manager_name"))
        else:
            managers.add(norm_text(manager))
        if name and manager:
            key = (norm_text(manager), norm_text(name))
            if key in names:
                f.append(finding("F055_CARRIER_DUPLICATE",
                                 "载体 %s 与 %s 的管理人+名称相同；同一载体不得因多个标签重复计数" %
                                 (names[key], cid), "DOSSIER", dossier.get("dossier_id", "?"),
                                 loc + ".carrier_name_raw"))
            else:
                names[key] = cid

        legal_form = str(item.get("legal_form") or "").upper()
        if not legal_form:
            f.append(finding("F055_LEGAL_FORM_MISSING",
                             "载体 %s 未填写 legal_form；无法确认时必须写 UNKNOWN，不得留空或强行归类" % cid,
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".legal_form"))
        elif legal_form not in V125_LEGAL_FORMS:
            f.append(finding("F055_LEGAL_FORM_INVALID",
                             "载体 %s 的法律形式 %s 不在允许枚举内" % (cid, legal_form),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".legal_form"))
        else:
            lf_actual[legal_form] += 1
            if legal_form == "UNKNOWN":
                unknown += 1
                if not item.get("unknown_reason"):
                    f.append(finding("F055_LEGAL_FORM_UNKNOWN_REASON",
                                     "载体 %s 法律形式为 UNKNOWN，但未写无法确认的原因与已尝试来源" % cid,
                                     "DOSSIER", dossier.get("dossier_id", "?"), loc + ".unknown_reason"))
            else:
                lf_status = str(item.get("legal_form_status") or "").upper()
                evidence_ids = item.get("legal_form_evidence_ids") or []
                if lf_status not in V125_LEGAL_FORM_STATUSES:
                    f.append(finding("F055_LEGAL_FORM_STATUS_INVALID",
                                     "载体 %s 的 legal_form_status=%s 非法" % (cid, lf_status or "空"),
                                     "DOSSIER", dossier.get("dossier_id", "?"),
                                     loc + ".legal_form_status"))
                if lf_status in ("CONFIRMED", "VERIFIED"):
                    confirmed += 1
                    if not evidence_ids:
                        f.append(finding("F055_LEGAL_FORM_NO_EVIDENCE",
                                         "载体 %s 的法律形式标为已确认，但没有合同、登记信息或官方披露证据" % cid,
                                         "DOSSIER", dossier.get("dossier_id", "?"),
                                         loc + ".legal_form_evidence_ids"))
                elif lf_status in ("INFERRED", "PROBABLE", "ESTIMATED"):
                    inferred += 1
                    if not item.get("legal_form_basis"):
                        f.append(finding("F055_LEGAL_FORM_NO_BASIS",
                                         "载体 %s 的法律形式为推断，但未写推断依据；名称推断只能作为待核验线索" % cid,
                                         "DOSSIER", dossier.get("dossier_id", "?"),
                                         loc + ".legal_form_basis"))

        category = str(item.get("carrier_category") or "").upper()
        if not category:
            f.append(finding("F055_CATEGORY_MISSING", "载体 %s 缺少 carrier_category" % cid,
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".carrier_category"))
        elif category not in V125_CARRIER_CATEGORIES:
            f.append(finding("F055_CATEGORY_INVALID",
                             "载体 %s 的 carrier_category=%s 非法" % (cid, category),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".carrier_category"))
        else:
            cat_actual[category] += 1

        packs = item.get("rule_packs") or []
        if not packs:
            f.append(finding("F055_RULE_PACK_MISSING", "载体 %s 未登记适用规则包" % cid,
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".rule_packs"))
        for pack in packs:
            if pack_index and pack not in pack_index:
                f.append(finding("F055_RULE_PACK_NOT_FOUND",
                                 "载体 %s 引用的规则包 %s 不存在；不得虚构规则包或伪造覆盖能力" % (cid, pack),
                                 "DOSSIER", dossier.get("dossier_id", "?"), loc + ".rule_packs"))
        status = str(item.get("rule_pack_status") or "").upper()
        if status not in ("RULE_COMPLETE", "RULE_PARTIAL", "RULE_INTERFACE_ONLY",
                          "RULE_NOT_IMPLEMENTED", "RULE_GAP"):
            f.append(finding("F055_RULE_PACK_STATUS_INVALID",
                             "载体 %s 的 rule_pack_status=%s 非法" % (cid, status or "空"),
                             "DOSSIER", dossier.get("dossier_id", "?"), loc + ".rule_pack_status"))

        if legal_form == "FUTURES_AM_PLAN":
            gaps = item.get("rule_gaps") or []
            if "SECURITIES_AM_RULES" in packs and not (gaps or item.get("partial_coverage_note")):
                f.append(finding("F056_FUTURES_EQUIVALENCE",
                                 "期货公司资产管理计划 %s 直接套用证券资管规则，但未声明部分覆盖与未覆盖问题；"
                                 "期货资管与证券公司资管计划不是同一法律形式" % cid,
                                 "DOSSIER", dossier.get("dossier_id", "?"), loc + ".rule_packs"))
            if not gaps:
                f.append(finding("F056_FUTURES_GAP_UNDECLARED",
                                 "期货资管载体 %s 未登记规则空白（如无独立期货资管规则包）；不得把复用通用规则写成完全覆盖" % cid,
                                 "DOSSIER", dossier.get("dossier_id", "?"), loc + ".rule_gaps"))

        amount = _num(item.get("amount"))
        if amount is not None:
            amount_sum += amount
            amount_known = True

    summary = register.get("summary") or {}
    total = summary.get("carrier_total")
    if total is None:
        f.append(finding("F055_SUMMARY_MISSING", "载体清单未给出汇总 carrier_total",
                         "DOSSIER", dossier.get("dossier_id", "?"), "x_extensions.carriers.summary"))
    elif int(total) != len(items):
        f.append(finding("F055_CARRIER_COUNT_MISMATCH",
                         "载体总数 %s 与逐项清单 %d 个不一致；总数必须等于去重后的清单数量" %
                         (total, len(items)), "DOSSIER", dossier.get("dossier_id", "?"),
                         "x_extensions.carriers.summary.carrier_total"))

    category_counts = summary.get("category_counts") or {}
    if not category_counts:
        f.append(finding("F055_CATEGORY_SUMMARY_MISSING", "载体清单未给出分类数量汇总",
                         "DOSSIER", dossier.get("dossier_id", "?"),
                         "x_extensions.carriers.summary.category_counts"))
    else:
        counted = sum(int(v) for v in category_counts.values() if isinstance(v, (int, float)))
        if counted != len(items):
            f.append(finding("F055_CATEGORY_SUM_MISMATCH",
                             "分类数量合计 %d 与载体总数 %d 不一致；报告不得静默输出" %
                             (counted, len(items)), "DOSSIER", dossier.get("dossier_id", "?"),
                             "x_extensions.carriers.summary.category_counts"))
        for category, value in category_counts.items():
            if int(value) != cat_actual.get(category, 0):
                f.append(finding("F055_CATEGORY_COUNT_MISMATCH",
                                 "分类 %s 汇总为 %s，逐项清单实际为 %d；同一载体多个标签不得重复计数" %
                                 (category, value, cat_actual.get(category, 0)),
                                 "DOSSIER", dossier.get("dossier_id", "?"),
                                 "x_extensions.carriers.summary.category_counts.%s" % category))

    manager_total = summary.get("manager_total")
    if manager_total is not None and int(manager_total) != len(managers):
        f.append(finding("F055_MANAGER_COUNT_MISMATCH",
                         "管理人数量汇总为 %s，逐项清单去重后为 %d；管理人数量不得当作载体数量" %
                         (manager_total, len(managers)), "DOSSIER", dossier.get("dossier_id", "?"),
                         "x_extensions.carriers.summary.manager_total"))
    if manager_total is not None and len(managers) < len(items) and int(manager_total) == len(items):
        f.append(finding("F055_MANAGER_USED_AS_CARRIER",
                         "管理人数量与载体数量相同，但存在一个管理人管理多个载体的情形；"
                         "同一管理人管理的多个载体必须分别计数", "DOSSIER", dossier.get("dossier_id", "?"),
                         "x_extensions.carriers.summary.manager_total"))

    for field, actual in (("confirmed_count", confirmed), ("inferred_count", inferred),
                          ("unknown_count", unknown)):
        if summary.get(field) is not None and int(summary[field]) != actual:
            f.append(finding("F055_SUMMARY_COUNT_MISMATCH",
                             "%s 汇总为 %s，逐项清单实际为 %d" % (field, summary[field], actual),
                             "DOSSIER", dossier.get("dossier_id", "?"),
                             "x_extensions.carriers.summary.%s" % field))
    if amount_known and summary.get("total_amount") is not None:
        if abs(float(summary["total_amount"]) - amount_sum) > 0.01:
            f.append(finding("F055_AMOUNT_SUM_MISMATCH",
                             "载体金额合计 %s 与逐项金额合计 %.2f 不一致" %
                             (summary["total_amount"], amount_sum), "DOSSIER",
                             dossier.get("dossier_id", "?"), "x_extensions.carriers.summary.total_amount"))

    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def check_v49(dossier):
    """V49 费用口径：基数、名义费率、时点折算、期间实际、分摊证据与重复扣费。"""
    f, method = [], CHECK_METHOD["V49"]
    fees = _v125_ext(dossier, "fees")
    if not fees:
        return [], "NOT_APPLICABLE", method, {"skipped_reason": "FEE_MODEL_ABSENT"}

    product = (dossier.get("products") or [{}])[0]
    pid = product.get("product_id", "?")
    items = []

    for group in ("product_level", "class_level", "underlying_level"):
        for idx, item in enumerate(_v125_items(fees, group)):
            items.append((group, idx, item))

    for group, idx, item in items:
        loc = "x_extensions.fees.%s[%d]" % (group, idx)
        label = item.get("item") or item.get("item_id") or "%s[%d]" % (group, idx)
        rate = _num(item.get("rate"))
        status = str(item.get("status") or "").upper()
        if status and status not in V125_FEE_STATUSES:
            f.append(finding("F057_FEE_STATUS_INVALID",
                             "费用项 %s 的状态 %s 不在允许枚举内" % (label, status),
                             "PRODUCT", pid, loc + ".status"))
        if rate is not None:
            if rate < 0 or rate > 0.2:
                f.append(finding("F057_FEE_RATE_INVALID",
                                 "费用项 %s 的年费率 %s 超出合理区间 [0, 20%%]；请核对百分号与小数位" %
                                 (label, rate), "PRODUCT", pid, loc + ".rate"))
            basis = str(item.get("rate_basis") or "").upper()
            if not basis:
                f.append(finding("F057_FEE_BASIS_MISSING",
                                 "费用项 %s 有费率但未写计费基数；费率不得脱离基数单独比较或相加" % label,
                                 "PRODUCT", pid, loc + ".rate_basis"))
            elif basis not in V125_FEE_BASES:
                f.append(finding("F057_FEE_BASIS_INVALID",
                                 "费用项 %s 的计费基数 %s 非法" % (label, basis),
                                 "PRODUCT", pid, loc + ".rate_basis"))
            if group == "class_level" and not item.get("share_class"):
                f.append(finding("F057_CLASS_SHARE_MISSING",
                                 "份额层费用 %s 未写 share_class；份额专属费用不得套用到其他类别" % label,
                                 "PRODUCT", pid, loc + ".share_class"))

    point = fees.get("point_in_time") or {}
    known_amounts = point.get("items") or []
    amount_total = 0.0
    amount_known = False
    bases_seen = set()
    for idx, item in enumerate(known_amounts):
        loc = "x_extensions.fees.point_in_time.items[%d]" % idx
        label = item.get("item") or "items[%d]" % idx
        base = _num(item.get("base_amount"))
        annual = _num(item.get("annual_amount"))
        rate = _num(item.get("rate"))
        basis = str(item.get("rate_basis") or "").upper()
        if basis:
            bases_seen.add(basis)
        if base is None or annual is None:
            f.append(finding("F057_AMOUNT_INPUT_MISSING",
                             "费用项 %s 缺少计费基数或年化金额；无法复算" % label,
                             "PRODUCT", pid, loc))
            continue
        amount_total += annual
        amount_known = True
        if rate is not None:
            expected = base * rate
            tolerance = max(0.02, abs(expected) * 0.000001)
            if abs(expected - annual) > tolerance:
                f.append(finding("F057_AMOUNT_MISMATCH",
                                 "费用项 %s 复算不符：基数 %.2f × 费率 %s = %.2f，档案写 %.2f" %
                                 (label, base, rate, expected, annual), "PRODUCT", pid, loc))
    if len(bases_seen) > 1 and point.get("summed_rate") is not None:
        f.append(finding("F057_BASIS_MIXED_SUMMED",
                         "不同计费基数的费率被直接相加成一个合计费率（%s）；必须分别乘基数换成金额后再合计" %
                         point.get("summed_rate"), "PRODUCT", pid,
                         "x_extensions.fees.point_in_time.summed_rate"))
    if amount_known:
        stated_total = _num(point.get("known_amount_total_per_year"))
        if stated_total is not None and abs(stated_total - amount_total) > 0.02:
            f.append(finding("F058_TOTAL_MISMATCH",
                             "年化费用合计复算不符：分项合计 %.2f，档案写 %.2f" %
                             (amount_total, stated_total), "PRODUCT", pid,
                             "x_extensions.fees.point_in_time.known_amount_total_per_year"))
        net_assets = _num(point.get("product_net_assets")) or _num(product.get("net_assets"))
        burden = _num(point.get("product_level_burden_pct"))
        if net_assets and burden is not None:
            expected = amount_total / net_assets
            if abs(expected - burden) > 1e-6:
                f.append(finding("F058_BURDEN_MISMATCH",
                                 "产品整体费用负担复算不符：%.2f ÷ %.2f = %.6f，档案写 %.6f" %
                                 (amount_total, net_assets, expected, burden), "PRODUCT", pid,
                                 "x_extensions.fees.point_in_time.product_level_burden_pct"))
        elif burden is not None and not net_assets:
            f.append(finding("F058_BURDEN_NO_BASE",
                             "登记了产品整体费用负担，却没有产品净资产作为分母",
                             "PRODUCT", pid, "x_extensions.fees.point_in_time.product_net_assets"))

    allocation = fees.get("allocation") or {}
    allocation_status = str(allocation.get("method_status") or "").upper()
    if allocation_status and allocation_status not in V125_ALLOCATION_STATUSES:
        f.append(finding("F058_ALLOCATION_STATUS_INVALID",
                         "费用分摊状态 %s 非法；允许 VERIFIED / NOT_VERIFIED / NOT_DISCLOSED / CONDITIONAL" %
                         allocation_status, "PRODUCT", pid, "x_extensions.fees.allocation.method_status"))
    if allocation_status in ("VERIFIED", "CONDITIONAL") and not (allocation.get("evidence_ids") or []):
        f.append(finding("F058_ALLOCATION_NO_EVIDENCE",
                         "费用分摊标为 %s，但没有合同条款、会计披露或其他证据；"
                         "不得仅因按产品整体净资产计提就推断按份额净值比例分摊" % allocation_status,
                         "PRODUCT", pid, "x_extensions.fees.allocation.evidence_ids"))

    conditional = point.get("class_conditional_burden") or {}
    for share_class, entry in conditional.items():
        if not isinstance(entry, dict):
            continue
        status = str(entry.get("status") or "").upper()
        if status and status not in ("CONDITIONAL_ON_ALLOCATION_ASSUMPTION", "VERIFIED", "NOT_VERIFIED"):
            f.append(finding("F058_CLASS_BURDEN_STATUS_INVALID",
                             "%s 类费用负担状态 %s 非法" % (share_class, status),
                             "PRODUCT", pid, "x_extensions.fees.point_in_time.class_conditional_burden"))
        if status == "VERIFIED" and allocation_status != "VERIFIED":
            f.append(finding("F058_CLASS_BURDEN_UNVERIFIED",
                             "%s 类费用负担标为已核验，但分摊方式仍为 %s；条件性计算不得称为已核实份额费用" %
                             (share_class, allocation_status or "未登记"),
                             "PRODUCT", pid, "x_extensions.fees.point_in_time.class_conditional_burden"))

    period = fees.get("period_actual") or {}
    if period:
        status = str(period.get("status") or "").upper()
        start, end = period.get("period_start"), period.get("period_end")
        days = _v125_period_days(period)
        if not start or not end or days is None:
            f.append(finding("F059_PERIOD_DATES_MISSING",
                             "期间实际费用缺少合法的 period_start / period_end；费率与收益率期间必须匹配",
                             "PRODUCT", pid, "x_extensions.fees.period_actual"))
        else:
            stated_days = period.get("days")
            if stated_days is not None and int(stated_days) != days:
                f.append(finding("F059_PERIOD_DAYS_MISMATCH",
                                 "期间天数写 %s，按起止日期复算为 %d 天" % (stated_days, days),
                                 "PRODUCT", pid, "x_extensions.fees.period_actual.days"))
        average = _num(period.get("average_net_assets"))
        daily_bases = period.get("daily_bases") or []
        if status == "COMPUTED":
            if average is None and not daily_bases:
                f.append(finding("F059_PERIOD_STATIC_RATIO",
                                 "期间实际费用标为已计算，但既没有平均净资产也没有每日计提基数；"
                                 "不得用期末净资产或期末份额比例冒充整个期间的平均比例",
                                 "PRODUCT", pid, "x_extensions.fees.period_actual"))
            if period.get("basis_used") in ("PERIOD_END_NET_ASSETS", "PERIOD_END_SHARE_RATIO"):
                f.append(finding("F059_PERIOD_STATIC_RATIO",
                                 "期间实际费用使用期末基数 %s；期末值不能代表期间平均" %
                                 period.get("basis_used"), "PRODUCT", pid,
                                 "x_extensions.fees.period_actual.basis_used"))
            actual = _num(period.get("actual_expense_amount"))
            if actual is None:
                f.append(finding("F059_ACTUAL_AMOUNT_MISSING",
                                 "期间实际费用标为已计算，但没有实际费用金额", "PRODUCT", pid,
                                 "x_extensions.fees.period_actual.actual_expense_amount"))
            ratio = _num(period.get("period_expense_ratio"))
            if ratio is not None and average and actual is not None:
                expected = actual / average
                if abs(expected - ratio) > 1e-6:
                    f.append(finding("F059_PERIOD_RATIO_MISMATCH",
                                     "期间费用率复算不符：%.2f ÷ %.2f = %.6f，档案写 %.6f" %
                                     (actual, average, expected, ratio), "PRODUCT", pid,
                                     "x_extensions.fees.period_actual.period_expense_ratio"))
        elif status not in ("NOT_COMPUTABLE", "NOT_VERIFIED", "PARTIAL", ""):
            f.append(finding("F059_PERIOD_STATUS_INVALID",
                             "期间实际费用状态 %s 非法；允许 COMPUTED / NOT_COMPUTABLE / NOT_VERIFIED / PARTIAL" %
                             status, "PRODUCT", pid, "x_extensions.fees.period_actual.status"))

    total = fees.get("total_expense_ratio") or {}
    if total:
        status = str(total.get("status") or "").upper()
        value = _num(total.get("value"))
        if status == "COMPUTED" and value is not None:
            underlying = _v125_items(fees, "underlying_level")
            unknown = [u.get("item") or u.get("carrier") for u in underlying
                       if str(u.get("status") or "").upper() in
                       ("NOT_DISCLOSED", "NOT_RETRIEVED", "NOT_VERIFIED", "UNCONFIRMABLE")]
            estimated = [u.get("item") or u.get("carrier") for u in underlying
                         if str(u.get("status") or "").upper() == "INDUSTRY_ESTIMATE"]
            if unknown:
                f.append(finding("F060_TOTAL_EXPENSE_OVERSTATED",
                                 "全口径综合费用率标为已计算，但底层费用仍未知：%s；"
                                 "TOTAL_EXPENSE_RATIO 应为 NOT_COMPUTABLE" % "、".join(map(str, unknown)),
                                 "PRODUCT", pid, "x_extensions.fees.total_expense_ratio.status"))
            if estimated:
                f.append(finding("F060_UNDERLYING_ESTIMATE_AS_ACTUAL",
                                 "行业估算费用被计入全口径实际费用：%s；估算必须单列并说明假设" %
                                 "、".join(map(str, estimated)), "PRODUCT", pid,
                                 "x_extensions.fees.underlying_level"))
        elif status == "COMPUTED" and value is None:
            f.append(finding("F060_TOTAL_EXPENSE_NO_VALUE",
                             "全口径综合费用率标为已计算，但没有数值", "PRODUCT", pid,
                             "x_extensions.fees.total_expense_ratio.value"))

    yield_info = fees.get("yield_analysis") or {}
    if yield_info:
        ytype = str(yield_info.get("yield_type") or "").upper()
        if ytype not in V125_YIELD_TYPES:
            f.append(finding("F060_YIELD_TYPE_INVALID",
                             "收益率口径 %s 非法；必须区分 BEFORE_FEES / AFTER_FEES / UNKNOWN" %
                             (ytype or "空"), "PRODUCT", pid,
                             "x_extensions.fees.yield_analysis.yield_type"))
        if ytype == "AFTER_FEES":
            if yield_info.get("net_yield_after_fee") is not None:
                f.append(finding("F060_DOUBLE_DEDUCTION",
                                 "披露收益率已是费后口径，却又给出再次扣费的净收益率 %s；"
                                 "禁止用 1.23%% − 0.42%% 一类算法重复扣费" %
                                 yield_info.get("net_yield_after_fee"), "PRODUCT", pid,
                                 "x_extensions.fees.yield_analysis.net_yield_after_fee"))
            guard = yield_info.get("double_deduction_guard") or {}
            if guard.get("applied") is not True:
                f.append(finding("F060_DOUBLE_DEDUCTION_GUARD_MISSING",
                                 "已确认收益率为费后口径，但未登记重复扣费防护（double_deduction_guard.applied=true）",
                                 "PRODUCT", pid,
                                 "x_extensions.fees.yield_analysis.double_deduction_guard"))
        elif ytype == "UNKNOWN":
            if yield_info.get("fee_before_estimate") or yield_info.get("net_yield_after_fee") is not None:
                f.append(finding("F060_YIELD_BASIS_UNKNOWN_COMPARISON",
                                 "收益率费前/费后口径未核实，却进行了费用扣减或费前还原；"
                                 "口径未核实不得做净收益比较", "PRODUCT", pid,
                                 "x_extensions.fees.yield_analysis"))
        start, end = yield_info.get("period_start"), yield_info.get("period_end")
        days = _v125_period_days(yield_info)
        if start and end and days is not None and yield_info.get("days") is not None:
            if int(yield_info["days"]) != days:
                f.append(finding("F060_YIELD_PERIOD_MISMATCH",
                                 "收益率期间写 %s 天，按起止日期复算为 %d 天" %
                                 (yield_info["days"], days), "PRODUCT", pid,
                                 "x_extensions.fees.yield_analysis.days"))

    return f, ("FAIL" if error_findings(f) else ("PARTIAL" if f else "PASS")), method, {}


def run_all_checks(dossier, root=None, require_archive_files=False):
    graph = Graph(dossier)
    coverage = compute_coverage(dossier, graph)
    structure = validate_structure(dossier)
    checks = {
        "V01": check_v01(dossier),
        "V02": check_v02(dossier),
        "V03": check_v03(dossier),
        "V04": check_v04(dossier),
        "V05": check_v05(dossier),
        "V06": check_v06(dossier),
        "V07": check_v07(dossier),
        "V08": check_v08(dossier),
        "V09": check_v09(dossier),
        "V10": check_v10(dossier),
        "V11": check_v11(dossier),
        "V12": check_v12(dossier),
        "V13": check_v13(dossier, coverage, graph),
        "V14": check_v14(dossier, coverage),
        "V15": check_v15(dossier, root, require_archive_files),
        "V16": check_v16(dossier),
        "V17": check_v17(dossier),
        "V18": check_v18(dossier),
        "V19": check_v19(dossier),
        "V20": check_v20(dossier),
        "V21": check_v21(dossier, coverage),
        "V22": check_v22(dossier),
        "V23": check_v23(dossier, root),
        "V24": check_v24(dossier),
        "V25": check_v25(dossier),
        "V26": check_v26(dossier),
        "V27": check_v27(dossier),
        "V28": check_v28(dossier),
        "V29": check_v29(dossier),
        "V30": check_v30(dossier),
        "V31": check_v31(dossier),
        "V32": check_v32(dossier),
        "V33": check_v33(dossier),
        "V34": check_v34(dossier),
        "V35": check_v35(dossier),
        "V36": check_v36(dossier, root),
        "V37": check_v37(dossier),
        "V38": check_v38(dossier),
        "V39": check_v39(dossier),
        "V40": check_v40(dossier),
        "V41": check_v41(dossier),
        "V42": check_v42(dossier, root),
        "V43": check_v43(dossier),
        "V44": check_v44(dossier),
        "V45": check_v45(dossier),
        "V46": check_v46(dossier),
        "V47": check_v47(dossier),
        "V48": check_v48(dossier),
        "V49": check_v49(dossier),
    }
    all_findings = list(structure)
    verifications = []
    # v1.2.1-FINANCIAL-SEMANTICS-REPAIR：V29–V38 依赖 1.2.1 语义模型（holding_status、
    # amount_detail 来源属性、多目标证据指针、报告快照）。对 1.0/1.1 版历史 dossier
    # 返回 NOT_APPLICABLE（向后兼容），不得将其视为通过。
    semantic_enabled = _semantic_rules_enabled(dossier)
    for index, code in enumerate(CHECK_CODES, start=1):
        findings, result, method, values = checks[code]
        if code in SEMANTIC_CHECK_CODES and not semantic_enabled:
            findings, result, method, values = [], "NOT_APPLICABLE", method, {
                "skipped_reason": "LEGACY_DOSSIER_SCHEMA_%s" % dossier.get("schema_version")}
        if code in SEMANTIC_EXT_CHECK_CODES and not _semantic_ext_enabled(dossier):
            findings, result, method, values = [], "NOT_APPLICABLE", method, {
                "skipped_reason": "B+1_EXTENSION_ABSENT"}
        all_findings.extend(findings)
        target_type = "DOSSIER"
        target_id = dossier.get("dossier_id", "?")
        if code in ("V01", "V02", "V24"):
            target_type, target_id = "PRODUCT", (dossier.get("products") or [{}])[0].get(
                "product_id", "?")
        elif code in ("V08", "V09"):
            target_type, target_id = "RISK", "risks"
        elif code == "V14" or code == "V21":
            target_type, target_id = "COVERAGE", "coverage"
        verifications.append({
            "verification_id": "VR-%04d" % index,
            "check_code": code,
            "target_type": target_type,
            "target_id": target_id,
            "result": result,
            "method": method,
            "evidence_read": _evidence_read_for(code, dossier),
            "claimed_value": values.get("claimed_value") if isinstance(values, dict) else None,
            "recomputed_value": values.get("recomputed_value") if isinstance(values, dict) else None,
            "findings": findings,
            "performed_by": {
                "platform": "local-script",
                "model": "deterministic-validator",
                "run_id": "RUN-0001",
                "independent": True,
            },
            "performed_at": dossier.get("as_of_date", "") + "T00:00:00+08:00",
            "notes": "",
        })

    counts = {"PASS": 0, "FAIL": 0, "PARTIAL": 0, "NOT_VERIFIABLE": 0,
              "CONFLICT": 0, "NOT_APPLICABLE": 0}
    for item in verifications:
        counts[item["result"]] += 1

    # 结构类 ERROR 归入 V12（引用/字段），避免无处归属
    fail_count = counts["FAIL"]
    gate = "PASSED" if fail_count == 0 and not error_findings(structure) else "FAILED"
    summary = {
        "total": len(verifications),
        "pass": counts["PASS"],
        "fail": counts["FAIL"],
        "partial": counts["PARTIAL"],
        "not_verifiable": counts["NOT_VERIFIABLE"],
        "conflict": counts["CONFLICT"],
        "not_applicable": counts["NOT_APPLICABLE"],
        "gate": gate,
        "rounds": [{
            "round_no": 2,
            "executor": "deterministic-validator",
            "status": "PASSED" if gate == "PASSED" else "FAILED",
            "new_failures": fail_count,
            "resolved": 0,
            "notes": "脚本独立验证轮（R2）；R1 生成自检与 R3 复核由人工/模型轮次填写",
        }],
        "converged": gate == "PASSED",
    }
    return {
        "structure_findings": structure,
        "findings": all_findings,
        "verifications": verifications,
        "summary": summary,
        "coverage": coverage,
        "graph": graph,
        "units": portfolio_units(dossier, graph),
    }


def _evidence_read_for(code, dossier):
    evidence = dossier.get("evidence", [])
    levels = {"V01": ("PRODUCT_IDENTITY",), "V02": (), "V03": ("HOLDING_AMOUNT", "HOLDING_RATIO"),
              "V06": ("BOND_IDENTITY",), "V07": ("ISSUER_IDENTITY", "GUARANTOR_RELATION"),
              "V08": ("CHENGTOU_CLASSIFICATION",), "V09": ("REAL_ESTATE_CLASSIFICATION",),
              "V10": ("LOOK_THROUGH_RELATION",), "V12": (), "V16": (),
              "V17": ("RISK_CONCLUSION", "HOLDING_AMOUNT"), "V18": ("LOOK_THROUGH_RELATION",),
              "V19": ("BOND_IDENTITY", "ISSUER_IDENTITY"), "V20": ("LOOK_THROUGH_RELATION",),
              "V24": (), "V25": (), "V26": ()}
    types = levels.get(code, ())
    if not types:
        return [e.get("evidence_id") for e in evidence][:20]
    return [e.get("evidence_id") for e in evidence if e.get("claim_type") in types][:20]


def build_report(dossier, result, report_id=None):
    graph = result["graph"]
    coverage = result["coverage"]
    product = (dossier.get("products") or [{}])[0]
    root = dossier.get("subject_product_id")
    paths, _cycles = graph.enumerate_paths(root)
    allocation = {}
    look_through = []
    # v1.2.1 / E03：资产配置必须与金额勾稽使用同一套计量单元，
    # 类别汇总与其包含的逐笔明细只计量一次，避免报告层重复相加。
    units = result.get("units") or portfolio_units(dossier, graph)
    covered_ids = set(units.get("covered_asset_ids") or [])
    for row in units.get("itemized", []):
        if not row.get("comparable") or row.get("asset_id") in covered_ids:
            continue
        node = graph.nodes.get(row["asset_id"])
        if not node or node["kind"] != "asset":
            continue
        group = group_of_class(node["obj"].get("asset_class", "H99"))
        allocation[group] = allocation.get(group, 0.0) + (row.get("amount") or 0.0)
    cat_by_id = {c.get("category_id"): c for c in dossier.get("category_assets", [])}
    for row in units.get("category_rows", []):
        if not row.get("counted") or not row.get("comparable"):
            continue
        cat = row.get("obj") or cat_by_id.get(row.get("category_id")) or {}
        group = group_of_class(category_class_hint(cat.get("category_type"), cat.get("category_name")))
        allocation[group] = allocation.get(group, 0.0) + (row.get("amount") or 0.0)
    for path in paths:
        if len(path) < 2:
            continue
        exposure, _shares = graph.path_exposure(path)
        leaf = path[-1]
        node = graph.nodes.get(leaf)
        if not node or node["kind"] != "asset":
            continue
        look_through.append({
            "path_id": "PATH-%04d" % (len(look_through) + 1),
            "path": [graph.nodes[n]["name"] for n in path],
            "terminal_name": node["name"],
            "terminal_type": node["type"],
            "exposure_amount": round(exposure, 2) if exposure is not None else None,
            "status": node["obj"].get("look_through_status", "UNKNOWN"),
            "evidence_ids": node["obj"].get("evidence_ids", []),
        })
    total = coverage.get("total_accountable") or 0
    ratio_basis = ("TOTAL_ASSETS" if coverage.get("denominator_basis") in
                   ("PRODUCT_TOTAL_ASSETS", "PRODUCT_NET_ASSETS") else "DISCLOSED_PORTFOLIO")
    allocation_rows = []
    for group, amount in sorted(allocation.items()):
        allocation_rows.append({
            "asset_class": group,
            "asset_class_name": CLASS_NAMES.get(group, "其他"),
            "amount": round(amount, 2),
            "amount_normalized_cny": round(amount, 2),
            "ratio": _round4(amount / total) if total else None,
            "ratio_basis": ratio_basis if total else "UNKNOWN",
            "look_through_status": "见路径明细",
        })
    conclusions = []
    for risk in dossier.get("risks", []):
        if risk.get("confidence") == "CONFIRMED":
            amt = risk.get("exposure_amount")
            text = ("%s：敞口 %.2f 元，置信度 %s" % (risk.get("title"), float(amt),
                                                    risk.get("confidence"))
                    if isinstance(amt, (int, float)) else
                    "%s：金额无法量化（%s），置信度 %s" % (
                        risk.get("title"), risk.get("unquantified_reason") or "未披露",
                        risk.get("confidence")))
            conclusions.append({
                "text": text,
                "confidence": "CONFIRMED",
                "evidence_ids": risk.get("evidence_ids", []),
            })
    if not conclusions:
        conclusions.append({
            "text": "未形成经证据确认的风险结论；仅完成结构与覆盖率核验。",
            "confidence": "UNKNOWN",
            "evidence_ids": (dossier.get("evidence") or [{}])[0].get("evidence_id", "EV-0001"),
        })
    limitations = list(dossier.get("limitations") or [])
    limitations.append("本报告仅基于公开信息与所列报告期，不构成投资建议。")
    return {
        "report_id": report_id or ("RPT-" + (dossier.get("dossier_id") or "FLT").split("-")[-1]),
        "dossier_id": dossier.get("dossier_id"),
        "generated_at": dossier.get("as_of_date", "") + "T00:00:00+08:00",
        "mode": dossier.get("mode", "L2"),
        "convergence": "CONVERGED" if result["summary"]["converged"] else "NOT_CONVERGED",
        "product_summary": {
            "product_id": product.get("product_id"),
            "product_name": product.get("product_name"),
            "registration_code": product.get("registration_code"),
            "product_type": product.get("product_type"),
            "manager_name": product.get("manager_name"),
            "issuer_name": product.get("issuer_name"),
            "report_date": product.get("report_date"),
            "net_assets": product.get("net_assets"),
            "disclosure_scope": product.get("disclosure_scope"),
            "identity_confidence": product.get("identity_confidence"),
        },
        "asset_allocation": allocation_rows,
        "category_assets": [{
            "category_id": c.get("category_id"),
            "category_name": c.get("category_name"),
            "category_type": c.get("category_type"),
            "amount": c.get("category_amount"),
            "ratio": c.get("category_ratio"),
            "lookthrough_status": c.get("lookthrough_status"),
            "disclosure_scope": c.get("disclosure_scope"),
            "overlap_status": c.get("overlap_status"),
            "included_asset_ids": c.get("included_asset_ids", []),
            "evidence_ids": [c.get("evidence_id")] if c.get("evidence_id") else [],
        } for c in dossier.get("category_assets", [])],
        "balance_sheet": balance_sheet(product),
        "look_through": look_through,
        "risk_findings": [{
            "risk_id": r.get("risk_id"),
            "category": r.get("category"),
            "title": r.get("title"),
            "confidence": r.get("confidence"),
            "exposure_amount": r.get("exposure_amount"),
            "exposure_ratio": r.get("exposure_ratio"),
            "evidence_ids": r.get("evidence_ids", []),
        } for r in dossier.get("risks", [])],
        "coverage": coverage,
        "verification_summary": result["summary"],
        "conclusions": conclusions,
        "limitations": limitations,
        "x_extensions": {
            "extension_version": (dossier.get("x_extensions") or {}).get("extension_version"),
            "coverage_layers": ((dossier.get("x_extensions") or {}).get("semantics") or {}).get("coverage_layers") or [],
            "exposure_basis": ((dossier.get("x_extensions") or {}).get("semantics") or {}).get("exposure_basis") or [],
            "residual_nodes": [{
                "asset_id": a.get("asset_id"),
                "node_type": a.get("node_type"),
                "amount": a.get("amount_normalized_cny") or a.get("amount"),
                "residual_semantics": (a.get("x_extensions") or {}).get("residual_semantics"),
                "register_id": (a.get("x_extensions") or {}).get("residual_register_id"),
                "derived_from": (a.get("x_extensions") or {}).get("derived_from"),
                "entity_status": (a.get("x_extensions") or {}).get("entity_status"),
            } for a in dossier.get("assets", [])
                if a.get("node_type") in ("RESIDUAL_AGGREGATE", "UNKNOWN_ISSUER_AGGREGATE")],
            "verification_modules": {
                "fact_anchor": "FACT-ANCHOR-03",
                "checks": "V01-V46",
            },
        },
        "evidence_index": [{
            "evidence_id": e.get("evidence_id"),
            "source_name": e.get("source_name"),
            "evidence_level": e.get("evidence_level"),
            "report_date": e.get("report_date"),
            "page_number": e.get("page_number"),
            "access_date": e.get("access_date"),
            "supports": e.get("supported_claim"),
        } for e in dossier.get("evidence", [])],
    }
