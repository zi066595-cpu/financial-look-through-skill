# 金融资产分类标准（asset-taxonomy）

版本 1.2.1 ｜ 适用：`assets[].asset_class`、报告 B 段聚合、风险归属 ｜ 上级文件：`DESIGN.md`

## 1. 为什么不能只用一个“类别”

同一笔持仓同时具有四种属性，混在一个字段里会导致跨平台结果不可比：

| 维度 | 字段 | 回答的问题 | 示例 |
|---|---|---|---|
| 工具类别 | `asset_class` | 这是什么东西（工具形态） | 企业信用债 / 信托计划 / 股票 |
| 图节点角色 | `node_type` | 它在关系网里扮演什么角色 | `BOND` / `TRUST` / `ISSUER` |
| 主体属性 | `issuer_sector` | 谁发行的、什么行业属性 | 城投平台 / 房地产 / 产业 |
| 风险线索 | `risk_flags[]` | 需要关注什么（**仅为线索**） | `R01` 城投 / `R02` 房地产 |

**强制规则：**

1. `asset_class` 只描述工具形态，**不因发行人属性而改变**。同一只企业债，不会因为后来证实发行人是城投平台就从 `B05` 变成“城投债类别”。
2. “城投债敞口/房地产债敞口”是**报告聚合口径**，由 `issuer_sector` + `issuer_sector_status` 聚合得出，不是资产类别。
3. `risk_flags` 仅是调查线索，不构成风险结论；最终结论只来自 `risks[]`（见 `risk-classification.md`）。
4. 分类必须保留 `asset_name_raw`；标准类别不得覆盖原始披露。

## 2. 编码规则

- 一级：单个大写字母 `A`–`H`。
- 二级：字母 + 两位数字，如 `B05`。
- 三级（可选，仅用于内部分析）：`B05.01`，不得写入 `asset_class` 字段。
- 新增类别：只能追加未使用代码，禁止改变既有代码语义；变更记入 `CHANGELOG.md` 并升次版本号。
- 一个资产只能有一个 `asset_class`；多重属性用 `issuer_sector`、`risk_flags`、`tags[]` 表达。

## 3. 一级分类

| 代码 | 名称 | 范围 | 是否可为“最终资产” |
|---|---|---|---|
| A | 现金及等价物 | 存款、货币基金、同业、库存现金 | 是 |
| B | 债券 | 各类债券与资产支持证券 | 是（需继续追发行人） |
| C | 权益类 | 股票、股权、优先股、REITs | 是（需继续追主体） |
| D | 资管产品与载体 | 理财、信托、基金、资管计划、专户 | **否**（必须继续穿透或标记未披露） |
| E | 非标债权与另类 | 信托贷款、委托贷款、保理、租赁、项目 | 是（需追债务人） |
| F | 商品与衍生品 | 商品、利率/信用/外汇衍生品 | 是 |
| G | 其他资产 | 应收利息、待摊、其他应收 | 是（通常无需穿透） |
| H | 未识别 | 未披露、名称无法映射、未知 | 否 |

## 4. 二级分类明细

### A 现金及等价物

| 代码 | 名称 | 定义与识别点 | 常见误分类 |
|---|---|---|---|
| `A01` | 银行存款 | 活期/定期/大额存单/结构性存款；以银行信用为基础 | 把“结构性存款”当作衍生品（应 A01 + `embedded_derivative: true`） |
| `A02` | 货币市场基金 | 基金形态、投资短期货币工具；有基金代码与管理人 | 归入 `D03`（它是基金，但按现金等价物管理更符合风险口径；若需保留载体属性，用 `node_type=FUND` + `asset_class=A02`） |
| `A03` | 同业存放/逆回购/拆放 | 金融机构间短期资金往来 | 与 `B04` 同业存单混淆（存单是券，归 B04） |
| `A04` | 库存现金 | 账面现金 | 与 `A01` 混用 |
| `A99` | 其他现金等价物 | 上述之外的短期高流动性资产 | — |

### B 债券

