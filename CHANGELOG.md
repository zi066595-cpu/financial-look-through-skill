# CHANGELOG

## v1.2.5 — FIN-ANALYSIS-ZH-01（2026-12-14，FLT-V125-FINANCIAL-SEMANTICS-AND-CHINESE-OPTIMIZATION-01）

本版修复三类金融语义缺陷，并把用户可见内容统一为简体中文。**不改核心 Schema、不改机器枚举、不改 Rule Pack ID、不新增期货资管规则包**；新增语义全部写入 `x_extensions` 兼容扩展层。

### 修复

- **费用口径混用**：新增五口径分列（合同名义费率、当前时点折算费率、期间实际费用金额、期间实际费用率、全口径综合费用）。时点折算率不得冒充期间实际费率；只有期末净资产时 `PERIOD_EXPENSE_RATIO=NOT_COMPUTABLE`；期末份额比例不得当作期间平均份额比例；费后收益率禁止再次扣费。
- **费用分摊证据**：区分合同计提主体、实际支付主体、份额承担机制、内部会计分摊、投资者最终承担；无证据时 `ALLOCATION_METHOD=NOT_VERIFIED`，条件性份额负担不得写成合同事实。
- **载体数量与法律形式**：新增逐项载体清单（`x_extensions.carriers`），载体总数 = 去重清单数，分类合计必须等于总数，管理人数单列；法律形式按证据等级判断，无法确认写 `UNKNOWN`，不得按管理人名称归类；期货资管复用券商资管规则时必须登记 `RULE_PARTIAL` 与 `rule_gaps`。
- **日期语义**：`holding_date` / `nav_date` / `publication_date` / `retrieval_date` / `last_updated_at` 分列；净值缺日期标 `DATE_NOT_VERIFIED`，不得默认等于持仓日；历史净值快照不得被覆盖；`nav_as_of` 必须等于快照最新日期。
- **报告与档案一致性**：新增 `check_report_consistency.py`，报告内嵌 `<!-- CARRIER-SUMMARY -->`、`<!-- FEE-SUMMARY -->`、`<!-- DATE-SUMMARY -->` 标记，与 dossier 复算结果比对，不一致时写入局限性段落，不静默取数。

### 新增

- 验证器 **V47–V49**（F053–F060）：日期语义、载体清单、费用口径；历史档案缺命名空间时返回 `NOT_APPLICABLE`，不是 PASS。
- `scripts/calc_fees.py`：费用五口径确定性计算，不替 AI 选择费用结构。
- `scripts/check_carriers.py`：载体逐项聚合与计数一致性检查，不预设分类。
- `scripts/validate_dates.py`：五类日期与净值快照校验。
- `scripts/migrate_nav_semantics.py`：旧 `unit_nav` 迁移，保留原档案并记录前后 SHA-256。
- `scripts/check_report_consistency.py`：报告与结构化档案一致性检查。
- `tests/run_v125_semantics_tests.py`：费用、载体、日期、中文化四组回归。

### 中文化

- `SKILL.md` 新增 §6.2 时间语义、§6.3 费用口径、§6.4 载体清单、§7.18 载体与规则路由、§7.19 中文输出边界；§7.15 费用章节重写；报告默认输出简体中文。
- `references/evidence-status-zh.md` 统一 13 个状态的中文译名；`references/fee-and-terms.md` 增加期间口径与分摊证据；`references/verification-rules.md` 增加 V47–V49。
- 保留英文：JSON 键名、Schema 属性、枚举、Rule Pack ID、函数名、文件路径、产品代码、原始资料标题。

### 明确未做

- 未改 `schemas/*`、未改 CLI 参数名、未改机器枚举、未改 Rule Pack 结构。
- 未新增期货资管专用规则包；仅在 `SECURITIES_AM_RULES` 与 `GENERIC_RULES` 写明适用边界。
- 未重新调查全部历史案例；未用行业均值填补底层费用。
- AI 在 1.2.5 下的完整真实调查执行仍为 `NOT_VERIFIED`，本版只完成定点语义修复与回归验证。

## v1.2.4 rev.2 — FIN-ANALYSIS-ZH-01（2026-12-14，FLT-V124-FINAL-TARGETED-REVIEW-01）

文档与规范修订，**不改程序行为、不改 Schema、不改机器枚举**；版本号保持 1.2.4，文档修订号 rev.2。

### 修正

