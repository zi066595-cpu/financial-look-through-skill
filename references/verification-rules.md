# 独立验证器规范（verification-rules）

版本 1.2.5 ｜ 适用：`verifications[]`、`findings[]`、`verification_summary` ｜ 上级文件：`DESIGN.md`、`SKILL.md` §6.2–§6.4

## 1. 独立性（先于一切检查项）

| 要求 | 说明 |
|---|---|
| 上下文独立 | 验证轮次不得携带生成器的推理过程，只接收档案数值与证据原文 |
| 模型独立（优先） | 有条件时换模型；同模型必须新开执行轮次并声明 `independent: false` 的理由 |
| 证据重读 | 必须重新打开 `evidence[]` 原文，不得只看 `supported_claim` |
| 只读 | 验证者不得修改 `assets[]`、`relationships[]`；只能写 `verifications[]`、`findings[]`、`verification_summary` |
| 不降标 | 不得为提高通过率放宽门槛；不确定输出 `NOT_VERIFIABLE` |
| 可复算 | 比例、折算、覆盖率必须由验证者独立重算，不能抄生成器数值 |

**违规判定：** 若验证记录中 `method` 仅为“复核生成器结论”，该条验证作废（`VOIDED`），对应检查项视为未完成。

## 2. 检查项 V01–V16

### V01 产品身份
- **输入：** `product`、身份类证据。
- **方法：** ① 登记编码存在且格式符合产品类型；② 编码在档案内唯一；③ 管理人/发行机构与证据一致；④ 名称相似度检查：规范化名称相似但编码不同的产品必须分列。
- **通过：** 编码由 E1/E2 证据确认且无重复。
- **失败码：** `F010`（身份不唯一/未确认）；编码缺失 → `NOT_VERIFIABLE`。

### V02 数据日期
- **输入：** `report_date`、`publication_date`、`access_date`、`as_of_date`。
- **方法：** ① 三者不得混用；② 持仓证据 `report_date` 必须等于资产报告期；③ `access_date` ≥ `publication_date`；④ 报告期不得晚于 `as_of_date`；⑤ 时效：`as_of_date − report_date` > 270 天判定 `STALE`。
- **通过：** 日期链一致且未过期。
- **失败码：** `F022`（日期不一致）、`F009`（数据过期，WARN）。

### V03 资产名称
- **输入：** `asset_name_raw`、证据原文。
- **方法：** 归一化空白与全半角后做子串比对；表格证据需有行标识。
- **通过：** 原始名称可在原文中定位。
- **失败码：** `F011`。

### V04 持仓金额
- **输入：** `amount`、`amount_unit`、`currency`、`amount_normalized_cny`。
- **方法：** ① 数值非负；② 单位换算正确（元/万元/亿元）；③ 外币需汇率与日期；④ 与披露合计比对（容差 0.5%）；⑤ 已披露表中缺金额 → 失败。
- **通过：** 逐项与原文一致，合计可平。
- **失败码：** `F001`（单位/币种）、`F002`（金额缺失）、`F008`（合计不平）。

### V05 持仓比例
- **输入：** `ratio`、`ratio_basis`、分母。
- **方法：** ① 0 ≤ ratio ≤ 1；② 用金额/分母独立重算，绝对误差 ≤ 0.005（0.5 个百分点）；③ 口径必须声明；④ 全组合口径下合计 ≤ 1 + 容差。
- **通过：** 重算一致且口径明确。
- **失败码：** `F003`（口径不一致）、`F002`；分母未知 → `NOT_VERIFIABLE`。

### V06 债券代码
- **输入：** `bond_code`、代码类型、债券类证据。
- **方法：** ① ISIN 校验位；② 境内代码位数与市场规则；③ OCR 易错字符（`O/0`、`I/1`、`S/5`、`B/8`）检查；④ 代码须在 E2 证据原文中出现。
- **通过：** 代码格式合法且与官方资料一致。
- **失败码：** `F012`；仅有格式无原文 → `PARTIAL`。

### V07 发行人身份
- **输入：** `issuer_name`、`ISSUED_BY`/`GUARANTEED_BY` 关系、发行文件。
- **方法：** ① 发行人名称与募集文件一致；② 发行人节点存在且有 `ISSUED_BY`；③ 担保人单列；④ 不得把管理人当作发行人。
- **通过：** 主体与关系一致、担保独立。
- **失败码：** `F013`（发行人/担保人混淆）。

