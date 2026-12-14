# FLT v1.2.2 技术设计书（v1.2.0 原文 + DELIVERY-REPAIR-01 + GENERAL-COVERAGE-01 + AI-LED-CORE-OPT-01 修订）

**项目：** Financial Look-through（FLT，金融产品底层资产穿透调查）
**基线：** v1.1.0（只读副本 `financial-look-through-v1.1.0-baseline`）
**本版：** v1.2.2（修订 `AI-LED-CORE-OPT-01`）

> 打包说明：本安装包发布版本为 **v1.2.5（`FIN-ANALYSIS-ZH-01`）**。本设计书正文仍以 v1.2.2 架构基线（`AI-LED-CORE-OPT-01`）为实现描述，未随 1.2.3/1.2.4/1.2.5 重写；1.2.3 增量（V42–V46 事实锚定与三处语义修正）见 `CHANGELOG.md` 与 `references/fact-anchoring.md`；1.2.4 增量（金融分析、费用条款、覆盖率语义、证据状态与中文映射、验证方式分类）见 `CHANGELOG.md` 与新增 references；1.2.5 增量（日期语义、费用五口径、载体清单与法律形式、中文展示层）见 `CHANGELOG.md`、`SKILL.md` §6.2–§6.4 与 §7.18–§7.19。核心 Schema、CLI、程序接口未变。

## 0-D. v1.2.5 / FINANCIAL-SEMANTICS-AND-CHINESE-OPTIMIZATION 修订摘要

本版只做定点语义修复与中文表达，不重写架构、不改 Schema、不新增规则包。

| 层级 | 职责 | v1.2.5 的具体落点 |
|---|---|---|
| AI | 理解产品、判断法律结构、选择规则包、决定调查路径 | 逐项载体法律形式判断、Rule Pack 选择理由、费用结构识别、停止条件 |
| Rule Pack | 提供法律规则、适用条件、证据要求与调查约束 | `SECURITIES_AM_RULES` / `GENERIC_RULES` 增补适用边界；不新增期货资管包 |
| 程序 | 执行工具、计算金额、校验数据、检查一致性 | `calc_fees.py`、`check_carriers.py`、`validate_dates.py`、`check_report_consistency.py`、V47–V49 |
| Schema | 保证结构化数据稳定、可读取、可验证 | 核心 Schema 不变；新语义写入 `x_extensions.market_data/fees/carriers` |
| 中文展示层 | 把调查过程和结果准确表达给中文用户 | `SKILL.md`、README、references、templates、报告默认简体中文 |

三项语义修正的共同原则：**数值可以条件性计算，标签必须反映证据强度**。时点折算费率不等于期间实际费率；条件性份额负担不等于合同分摊事实；按名称推断的法律形式不等于已确认法律形式。
**定位：** 跨平台、跨金融产品类型、证据可追溯、金额可勾稽、结果可复核、历史可比较的底层资产调查系统。

> 本设计书描述“应当如何实现”和“本版实际实现到什么程度”。文档不得把预留接口写成已支持；未完成项见第 14 章与验收报告。

## 0-C. v1.2.2 / AI-LED-CORE-OPT-01 修订摘要（决策能力移除）

`GENERAL-COVERAGE-01` 只在文档层把分类器/路由器改称“审计器”，代码仍在产出结论。本次把**能力**移除，使“程序代判”在结构上不可能发生。

| 组件 | v1.2.2 / GENERAL-COVERAGE-01 | v1.2.2 / AI-LED-CORE-OPT-01 |
|---|---|---|
| `classify_product.classify()` | 产出 type/status/confidence/rule_pack | 抛 `DecisionRemovedError`；改 `audit_dossier()` 只报缺 |
| `route_rules.node_pack()` | 按 node_type 映射规则包 | 抛 `DecisionRemovedError` |
| `route_rules.build_trace()` | 生成 routing_trace | 抛 `DecisionRemovedError`；只审计 AI 写入的轨迹 |
| `migrate_dossier` 缺分类 | 调分类器推导并写入 | 不推导；`product_classification` 保持缺失，登记 `GAP-xxxx` |
| `calculate_exposure._sector_of()` | 实体回退推断行业 | 删除；行业只读 AI 字段，缺失 `UNKNOWN` + finding |
| `detect_duplicates` | 输出 `duplicates` | 输出 `duplicate_candidates`，4 种状态，确认权归 AI |
| 规则包加载 | 路径约定 | `rule_packs/RULE-PACK-INDEX.json` 唯一入口，按 AI 指定 ID 加载 |

