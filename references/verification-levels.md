# 验证方式分类与独立性边界（verification-levels）

版本 1.2.4 ｜ 适用：`verification.json`、报告 E 段、验收报告 ｜ 上级：`SKILL.md` §7.9、§7.17、§11

## 1. 独立性等级（既有）

| 机器值 | 中文 | 判定 |
|---|---|---|
| `SAME_CONTEXT_SELF_CHECK` | 同一会话自检 | 同一会话、同一上下文 |
| `FRESH_CONTEXT_RECHECK` | 新上下文复核 | 新上下文、同一模型、重读原文 |
| `INDEPENDENT_MODEL_VERIFICATION` | 不同模型复核 | 不同模型 |
| `INDEPENDENT_AGENT_VERIFICATION` | 独立 Agent 验证 | 独立任务上下文与权限 |
| `HUMAN_EXPERT_REVIEW` | 专家复核 | 人工专家 |

## 2. 验证方式分类（v1.2.4 新增，记录在 `x_extensions`）

| 机器值 | 中文 | 实际做什么 | 能证明 | 不能证明 |
|---|---|---|---|---|
| `SAME_CONTEXT_SELF_CHECK` | 同一会话自检 | 同一会话复核字段/算术 | 字段自洽、明显笔误 | 独立复核、独立模型 |
| `INDEPENDENT_PROGRAM_RECHECK` | 独立程序重新计算 | 用独立脚本重算金额/比例/合计/覆盖率 | 数值可复算、公式一致 | 语义判断、主体认定正确 |
| `INDEPENDENT_SOURCE_CROSSCHECK` | 独立来源交叉核验 | 用另一官方来源核对同一事实 | 披露事实一致 | 计算正确、分类正确 |
| `FRESH_CONTEXT_RECHECK` | 新上下文复核 | 同模型在新上下文重读原文 | 同模型可重复 | 不同模型独立 |
| `INDEPENDENT_MODEL_VERIFICATION` | 不同模型复核 | 另一模型独立判断 | 模型间一致性 | 人工专家判断 |
| `INDEPENDENT_ENVIRONMENT_RECHECK` | 不同执行环境复核 | 另一平台/环境重跑 | 环境可重复、路径无依赖 | 模型/方法独立 |
| `INDEPENDENT_AGENT_VERIFICATION` | 独立 Agent 验证 | 独立 Agent、独立任务上下文 | 上下文与权限独立 | 不同模型（除非同时满足） |
| `HUMAN_EXPERT_REVIEW` | 专家复核 | 人工审阅 | 专业判断 | 程序复算正确 |

### 2.1 方法学独立性

“方法学独立性”不是等级，而是附加属性 `method_independence_note`，说明：

- 是否换了计算口径/算法；
- 是否换了数据来源；
- 是否换了验证主体；
- 是否仍共用同一生成器结论。

同一数据、同一人、同一上下文，即使换了一种算法，也只能写“方法学复核（同一主体）”，不得写成独立验证。

## 3. 不得互相冒充

| 实际做的 | 只能写 | 不得写 |
|---|---|---|
| 同一会话检查字段 | `SAME_CONTEXT_SELF_CHECK` / 同一会话自检 | 独立审计、独立模型复核 |
| 用 Python 重算合计 | `INDEPENDENT_PROGRAM_RECHECK` / 独立程序复算 | 独立验证全部结论 |
| 用另一官方 PDF 核对费率 | `INDEPENDENT_SOURCE_CROSSCHECK` / 独立来源交叉核验 | 独立模型验证 |
| 换一台电脑重跑 | `INDEPENDENT_ENVIRONMENT_RECHECK` / 不同执行环境复核 | 不同模型验证 |
| 换一个模型重读 | `INDEPENDENT_MODEL_VERIFICATION` / 不同模型复核 | 专家复核 |
| 没有执行 | `NOT_VERIFIED` / 未验证 | 通过、已核验 |

## 4. 记录字段（`x_extensions.verification_context`）

```json
{
  "verification_context_version": "1.2.4",
  "isolation_level": "FRESH_CONTEXT_RECHECK",
  "verification_method_class": "INDEPENDENT_PROGRAM_RECHECK",
  "same_model": true,
  "same_session": false,
  "same_environment": true,
  "original_evidence_read": true,
  "method_independence_note": "独立脚本重算费用分项合计；语义判断仍由同一模型完成",
  "what_this_record_proves": ["0.15+0.25+0.02=0.42 可复算"],
  "what_this_record_does_not_prove": ["说明书条款解释正确", "底层费用已识别"]
}
```

要求：

- `isolation_level` 仍用既有 5 个枚举值，保持 Schema 兼容；
- `verification_method_class` 用本文件 8 个值，写在 `x_extensions`，不修改核心 Schema；
- `what_this_record_proves` / `what_this_record_does_not_prove` 必须分开写；
- 未实际执行的验证写 `NOT_VERIFIED` / `NOT_RUN`，不得用历史结果代替。

## 5. 验证结论的表述

合格：

```text
验证方式：独立程序复算（INDEPENDENT_PROGRAM_RECHECK）
独立性：新上下文复核（FRESH_CONTEXT_RECHECK）
证明：费用分项合计 0.42% 可复算
不证明：条款解释正确、底层费用已识别
```

不合格：

```text
已通过独立验证。
```

## 6. 质量检查

- [ ] 每个验证记录有 `isolation_level` 和 `verification_method_class`。
- [ ] 自检没有写成独立验证。
- [ ] 程序复算没有写成语义复核。
- [ ] 来源交叉没有写成模型独立。
- [ ] 未执行项标 `NOT_VERIFIED` / `NOT_RUN`。
- [ ] `what_this_record_proves` 与 `does_not_prove` 都写。