### V08 城投分类
- **输入：** `issuer_sector`、`dimensions[]`、分类证据。
- **方法：** 按四维规则计数：D1 股权与控制、D2 业务性质、D3 收入与现金流、D4 融资属性；每维需 E2+ 证据；至少 2 维且必须含 D1 或 D2。
- **通过：** 维度数与证据等级达标，结论与 `issuer_sector_status` 一致。
- **失败码：** `F018`（证据不足）；仅国资背景/名称 → `FAIL`。

### V09 房地产分类
- **输入：** `issuer_sector`、主营构成证据。
- **方法：** ① 主营收入占比或发行文件行业分类；② 项目属性；③ 关联方不得替代主体本身。
- **通过：** 有 E2 业务证据。
- **失败码：** `F019`；仅名称判定 → `FAIL`。

### V10 穿透关系
- **输入：** `relationships[]`、节点表。
- **方法：** ① 起止节点存在；② 关系类型合法；③ 每条边有证据；④ 载体节点必须有子节点或明确 `UNDISCLOSED/PARTIAL/AMBIGUOUS`；⑤ 环检测；⑥ 深度上限。
- **通过：** 图闭合、无环、状态齐备。
- **失败码：** `F014`（断链）、`F006`（环）、`F007`（深度/路径上限，WARN）。

### V11 重复敞口
- **输入：** `canonical_key`、路径表。
- **方法：** ① 同一键出现在不同深度 → `DOUBLE_COUNT`；② 同层重复行 → `DUPLICATE_ROW`；③ 多路径 → 记录 `multi_path`，合并金额按叶子路径求和。
- **通过：** 无跨层重复；多路径已披露。
- **失败码：** `F005`。

### V12 引用证据
- **输入：** 全部 `evidence_ids` 引用。
- **方法：** ① 引用存在且未 `VOIDED`；② `supported_claim` 具体；③ `claim_type` 满足充分性矩阵；④ E1/E2 持仓证据需页码；⑤ 报告结论均能回指。
- **通过：** 引用完整、等级达标。
- **失败码：** `F015`（等级不足）、`F016`（字段缺失）、`F020`（未知写成确定）。

### V13 信息缺口
- **输入：** `assets[]`、`gaps[]`、`coverage`。
- **方法：** ① `H` 类与 `UNDISCLOSED/UNAVAILABLE` 全部进入 `gaps[]`；② 每项有金额/占比（或注明不可核算）、原因、已尝试路径；③ 分区等式成立：`penetrated + unpenetrable + undisclosed = identified`。
- **通过：** 缺口完整、分区平衡。
- **失败码：** `F002`、`F016`、`F007`。

### V14 计算口径
- **输入：** `coverage`、比例字段、单位。
- **方法：** ① `denominator_basis` 明确；② 前十大/部分披露不得用披露合计作分母（`F004`）；③ 不同口径比例不得相加；④ 不同报告期金额不得同分母；⑤ 独立重算四项比率。
- **通过：** 口径一致、比率可复算。
- **失败码：** `F003`、`F004`、`F001`。

### V15 档案完整性（扩展）
- **方法：** ① 证据 `archive.sha256` 为 64 位十六进制；② 档案文件存在时重算比对；③ E1/E2 必须有归档；④ `SHA256SUMS.txt` 覆盖 `dossier.json` 与全部证据。
- **通过：** 哈希一致、清单完整。
- **失败码：** `F017`（哈希不符）、`F016`（归档缺失）。

### V16 跨期一致性（扩展）
- **方法：** ① `history[]` 按报告期排序；② 同键资产跨期对齐；③ 单位/口径一致；④ 旧期数据使用需标 `STALE`；⑤ 变动摘要可复算。
- **通过：** 跨期可比、变动有据。
- **失败码：** `F009`、`F001`、`F003`。

## 3. 结果码

| 结果 | 含义 | 处理 |
|---|---|---|
| `PASS` | 证据充分且核验一致 | 可发布 |
| `FAIL` | 存在明确错误 | 必须修正；未修正不得发布 |
| `PARTIAL` | 部分核验通过 | 披露未核验部分 |
| `NOT_VERIFIABLE` | 缺乏可核验证据 | 降级结论，写入缺口 |
| `CONFLICT` | 来源实质冲突 | 并列披露或裁决并记录理由 |

## 4. 发现码登记表（findings）