术语同步消歧：`INVESTIGATION_LEVEL`（L1/L2/L3，调查深度）、`PRODUCT_TAXONOMY_LEVEL`（`product_type_l1/l2`，分类层级）、`PLATFORM_VERIFICATION_LEVEL`（V1–V4，平台验证）。字段名不变。


## 0-A. v1.2.2 / GENERAL-COVERAGE-01 修订摘要（架构口径纠正）

1. **职责口径纠正。** 本设计书旧版（v1.2.0/1.2.1）把“产品类型分类器”“规则路由器”“通用穿透引擎”画成执行链路的核心组件（见 §2 旧图、§3、§4）。该表述与产品定位冲突，已纠正为：**AI 是唯一金融语义判断主体，程序只做确定性辅助**。
2. **§2 流水线改画法**：链路节点从“组件”改为“AI 的判断动作”，程序只出现在“复核/校验/渲染/哈希”位置。
3. **§3 改名**为“产品类型分类（AI 判断；程序仅审计）”，明确 `scripts/classify_product.py` 不产出分类结论。
4. **§4 改名**为“规则路由（AI 选择；程序仅审计）”，明确 `scripts/route_rules.py` 不选择规则包。
5. **规则覆盖扩展**：规则包从 16 个增至 17 个（新增 `ABS_RULES`），C01–C16 覆盖矩阵见 `coverage_matrix/`，三层状态分层登记。
6. **不改动**：`schemas/*`、`scripts/*` 的输入输出契约、CLI 参数、dossier 数据模型、字段枚举与必填项。本轮未新增分类器、关键词判断器、风险评分器或穿透决策引擎。


## 0. v1.2.1 / DELIVERY-REPAIR-01 修订摘要

本节只记录相对 v1.2.0 原文的修订，正文其余章节保留 v1.2.0 原文语义（如与本节冲突，以本节与 `SKILL.md` 为准）。

1. **执行主体明确为 AI**：产品分类、规则包选择、嵌套载体再识别由 AI 依据证据完成；`scripts/classify_product.py`、`scripts/route_rules.py` 降级为结构校验器，不再是执行前置。详见 `SKILL.md` §7。
2. **分类记录契约**：新增 `primary_product_type`、`secondary_product_types`、`legal_form`、`issuer`、`manager`、`registration_code`、`classification_status`、`classification_evidence`、`classification_reasoning` 等字段要求（§7.2），保留旧字段兼容。
3. **原始资料归档状态**：`ORIGINAL_ARCHIVED / EXCERPT_ARCHIVED / URL_ONLY / ACCESS_FAILED / NOT_AVAILABLE / PENDING_RETRIEVAL` 六态互斥，废弃含糊的 `COPIED`；摘录哈希不得冒充原件哈希。详见 `references/evidence-rules.md` §7。
4. **核算口径**（v1.2.1 起）：净资产/总资产/总负债/毛敞口分列；类别级资产（CATEGORY）与类别—逐笔去重计量；五分区互斥；风险金额允许 `UNQUANTIFIED_AMOUNT`。新增 V27（时点）、V28（类别 vs 风险属性）。
5. **档案目录**：统一 `01_原始资料` … `05_验证记录` + `MANIFEST.json`（`06_历史比较` 为可选扩展）；`--out` 已指向产品目录时不再追加同名目录。
6. **交付完整性**：`VERSION.json` 与 `SHA256SUMS.txt` 覆盖除自身外全部文件，`scripts/verify_package.py` 独立复算。

---

## 1. 设计目标与非目标

### 1.1 目标

1. 把“某金融产品持有什么、最终由谁承担信用风险”转成结构化调查档案，而不是一段自然语言结论。
2. 统一金额语义：不同层级、不同币种、不同报告期、不同金额类型不得被直接相加。
3. 允许“主体已知但金额无法折算”“只知资产类别但无逐笔信息”等中间状态如实存在。
4. 将产品类型识别、专业规则、通用穿透、独立验证分离，避免一套银行理财规则套所有产品。
5. 所有承诺交付物可由脚本从单一 `dossier.json` 重建，并可用 SHA-256 校验。
6. 生成器与验证器职责分离；验证器重读证据，不复用生成器结论。

### 1.2 非目标

- 不提供投资建议、收益预测、产品推荐、净值估算。
- 不获取非公开数据，不规避披露限制。
- 不把覆盖率、穿透率包装成“产品安全评分”。
- 不要求所有产品都披露逐笔持仓；披露边界本身是调查结果。
- 不承诺不同模型生成完全相同的自然语言；只要求关键事实、金额、状态、证据一致。

---

## 2. 总体架构

