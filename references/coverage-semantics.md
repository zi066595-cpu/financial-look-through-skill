# 调查范围与覆盖率语义（coverage-semantics）

版本 1.2.4（文档修订 rev.2，FLT-V124-FINAL-TARGETED-REVIEW-01）｜ 适用：M04 计划、M08 敞口、M12 报告 ｜ 上级：`SKILL.md` §6.1、§7.12

## 1. 两个维度，不得混用

| 维度 | 字段 | 回答的问题 | 允许值 |
|---|---|---|---|
| 调查范围 | `INVESTIGATION_SCOPE` | 计划调查到哪一层 | `L1` / `L2` / `L3` |
| 调查完成程度 | `INVESTIGATION_COMPLETENESS` | 在已声明范围内实际完成多少 | `FULL` / `PARTIAL` / `LIMITED` / `NOT_STARTED` |

`INVESTIGATION_SCOPE` 是**计划**：AI 决定这次要查到类别、逐笔还是深度审计。它不描述已经做到什么。
`INVESTIGATION_COMPLETENESS` 是**实绩**：在计划范围内，实际取得并核验了多少。

```text
INVESTIGATION_SCOPE=L2
INVESTIGATION_COMPLETENESS=PARTIAL
PUBLIC_DISCLOSURE_BOUNDARY=REACHED
中文：调查范围达到 L2，实际完成程度为部分完成，已到达当前公开资料能够支持的披露边界。
```

## 2. 六个覆盖率字段

| 字段 | 中文 | 分子 | 分母 | 必须注明 |
|---|---|---|---|---|
| `ASSET_CLASS_COVERAGE` | 资产类别覆盖率 | 已归类类别对应的金额（或类别数，须写明） | 披露的全部类别金额（或类别总数） | 是金额口径还是类别数口径、日期、来源 |
| `POSITION_LEVEL_COVERAGE` | 逐笔持仓覆盖率 | 已识别逐笔金额/份额 | 全部持仓或明确声明的可识别子集 | 是否含前十大、是否含残差 |
| `ISSUER_IDENTIFICATION_COVERAGE` | 发行人识别覆盖率 | 已识别到主体的金额 | **与该层同一口径**的分母（全部资产或已识别资产，须写明） | 主体类型（发行人/债务人/担保人）、分母与上一层是否一致 |
| `ECONOMIC_EXPOSURE_COVERAGE` | 经济敞口覆盖率 | 可量化经济敞口 | **净资产或总资产（必须二选一并写明）** | 是否含估算、是否含杠杆 |
| `PUBLIC_DISCLOSURE_BOUNDARY` | 公开披露边界 | — | — | `REACHED` / `PARTIAL` / `NOT_REACHED` / `UNKNOWN` |

每个覆盖率必须带：

```json
{
  "numerator": 376517539.30,
  "denominator": 376517539.30,
  "denominator_basis": "SUBSET_TOTAL",
  "as_of": "2026-09-30",
  "source_evidence_ids": ["EV-0001"],
  "scope_note": "SUBSET[前十大]: 子集内部 10/10 项已识别；不含子集外持仓，不得当总体覆盖率",
  "status": "SUBSET_ONLY"
}
```

### 2.1 总体覆盖率与子集覆盖率必须分开命名、分开记分子分母

同一个分子换分母会得到完全不同的数，所以**口径必须写进字段名或 `scope_note`**，并且两类覆盖率各自独立记录，不得用子集结果替代总体结果。

| 类型 | 含义 | 分母 | 命名建议（`scope_note` 前缀） |
|---|---|---|---|
| 总体覆盖率 | 对全部披露持仓的范围给一个数 | 全部披露持仓合计 / 产品总资产 / 产品净资产（写明） | `TOTAL_PORTFOLIO:` |
| 子集覆盖率 | 只对明确限定范围给一个数 | 该子集的合计（前十大、单一类别、单一载体） | `SUBSET[前十大]:` / `SUBSET[资产管理产品]:` |

规则：

- 子集覆盖率**不得**在报告里单独出现而不带“子集”限定词；否则读者会当成总体覆盖率。
- 总体覆盖率与子集覆盖率**不得**互相替代、不得取高值汇报。
- 两者的分子、分母、日期、来源都要各自记录；不得只给百分比。
- 核心 Schema 不新增枚举：用 `disclosure_scope`（`FULL_PORTFOLIO` / `TOP10` / `PARTIAL` / `CATEGORY_ONLY` 等）+ `denominator_basis` + `scope_note` 表达即可。

发行人识别覆盖率同样按此处理：若分母是“已识别资产金额”，它是**上一层口径下的子集覆盖率**，不能与“全部资产”为分母的总体覆盖率并列比较。

### 2.2 分母为零或缺失：不得输出 100%，也不得当成 0

分母为 0 或未取得时，“覆盖率”在数学上没有定义。此时：