- **费用计费基数**（`references/fee-and-terms.md` §3、§4、§9）：新增计提基数矩阵与“先看公式再谈费率”要求；固定管理费与托管费按“产品资产净值”计提、销售服务费按“该类份额资产净值”计提，三类费率不再被直接相加。25G5771B 案例改写为金额口径：568,157.56 + 75,754.34 + 184,335.03 = 828,246.93 元/年，占产品资产净值 0.2187%；0.42% 明确标为“B 类分项合计（依赖分摊假设）”，不再是“产品综合费率”。
- **收益率口径**（同上 §4）：说明书净值定义为费后口径，收益率不得再减费率；期间费用按“年费率 × 期间天数 ÷ 365”折算，费前还原标 `ESTIMATED`。
- **覆盖率零分母**（`references/coverage-semantics.md` §2.2、§6.2；`SKILL.md` §6.1）：删除“0/0 却写 100% / FULL”的错误示例，改为 `null` + `NOT_COMPUTABLE` + 原因；新增总体覆盖率与子集覆盖率分开命名、分开记分子分母；明确集中度不是覆盖率、L4 可量化不等于已穿透、经济敞口分母必须二选一。
- `SKILL.md` §7.15 新增“计提基数是必查项”“收益率口径”两段硬约束。

### 新增

- `tests/run_final_targeted_review_tests.py`：36 项定点复核测试（覆盖率零分母、V44 拦截 0/0、费用复算、调用链、文档一致性）。

### 明确未做

- 未改任何 `scripts/*.py` 的判定与输出；`classify()` / `node_pack()` / `build_trace()` 仍抛 `DecisionRemovedError`，`compute_coverage` 在分母为 0/缺失时本就返回 `null`，本次只修文档示例。
- 未改 `schemas/*`、`rule_packs/*`。
- 未重跑 AI 完整调查；AI 在 1.2.4 下的实际执行仍为 `NOT_VERIFIED`。

## v1.2.4 — FIN-ANALYSIS-ZH-01（2026-12-14）

本版把 FLT 从“穿透 + 证据”扩展到“穿透 + 金融解释 + 费用条款 + 中文表达”，并修正调查范围与验证方式的语义。**不改变核心 Schema、CLI 参数、机器枚举、既有规则包结构和程序决策边界**；新增内容全部写入 `x_extensions` 兼容扩展层或 references/模板。

### 新增（能力增强）

- **金融分析推理链**：`references/financial-analysis.md`；SKILL.md §7.13。要求按“已确认事实 → 金融含义 → 风险传导 → 影响对象与范围 → 未知条件 → 观察指标”组织解释，事实与解释分栏，禁止把推断冒充披露、禁止固定指标模板。
- **投资者决策问题自主识别**：SKILL.md §7.14。候选问题按产品类型与证据自主选择，不强制八问全答；证据不足写“无法确认”，不适用写“不适用”。
- **费用与条款调查**：`references/fee-and-terms.md`；SKILL.md §7.15。新增产品层/底层基金/底层资管/其他费用矩阵、五类费用状态、分层费用模型、条款清单、提前终止专项、官方“产品详情→销售文件”检索路径与失败记录格式。
- **调查范围与完成程度分离**：`references/coverage-semantics.md`；SKILL.md §6.1。新增 `INVESTIGATION_SCOPE` / `INVESTIGATION_COMPLETENESS` / `ASSET_CLASS_COVERAGE` / `POSITION_LEVEL_COVERAGE` / `ISSUER_IDENTIFICATION_COVERAGE` / `ECONOMIC_EXPOSURE_COVERAGE` / `PUBLIC_DISCLOSURE_BOUNDARY`。
- **证据状态与中文映射**：`references/evidence-status-zh.md`；SKILL.md §7.16。新增 11 项证据状态（`DISCLOSED`…`NOT_COMPUTABLE`），明确与 E1–E5、`verification_status` 正交，禁止互相升级。
- **验证方式分类**：`references/verification-levels.md`；SKILL.md §7.17。区分同一会话自检、独立程序复算、独立来源交叉、不同模型、不同执行环境、独立 Agent、专家复核与方法学独立性。
- **报告模板按需章节**：`templates/full-analysis.md` 新增 G 金融分析、H 费用与条款、I 投资者决策问题；`references/report-specification.md` 新增 v1.2.4 补充。
- **来源检索增强**：`references/source-priority.md` §10 新增管理人官网“产品详情→产品销售文件”直达路径。

