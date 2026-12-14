# 多层穿透规则（look-through-rules）

版本 1.2.5 ｜ 适用：M04、M05、`relationships[]`、`coverage`、`x_extensions.carriers` ｜ 上级文件：`DESIGN.md`

## 1. 建图

### 1.1 节点

每个节点必须有：`node_id`、`node_type`（12 类）、`name`、`report_date`、`status`、`evidence_ids[]`。载体节点额外有 `product_id`（若已在档案中登记）。

节点来源：产品本身 → `PRODUCT`；持仓资产 → 按工具形态映射；发行人/债务人 → `ISSUER`/`DEBTOR`；企业股权 → `ENTITY`。

### 1.2 边

只用 8 种关系（见 `DESIGN.md` 5.2）。穿透只沿 `INVESTS_IN`、`HOLDS` 向下；`ISSUED_BY`、`OWED_BY`、`GUARANTEED_BY`、`CONTROLLED_BY`、`MANAGED_BY`、`RELATED_TO` 用于归属与风险，不用于向下展开。

### 1.3 边的完整性

- 每条边必须有 `evidence_ids[]`，且证据 `claim_type = LOOK_THROUGH_RELATION`。
- 载体节点要么有出边（继续穿透），要么 `status ∈ {UNDISCLOSED, UNAVAILABLE, PARTIAL, AMBIGUOUS, CONFLICTED}` 并写明原因。
- 载体 `status = FULL` 但无出边 → 非法（`F014`）。

## 2. 路径与深度

- 路径：从 `PRODUCT` 根到叶子节点的简单路径（不重复节点）。
- 深度：根 = L0；直接持仓 = L1；载体持仓 = L2；发行人/债务人 = L3；L4 为扩展调查。
- 上限：深度 8 层、路径 2000 条、节点 5000 个；超限置 `PARTIAL`，记 `F007`（WARN）。
- 环：DFS 栈中出现重复节点 → `cycle_detected=true`，相关节点 `CONFLICTED`，记 `F006`，停止该分支。

## 3. 金额口径

| 字段 | 含义 | 使用场景 |
|---|---|---|
| `product.net_assets` | 产品净资产 | 比例分母（默认） |
| `product.total_assets` | 产品总资产 | 杠杆/口径对照 |
| `asset.amount` | 该笔持仓金额 | 加总、折算 |
| `asset.ratio` | 占某分母的比例 | 对照、缺金额时折算 |
| `asset.units` / `asset.net_value` | 份额/单位净值 | 载体份额折算 |
| `exposure.amount` | 穿透后敞口 | 风险统计 |

**禁止：** 把 `total_assets` 与 `net_assets` 混作同一分母；把份额数当金额；把名义本金当敞口。

## 4. 穿透折算

### 4.1 公式

```
share    = P / NAV_c
exposure = share × A_c            （子资产金额已知）
exposure = share × r_c × NAV_c    （仅子比例已知）
```

- `P`：父节点持有该载体的金额（不是产品总规模）。
- `NAV_c`：载体净资产；未知则不可折算。
- `A_c`、`r_c`：子资产在载体中的金额/比例，口径需为 `NET_ASSETS`。

### 4.2 可计算性判定

| 条件 | 结果 |
|---|---|
| `P`、`NAV_c`、`A_c` 均已知且币种一致 | 计算 |
| 仅 `r_c` 已知，`NAV_c` 已知 | 计算 |
| `NAV_c` 未知 | 不计算，`PARTIAL`，记缺口 |
| 币种不同且无汇率 | 不计算，`F001` |
| `P > NAV_c`（超出 1% 容差） | 异常，`F008`，不计算 |

**禁止**用“假设 100% 持有”补全未知份额。

### 4.3 算例

产品净资产 10 亿元，持有信托 A 3 亿元（信托净资产 3 亿元，全额持有）：

```
信托内债券 1.8 亿元（60%）→ 产品层面敞口 = 3/3 × 1.8 = 1.8 亿元
信托内贷款 1.2 亿元（40%，债务人未知）→ 敞口 1.2 亿元，状态 UNDISCLOSED
```

产品持有基金 B 2 亿元，基金净资产 4 亿元（持有 50%），基金持债券 1 亿元：

```
share = 2/4 = 0.5 → 敞口 = 0.5 × 1 = 0.5 亿元
```

## 5. 覆盖率

### 5.1 分区（必须互斥且完备）

