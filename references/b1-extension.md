# B+1 金融语义兼容扩展（v1.2.2 / B1-COMPAT-02）

上级：`SKILL.md` §7.8–§7.10 ｜ 校验器：`scripts/validate_b1_extensions.py` ｜ 测试：`tests/run_b1_tests.py`

## 1. 边界

- 只扩展 `x_extensions`，不新增核心 Schema 正式字段，不升级 Schema 至 v1.3。
- 旧档案没有扩展即为 `LEGACY_COMPATIBLE`，不视为错误，不强制补齐；新档案必须写 `extension_version=B+1`。
- 扩展字段是 AI 判断结果的落盘位置，不是程序判断入口。校验器只做结构、枚举、证据引用和语义自洽检查，不生成金融结论。
- 历史 `category_asset.overlap_status`、`coverage.residual_semantics`、`product_type_l1/l2` 原值保留；扩展层只补充，不覆盖。

## 2. 顶层结构

```json
{
  "x_extensions": {
    "extension_version": "B+1",
    "investigation": {},
    "semantics": {
      "overlap_register": [],
      "residual_register": [],
      "fact_comparison": [],
      "taxonomy": {}
    },
    "verification_context": {},
    "verification_findings": []
  }
}
```

## 3. SC-09 调查深度

`investigation` 必填：`task_type`、`investigation_level`、`level_basis`、`requested_scope`、`investigation_plan`、`completed_scope`、`unresolved_items`、`unresolved_reasons`。

- `investigation_level` 只允许 `L1/L2/L3`；`PRODUCT_TAXONOMY_LEVEL`、`PLATFORM_VERIFICATION_LEVEL` 是独立概念，不得共用 L1/L2/L3。
- `L3` 只能对应 `DEEP_AUDIT` 或 `DOSSIER_REVIEW`。
- 每个 `unresolved_items` 必须有对应 `unresolved_reasons`，并同时登记进 `gaps[]`。

## 4. SC-01 披露重叠

`semantics.overlap_register[]`：

```json
{
  "register_id": "OVL-0001",
  "target_id": "CAT-0001",
  "overlap_status": "OVERLAP_UNRESOLVED",
  "counted": false,
  "allocated_to": [],
  "amount_value": 123.45,
  "currency": "CNY",
  "accounting_basis": "MARKET_VALUE",
  "basis": "类别汇总与逐笔明细范围无法确认",
  "evidence_ids": ["EV-0001"]
}
```

`OVERLAP_UNRESOLVED` 不得 `counted=true`、不得 `allocated_to` 非空。`SUSPECTED_OVERLAP` 未解决前同样不得计入。只有 `CONFIRMED_OVERLAP` 且有 `resolution_basis` 才可决定扣除或计入。

## 5. SC-02 披露残差

`semantics.residual_register[]`：

```json
{
  "register_id": "RES-0001",
  "target_id": "COVERAGE",
  "residual_status": "UNALLOCATED_DISCLOSURE_RESIDUAL",
  "amount_value": 175000000.0,
  "currency": "CNY",
  "amount_status": "UNALLOCATED",
  "confidence_status": "ESTIMATED_AMOUNT",
  "allocated_to": [],
  "accounting_basis": "FACE_VALUE_VS_MARKET_VALUE",
  "calculation": "披露总额 - 已识别逐项合计",
  "basis": "差额存在但无法精确分配",
  "evidence_ids": ["EV-0002", "EV-0004"]
}
```

`UNALLOCATED_DISCLOSURE_RESIDUAL` 不得分配给已知资产或主体，不得标 `CONFIRMED_AMOUNT`。确实无法量化时 `amount_value=null` 且 `confidence_status=UNQUANTIFIED_AMOUNT`。

## 6. SC-03 事实比对

`semantics.fact_comparison[]` 必须同时记录左右两侧的 `value/source_id/evidence_ids` 与 `currency/amount_unit/accounting_basis/valuation_date/disclosure_scope/as_of_date`，以及 `criteria`：

```json
{
  "comparison_id": "CMP-0001",
  "fact_type": "HOLDING_AMOUNT",
  "result": "MATCH",
  "criteria": {
    "same_fact_type": true,
    "same_period": true,
    "same_currency": true,
    "same_unit": true,
    "same_accounting_basis": true,
    "same_valuation_date": true
  },
  "tolerance": 0.5,
  "tolerance_basis": "金额四舍五入到 0.01 元",
  "basis": "同一报告期、同一估值口径",
  "evidence_ids": ["EV-0001", "EV-0002"]
}
```

- `MATCH`：六项口径全部一致，且有容差/容差依据；不得只因数字相同判 MATCH。
- `MISMATCH`：必须有 `difference` 或 `mismatch_reason`。
- `UNCOMPARABLE`：必须有 `uncomparable_reason`，且至少一项 criteria=false。

## 7. SC-04～SC-07 生成器/验证器归因

`verification_context` 记录生成器与验证器身份、同模型/同会话、是否重读原文、检查数量、隔离等级；`verification_findings[]` 记录四类结果：

