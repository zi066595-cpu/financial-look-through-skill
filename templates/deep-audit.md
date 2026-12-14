# {{product_name}} 深度审计报告（L3）

> 报告期：{{report_date}} ｜ 基准日：{{as_of_date}} ｜ 档案：{{dossier_id}} ｜ 模式：L3
> 验证：{{verification_summary}} ｜ 收敛：{{convergence}} ｜ 抽样：{{sampling_note}}

## 0 审计范围与方法

- 审计对象：{{product_name}}（{{registration_code}}）
- 报告期覆盖：{{history_range}}
- 方法：多源交叉 + 全量前十大 + 30% 抽样 + 跨期比较 + 独立验证（V01–V16）
- 独立性声明：{{independence_note}}

## A 产品概况

（同 L2 A 段，另加历史报告清单）

| 报告期 | 来源 | 净资产 | 覆盖率 | 备注 |
|---|---|---:|---:|---|
{{history_table}}

## B 资产配置与跨期变化

{{allocation_table}}

### B.1 跨期变动

| 资产 | 上期 | 本期 | 变动 | 类型 |
|---|---:|---:|---:|---|
{{history_changes}}

## C 资产穿透

{{path_tree}}

### C.1 最终主体敞口

{{terminal_table}}

### C.2 多层嵌套与重复路径

{{multi_path_table}}

### C.3 关联方与交叉持有

{{related_party_table}}

## D 风险分析

{{risk_sections}}

### D.1 城投 / 房地产认定

{{classification_tables}}

### D.2 集中度与 HHI

| 指标 | 数值 | 参考区间 | 判断 |
|---|---:|---|---|
{{concentration_table}}

### D.3 流动性与期限

{{liquidity_table}}

## E 数据质量与验证

### E.1 覆盖率

{{coverage_table}}

### E.2 验证矩阵

| 检查项 | 结果 | 方法 | 证据 | 重算值 |
|---|---|---|---|---|
{{verification_matrix}}

### E.3 冲突登记

| 冲突 | 来源 A | 来源 B | 差异 | 处理 |
|---|---|---|---|---|
{{conflict_register}}

### E.4 三轮收敛记录

{{convergence_rounds}}

## F 审计结论

{{audit_conclusions}}

### 未解决问题

{{open_items}}

### 限制声明

{{limitations}}

---

## 附录

1. 全部持仓（{{holding_count}} 行）
2. 全部路径（{{path_count}} 条）
3. 证据索引（{{evidence_count}} 条，含哈希）
4. 抽样记录
5. `dossier.json` / `report.json` / `SHA256SUMS.txt`

> 审计结论仅基于所列报告期与公开证据；不构成投资建议。