| 分区 | 定义 | 典型状态 |
|---|---|---|
| `penetrated` | 已到最终资产或最终主体，证据达标 | `FULL` |
| `unpenetrable` | 资产身份已知，但底层/债务人/主体不可确认 | `UNDISCLOSED / UNAVAILABLE / AMBIGUOUS / CONFLICTED / PARTIAL` |
| `undisclosed` | 连资产身份都未披露（H 类、“其他资产”无明细） | `UNDISCLOSED` |

恒等式：

```
penetrated + unpenetrable + undisclosed = total_accountable
identified = penetrated + unpenetrable
identified_ratio = identified / total_accountable
penetrated_ratio = penetrated / total_accountable
unpenetrable_ratio = unpenetrable / total_accountable
undisclosed_ratio = undisclosed / total_accountable
```

### 5.2 分母

| 披露范围 `disclosure_scope` | 分母 | 标签 |
|---|---|---|
| `FULL_PORTFOLIO` | 披露组合内金额合计（与净资产交叉校验 ±1%） | `FULL_PORTFOLIO` |
| `TOP10` / `TOP5` | `net_assets`（若可得） | `COVERAGE_OF_NET_ASSETS` |
| `PARTIAL` | `net_assets`（若可得） | `COVERAGE_OF_NET_ASSETS` |
| 净资产不可得 | 无 | `NOT_COMPUTABLE` |

**硬规则：** 前十大合计永远不能作为全组合分母（`F004`）。报告中必须写“覆盖披露范围内资产，非全组合”。

### 5.3 合计校验

全组合口径下：`|Σ资产金额 − 净资产| / 净资产 ≤ 1%`，否则 `F008`（可能存在未列示资产或口径差异，需说明）。

## 6. 重复敞口

| 情形 | 代码 | 处理 |
|---|---|---|
| 同一 `canonical_key` 在父层与子层同时计入 | `DOUBLE_COUNT` | 剔除父层，只计叶子 |
| 同一资产经两条独立路径到达 | `MULTI_PATH` | 合法；路径金额相加；列入 `multi_path_assets[]` |
| 同一层表格重复行 | `DUPLICATE_ROW` | 去重，记录原行号 |

合并：

```
consolidated_exposure(key) = Σ exposure(path_i, key)   （仅叶子路径）
```

**校验：** `consolidated_exposure` 不得等于“全节点金额简单求和”（后者含载体重复）。脚本 `detect_duplicates.py` 输出 `naive_sum`、`leaf_sum`、`duplicate_delta`。

## 7. 状态流转

```
NOT_STARTED → IDENTIFIED → PARTIAL → FULL
                    ↘ UNDISCLOSED / UNAVAILABLE / AMBIGUOUS / CONFLICTED / STALE
```

- `IDENTIFIED`：知道是什么，但未取到持仓。
- `PARTIAL`：部分子资产已确认，仍有缺口。
- `FULL`：在已披露范围内完成，必须写 `status_scope`。
- `STALE`：报告期超过 270 天或已被新报告替代。
- `NOT_APPLICABLE`：现金等无需穿透的终端资产。

## 8. 特殊结构

| 结构 | 处理 |
|---|---|
| 母基金/联接基金 | 分别建节点；按 `canonical_key` 去重；不得把母基金规模当子基金持仓 |
| 信托伞形/系列 | 以子信托编码区分；无编码则 `AMBIGUOUS` |
| ABS 分层 | 优先记录所持层级（优先级/次级）；底层资产池另建节点 |
| 委托贷款 | 委托方—受托银行—借款人三段关系，借款人记 `DEBTOR` |
| 收/受益权 | 记 `E08`，追原始债务人；不得当作载体 |
| 衍生品 | 记录名义本金、挂钩标的、对手方；名义本金不进入敞口加总 |

## 9. 输出

`build_asset_graph.py` 输出：节点表、边表、路径表、环、深度分布、孤儿节点、Mermaid 图。`calculate_exposure.py` 输出：路径敞口、合并敞口、覆盖率、分区金额、缺口清单。

## 10. 单层金额公式（v1.2.0）

```text
amount_cny = amount_value × unit_multiplier × fx_rate_to_cny
exposure(path) = parent_ownership_share × underlying_asset_allocation × amount_cny(底层)
```

- `amount_value` 保留原始数值；换算不得覆盖原值。
- 汇率、汇率日、单位必须留痕。
- 多层路径逐层乘，不得跳层，不得用最终比例反推。
- 任一层份额缺失 → 该路径 `identified_unresolved`，不得猜测。

## 11. 两个比例必须分开

| 字段 | 定义 | 示例 |
|---|---|---|
| `parent_ownership_share` | 上层产品持有下层载体的权益比例 | 理财持有信托 100% 份额 |
| `underlying_asset_allocation` | 载体对某项底层资产的配置比例 | 信托净资产中 30% 投向某贷款 |