```text
用户调查请求
      │
      ▼
AI：产品身份识别（编码 / 名称 / 官方文件）
      │
      ▼
AI：产品类型判断（L1/L2/L3 + 置信度 + 分类依据）      ← 程序仅校验字段完整性
      │
      ▼
AI：规则选择（根节点 + 每个嵌套节点重新选择）          ← 程序仅校验引用合法性
      │
      ├── BANK_WEALTH_RULES        （C01）
      ├── PUBLIC_FUND_RULES        （C02/C03）
      ├── BOND_FUND_RULES          （C04）
      ├── MONEY_MARKET_FUND_RULES  （C05）
      ├── ETF_RULES                （C06）
      ├── ETF_FEEDER_RULES         （C07）
      ├── FOF_RULES                （C08）
      ├── TRUST_RULES              （C09，PARTIAL）
      ├── SECURITIES_AM_RULES      （C10）
      ├── INSURANCE_AM_RULES       （C11，PARTIAL）
      ├── PRIVATE_FUND_RULES       （C12，PARTIAL）
      ├── REIT_RULES               （C13）
      ├── QDII_RULES               （C14，PARTIAL）
      ├── ABS_RULES                （C15）
      ├── BOND_MASTER_RULES + ISSUER_ANALYSIS_RULES（C16）
      └── GENERIC_RULES            （未归类兜底）
      │
      ▼
AI：专业调查执行（检索 / 提取 / 持仓解析 / 专项口径 / 嵌套再识别）
      │
      ▼
AI：统一资产模型落盘（节点、关系、金额、份额、风险）
      │
      ▼
独立验证（V01–V28 + PS-*，重读原文，不复用生成结论）
      │
      ▼
程序：档案渲染 / 哈希清单 / Schema 与引用校验
```

**核心原则：统一数据标准，不统一专业调查方法。** 产品规则包可以有不同的官方来源、披露周期、提取方式、专项字段和专项验证，但最终必须进入同一资产模型、同一档案结构和同一套通用验证语义。

---

## 3. 产品类型分类（AI 判断；程序仅审计）

**判断主体是 AI。** AI 读取产品全称、登记编码、发行/管理机构、法律形式、说明书与定期报告、实际持仓结构，作出分类结论并写出 `classification_basis`。

`product-type-registry.json` 是**词表**（合法取值与默认规则包映射），不是分类器；`scripts/classify_product.py` 只审计 AI 已写结论的字段完整性、枚举合法性与自相矛盾（同一产品出现互斥类型），不产出分类结论，缺它不影响调查。本节以下 3.1–3.4 描述的对象因此是"AI 写入的分类记录"与其审计口径。

### 3.1 输入与输出

输入是 AI 已写入档案的分类记录（不是待分类的原始产品）：

```json
{
  "product_id": "PRD-0001",
  "product_name": "示例产品",
  "product_type_l1": "PUBLIC_MUTUAL_FUND",
  "product_type_l2": "ETF",
  "product_attributes": ["PHYSICAL_REPLICATION", "STOCK_ETF"],
  "classification_status": "CONFIRMED",
  "classification_confidence": 0.93,
  "classification_evidence": ["EV-..."],
  "classification_basis": "基金合同载明交易型开放式指数证券投资基金，且季报披露股票组合",
  "selected_rule_pack": "ETF_RULES",
  "pack_selection_basis": "法律形式为 ETF，适用 ETF 专项规则"
}
```

审计输出（只报问题，不产出结论）：

```json
{
  "mode": "AUDIT",
  "decision_capability": "REMOVED",
  "summary": {"products": 1, "passed": 1, "errors": 0, "warnings": 0},
  "products": [{"product_id": "PRD-0001", "declared_packs": ["ETF_RULES"], "findings": []}],
  "findings": []
}
```

分类缺失时输出 `CLASSIFICATION_MISSING`；确认但无证据输出 `CONFIRMED_WITHOUT_EVIDENCE`；`migration_derived=true` 输出 `CLASSIFICATION_MACHINE_DERIVED`。这些 finding 不能被脚本自动修复。

### 3.2 分类状态

| 状态 | 语义 | 对调查的影响（由 AI 决定） |
|---|---|---|
| `CONFIRMED` | 正式文件/正式类型支持 | 可进入对应规则包完整调查 |
| `PROBABLE` | 仅有类型字段或名称线索 | 只允许有限预调查，规则包选择必须写明不确定性 |
| `AMBIGUOUS` | 多类型线索并存 | 不自动执行专业规则，先补证或登记未决 |
| `CONFLICTED` | 类型字段与正式文件冲突 | 停止错误规则包，记录冲突 |
| `UNAVAILABLE` | 资料不足 | AI 判断是否可用通用规则；不得默认分配 `GENERIC_RULES` |

