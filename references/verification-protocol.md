# 独立验证协议（verification-protocol v1.2.2）

上级：`SKILL.md` §7.9、§11 ｜ 关联：`references/verification-rules.md`

## 1. 生成器与验证器分离

1. 生成器完成调查，写出 dossier 与报告。
2. 冻结：对 `dossier.json`、`01_原始资料/` 全量计算 SHA-256，写 `verification/frozen-generator.json`。
3. 验证器只接收冻结清单与原始文件，不接收生成器结论。
4. 验证器独立提取关键事实（资产笔数、金额、主体、日期），再与档案逐项比对。
5. 差异分级后写入验证记录；不得修改原始证据。

## 2. 独立性等级（只能如实声明）

| 等级 | 判定条件 | 允许的表述 |
|---|---|---|
| `SAME_CONTEXT_SELF_CHECK` | 同一会话、同一上下文 | “自检” |
| `FRESH_CONTEXT_RECHECK` | 新上下文、同一模型、重读原文 | “新上下文复核” |
| `INDEPENDENT_AGENT_VERIFICATION` | 独立 Agent、独立任务上下文与权限 | “独立 Agent 验证” |
| `INDEPENDENT_MODEL_VERIFICATION` | 不同模型 | “独立模型验证” |
| `HUMAN_EXPERT_REVIEW` | 人工专家 | “专家复核” |

平台不支持隔离时保留 `ISOLATION_NOT_VERIFIED`。同一模型重复回答不得升级为“不同模型验证”。

## 3. 结果码（B+1 扩展层）

| 码 | 含义 |
|---|---|
| `MATCH` | 生成器与验证器一致 |
| `GENERATOR_ERROR` | 生成器数值/分类/主体错误 |
| `GENERATOR_OMISSION` | 生成器漏项（验证器在原文中找到更多） |
| `VERIFIER_ERROR` | 验证器读错或算错 |
| `VERIFIER_OMISSION` | 验证器漏检 |
| `NOT_VERIFIABLE` | 原文不可得、扫描不可读、口径不可比 |

四类归因写入 `x_extensions.verification_findings[]`，不写入核心 `verification_summary`；每条必须记录 `original_evidence_read`、`verifier_scope`、`expected_checks/actual_checks`、`isolation_level`。校验器 `scripts/validate_b1_extensions.py` 会拒绝“生成器错误但未读原文”和“同会话却标独立 Agent”。

## 4. 遗漏发现流程（强制）

1. 验证器先独立枚举：原文披露了多少笔资产/多少个主体。
2. 再读生成器结果，比较数量与金额。
3. 原文数量 > 生成器数量 → `GENERATOR_OMISSION`，记录缺失条目与证据位置。
4. 验证器无法读取原文 → `NOT_VERIFIABLE`，不得判 PASS。
5. 只核对生成器已有条目、不重新枚举 → 验证无效。

## 5. 与 Schema 的关系

`verification_summary` 只有聚合计数且 `additionalProperties: false`，不承载逐项 finding。逐项结果写入独立 `verification-report.json` / `verification-report.md`，并在档案 `x_extensions.verification_context` / `verification_findings` 落盘。`verification.schema.json` 的 `check_code` 已放宽为 `V01–V41 + PS-*`，`performed_by` 增加可选的隔离字段；这些是向后兼容扩展，不改变旧记录含义。正式字段提升仍只能到 v1.3，本版不做。