| 代码 | 名称 | 严重度 | 关联 |
|---|---|---|---|
| `F001` | 单位或币种不一致 | ERROR | V04/V14/V16 |
| `F002` | 金额缺失/不可核算 | ERROR | V04/V05/V13 |
| `F003` | 比例口径不一致 | ERROR | V05/V14 |
| `F004` | 分母范围错误（前十大当全组合） | ERROR | V14/V13 |
| `F005` | 重复计算（跨层/重复行） | ERROR | V11 |
| `F006` | 循环引用 | ERROR | V10 |
| `F007` | 深度/路径上限 | WARN | V10/V13 |
| `F008` | 合计与披露总额不平 | ERROR | V04/V14 |
| `F009` | 数据过期（STALE） | WARN | V02/V16 |
| `F010` | 产品身份不唯一/未确认 | ERROR | V01 |
| `F011` | 资产名称与原文不符 | ERROR | V03 |
| `F012` | 债券代码不可核验/疑似 OCR 错 | ERROR | V06 |
| `F013` | 发行人与担保人混淆 | ERROR | V07 |
| `F014` | 穿透关系断链 | ERROR | V10 |
| `F015` | 证据等级不足 | ERROR | V12 |
| `F016` | 证据字段缺失/归档缺失/链接失效 | ERROR | V12/V15 |
| `F017` | 哈希校验失败 | ERROR | V15 |
| `F018` | 城投认定证据不足 | ERROR | V08 |
| `F019` | 房地产认定证据不足 | ERROR | V09 |
| `F020` | 未知写成确定 | ERROR | V12/V13 |
| `F021` | 平台能力缺口未披露 | WARN | 报告门禁 |
| `F022` | 日期链不一致 | ERROR | V02/V14 |

严重度：`ERROR` 阻断发布；`WARN` 必须披露；`INFO` 仅记录。

## 4A. v1.2.0 新增验证 V17–V26

| 编号 | 名称 | 必查 | 失败码 | 结果语义 |
|---|---|---|---|---|
| V17 | Exposure Amount Reconciliation | 风险明细类型/状态；金额与路径复算；比例分母；多层折算；报告期/币种；推定与 CONFIRMED；载体+底层同时引用 | F023 | 偏差 >1% 为 ERROR；0.05%–1% 为 WARN；≤0.05% 视为舍入 |
| V18 | Share Presumption | 被载体持有必须有份额状态；VERIFIED 份额证据；推定八项证据；配置比例与金额/载体资产一致；不可得/冲突不得给数值 | F024 | 推定金额不得 CONFIRMED |
| V19 | Bond Master Mapping | 债券资产必须有主档；代码/发行人一致；唯一映射；模糊匹配；主档不得携带风险属性；更名证据；同代码多发行人 | F025 | 主档只证明身份 |
| V20 | View & Duplicate | 视图枚举；穿透前/后、直接/后、聚合/逐笔同键重复；经济敞口重复；历史快照进入当前图；多路径合并组 | F026 | 不同债券/不同贷款不因同发行人判重 |
| V21 | Five-Partition | 五分区字段；金额闭合；identified=三层之和；比例合计=1；类别进入 identified_unresolved；未知金额单列 | F027 | 不得为闭合填估算 |
| V22 | Category Asset | 必填字段；类别枚举；金额正数；比例=金额/净资产；FULL 不得无逐笔；类别合计≤净资产；amount_detail 一致 | F028 | 类别不得冒充逐笔 |
| V23 | Deliverables | 19 项必需文件；MANIFEST 哈希；路径存在 | F029 | 缺失即失败 |
| V24 | Freshness | 产品/证据时效按策略；未来日期；SUPERSEDED 替代；STALE 不得支撑 CONFIRMED | F030 | 历史快照保留时点 |
| V25 | Retrieval Plan | 计划字段；检索前形成；FOUND/NO_RESULT/FAILED/NOT_FOUND 分开；失败记录；未完成项对应缺口 | F031 | 空 JSON 不算完成 |
| V26 | Cross-Platform | 两平台结构 diff；关键事实/金额/证据/状态一致；自然语言差异允许 | F032 | 真实执行缺失时 NOT_APPLICABLE |

## 4B. 产品专项验证

| 编号 | 适用 | 必查 |
|---|---|---|
| `PS-FUND` | 股票/混合/债券/货币/指数/FOF/联接 | 资产组合金额≤净值；类别比例≤100%；前十大≤10；前五大债券≤5；FULL 声明需有组合；代码 6 位；份额>0 |
| `PS-ETF` | ETF、ETF 联接 | 有指数无实际持仓 FAIL；只有 PCF FAIL；实际权重≤100%；实际 vs 指数差异保留；权重差异保留；PCF 日≠报告期仅 INFO；现金替代>20% PARTIAL；复制方式；联接目标存在且比例合法 |
| `PS-FOF` | FOF | 子基金必须有专项档案或底层关系；缺失 PARTIAL |
| `PS-REIT` | REIT | 接口态检查；不得宣称正式支持 |

