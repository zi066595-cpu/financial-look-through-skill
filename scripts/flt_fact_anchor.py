#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""原始披露事实锚定核验（v1.2.3 / FACT-ANCHOR-03）。

职责边界（见 references/fact-anchoring.md）：

- **程序承担**：读取原始归档文件、文本抽取、数字定位、算术比对、映射完整性。
- **程序不承担**：判断某笔资产"应该"是什么、发行人是谁、口径该怎么选。

本模块只回答一个问题：**生成器写进 dossier 的关键金融事实，能不能在它自己引用的
原始披露里被重新找到，并且落在正确的位置上。** 找不到、落在别处、数量级不符，
一律报 ERROR，不因为 dossier 内部字段自洽而放过。

设计要点：

1. 事实来源只有原始归档（`evidence.archive.file_path`），不读 `original_text`
   这类由生成器摘写的字段，避免"用生成器的摘要验证生成器的数字"。
2. 三重锚定：
   - 存在性：声明金额必须在原文里出现（支持千分位/无千分位/四舍五入到整数）。
   - 邻域绑定：金额出现位置的邻域内必须能找到该资产的名称或证券代码，
     否则说明这笔金额在原文里属于另一行。
   - 结构行比对：若原文可解析出逐笔行，则按行比对金额/数量/比例/代码；
     行合计必须与披露合计一致；披露了合计但没有对应资产的行判为漏项。
3. PDF 文本抽取依赖可选依赖 pypdf；不可用时如实返回 UNSUPPORTED，
   对应事实判 NOT_VERIFIABLE，绝不降级为 PASS。
