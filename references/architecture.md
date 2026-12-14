# 架构与执行规范（architecture v1.2.5）

版本 1.2.5 ｜ 上级：`DESIGN.md` ｜ 同级：`product-routing.md`、`look-through-rules.md`、`verification-rules.md`

## 0. 唯一架构前提

**AI Agent 是唯一的金融语义判断主体。Python 只提供确定性辅助。**

本文档此前版本曾把"分类器""路由器""资产图""敞口计算程序"写成金融执行层（L1/L2/L5）。那套表述已废止：分类、路由、资产识别、敞口口径选择不是程序能力，而是调查者对证据的判断结果。程序不产生任何金融结论，即使它写在仓库里、有 CLI、有测试通过。

**v1.2.5 的分层分工：**

| 层级 | 职责 | 不允许 |
|---|---|---|
| AI | 理解产品、判断法律结构、选择规则包、决定调查路径、解释风险 | 把判断交给程序；用名称代替证据 |
| Rule Pack | 提供法律规则、适用条件、证据要求、调查约束 | 被程序自动选择；被虚构或冒充等价 |
| 程序 | 执行工具、计算金额、校验数据、检查一致性、生成档案 | 预设结论；硬编码案例数值或分类 |
| Schema | 保证结构化数据稳定、可读取、可验证 | 为单个案例频繁改结构 |
| 中文展示层 | 准确表达调查过程与结果 | 改写原始名称、证据含义或机器枚举 |

判据很简单：**删掉 `scripts/` 全部文件，本 Skill 仍应能完成一次完整调查。** 做不到，说明程序越界了。

## 1. 职责分配表（权威）

| 工作 | 责任主体 | 程序可以做什么 | 程序不可以做什么 |
|---|---|---|---|
| 产品身份识别 | AI | 校验 ID 格式、检查字段缺失 | 判定"这是哪个产品" |
| 产品类型分类 | AI | 检查分类字段完整、枚举合法 | 关键词匹配产出分类结论 |
| 专项规则选择 | AI | 检查引用路径存在、状态字段合法 | 按类型自动挑规则包并宣布已路由 |
| 嵌套载体再识别 | AI | 检查每个节点都有 `routing_trace` | 复用上层类型、自动继承规则 |
| 原始资料调查 | AI | 计算归档哈希、登记访问结果 | 生成或补全未取得的资料 |
| 持仓提取 | AI | 单位换算、总额勾稽、格式规范化 | 从类别推断逐笔、从比例反推名称 |
| 关系识别 | AI | 检查端点存在、边有证据 | 自动连边、自动补全路径 |
| 最终资产穿透 | AI | 逐层连乘复算、检测环与深度 | 决定"还能不能继续穿" |
| 发行人/债务人/担保人识别 | AI | 检查主体类型枚举、端点一致 | 按名称含字判定属性 |
| 金融语义判断 | AI | 检查语义字段是否自相矛盾 | 产出语义标签 |
| 风险归属判断 | AI | 检查风险金额与资产路径可复算 | 打分、评级、自动归类 |
| 金额语义选择（面额/市值/本金/净值） | AI | 校验同一字段内口径不混用 | 自动选口径 |
| 日期语义（持仓/净值/发布/取得/更新） | AI 判断数据属于哪个时点 | 校验日期格式、快照覆盖、期间匹配 | 用文件时间或持仓日补净值日期 |
| 费用口径（合同/时点/期间/全口径） | AI 识别费用结构与分摊机制 | 复算金额、基数、费率与期间 | 合成单一“综合费率”、预设分摊方式 |
| 载体清单与法律形式 | AI 判断法律结构与规则包 | 去重计数、分类合计、规则包存在性 | 按管理人名称分类、把管理人数当载体数 |
| 计算结果复核 | Python（可选） | 复算、比对、报差异 | 用复算结果覆盖 AI 判断 |
| Schema 检查 | Python | 字段、类型、枚举、必填 | 解释业务含义 |
| 文件构建 | Python | 渲染模板、搬字段、生成派生件 | 补写 AI 未给出的结论 |
| 哈希与清单 | Python | SHA-256、MANIFEST、SUMS | 声明"已归档" |
| 文件完整性检查 | Python | 存在性、路径、可解析性 | 判定调查是否合格 |

