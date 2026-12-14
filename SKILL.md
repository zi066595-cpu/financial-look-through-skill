---
name: financial-look-through
description: 金融产品底层资产穿透调查。当用户要求调查银行理财、信托、公募基金（股票/混合/债券/货币）、ETF、ETF 联接、FOF、QDII、REITs、ABS/结构化产品、券商资管、保险资管或私募基金的持仓，追踪嵌套资管载体，识别最终发行人/债务人/担保人，核查城投债、房地产债与信用敞口，核对产品说明书中的费用与提前终止条款，分析金融含义与风险传导，计算五分区穿透覆盖率，或需要证据可追溯、金额可勾稽、跨平台可复核的调查档案时使用。不用于投资建议、收益预测、非公开数据获取。
version: 1.2.5
revision: FIN-ANALYSIS-ZH-01
license: MIT
metadata:
  project: FLT
  languages: zh-CN, en
  entry: SKILL.md
  design: DESIGN.md
  requires: [web_search_or_equivalent, url_read_or_equivalent, file_read, pdf_text_extraction]
  optional: [ocr, code_execution, file_write, spreadsheets]
---

# Financial Look-through（金融产品底层资产穿透调查）v1.2.5 / FIN-ANALYSIS-ZH-01

本 Skill 是一套**调查流程与验证规范**，不是金融知识问答库。目标是把“某产品持有什么、最终谁的信用风险”变成结构一致、证据可查、金额可复算、可由独立验证器复核的档案。

**执行主体是 AI Agent。** 产品分类、规则选择、嵌套载体再识别由 AI 依据证据判断完成；`scripts/` 只提供确定性计算、结构校验和完整性验证，是可选辅助工具，不是执行前置条件。不使用任何脚本、纯靠 AI 按本文件与 `references/`、`rule_packs/` 执行，是合法且被支持的执行方式。

**决策能力已从程序移除（revision AI-LED-CORE-OPT-01）。** `classify_product.classify()`、`route_rules.node_pack()`、`route_rules.build_trace()` 调用即抛 `DecisionRemovedError`；`migrate_dossier.py` 不再推导分类与路由；`calculate_exposure.py` 不再推断行业归属。脚本对缺失的金融结论只能报缺，不能补值。

## 1. 何时使用

命中以下任一意图：

- 调查银行理财、信托、公募基金、ETF、ETF 联接、FOF、债券基金、货币基金、REITs、券商资管、保险资管、私募基金的底层资产与真实持仓。
- 识别债券最终发行人、债务人、担保人，核查城投、房地产、低评级信用敞口。
- 计算五分区穿透覆盖率，检查前十大持仓能否代表全组合。
- 复核另一份报告（换模型复核、跨期比较、证据抽查、跨平台结构 diff）。
- 需要 `dossier.json` 与标准 `Investigations/` 档案。

**不适用：** 买卖建议、收益预测、产品推荐、净值估算、非公开数据获取、规避披露限制。

## 2. 输入契约

最低输入：**产品名称**或**登记编码/基金代码**，二选一；建议提供发行机构、报告期、官方文件链接。

```text
调查对象：<产品全称 / 登记编码 / 基金代码 / 官方链接>
调查深度（INVESTIGATION_LEVEL）：L1 | L2 | L3   （缺省 L2）
任务类型（TASK_TYPE）：FACT_LOOKUP | QUICK_SCAN | FULL_LOOKTHROUGH | DEEP_AUDIT | DOSSIER_REVIEW
重点调查：城投债 / 房地产债 / 信托底层 / 最终发行人 / 区域风险 / 未穿透项
报告期：<YYYY-MM-DD，可选；缺省最新公开报告>
```

名称不唯一时，必须输出候选清单并暂停深度调查，不得任选其一。

## 3. 强制流程

| 步骤 | 动作 | 完成标志 | 禁止 |
|---|---|---|---|
| 0 建档案 | 创建 `dossier.json`，登记运行者、平台、模式、时间 | 档案可读、ID 合规 | 无档案直接写报告 |
| 1 锁身份 | 编码优先，交叉核对管理人/成立日/法律形式 | `identity_confidence` 有值 | 名称相似即认定同一产品 |
| 2 分类（AI 判断） | AI 读产品全称/登记编码/发行与管理机构/法律形式/说明书/定期报告/实际持仓，判定产品类型并写出分类理由 | `classification_status` 与 `classification_reasoning` 有值且绑定证据 | 只凭名称关键词定类型；把脚本输出当不可质疑结论 |
| 3 路由（AI 选择） | AI 按分类结果读取对应 `rule_packs/`，并在**每个嵌套载体**处重新分类、重新选规则 | 每次规则加载写入 `routing_trace` | 所有产品套一套规则；上层类型固定下层类型 |
| 4 检索计划 | 先写应披露资料、官方来源、报告期、待穿透载体；**必须列入产品说明书/销售文件与费用、条款专章** | `retrieval_plan` 落盘 | 先搜索后解释；只找持仓不找说明书 |
| 5 采证据 | 抓原文、归档、算 SHA-256、区分失败/无结果/不存在；说明书按“产品详情→销售文件”直达 | 每条证据字段齐全；失败有 `retrieval_log` | 用二手转述替代原文；找不到就写“无此条款” |
| 6 提资产 | 文本/表格/OCR 提取，保留原始名称、金额口径、页码 | 金额明细与证据绑定 | 标准化覆盖原始名称 |
| 7 建关系 | 节点—关系建图，逐层展开，检测环与深度 | 每个节点有证据与状态 | 把载体当最终资产 |
| 8 算敞口 | 金额类型/份额折算/视图去重/五分区 | 计算式可复算 | 不同口径直接相加 |
| 9 识风险与金融分析 | 资产类型、主体属性、风险分类三维分离；对值得分析的结构写“事实→含义→传导→影响→缺口→观察指标” | `risks[]` 有资产路径与证据；金融分析有事实锚点 | 名称含“城投”即认定城投；用解释替代披露 |
| 10 独立验证 | 新上下文重读原始归档，跑 V01–V49 + PS-*（V42 逐笔锚定原文） | 无未解释 FAIL；验证方式与独立性如实标注 | 复用生成器结论；把自检写成独立验证 |
| 11 自动交付 | 生成标准档案、MANIFEST、SHA-256 | 交付物检查 PASS | 人工补写关键文件 |
| 12 收敛报告 | 三轮收敛，报告披露限制与未知 | 门禁通过 | 未收敛仍发布确定性结论 |

## 4. 调查深度（INVESTIGATION_LEVEL）与任务类型（TASK_TYPE）

调查深度与任务类型正交，不得混用，也不得再引入第二套“模式”枚举。

**调查深度（INVESTIGATION_LEVEL）：**

- **L1 快速扫描：** 身份 + 最新报告 + 资产配置 + 前十大 + 明显风险 + 未穿透清单。V01/V02/V12/V24。
- **L2 完整穿透（默认）：** L1 + 嵌套逐层展开 + 发行人识别 + 城投/房地产多维核验 + 五分区 + V01–V49。
- **L3 深度审计：** L2 + 多源交叉 + 历史跨期 + 关联方 + 集中度 + 冲突 + V01–V49 + 完整证据索引。

**任务类型（TASK_TYPE）：** `FACT_LOOKUP`（单项事实，查原文即可，不建完整档案）、`QUICK_SCAN`（产品快扫，交付 L1）、`FULL_LOOKTHROUGH`（完整穿透，交付 L2）、`DEEP_AUDIT`（深度审计，交付 L3）、`DOSSIER_REVIEW`（复核已有档案，必须重读原始资料）。

模式只改变深度与交付物，不降低证据标准。`FACT_LOOKUP` 不建 dossier 也不得省略来源；`QUICK_SCAN` 不得声称已穿透；用户要求完整穿透时不得降级。交付物矩阵见 `references/investigation-modes.md`。

**术语边界（强制）：** 产品分类层级一律写 `PRODUCT_TAXONOMY_LEVEL`（字段仍是 `product_type_l1/l2`，含义不变）；平台验证层级写 `PLATFORM_VERIFICATION_LEVEL`（V1–V4）；只有调查深度可以简称 L1/L2/L3。

## 5. 硬约束