1. **禁止**输出 `100%`、`1.0`、`FULL`；
2. **禁止**把缺失分母当成 0 去算出一个 0%；
3. **禁止**把 `NOT_COMPUTABLE` 自动写成 0 或 100%；
4. **禁止**为了让分母变大而缩小口径（换分母必须同时换标签、换分子）；
5. 使用现有 Schema 允许的状态：`denominator_basis=NOT_COMPUTABLE`、`coverage_label=NOT_COMPUTABLE`、比例字段 `null`，并写原因；
6. 核心 Schema 的比例字段本身允许 `number | null`（`minimum 0 / maximum 1`），因此 **null 是合法值，不需要改 Schema**。

层级覆盖率（`semantics.coverage_layers`）用 `ratio_status` 表达同一件事：`NOT_QUANTIFIABLE` 或 `QUALITATIVE_ONLY` 时 `ratio` 必须留空，并在 `not_quantifiable_reasons` 写原因。

## 3. 四层覆盖率的正确读法

| 层 | 字段 | 分子 | 分母 | 不能说明 |
|---|---|---|---|---|
| L1 | `L1_PRODUCT_ASSETS` | 已归类资产金额（或类别数） | 产品总资产（或类别总数） | 不代表逐笔完整 |
| L2 | `L2_UNDERLYING_DISCLOSURE` | 已取得底层披露的载体金额 | 全部载体金额 | 不代表其余资产不存在 |
| L3 | `L3_ISSUER_IDENTIFICATION` | 已识别发行人的资产金额 | 已识别资产金额 | 不代表发行人判断正确 |
| L4 | `L4_ECONOMIC_EXPOSURE` | 可量化经济敞口 | **净资产或总资产（写明）** | 不代表已完成底层穿透，也不代表剩余敞口风险为零 |

**层与维度的关系：**

- `INVESTIGATION_SCOPE=L2` 是计划；L2 覆盖率是这一层**实际**取得底层披露的比例。计划到 L2 不等于 L2 覆盖率 100%。
- L4 只是“经济敞口能被量化”的比例。可量化 ≠ 已穿透：把上层载体按份额折算成敞口，可以在完全不知道底层持仓的情况下得到 L4 数字。
- `PUBLIC_DISCLOSURE_BOUNDARY=REACHED` 只说明公开资料已到边界，**不**说明调查范围内的资产都已识别。
- 类别覆盖率（L1）永远不等于逐笔持仓覆盖率（`POSITION_LEVEL_COVERAGE`）。
- 经济敞口覆盖率必须写清分母是净资产还是总资产；两者不能混用，杠杆产品的差异会很大。

**典型误读：**

- “L1 100%” → 错写成“逐笔资产全部穿透”。正确：资产类别口径完整（常见是类别数口径）。
- “L2 14.3%” → 错写成“其余 85.7% 没有底层资产”。正确：其余部分未取得底层披露。
- “L3 7.4%” → 错写成“只有 7.4% 有发行人”。正确：发行人识别覆盖范围；其余可能未识别或未披露。
- “L4 28.7%” → 错写成“剩余 71.3% 无风险”。正确：仅 28.7% 可量化；剩余为未量化/未披露。

## 4. 残差处理

未识别金额只能登记为 `UNALLOCATED_DISCLOSURE_RESIDUAL`：

- 不得为了把覆盖率做到 100% 而分配给具体发行人；
- 不得把残差计入已识别逐笔；
- 不得把残差写成“其他资产”后当作已知类别；
- 残差节点使用 `RESIDUAL_AGGREGATE` / `UNKNOWN_ISSUER_AGGREGATE`，不得写 `issuer_name`；
- 必须给 `derived_from`（哪个合计减哪个合计）和残差登记号。

## 5. 报告写法

必须分开写：

```text
调查范围：L2（计划完整穿透）
完成程度：PARTIAL（类别口径 15/15；逐笔金额口径 NOT_COMPUTABLE；经济敞口不可量化）
披露边界：REACHED（已到达公开资料边界）
```

不得写：

- “已完整穿透”（除非 `INVESTIGATION_COMPLETENESS=FULL` 且逐笔覆盖率为 100%，并有证据）；
- “覆盖率 100%，风险已排除”；
- “剩余资产无风险”；
- “L2 完成，所以全部底层已识别”。

## 6. 机器字段（`x_extensions.coverage`）

以下示例来自 25G5771B（2026Q3 披露），只示范**写法与口径**，数值不得外推到其他产品。核心 `coverage.*` 字段与枚举不变，本节是扩展层展示。

### 6.1 正确示例：可计算的一项 + 不可计算的一项