| 代码 | 名称 | 定义与识别点 | 常见误分类 |
|---|---|---|---|
| `B01` | 国债 | 财政部发行 | — |
| `B02` | 地方政府债券 | 省级政府发行的一般债/专项债，有债券代码 | 与 `B07` 城投债混淆（政府债 vs 平台债是不同信用主体） |
| `B03` | 政策性金融债 | 国开行、农发行、进出口行发行 | 归入 `B04` |
| `B04` | 金融机构债 | 银行/保险/券商/其他金融机构发行，含二级资本债、同业存单 | 与 `B05` 企业债混淆 |
| `B05` | 企业信用债（产业类） | 非金融企业发行；发行人属性未确认时默认归此 | 直接按名称写“城投债”（应先确认 `issuer_sector`） |
| `B06` | 企业信用债（房地产类） | 仅当发行人房地产属性已确认时使用 | 名称含“地产”即归类（错，需主营收入证据） |
| `B07` | 企业信用债（城投类） | 仅当发行人城投属性已按四维规则确认时使用 | 国资背景即归类（错） |
| `B08` | 资产支持证券（ABS/ABN） | 有分层结构、由专项计划/信托发行 | 当作普通企业债（会丢失分层与原始权益人） |
| `B09` | 境外债券 | 境外发行、外币计价 | 未做汇率折算即与境内债相加 |
| `B10` | 可转债/可交换债 | 含转股权/交换权 | 当作纯债（忽略股性） |
| `B99` | 其他债券 | 上述之外 | 用 `B99` 逃避分类 |

**永续债、二级资本债、项目收益债**：不单列类别，分别归入 `B05/B06/B07`（按发行人）或 `B04`，用 `tags[]` 标注 `PERPETUAL`、`SUBORDINATED`、`PROJECT_REVENUE`。

### C 权益类

| 代码 | 名称 | 定义与识别点 | 常见误分类 |
|---|---|---|---|
| `C01` | 境内上市股票 | 有证券代码 | — |
| `C02` | 境外上市股票 | 境外代码、外币 | 未换汇即合并 |
| `C03` | 优先股 | 有优先受偿安排 | 当作普通股 |
| `C04` | 未上市股权/股权投资基金份额 | 无公开报价，需评估或成本法 | 当作上市股票估值 |
| `C05` | 公募 REITs | 交易所上市、有基金代码 | 当作不动产直接持有 |
| `C99` | 其他权益 | — | — |

### D 资管产品与载体（**不得作为最终资产**）

| 代码 | 名称 | 判定要点 |
|---|---|---|
| `D01` | 银行理财产品 | 理财登记编码、管理人、有净值/份额 |
| `D02` | 信托计划 | 信托登记编号、受托人、信托合同 |
| `D03` | 公募基金 | 基金代码、基金管理人、定期报告 |
| `D04` | 私募基金 | 基金业协会备案、管理人 |
| `D05` | 券商资管计划 | 备案编号、管理人 |
| `D06` | 保险资管产品 | 登记编号、管理人 |
| `D07` | 期货/衍生品资管 | 备案、策略说明 |
| `D08` | 基金专户/单一资产管理计划 | 备案、合同 |
| `D99` | 其他资管载体 | 有独立净值与管理者 |

**载体五条判定（满足 3 条以上即判为载体）：**

1. 有独立的产品编码/备案号/登记编号。
2. 有独立管理人（非发行人自身）。
3. 有份额/净值/单位净值概念。
4. 有定期披露的持仓或资产配置。
5. 合同/说明书表明其“投资于”其他资产。

**反例（不得判为载体）：** “信托贷款”（是 `E01` 非标债权）；“委托理财款”（若为 `D01` 需有产品编码，否则 `E99`）；“资管产品收益权”（是 `E08` 收益权，不是载体）。

### E 非标债权与另类

