# 调查深度与任务类型（investigation-modes v1.2.2）

上级：`SKILL.md` §4 ｜ 关联：`DESIGN.md` §0-C、`references/verification-protocol.md`

## 1. 两个正交维度

- `INVESTIGATION_LEVEL`：调查做到多深。只有它可以简称 L1/L2/L3。
- `TASK_TYPE`：用户这次要什么。它决定交付物，不决定证据标准。

| TASK_TYPE | 默认 LEVEL | 必需动作 | 交付物 | 明确禁止 |
|---|---|---|---|---|
| `FACT_LOOKUP` | L1 | 找到原始来源、给出证据 ID 与日期 | 结论 + 来源（可不建 dossier） | 声称已穿透；用记忆代替检索 |
| `QUICK_SCAN` | L1 | 身份、最新报告、资产配置、前十大、明显风险、未穿透清单 | L1 报告 | 把 L1 结果写成“完整穿透” |
| `FULL_LOOKTHROUGH` | L2 | 递归逐层识别、金额核算、证据绑定、结果复核、五分区 | 标准档案 | 省略五分区；默认 100% 穿透 |
| `DEEP_AUDIT` | L3 | 在 L2 上增加多源交叉、跨期、关联方、集中度、独立验证 | 完整档案 + 审计附卷 | 用同会话自检冒充独立验证 |
| `DOSSIER_REVIEW` | L3 | 重新读取可用原始资料，再比对档案结论 | 复核报告（差异 + 结论） | 只检查 dossier/JSON 自洽 |

## 2. 选择规则

1. 用户明确要求“完整穿透/逐层追到底” → 至少 L2；要求“审计/复核/交叉验证” → L3。
2. 用户只要一个事实（某 ETF 持仓、某债券发行人）→ `FACT_LOOKUP`，但来源与日期不能省。
3. 用户给的是已有档案 → `DOSSIER_REVIEW`，不得直接沿用档案结论。
4. 任务复杂度可以上调深度，不得以“时间紧”为由下调证据标准。

## 3. 落盘（B+1 兼容扩展）

```json
"x_extensions": {
  "extension_version": "B+1",
  "investigation": {
    "task_type": "FULL_LOOKTHROUGH",
    "investigation_level": "L2",
    "level_basis": "用户要求完整穿透",
    "investigation_scope": "L2",
    "investigation_completeness": "PARTIAL",
    "public_disclosure_boundary": "REACHED",
    "requested_scope": ["身份", "全组合持仓", "嵌套载体", "发行人", "五分区"],
    "investigation_plan": ["锁身份", "写检索计划", "读原始披露", "逐层穿透"],
    "completed_scope": ["身份", "全组合持仓", "嵌套载体"],
    "unresolved_items": ["第二层信托的债务人未披露"],
    "unresolved_reasons": ["公开资料未披露，已登记 GAP-0004"]
  }
}
```

未完成项必须同时进 `gaps[]`；只在报告中解释不算完成登记。旧字段 `level/planned_scope/actual_scope/unfinished_items/unfinished_reasons` 只作历史兼容读取，新档案不得继续写入。

## 4. 深度不是质量结论

`L3` 表示做过哪些检查，不表示结论正确；`L1` 也不是“低质量”的同义词。报告必须写“做了什么、没做什么”，不得用等级替代证据。

**范围与完成度分离（v1.2.4）：** `INVESTIGATION_LEVEL` 只回答“计划做到哪一层”；`INVESTIGATION_COMPLETENESS` 回答“实际完成多少”；两者必须同时落盘。详见 `references/coverage-semantics.md`。