### 3.3 强制规则

1. 名称关键词不能单独确认类型。名称含“ETF”“指数基金”“债券”“信托”都不构成确认。
2. 代码形态只作线索，不能把 `PROBABLE` 升级为 `CONFIRMED`。
3. `ETF` 与 `INDEX_FUND` 同时出现时，ETF 更具体，移除宽泛的指数基金候选；`ETF_FEEDER_FUND` 优先于 `ETF`。
4. 正式类型与唯一文件类型冲突时输出 `CONFLICTED`，不得静默选择。
5. 分类变更必须保留旧记录、原因、影响步骤和专项验证重跑结果。

### 3.4 PRODUCT_TAXONOMY_LEVEL（产品分类层级）

- **L1：** 银行理财、公募基金、信托、券商资管、保险资管、私募基金、REIT、债券、股票、现金存款、结构化产品、其他。
- **L2：** 固定收益/权益/混合/现金管理理财；股票/混合/债券/货币/指数/ETF/ETF 联接/FOF/QDII/商品基金；REIT 等。
- **L3：** 复制方式、主被动、联接结构、跨市场、债券 ETF/股票 ETF/商品 ETF 等属性。

L3 是属性集合，不得用单一标签覆盖产品全部特征。

---

## 4. 规则路由（AI 选择；程序仅审计）

**选择主体是 AI。** 每进入一个新的金融产品或资管载体，AI 必须重新执行分类并自行加载该节点的规则包；程序只检查 `rule_packs/` 路径是否存在、`routing_trace` 是否覆盖每个节点。

本节 4.1–4.3 描述路由记录的结构与冲突登记要求，不表示存在一个自动路由引擎。

脚本：`scripts/route_rules.py`

### 4.1 两层路由

1. **根路由：** 按产品 L2 类型选择规则包。
2. **节点路由：** 对每个资产节点重新识别类型并选择规则包。

节点规则包的选择**没有程序映射表**。AI 必须按每个节点的法律形式与经济实质判断适用包，允许组合多个包，并在 `pack_selection_basis` 写明依据。

常见的判断参考（仅是 AI 的判断素材，不是程序的 if/else）：

| 节点形态 | 通常考虑 | 何时不适用 |
|---|---|---|
| 债券 | `BOND_MASTER_RULES` + `ISSUER_ANALYSIS_RULES` | 债券本身是 ABS 分层证券时，先走 `ABS_RULES` |
| 信托计划 | `TRUST_RULES` | 信托持有的是标准化债券时，下一层仍要回 `BOND_MASTER_RULES` |
| ETF | `ETF_RULES` | ETF 联接的母基金走 `ETF_FEEDER_RULES`，目标 ETF 再走 `ETF_RULES` |
| REITs | `REIT_RULES` | 项目公司股权与基金份额必须分别登记 |
| 公募基金 | 按具体子类型选 `PUBLIC_FUND_RULES`/`BOND_FUND_RULES`/`MONEY_MARKET_FUND_RULES`/`QDII_RULES` 等 | 名称未披露时不得按上层类型猜 |
| 发行人/债务人/担保人 | `ISSUER_ANALYSIS_RULES` | 主体与资产必须分节点，不得合并 |
| 结构无法识别 | 不得直接落 `GENERIC_RULES` | 先按 §3.5 未知结构协议调查并登记 `rule_gap` |

### 4.2 路由轨迹

`routing_trace` 只能由 AI 写入；每进入一个新载体必须重新识别并重新选包，禁止继承上层。程序只审计，不生成。每个节点至少记录：

```json
{
  "node_id": "AST-0001",
  "observed_structure": "信托计划，合同载明投向某城投平台贷款",
  "reidentified_type": "TRUST",
  "selected_rule_pack": "TRUST_RULES",
  "pack_selection_basis": "法律形式为集合资金信托，披露文件为信托季度管理报告",
  "pack_reidentified": true,
  "selected_by": "AI",
  "rule_pack_version": "1.2.2",
  "rule_pack_status": "RULE_PARTIAL",
  "recognition_evidence_ids": ["EV-..."],
  "execution_status": "EXECUTED",
  "parent_node_id": "PRD-0001",
  "conflicts": []
}
```

`execution_status`：`EXECUTED` / `PENDING` / `SKIPPED` / `CONFLICTED` / `FAILED`。缺 `selected_by: "AI"` 的记录只能视为历史未归属记录，不能当 AI 推理证据。

### 4.3 规则优先级与冲突

优先级从高到低：