| 代码 | 名称 | 定义与识别点 |
|---|---|---|
| `E01` | 信托贷款 | 信托公司发放的贷款，融资方为债务人 |
| `E02` | 委托贷款 | 委托方—受托银行—借款方三方结构 |
| `E03` | 应收账款/保理 | 基于应收账款的融资 |
| `E04` | 融资租赁 | 租赁债权 |
| `E05` | 债权投资计划 | 保险资管等发行的债权计划 |
| `E06` | 不良资产/特殊机会 | 折扣受让的债权包 |
| `E07` | 不动产/基础设施项目 | 直接项目权益或项目公司股权 |
| `E08` | 收益权/收费权 | 收费权、租金收益权等 |
| `E99` | 其他非标 | 含收益凭证等 |

**非标判定：** 不在交易所/银行间标准化交易、无公开二级市场报价、以合同约定现金流为主。判定后必须记录融资方/债务人；无法识别时 `node_type=DEBTOR` 且状态 `UNDISCLOSED`。

### F 商品与衍生品

| 代码 | 名称 | 说明 |
|---|---|---|
| `F01` | 商品 | 黄金、原油、农产品等现货/期货 |
| `F02` | 利率衍生品 | 利率互换、国债期货 |
| `F03` | 信用衍生品 | CDS、信用联结票据 |
| `F04` | 外汇 | 外汇远期、掉期 |
| `F99` | 其他衍生品 | 雪球、收益互换等 |

衍生品必须记录名义本金与对手方（可得时）；名义本金不得当作敞口金额直接使用。

### G 其他资产

| 代码 | 名称 | 说明 |
|---|---|---|
| `G01` | 应收利息 | 应计利息 |
| `G02` | 待摊费用/预付 | — |
| `G03` | 其他应收款 | — |
| `G99` | 其他 | 需在 `asset_name_raw` 保留原披露 |

### H 未识别

| 代码 | 名称 | 使用条件 |
|---|---|---|
| `H00` | 未披露 | 报告明确写“其他资产”且无明细 |
| `H01` | 名称无法映射 | 名称模糊、简称无对应编码 |
| `H99` | 未知 | 信息不足且无法归入以上 |

`H` 类必须进入 `gaps[]`，写明金额、占比、原因、已尝试的检索路径。**禁止**把 `H` 类资产按经验塞进 `B`/`E`。

## 5. 主体属性 `issuer_sector`

| 代码 | 名称 | 判定依据 |
|---|---|---|
| `LOCAL_GOVERNMENT` | 地方政府 | 政府本身发行（如地方债） |
| `GOVERNMENT_FINANCING_PLATFORM` | 城投平台 | 四维规则 ≥2 维且含股权/业务维（见 `risk-classification.md`） |
| `REAL_ESTATE` | 房地产 | 主营收入/项目属性证据 |
| `FINANCIAL_INSTITUTION` | 金融机构 | 金融牌照与业务 |
| `INDUSTRIAL_CORPORATE` | 产业企业 | 市场化经营为主 |
| `UTILITY_INFRASTRUCTURE` | 公用事业/基础设施 | 供水、燃气、交通等 |
| `SOVEREIGN_SUPRANATIONAL` | 主权/超主权 | 国债、政策性金融债 |
| `OTHER` | 其他 | — |
| `UNKNOWN` | 未知 | 默认；不得猜测 |

**状态字段：** `issuer_sector_status` ∈ `CONFIRMED / PROBABLE / SUSPECTED / UNKNOWN`。报告中的“城投敞口”只统计 `CONFIRMED`，`PROBABLE` 单列，`SUSPECTED` 只作线索。

## 6. 分类优先级（边界规则）

1. 先判“是否载体”（D 类），再判工具形态；载体不得因名称含“债券”而归入 B。
2. 有价证券以**登记代码**为准：ABS → `B08`；可转债 → `B10`；同业存单 → `B04`。
3. 存款类优先 `A01`；货币基金可 `A02`（保留 `node_type=FUND`）。
4. 同一资产既符合“基金”又符合“现金等价物”时，按**风险实质**归类，并在 `tags[]` 标注另一属性。
5. 结构化产品（雪球、收益凭证）按**主要风险来源**归类：挂钩债权的归 `E99`，挂钩衍生品的归 `F03/F99`，并记录 `underlying_index`。
6. 名称含“信托”但无产品编码、无净值 → `E01` 信托贷款，不是 `D02`。
7. 名称含“理财”但为银行自营投资组合、无产品编码 → 不是 `D01`，按实际持仓资产归类。
8. 无法确定时用 `H01`，不得用“最接近”的类别。
9. 不得因金额小就省略分类；所有持仓必须有 `asset_class`。
10. 分类变更必须记录 `reclassification_log`（旧值、新值、依据、时间、运行 ID）。