### 修正（语义）

- 调查深度（L1/L2/L3）不再被当作调查完成程度；报告必须同时写 `INVESTIGATION_COMPLETENESS` 与 `PUBLIC_DISCLOSURE_BOUNDARY`。
- 类别覆盖率不得冒充逐笔持仓覆盖率；L1 100% 不得写成“逐笔全部穿透”。
- 分项费用相加得到的合计标 `RECOMPUTABLE`，不得标 `DISCLOSED`；同系列产品条款不得替代当前产品说明书。
- 未取得说明书必须记 `NOT_RETRIEVED` + 检索过程，不得写成“产品无此条款”。
- 同一会话自检、独立程序复算、独立来源交叉、不同模型复核不得互相冒充。

### 明确未做

- 未改 `schemas/*` 的必填字段、枚举与 `additionalProperties`；新增字段只写入 `x_extensions`。
- 未改 `scripts/*` 的决策边界；`classify_product.classify()`、`route_rules.node_pack()`、`route_rules.build_trace()` 仍抛 `DecisionRemovedError`。
- 未改 `rule_packs/*` 的结构与 17 个规则包清单。
- 未修复 US-02 `nodes[]` 运行时兼容性；该边界仍为 `NOT_VERIFIED` / `R12=PARTIAL`。
- 未执行平台导入测试；平台安全审核与导入结果仍为 `NOT_RUN`。

### 兼容性

- B 类版本变更（调查决策与报告行为实质变化），版本 1.2.3 → 1.2.4。
- 机器字段向后兼容：旧档案不含新 `x_extensions` 命名空间时按历史兼容读取，不强制补齐。
- 新增 `x_extensions` 命名空间：`analysis`、`fees`、`terms`、`coverage`、`evidence_state`、`verification_context.verification_method_class`。

### 工程记录

- `scripts/flt_core.py` 的 `VERSION` 同步为 `1.2.4`，使 `run_verification.py` 输出、报告元数据与安装包版本一致；`SCHEMA_VERSION` 仍为 `1.2.2`，不触发 Schema 升级。
- `scripts/make_manifest.py` 新增 `--created-at`（默认取本机当天日期），避免生成 `VERSION.json` 时写入固定日期。
- `tests/run_v124_feature_tests.py`：58 项结构/版本/枚举保护检查，验证新增 references 可加载、中文状态与机器枚举并存、Schema 未被中文化、发布面无开发机绝对路径。

## v1.2.3 — FACT-ANCHOR-03（2026-12-13）

本版只做一件事：**让验证器回到原始披露去核对事实**，并修正三处金融语义。
不新增业务功能，不扩张字段体系，不改变 v1.2.2 的既有字段含义。

### 修复（阻断级）

- **验证器漏检逐笔金额篡改**：旧 V01–V41 全部基于 dossier 内部字段一致性。生成器把单笔金额改大、同时同步 `amount_detail` / `amount_normalized_cny` / `ratio`，41 项校验仍返回 PASS（D-GEN-01 复现）。
- 新增 `scripts/flt_fact_anchor.py`：重读 `evidence.archive.file_path` 归档原文（PDF 用 pypdf 抽文本），做存在性 → 邻域绑定 → 结构行比对 → 行合计/残差复算 → 代码/数量/报告期/币种/主体绑定六类核对。
- `run_all_checks` 从 V01–V41 扩展为 **V01–V46**：

| 校验 | 内容 | 失败码 |
|---|---|---|
| V42 | 原始披露事实锚定 | F048_* |
| V43 | 事实比对登记完整性（`semantics.fact_comparison` 覆盖全部逐笔资产） | F049_* |
| V44 | 覆盖率分层（L1–L4，禁止跨层混算、禁止无条件 100%、禁止强行填数） | F050_* |
| V45 | 敞口系数语义（实际份额 / 净值估算 / 总资产分配 / 模型估算四类分离） | F051_* |
| V46 | 残差节点语义（`RESIDUAL_AGGREGATE` / `UNKNOWN_ISSUER_AGGREGATE`，不得表达为实体） | F052_* |

### 修改（金融语义修正）