1. 不得编造持仓、金额、比例、债券代码、来源、页码。
2. 不得把中间载体（信托/基金/资管计划）当作最终资产。
3. 未知必须落到 `UNDISCLOSED / UNAVAILABLE / AMBIGUOUS / CONFLICTED / STALE / SHARE_UNAVAILABLE`。
4. 不得用前十大合计作为全组合分母。
5. 不得跨口径、跨币种、跨报告期直接相加金额。
6. 不得用名称认定城投或房地产；不得把发行人与担保人、管理人与发行人混同。
7. 不得把 ETF 指数成份股或 PCF 当成 ETF 实际持仓。
8. 不得把单一投资人直接等同于 100% 底层资产归属。
9. 不得把推定金额、上界金额标为 `CONFIRMED`。
10. 不得把资管载体与其底层资产重复计入组合总资产。
11. 不得虚构无法取得的原始资料；不得把搜索失败等同于资料不存在。
12. 不得把静态 Adapter 配置等同于跨平台实际验证。
13. 关键结论必须绑定 `evidence_id`；E4/E5 不得单独支持确定性结论。
14. 独立验证必须重读原文，不得复用生成器结论。
15. 报告必须披露五分区覆盖率、数据日期、验证结果、规则包版本与限制。
16. 不得把 ETF 联接基金持有的目标 ETF 份额与其底层证券重复计量；联接层与目标 ETF 层只能择一计量。
17. 不得把 FOF 前十大基金合计当作基金组合全部分母；嵌套基金的份额、净值日期、份额类别必须与上层报告期对齐。
18. 不得把 ABS 优先级证券份额当作底层资产份额，也不得把 REITs 基金份额当作不动产项目所有权比例；分层结构与项目公司股权必须分别登记。
19. 不得通过执行 `classify_product.py` / `route_rules.py` 取得分类、规则选择或风险判断结论；这两个脚本只能审计 AI 已写出的结论。
20. 现有 17 个规则包不是封闭边界。无法匹配时不得强行分类，不得套用“最相似”规则包并宣称完全适用；可以组合多个规则包，但必须写明 `pack_selection_basis`。
21. 不得让程序根据未知产品名称自动分配 `GENERIC_RULES` 并视为完成分类。
22. 迁移与回填不得创造历史金融事实；历史档案缺分类、缺路由时必须保持未决并登记 gap。
23. 调查深度不等于质量通过。报告必须记录 `INVESTIGATION_LEVEL`、`TASK_TYPE`、计划范围、实际完成范围、未完成事项及原因。
24. 金融分析必须建立在已确认事实之上；“金融含义”“风险传导”“观察指标”是 AI 解释，不是原始披露。解释与事实必须分栏标注，不得把解释写成产品原文。
25. 不得用同系列、同管理人或其他相似产品的费率、起购金额、终止条款，替代当前产品的原始说明书条款；同类产品只能作为检索线索。
26. 找不到说明书或条款时，必须记录“未取得（NOT_RETRIEVED）”及检索过程和失败原因，不得写成“产品无此条款”或“未披露”。
27. 调查范围（`INVESTIGATION_SCOPE`）不等于调查完成程度（`INVESTIGATION_COMPLETENESS`）；类别覆盖率不得冒充逐笔持仓覆盖率。
28. 同一会话自检、独立程序复算、独立来源交叉核验、不同模型复核、不同执行环境复核必须分别标注，不得互相冒充。
29. 面向用户的中文结论必须与机器枚举一一对应；中文化不得修改 `status`、枚举值、JSON 键名、Schema 或接口字段。
30. 不得为了填满报告模板而生成无证据的金融结论、风险名称或观察指标；没有证据支持时，应少写或不写。

## 6. 核算口径（v1.2.1 起强制）

进入第 8 步"算敞口"前，必须先确定口径；写错口径的结论一律无效。

**资产负债五件套，分别记账，互不替代：**

| 字段 | 含义 | 用途 |
|---|---|---|
| `NET_ASSET_VALUE` | 净资产 | 净值口径风险敞口的分母 |
| `TOTAL_ASSETS` | 会计总资产 | 资产穿透覆盖率的分母 |
| `TOTAL_LIABILITIES` | 总负债 | 恒等式项，不得当负资产 |
| `GROSS_EXPOSURE` | 总资产敞口 | 风险敞口比例分子 |
| `NAV_EXPOSURE_RATIO` / `TOTAL_ASSET_EXPOSURE_RATIO` | 敞口/净资产、敞口/总资产 | 分列展示 |

- 恒等式 `TOTAL_ASSETS = TOTAL_LIABILITIES + NET_ASSET_VALUE` 仅在原始披露提供足够字段时核验；缺失就记 `NOT_DISCLOSED`，不得补齐。
- 债券市值占净资产 >100%（如 109.08%、101.05%）是合法杠杆，不得截断、不得判为数据错误、不得把杠杆部分当未知资产。
- 衍生品名义本金、表外敞口单独记录，不得并入会计资产分母。

**披露范围与重复计量：** 每项资产与每个类别汇总都要有 `disclosure_scope_detail`（资产）/ `disclosure_scope`（类别）与 `overlap_status`。类别汇总声明包含某些逐笔资产时，用 `included_asset_ids` 登记并只计量一次；范围关系不明时记 `OVERLAP_UNRESOLVED`，**不得求和、不得删除任一组**。

**五分区归集：** `penetrated` / `identified_unresolved` / `unpenetrable` / `undisclosed` / `unidentified` 互斥、同分母。类别级 `UNDISCLOSED` 进 `undisclosed`，**不得**进 `identified_unresolved`；主体已识别但金额无法折算进 `identified_unresolved`。

**无嵌套载体：** `carriers_to_lookthrough: []` 合法，但必须同时给出 `no_carrier_reason`（`NO_NESTING` / `DIRECT_ASSET_HOLDING` / `INDEX_DIRECT` / `OTHER`）和检索依据（`no_carrier_evidence_ids` / `no_carrier_basis`）。存在载体却写空数组 → F031。

**份额语义：** 顶层直接持有记 `share_scope=TOP_LEVEL_DIRECT`，不要求嵌套份额证明；只有 `NESTED_CARRIER` 才要求 `share_status`。直接持有 100% 不等于底层资产分配 100%。

**风险表达：** 资产类别 ≠ 风险属性。中票、企业债可以作为城投线索，但不能自动认定为城投敞口。类别级风险用 `category_asset_ids` 引用，`confidence` 不得为 `CONFIRMED`；金额无法折算时用 `confidence_status=UNQUANTIFIED_AMOUNT` + `amount_value=null` + `unquantified_reason`，不得写成 0、100% 或上界。

**时间语义（v1.2.5 强制）：** `holding_date`（持仓所属日期）、`nav_date`（净值所属日期）、`publication_date`（原始资料公开发布日期）、`retrieval_date`（实际取得资料的日期）、`last_updated_at`（档案最近更新时间）分列，且不得互相替代。调查日不替代估值日，获取日不替代净值日，文件修改时间不替代发布日期。详见 §6.2。

**报告与质量分离：** 覆盖率、证据充分度是调查质量指标，**不是**产品安全评分；验证器 PASS 不代表产品安全。

### 6.1 调查范围与调查完成程度（v1.2.4 强制分离）

| 字段 | 中文 | 允许值 | 含义 |
|---|---|---|---|
| `INVESTIGATION_SCOPE` | 调查范围等级 | `L1` / `L2` / `L3` | 计划覆盖到哪一层：类别、逐笔、深度审计 |
| `INVESTIGATION_COMPLETENESS` | 调查完成程度 | `FULL` / `PARTIAL` / `LIMITED` / `NOT_STARTED` | 在已声明范围内实际完成了多少 |
| `ASSET_CLASS_COVERAGE` | 资产类别覆盖率 | 0–100% + 分子/分母/日期；分母不可得时 `NOT_COMPUTABLE` | 类别口径的完整性（须写明金额口径还是类别数口径） |
| `POSITION_LEVEL_COVERAGE` | 逐笔持仓覆盖率 | 0–100% + 分子/分母/日期；分母不可得时 `NOT_COMPUTABLE` | 逐笔金额或份额的识别比例 |
| `ISSUER_IDENTIFICATION_COVERAGE` | 发行人识别覆盖率 | 0–100% + 分子/分母/日期；分母不可得时 `NOT_COMPUTABLE` | 已识别到主体（发行人/债务人/担保人）的比例 |
| `ECONOMIC_EXPOSURE_COVERAGE` | 经济敞口覆盖率 | 0–100% + 分子/分母/日期；分母不可得时 `NOT_COMPUTABLE` | 可量化经济敞口的比例；分母必须写明净资产或总资产 |
| `PUBLIC_DISCLOSURE_BOUNDARY` | 公开披露边界 | `REACHED` / `PARTIAL` / `NOT_REACHED` / `UNKNOWN` | 是否已到达当前公开资料能支持的边界 |

硬规则：

