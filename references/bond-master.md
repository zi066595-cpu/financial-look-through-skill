# 债券主档映射（bond-master v1.2.0）

版本 1.2.1 ｜ 适用：`bond_masters[]`、V19、F025 ｜ 上级：`DESIGN.md`

## 1. 目的

把“债券代码/简称”映射到唯一发行人，解决债券发行人识别。主档只证明身份，不证明风险属性。

## 2. 字段

`bond_id`、`bond_code`、`bond_short_name`、`bond_full_name`、`issuer_id`、`issuer_name`、`issuer_type`、`exchange`、`market`、`issue_date`、`maturity_date`、`bond_type`、`source_id`、`evidence_id`、`mapping_status`、`verification_date`。

## 3. 官方来源

优先：

1. 交易所官方债券资料/上市公告；
2. 中国债券信息网；
3. 中债登公开资料；
4. 上海清算所公开资料；
5. 债券募集说明书；
6. 其他可验证的正式披露。

符合条件的官方主档/上市流通公告可作为代码、简称、发行人映射的 E2 等价证据。

## 4. 证据边界

主档不能单独证明：

- 发行人属于城投平台；
- 发行人具有房地产风险；
- 发行人存在违约风险；
- 发行人具有地方政府信用支持。

上述结论必须分别取得 `ISSUER_ANALYSIS_RULES` 下的主体分类/风险证据。

## 5. 映射状态

`UNIQUE`、`MULTIPLE_CANDIDATES`、`CODE_CONFLICT`、`NAME_CHANGED`、`ISSUER_RENAMED`、`HISTORICAL_ISSUER`、`UNAVAILABLE`。

- `UNIQUE` 才能作为确认主档。
- 多候选、代码冲突、不可确认不得输出 CONFIRMED。
- 发行人更名必须保留历史名称与更名证据。
- 历史债券必须区分“历史发行人”和“当前主体”。

## 6. 匹配规则

1. 代码精确匹配优先；简称只作线索。
2. 简称相似不得直接确认；必须代码或官方文件唯一对应。
3. 同名不同代码视为不同债券。
4. 同代码不同发行人 → `CODE_CONFLICT`。
5. 名称变更不改变 `bond_id`；保留新旧名称。
6. OCR 代码必须用校验位/官方查询复核。

## 7. 与资产/风险关系

- `assets[].bond_master_id` 指向主档；债券资产必须有主档或明确 `UNAVAILABLE`。
- 债券资产 `issuer_sector` 只能来自 `ISSUER_ANALYSIS_RULES` 证据，不得从主档复制。
- 债券主档不得写入 `risk_flags` 作为结论。

## 8. 验证 V19 / F025

检查：

- 债券资产是否有主档；
- 代码、简称、发行人是否一致；
- 是否唯一映射；
- 是否仅凭简称模糊匹配；
- 主档是否携带风险属性；
- 更名是否有证据；
- 同代码是否多发行人。

不通过 → F025 ERROR。

## 9. 失败处理

| 情况 | 处理 |
|---|---|
| 官方主档不可访问 | `UNAVAILABLE`，记录 URL/时间/错误 |
| 搜索无结果 | `NO_RESULT`，不是“不存在” |
| 多候选 | `MULTIPLE_CANDIDATES`，不得二选一 |
| 简称相似 | 继续用代码核验，不得确认 |
| 发行人更名 | 保留历史与当前，附证据 |

## 10. 示例

```json
{
  "bond_id": "BM-001",
  "bond_code": "102400001",
  "bond_short_name": "24XXMTN001",
  "issuer_id": "ISS-001",
  "issuer_name": "XX市城市建设投资集团有限公司",
  "issuer_type": "LOCAL_SOE",
  "mapping_status": "UNIQUE",
  "source_id": "SRC-003",
  "evidence_id": "EV-0007",
  "verification_date": "2026-12-12"
}
```

发行人是否为城投平台，需另附主体分类证据；不得由名称“城投”直接推定。