- `semantics.coverage_layers`：覆盖率按产品资产层 / 底层披露层 / 发行人层 / 敞口层四层分别给分子、分母、口径、日期、来源与重叠声明；L1 不得替代 L3。
- `semantics.exposure_basis`：折算系数必须登记 `factor_type` 与分母口径。以总资产为分母的系数只能表述为**估算分配系数**，其结果保留 `ESTIMATED_AMOUNT`，不得称为已确认所有权比例。
- `node_type` 枚举增加 `RESIDUAL_AGGREGATE` / `UNKNOWN_ISSUER_AGGREGATE`；残差节点不得带 `issuer_name`/`issuer_entity_id`，必须给 `derived_from` 与残差登记号，不得生成 `ISSUED_BY`/`OWED_BY` 主体边。
- `schemas/asset.schema.json` / `schemas/relationship.schema.json`：仅**追加**两个枚举值，既有取值与含义不变（B+1 兼容，未升级 v1.3）。
- `report.schema.json`：不改正式字段；报告层语义写入 `x_extensions`（`coverage_layers` / `exposure_basis` / `residual_nodes`）。

### 新增

- `references/fact-anchoring.md`：锚定规则、程序/AI 分工、PDF 降级与复现命令。
- `tests/run_fact_anchor_tests.py`：D-GEN-01～D-GEN-10 定向错误注入 + 3 项正向用例（13 项）。

### 修复（工程）

- `build_investigation.py`：`find_dossier_root` 优先按 `archive.file_path` 在祖先目录实际命中归档；修复"在交付目录上重建档案"会把真实存在的原件登记为 `PENDING_RETRIEVAL` 的缺陷（此前最终 ZIP 缺 EV-0001 原件即由此产生）。
- `build_investigation.py`：源与目标为同一文件时不再自拷贝（WinError 32）。
- `flt_core.finding()`：支持 `claimed/original/difference/detail` 等证据字段，使新校验能输出"声明值—原文值—差额"。
- `_semantic_rules_enabled`：V44–V46 单独判定（B+1 扩展或整改标记），历史档案仍返回 `NOT_APPLICABLE`。

### 测试

- 既有 10 套件 **322/322 通过**（v1.2.2 基线同为 322 通过，无回归）。
- 新增事实锚定 13 项全部通过（10 项注入全部被抓，3 项正向无误报）。
- 真实档案（QDII 联接 013402）46 项校验门禁 PASSED，V42 锚定 15 笔 / 不可锚定 0 笔。


## v1.2.2 — B1-COMPAT-02（2026-12-13）

### 新增

- `x_extensions` B+1 兼容扩展：`investigation`（SC-09）、`semantics.overlap_register`（SC-01）、`semantics.residual_register`（SC-02）、`semantics.fact_comparison`（SC-03）、`semantics.taxonomy`（SC-08）、`verification_context` / `verification_findings`（SC-04～SC-07）。
- `scripts/validate_b1_extensions.py`：只校验扩展结构、枚举、证据引用和语义自洽，不生成金融结论。
- `tests/run_b1_tests.py`：14 项 B+1 兼容性测试；`tests/run_all.py` 纳入第 10 套件。
- `references/b1-extension.md`：字段、状态与隔离等级说明。

### 修改

- `SKILL.md` §7.8 调查深度字段改为 `requested_scope/investigation_plan/completed_scope/unresolved_items/unresolved_reasons`；§7.10 新增 B+1 语义扩展。
- `schemas/verification.schema.json`：`check_code` 放宽为 `V01–V41 + PS-*`，`performed_by` 增加可选隔离字段；向后兼容。
- `schemas/product.schema.json` / `product-type-registry.json`：增加 `ASSET_SECURITIZATION`、`ABS`、`ABN`、`OTHER_ASSET_SECURITIZATION`；历史 `STRUCTURED_PRODUCT` 保留。
- `schemas/asset.schema.json` / `scripts/flt_core.py`：资产级披露范围增加 `OVERLAP_UNRESOLVED`。
- `flt_core.py` 版本号由 1.2.1 对齐到 1.2.2。
- `DESIGN.md` 修正过期规则状态与版本说明，增加 B+1 章节。

### 未做

- 不升级核心 Schema 至 v1.3，不改变既有 API/CLI，不重写历史档案。
- 不把 B+1 校验通过当作金融结论正确；真实 AI 调查仍需按 `ai-tests/` 执行。

## v1.2.2 — GENERAL-COVERAGE-01（2026-12-13）

### 新增

