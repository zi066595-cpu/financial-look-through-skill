# 产品类型识别与规则路由（product-routing v1.2.5）

版本 1.2.5 ｜ 适用：AI 主导的产品识别、规则包选择、嵌套载体再识别 ｜ 上级：`DESIGN.md`

## 1. 识别必须先于检索

任何调查在正式检索与穿透前必须完成：

1. 取得产品名称、代码/登记编码或链接。
2. 查询官方登记信息与管理人/发行人资料。
3. 核对法律形式与实际产品类型。
4. 判断特殊子类型与属性。
5. 输出分类结果、置信度、证据。
6. 由 AI 按第 4 节规则包注册表加载对应规则包（脚本只做结构校验，不做路由决定）。

不得仅凭名称关键词定类型：

- 名称含 “ETF” ≠ 已确认 ETF；
- 名称含 “指数” ≠ 一定是 ETF；
- 名称含 “债券” ≠ 一定是债券基金；
- 名称含 “信托” ≠ 调查对象一定是信托产品本身。

**管理人类型 ≠ 产品法律形式（v1.2.5）：** 证券公司资管、期货公司资管、信托计划、公募基金是不同法律形式；管理人名称相同或品牌相同，不构成套用同一规则包的理由。期货公司资产管理计划不得自动套用 `SECURITIES_AM_RULES` 并声明完全覆盖。

**载体清单与产品分类分开：** 产品分类回答“本产品是什么”，载体清单回答“本产品持有哪些资管载体、各自是什么法律形式”。两者不得互相替代，也不得用管理人数量代替载体数量。

## 2. 三级分类

L1：`BANK_WEALTH_MANAGEMENT`、`PUBLIC_MUTUAL_FUND`、`TRUST_PRODUCT`、`SECURITIES_ASSET_MANAGEMENT`、`INSURANCE_ASSET_MANAGEMENT`、`PRIVATE_FUND`、`REIT`、`BOND`、`STOCK`、`CASH_AND_DEPOSIT`、`STRUCTURED_PRODUCT`、`OTHER_FINANCIAL_PRODUCT`。

L2：见 `product-type-registry.json`，例如 `ETF`、`ETF_FEEDER_FUND`、`FOF`、`BOND_FUND`、`MONEY_MARKET_FUND`、`INDEX_FUND`、`QDII_FUND`、`REIT_FUND`、`EQUITY_FUND`、`HYBRID_FUND`。

L3 属性：复制方式、市场、管理方式、结构。属性可叠加，不得用单一标签覆盖全部特征。

## 3. 分类状态

`CONFIRMED`、`PROBABLE`、`AMBIGUOUS`、`CONFLICTED`、`UNAVAILABLE`。

- 只有 `CONFIRMED` 允许进入对应规则包的完整调查。
- `PROBABLE` 可做有限预调查，保留不确定性。
- `AMBIGUOUS`/`CONFLICTED` 不得强行选择专业规则包并输出确定性结论。
- 信息不足时要求补充产品代码、登记编码或官方链接。

分类变更必须记录原分类、变更原因、证据、时间；不得覆盖历史。

## 4. 规则包注册表（C01–C16）

覆盖状态与 `coverage_matrix/product-coverage-matrix.json` 保持一致；**状态分层，不合并**。