1. 产品法律形式及官方身份。
2. 产品具体子类型。
3. 产品特殊结构（联接、FOF、跨市场等）。
4. 当前资产节点类型。
5. 通用穿透规则。

专项规则不得覆盖更高层级的产品身份事实。不同规则包口径冲突时，必须记录冲突类型、各规则适用条件、是否属于不同数据口径；无法解决时输出 `CONFLICTED`，不得用优先级静默掩盖。

---

## 5. 统一资产模型

### 5.1 节点类型

产品、管理人、托管人、资管载体、基金、ETF、指数、证券、债券、股票发行人、债务人、担保人、资产池、最终底层资产，均作为独立节点类型，不得混同。

### 5.2 关系类型

`HOLDS`、`INVESTS_IN`、`ISSUED_BY`、`OWED_BY`、`GUARANTEED_BY`、`MANAGED_BY`、`CUSTODIED_BY`、`TRACKS_INDEX`、`CONTAINS_ASSET`、`FEEDS_INTO`、`UNDERLYING_OF`、`CONTROLLED_BY`、`RELATED_PARTY_OF`。

每条关系必须有 `relationship_id`、端点、报告期、状态、`evidence_ids`。

### 5.3 三个独立维度

| 维度 | 示例 | 不得混用 |
|---|---|---|
| `ASSET_TYPE` | 债券、股票、贷款、存款、基金 | 不能等同于风险属性 |
| `ENTITY_TYPE` | 地方国企、城投平台、房地产企业、金融机构 | 不能由资产名称推定 |
| `RISK_CATEGORY` | 城投风险、区域集中、行业集中、信用、流动性 | 不能等同于资产类别 |

不得因名称含“城投”“地产”直接确定风险属性；必须分别取得发行人身份、主体分类和风险证据。

---

## 6. 统一金额模型（D03）

### 6.1 金额明细

所有金额字段必须绑定 `amount_detail`：

```json
{
  "amount_value": 300000000,
  "currency": "CNY",
  "amount_type": "HOLDING_MARKET_VALUE",
  "amount_unit": "YUAN",
  "valuation_basis": "MARKET_VALUE",
  "valuation_date": "2026-09-30",
  "reporting_period": "2026-09-30",
  "source_id": "EV-0007",
  "evidence_id": "EV-0007",
  "confidence_status": "CONFIRMED_AMOUNT",
  "calculation_method": "DISCLOSED_HOLDING"
}
```

### 6.2 金额类型

`PRODUCT_NET_ASSETS`、`HOLDING_MARKET_VALUE`、`CARRIER_NET_ASSETS`、`CARRIER_HOLDING_MARKET_VALUE`、`TRUST_LOAN_PRINCIPAL`、`DEBT_BALANCE`、`BOND_PAR_VALUE`、`BOND_VALUATION`、`RECEIVABLE_AMOUNT`、`FUND_UNITS`、`ASSET_POOL_BALANCE`、`OUTSTANDING_BALANCE`、`CASH_BALANCE`、`CALCULATED_EXPOSURE`、`RESIDUAL_UNDISCLOSED`、`OTHER_DISCLOSED_AMOUNT`。

禁止把净资产、持仓市值、面值、本金、债务余额、份额直接相加。

### 6.3 金额状态

`CONFIRMED_AMOUNT` / `ESTIMATED_AMOUNT` / `UPPER_BOUND_AMOUNT` / `UNQUANTIFIED_AMOUNT`。

上界金额不得标为 `CONFIRMED`；推定份额形成的风险敞口不得标为 `CONFIRMED`。

### 6.4 多层折算

每一层必须记录：

- 上层持有的载体份额 `parent_ownership_share`。
- 载体对底层资产的配置比例 `underlying_asset_allocation`。
- 每层金额口径与折算依据。
- 折算时点、公式、是否可折算。

必须逐层相乘，不得跳过中间层。任一中间层份额不可得时，整条路径输出 `identified_unresolved` 或 `unpenetrable`，不得给出伪精确金额。

### 6.5 风险金额与风险标签

同一资产可同时具有城投、区域、行业、信用、流动性标签。规则：

1. 保留底层 `asset_id`。
2. 区分“资产敞口”与“风险分类敞口”。
3. 风险标签金额不得简单相加。
4. 同一资产多标签不得重复计入组合总敞口。
5. 无资产路径的金额只能是 `RESIDUAL_UNDISCLOSED` / `OTHER_DISCLOSED_AMOUNT`，且必须有证据与计算方法。

---

## 7. 载体份额与推定（D01）

### 7.1 两个独立比例

- `parent_ownership_share`：上层产品对下层资管载体权益的持有比例。
- `underlying_asset_allocation`：下层载体对某项底层资产的配置比例。