- 产品覆盖扩展到 C01–C16，`coverage_matrix/`（JSON + MD）三层状态登记。
- `rule_packs/ABS_RULES`（ABS/结构化产品）。
- `examples/minimal-etf/` 合成夹具与用法说明。
- `Investigations/ARCHIVE-AUTHORITY.json`：同产品同报告期的权威归档关系。
- 每个档案新增 `SHA256SUMS.txt`。

### 修改

- 17 个规则包全部重写为 12 项必备内容（原为 6 节提要，约 15KB → 76KB）。
- `references/architecture.md` 全文重写：分类/路由/资产识别归 AI，程序只做校验与渲染。
- `DESIGN.md` §0-A/§2/§3/§4：删除"分类器/路由器是核心执行层"的表述。
- `references/product-routing.md` §4 改为 C01–C16 注册表与分层状态。
- `adapters/` 重写为 8 个平台目录；`skill_version` 1.1.0 → 1.2.2；入口由 `../SKILL.md` 改为 `financial-look-through/SKILL.md`。
- `product-type-registry.json` 描述改为"词表，不是分类器"。
- `README.md` 重写（安装、覆盖摘要、已知问题）。

### 修正

- 兴银理财139期档案：以 `investigation_corrected` 版本取代原档案（原档案把 TOP10 当全组合、以净资产为分母，覆盖率虚增至 100%）；原档案移入 `history/superseded-v1.2.1/`。
- 三个档案补齐 `publisher` / `publisher_role` / `archive_status`（机械规则，详见发布包 `verification/`）。
- `VERSION.json` / `SHA256SUMS.txt` 重新生成（原清单与磁盘不一致：27 个哈希不符、7 个未登记）。

### 未做

- 未修改 `schemas/*`、`scripts/*` 契约、CLI 参数、dossier 数据模型。
- 未新增分类器/关键词判断器/风险评分器/穿透决策引擎。
- 未发布 v1.3.0。


本项目遵循语义化版本。所有规则、契约、脚本与测试基线的变更都记录在此。

## [1.2.1] — 2026-12-12（修订 DELIVERY-REPAIR-01）

### 基线保护

- 建立 v1.2.0 不可变基线：302 文件、2,019,589 字节、聚合 SHA-256 `5975d6cb73176c4e6be92ba2d4205ded43c2978bb5534c613aa5120c45d96bbb`。
- v1.2.1 在独立目录开发，原 v1.2.0 目录与基线均未被修改。

### 缺陷修复（E01–E12）

