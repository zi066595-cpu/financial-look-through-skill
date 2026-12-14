# {{product_name}} 底层资产穿透报告（L2）

> 持仓日期：{{holding_date}} ｜ 净值日期：{{nav_as_of}} ｜ 资料发布：{{publication_date}} ｜ 资料取得：{{retrieval_date}}
> 档案：{{dossier_id}} ｜ 模式：L2 ｜ 验证：{{verification_summary}} ｜ 收敛：{{convergence}}

## A 产品概况

| 项 | 内容 |
|---|---|
| 产品名称 / 简称 | {{product_name}} / {{product_name_short}} |
| 登记编码 | {{registration_code}}（{{code_type}}） |
| 管理人 | {{manager_name}} |
| 发行机构 | {{issuer_name}} |
| 产品类型 / 策略 | {{product_type}} / {{fund_strategy}} |
| 风险等级 | {{risk_level_raw}}（标准：{{risk_level_standard}}） |
| 成立 / 到期 | {{inception_date}} / {{maturity_date}} |
| 运作方式 | {{operation_mode}} |
| 净资产 / 总资产 | {{net_assets}} / {{total_assets}} |
| 最新报告期 | {{report_date}}（发布：{{publication_date}}） |
| 披露范围 | {{disclosure_scope}} |
| 身份确认 | {{identity_confidence}} |

**投资策略摘要：** {{investment_strategy}}

## B 资产配置

| 类别 | 金额（亿元） | 占比 | 分母口径 | 状态 |
|---|---:|---:|---|---|
{{allocation_rows}}
| **合计** | **{{total_amount}}** | **{{total_ratio}}** | {{denominator_basis}} | — |

**校验：** {{sum_check}}；**披露范围说明：** {{scope_note}}

## C 底层资产穿透

### C.1 主要路径

```
{{path_tree}}
```

### C.2 最终发行人 / 债务人

| 主体 | 类型 | 行业属性 | 敞口（亿元） | 占比 | 状态 | 证据 |
|---|---|---|---:|---:|---|---|
{{terminal_table}}

### C.3 资管载体清单与未确认主体

<!-- CARRIER-SUMMARY: {{carrier_summary_json}} -->

| 编号 | 原始名称 | 管理人 | 法律形式 | 法律形式依据 | 载体类别 | 金额（元） | 占净资产 | 规则包 | 覆盖状态 |
|---|---|---|---|---|---:|---:|---|---|---|
{{carrier_rows}}

**统计：** 载体 {{carrier_total}} 个 ｜ 管理人 {{manager_total}} 家 ｜ 分类：{{carrier_category_summary}} ｜ 法律形式未确认 {{legal_form_unknown_count}} 个

> 载体总数必须等于逐项清单数量，分类合计必须等于总数；管理人数量不得当作载体数量。

{{unconfirmed_table}}

### C.4 资产关系图

见 `asset-graph.mmd`（Mermaid）；节点 {{node_count}}，边 {{edge_count}}，最大深度 {{max_depth}}。

## D 风险分析

{{risk_sections}}

### D.1 城投认定

| 维度 | 结论 | 证据 | 是否满足 |
|---|---|---|---|
{{chengtou_dimensions}}

### D.2 房地产认定

{{real_estate_dimensions}}

### D.3 集中度

- 单一主体最大：{{top1_name}} {{top1_ratio}}
- 前三大合计：{{top3_ratio}}
- 行业集中度：{{industry_top}}
- 区域集中度：{{region_top}}

## E 完整性与验证

| 指标 | 数值 |
|---|---:|
| 已识别比例 | {{identified_ratio}} |
| 已穿透比例 | {{penetrated_ratio}} |
| 无法穿透比例 | {{unpenetrable_ratio}} |
| 未披露比例 | {{undisclosed_ratio}} |
| 分母口径 | {{denominator_basis}}（{{total_accountable}} 元） |

**验证结果：** PASS {{pass}} / FAIL {{fail}} / PARTIAL {{partial}} / NOT_VERIFIABLE {{nv}} / CONFLICT {{conflict}}

**未通过项：** {{failed_items}}

**数据时效：** {{staleness}}

**能力缺口：** {{capability_gaps}}

## F 调查结论

{{conclusions}}

### 限制声明

{{limitations}}

## G 金融分析与风险传导（按需）

> 本节只在存在值得解释的结构事实时生成；没有证据时写“本次未执行金融分析（原因）”。

| 已确认事实 | 金融含义（AI 解释） | 风险传导 | 影响范围 | 未知条件 | 观察指标 |
|---|---|---|---|---|---|
{{analysis_rows}}

**传导链：** {{transmission_chains}}

## H 费用与条款（按需）

### H.1 费用

<!-- FEE-SUMMARY: {{fee_summary_json}} -->

**合同名义费率**

| 层级 | 费用项 | 费率 | 计费基数 | 计提频率 | 承担主体 | 状态 | 证据 |
|---|---|---|---:|---|---|---|---|
{{fee_rows}}

**费用口径分列**

| 口径 | 数值 | 期间/时点 | 状态 | 说明 |
|---|---:|---|---|---|
| 合同名义费率（分项） | {{contract_nominal_rate}} | {{fee_effective_date}} | {{contract_nominal_status}} | 不同基数不得相加 |
| 当前时点折算费率 | {{point_in_time_rate}} | {{point_in_time_date}} | {{point_in_time_status}} | 按当期份额结构折算，不是期间实际 |
| 期间实际费用金额 | {{period_actual_amount}} | {{fee_period}} | {{period_actual_amount_status}} | 需逐日/定期计提数据 |
| 期间实际费用率 | {{period_actual_ratio}} | {{fee_period}} | {{period_actual_ratio_status}} | 分母为期间平均净资产 |
| 全口径综合费用率 | {{total_expense_ratio}} | — | {{total_expense_ratio_status}} | 底层未知时 NOT_COMPUTABLE |

**分摊方式：** {{allocation_method}}（{{allocation_method_status}}）；**份额条件性负担：** {{class_conditional_burden}}

**收益率口径：** 已披露 {{disclosed_yield}}（{{yield_type}}，{{yield_period}}）；费后收益率不得再次扣费；费前还原标 ESTIMATED。

### H.2 条款

| 条款 | 原文要点 | 适用对象 | 状态 | 证据 |
|---|---|---|---|---|
{{term_rows}}

**说明书状态：** {{prospectus_status}}（{{prospectus_status_zh}}）；**检索记录：** {{retrieval_log_summary}}

## I 投资者决策问题（按需）

| 问题 | 是否适用 | 结论档位 | 结论 | 证据 |
|---|---|---|---|---|
{{investor_question_rows}}

---

## 附录 1：全部持仓

{{full_holdings_table}}

## 附录 2：证据索引

{{evidence_index}}

## 附录 3：数据文件

- `dossier.json`（事实源）
- `report.json`（机器视图）
- `evidence-register.csv`（证据台账）
- `asset-graph.mmd`（关系图）
- `SHA256SUMS.txt`（哈希清单）

> 本报告基于公开信息，不构成投资建议、评级或法律意见。报告期后事项未纳入。