| 编号 | 产品类别 | 默认参考包（AI 可偏离，须写 basis） | 注册表 `product_type` | RULE_COVERAGE |
|---|---|---|---|---|
| C01 | 银行理财 | `BANK_WEALTH_RULES` | `BANK_WEALTH` / `FIXED_INCOME_WEALTH` 等 | RULE_COMPLETE |
| C02 | 公募股票基金 | `PUBLIC_FUND_RULES` | `EQUITY_FUND` | RULE_COMPLETE |
| C03 | 公募混合基金 | `PUBLIC_FUND_RULES` | `HYBRID_FUND` | RULE_COMPLETE |
| C04 | 公募债券基金 | `BOND_FUND_RULES` | `BOND_FUND` | RULE_COMPLETE |
| C05 | 货币市场基金 | `MONEY_MARKET_FUND_RULES` | `MONEY_MARKET_FUND` | RULE_COMPLETE |
| C06 | ETF | `ETF_RULES` | `ETF` | RULE_COMPLETE |
| C07 | ETF 联接基金 | `ETF_FEEDER_RULES` | `ETF_FEEDER_FUND` | RULE_COMPLETE |
| C08 | FOF | `FOF_RULES` | `FOF` | RULE_COMPLETE |
| C09 | 信托计划 | `TRUST_RULES` | `TRUST_PLAN` / `TRUST_PRODUCT` | RULE_PARTIAL |
| C10 | 券商资管 | `SECURITIES_AM_RULES` | `SECURITIES_ASSET_MANAGEMENT` | RULE_COMPLETE |
| C11 | 保险资管 | `INSURANCE_AM_RULES` | `INSURANCE_ASSET_MANAGEMENT` | RULE_PARTIAL |
| C12 | 私募基金 | `PRIVATE_FUND_RULES` | `PRIVATE_FUND` | RULE_PARTIAL |
| C13 | 公募 REITs | `REIT_RULES` | `REIT` / `REIT_FUND` | RULE_COMPLETE |
| C14 | QDII/跨境 | `QDII_RULES` | `QDII_FUND` | RULE_PARTIAL |
| C15 | ABS/结构化产品 | `ABS_RULES` | `STRUCTURED_PRODUCT`（见下） | RULE_COMPLETE |
| C16 | 债券及融资载体 | `BOND_MASTER_RULES` + `ISSUER_ANALYSIS_RULES` | `BOND` | RULE_COMPLETE |

**C15 的类型处理（B+1 / SC-08）：** `product_type_l1` 可用 `ASSET_SECURITIZATION`，`product_type_l2` 分 `ABS` / `ABN` / `OTHER_ASSET_SECURITIZATION`，规则包仍为 `ABS_RULES`。历史 `STRUCTURED_PRODUCT` 原值保留，不被自动改写；不得把交易所 ABS、银行间 ABN 和其他资产证券化结构合并为同一类。原 OI-001 以兼容扩展方式关闭，核心枚举仅做向后兼容的枚举值追加。

`RULE_PARTIAL` 的类别只按已实现部分调查，报告必须声明未覆盖部分；不得宣称"完整支持"。

## 5. 动态路由（AI 执行，不继承上层类型）

每发现一个新节点（资管产品、基金、ETF、债券、股票、发行人）都必须重新分类与路由。

**选择权归 AI，加载权归程序。** AI 写出 `selected_rule_pack` 与 `pack_selection_basis`；程序只按 ID 从 `rule_packs/RULE-PACK-INDEX.json` 加载并核对版本、状态、依赖、哈希。程序不得按 `node_type` 映射规则包，也不得为未知节点默认分配 `GENERIC_RULES`。

17 个包不是封闭边界：无法匹配时按 `references/unknown-structure-protocol.md` 处理，可组合多个包并逐条说明适用范围。

每个节点记录：

`node_id`、`observed_structure`、`reidentified_type`、`selected_rule_pack`、`pack_selection_basis`、`pack_reidentified`、`selected_by`（必须是 `AI`）、`rule_pack_version`、`rule_pack_status`、`recognition_evidence_ids`、`execution_status`、`stop_reason`（无法继续时）。

执行状态：`APPLIED`、`SKIPPED`、`FAILED`、`CONFLICTED`。

## 6. 优先级

1. 产品法律形式与官方身份。
2. 产品子类型。
3. 特殊结构。
4. 当前节点类型。
5. 通用穿透规则。

专项规则优先于通用规则，但不得覆盖更高层级的产品身份事实。

## 7. 冲突

- 不得静默覆盖。
- 记录冲突规则、各自适用条件、是否口径差异。
- 无法解决输出 `CONFLICTED`。
- 不得用“优先级更高”掩盖事实冲突。

## 8. 错误路由示例

| 错误 | 正确 |
|---|---|
| ETF 路由到银行理财规则 | `ETF_RULES` |
| 债券基金路由到 ETF 规则 | `BOND_FUND_RULES` |
| ETF 联接路由到普通 ETF | `ETF_FEEDER_RULES` |
| FOF 子基金当最终资产 | 继续路由到基金/ETF 规则 |
| 信托持有 ETF 节点按银行理财处理 | 该节点 `ETF_RULES` |

## 9. 隔离

规则包只处理适用产品；不得读取其他规则包私有数据；共享模块必须显式声明。规则包升级不得破坏其他已通过规则包。

## 10. 路由轨迹

档案必须保留完整 `routing_trace[]`；验证器检查根路由、节点路由、状态、冲突。缺少轨迹属于 F029/F031 相关问题。