“持有信托 100%”不代表“信托 100% 净资产投向某笔贷款”。两者混用属于 F024。

## 12. 份额状态

`VERIFIED_SHARE`、`SOLE_INVESTOR_PRESUMPTION`、`SINGLE_ASSET_CONDUIT_PRESUMPTION`、`SHARE_UNAVAILABLE`、`SHARE_CONFLICTED`。

单一投资人推定必须同时具备：

1. 单一投资人证据；
2. 载体产品结构；
3. 无其他投资人证据；
4. 无其他重大资产证据；
5. 无重大负债/优先劣后结构；
6. 载体净资产可核对；
7. 推定适用范围；
8. 推定失效条件。

单一资产通道型额外要求：载体对应单一资产/融资项目；底层金额与载体规模可核对；无重大其他资产/负债；来源足够；不与正式披露冲突。

不满足 → `SHARE_UNAVAILABLE`；推定金额状态只能是 `ESTIMATED_AMOUNT` 或 `UPPER_BOUND_AMOUNT`，不得 `CONFIRMED_AMOUNT`。

## 13. 视图类型

`DIRECT_HOLDINGS`、`PRE_LOOKTHROUGH`、`POST_LOOKTHROUGH`、`AGGREGATED_HOLDINGS`、`CATEGORY_AGGREGATION`、`HISTORICAL_SNAPSHOT`。

- 穿透前后可同时保存，但组合最终敞口只能选一个视图。
- 载体价值与底层资产价值不得相加。
- 同发行人不同债券不是重复资产；同一债券多路径持有需合并经济敞口并保留路径。
- `HISTORICAL_SNAPSHOT` 不得进入当前图/合计。

经济重复识别键：`economic_exposure_id` > `canonical_key` + 主体 + 报告期 + 资产类型。不得仅凭 `canonical_key` 判重。

## 14. 五分区

| 分区 | 含义 | 金额来源 |
|---|---|---|
| `penetrated` | 已取得可验证底层资产 | 逐笔路径复算 |
| `identified_unresolved` | 主体/类别已知，金额无法准确折算 | 载体价值或类别金额 |
| `unpenetrable` | 已尝试，无法识别底层主体 | 资产金额 |
| `undisclosed` | 产品明确未披露 | 披露金额或 0 |
| `unidentified` | 资料不足判断性质/主体 | 剩余差额 |

规则：互斥、同一分母、同一金额口径；`identified = penetrated + identified_unresolved + unpenetrable`；未知金额单列，不得为闭合填估算。

## 15. 特殊结构（补充）

| 结构 | 处理 |
|---|---|
| FOF → 基金 → ETF → 股票 | 每层建节点与持有比例；最终只计叶子；中间基金不计入组合总额 |
| ETF 联接 → 目标 ETF | 联接基金自身现金等另计；目标 ETF 按持有比例折算；不得把目标 ETF 全部资产当联接基金资产 |
| 公募基金持基金 | 识别 `INVESTS_IN`；份额不可得时进 `identified_unresolved` |
| 类别级资产 | 不建逐笔节点；只进统计与五分区 |
| 同一资产多风险标签 | 保留同一 `asset_id`；风险分类敞口不得相加为组合总敞口 |

## 16. 输出补充

`exposure_summary.json` 必须包含：视图、五分区、类别资产、经济重复组、多路径资产、未知金额、分母与恒等式检查结果。

## 17. v1.2.1 核算口径（覆盖前文冲突表述）

本节优先级高于正文旧口径。

### 17.1 五件套分离

| 字段 | 定义 | 允许用途 | 禁止用途 |
|---|---|---|---|
| `NET_ASSET_VALUE` | 净资产 | NAV 口径敞口分母、比例基准 | 全组合金额勾稽分母（有总资产时） |
| `TOTAL_ASSETS` | 会计总资产 | 资产穿透覆盖率分母 | 与净资产混用 |
| `TOTAL_LIABILITIES` | 总负债 | 恒等式核验项 | 当负资产并入穿透分区 |
| `GROSS_EXPOSURE` | 总资产敞口 | 敞口比例分子 | 替代会计资产 |
| `NAV_EXPOSURE_RATIO` / `TOTAL_ASSET_EXPOSURE_RATIO` | 双口径敞口比例 | 并列展示 | 取其一冒充另一个 |