两者不得混用。持有信托 100% 份额，不代表信托 100% 净资产投向某一笔贷款。

### 7.2 份额状态

`VERIFIED_SHARE` / `SOLE_INVESTOR_PRESUMPTION` / `SINGLE_ASSET_CONDUIT_PRESUMPTION` / `SHARE_UNAVAILABLE` / `SHARE_CONFLICTED`。

### 7.3 单一投资人推定条件

必须同时披露：单一投资人证据、载体产品结构、是否存在其他投资人、是否存在其他资产、是否存在负债或优先劣后结构、载体净资产核对、推定适用范围、失效条件。

存在其他投资人或重大其他资产时，不得推定 100%。

### 7.4 单一资产通道型信托

额外证明：载体对应单一资产/单一融资项目；底层金额与载体规模可核对；无重大其他资产或负债；来源充分；不与正式披露冲突。

不满足则保持 `SHARE_UNAVAILABLE`。

### 7.5 未知处理

不得为了提高穿透率强行折算。份额不可得或冲突时，金额进入 `identified_unresolved`；若连底层主体也无法识别，进入 `unpenetrable`。

---

## 8. 债券主档（D02）

数据对象 `BOND_MASTER` 字段：

`bond_id`、`bond_code`、`bond_short_name`、`bond_full_name`、`issuer_id`、`issuer_name`、`issuer_type`、`exchange`、`market`、`issue_date`、`maturity_date`、`bond_type`、`source_id`、`evidence_id`、`mapping_status`、`verification_date`。

### 8.1 证据等级

交易所官方债券资料、中国债券信息网、中债登、上海清算所、上市/挂牌公告、正式募集说明书等，可作为代码—简称—发行人映射的 E2 等价证据。

主档只能证明“这只债券由这个发行人发行”，不能单独证明：

- 发行人属于城投平台；
- 发行人具有房地产风险；
- 发行人存在违约风险；
- 发行人享有特定地方政府信用支持。

上述结论必须另取 `ISSUER_ANALYSIS_RULES` 证据。

### 8.2 映射状态

`UNIQUE_MAPPING` / `MULTIPLE_CANDIDATES` / `CODE_CONFLICT` / `SHORT_NAME_CHANGED` / `ISSUER_RENAMED` / `HISTORICAL_ISSUER` / `UNAVAILABLE`。

仅凭简称模糊匹配不得输出 `CONFIRMED`；多候选不得当作确认发行人。

---

## 9. 持仓视图与重复计量（D04）

视图类型：

`DIRECT_HOLDINGS` / `PRE_LOOKTHROUGH` / `POST_LOOKTHROUGH` / `AGGREGATED_HOLDINGS` / `CATEGORY_AGGREGATION` / `HISTORICAL_SNAPSHOT`。

规则：

1. 穿透前载体与穿透后底层可同时保存，但组合最终敞口必须声明使用哪个视图。
2. 不得把载体价值与其底层资产价值重复计入总资产。
3. `canonical_key` 不同不必然代表不同经济敞口；需结合资产关系、底层标的、主体、时间识别。
4. 同一发行人不同债券不得简单判为重复资产。
5. 同一债券通过不同产品持有，应保留直接/间接路径，并在组合层合并经济敞口。
6. 历史快照不得与当前快照混合计算。
7. 多路径持有必须登记 `multi_path_group_id`，输出持有路径与合并敞口。

---

## 10. 五分区与类别级资产（D05/D06）

### 10.1 五分区

| 分区 | 语义 |
|---|---|
| `penetrated` | 已穿透并取得可验证底层资产信息 |
| `identified_unresolved` | 已识别底层主体或资产，但金额无法准确折算 |
| `unpenetrable` | 已尝试穿透，但资料不足无法识别底层主体 |
| `undisclosed` | 产品资料明确未披露 |
| `unidentified` | 现有资料不足以判断资产性质或主体 |

必须互斥、同分母、同金额口径。未知金额不得虚构，不得为恒等式闭合填估算值。

### 10.2 类别级资产 `CATEGORY_LEVEL`

字段：`category_id`、`category_type`、`category_name`、`category_amount`、`category_ratio`、`reporting_period`、`disclosure_level`、`source_id`、`evidence_id`、`lookthrough_status`。

规则：

- 类别级信息可参与分类和组合统计。
- 不得冒充逐笔资产。
- 类别金额与原始披露一致。
- 逐笔主体缺失时保留 `per_instrument_status=UNAVAILABLE`，不虚构银行/发行人名称。
- 类别金额进入 `identified_unresolved`，不得进入 `penetrated`，除非另有逐笔证据。