"""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

try:  # 可选依赖，缺失时如实降级
    from pypdf import PdfReader  # type: ignore
    PDF_BACKEND = "pypdf"
except Exception:  # pragma: no cover
    PdfReader = None
    PDF_BACKEND = None

VERSION = "1.2.3"
MODULE = "FACT-ANCHOR-03"

# 金额/数量/比例基础模式
NUM = r"-?\d{1,3}(?:,\d{3})*(?:\.\d+)?|-?\d+(?:\.\d+)?"
AMT = r"\d{1,3}(?:,\d{3})*\.\d{2}"
PCT = r"\d{1,3}(?:\.\d+)?"
QTY = r"\d{1,3}(?:,\d{3})*(?:\.\d+)?"

# 逐笔行（中文季报常见形态：序号 名称，代码，市场，数量 股，金额 元，比例%）
ROW_EQUITY = re.compile(
    r"(?m)^\s*(\d{1,2})\s+([^\n，,]{2,80}?)\s*[，,]\s*([0-9A-Z]{4,12})\s*[，,]"
    r"[^\n]*?([\d,]+(?:\.\d+)?)\s*(?:股|份)\s*[，,]\s*(" + AMT + r")\s*元\s*[，,]\s*(" + PCT + r")\s*%"
)
# 债券/基金逐笔行（面值或市值，可能无“股”）
ROW_GENERIC = re.compile(
    r"(?m)^\s*(\d{1,2})\s+([^\n，,]{2,80}?)\s*[，,]\s*([0-9A-Z]{4,12})?\s*[，,]"
    r"[^\n]*?(" + AMT + r")\s*元\s*[，,]\s*(?:占[^\n]*?)?(" + PCT + r")\s*%"
)
# 标量：标签 + 金额
SCALAR = re.compile(
    r"([\u4e00-\u9fa5（）()A-Za-z·、\s]{2,28}?)\s*(?:为|是|[:：])?\s*(" + AMT + r")\s*元"
)
# 合计类
TOTAL_TOP10 = re.compile(r"前十大(?:股票)?合计(?!占)[^0-9%]{0,20}(" + AMT + r")(?!\s*%)")
TOTAL_TOP10_ALT = re.compile(r"(" + AMT + r")\s*元[；;，,]\s*(?:前十大合计|该行合计)")
EQUITY_TOTAL = re.compile(r"权益投资\s*[：:为]?\s*(" + AMT + r")")
FUND_INVEST = re.compile(r"基金投资\s*[：:为]?\s*(" + AMT + r")")
NAV = re.compile(r"期末基金资产净值\s*[：:为]?\s*(" + AMT + r")(?!\s*%)")
TOTAL_ASSETS = re.compile(r"(?<!占基金)(?<!占)总资产\s*[：:为]?\s*(" + AMT + r")(?!\s*%)")
TOTAL_LIAB = re.compile(r"总负债\s*[：:为]?\s*(" + AMT + r")")
CASH = re.compile(r"银行存款(?:和结算备付金合计)?\s*[：:为]?\s*(" + AMT + r")")


def _finding(code, message, target_type, target_id, location, severity="ERROR",
             claimed=None, original=None, difference=None, detail=None):
    item = {
        "code": code,
        "severity": severity,
        "message": message,
        "target_type": target_type,
        "target_id": target_id,
        "location": location,
        "check": "V42" if code.startswith("F048") else "V43",
    }
    if claimed is not None:
        item["claimed_value"] = claimed
    if original is not None:
        item["original_value"] = original
    if difference is not None:
        item["difference"] = difference
    if detail is not None:
        item["detail"] = detail
    return item


def _norm(text):
    text = unicodedata.normalize("NFKC", str(text or ""))
    return re.sub(r"\s+", "", text)


def _num(text):
    return float(str(text).replace(",", ""))


def amount_variants(value):
    """声明金额在原文里可能出现的写法。"""
    try:
        value = float(value)
    except (TypeError, ValueError):
        return []
    out = {"{:,.2f}".format(value), "{:.2f}".format(value)}
    if abs(value - round(value)) < 0.005:
        out.add("{:,.0f}".format(round(value)))
        out.add("{:d}".format(int(round(value))))
    return [v for v in out if v]


class EvidenceIndex:
    """原始证据文本索引：每份证据的原文、可解析行、标量与抽取状态。"""

    def __init__(self):
        self.texts = {}      # eid -> text
        self.status = {}     # eid -> {"source": TXT/PDF/UNSUPPORTED, "reason": ...}
        self.rows = {}       # eid -> [row dict]
        self.scalars = {}    # eid -> {label: value}
        self.totals = {}     # eid -> {"top10_total":..., "equity":..., ...}

    def text(self, eid):
        return self.texts.get(eid) or ""


def read_evidence(path):
    """读取原始归档文本。只认归档文件本身，不读生成器摘要字段。"""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in (".txt", ".csv", ".md", ".tsv"):
        for enc in ("utf-8", "utf-8-sig", "gb18030"):
            try:
                return path.read_text(encoding=enc), {"source": "TEXT", "reason": None}
            except UnicodeDecodeError:
                continue
        return "", {"source": "UNSUPPORTED", "reason": "DECODE_FAILED"}
    if suffix == ".pdf":
        if PdfReader is None:
            return "", {"source": "UNSUPPORTED", "reason": "PDF_BACKEND_UNAVAILABLE"}
        try:
            reader = PdfReader(str(path))
            chunks = []
            for page in reader.pages:
                try:
                    chunks.append(page.extract_text() or "")
                except Exception:
                    chunks.append("")
            text = "\n".join(chunks)
            if len(_norm(text)) < 50:
                return text, {"source": "UNSUPPORTED", "reason": "PDF_TEXT_EMPTY_OR_SCANNED"}
            return text, {"source": "PDF", "reason": None,
                          "pages": len(reader.pages), "backend": PDF_BACKEND}
        except Exception as exc:  # pragma: no cover
            return "", {"source": "UNSUPPORTED", "reason": "PDF_READ_ERROR:%s" % exc}
    return "", {"source": "UNSUPPORTED", "reason": "UNSUPPORTED_FORMAT:%s" % suffix}


def parse_rows(text):
    rows = []
    seen = set()
    for pattern, kind in ((ROW_EQUITY, "EQUITY"), (ROW_GENERIC, "GENERIC")):
        for m in pattern.finditer(text):
            rank = int(m.group(1))
            key = (rank, _norm(m.group(2))[:24])
            if key in seen:
                continue
            seen.add(key)
            if kind == "EQUITY":
                amount = _num(m.group(5))
                rows.append({
                    "kind": kind, "rank": rank,
                    "name": m.group(2).strip(), "code": m.group(3),
                    "quantity": _num(m.group(4)) if m.group(4) else None,
                    "amount": amount,
                    "ratio_pct": _num(m.group(6)),
                    "raw": m.group(0).strip(),
                    "span": [m.start(), m.end()],
                })
            else:
                amount = _num(m.group(4))
                rows.append({
                    "kind": kind, "rank": rank,
                    "name": m.group(2).strip(),
                    "code": (m.group(3) or "").strip() or None,
                    "quantity": None,
                    "amount": amount,
                    "ratio_pct": _num(m.group(5)),
                    "raw": m.group(0).strip(),
                    "span": [m.start(), m.end()],
                })
    rows.sort(key=lambda r: (r["rank"], r["span"][0]))
    return rows


def parse_totals(text):
    totals = {}

    def put(key, pattern):
        m = pattern.search(text)
        if m:
            value = _num(m.group(1))
            # 元级金额护栏：小于 1 万的命中视为比例/单价误读
            if value >= 10000:
                totals[key] = value

    put("top10_total", TOTAL_TOP10)
    put("equity_total", EQUITY_TOTAL)
    put("fund_investment", FUND_INVEST)
    put("nav", NAV)
    put("total_assets", TOTAL_ASSETS)
    put("total_liabilities", TOTAL_LIAB)
    put("cash", CASH)
    # 摘录体例中“前十大合计 = 27,134,343,205.05 元”一类写法
    if "top10_total" not in totals:
        m = re.search(r"前十大合计\s*=\s*(" + AMT + r")", text)
        if m:
            totals["top10_total"] = _num(m.group(1))
    return totals


def build_index(dossier, root):
    index = EvidenceIndex()
    root = Path(root) if root else None
    for ev in dossier.get("evidence", []) or []:
        eid = ev.get("evidence_id")
        archive = ev.get("archive") or {}
        rel = archive.get("file_path")
        if not eid or not rel:
            index.status[eid] = {"source": "UNSUPPORTED", "reason": "NO_ARCHIVE_PATH"}
            continue
        path = Path(rel)
        if root and not path.is_absolute():
            path = root / rel
        if not path.exists():
            index.status[eid] = {"source": "UNSUPPORTED", "reason": "ARCHIVE_FILE_MISSING"}
            continue
        text, status = read_evidence(path)
        index.texts[eid] = text
        index.status[eid] = status
        index.status[eid]["path"] = str(path)
        index.status[eid]["sha256_declared"] = archive.get("sha256")
        if status["source"] != "UNSUPPORTED":
            index.rows[eid] = parse_rows(text)
            index.totals[eid] = parse_totals(text)
    return index


_LATIN_STOP = {"ETF", "QDII", "FOF", "REIT", "LOF", "ABS", "ABN", "CORPORATION",
               "COMPANY", "LIMITED", "GROUP", "HOLDING", "HOLDINGS"}


def _code_of(asset):
    code = asset.get("canonical_key") or ""
    tail = str(code).split(":")[-1]
    return tail if re.fullmatch(r"[0-9A-Za-z.]{4,12}", tail or "") else None


def _name_tokens(asset):
    names = [asset.get("asset_name_raw") or "", asset.get("asset_name_standard") or ""]
    tokens = []
    for name in names:
        text = _norm(name)
        if not text:
            continue
        tokens.append(text)
        # 中英混排名称取中文前缀与英文全称
        cn = re.match(r"[\u4e00-\u9fa5]{2,}", text)
        if cn:
            tokens.append(cn.group(0))
        en = re.search(r"[A-Z][A-Z ,\.]{4,}", unicodedata.normalize("NFKC", name).upper())
        if en:
            latin = re.sub(r"\s+", "", en.group(0))
            if len(latin) >= 5 and latin not in _LATIN_STOP:
                tokens.append(latin)
    out = []
    for token in tokens:
        if token and token not in out:
            out.append(token)
    return out


def _neighborhood_has(text, amount_str, tokens, window=260):
    norm_text = text
    for needle in amount_variants_str(amount_str):
        start = 0
        while True:
            pos = norm_text.find(needle, start)
            if pos < 0:
                break
            start = pos + 1
            left = _norm(norm_text[max(0, pos - window):pos])
            right = _norm(norm_text[pos:pos + window])
            seg = left + "|" + right
            for token in tokens:
                if _norm(token) and _norm(token) in seg:
                    return True, pos
    return False, None


def amount_variants_str(value):
    variants = []
    try:
        value = float(value)
    except (TypeError, ValueError):
        return variants
    variants.append("{:,.2f}".format(value))
    variants.append("{:.2f}".format(value))
    if abs(value - round(value)) < 0.005:
        variants.append("{:,.0f}".format(round(value)))
    return variants


def _row_matches(row, asset, code):
    """代码优先、名称次之；不做短 token 的模糊包含匹配。"""
    if code and row.get("code") and str(row["code"]).lstrip("0") == str(code).lstrip("0"):
        return True
    row_name = _norm(row.get("name"))
    if not row_name:
        return False
    for token in _name_tokens(asset):
        token = _norm(token)
        if not token or len(token) < 2 or token in _LATIN_STOP:
            continue
        if token in row_name or (len(row_name) >= 2 and row_name in token):
            return True
    return False


def _best_row(asset, rows):
    """多行命中时取证据最强的一行：代码相等 > 命中 token 最长。"""
    code = _code_of(asset)
    if code:
        for row in rows:
            if row.get("code") and str(row["code"]).lstrip("0") == str(code).lstrip("0"):
                return row
    best, best_len = None, 0
    for row in rows:
        if not _row_matches(row, asset, code):
            continue
        row_name = _norm(row.get("name"))
        hit = max([len(_norm(t)) for t in _name_tokens(asset)
                   if _norm(t) and (_norm(t) in row_name or row_name in _norm(t))] or [0])
        if hit > best_len:
            best, best_len = row, hit
    return best


def reconcile(dossier, root=None, options=None):
    """逐笔事实锚定核验。返回 (findings, stats)。"""
    options = options or {}
    tol_amount = float(options.get("amount_tolerance", 0.02))
    tol_ratio_pp = float(options.get("ratio_tolerance_pp", 0.6))
    index = build_index(dossier, root)
    findings = []
    stats = {"evidence_read": [], "evidence_unsupported": [], "anchored_assets": 0,
             "unverifiable_assets": 0, "rows_extracted": 0, "checks": 0}

    for eid, status in index.status.items():
        entry = {"evidence_id": eid, "source": status.get("source"),
                 "reason": status.get("reason"), "path": status.get("path"),
                 "rows": len(index.rows.get(eid, [])),
                 "totals": index.totals.get(eid, {})}
        if status.get("source") == "UNSUPPORTED":
            stats["evidence_unsupported"].append(entry)
        else:
            stats["evidence_read"].append(entry)
        stats["rows_extracted"] += len(index.rows.get(eid, []))

    assets = dossier.get("assets", []) or []

    # ---------- 1. 逐笔锚定 ----------
    for asset in assets:
        aid = asset.get("asset_id", "?")
        eid = asset.get("source_evidence_id")
        amount = asset.get("amount_normalized_cny")
        if amount is None:
            amount = asset.get("amount")
        scope = (asset.get("disclosure_scope_detail") or asset.get("disclosure_scope") or "")
        itemized = scope in ("TOP_N_DETAIL", "FULL_PORTFOLIO", "PARTIAL_DETAIL") or \
            asset.get("disclosure_scope") in ("TOP10", "FULL_PORTFOLIO")
        if not itemized or amount in (None, 0):
            continue
        if not eid or eid not in index.texts:
            findings.append(_finding(
                "F048_EVIDENCE_UNREADABLE",
                "资产 %s 的原始证据不可读，逐笔金额无法锚定" % aid,
                "ASSET", aid, "source_evidence_id", severity="ERROR",
                detail={"evidence_id": eid}))
            stats["unverifiable_assets"] += 1
            continue
        status = index.status.get(eid, {})
        if status.get("source") == "UNSUPPORTED":
            findings.append(_finding(
                "F048_EVIDENCE_UNREADABLE",
                "证据 %s 无法抽取原文（%s），资产 %s 金额不可锚定" % (eid, status.get("reason"), aid),
                "ASSET", aid, eid, severity="ERROR",
                detail={"reason": status.get("reason")}))
            stats["unverifiable_assets"] += 1
            continue

        text = index.texts[eid]
        code = _code_of(asset)
        tokens = _name_tokens(asset)
        stats["checks"] += 1
        # 派生/残差值不要求字面出现在原文：AI 已登记推导式，由第 3 节复算
        # 「合计 − 逐笔」；把派生值当成披露值反而是语义错误。
        derived_ok = bool((asset.get("x_extensions") or {}).get("derived_from")) \
            and asset.get("extraction_method") == "CALCULATED" \
            and (asset.get("amount_detail") or {}).get("confidence_status") == "ESTIMATED_AMOUNT"
        if derived_ok:
            stats["anchored_assets"] += 1
            continue

        # 1a. 结构行比对（能解析出逐笔行时最强）
        row_hit = _best_row(asset, index.rows.get(eid, []))
        if row_hit:
            diff = abs(float(row_hit["amount"]) - float(amount))
            if diff > tol_amount:
                findings.append(_finding(
                    "F048_AMOUNT_ROW_MISMATCH",
                    "资产 %s 声明金额 %.2f 与原文逐笔行不一致：原文 %s 行 %.2f（差 %.2f）"
                    % (aid, float(amount), row_hit["name"], row_hit["amount"], diff),
                    "ASSET", aid, "page=%s/row=%d" % (asset.get("page_number"), row_hit["rank"]),
                    claimed=float(amount), original=float(row_hit["amount"]),
                    difference=round(float(amount) - float(row_hit["amount"]), 2),
                    detail={"raw_line": row_hit["raw"], "evidence_id": eid}))
            if row_hit.get("quantity") is not None:
                declared_qty = (asset.get("x_extensions") or {}).get("holding_quantity")
                if declared_qty is not None and abs(float(declared_qty) - float(row_hit["quantity"])) > 0.5:
                    findings.append(_finding(
                        "F048_QUANTITY_MISMATCH",
                        "资产 %s 持有数量 %.4f 与原文 %.4f 不一致" %
                        (aid, float(declared_qty), float(row_hit["quantity"])),
                        "ASSET", aid, "x_extensions.holding_quantity",
                        claimed=float(declared_qty), original=float(row_hit["quantity"]),
                        detail={"raw_line": row_hit["raw"], "evidence_id": eid}))
            if asset.get("ratio") is not None and row_hit.get("ratio_pct") is not None:
                declared_ratio_pp = float(asset["ratio"]) * 100
                if abs(declared_ratio_pp - float(row_hit["ratio_pct"])) > tol_ratio_pp:
                    findings.append(_finding(
                        "F048_RATIO_MISMATCH",
                        "资产 %s 比例 %.2f%% 与原文披露 %.2f%% 不一致（容差 %.1fpp）" %
                        (aid, declared_ratio_pp, float(row_hit["ratio_pct"]), tol_ratio_pp),
                        "ASSET", aid, "ratio",
                        claimed=round(declared_ratio_pp, 4), original=float(row_hit["ratio_pct"]),
                        detail={"raw_line": row_hit["raw"]}))
            stats["anchored_assets"] += 1
        else:
            # 1b. 存在性 + 邻域绑定（PDF 无行结构时的兜底）
            found_any = False
            bound = False
            for needle in amount_variants_str(amount):
                if needle in text:
                    found_any = True
                    ok, _pos = _neighborhood_has(text, amount, tokens)
                    bound = bound or ok
            if not found_any:
                findings.append(_finding(
                    "F048_AMOUNT_NOT_IN_ORIGINAL",
                    "资产 %s 声明金额 %.2f 在原始披露 %s 中找不到对应数字" %
                    (aid, float(amount), eid),
                    "ASSET", aid, "amount_normalized_cny", claimed=float(amount),
                    detail={"evidence_id": eid, "tried": amount_variants_str(amount)}))
                stats["unverifiable_assets"] += 1
            elif not bound:
                findings.append(_finding(
                    "F048_AMOUNT_NEIGHBORHOOD_MISMATCH",
                    "资产 %s 声明金额在原文出现，但邻域内找不到该资产名称/代码，疑为把别处金额分配给本资产"
                    % aid, "ASSET", aid, "amount_normalized_cny", claimed=float(amount),
                    detail={"evidence_id": eid, "tokens": tokens}))
                stats["unverifiable_assets"] += 1
            else:
                stats["anchored_assets"] += 1

        # 1c. 代码—名称绑定（同一行里代码与名称必须同时命中）
        if code and row_hit and row_hit.get("code") and str(row_hit["code"]).lstrip("0") != str(code).lstrip("0"):
            findings.append(_finding(
                "F048_SECURITY_CODE_MISMATCH",
                "资产 %s 声明代码 %s 与原文该名称对应代码 %s 不一致" %
                (aid, code, row_hit["code"]),
                "ASSET", aid, "canonical_key", claimed=str(code), original=str(row_hit["code"]),
                detail={"raw_line": row_hit["raw"]}))
        if code:
            two_way = [r for r in index.rows.get(eid, []) if r.get("code") and
                       str(r["code"]).lstrip("0") == str(code).lstrip("0")]
            if two_way and not any(_row_matches(r, asset, code) for r in two_way):
                findings.append(_finding(
                    "F048_SECURITY_CODE_MISMATCH",
                    "资产 %s 的代码 %s 在原文中对应另一名称 %s" %
                    (aid, code, two_way[0]["name"]), "ASSET", aid, "canonical_key",
                    claimed=_norm(asset.get("asset_name_raw")), original=two_way[0]["name"],
                    detail={"raw_line": two_way[0]["raw"]}))

        # 1d. 币种 / 报告期 / 金额来源属性
        ev = next((e for e in dossier.get("evidence", []) if e.get("evidence_id") == eid), {})
        asset_date = asset.get("report_date")
        ev_date = ev.get("report_date")
        if asset_date and ev_date and str(asset_date) != str(ev_date):
            findings.append(_finding(
                "F048_REPORT_DATE_MISMATCH",
                "资产 %s 报告期 %s 与原始证据报告期 %s 不一致" % (aid, asset_date, ev_date),
                "ASSET", aid, "report_date", claimed=str(asset_date), original=str(ev_date)))
        detail = asset.get("amount_detail") or {}
        if detail.get("confidence_status") == "CONFIRMED_AMOUNT" and \
                detail.get("calculation_method") not in (None, "", "DIRECT_DISCLOSURE") and \
                asset.get("disclosure_scope") in ("PARTIAL", "AGGREGATED", "CATEGORY_LEVEL"):
            findings.append(_finding(
                "F048_CLAIMED_DISCLOSED_BUT_DERIVED",
                "资产 %s 由 %s 派生却标为已确认金额" % (aid, detail.get("calculation_method")),
                "ASSET", aid, "amount_detail.confidence_status",
                claimed="CONFIRMED_AMOUNT", original="DERIVED",
                detail={"calculation_method": detail.get("calculation_method")}))
        if str(asset.get("currency") or "CNY").upper() != "CNY" and "元" in text and "外币" not in text:
            findings.append(_finding(
                "F048_CURRENCY_MISMATCH",
                "资产 %s 币种声明 %s，原文以人民币元披露" % (aid, asset.get("currency")),
                "ASSET", aid, "currency", claimed=str(asset.get("currency")), original="CNY"))

    # ---------- 1e. 发行人—资产绑定（主体错配） ----------
    entities = {e.get("entity_id"): e for e in dossier.get("entities", []) or []}
    for asset in assets:
        aid = asset.get("asset_id", "?")
        eid_issuer = asset.get("issuer_entity_id")
        if not eid_issuer:
            continue
        entity = entities.get(eid_issuer)
        if not entity:
            findings.append(_finding(
                "F048_ISSUER_ENTITY_UNKNOWN",
                "资产 %s 指向不存在的发行人实体 %s" % (aid, eid_issuer),
                "ASSET", aid, "issuer_entity_id", claimed=str(eid_issuer)))
            continue
        entity_name = _norm(entity.get("name") or entity.get("short_name"))
        asset_name = _norm(asset.get("issuer_name") or asset.get("asset_name_standard"))
        if entity_name and asset_name and entity_name not in asset_name and asset_name not in entity_name:
            findings.append(_finding(
                "F048_ISSUER_ASSET_MISMATCH",
                "资产 %s（发行人声明 %s）指向的实体名称为 %s，主体被错误关联" %
                (aid, asset.get("issuer_name") or asset.get("asset_name_standard"),
                 entity.get("name")),
                "ASSET", aid, "issuer_entity_id",
                claimed=str(asset.get("issuer_name") or asset.get("asset_name_standard")),
                original=str(entity.get("name"))))
        # 同一实体被多个不同名称的资产共用，且代码不同 -> 疑似同主体多路径或错配
        owners = [(a.get("asset_id"), _norm(a.get("asset_name_raw")))
                  for a in assets if a.get("issuer_entity_id") == eid_issuer]
        distinct = {n for _, n in owners}
        if len(distinct) > 1 and not asset.get("multi_path_group_id"):
            findings.append(_finding(
                "F048_ISSUER_SHARED_WITHOUT_MULTIPATH",
                "实体 %s 被 %d 个不同披露名称的资产共用且未登记多路径组：%s" %
                (eid_issuer, len(owners), sorted(distinct)[:4]),
                "ENTITY", eid_issuer, "multi_path_group_id", severity="WARN"))

    # ---------- 2. 漏项：原文逐笔行没有被任何资产覆盖 ----------
    covered = {}
    for asset in assets:
        eid = asset.get("source_evidence_id")
        code = _code_of(asset)
        for row in index.rows.get(eid, []):
            if _row_matches(row, asset, code):
                covered[(eid, row["rank"], _norm(row["name"])[:24])] = asset.get("asset_id")
    for eid, rows in index.rows.items():
        if eid not in {a.get("source_evidence_id") for a in assets}:
            continue
        for row in rows:
            key = (eid, row["rank"], _norm(row["name"])[:24])
            if key not in covered:
                findings.append(_finding(
                    "F048_ROW_OMITTED",
                    "原文逐笔行未进入 dossier：%s 第 %d 行「%s」%.2f 元" %
                    (eid, row["rank"], row["name"], row["amount"]),
                    "ASSET", "MISSING", "evidence=%s/rank=%d" % (eid, row["rank"]),
                    original=float(row["amount"]), detail={"raw_line": row["raw"]}))

    # ---------- 3. 合计与残差 ----------
    for eid, totals in index.totals.items():
        rows = index.rows.get(eid, [])
        equity_rows = [r for r in rows if r.get("kind") == "EQUITY"]
        if totals.get("top10_total") and len(equity_rows) >= 3:
            row_sum = sum(r["amount"] for r in equity_rows if r["amount"])
            diff = abs(row_sum - totals["top10_total"])
            if diff > 1.0:
                findings.append(_finding(
                    "F048_AGGREGATE_MISMATCH",
                    "证据 %s 逐笔行合计 %.2f 与披露前十大合计 %.2f 不一致（差 %.2f）" %
                    (eid, row_sum, totals["top10_total"], diff),
                    "COVERAGE", eid, "top10_total",
                    claimed=round(row_sum, 2), original=totals["top10_total"],
                    difference=round(row_sum - totals["top10_total"], 2)))
        if totals.get("top10_total") and totals.get("equity_total"):
            residual = totals["equity_total"] - totals["top10_total"]
            for asset in assets:
                if asset.get("source_evidence_id") != eid:
                    continue
                if (asset.get("x_extensions") or {}).get("residual_semantics") or \
                        "RESIDUAL" in str(asset.get("canonical_key") or "") or \
                        _norm(asset.get("asset_name_raw")) in ("权益投资",):
                    declared = asset.get("amount_normalized_cny") or asset.get("amount")
                    if declared is not None and abs(float(declared) - residual) > 1.0:
                        findings.append(_finding(
                            "F048_RESIDUAL_MISMATCH",
                            "残差资产 %s 声明 %.2f，按原文「权益投资 - 前十大合计」应为 %.2f" %
                            (asset.get("asset_id"), float(declared), residual),
                            "ASSET", asset.get("asset_id", "?"), "amount_normalized_cny",
                            claimed=float(declared), original=round(residual, 2),
                            difference=round(float(declared) - residual, 2)))

    # ---------- 4. 声明口径：估算不得写成已披露 ----------
    for asset in assets:
        ext = asset.get("x_extensions") or {}
        detail = asset.get("amount_detail") or {}
        if ext.get("residual_semantics") and detail.get("confidence_status") == "CONFIRMED_AMOUNT":
            findings.append(_finding(
                "F048_ESTIMATED_AS_CONFIRMED",
                "残差/派生资产 %s 标记为已确认金额，属把估算写成披露值" % asset.get("asset_id"),
                "ASSET", asset.get("asset_id", "?"), "amount_detail.confidence_status",
                claimed="CONFIRMED_AMOUNT", original="ESTIMATED_AMOUNT"))

    result = "FAIL" if any(f["severity"] == "ERROR" for f in findings) else (
        "PARTIAL" if findings else "PASS")
    if stats["anchored_assets"] == 0 and stats["unverifiable_assets"] > 0:
        result = "NOT_VERIFIABLE"
    return findings, stats, result, index


def reconcile_register(dossier):
    """V43：`semantics.fact_comparison` 登记表与原始锚定结论的一致性。

    登记表由 AI 写（左值/右值/口径/证据），程序只检查：
    至少覆盖全部逐笔资产；不得在锚定已发现差异时仍登记 MATCH；
    MATCH 必须六项口径全一致且有容差依据。
    """
    findings = []
    ext = dossier.get("x_extensions") or {}
    semantics = ext.get("semantics") or {}
    register = semantics.get("fact_comparison") or []
    itemized = [a for a in dossier.get("assets", []) or []
                if (a.get("disclosure_scope_detail") == "TOP_N_DETAIL")
                or a.get("disclosure_scope") == "TOP10"]
    register_by_target = {}
    for item in register:
        tid = item.get("target_asset_id") or item.get("left_source_id") or item.get("comparison_id")
        register_by_target[tid] = item
    for asset in itemized:
        aid = asset.get("asset_id")
        if aid not in register_by_target and not any(
                aid in str(v.get("left_source_id") or "") + str(v.get("right_source_id") or "")
                for v in register):
            findings.append(_finding(
                "F049_FACT_COMPARISON_MISSING",
                "逐笔资产 %s 未登记原始披露—报告事实比对记录" % aid,
                "ASSET", aid, "x_extensions.semantics.fact_comparison"))
    for item in register:
        if item.get("result") == "MATCH":
            criteria = item.get("criteria") or {}
            missing = [k for k, v in criteria.items() if v is not True]
            if missing or not item.get("tolerance") or not item.get("tolerance_basis"):
                findings.append(_finding(
                    "F049_MATCH_CRITERIA",
                    "比对 %s 声明 MATCH 但口径未全部一致或缺容差依据" %
                    item.get("comparison_id"), "DOSSIER",
                    item.get("comparison_id", "?"), "fact_comparison",
                    detail={"failed_criteria": missing}))
        if item.get("result") == "MISMATCH" and not (
                item.get("difference") or item.get("mismatch_reason")):
            findings.append(_finding(
                "F049_MISMATCH_WITHOUT_DIFF",
                "比对 %s 声明 MISMATCH 却未给出差异或原因" % item.get("comparison_id"),
                "DOSSIER", item.get("comparison_id", "?"), "fact_comparison"))
    result = "FAIL" if any(f["severity"] == "ERROR" for f in findings) else (
        "PARTIAL" if findings else "PASS")
    return findings, result


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description="FLT 原始披露事实锚定核验（V42/V43）")
    parser.add_argument("--dossier", required=True)
    parser.add_argument("--root", help="证据归档根目录")
    parser.add_argument("--out", help="结果 JSON")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    dossier = json.loads(Path(args.dossier).read_text(encoding="utf-8"))
    findings, stats, result, index = reconcile(dossier, args.root)
    reg_findings, reg_result = reconcile_register(dossier)
    payload = {
        "module": MODULE, "version": VERSION, "pdf_backend": PDF_BACKEND,
        "dossier_id": dossier.get("dossier_id"),
        "v42": {"result": result, "findings": findings, "stats": stats},
        "v43": {"result": reg_result, "findings": reg_findings},
    }
    if args.out:
        Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=1),
                                  encoding="utf-8")
    if not args.quiet:
        print("V42 事实锚定：%s（锚定 %d 笔 / 不可锚定 %d 笔 / 解析行 %d）" % (
            result, stats["anchored_assets"], stats["unverifiable_assets"],
            stats["rows_extracted"]))
        for f in findings[:20]:
            print("  [%s] %s" % (f["code"], f["message"]))
        print("V43 比对登记：%s" % reg_result)
        for f in reg_findings[:10]:
            print("  [%s] %s" % (f["code"], f["message"]))
    return 0 if result in ("PASS",) and reg_result in ("PASS", "NOT_APPLICABLE") else 1


if __name__ == "__main__":
    raise SystemExit(main())