## 4C. 新增失败码

| 代码 | 含义 | 严重度 | 检查 |
|---|---|---|---|
| `F023` | 金额口径/路径/折算不一致 | ERROR/WARN | V17 |
| `F024` | 份额状态或推定证据不合规 | ERROR | V18 |
| `F025` | 债券主档映射不可确认 | ERROR | V19 |
| `F026` | 视图重复/历史混用/多路径未合并 | ERROR/WARN | V20 |
| `F027` | 五分区不闭合或未知金额未披露 | ERROR/WARN | V21 |
| `F028` | 类别级资产字段/金额/状态错误 | ERROR | V22 |
| `F029` | 交付物缺失/哈希不符 | ERROR | V23 |
| `F030` | 时效错误/过期支撑结论 | ERROR/WARN | V24 |
| `F031` | 检索计划缺失/状态混同 | ERROR | V25 |
| `F032` | 跨平台结构差异 | ERROR | V26 |

## 4D. 验证结果语义

- `PASS`：无 ERROR，允许 INFO。
- `PARTIAL`：存在 WARN 或已披露的不可验证项，不得当通过。
- `FAIL`：存在 ERROR。
- `NOT_VERIFIABLE`：缺少必要证据/能力，不得当 PASS。
- `NOT_APPLICABLE`：规则不适用于该档案/产品类型。

验证器不得为让测试通过而降低阈值、忽略字段或把 PARTIAL 改写成 PASS。

## 5. 三轮收敛

| 轮次 | 执行者 | 输入 | 输出 | 通过条件 |
|---|---|---|---|---|
| R1 生成自检 | 生成器 | 自身产物 | `self_check[]` | 必填字段齐、枚举合法、日期可解析 |
| R2 独立验证 | 验证器 | 证据原文 + 档案数值 | `verifications[]` | 无未解释 `FAIL` |
| R3 复核收敛 | 复核者 | R2 结果 | 修正/补证/降级记录 | 连续一轮无新增 `FAIL`，`CONFLICT` 全部有结论 |

**收敛判定：**

```text
CONVERGED      = 无 FAIL  ∧  无未处理 CONFLICT  ∧  缺口全部披露
NOT_CONVERGED  = 其余情况（最多 3 轮后强制输出，报告首行标注）
```

**禁止：** 用“部分通过”掩盖 FAIL；把 `NOT_VERIFIABLE` 计为 PASS；删除失败记录。

## 6. 验证记录字段

| 字段 | 说明 |
|---|---|
| `verification_id` | `VR-0001` 起 |
| `check_code` | `V01`–`V49` |
| `target_type` / `target_id` | 产品/资产/关系/证据/风险/档案 |
| `result` | 五种结果码 |
| `method` | 具体方法，不得写“已复核” |
| `evidence_read[]` | 实际读取的证据 ID |
| `claimed_value` / `recomputed_value` | 数值类检查必填 |
| `findings[]` | 发现码 + 说明 + 定位 |
| `performed_by` | 平台、模型、`run_id`、`independent` |
| `performed_at` | 时间戳（含时区） |
| `notes` | 限制与例外 |

## 7. 抽样（L3）

- 敞口前 10 大资产：100% 全验。
- 其余资产：至少 30% 抽样，覆盖每个资产类别与每个发行人主体。
- 抽样记录写入 `verification_summary.sampling`；未抽样部分在报告中标注“未逐项复核”。
- 发现 1 项 FAIL 时，同类别抽样比例提升至 100%。

## 8. 复核者权限

复核者可以：补证、降级状态、修正数值（须记录原值）、追加缺口、标记 `VOIDED`。
复核者不得：删除证据、改写历史运行记录、把 FAIL 直接改为 PASS 而不留修正记录。

## 9. v1.2.1 新增校验项

### V27 时点管理（F033）

必检：

- `investigation_date` 与 `as_of_date` 不一致（调查日不得替代基准日）。
- `data_effective_date` 晚于 `as_of_date` 或缺失。
- `report_period_start > report_period_end`。
- `source_publish_date` 早于 `report_period_end`（未出报告先有结论）。
- 证据 `access_date < publication_date`（时间旅行）。
- 资产 `valuation_date` 与产品报告期不一致且未 `period_mismatch_acknowledged`。
- 缺 `valuation_date` → WARN，不得视为 PASS。