## 7. 报告聚合映射

| 报告口径 | 聚合方式 |
|---|---|
| 债券 | `asset_class` 前缀 `B` |
| 信托计划 | `asset_class = D02` |
| 公募基金 | `asset_class = D03` |
| 非标资产 | `asset_class` 前缀 `E` |
| 现金及存款 | `A` |
| 权益 | `C` |
| 其他 | `F/G/H` |
| **城投债敞口** | `asset_class` 前缀 `B`/`E` 且 `issuer_sector = GOVERNMENT_FINANCING_PLATFORM` 且状态 `CONFIRMED`（或单列 PROBABLE） |
| **房地产债敞口** | `issuer_sector = REAL_ESTATE` 且状态 `CONFIRMED` |
| 区域集中度 | `region_code` 聚合 |
| 行业集中度 | `industry_code` 聚合 |

聚合结果必须注明“按已确认主体属性统计”，并列出未确认部分，不得把未确认计入分子。

## 9. v1.2.0 产品类型分类（PRODUCT_TYPE）

产品类型与资产类别是两套维度，不得混用。

### 9.1 L1 一级类别

`BANK_WEALTH_MANAGEMENT`、`PUBLIC_MUTUAL_FUND`、`TRUST_PRODUCT`、`SECURITIES_ASSET_MANAGEMENT`、`INSURANCE_ASSET_MANAGEMENT`、`PRIVATE_FUND`、`REIT`、`BOND`、`STOCK`、`CASH_AND_DEPOSIT`、`STRUCTURED_PRODUCT`、`ASSET_SECURITIZATION`、`OTHER_FINANCIAL_PRODUCT`。

### 9.2 L2 二级类别

- 银行理财：`FIXED_INCOME_WEALTH`、`EQUITY_WEALTH`、`HYBRID_WEALTH`、`CASH_MANAGEMENT_WEALTH`、`CLOSED_END_WEALTH`、`OPEN_END_WEALTH`、`MINIMUM_HOLDING_WEALTH`。
- 公募基金：`EQUITY_FUND`、`HYBRID_FUND`、`BOND_FUND`、`MONEY_MARKET_FUND`、`INDEX_FUND`、`ETF`、`ETF_FEEDER_FUND`、`FOF`、`QDII_FUND`、`COMMODITY_FUND`、`REIT_FUND`、`OTHER_PUBLIC_FUND`。
- 信托：`TRUST_PLAN`（单一资金/集合资金是属性，不是新 L2）。
- 其他：券商资管、保险资管、私募基金、REIT、债券、股票、现金、结构化产品、其他。
- 资产证券化（B+1 / SC-08）：`ASSET_SECURITIZATION` 为一级大类，L2 下设 `ABS`、`ABN`、`OTHER_ASSET_SECURITIZATION`；`STRUCTURED_PRODUCT` 作为历史兼容值保留，不得自动改写。交易所 ABS 与银行间 ABN 必须分列，法律形式与经济实质分别记录。

### 9.3 L3 属性

复制方式：`PHYSICAL_REPLICATION`、`SAMPLING_REPLICATION`、`SYNTHETIC_REPLICATION`。
市场：`DOMESTIC_ETF`、`CROSS_BORDER_ETF`、`BOND_ETF`、`STOCK_ETF`、`COMMODITY_ETF`。
管理：`ACTIVE_MANAGEMENT`、`PASSIVE_MANAGEMENT`、`INDEX_TRACKING`。
结构：`FEEDER_STRUCTURE`、`MASTER_FEEDER_STRUCTURE`、`MULTI_LAYER_FUND`、`CLOSED_END`、`OPEN_END`。