---

## 11. 时效、检索计划与自动交付（D08/D09/D07）

### 11.1 时效

状态：`CURRENT` / `RECENT` / `AGING` / `STALE` / `SUPERSEDED` / `UNKNOWN_FRESHNESS`。

策略文件：`references/freshness-policy.json`，按产品类型和资料类型分别设定阈值。考虑产品类型、资料类型、报告期、调查基准日、披露周期、开放频率、重大事项、更新资料、历史快照。

过期不代表历史资料无价值，但不得支撑当前 `CONFIRMED` 持仓结论；历史调查保留历史时点属性。

### 11.2 检索计划

`retrieval_plan.json` 为正式档案组成，必须包含：产品身份、产品类型、应披露资料、预期持仓披露方式、官方来源、应查报告期、待穿透载体、预期底层类型、已检索来源、检索结果、失败记录、未完成项、未解决问题。

强制区分：

- `NO_RESULT`：搜索无结果。
- `FAILED`：访问失败/权限/网络错误。
- `NOT_FOUND`：官方渠道确认资料不存在。

三者不得混同。缺少检索计划不能通过完整调查验收。

### 11.3 自动交付

`scripts/build_investigation.py` 从单一 dossier 生成：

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

所有派生文件必须可删后重建；JSON/CSV/Markdown 数据一致；所有文件进入 MANIFEST 并计算 SHA-256。

---

## 12. 验证体系

### 12.1 V01–V16（保留 v1.1.0 行为）

产品身份、报告期、证据引用、金额单位、债券代码、关系图、循环、覆盖率、风险证据、穿透状态、证据等级、重复行、历史一致性、归档哈希。

### 12.2 V17–V26（v1.2.0 新增）

| 编号 | 名称 | 主要检查 | 失败码 |
|---|---|---|---|
| V17 | Exposure Amount Reconciliation | 金额类型/状态/路径/比例/多层折算/报告期/币种 | F023 |
| V18 | Share Presumption | 份额状态、推定证据、配置比例、冲突 | F024 |
| V19 | Bond Master Mapping | 主档唯一性、代码/发行人一致、模糊匹配、历史发行人 | F025 |
| V20 | View & Duplicate | 视图合法性、穿透前后重复、经济敞口、多路径合并 | F026 |
| V21 | Five-Partition | 五分区闭合、比例、类别进入、未知金额 | F027 |
| V22 | Category Asset | 类别字段/金额/比例/披露层级/状态 | F028 |
| V23 | Deliverables | 19 项必需文件、哈希、路径 | F029 |
| V24 | Freshness | 产品/证据时效、未来日期、过期支撑结论 | F030 |
| V25 | Retrieval Plan | 计划完整性、检索状态、失败记录、未完成项 | F031 |
| V26 | Cross-Platform | 结构 diff、事实/金额/证据一致性 | F032 |

### 12.3 产品专项验证 `PS-*`

- `PS-FUND`：资产组合、前十大、前五大债券、净值/份额、完整组合声明、代码。
- `PS-ETF`：实际持仓 vs 指数成份 vs PCF vs 现金替代、权重差异、PCF 日期、复制方式、联接关系。
- `PS-FOF`：子基金专项档案/底层关系。
- `PS-REIT`：接口态检查，不得宣称正式支持。

### 12.4 结果语义

`PASS` / `PARTIAL` / `FAIL` / `NOT_VERIFIABLE` / `NOT_APPLICABLE`。

- `NOT_VERIFIABLE` 不得当 `PASS`。
- `PARTIAL` 不得自动折算为通过。
- 验证器不得为通过而降低规则。

---

## 13. 目录结构

```text
financial-look-through-v1.2.0/
├── VERSION
├── DESIGN.md
├── SKILL.md
├── README.md
├── CHANGELOG.md
├── product-type-registry.json
├── references/              规则参考、时效策略
├── schemas/                 18 个 JSON Schema
├── scripts/                 核心、构建、验证、分类、路由、比较
├── rule_packs/              16 个独立规则包
├── adapters/                7 平台适配说明
├── templates/               报告/台账模板
├── tests/                   全量测试与报告
└── Investigations/          标准参考档案与重建样例
```

---

## 14. 测试与验收

### 14.1 已执行的自动化测试

| 套件 | 数量 | 结果 |
|---|---:|---|
| v1.1.0 回归 | 16 断言组 | PASS |
| v1.2 缺陷修复 | 140 | PASS |
| 架构（分类/路由/规则包隔离） | 248 | PASS |
| 产品专项（9 类合成契约夹具） | 40 | PASS |
| 跨平台 diff 契约 | 12 | PASS |
| 缺陷注入 | 26 | PASS |
| 自动交付/重建 | 13 | PASS |