- 恒等式：`TOTAL_ASSETS = TOTAL_LIABILITIES + NET_ASSET_VALUE`；容差 `max(1 元, 总资产×0.5%)`；字段不全 → `NOT_DISCLOSED`，不得推导补齐。
- 债券/存单市值占净资产 >100% 属合法杠杆（真实案例 109.08%、101.05%）。禁止截断为 100%，禁止判为数据错误，禁止计入未知资产。
- 衍生品名义本金、表外敞口单列，不得并入 `accounting_asset_base`。
- 覆盖率分母优先级：`FULL_PORTFOLIO` 且有总资产 → `PRODUCT_TOTAL_ASSETS`；仅有净资产且未超净资产 → `PRODUCT_NET_ASSETS`；已超净资产且未披露总资产 → `DISCLOSED_PORTFOLIO`（记录杠杆说明）。

### 17.2 披露范围与重复计量

- 资产：`disclosure_scope_detail ∈ {FULL_DETAIL, CATEGORY_AGGREGATE, TOP_N_DETAIL, PARTIAL_DETAIL, OVERLAPPING_DISCLOSURE, OVERLAP_UNRESOLVED, UNKNOWN}`。
- 类别：`disclosure_scope` + `overlap_status ∈ {NO_OVERLAP, CONTAINS_ITEMIZED, CONTAINED_BY_CATEGORY, PARTIAL_OVERLAP, OVERLAP_UNRESOLVED, NOT_APPLICABLE}` + `included_asset_ids`。
- 同一经济敞口在同一视图只计量一次；`CONTAINS_ITEMIZED` 时逐笔仅作明细。
- 无法确认重叠 → `OVERLAP_UNRESOLVED`：不得相加、不得删除任一组、报告中说明无法勾稽的原因。
- 披露总额与已识别逐项合计存在差额但无法精确分配 → `UNALLOCATED_DISCLOSURE_RESIDUAL`：不得把差额分配给已知资产或主体，不得标 `CONFIRMED_AMOUNT`，不得把残差直接当作未披露资产；详细记录写 `x_extensions.semantics.residual_register`。
- 声明 `NO_OVERLAP` 却登记 `included_asset_ids` 视为自相矛盾，按 `OVERLAP_UNRESOLVED` 处理。

### 17.3 五分区归集

| 分区 | 判定 |
|---|---|
| `penetrated` | 类别 `FULL` 且有 `instrument_ids`（已穿透到工具）；逐笔资产状态 `FULL` |
| `identified_unresolved` | 主体/资产已识别但金额不可折算（含 `UNQUANTIFIED_AMOUNT`） |
| `unpenetrable` | 已确认存在资产但客观无法继续穿透（`UNAVAILABLE/AMBIGUOUS/CONFLICTED/STALE`） |
| `undisclosed` | 官方资料明确未披露（`UNDISCLOSED`），含非全量披露的残差 |
| `unidentified` | 无法确定具体资产身份 |

类别级 `UNDISCLOSED` 只能进 `undisclosed`；把它计入 `identified_unresolved` 会人为压低未披露率，属 F027。

### 17.4 份额语义

- `share_scope=TOP_LEVEL_DIRECT`：产品直接持有，不要求 `share_status`；其 `ratio` 是持有比例，不是底层资产分配比例。
- `share_scope=NESTED_CARRIER`：被其他载体持有，必须 `share_status`；缺失或 `SHARE_UNAVAILABLE` 时该路径金额不可折算，进 `identified_unresolved`。
- 推定（单一投资人/单一资产通道）必须八项证据齐全，且不得把推定写成 `VERIFIED_SHARE`。

## 16. 载体清单与日期语义（v1.2.5）

### 16.1 载体清单是穿透的前置台账

- 每个嵌套载体一条记录，字段见 `SKILL.md` §6.4；同一载体不得因“信托计划/资管计划/基金”多个标签重复登记。
- 载体总数 = 去重后的清单条数；分类数量之和必须等于总数；管理人数量单列。
- 法律形式无法确认时记 `UNKNOWN`，并在 `unknown_reason` 写明已尝试的合同、登记信息与官方披露；不得按名称强行归类。
- 穿透路径图必须与载体清单一一对应；路径图合并两个载体、或清单漏掉路径图节点，均属一致性缺陷。

### 16.2 日期不是装饰字段

- 持仓日期回答“这份持仓属于哪一天”；净值日期回答“这个净值是哪一天”。两者可以不同，且经常不同。
- 穿透折算使用份额/净值时，必须确认该净值日期与持仓日期是否同一时点；不同时点时，折算结果标 `ESTIMATED` 或 `NOT_COMPUTABLE`，不得当作同一时点数据。
- 历史快照全部保留；最新净值只用于最新时点，不覆盖历史。
- 费用期间与收益率期间必须分别记录起止日与天数口径；日期不匹配时停止计算并输出原因。