### V28 资产类别与风险属性分离（F034）

必检：

- 资产 `risk_attributes` 必须属于规定枚举，且需 `risk_attribute_basis ≠ ASSET_CLASS_ONLY`。
- 类别资产不得带 `risk_confirmed`。
- 风险 `confidence ∈ {CONFIRMED, PROBABLE, SUSPECTED, UNKNOWN, EXCLUDED}`；`EXCLUDED` 需 `exclusion_basis`。
- `CONFIRMED` 不得只依赖 `HOLDING_AMOUNT` 证据；仅引用 `category_asset_ids` 时不得 `CONFIRMED`。
- `UNKNOWN` 不等于无风险；不得据此在报告中写"无相关风险"。

### 跨平台 diff 五态（V26）

`CONSISTENT` / `MINOR_DIFFERENCE` / `MATERIAL_DIFFERENCE` / `STRUCTURAL_DIFFERENCE` / `INSUFFICIENT_DATA`。

- 逐资产比较，不得只比组合总额。
- 容差：绝对 1 元；`MINOR` ≤ 0.1%；`MATERIAL` > 0.5%。
- 身份、发行人、债券代码、币种、金额时点、穿透状态、披露范围、证据来源、风险标签变化均为结构差异或重大差异。
- 任一侧缺明细 → `INSUFFICIENT_DATA`，不得报 `CONSISTENT`。

---

# 第九章 v1.2.1 金融语义修复新增规则（V29–V38）

本章规则用于约束「会计口径、金额精度、持仓状态、载体份额、关系边、证据指针、报告一致性、
风险敞口与分区语义」。均只在档案声明修复版本（`dossier_revision` 或以会计边界扩展标识）时生效；
1.0/1.1 历史档案返回 `NOT_APPLICABLE` 并记录 `skipped_reason`，不得视为通过。

## V29 会计口径一致性（F035）

- 目的：确保披露值、派生值、估算值三者分离，且恒等式不被当作证据。
- 输入：`products[].total_assets(_detail)`、`total_liabilities(_detail)`、`net_assets`、`balance_sheet`。
- 逻辑：有金额必须有 `amount_detail`（`amount_type`、`confidence_status`、`calculation_method`）；
  `ESTIMATED_AMOUNT` 不得使用以 `DISCLOSED_AMOUNT` 结尾的 `amount_type`；比例反算必须登记原始比例、
  小数位与可能区间；`balance_sheet.identity.derivation_loop=true` 时
  `evidential_value` 必须为 `NONE_CIRCULAR`；总资产为估算时 `leverage_status` 不得为 `DISCLOSED`。
- 不适用：无总资产/总负债金额的档案。
- PASS：上述条件全部满足。FAIL：任一违反。NOT_RUN：档案为历史版本。
- 案例：`S02`（估算伪装披露）、`S03`（缺精度区间）、`S04`（派生负债伪装披露）。

## V30 资产/负债/净资产语义区分（F036）

- 目的：净资产是权益金额，不得充当资产分母或资产总额。
- 逻辑：`coverage.denominator_basis=PRODUCT_NET_ASSETS` 且 `undisclosed_amount>0` → FAIL；
  单项资产金额等于总资产或净资产 → FAIL；总资产 < 净资产 → FAIL；风险以净资产为敞口基数 → FAIL。
- 案例：`S05`（110,107,028.50 被命名为未披露资产）。

## V31 金额来源与精度属性（F037）

- 逻辑：`confidence_status`、`amount_type` 必须在枚举内；`ESTIMATED_AMOUNT` 需 `calculation_method`；
  面额/本金类金额 `valuation_basis` 必须为 `PRINCIPAL`；声明 `partition_eligible=false` 的资产
  必须给出 `partition_exclusion_basis` 与 `market_value_status`。

## V32 关联交易披露 vs 实际持仓（F038）

- 逻辑：每条资产必须有 `holding_status`；`CONFIRMED_HOLDING` 的证据原文必须含持仓类表述
  （报告期末投资/持有/持仓/资产规模/面额）且证据类型属持仓金额/比例类；
  面额口径的确认持仓必须声明 `market_value_status`；
  `DISCLOSED_REFERENCE_ONLY`/`FORMER_HOLDING` 不得参与分区合计，不得进入风险敞口。