属性可叠加，不得用一个标签覆盖全部特征。

## 10. 类别级资产 `CATEGORY_LEVEL`

当产品只披露“资产类别 + 金额/比例”，未披露逐笔主体时，使用 `category_assets[]`，不得虚构逐笔资产。

必填：

`category_id`、`category_type`、`category_name`、`category_amount`、`category_ratio`、`reporting_period`、`disclosure_level`、`source_id`、`evidence_id`、`lookthrough_status`、`amount_detail`。

支持类别：银行存款、同业存单、国债、地方政府债、金融债、二级资本债、永续债、企业债、公司债、中期票据、短期融资券、信托贷款、委托贷款、应收账款、消费贷款资产池、住房贷款资产池、股票、ETF、公募基金、REITs、其他。

规则：

1. 类别金额与原始披露一致；`amount_detail` 必须可核算。
2. 类别比例以产品净资产为分母；与金额不符时 F028。
3. `per_instrument_status=UNAVAILABLE` 表示无逐笔主体；不得填银行/发行人名称。
4. 类别金额进入 `identified_unresolved`，不得进入 `penetrated`。
5. `lookthrough_status=FULL` 但无 `instrument_ids` 时 F028，禁止冒充逐笔。
6. 类别资产不参与资产图路径计算；只参与组合统计与五分区。
7. 类别金额合计不得超过产品净资产。

## 11. 三个维度必须分开

| 维度 | 字段 | 说明 |
|---|---|---|
| 资产类型 | `asset_class` / `category_type` | 工具形态，不含风险 |
| 主体属性 | `node_type`、`entity_type`、`issuer_sector` | 谁发行/承担债务 |
| 风险分类 | `risk_flags[]`、`risks[].category` | 调查线索与结论，不得由名称推定 |

同一笔地方国企公司债：资产类型是债券；主体属性可能是地方国企；风险分类可能是城投风险。三者分别取证，不得互相替代。

## 12. 扩展流程

1. 提出新类别（代码、定义、识别点、反例、影响的报告口径）。
2. 检查是否可用现有类别 + `tags[]` 表达；能用则不新增。
3. 新增仅追加代码，更新本文件与 `asset.schema.json` 枚举。
4. 升次版本号，写入 `CHANGELOG.md`。
5. 回归测试：旧夹具分类结果不变。

## 18. 资产类别与风险属性（v1.2.1）

资产类别回答"这是什么工具"，风险属性回答"它带来什么风险"。两者不得互相推导。

| 层 | 允许取值示例 | 禁止 |
|---|---|---|
| 资产类别 `asset_class` / `category_type` | BOND、CORPORATE_BOND、FINANCIAL_BOND、GOVERNMENT_BOND、TRUST_LOAN、ABS、BANK_DEPOSIT、MEDIUM_TERM_NOTE、ENTERPRISE_BOND | 用作风险结论 |
| 风险属性 `risk_attributes` | LGFV_EXPOSURE、REAL_ESTATE_EXPOSURE、LOW_RATING_CREDIT、REGIONAL_CONCENTRATION、INDUSTRY_CONCENTRATION、LIQUIDITY_RISK、MATURITY_MISMATCH | 无依据批量打标 |

规则：

1. `CORPORATE_BOND ≠ LGFV_EXPOSURE`；中票、企业债只是城投线索，须有主体/募集资金/区域证据才能确认。
2. 类别级资产可登记潜在风险（`SUSPECTED`/`UNKNOWN`），不得直接 `CONFIRMED`。
3. 排除风险（`EXCLUDED`）必须写 `exclusion_basis`，不得用类别不符作为排除理由。
4. ETF 名称含"城投债"只说明跟踪指数，不说明全部持仓都是城投债；须以实际持仓/募集说明书为准。
5. 未知风险保持 `UNKNOWN`，报告中不得表述为"无风险"。