- `INVESTIGATION_SCOPE=L2` 只说明计划进入完整穿透，不代表逐笔资产全部识别；必须同时写 `INVESTIGATION_COMPLETENESS`。
- `ASSET_CLASS_COVERAGE=100%` 只说明资产类别口径完整，**不得**表述为逐笔持仓 100%。
- `POSITION_LEVEL_COVERAGE` 的分母必须是报告期披露的全部持仓或明确声明的可识别子集；前十大合计不得当全组合分母。
- 四层覆盖率（L1–L4）必须分别给出分子、分母、口径、日期、来源；不得跨层混算，不得用 L1 替代 L3，不得把估算计入已量化。
- **分母为 0 或缺失时不得输出 100%，也不得当成 0%**：比例字段留 `null`，状态用 `NOT_COMPUTABLE`（层级层用 `ratio_status=NOT_QUANTIFIABLE` 或 `QUALITATIVE_ONLY`），并写不可计算原因；不得改 Schema 造一个新枚举，也不得为了让分母变大而缩口径。
- **总体覆盖率与子集覆盖率必须分开命名、分别记分子分母**：子集（前十大、单一类别、单一载体）结果不得单独出现而不带“子集”限定，不得与总体结果互相替代或取高值汇报。
- **集中度不是覆盖率**：前十项占净资产比例高，不等于逐笔持仓覆盖率高。
- **经济敞口覆盖率的分母必须二选一写明**（净资产或总资产）；杠杆产品两种口径差异显著，不得混用。
- **L4 可量化不等于已穿透**：按份额折算出的敞口，可以在不知道底层持仓的情况下算出来。
- 未识别残差只能单列为 `UNALLOCATED_DISCLOSURE_RESIDUAL`，不得为了追求更高覆盖率分配给具体发行人。
- `PUBLIC_DISCLOSURE_BOUNDARY=REACHED` 只表示公开资料已到边界，不表示调查范围内资产均已识别，也不表示底层风险为零。

### 6.2 时间语义与净值快照（v1.2.5 强制）

同一份档案里，以下日期必须分列。已有等效字段优先复用，不重复造字段：

| 语义 | 字段（优先复用） | 允许来源 | 不得写成 |
|---|---|---|---|
| 持仓所属日期 | `holding_date`（等价 `report_date`） | 定期报告的持仓截止日 | 净值日期、资料发布日 |
| 净值所属日期 | `nav_date`（等价 `fund_profile.nav_date`） | 净值披露页、定期报告 | 持仓日、文件修改时间 |
| 资料公开发布日 | `publication_date` | 官方披露页、报告封面 | 持仓日、取得日 |
| 实际取得日 | `retrieval_date`（等价 `access_date`） | 本次检索/下载记录 | 净值日、发布日 |
| 档案更新时间 | `last_updated_at` | 档案写入时间 | 数据日期 |

档案建议结构（写入现有 `x_extensions.market_data`，不新增核心 Schema 字段）：

```json
{
  "holding_date": "2026-09-30",
  "nav_as_of": "2026-12-10",
  "publication_date": "2026-10-23",
  "retrieval_date": "2026-12-14",
  "last_updated_at": "2026-12-14T18:00:00+08:00",
  "nav_snapshots": [
    {"share_class": "B", "nav_date": "2026-09-30", "nav": 1.0214, "date_status": "DISCLOSED"},
    {"share_class": "B", "nav_date": "2026-12-10", "nav": 1.0223, "date_status": "DISCLOSED"}
  ]
}
```

硬规则：

- 净值没有日期时只能标 `DATE_NOT_VERIFIED`，**不得**默认等于持仓日，也不得用文件修改时间补齐。
- 同一份额类别、同一净值日期只能有一个净值；历史快照不得被最新净值覆盖。
- `nav_as_of` 必须等于快照中的最新日期；报告引用净值时必须同时显示净值日期。
- 不同份额类别（A/B/C）的净值不得混用；不同日期的净值不得用来计算同一期间收益率。
- 计算费用、份额占比和收益率前，必须检查持仓日、净值日、费用期间、收益率期间是否匹配；不匹配时不得静默计算。
- 历史档案迁移时保留原档案、生成新版本、记录前后 SHA-256；无法确认日期的净值标 `DATE_NOT_VERIFIED`。

### 6.3 费用口径（v1.2.5 强制）

费用必须分成五个独立口径，**不得合并成一个“综合费率”**：

| 口径 | 含义 | 允许的计算 | 禁止的写法 |
|---|---|---|---|
| 合同名义费率 | 合同/说明书写的年化费率 | 同一计费基数、同一份额类别内可加总 | 不同基数直接相加 |
| 当前时点折算费率 | 用某一时点份额结构把分项金额折算成产品整体比例 | 分项金额合计 ÷ 该时点产品净资产 | 当作整个期间的实际费率 |
| 期间实际费用率 | 整个计费期间实际计提费用 ÷ 期间平均净资产 | 有每日/定期计提数据或平均净资产时 | 用期末净资产或期末份额比例代替 |
| 期间实际费用金额 | 期间内实际计提的费用金额 | 按日计提数据逐日复算 | 用年费率 × 期末净资产冒充 |
| 全口径综合费用 | 产品层 + 底层基金/资管计划 + 交易费用 + 其他实际费用 | 只有全部取得时才可计算 | 用行业平均值、经验值填补后称为实际值 |

硬规则：

- 费率必须绑定计费基数（`PRODUCT_NET_ASSETS` / `CLASS_NET_ASSETS` / `PRODUCT_TOTAL_ASSETS` / `HOLDING_MARKET_VALUE` / `OTHER_DISCLOSED_BASIS`）；没有基数的费率不得参与任何合计。
- 份额专属费用（如 B 份额销售服务费）只能计入该份额类别；不得套用到 A 份额或产品整体。
- 共同费用按产品整体净资产计提，不等于 A/B 份额一定按净资产比例分摊。必须区分：合同计提主体、实际支付主体、份额承担机制、内部会计分摊、投资者最终经济负担。
- 没有合同条款、会计披露或其他有效证据时，必须标记 `ALLOCATION_METHOD=NOT_VERIFIED`；此时可以展示条件性计算，但不得称为已核实的实际份额费用。
- 费率与收益率期间必须对齐；费用按 92 个自然日计提、收益率按 91 天日期差年化时，必须写明“期间相同、天数口径不同”，不得互相替代。
- 已披露收益率必须先确认费前/费后口径。费后收益率**禁止**再次扣减管理费、托管费、销售服务费；`1.23% − 0.42%` 一类算法一律禁止。
- 底层基金、资管计划、交易费用或其他实际费用无法取得时，`TOTAL_EXPENSE_RATIO=NOT_COMPUTABLE`；估算值必须单独标记 `ESTIMATED` 并写明假设、范围和不确定性。
- 程序只做数据类型、基数、公式复算和一致性检查；不得预设所有产品使用同一费用结构，不得硬编码某一案例的费率或折算结果。

### 6.4 资管载体清单与法律形式（v1.2.5 强制）

存在嵌套载体时，必须建立**逐项载体清单**，不能用“载体总数”替代清单：

| 字段 | 要求 |
|---|---|
| `carrier_id` | 唯一，同一载体不得重复登记 |
| `carrier_name_raw` | 原始名称，不得改写 |
| `manager_name` / `manager_type` | 管理人名称与管理人类型分列 |
| `legal_form` | 产品法律形式枚举；无法确认时写 `UNKNOWN` |
| `legal_form_status` | `CONFIRMED` / `VERIFIED` / `INFERRED` / `PROBABLE` / `ESTIMATED` / `UNKNOWN` |
| `legal_form_evidence_ids` | 合同、登记信息、官方披露等证据；名称推断只能作为待核验线索 |
| `carrier_category` | 统计类别，必须与法律形式一致或说明映射理由 |
| `amount` / `amount_ratio_nav` | 金额与占净资产比例分开 |
| `rule_packs` / `rule_pack_status` | AI 选择的规则包与覆盖状态 |
| `rule_gaps` | 规则空白与未覆盖的法律问题 |

统计与路由硬规则：

- 载体总数 = 逐项清单去重后的数量；分类数量之和必须等于载体总数；不一致时报告必须产生明确错误或警告。
- 管理人数量、载体数量、法律形式分类数量分别统计；同一管理人管理多个载体时不得合并，同一载体多个标签不得重复计数。
- 法律形式必须按证据等级判断，不得仅凭管理人名称、产品名称或品牌名称归类。无法确认时写 `LEGAL_FORM=UNKNOWN`，不得强行归入券商资管、信托或期货资管。
- 期货公司资产管理计划与证券公司资产管理计划不是同一法律形式。没有独立期货资管规则包时，不得虚构其存在，也不得把证券资管规则自动视为完全等价；可在有依据的范围内复用通用规则，并登记无法覆盖的法律问题。
- 程序只检查清单完整性、计数一致性、规则包是否存在及版本是否正确，不预设每个载体应使用哪个规则包。

## 7. 产品分类与规则路由（AI 主导）

### 7.1 谁做分类

**AI 做分类，脚本不做分类决定。** 分类必须读取并交叉核对下列证据，不得只看名称或关键词：

1. 产品全称、简称、份额类别；
2. 产品登记编码 / 基金代码 / 证券代码；
3. 发行机构、管理人、托管人；
4. 法律形式（理财产品 / 信托计划 / 公募基金 / ETF / 资管计划 / 保险资管产品等）；
5. 官方产品说明书或基金合同（投资范围、投资比例、估值方法）；
6. 监管披露信息（登记编码、备案信息、发行公告）；
7. 定期报告（季报/年报）中的实际持仓与投资结构；
8. 实际持仓结构（是否持有其他资管载体、是否指数化、是否加杠杆）。