- 说明：关联交易事项本身不等于持仓；但"报告期末投资关联方发行、承销的证券的情况"属期末持仓披露，
  可据以认定持仓，金额口径仍以面额为准。

## V33 载体权益比例与穿透折算（F039）

- 逻辑：载体 `parent_ownership_share` 缺失时不得给底层资产填列金额（等同 100% 推定），
  除非 `share_status` 为已声明的推定类且附 `presumption_basis`；
  风险 `exposure_basis` 不得为 `FULL_PASSTHROUGH` 类而未取得份额。

## V34 载体至债务人/发行人关系边完整性（F040）

- 逻辑：`OWED_BY` 目标必须是 `DEBTOR` 实体且证据类型属债务/持仓/主体识别类；
  `DEBTOR`、`ISSUER` 节点必须至少有一条有证据的入边，否则 `LOOKTHROUGH_RELATION_INCOMPLETE`；
  禁止重复边与循环。

## V35 证据指针语义（F041）

- 逻辑：`related_asset_id(s)`、`related_entity_ids` 必须指向实际引用该证据的节点
  （资产/主体的 `evidence_ids` 含该证据），否则为指针错指；持仓类证据必须有页码；
  必须有原文摘录；归档哈希须为 64 位。

## V36 报告与 dossier 一致性（F042）

- 逻辑：报告必须内嵌 `<!-- DOSSIER-SNAPSHOT: {...} -->`，其字段由 dossier 复算生成；
  逐字段比较，浮点容差 0.01 元。快照缺失或字段不一致 → FAIL。
- 案例：`S13`（dossier 变更后快照失效）。

## V37 风险敞口与资产分区语义一致性（F043）

- 逻辑：`UNQUANTIFIED_AMOUNT` 不得填数值；风险金额等于分区金额时必须声明
  `x_extensions.partition_reuse_declared`；敞口不得超过关联资产经济权益上界（容差 0.5%）；
  不得以净资产为敞口基数；属性置信度与金额置信度分离（`attribute_confidence` 可选）。

## V38 载体与底层资产重复计量（F044）

- 逻辑：同一风险不得同时计入载体与其底层资产；同一 `additive_group` 内的可加风险不得共享资产；
  不同维度（资产类别/披露缺口/集中度/关联方/行业联动）不得相加。
- 案例：`S15`。

## 失败码对照（新增）

| 失败码 | 检查 | 含义 |
|---|---|---|
| F035 | V29 | 会计口径/金额来源不一致 |
| F036 | V30 | 资产、负债、净资产语义混用 |
| F037 | V31 | 金额来源或精度属性缺失 |
| F038 | V32 | 参考披露被当作持仓，或持仓缺状态 |
| F039 | V33 | 无份额证据的 100% 穿透推定 |
| F040 | V34 | 关系边缺失/错误/循环 |
| F041 | V35 | 证据指针错指或字段不全 |
| F042 | V36 | 报告与 dossier 不一致 |
| F043 | V37 | 分区金额被当作风险敞口 |
| F044 | V38 | 载体与底层重复计量 |

## 10. v1.2.3 新增校验项（FACT-ANCHOR-03）

前三项针对"内部自洽但原文已被改"的漏检；后三项针对覆盖层级、系数口径与残差节点语义。
四项均为**程序可判定的结构/算术事实**，金融语义判断仍由 AI 承担。

### V42 原始披露事实锚定（F048）

- 数据源：`evidence.archive.file_path` 指向的归档文件本身（PDF 用 pypdf 抽文本，TXT/CSV 直读）。
- 判定链：存在性 → 邻域绑定 → 结构行比对 → 行合计/残差复算 → 口径与主体绑定。
- 失败码：
  | 码 | 含义 |
  |---|---|
  | `F048_EVIDENCE_UNREADABLE` | 归档不可读/PDF 无文本层，该笔判 NOT_VERIFIABLE，不得算通过 |
  | `F048_AMOUNT_NOT_IN_ORIGINAL` | 声明金额在原文找不到 |
  | `F048_AMOUNT_NEIGHBORHOOD_MISMATCH` | 金额存在但邻域内无该资产名称/代码（把别处金额分配过来） |
  | `F048_AMOUNT_ROW_MISMATCH` | 原文逐笔行金额与声明不一致 |
  | `F048_QUANTITY_MISMATCH` | 持有数量与原文不一致 |
  | `F048_SECURITY_CODE_MISMATCH` | 代码与名称互不匹配 |
  | `F048_RATIO_MISMATCH` | 比例与原文披露比例差超容差（默认 0.6pp） |
  | `F048_REPORT_DATE_MISMATCH` / `F048_CURRENCY_MISMATCH` | 报告期/币种与原文不一致 |
  | `F048_ISSUER_ASSET_MISMATCH` / `F048_ISSUER_ENTITY_UNKNOWN` | 主体错误关联 |
  | `F048_ISSUER_SHARED_WITHOUT_MULTIPATH` | 同一实体被多个不同名称资产共用且未登记多路径（WARN） |
  | `F048_ROW_OMITTED` | 原文逐笔行没有进入 dossier（生成器漏项） |
  | `F048_AGGREGATE_MISMATCH` | 逐笔行合计与披露合计不符 |
  | `F048_RESIDUAL_MISMATCH` | 残差金额与"合计 − 已识别逐笔"不符 |
  | `F048_ESTIMATED_AS_CONFIRMED` / `F048_CLAIMED_DISCLOSED_BUT_DERIVED` | 估算/派生值被写成已确认披露值 |