## 2. 文件分层（按"是不是判断"分，不按"是不是代码"分）

| 层 | 文件/目录 | 性质 | 只做 |
|---|---|---|---|
| L0 入口 | `SKILL.md` | 判断规则 | 触发、流程、硬约束、命令边界 |
| L1 判断规则 | `references/*`、`rule_packs/*` | 判断规则 | 告诉 AI 该看什么、该问什么、何时必须停 |
| L2 契约 | `schemas/*` | 数据契约 | 字段、类型、枚举、必填 |
| L3 辅助 | `scripts/*` | 确定性 | 校验、复算、渲染、哈希、打包 |
| L4 适配 | `adapters/*` | 安装配置 | 工具映射、能力等级、降级 |
| L5 验证资产 | `tests/*`、`Investigations/*` | 证据与回归 | 夹具、断言、真实档案 |

`scripts/classify_product.py` 与 `scripts/route_rules.py` 的实际职责被限定为 **审计 AI 已写结论的自洽性**：字段是否齐、引用是否存在、同一产品是否出现互斥分类。它们不输出分类结论，缺它们不影响调查。历史上把它们当"L1 分类层/L2 路由层"的描述属于架构错误，已纠正。

**决策函数禁用清单（v1.2.2 / AI-LED-CORE-OPT-01）：**

| 函数 | 现行为 | 允许的替代 |
|---|---|---|
| `classify_product.classify()` | 抛 `DecisionRemovedError` | `audit_product()` / `audit_dossier()` |
| `classify_product.resolve_candidates()` / `_derive_attributes()` | 已删除（关键词与属性推导） | AI 在 `classification_basis` 写判断 |
| `route_rules.node_pack()` | 抛 `DecisionRemovedError` | AI 在节点写 `selected_rule_pack` + `pack_selection_basis` |
| `route_rules.build_trace()` | 抛 `DecisionRemovedError` | AI 写 `routing_trace`，脚本 `audit_selection()` 核对 |
| `calculate_exposure._sector_of()` | 已删除 | 只读 AI 的 `issuer_sector`，缺失 `UNKNOWN` |
| `migrate_dossier` 内 `import classify_product` | 已删除 | 缺分类登记 `GAP-xxxx`，保持未决 |

判据加强为两句：删掉 `scripts/` 仍能完成调查；保留 `scripts/` 也不可能在 AI 未给结论时产出结论。

## 3. 核心流水线（每一步的产物由 AI 写，程序只搬）

```text
身份识别 → 产品分类 → 规则路由 → 检索计划 → 证据采集
→ 资产提取 → 关系建图 → 金额折算 → 视图去重 → 五分区
→ 风险识别 → 通用验证 + 专项验证 → 自动档案 → 报告
```

每一步产物写入 dossier；对话上下文不传递数值。**每个嵌套节点重复 分类→路由 两步**，不继承父节点类型。

## 4. 模块接口（生产者是 AI，不是"分类器/路由器"）