```json
{
  "coverage_version": "1.2.4",
  "investigation_scope": "L2",
  "investigation_completeness": "PARTIAL",
  "public_disclosure_boundary": "REACHED",

  "asset_class_coverage": {
    "basis": "CATEGORY_COUNT",
    "numerator": 15,
    "denominator": 15,
    "pct": 1.0,
    "as_of": "2026-09-30",
    "status": "FULL",
    "scope_note": "TOTAL_PORTFOLIO: 季报资产分类表 15 个类别均已归类（含 0 值类别）；仅类别数口径，不代表逐笔持仓完整"
  },

  "asset_class_amount_coverage": {
    "basis": "AMOUNT_TO_TOTAL_ASSETS",
    "numerator": null,
    "denominator": null,
    "pct": null,
    "denominator_basis": "NOT_COMPUTABLE",
    "status": "NOT_COMPUTABLE",
    "reason_zh": "季报只披露各类资产占总资产百分比，未披露总资产金额；分母缺失，按规则不输出任何百分比"
  },

  "position_level_coverage": {
    "basis": "AMOUNT_TO_PORTFOLIO",
    "numerator": null,
    "denominator": null,
    "pct": null,
    "denominator_basis": "NOT_COMPUTABLE",
    "as_of": "2026-09-30",
    "status": "NOT_COMPUTABLE",
    "reason_zh": "全组合逐笔金额未披露；前十项表内含“现金及活期存款”“其他资产”等合并披露项，不能当作逐笔全集，因此不输出百分比"
  },

  "position_level_coverage_top10_subset": {
    "basis": "AMOUNT_TO_SUBSET",
    "numerator": 376517539.30,
    "denominator": 376517539.30,
    "pct": 1.0,
    "as_of": "2026-09-30",
    "status": "SUBSET_ONLY",
    "scope_note": "SUBSET[前十大]: 表内 10 项均已识别（含合并披露项）；不得表述为全组合 100%"
  },

  "economic_exposure_coverage": {
    "basis": "AMOUNT_TO_NET_ASSETS",
    "numerator": null,
    "denominator": 378771708.29,
    "pct": null,
    "denominator_basis": "NET_ASSET_VALUE",
    "status": "NOT_COMPUTABLE",
    "reason_zh": "仅现金类 17.71% 可确认为最终敞口；资管计划与信托的底层债务人均未披露，敞口无法量化"
  },

  "residual_register": [
    {"residual_id": "RES-01", "amount": null, "derived_from": "产品总资产-前十项逐笔",
     "status": "UNALLOCATED_DISCLOSURE_RESIDUAL",
     "reason_zh": "总资产金额未披露，残差只能定性说明，金额留空"}
  ]
}
```

读法：类别数 15/15 是 `TOTAL_PORTFOLIO` 的类别口径；逐笔与敞口两项分母不可得，直接 `NOT_COMPUTABLE`；子集 100% 带 `SUBSET[前十大]` 前缀，不能被拿去当总体结论。

**另需分清“覆盖率”与“集中度”：** 前十项合计 376,517,539.30 元 ÷ 净资产 378,771,708.29 元 = 99.40%，这是**集中度**（前十项占净资产比例），不是逐笔覆盖率。集中度高不等于覆盖率高，两者不得互相替换。

### 6.2 错误示例：0/0 却写 100%

```json
{"numerator": 0, "denominator": 0, "pct": 1.0, "status": "FULL"}
```

错在四处：分母为 0 时比例无定义；`1.0` 是凭空造出的 100%；`FULL` 把“没有数据”说成“全覆盖”；`0` 的分子又暗示“什么都没识别”。三者互相矛盾。

正确写法是 `numerator`/`denominator`/`pct` 全为 `null`、`status: "NOT_COMPUTABLE"`，并写 `reason_zh`。如果金额确实未知，就不要放进分子。

**校验器会拦：** 若把这种 0/0 写进 `semantics.coverage_layers` 并声明 `ratio_status=COMPUTED`，`V44` 会报 `F050_RATIO_INPUT`（声明可计算但分子/分母缺失）；若声明为不可计算却仍填了 `ratio`，会报 `F050_FORCED_RATIO`。所以文档示例必须与校验器口径一致，不能示范一个跑不过的写法。

数值必须与 dossier 中 `semantics.coverage_layers` 可勾稽；不得两套数字。

## 7. 质量检查

- [ ] 范围与完成程度分开写。
- [ ] 六个覆盖率字段各有分子、分母、日期、来源、口径。
- [ ] 每个百分比都注明了分母是总资产、净资产还是子集合计。
- [ ] 总体覆盖率与子集覆盖率分别命名、分别记录，未互相替代。
- [ ] 分母为 0 或缺失时输出 `null` + `NOT_COMPUTABLE` + 原因，没有写成 0% 或 100%。
- [ ] 类别覆盖率没有被写成逐笔覆盖率。
- [ ] L4 可量化没有被写成“已穿透”。
- [ ] 残差没有被分配给发行人。
- [ ] 公开披露边界有明确状态，未把“未检索到”写成“不存在”。
- [ ] 报告首屏同时出现范围、完成度、边界。