名称与上述证据冲突时，以说明书/合同与持仓结构为准，并在 `classification_reasoning` 写明冲突与取舍。AI 可以先用已有知识形成初步判断与检索线索，但**进入结论的事实必须经外部证据核验**。

### 7.2 分类记录（写入 dossier，不依赖脚本生成）

```json
{
  "product_id": "PRD-0001",
  "product_name": "兴银理财稳利封闭式2025年139期",
  "product_type_l1": "BANK_WEALTH",
  "product_type_l2": "FIXED_INCOME_WEALTH",
  "product_attributes": ["CLOSED_END", "PUBLIC_OFFER", "NAV_BASED"],
  "classification_status": "CONFIRMED",
  "classification_confidence": 0.9,
  "classification_basis": "登记编码 C1104421000259 为理财产品登记编码；销售文件载明公募、封闭式、固定收益类、非保本浮动收益、净值型；季报披露信托计划与债券持仓，非公募基金法律形式。法律形式=商业银行理财产品，管理人=发行人=兴银理财有限责任公司。",
  "classification_evidence": ["EV-0001", "EV-0002"],
  "selected_rule_pack": "BANK_WEALTH_RULES",
  "rule_pack_status": "RULE_COMPLETE",
  "classification_timestamp": "2026-12-13T00:20:00+08:00"
}
```

字段口径以 `schemas/dossier.schema.json` 的 `product_classification` 为准（`product_type_l1` / `product_type_l2` / `classification_basis`）；产品法律形式、发行人、管理人、登记编码写入 `products[]`（`issuer_name` / `manager_name` / `registration_code` / `code_type` / `operation_mode`），不要另造同义字段。

状态语义与处理：

| 状态 | 含义 | 允许的动作 |
|---|---|---|
| `CONFIRMED` | 多源证据一致 | 加载对应规则包做完整调查 |
| `PROBABLE` | 主证据支持但缺一档交叉验证 | 只做有限预调查，根路由标 `PENDING` |
| `AMBIGUOUS` | 多个候选无法排除 | **保留 AMBIGUOUS**，列候选与差异点，不得强行套规则 |
| `CONFLICTED` | 证据互相矛盾 | 记录冲突双方与证据，暂停该节点深度调查 |
| `UNAVAILABLE` | 资料不足无法判断 | 记录缺口，按 `unidentified` 处理 |

`AMBIGUOUS` / `CONFLICTED` 是合法结论，不是失败；为了"能继续跑"而强行分类属于违规。

### 7.3 规则路由与多层嵌套（动态，不继承上层类型）

AI 按分类结果读取 `rule_packs/` 对应规则包；**每遇到一个新的金融产品或资管载体，必须重新执行 7.1–7.2，再加载该节点自己的规则包**：

```text
银行理财（BANK_WEALTH_RULES）
  └─ 前十项发现"外贸信托·元和1号集合资金信托计划"
       → 重新识别：信托计划 → TRUST_RULES
       → 穿透其底层：债券/存款
  └─ 穿透后发现"公募基金 4.14%"
       → 重新识别：公募基金（名称未披露则 UNAVAILABLE/AMBIGUOUS）
       → 加载 FUND_RULES（可得时）
  └─ 债券节点 → BOND_MASTER_RULES + ISSUER_RULES
```

硬性规则：

- 上层是银行理财，**不代表**下层信托、公募基金、债券按银行理财规则处理。
- 每层都要落 `routing_trace`：节点、识别依据、所选规则包、规则包状态、时间、证据。
- 规则包状态为 `PARTIAL` / `INTERFACE_ONLY` / `NOT_IMPLEMENTED` 时，只能按已实现部分调查，并在报告声明未覆盖部分。
- 载体名称未披露（如"公募基金 4.14%"）时，不得凭占比推测具体基金，也不得跳过该节点的 `look_through_status`。

### 7.4 脚本的职责边界（可选辅助，非执行中枢）

`scripts/classify_product.py`、`scripts/route_rules.py` 保留，但**决策能力已移除**，现在只做审计：

允许：校验 AI 已写出的分类字段是否完整、枚举是否合法、规则包引用是否存在、`routing_trace` 是否由 AI 归属、多个分类记录是否自相矛盾；按 AI 指定的 `pack_id` 加载规则包并回报版本/状态/依赖/完整性。

不允许：生成 `CONFIRMED/PROBABLE`、给出置信度、挑规则包、按 `node_type` 映射规则包、生成 `routing_trace`、推断行业归属、把缺失结论补成确定值。

| 旧入口 | 现行为 |
|---|---|
| `classify_product.classify()` | 抛 `DecisionRemovedError`；改用 `audit_dossier()` |
| `route_rules.node_pack()` | 抛 `DecisionRemovedError`；节点规则包必须由 AI 写 |
| `route_rules.build_trace()` | 抛 `DecisionRemovedError`；`routing_trace` 只能由 AI 写入 |
| `calculate_exposure._sector_of()` | 已删除；行业只读 AI 字段，缺失保留 UNKNOWN |
| `detect_duplicates` 的 `duplicates` | 改为 `duplicate_candidates`；确认权归 AI |
| `migrate_dossier` 的分类推导 | 已删除；缺分类写 gap 并保持未决 |

无代码执行能力时，直接在 dossier 中写 7.2 的结构化记录，并在报告声明 `capabilities.code_exec=false`，其余流程不变。

### 7.5 产品覆盖矩阵（C01–C16）

规则覆盖与执行验证必须分层登记，**不得用一个 `IMPLEMENTED` 代表全部能力**。三层状态分别独立：