- **E01 资产负债与杠杆**：新增 `balance_sheet()`，分离净资产/总资产/总负债/总敞口/衍生品名义本金/表外敞口；核验会计恒等式（容差 max(1 元, 0.5%)，缺失即 `NOT_DISCLOSED`）；输出杠杆比例与 NAV/总资产双口径敞口比例；覆盖率分母改为会计总资产（`PRODUCT_TOTAL_ASSETS`）；V21 对恒等式失衡报 F027。
- **E02 无嵌套载体空数组**：`carriers_to_lookthrough: []` 合法，但必须 `no_carrier_reason ∈ {NO_NESTING, DIRECT_ASSET_HOLDING, INDEX_DIRECT, OTHER}` 且有检索依据；存在载体或载体尚未检索时声明空数组报 F031；有载体时不得出现 `no_carrier_reason`。
- **E03 类别级金额勾稽**：新增 `portfolio_units()` 把逐笔资产与类别汇总解析为不重复计量单元；`included_asset_ids` / `overlap_status` 控制包含关系；重叠不明记 `OVERLAP_UNRESOLVED`（不求和、不删数据），多重覆盖记 `DOUBLE_COUNT`；V04 以去重后的已核算金额核对组合总额或总资产。
- **E04 类别金额上限口径**：V22 改用 `balance_sheet()` 的会计资产基数判断类别金额上限，合法杠杆不再被 `>净资产×1.005` 误拦；真实超总资产、真实重复计量仍拦截。
- **E05 类别节点进入资产图与风险登记**：`Graph` 新增 `CATEGORY` 节点与 category→asset 父子边；`validate_structure` 将类别 id 纳入引用集合；风险可引用 `category_asset_ids`，但仅类别引用时不得 `CONFIRMED`、不得 `exposure_confirmed`，与逐笔混引报 F023。
- **E06 未披露归类**：`compute_coverage` 按 `lookthrough_status` 分桶（`UNDISCLOSED`→undisclosed；`UNAVAILABLE/AMBIGUOUS/CONFLICTED/STALE`→unpenetrable；`FULL` 且有 `instrument_ids`→penetrated；其余→identified_unresolved）；类别级 UNDISCLOSED 计入 `undisclosed`，不再归入 `identified_unresolved`；残留差额在存在"已识别但金额不可折算"资产时计入 `identified_unresolved`；V21 分别校验声明值与复算值。
- **E07 跨平台逐资产一致性**：`diff_cross_platform.py` 重写为逐资产比较（身份/类别/发行人/债券代码/金额/币种/金额时点/穿透状态/披露范围/证据/风险标签/穿透层级），并比较类别级、关系、证据记录与风险；输出 `CONSISTENT / MINOR_DIFFERENCE / MATERIAL_DIFFERENCE / STRUCTURAL_DIFFERENCE / INSUFFICIENT_DATA`；容差 abs=1 元、minor=0.1%、material=0.5%。
- **E08 历史档案迁移**：新增 `scripts/migrate_dossier.py`，支持 v1.1 与 v1.2.0 → v1.2.1；只做确定性转换，区分 `AUTO_MIGRATED / AUTO_DERIVED / PENDING_CONFIRMATION / NOT_MIGRATABLE`；输出迁移日志、差异报告与前后 SHA-256；不覆盖原档案；迁移不伪造检索计划与双平台记录。
- **E09 ETF 联接基金分类优先级**：新增 `PRECEDENCE` 与 `resolve_candidates()`：`ETF_FEEDER_FUND ⊃ {ETF, INDEX_FUND}`、`ETF ⊃ INDEX_FUND`、`REIT_FUND ⊃ INDEX_FUND`；输出 `raw_candidates` 与 `precedence_applied`；无优先关系时仍允许 `AMBIGUOUS`。
- **E10 风险金额不可折算**：支持 `confidence_status=UNQUANTIFIED_AMOUNT` + `amount_value=null` + `unquantified_reason`；`amount_detail_to_cny` 用 `AMOUNT_UNQUANTIFIED` 与 `AMOUNT_MISSING` 区分；不得改写成 0、100% 或上界；报告显示"无法量化（原因）"。
- **E11 顶层直接持有份额语义**：新增 `share_scope`（`TOP_LEVEL_DIRECT / NESTED_CARRIER / NOT_APPLICABLE`）；只有嵌套载体要求 `share_status`；顶层 `SHARE_UNAVAILABLE` 降为告警；顶层不得把直接持有比例当底层分配比例。
- **E12 批量分类**：`classify_product.py` 支持单个对象/数组/档案；`classify_batch()` 单条失败隔离并返回 errors；空数组与非法输入有明确错误码。

### 补充口径（A01–A10）

- 资产级披露范围使用独立字段 `disclosure_scope_detail`，避免与产品级 `disclosure_scope` 混用。
- 新增 V27 时点管理（`F033`）：调查日 vs 基准日、数据生效日、报告期倒置、发布日 vs 报告期末、证据获取日 vs 发布日、资产估值日与报告期不一致（需 `period_mismatch_acknowledged` 豁免）。
- 新增 V28 风险属性分离（`F034`）：`risk_attributes` 必须属于规定枚举且有 `risk_attribute_basis`（`ASSET_CLASS_ONLY` 不得作为确认依据）；类别不得 `risk_confirmed`；风险 `confidence` 必须合法，`EXCLUDED` 需 `exclusion_basis`，`CONFIRMED` 不能只靠 `HOLDING_AMOUNT` 或仅类别引用。

### 测试

- 原有 495 项测试全部重跑：495/495 通过（套件构成：legacy 16、v12 140、architecture 248、product_specific 40、cross_platform 12、defect_injection 26、rebuild 13）。
- 新增 2 项（v1.2 预期修正配套）：`S02b` 嵌套载体缺份额仍报 F024、`S18` 顶层 `SHARE_UNAVAILABLE` 仅告警。
- 新增迁移测试 14 项（MT01–MT14）、边界测试 13 项（BT01–BT13，BT13 覆盖 E12 批量分类）、跨平台用例扩充至 24 项、缺陷注入扩充至 31 项（新增 I27–I31）。
- 全量测试合计 541 项，541 PASS / 0 FAIL / 0 SKIPPED / 0 NOT_RUN；实际数字以 `reports/TEST-RESULTS.csv` 为准（本文件不单独维护一套数字）。

### 兼容性