- 容差：金额 0.02 元（披露到分）；比例 0.6pp（披露到 0.01%）。
- 结果为 `NOT_VERIFIABLE` 时不阻断，但最终验收必须报告该笔不可锚定。

### V43 事实比对登记（F049）

- 每个逐笔资产必须有一条 `semantics.fact_comparison` 记录，左值来自原文重读。
- `MATCH` 要求六项 criteria 全为 true 且有 `tolerance`/`tolerance_basis`；`MISMATCH` 必须有 `difference` 或 `mismatch_reason`。
- 历史档案（无 B+1 声明）降级为 WARN，不阻断。

### V44 覆盖率分层（F050）

- 要求 `semantics.coverage_layers` 含四层，各层字段齐全。
- `COMPUTED`/`PARTIAL_COMPUTED` 必须有分子、分母且比例可复算（误差 ≤1e-4）。
- `QUALITATIVE_ONLY`/`NOT_QUANTIFIABLE` **不得**填数值比例，必须给 `not_quantifiable_reasons`。
- 未解决项非空却报 100% → `F050_UNRESOLVED_BUT_FULL`。
- 只有分母口径完全相同时才比较层级高低（避免不同分母误判倒挂）；L3 与 L1 比例完全相同且无替代依据 → `F050_LAYER_SUBSTITUTION`。

### V45 敞口系数语义（F051）

- 任何使用折算系数的资产（含 `x_extensions.parent_ownership_share`）必须登记 `semantics.exposure_basis`。
- 系数必须由 `numerator_value / denominator_value` 复算一致（≤1e-4），且与资产上记录的系数一致。
- `TOTAL_ASSET_ALLOCATION`：分母口径必须是 `TARGET_TOTAL_ASSETS`，不得标 `ACTUAL_OWNERSHIP`/`CONFIRMED_SHARE`，结果不得为 `CONFIRMED_AMOUNT`，必须写 `limits`。
- 经估算系数折算的下游资产，`confidence_status` 不得为 `CONFIRMED_AMOUNT`。

### V46 残差节点语义（F052）

- `node_type ∈ {RESIDUAL_AGGREGATE, UNKNOWN_ISSUER_AGGREGATE}` 时：不得有 `issuer_name`/`issuer_entity_id`；必须有残差登记与 `derived_from`。
- 带残差语义却用 `ENTITY` 表达 → `F052_RESIDUAL_AS_ENTITY`。
- 残差节点不得出现在 `ISSUED_BY`/`OWED_BY`/`GUARANTEED_BY` 边的目标端。

## 13. v1.2.5 新增检查（V47–V49）

三项检查只读取 `x_extensions` 的 v1.2.5 命名空间；历史档案没有对应命名空间时返回 `NOT_APPLICABLE`。**`NOT_APPLICABLE` 不是 PASS**，报告中必须写明“本次未适用”及原因。

### V47 日期语义（F053/F054）

检查 `x_extensions.market_data`（兼容 `products[0].unit_nav_detail`）：