v1.2.0 基线合计 495 项通过（记录见基线副本 `tests/v12-full-test-summary.json`）；v1.2.1 修订后实际执行 541 项，见 `reports/TEST-RESULTS.md`。

### 14.2 未完成的真实验收

1. 工作区未提供原 P1–P5 五个真实银行理财档案，无法执行真实产品回归。
2. 未取得 9 个真实公募基金/ETF/联接/FOF/REIT 的可核验官方报告，无法完成真实产品专项测试。
3. 未提供两个真实 AI 平台的 API/账号与同资料执行记录，无法完成真实跨平台执行；现有跨平台测试是 **结构 diff 契约测试**，不是真实双平台运行。
4. 因上述限制，最终状态只能是 `PARTIAL` 或 `PASS_WITH_ACCEPTED_LIMITATIONS`，不得为 `PASS`。

### 14.3 禁止的验收替代

- 不得用合成 fixture 冒充真实产品测试。
- 不得用静态 Adapter 配置冒充跨平台兼容。
- 不得用测试数量代替测试有效性。
- 不得删除失败测试或降低断言制造 PASS。

---

## 15. 版本与兼容

- 核心 `VERSION=1.2.2`；`schema_version=1.2.2`；`x_extensions.extension_version=B+1` 为兼容扩展，不改变核心 Schema 主版本。
- v1.1.0 / v1.2.0 / v1.2.1 档案仍可按旧语义验证；缺失 B+1 扩展按历史兼容处理，不视为历史事实错误。
- 规则包独立版本；历史调查必须记录实际使用版本，升级不得自动改变旧结论。
- 规则升级后重查需输出新旧差异、原因和证据。

---

## 16. 已知限制

1. `TRUST_RULES`、`QDII_RULES`、`INSURANCE_AM_RULES`、`PRIVATE_FUND_RULES` 为 `RULE_PARTIAL`；其余 13 个规则包为 `RULE_COMPLETE`。不得把 `RULE_PARTIAL` 宣称为完整覆盖。
2. 规则包状态与真实产品验证状态必须分开：规则完整不等于真实产品已穿透，真实案例只证明该案例。
3. 真实双平台执行缺失，属于验收限制，不是代码缺陷；六平台适配等级不得统一写成已通过。
4. 无 OCR 环境下扫描件只能登记 `UNAVAILABLE`，不得推测持仓。
5. 类别级资产只能支持类别统计，不能替代逐笔主体穿透。
6. 通用 Adapter 仍以平台结构适配为主，真实平台工具调用能力未逐一验证。

---

## 17. 设计结论

v1.2.2 / B1-COMPAT-02 已完成 AI 主导边界整改：产品分类、规则选择、行业归属、穿透终点和金额语义由 AI 负责；`classify_product.py`、`route_rules.py`、`migrate_dossier.py` 只做校验/加载/迁移；`calculate_exposure.py` 不做行业推断；重复项只输出候选。B+1 兼容扩展补齐 SC-01～SC-09 的落盘与校验，不改变核心 Schema 主版本。

但真实产品回归的广度、真实多平台执行和独立 Agent 隔离仍受环境限制；最终验收不得把结构测试、单案测试或平台加载成功等同于通用金融能力通过。

---

## 18. B+1 兼容扩展（SC-01～SC-09）

B+1 只写 `x_extensions`，不新增核心 Schema 正式字段：

| SC | 扩展位置 | 程序只做什么 | 程序不做什么 |
|---|---|---|---|
| SC-01 | `semantics.overlap_register` | 校验未决重叠未计入、未分配 | 不判断是否真重叠 |
| SC-02 | `semantics.residual_register` | 校验残差未分配、未伪造精确金额 | 不把残差推成底层资产 |
| SC-03 | `semantics.fact_comparison` | 校验口径字段与结果自洽 | 不代替 AI 判 MATCH/MISMATCH |
| SC-04～07 | `verification_context` / `verification_findings` | 校验归因、检查数、隔离声明一致性 | 不生成验证结论 |
| SC-08 | `semantics.taxonomy` | 校验 `ASSET_SECURITIZATION` 下设 ABS/ABN | 不自动改写历史分类 |
| SC-09 | `investigation` | 校验六类字段、未完成项与 gaps | 不推断历史调查深度 |

校验器：`scripts/validate_b1_extensions.py`；测试：`tests/run_b1_tests.py`；说明：`references/b1-extension.md`。旧档案无扩展为 `LEGACY_COMPATIBLE`，新档案以 `--require` 验收。