- v1.1 与 v1.2.0 档案未迁移时仍按各自口径校验（不强制新字段）；迁移后按 v1.2.1 校验。
- 词汇变更：跨平台结论 `MATERIAL_DIFF` → `MATERIAL_DIFFERENCE`（五态规范），旧测试断言同步更新并记录依据。

## [1.2.0] — 2026-12-12

### 基线

- 建立 v1.1.0 不可变基线副本：114 文件、906,453 字节，逐文件 SHA-256 清单。
- 审计确认 D01–D10 均存在于真实代码；新增 X01：工作区缺少 5 个真实银行理财档案与 9 个真实基金/ETF 档案。
- 输出 `V1.2-AUDIT-DEFECT-MAP.md`，记录缺陷位置、根因、修改文件、验证规则、回归测试。

### 修复

- **D03/金额**：新增统一 `amount_detail`（16 种金额类型、4 种金额状态、单位/币种/汇率/估值日/报告期/证据/置信度/计算方法）；V17 复算风险金额、比例分母、多层折算、报告期/币种混用；F023。
- **D01/份额**：区分 `parent_ownership_share` 与 `underlying_asset_allocation`；5 种份额状态；单一投资人/单一资产通道八项推定证据；V18；F024。
- **D02/债券主档**：新增 `bond_masters[]`；官方来源 E2 等价；唯一/多候选/代码冲突/更名/历史发行人状态；V19；F025；主档不得携带风险属性。
- **D04/重复计量**：6 种视图；经济敞口重复识别；多路径合并；历史快照隔离；V20；F026。
- **D05/五分区**：新增 `identified_unresolved`；五分区互斥、同分母、恒等式；未知金额单列；V21；F027。
- **D06/类别资产**：新增 `category_assets[]`、21 类资产类别、逐笔状态；V22；F028；类别不得冒充逐笔。
- **D07/自动交付**：19 项必需文件流水线；`build_investigation.py`、`check_deliverables.py`；删除派生目录后可重建；V23；F029。
- **D08/时效**：6 种状态；按产品/资料类型阈值；`freshness-policy.json`；V24；F030；历史快照保留时点。
- **D09/检索计划**：`retrieval_plan.json` 正式档案组成；FOUND/NO_RESULT/FAILED/NOT_FOUND 分离；V25；F031。
- **D10/跨平台**：7 个适配器统一接口；`diff_cross_platform.py`；V26；F032；静态配置与真实执行分开。

### 架构

- 新增 `PRODUCT_TYPE_CLASSIFIER`：L1/L2/L3、5 种分类状态、30 个类型注册。
- 新增 `RULE_ROUTER`：根路由 + 节点动态路由 + 优先级 + 冲突记录 + 执行状态。
- 新增 16 个独立规则包：BANK、TRUST、PUBLIC_FUND、BOND_FUND、MONEY_MARKET、ETF、ETF_FEEDER、FOF、QDII、REIT、SECURITIES_AM、INSURANCE_AM、PRIVATE_FUND、BOND_MASTER、ISSUER_ANALYSIS、GENERIC。
- 规则包状态：BANK/TRUST/BOND_MASTER/ISSUER/GENERIC=IMPLEMENTED；PUBLIC_FUND/BOND_FUND/MONEY/ETF/FEEDER/FOF=PARTIAL；QDII=NOT_IMPLEMENTED；REIT/SECURITIES_AM/INSURANCE_AM/PRIVATE_FUND=INTERFACE_ONLY。
- 新增 ETF 专项：实际持仓 vs 指数成份、PCF vs 定期报告、现金替代、复制方式、联接关系、时点差异。
- 新增基金专项：前十大、资产组合、债券持仓、类别分布、净资产、份额、时效、嵌套。

### Schema / 脚本

- Schema 从 9 个扩展到 18 个：amount、category_asset、bond_master、product_classification、routing_trace、retrieval_plan、cross_platform、fund_profile、etf_profile。
- 脚本新增：`classify_product.py`、`route_rules.py`、`validate_product_specific.py`、`diff_cross_platform.py`、`build_investigation.py`、`check_deliverables.py`、`compare_versions.py`。
- `flt_core.py` 新增 V17–V26（F023–F032），保留 V01–V16。

### 测试