| code | 含义 | 最低要求 |
|---|---|---|
| `GENERATOR_ERROR` | 生成器事实/计算/推理错误 | 验证器重读原文（`original_evidence_read=true`） |
| `GENERATOR_OMISSION` | 生成器漏项 | 验证器给出漏项证据与检查范围 |
| `VERIFIER_ERROR` | 验证器自身错误 | 记录 `verifier_scope`，不能只报生成器错 |
| `VERIFIER_OMISSION` | 验证器漏检 | 记录 `expected_checks/actual_checks` 差额 |

隔离等级：

- `SAME_CONTEXT_SELF_CHECK`
- `FRESH_CONTEXT_RECHECK`
- `INDEPENDENT_MODEL_VERIFICATION`
- `INDEPENDENT_AGENT_VERIFICATION`
- `HUMAN_EXPERT_REVIEW`

`independent_agent=true` 必须同时满足 `isolation_level=INDEPENDENT_AGENT_VERIFICATION` 且 `isolation_evidence` 非空；`same_session=true` 时不得声明独立 Agent。`verifier_version` 不是独立验证证明。

## 8. SC-08 资产证券化分类

`semantics.taxonomy` 只在遇到资产证券化结构时写入：

```json
{
  "extension_id": "ASSET_SECURITIZATION",
  "l1": "ASSET_SECURITIZATION",
  "l2_values": ["ABS", "ABN", "OTHER_ASSET_SECURITIZATION"],
  "jurisdiction": "CN",
  "legal_form_basis": "交易所资产支持专项计划 / 银行间 ABN",
  "economic_substance_basis": "基础资产现金流分层偿付",
  "rule_pack": "ABS_RULES",
  "historical_compatibility": "历史 STRUCTURED_PRODUCT 原值保留，不自动改写"
}
```

一级分类表达“资产证券化”法律/经济大类，二级区分 `ABS`（交易所/银行间资产支持证券）与 `ABN`（银行间资产支持票据）；不得把所有结构化产品强制塞进同一类。历史记录中的 `STRUCTURED_PRODUCT` 保持不变。

## 9. 校验命令

```bash
python scripts/validate_b1_extensions.py --dossier dossier.json --out b1_validation.json
python scripts/validate_b1_extensions.py --dossier dossier.json --require --out b1_validation.json
```

退出码 1 表示存在 ERROR；`--require` 用于新档案验收，历史档案复核不要加。校验通过不等于金融结论正确，只证明扩展结构与语义约束没有自相矛盾。

## 10. v1.2.3 追加登记（FACT-ANCHOR-03）

以下命名空间沿用 B+1 机制追加，不新增核心 Schema 正式字段：

### 10.1 `semantics.coverage_layers[]`

必填：`layer_id`（`L1_PRODUCT_ASSETS` / `L2_UNDERLYING_DISCLOSURE` / `L3_ISSUER_IDENTIFICATION` / `L4_ECONOMIC_EXPOSURE`）、`statistics_level`、`numerator_definition`、`denominator_definition`、`denominator_basis`、`amount_basis`、`as_of_date`、`ratio_status`、`overlap_declared`。

- `ratio_status ∈ {COMPUTED, PARTIAL_COMPUTED, QUALITATIVE_ONLY, NOT_QUANTIFIABLE}`。
- 前两类必须给 `numerator`/`denominator` 且 `ratio` 可复算；后两类 **不得**填数值 `ratio`，必须给 `not_quantifiable_reasons`。
- `overlap_declared=true` 时必须给 `overlap_with`，声明与哪一层重叠、如何只计量一次。
- `unresolved_items` 非空时不得报 100%。

### 10.2 `semantics.exposure_basis[]`

必填：`basis_id`、`factor`、`factor_type`、`numerator_value`、`denominator_value`、`denominator_basis`、`result_confidence_status`。

- `factor_type ∈ {ACTUAL_OWNERSHIP_SHARE, NAV_BASIS_ESTIMATE, TOTAL_ASSET_ALLOCATION, MODEL_ESTIMATE}`。
- `semantic_label` 不得在 `denominator_basis=TARGET_TOTAL_ASSETS` 时取 `ACTUAL_OWNERSHIP`/`CONFIRMED_SHARE`。
- `TOTAL_ASSET_ALLOCATION` 必须写 `limits`（至少说明"不代表实际风险承担比例"）。
- `alternative_estimates[]` 用于记录不同口径的对照估算（例如净值口径），不得只保留一个更有利的系数。

### 10.3 `node_type` 追加取值

`RESIDUAL_AGGREGATE`（金额可算、发行人未披露的汇总残差）、`UNKNOWN_ISSUER_AGGREGATE`（未知发行人资产汇总）。

- 不得填 `issuer_name` / `issuer_entity_id`。
- 必须有 `x_extensions.residual_register_id`（指向 `semantics.residual_register[]`）与 `x_extensions.derived_from`。
- 不得作为 `ISSUED_BY` / `OWED_BY` / `GUARANTEED_BY` 的目标端。
- 历史 `ENTITY` 原值不自动改写；整改时显式记录迁移依据。

### 10.4 资产级锚定字段

- `x_extensions.holding_quantity` / `holding_quantity_unit` / `holding_quantity_source`：逐笔股数或份额，用于发现数量篡改。
- `x_extensions.allocation_basis_id`：指向 `exposure_basis[]` 的系数，说明该资产的联接层敞口是估算。
- `x_extensions.feeder_level_exposure_status = ESTIMATED_ONLY`：该资产自身披露金额是确认的，但其对母产品的敞口贡献只是估算。
