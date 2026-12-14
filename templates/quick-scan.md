# {{product_name}} 快速扫描（L1）

> 持仓日期：{{holding_date}} ｜ 净值日期：{{nav_as_of}} ｜ 资料发布：{{publication_date}} ｜ 档案：{{dossier_id}}
> 调查范围：{{investigation_scope}} ｜ 完成程度：{{investigation_completeness}} ｜ 披露边界：{{public_disclosure_boundary}}
> 证据等级：关键结论均为 E1/E2 ｜ 验证：{{verification_summary}}

## A 产品概况

| 项 | 内容 |
|---|---|
| 产品名称 | {{product_name}} |
| 登记编码 | {{registration_code}}（{{code_type}}） |
| 管理人 / 发行人 | {{manager_name}} / {{issuer_name}} |
| 产品类型 | {{product_type}} |
| 风险等级 | {{risk_level}} |
| 期限 | {{inception_date}} 至 {{maturity_date}} |
| 报告期 | {{report_date}}（披露范围：{{disclosure_scope}}） |
| 身份确认 | {{identity_confidence}} |

## B 资产配置

| 资产类别 | 金额（亿元） | 占比 | 分母 | 穿透状态 |
|---|---:|---:|---|---|
{{allocation_rows}}

**合计校验：** {{sum_check}}

## C 前十大与初步穿透

{{top10_table}}

未识别载体：{{carrier_list}}

## D 初步风险标记

{{risk_flags}}

## E 完整性与限制

- 覆盖率：已识别 {{identified_ratio}}，已穿透 {{penetrated_ratio}}，无法穿透 {{unpenetrable_ratio}}，未披露 {{undisclosed_ratio}}
- 验证：{{verification_counts}}
- 限制：{{limitations}}

## F 结论

{{conclusion}}

---

### 证据索引（前 10 条）

{{evidence_index}}

> 本报告仅为公开信息调查记录，不构成投资建议。详细持仓与全部证据见 `dossier.json`。