| 编号 | 产品类别 | 规则包 | RULE_COVERAGE | AI_EXECUTION_VERIFICATION | LOOKTHROUGH_VERIFICATION |
|---|---|---|---|---|---|
| C01 | 银行理财 | `BANK_WEALTH_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C02 | 公募股票基金 | `PUBLIC_FUND_RULES` | RULE_COMPLETE | NOT_VERIFIED | NOT_VERIFIED |
| C03 | 公募混合基金 | `PUBLIC_FUND_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | IDENTIFICATION_ONLY |
| C04 | 公募债券基金 | `BOND_FUND_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C05 | 货币市场基金 | `MONEY_MARKET_FUND_RULES` | RULE_COMPLETE | LIMITED_CASE_VERIFIED | IDENTIFICATION_ONLY |
| C06 | ETF | `ETF_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C07 | ETF 联接基金 | `ETF_FEEDER_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | IDENTIFICATION_ONLY |
| C08 | FOF | `FOF_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C09 | 信托计划 | `TRUST_RULES` | RULE_PARTIAL | LIMITED_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C10 | 券商资管 | `SECURITIES_AM_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | RECURSIVE_LOOKTHROUGH_VERIFIED |
| C11 | 保险资管 | `INSURANCE_AM_RULES` | RULE_PARTIAL | NOT_VERIFIED | NOT_VERIFIED |
| C12 | 私募基金 | `PRIVATE_FUND_RULES` | RULE_PARTIAL | NOT_VERIFIED | NOT_VERIFIED |
| C13 | 公募 REITs | `REIT_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C14 | QDII/跨境 | `QDII_RULES` | RULE_PARTIAL | NOT_VERIFIED | NOT_VERIFIED |
| C15 | ABS/结构化产品 | `ABS_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |
| C16 | 债券及融资载体 | `BOND_MASTER_RULES` + `ISSUER_ANALYSIS_RULES` | RULE_COMPLETE | REAL_CASE_VERIFIED | PARTIAL_LOOKTHROUGH_VERIFIED |

状态语义：

| 层 | 取值 | 判定依据 |
|---|---|---|
| RULE_COVERAGE | `RULE_COMPLETE` | 12 项必备规则（识别/分类证据/官方来源/必检文件/资产提取/载体识别/递归/金额币种份额/发行人债务人担保人/风险与资产分离/缺失与无法穿透/证据与标准输出）均有可执行内容 |
| | `RULE_PARTIAL` | 12 项中至少 1 项只有原则性表述、无该类别具体判定指引 |
| | `RULE_INTERFACE_ONLY` | 只有注册占位与字段名，无调查动作 |
| | `RULE_NOT_IMPLEMENTED` | 无规则包 |
| AI_EXECUTION_VERIFICATION | `REAL_CASE_VERIFIED` | 有真实公开产品、原始披露、AI 独立判定记录 |
| | `LIMITED_CASE_VERIFIED` | 真实产品，但仅完成身份/分类/类别层，未达逐笔持仓 |
| | `SYNTHETIC_ONLY` | 只有合成夹具 |
| | `NOT_VERIFIED` | 无执行证据 |
| LOOKTHROUGH_VERIFICATION | `RECURSIVE_LOOKTHROUGH_VERIFIED` | 至少两层载体逐层重新识别并到达最终资产或债务人 |
| | `PARTIAL_LOOKTHROUGH_VERIFIED` | 完成一层或部分节点，剩余节点有明确停止理由 |
| | `IDENTIFICATION_ONLY` | 只识别载体身份，未进入其底层 |
| | `NOT_VERIFIED` | 未执行 |

硬性约束：

- `RULE_COMPLETE` 不得自动推导为 `REAL_CASE_VERIFIED`；`REAL_CASE_VERIFIED` 不得自动推导为 `RECURSIVE_LOOKTHROUGH_VERIFIED`。
- `SYNTHETIC_ONLY` 不得计入真实案例数量，也不得写成产品能力通过。
- 本矩阵是本文件发布时点的状态快照；更新必须同时更新 `coverage_matrix/product-coverage-matrix.json` 与本表。

### 7.6 嵌套节点再识别协议（强制）

每进入一个新的金融产品或资管载体，必须重新执行 7.1–7.2，禁止继承上层类型。最低记录字段：`node_id`、`node_name`、`observed_structure`、`reidentified_type`、`rule_pack_loaded`、`rule_pack_status`、`recognition_evidence_ids`、`stop_reason`（无法继续时必填）。

六类必测链路的停止点必须写清：

| 链路 | 合法终点 | 常见错误 |
|---|---|---|
| 银行理财 → 信托 → 融资客户 → 债务人 | 债务人主体或"份额不可得" | 把信托计划当最终资产 |
| FOF → 公募基金 → ETF → 证券 | 证券或"目标基金未披露" | 用 FOF 前十大基金合计当全组合 |
| ETF 联接 → 目标 ETF → 实际持仓 | 目标 ETF 实际持仓 | 把联接份额当目标 ETF 份额、双重计量 |
| 信托 → 债权 → 债务人 → 担保人 | 债务人/担保人分离登记 | 把担保人当债务人 |
| ABS → 分层证券 → 资产池 → 原始债务人 | 资产池统计特征或逐笔债务人 | 把优先级证券当底层资产 |
| 保险资管/券商资管 → 多层载体 → 最终资产 | 最终资产或披露边界 | 把资管计划净值当底层资产 |

### 7.7 未知与新型金融结构处理（强制）

`rule_packs/` 的 17 个包是**现有认知的整理，不是金融世界的边界**。遇到无法直接匹配的产品或载体时，按下列顺序处理，不得跳步：

1. 先定法律形式：看合同/说明书/登记信息，而不是名称。
2. 再定经济实质：资金从谁流向谁、承担什么风险、收益从哪里来。
3. 列出可复用的现有规则，并逐条说明适用范围与不适用之处；允许组合多个包。
4. 明确缺失的规则，给出最小扩展建议（新增判定指引或新增包），不得为了通过 Schema 强行套枚举。
5. 保留未决：`UNKNOWN / UNIDENTIFIED / RULE_GAP` 必须落盘，不得静默选择。

记录字段（写入 dossier 或档案附录）：`observed_structure`、`legal_form_basis`、`reused_rule_packs`、`pack_selection_basis`、`rule_gap`、`extension_proposal`、`unresolved_items`。

`GENERIC_RULES` 只能在 AI 明确判断“该节点属于残余类别、且已说明为何无专项规则”时使用；**程序不得按名称自动分配**。

### 7.8 调查深度与任务类型落盘（B+1 兼容扩展，强制）

现有核心 Schema 不新增 `investigation_level` / `task_type` 正式字段；新档案统一写入 `x_extensions.investigation`，旧档案不强制补齐：

```json
"x_extensions": {
  "extension_version": "B+1",
  "investigation": {
    "task_type": "FULL_LOOKTHROUGH",
    "investigation_level": "L2",
    "level_basis": "用户要求完整穿透",
    "requested_scope": ["身份", "全组合持仓", "嵌套载体", "发行人", "五分区"],
    "investigation_plan": ["锁身份", "写检索计划", "读原始披露", "逐层穿透", "交叉验证"],
    "completed_scope": ["身份", "全组合持仓", "嵌套载体"],
    "unresolved_items": ["第二层信托的债务人未披露"],
    "unresolved_reasons": ["公开资料未披露，已登记 GAP-0004"]
  }
}
```

要求：`requested_scope`（用户要求）、`investigation_plan`（AI 计划）、`completed_scope`（实际完成）必须分开记录；未完成事项同时进 `gaps[]`。不得用 L3 表示质量 PASS，不得由历史报告倒推调查深度。字段同名冲突时以本节为准；旧字段 `level/planned_scope/actual_scope/unfinished_items/unfinished_reasons` 只作历史兼容读取，新档案不得继续写入。

### 7.9 验证独立性与 AI 能力测试入口

独立性只能如实声明，不得升级：

| 等级 | 含义 |
|---|---|
| `SAME_CONTEXT_SELF_CHECK` | 同一会话自检 |
| `FRESH_CONTEXT_RECHECK` | 新上下文、同一模型重读原文 |
| `INDEPENDENT_MODEL_VERIFICATION` | 不同模型 |
| `INDEPENDENT_AGENT_VERIFICATION` | 独立 Agent，独立任务上下文与权限 |
| `HUMAN_EXPERT_REVIEW` | 人工专家复核 |

生成器与验证器必须分离：验证器只接收冻结后的原始证据与档案，不继承生成器结论；发现遗漏记 `GENERATOR_OMISSION`，不得只检查已有条目是否正确。`verifier_version` 不是独立验证证明；同一模型、同一会话不得写成独立 Agent。平台不具备隔离能力时保留 `ISOLATION_NOT_VERIFIED`。

AI 能力测试不使用 Python 单测代替，入口见 `ai-tests/PROTOCOL.md` 与 `references/ai-capability-test.md`；测试结果只证明“该案例该能力”，不得外推为整个产品类别通过。

### 7.10 B+1 金融语义扩展（强制校验）

`x_extensions` 是兼容扩展层，不替代核心字段，不改变历史档案含义。新档案按需写入以下命名空间，并由 `scripts/validate_b1_extensions.py` 校验：

| 命名空间 | 用途 | 关键约束 |
|---|---|---|
| `investigation` | SC-09 调查深度与范围 | 六类字段齐全；未完成项必须有原因且进 `gaps[]` |
| `semantics.overlap_register` | SC-01 披露重叠 | `OVERLAP_UNRESOLVED` 不得计入合计、不得分配 |
| `semantics.residual_register` | SC-02 披露残差 | `UNALLOCATED_DISCLOSURE_RESIDUAL` 不得分配给已知资产；不得伪造精确金额 |
| `semantics.fact_comparison` | SC-03 事实比对 | `MATCH` 必须口径逐项一致；`MISMATCH` 有差异；`UNCOMPARABLE` 有不可比原因 |
| `semantics.taxonomy` | SC-08 资产证券化分类 | `ASSET_SECURITIZATION` 下设 `ABS` / `ABN`；历史 `STRUCTURED_PRODUCT` 原值保留 |
| `verification_context` | SC-04～SC-07 隔离记录 | 生成器/验证器身份、同模型/同会话、是否重读原文、检查数量 |
| `verification_findings` | SC-04～SC-07 归因 | 四类结果码；生成器错误必须由验证器重读原文；假独立 Agent 直接报错 |

`x_extensions` 缺失对历史档案是兼容状态，不是历史事实错误；对 `extension_version=B+1` 的新档案，校验器按 `--require` 执行。扩展的正式字段提升只能到 v1.3，本版不提升。

`references/b1-extension.md` 给出完整字段与示例；报告必须披露哪些语义使用了扩展、哪些仍为 `UNRESOLVED`。

### 7.11 逐笔事实锚定（v1.2.3 / FACT-ANCHOR-03，强制）

**问题**：只校验 dossier 内部字段是否自洽，无法发现"生成器自己改了金额又同步改了明细"这类错误——内部全一致，原文早被改掉。

**要求**：关键金融事实必须能被**重新在原始归档里找到并落在正确位置**。

| 锚定层次 | 判定 | 谁来判定 |
|---|---|---|
| 存在性 | 声明金额必须在原文以千分位/非千分位/整数形式出现 | 程序（文本检索 + 精度容差） |
| 邻域绑定 | 金额出现位置邻域内必须有该资产的名称或证券代码 | 程序（字符串邻域 + 名称/代码归一） |
| 结构行比对 | 原文可解析逐笔行时，按行比对金额、数量、比例、代码 | 程序（行解析 + 算术） |
| 行合计/残差 | 逐笔行合计 = 披露合计；残差 = 合计 − 已识别逐笔 | 程序（算术） |
| 口径与语义 | 金额是市值/面值/估算/派生；发行人是否真的对应这笔资产 | **AI**（口径判断与主体认定） |

强制约束：

1. 事实来源只能是 `evidence.archive.file_path` 指向的归档文件；**不得**用 `evidence.original_text` 这类由生成器摘写的字段自证。
2. PDF 无文本层或抽取后端不可用时，判 `NOT_VERIFIABLE`，**不得**降级为 PASS。
3. 逐笔资产必须登记 `semantics.fact_comparison`（左值=原文重读，右值=dossier），由 V43 校验登记完整性。
4. 数量类事实（持有股数/份额）必须落盘到 `x_extensions.holding_quantity`，否则数量篡改不可发现。
5. 程序只报"找不到/落在别处/合计不符"，**不判定**这笔资产应该是什么；口径与主体仍由 AI 判断。

对应校验：`V42`（事实锚定）、`V43`（比对登记）。规则手册见 `references/fact-anchoring.md`。

### 7.12 覆盖率分层与残差节点语义（v1.2.3，强制）

- **四层覆盖率**（`semantics.coverage_layers`）：`L1_PRODUCT_ASSETS` / `L2_UNDERLYING_DISCLOSURE` / `L3_ISSUER_IDENTIFICATION` / `L4_ECONOMIC_EXPOSURE`。每层给出分子、分母、口径、日期、来源、重叠声明；不得跨层混算，不得用 L1 替代 L3，不得把估算层计入已量化。
- **敞口系数语义**（`semantics.exposure_basis`）：`ACTUAL_OWNERSHIP_SHARE` / `NAV_BASIS_ESTIMATE` / `TOTAL_ASSET_ALLOCATION` / `MODEL_ESTIMATE` 四类分离。以总资产为分母的系数只能叫"估算分配系数"，按其折算的金额保留 `ESTIMATED_AMOUNT`。
- **残差节点**：`node_type` 使用 `RESIDUAL_AGGREGATE` / `UNKNOWN_ISSUER_AGGREGATE`，不得用 `ENTITY`；不得写 `issuer_name`/`issuer_entity_id`；必须给 `derived_from`（由哪个合计减哪个合计）和残差登记号；不得生成 `ISSUED_BY`/`OWED_BY` 主体边。

对应校验：`V44`（覆盖率分层）、`V45`（系数语义）、`V46`（残差节点）。

### 7.13 金融分析推理链（v1.2.4，AI 主导，强制）

穿透调查不能止于“识别了什么资产、占多少比例”。在事实与证据稳定后，AI 必须判断**哪些发现值得进一步分析**，并按下列六步组织解释；没有证据支持的分析应省略，不得为凑章节而写。

| 步骤 | 必须写什么 | 不得写什么 |
|---|---|---|
| 1 已确认事实 | 只列有证据支持的事实，附 `evidence_id`、金额/比例、口径、日期 | 把推断、估算、媒体转述写成事实 |
| 2 金融含义 | 由 AI 解释结构含义：集中、期限错配、流动性缓冲、资产类别变化、费用侵蚀、基准偏离等 | 把解释冒充产品披露原文 |
| 3 风险传导机制 | 写清“从哪里 → 经过什么 → 传到哪里”的链条，而不是只给风险名称 | 只写“存在流动性风险”而不写传导路径 |
| 4 影响对象与范围 | 涉及金额、占净资产/总资产比例、资产类别、直接/间接影响、无法量化部分 | 把无法量化写成 0 或 100% |
| 5 未知条件与证据缺口 | 明确哪些条件未取得证据（如载体内部持仓、实际杠杆、赎回条款、底层费率、估值方法） | 用假设补全后当作已确认 |
| 6 持续观察指标 | 由 AI 根据本产品结构提出指标、理由、数据来源、观察频率 | 套用固定指标清单、对所有产品写同一组指标 |

**产品类型不同，分析重点不同（示例，不是强制清单）：**

- 债券理财：信用、久期、杠杆、流动性、集中度、估值方法。
- FOF：基金嵌套、管理人集中、底层重合、双重收费、目标基金披露边界。
- ETF/ETF 联接：指数、成分股权重、衍生品、跟踪误差、PCF 与实际持仓差异。
- 货币基金/现金管理：流动性缓冲、剩余期限、信用质量、赎回压力。
- ABS/REITs：分层结构、资产池集中、现金流归集、项目公司股权与控制权。

分析结果写入 `x_extensions.analysis`（兼容扩展，不改变核心 Schema）；字段与示例见 `references/financial-analysis.md`。报告中的“金融分析”章节按需生成，不强制所有产品使用同一模板。

### 7.14 投资者决策问题的自主识别（按需，不得模板化）

AI 应根据产品类型、风险等级、实际持仓与费用条款，判断是否需要回答下列候选问题；**不是每个产品都要回答全部问题**：

1. 该产品的实际风险是否符合其风险评级？
2. 它是否适合作为现金管理替代品？
3. 收益是否足以补偿承担的信用、流动性和期限风险？
4. 产品名称、主题或 ESG 标签是否有可验证的投资约束？
5. 费用是否明显侵蚀收益？
6. 是否存在集中度或提前终止风险？
7. 产品规模变化是否可能影响运作？
8. 哪些指标值得持续观察？

回答规则：

- 有证据时给“已确认 / 较可能 / 无法确认”三档结论，并附证据。
- 证据不足时写“无法确认（原因）”，不得用常识补全。
- 问题不适用时写“不适用（原因）”，不得留空。
- 不得把候选问题变成固定八问模板；只保留与本产品实际结构和证据相关的问题。

### 7.15 费用与条款调查（v1.2.5，强制）

费用与关键条款是产品调查的一等对象，不是报告附录。必须主动检索并核对：

**费用侧：**

| 层级 | 必查项 | 处理 |
|---|---|---|
| 产品层 | 固定管理费、销售服务费、托管费、认购/申购费、赎回费、浮动管理费/业绩报酬 | 以当前产品说明书/合同原文为准 |
| 底层基金层 | 管理费、托管费、销售服务费、申赎费 | 有底层基金公开费率时按持有份额/净值权重折算 |
| 底层资管层 | 管理费、托管费、投顾费、业绩报酬 | 未披露时记 `NOT_DISCLOSED`，不得套用行业均值 |
| 其他 | 交易费、运营费、税费、估值调整 | 只在原文披露时计入 |

必须区分五种状态：`DISCLOSED`（已披露）、`NOT_DISCLOSED`（未披露）、`CALCULATED_FROM_UNDERLYING`（按底层公开费率计算）、`INDUSTRY_ESTIMATE`（按行业惯例估算，仅作情景）、`UNCONFIRMABLE`（无法确认）。

**计提基数是必查项：** 固定管理费、托管费通常按“产品资产净值”计提，销售服务费通常按“该类份额资产净值”计提。费率必须连同计提基数、公式和日期一起记录；**基数不同的费率不得直接相加**，要先乘各自基数换成金额，再除以同一分母。合计数只能是 `RECOMPUTABLE`（按公式复算）或 `REASONABLE_INFERENCE`（依赖分摊假设），不得标 `DISCLOSED`（原文没有“综合费率”这一行）。

**四个费用口径必须分列（v1.2.5）：**

| 口径 | 记录内容 | 不得混用为 |
|---|---|---|
| 合同名义费率 | 费率、计费基数、计提频率、支付对象、生效日 | 产品整体费率、期间实际费率 |
| 当前时点折算费率 | 某一时点的分项金额合计 ÷ 该时点产品净资产 | 整个期间的实际费用率 |
| 期间实际费用金额 | 期间内逐日/逐期实际计提金额 | 年费率 × 期末净资产 |
| 期间实际费用率 | 期间实际费用金额 ÷ 期间平均净资产 | 期末份额比例、静态折算率 |

只有取得每日/定期计提数据或期间平均净资产时，才能计算“期间实际费用率”。只有期末净资产时，必须标记 `PERIOD_EXPENSE_RATIO=NOT_COMPUTABLE`；期末份额比例不得当作整个期间的平均份额比例。费用按自然日计提、收益率按日期差年化时，必须写明天数口径差异。

**费用分摊证据：** 必须区分合同计提主体、产品实际支付主体、A/B 份额承担机制、内部会计分摊方式、投资者最终经济承担。不能仅因为管理费和托管费按产品整体净资产计提，就推断 A/B 份额一定按净资产比例分摊；没有合同条款、会计披露或其他有效证据时，标记 `ALLOCATION_METHOD=NOT_VERIFIED`，条件性计算只能展示，不能称为已核实份额费用。

**全口径费用：** 资料足够时建立分层模型：产品层费用 + 底层基金费用（按权重）+ 底层资管费用 + 其他可确认费用 = 可识别年化费用。每层必须写明计算基础、权重、期间和假设；底层费用未知时 `TOTAL_EXPENSE_RATIO=NOT_COMPUTABLE`，不得制造看似精确的综合费率，也不得用行业平均值或经验值填补。

**收益率口径：** 说明书通常定义单位净值为“扣除税费、销售服务费、托管费、管理费等后的净值”，此时净值增长率为费后口径，**不得再用收益率减费率**；费前收益还原只能标 `ESTIMATED`，并写明使用的是时点折算费率还是期间实际费率。收益率必须同时记录期间起止日、天数、份额类别与费前/费后口径；口径未核实时禁止做净收益比较。

**多份额对账：** 同一产品多份额共用组合，费前收益应相同；若披露的费后收益率差与费率差方向相反或量级不符，先还原费前收益并计算残差，记 `UNEXPLAINED` + 缺失材料 `NOT_RETRIEVED`，不得反推“高费率类别收益更高”。

**条款侧：** 申购条件、赎回条件、开放时间、到账时间、巨额赎回、暂停赎回、提前终止、份额类别终止、期限及流动性限制、管理人权限、投资者权益。

**提前终止条款必须逐项确认：** 适用对象（产品整体/某销售代码/某份额类别）、触发条件、管理人是否有选择权、通知要求、资金划付时间、实际影响。不得仅凭同系列产品条款推断当前产品适用；找不到说明书时，记录“产品说明书正文未取得（NOT_RETRIEVED）”、检索过程、访问失败信息和替代证据。

检索路径、费用模型、条款清单与失败记录格式见 `references/fee-and-terms.md`。费用与条款字段写入 `x_extensions.fees` / `x_extensions.terms`。

### 7.16 证据状态（v1.2.4，与来源等级、验证状态正交）

在 E1–E5 来源等级和 `verification_status` 之外，新增**证据状态**，回答“这条信息现在处于什么认识程度”：

| 机器值 | 中文 | 判定 |
|---|---|---|
| `DISCLOSED` | 已披露 | 原始公开文件明确披露 |
| `VERIFIED` | 已核验 | 已通过独立来源或可重复方法核实 |
| `RECOMPUTABLE` | 可复算 | 能根据公开数据重新计算 |
| `REASONABLE_INFERENCE` / `INFERRED` | 合理推断 | 有事实支持，但不是直接披露 |
| `ESTIMATED` | 估算 | 依赖假设或行业经验 |
| `NOT_DISCLOSED` / `UNDISCLOSED` | 未披露 | 公开资料没有给出 |
| `UNIDENTIFIED` | 未识别 | 现有资料无法判断具体性质 |
| `UNQUANTIFIED` / `NOT_QUANTIFIED` | 未量化 | 能识别对象，但金额或比例无法确认 |
| `CONFLICTED` / `CONFLICT` | 存在冲突 | 不同来源或证据不一致 |
| `NOT_VERIFIED` | 尚未验证 | 尚无足够验证证据 |
| `NOT_COMPUTABLE` | 无法计算 | 口径或数据不足，不能得出数值 |

调查状态与停止原因另用一套展示词，不得与证据状态混用：

| 机器值 | 中文 | 用途 |
|---|---|---|
| `PARTIAL` | 部分完成 | 调查/验证只完成一部分 |
| `STOP` | 停止继续穿透 | 停止原因，不是证据状态 |
| `PUBLIC_DISCLOSURE_BOUNDARY`（`REACHED`） | 已到达公开披露边界 | 说明停止是因为公开资料到头，不是风险为零 |
| `DATE_NOT_VERIFIED` | 日期未核实 | 净值/金额存在但日期无法确认 |

> 上表中的 `/` 别名只用于展示层，不改变机器枚举；写入 JSON 时仍使用主枚举值。2026-12-10 的净值日期未核实等场景，必须用 `DATE_NOT_VERIFIED`，不得默认等于持仓日。

硬规则：

- 不得把 `REASONABLE_INFERENCE` / `ESTIMATED` / `NOT_VERIFIED` 自动升级为 `VERIFIED`。
- `NOT_DISCLOSED` ≠ 不存在；`NOT_VERIFIED` ≠ 已核验；`NOT_COMPUTABLE` ≠ 0。
- 同一事实可以同时有来源等级（E1）与证据状态（`DISCLOSED`/`RECOMPUTABLE`），两者不互相替代。
- 面向用户时写“中文（机器值）”，机器字段保持不变；完整映射与禁用译法见 `references/evidence-status-zh.md`。

### 7.17 验证方式分类（v1.2.4，不得互相冒充）

除既有独立性等级外，必须标注实际采用的验证方式：

| 机器值 | 中文 | 能证明 | 不能证明 |
|---|---|---|---|
| `SAME_CONTEXT_SELF_CHECK` | 同一会话自检 | 字段自洽、明显笔误 | 独立复核 |
| `INDEPENDENT_PROGRAM_RECHECK` | 独立程序重新计算 | 金额、比例、合计可复算 | 语义判断正确 |
| `INDEPENDENT_SOURCE_CROSSCHECK` | 独立来源交叉核验 | 披露事实与另一来源一致 | 计算正确、语义正确 |
| `FRESH_CONTEXT_RECHECK` | 新上下文复核 | 同模型重读原文的复核 | 不同模型独立 |
| `INDEPENDENT_MODEL_VERIFICATION` | 不同模型复核 | 另一模型的独立判断 | 人工专家复核 |
| `INDEPENDENT_ENVIRONMENT_RECHECK` | 不同执行环境复核 | 环境/平台层面可重复 | 模型或方法独立 |
| `INDEPENDENT_AGENT_VERIFICATION` | 独立 Agent 验证 | 独立上下文与权限的复核 | 不同模型（除非同时满足） |
| `HUMAN_EXPERT_REVIEW` | 专家复核 | 人工专业判断 | 程序复算正确 |

“方法学独立性”是附加属性（`method_independence_note`），不是等级；同一数据换一种算法但仍是同一人/同一上下文，不得写成独立验证。完整说明见 `references/verification-levels.md`。

### 7.18 资管载体清单与规则路由（v1.2.5，强制）

嵌套载体必须逐项登记到 `x_extensions.carriers`，不能用“7 个载体”一句替代清单。每条至少包含：原始名称、管理人、法律形式、法律形式状态与依据、载体类别、金额、占净资产比例、适用规则包、规则包状态、规则空白、未确认事项。

**统计口径：**

- 载体总数 = 去重后的逐项清单数量；分类数量之和必须等于总数。
- 管理人数量单独统计；同一管理人管理的多个载体分别计数；同一载体多个标签只计一次。
- 未确认法律形式的载体单独统计，不得强行归入某一类别。
- 报告生成前必须跑一致性检查；分类合计与总数不一致时输出明确错误/警告，不得静默出报告。

**法律形式证据优先级：**

1. 产品合同或正式法律文件；
2. 官方登记信息（如基金业协会、理财登记系统、信托登记）；
3. 管理人官方披露；
4. 托管人或其他权威机构披露；
5. 其他可靠公开资料。

名称推断只能作为待核验线索，状态记 `INFERRED`，不得记 `CONFIRMED`。法律形式无法确认时记 `UNKNOWN` 并写明已尝试来源。

**Rule Pack 路由：**

- AI 根据实际法律结构选择规则包，并写入选择理由与证据；程序只检查规则包是否存在、是否完整加载、版本是否正确。
- 证券公司资产管理计划、信托计划、期货公司资产管理计划分别适用不同法律规则；不得因管理人都含“国泰君安”等品牌词就套用同一规则包。
- 当前规则库没有独立期货资管规则包时：不得虚构；不得把 `SECURITIES_AM_RULES` 视为完全等价；可复用通用穿透要求，但必须登记 `rule_gaps` 与 `RULE_PARTIAL`。
- 新增规则包不属于本轮授权范围；发现真实、可证明且具有普遍意义的规则缺口时，只登记候选事项，不擅自扩张。

### 7.19 中文输出与机器接口边界（v1.2.5，强制）

面向中文用户的 Skill 说明、调查记录、报告标题、章节标题、事实说明、金融分析、风险传导、未知条件、观察指标、停止理由、验证结果与最终结论，默认使用自然、准确的简体中文。

必须保持英文、不得翻译的内容：

- JSON 键名、Schema 属性、API 字段、程序函数名；
- 枚举值、Rule Pack ID、程序包名、文件路径、机器识别常量；
- 测试断言中的固定字符串、证券代码、产品代码、原始披露文件标题。

中文化不得改变原始证据：

- 原始产品名称、法律主体名称、合同名称、法规名称、披露文件标题、金额与代码原样保留；
- 必要时应写成“中文解释（原文名称）”；
- 翻译不确定的法律或金融术语保留原文并注明待核验；
- 不得因为中文化把“未披露”写成“没有”，把“尚未验证”写成“已确认”。

展示层统一写法：`中文（机器值）`，例如 `尚未验证（NOT_VERIFIED）`；机器字段仍写 `NOT_VERIFIED`。完整映射见 `references/evidence-status-zh.md`。

## 8. 按需加载

| 需要做什么 | 读取 |
|---|---|
| 整体架构、AI 与 Python 职责边界、手工算法 | `references/architecture.md` |
| 产品类型识别与规则路由、C01–C16 类别映射 | `references/product-routing.md` |
| 调查深度 / 任务类型 / 交付物矩阵 | `references/investigation-modes.md` |
| 未知与新型结构处理、规则扩展建议 | `references/unknown-structure-protocol.md` |
| 验证独立性、结果码、遗漏发现 | `references/verification-protocol.md` |
| 工具能力自检与降级声明 | `references/tool-capability-probe.md` |
| AI 能力测试入口与用例协议 | `references/ai-capability-test.md`、`ai-tests/PROTOCOL.md` |
| 规则包清单与加载入口 | `rule_packs/RULE-PACK-INDEX.json` |
| 产品专项调查规则（12 项必备内容） | `rule_packs/<产品类型>/RULES.md`（按当前节点类型加载） |
| 覆盖状态与真实案例证据 | `coverage_matrix/product-coverage-matrix.json` |
| 官方资料来源与优先级 | `references/source-priority.md` |
| 资产分类、类别级资产、主体属性 | `references/asset-taxonomy.md` |
| 金额模型、份额推定、视图去重、五分区 | `references/look-through-rules.md` |
| 债券主档与发行人映射 | `references/bond-master.md` |
| 证据等级、归档、冲突、检索失败 | `references/evidence-rules.md` |
| 原始资料归档状态（ORIGINAL_ARCHIVED / EXCERPT_ARCHIVED / URL_ONLY / ACCESS_FAILED / NOT_AVAILABLE / PENDING_RETRIEVAL） | `references/evidence-rules.md` §归档状态 |
| 时效策略与历史快照 | `references/freshness.md` |
| 城投/房地产/信用/集中度风险 | `references/risk-classification.md` |
| 执行 V01–V49、PS-*、三轮收敛 | `references/verification-rules.md` |
| 金融分析推理链、投资者问题识别、观察指标 | `references/financial-analysis.md` |
| 费用分层、全口径费用、条款与提前终止调查 | `references/fee-and-terms.md` |
| 调查范围与完成程度、四层覆盖率语义 | `references/coverage-semantics.md` |
| 证据状态中文映射、机器枚举保护 | `references/evidence-status-zh.md` |
| 验证方式分类与独立性边界 | `references/verification-levels.md` |
| 写报告、控制篇幅、禁用表述 | `references/report-specification.md` |
| 跨模型接续、版本迁移（v1.1/v1.2.0 → 1.2.1）、跨期比较 | `references/archive-and-interop.md` |
| 数据结构 | `schemas/*.schema.json` |
| 报告/台账模板 | `templates/*` |
| 复算与校验 | `scripts/*.py` |
| 换平台部署 | `adapters/<platform>/ADAPTER.md` |

单次调查建议最多加载 4 个参考文件。

## 9. 输出物

标准档案由 `scripts/build_investigation.py` 自动生成：

```text
Investigations/<产品>_<编码>_<调查日>/
├── 01_原始资料/        dossier.json, MISSING-ARCHIVES.json, 可取得原件副本
├── 02_结构化持仓/      holdings.json, holdings.csv, asset_relationships.json,
│                       exposure_summary.json, asset-graph.mmd
├── 03_证据索引/        evidence_index.json/.csv, evidence-register.csv,
│                       source_manifest.json, retrieval_plan.json
├── 04_调查报告/        report.json, report.md
├── 05_验证记录/        verification.json, validation_results.json, test_results.json
├── 06_历史比较/        history.json, comparison.json
└── MANIFEST.json
```

不得人工补写 `report.md`、`evidence-register.csv` 等派生文件；人工判断写入 dossier，再重建。

`report.md` 默认使用简体中文：标题、章节、事实说明、金融分析、风险传导、未知条件、观察指标、停止理由与验证结论均为中文；JSON 键名、枚举、Rule Pack ID、产品代码与原始资料标题保持原文。v1.2.5 起重建时会同时写出 `05_验证记录/report_consistency.json`，对载体数量、费用口径、日期与档案数据做一致性核对；不一致时在 `report.md` 的局限性段落输出警告，不静默取数。

## 10. 命令（全部可选）

有代码执行能力时，下列脚本只用于确定性计算与结构校验，**没有任何一步是调查前置条件，也没有任何一步可以产出金融结论**：

```bash
# 可选：审计 AI 写出的分类字段（缺失/非法只报 finding，不生成分类）
python scripts/classify_product.py --input dossier.json --out classification_audit.json
# 可选：按 AI 指定的 pack_id 加载规则包并审计选择记录（不路由、不继承）
python scripts/route_rules.py --dossier dossier.json --out routing_audit.json
python scripts/route_rules.py --pack ETF_RULES --out pack_load.json
# 确定性校验
python scripts/validate_holdings.py --dossier dossier.json
python scripts/validate_evidence.py --dossier dossier.json --root .
python scripts/run_verification.py --dossier dossier.json --out verification.json
python scripts/validate_b1_extensions.py --dossier dossier.json --require --out b1_validation.json
python scripts/validate_product_specific.py --dossier dossier.json --out product_validation.json
# v1.2.5：费用口径复算（合同费率/时点折算/期间实际分列，不替 AI 选结构）
python scripts/calc_fees.py --dossier dossier.json --out fee_analysis.json
# v1.2.5：资管载体清单与计数一致性（不预设分类）
python scripts/check_carriers.py --dossier dossier.json --out carrier_check.json
# v1.2.5：五类日期语义与净值快照校验
python scripts/validate_dates.py --dossier dossier.json --out date_check.json
# v1.2.5：旧档案净值语义迁移（保留原档案，无法确认日期标 DATE_NOT_VERIFIED）
python scripts/migrate_nav_semantics.py --input old/dossier.json --out migrated/dossier.json
# v1.2.5：报告与结构化档案一致性（报告内嵌 CARRIER/FEE/DATE 摘要标记）
python scripts/check_report_consistency.py --dossier dossier.json --report report.md
# 档案与清单
python scripts/build_investigation.py --dossier dossier.json --out Investigations --slug <产品目录名>
python scripts/check_deliverables.py --dir Investigations/<档案>
python scripts/diff_cross_platform.py --left a.json --right b.json --out cross_platform_diff.json
python scripts/compare_versions.py --old old.json --new new.json --out version_diff.json
# 迁移：不生成分类/路由，缺什么登记 gap
python scripts/migrate_dossier.py --input old/dossier.json --from 1.1 --to 1.2.2 --out migrated/ --timestamp 2026-12-12T10:00:00+08:00
```

`classify_product.py` / `route_rules.py` 的退出码 1 表示存在 ERROR 级 finding（如分类缺失、规则包不存在），0 表示审计通过；`--lenient` 可强制 0，但不得用于验收。

`build_investigation.py --out` 指向 `Investigations` 且 `--slug` 给产品目录名；若 `--out` 已指向产品目录本身，脚本不会再追加一层同名目录。

无代码执行能力时：按 `references/architecture.md` 手工算法表计算，声明 `capabilities.code_exec=false`，报告标注“数值未经脚本复核”，不得省略覆盖率与校验。

## 11. 验证与收敛

1. 生成阶段自检：字段齐全、枚举合法、日期一致、金额明细存在。自检不得写入 `routing_trace` 或分类结论。
2. 独立验证：新上下文/新模型，输入冻结后的原始证据与档案数值，执行 V01–V49 + PS-*。验证器必须能报告 `GENERATOR_OMISSION`（生成器漏项），不得只核对已有条目；同时标注实际验证方式（§7.17）。
3. 复核收敛：逐项处理 FAIL/PARTIAL/CONFLICT；修正、补证或降级；最多 3 轮。
4. 门禁：存在未解释 FAIL 或未处理 CONFLICT 时，报告首行 `CONVERGENCE: NOT_CONVERGED`。
5. `NOT_VERIFIABLE` 不得当 `PASS`；`PARTIAL` 不得自动折算为通过。
6. 每份验证记录必须写明独立性等级（见 7.9）和验证方式（见 7.17）。同一会话自检只能写 `SAME_CONTEXT_SELF_CHECK`，不得写成独立验证；独立程序复算只能证明数值，不得写成语义复核。

## 12. 平台无关声明

本 Skill 不假定特定厂商工具。搜索、网页读取、PDF 解析、代码执行、文件写入由平台提供；缺失时按 `adapters/` 降级并披露缺口。核心规则、字段、枚举不得因平台改变。

七个适配目标：OpenAI、Gemini、Claude、GLM、Kimi、DeepSeek Harness、Generic。静态 Adapter 只证明接口配置，不证明跨平台实际一致；真实一致性必须用同一资料双平台执行并输出结构 diff。

## 13. 快速开始

```text
使用 financial-look-through。
调查对象：<产品全称 / 登记编码 / 基金代码>
执行模式：L2
重点调查：底层资产、嵌套载体、最终发行人、城投/房地产敞口、未穿透项
要求：先分类再路由；官方资料优先；金额口径可勾稽；证据可追溯；独立验证；不推测补全；输出标准档案与五分区覆盖率；日期、费用与载体口径按 §6.2–§6.4 分列；最终报告用简体中文（机器字段保留英文）。
```

详细字段与判定以 `DESIGN.md` 为准；本文件与参考文件冲突时，以设计书为准。