- `holding_date` 缺失 → `F053_HOLDING_DATE_MISSING`；与 `product.report_date` 不一致 → `F053_HOLDING_MISMATCH`。
- 净值快照缺 `nav_date` → `F053_NAV_DATE_MISSING`，不得默认等于持仓日；应标 `DATE_NOT_VERIFIED` 并停止收益率/费用期间计算。
- 同一 `(share_class, nav_date)` 出现两个不同净值 → `F054_NAV_OVERWRITE`；用持仓日补齐未核实日期 → `F054_NAV_DATE_DEFAULTED`。
- 有快照但无 `nav_as_of` → `F053_NAV_AS_OF_MISSING`；`nav_as_of` 不等于快照最新日期 → `F053_NAV_AS_OF_MISMATCH`。
- 发布日期与持仓日期不要求先后（说明书/合同常在持仓日之前发布），只要求分别登记；取得日早于发布日 → `F053_RETRIEVAL_BEFORE_PUBLICATION`（WARN）；档案更新时间早于取得日 → `F053_LAST_UPDATED_BEFORE_RETRIEVAL`（WARN）。
- `unit_nav` 有值但无 `nav_date` → `F054_UNIT_NAV_NO_DATE`。

结果：有 ERROR 为 `FAIL`；仅有 WARN 为 `PARTIAL`；无发现为 `PASS`。

### V48 载体清单（F055/F056）

检查 `x_extensions.carriers.items` 与 `summary`：

- 清单为空 → `F055_CARRIER_REGISTER_EMPTY`；缺 `carrier_id` / 编号重复 / 缺原始名称 / 缺管理人 → 对应 `F055_*`。
- 管理人+名称相同 → `F055_CARRIER_DUPLICATE`，同一载体不得因多个标签重复计数。
- `carrier_total` 不等于逐项条数 → `F055_CARRIER_COUNT_MISMATCH`；`category_counts` 合计不等于条数 → `F055_CATEGORY_SUM_MISMATCH`；某类别汇总与逐项不一致 → `F055_CATEGORY_COUNT_MISMATCH`。
- `manager_total` 与去重管理人数不一致 → `F055_MANAGER_COUNT_MISMATCH`；管理人数被当作载体数 → `F055_MANAGER_USED_AS_CARRIER`。
- `legal_form` 为空/非法 → `F055_LEGAL_FORM_MISSING` / `F055_LEGAL_FORM_INVALID`；`UNKNOWN` 未写原因 → `F055_LEGAL_FORM_UNKNOWN_REASON`；`CONFIRMED`/`VERIFIED` 无证据 → `F055_LEGAL_FORM_NO_EVIDENCE`；`INFERRED`/`PROBABLE`/`ESTIMATED` 无依据 → `F055_LEGAL_FORM_NO_BASIS`（WARN）。
- `rule_packs` 为空 → `F055_RULE_PACK_MISSING`；规则包不在索引中 → `F055_RULE_PACK_NOT_FOUND`；`rule_pack_status` 非法 → `F055_RULE_PACK_STATUS_INVALID`。
- `legal_form=FUTURES_AM_PLAN` 直接套用 `SECURITIES_AM_RULES` 且未声明部分覆盖 → `F056_FUTURES_EQUIVALENCE`；未登记 `rule_gaps` → `F056_FUTURES_GAP_UNDECLARED`。
- `confirmed_count`/`inferred_count`/`unknown_count`/`total_amount` 与逐项复算不一致 → `F055_SUMMARY_COUNT_MISMATCH` / `F055_AMOUNT_SUM_MISMATCH`。

程序只检查“清单是否完整、计数是否一致、规则包是否存在”，**不判断**某载体应当用哪个规则包；`rule_packs` 的选择理由与法律依据由 AI 写入档案。

### V49 费用口径（F057–F060）

检查 `x_extensions.fees` 的 `product_level` / `class_level` / `underlying_level`：

- 每个费率项必须有 `basis`（`PRODUCT_NET_ASSETS` / `CLASS_NET_ASSETS` / `PRODUCT_TOTAL_ASSETS` / `HOLDING_MARKET_VALUE` / `OTHER_DISCLOSED_BASIS`）；缺基数 → `F057`。
- 份额专属费用出现在产品层或套用到其他份额类别 → `F058`。
- 合同名义费率、时点折算费率、期间实际费用率混为一个字段或互相冒充 → `F059`。
- 收益率标 `AFTER_FEES` 仍再次扣减管理费/托管费/销售服务费 → `F060`；缺少防重复扣费说明 → `F060_DOUBLE_DEDUCTION_GUARD_MISSING`（WARN）。
- `ALLOCATION_METHOD` 未验证却把条件性份额负担写成合同事实 → `F059`。
- 期间实际费用缺平均净资产或每日计提数据时，必须 `NOT_COMPUTABLE`，不得用期末数替代。

费用计算由 `scripts/calc_fees.py` 复算；验证器只核对基数、日期、公式与口径标签，不替 AI 决定费用结构。