| 产物 | 生产者 | 消费者 | 关键字段 |
|---|---|---|---|
| `product_classification` | AI | 报告/验证 | `product_type_l1/l2`、`classification_status`、`classification_basis`、`selected_rule_pack`、`rule_pack_status` |
| `routing_trace` | AI（逐节点） | 验证/报告 | `node_id`、`reidentified_type`、`selected_rule_pack`、`execution_status`、`stop_reason` |
| `product` | AI | 全部 | `registration_code`、`report_date`、`net_assets`、`total_assets`、`total_liabilities` |
| `evidence[]` | AI 采集 | 提取/验证 | `evidence_id`、`publisher`、`publisher_role`、`archive_status`、`claims[]` |
| `assets[]` | AI 提取 | 关系/金额/风险 | `asset_id`、`asset_class`、`amount_detail`、`disclosure_scope_detail` |
| `relationships[]` | AI 建图 | 穿透/验证 | `relation_type`、端点、`evidence_ids` |
| `category_assets[]` | AI 提取 | 统计/验证 | `category_type`、`category_amount`、`per_instrument_status`、`included_asset_ids` |
| `bond_masters[]` | AI 映射 | 发行人分析 | `bond_code`、`issuer_id`、`mapping_status` |
| `retrieval_plan` | AI | 验证/档案 | `expected_disclosures`、`searches`、`failures` |
| `risks[]` | AI | 报告 | `exposure_asset_ids`、`amount_detail`、`confidence` |
| `verifications[]` | 独立验证者 | 报告 | `check_code`、`result`、`findings[]` |

## 5. 标准目录

```text
Investigations/<产品>_<编码>_<调查日>/
├── 01_原始资料/
├── 02_结构化持仓/
├── 03_证据索引/
├── 04_调查报告/
├── 05_验证记录/
├── 06_历史比较/
└── MANIFEST.json
```

19 项必需文件见 `scripts/check_deliverables.py`。

## 6. 金额与份额手工算法（无代码环境）

1. 统一币种：`amount_value × unit_multiplier × fx_rate_to_cny`，记录汇率日。
2. 单层敞口：`parent_ownership_share × underlying_asset_allocation × 底层金额`。
3. 多层路径：逐层连乘，不得跳过中间层；任一层份额缺失 → 该路径标 `identified_unresolved`。
4. 视图去重：先按 `canonical_key` 分组，再按 `economic_exposure_id`、主体、报告期识别经济重复；最终合计只取一个视图。
5. 五分区：按终点状态归类，校验"金额之和 = 可核算分母"；未知金额单列。
6. 风险金额：优先用资产路径复算；无路径只能用 residual/other 类型并附证据与计算方法。
7. 分母一致性：类别金额来自"占净值比"时，分母必须是净资产；来自"占总资产比"时分母才是总资产。**混用会让分区合计超过分母**，此时不得用"构造性闭合"掩盖，应改分母并披露。

## 7. 执行顺序

1. 分类与路由失败时，不进入完整调查（保留 `AMBIGUOUS`/`CONFLICTED`，写明候选）。
2. 检索计划未落盘，不开始检索。
3. 证据未归档/未哈希，不进入金额计算。
4. 金额/份额/视图未通过 V17–V21，不生成确定性报告。
5. 自动档案未通过 `check_deliverables.py`，不交付。

## 8. 失败与降级

| 情况 | 处理 |
|---|---|
| 官方资料不可访问 | 记录 URL、访问时间、错误类型；状态 `FAILED`，不写成不存在 |
| 搜索无结果 | 记录 `NO_RESULT`，保留后续检索项 |
| PDF 扫描无 OCR | 资产状态 `UNAVAILABLE`，不得推测持仓 |
| 份额不可得 | `SHARE_UNAVAILABLE`，金额进入 `identified_unresolved` |
| 规则包 `RULE_PARTIAL` | 只按已实现部分调查，报告声明未覆盖部分 |
| 平台无代码执行 | 手工算法 + 标注"未经脚本复核" |

## 9. 独立验证边界

验证器只能读 dossier、证据原文、归档文件；不得调用生成器的中间结论。验证结果写入 `verification.json` 与 `validation_results.json`，保留方法、发现、证据引用。

验证上下文必须与生成上下文分离才叫独立验证：

- 同模型同会话重读原文 = `BLIND_VERIFICATION_WITH_SOURCE_RECHECK`（有价值，但不等同独立 Agent）。
- 不同 Agent/不同模型重做 = `INDEPENDENT_AGENT_VERIFICATION`。
- 无隔离证据时，`AGENT_ISOLATION = ISOLATION_NOT_VERIFIED`，不得写成"已独立验证"。