- 新增 7 套测试：legacy 16、v12 140、architecture 248、product-specific 40、cross-platform 12、defect-injection 26、rebuild 13。
- 合计 495 项，495 PASS，0 FAIL。
- 新增 9 个合成产品夹具（股票/债券/货币/指数基金、ETF 完全复制/抽样复制、ETF 联接、FOF、REIT），全部标注 `SYNTHETIC_CONTRACT_FIXTURE_NOT_REAL`。
- 重建测试：删除派生目录后逐文件哈希一致；缺 report.md、CSV 篡改、覆盖率篡改均被拦截；冷启动子进程 PASS。

### 文档

- `DESIGN.md` 重写为 v1.2.0（17 章）。
- `SKILL.md` 重写为 v1.2.0（分类/路由/命令/输出/限制）。
- references 从 9 个扩展到 13 个：新增 `product-routing.md`、`bond-master.md`、`freshness.md`；全部升级到 1.2.0。
- README、CHANGELOG、验收报告更新。

### 限制

- 真实 P1–P5 银行理财档案、9 个真实基金/ETF 档案不存在，真实产品回归与真实双平台执行未完成；未伪造测试结果。
- 最终验收状态 `PARTIAL`；不得包装为 PASS。
- QDII 未实现；REIT、券商资管、保险资管、私募基金仅接口。
- 平台适配器真实执行证据缺失，跨平台测试为结构化模拟。

## [1.1.0] — 2026-12-12

### 新增

- `DESIGN.md`：由初步设计书 V1.0 升格为完整技术设计书 V1.1.0，冻结 D01–D18 决策。
- `SKILL.md`：跨平台入口，含触发/不触发、输入契约、9 步强制流程、三模式、10 条硬约束、按需加载路由。
- `references/`：9 个规则文件（架构、来源、资产分类、穿透、风险、证据、验证、报告、档案互操作）。
- `schemas/`：9 个 JSON Schema（product/asset/entity/relationship/evidence/risk/verification/report/dossier）。
- `scripts/`：8 个零依赖 Python 脚本（核心库、持仓校验、敞口计算、重复检测、证据校验、图生成、V01–V16 验证器、哈希清单）。
- `templates/`：quick-scan / full-analysis / deep-audit / evidence-register。
- `tests/`：5 个标准案例、5 套断言目录、运行器、证据定稿工具。
- `adapters/`：OpenAI、Gemini、Claude、GLM、Kimi、DeepSeek Harness、generic 七套适配器。

### 关键设计决策

- 资产分类只描述“工具形态”（A–H），城投/房地产属于**发行人属性**（`issuer_sector` + 状态 + 四维证据），避免同一债券因证据变化被反复改类。
- 城投认定要求 D1–D4 至少 2 维、含 D1 或 D2、每维 ≥E2；“国资背景≠城投”。
- 前十大/部分披露的分母固定为产品净资产，披露合计只能作残差说明。
- 循环/断链产生的未归属金额保守计入“无法穿透”，保证覆盖率分区恒等式闭合。
- 金额标准化字段错误仍按原始值参与覆盖率，差异由 V04 单独报 F001，避免同一金额既计入穿透又计入残差。

### 修复（构建期发现）

- `_require` 不再把 `null` 视为缺字段，可空字段仅校验键存在。
- 移除“产品数量必须为 1”的硬校验，允许嵌套基金登记为产品。
- V12 证据充分性矩阵改为对所有等级调用 `evidence_claim_ok`，并补 `link_status=DEAD 且无归档` 的 F016。
- V07 的 AMBIGUOUS 发行人错误码由 F020 改为 F010。
- V16 单期快照返回 `NOT_VERIFIABLE`，不再误判 PASS。
- V01 增加名称相似度检查（≥0.85 且编码不同 → F010 WARN，“已分列、禁止合并”）。
- 覆盖率计算修复：标准化金额不一致的顶层持仓不再被跳过，循环/断链差额计入无法穿透。

### 测试基线

- 5 个案例、16/16 断言组通过、80 次检查执行。
- case-001 门禁 PASSED；case-002–005 为故意缺陷样本，门禁 FAILED。
- 所有 fixture 证据副本 SHA-256 已回填并通过 V15。

## [1.0.0] — 2026-12-12

### 初始

- 用户提供《金融穿透skill.txt》初步设计书 V1.0（1033 行），确定项目代号 FLT、五层架构、M01–M07 模块、V01–V16 验证、报告六段式、跨模型档案兼容要求。
- 冻结 D01–D14 决策：跨平台通用、单一事实源、证据优先、不推测补全、前十大不得作分母等。
