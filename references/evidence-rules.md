# 证据与来源规则（evidence-rules）

版本 1.2.1 ｜ 适用：`evidence[]`、`sources[]`、报告证据索引 ｜ 上级文件：`DESIGN.md`

## 1. 一条证据的定义

一条证据 = **一份可定位的原始资料中的一段可复核内容**，用于支撑一个具体主张（claim）。它不是“某网站说……”，也不是模型记忆。

证据必须能回答四个问题：出处在哪里（URL/文件）、哪一页/哪张表、原文怎么写、什么时候取的。

## 2. 来源层级 P0–P5

| 层级 | 来源 | 典型载体 | 证据职责 |
|---|---|---|---|
| `P0` | 监管机构及官方信息披露平台 | 金融监管总局、证监会、人民银行、基金业协会、信托登记机构、理财登记系统、交易所披露平台 | 身份、编码、合规信息、定期报告 |
| `P1` | 发行机构/管理人官网 | 产品说明书、季报/年报、临时公告、净值公告 | 持仓、策略、风险等级 |
| `P2` | 交易所与发行文件 | 债券募集说明书、发行公告、受托管理报告、ABS 计划说明书 | 债券条款、发行人、担保、分层 |
| `P3` | 专业机构正式资料 | 评级报告、审计报告、托管报告、法律意见书 | 主体资质、财务、增信 |
| `P4` | 商业金融数据库 | 付费/免费数据库的产品与持仓字段 | 补充与对照，不得替代原文 |
| `P5` | 新闻媒体及其他网络信息 | 报道、自媒体、论坛 | 仅作线索 |

**映射到证据等级：** P0/P1 → `E1`；P2/P3 → `E2`；P4 → `E3`；P5 → `E4`（无法独立验证的转述、截图、匿名帖 → `E5`）。

## 3. 证据等级 E1–E5

| 等级 | 定义 | 可否单独支持确定性结论 |
|---|---|---|
| `E1` | 监管机构、发行人、管理人原始披露 | 可以（对应 claim 类型内） |
| `E2` | 交易所/基金定期报告/募集说明书/评级报告等正式资料 | 可以（对应 claim 类型内） |
| `E3` | 专业数据库、可信机构研究 | 仅补充；单独不足 |
| `E4` | 可靠媒体 | 仅线索 |
| `E5` | 无法独立验证的网络信息 | 不得支持结论 |

**关键原则：** 商业数据库与新闻不能自动替代发行人原始披露。数据库字段与原文冲突时，以原文为准并保留冲突记录。

## 4. 必填字段

| 字段 | 类型 | 规则 |
|---|---|---|
| `evidence_id` | string | `EV-0001` 起，档案内唯一，永不复用；作废用 `status=VOIDED` |
| `source_name` | string | 机构/文件正式名称，不写“某网站” |
| `source_url` | string/null | 可访问链接；本地归档文件填 `archive.file_path`，URL 可为空但需 `source_locator` |
| `source_type` | enum | 见 schema：监管披露/发行人披露/交易所文件/定期报告/募集说明书/评级/审计/数据库/媒体/其他 |
| `source_tier` | enum | `P0`–`P5` |
| `publication_date` | date/null | 文件发布日；未知填 null 并写 `date_notes` |
| `report_date` | date/null | 数据所属报告期；持仓类证据必填且与资产报告期一致 |
| `access_date` | date | 实际访问日，必填 |
| `page_number` | string/null | PDF 页码/表号/章节，如 `12`、`表3-2`、`p.15` |
| `original_text` | string | 逐字引用，≤500 字；长文可多条证据分段 |
| `related_asset_id` | string/null | 关联资产；产品级证据填产品 ID |
| `supported_claim` | string | 一句话说明支撑什么结论 |
| `claim_type` | enum | 决定充分性门槛（见第 5 节） |
| `evidence_level` | enum | `E1`–`E5` |
| `archive` | object | `{file_path, sha256, captured_at, mime_type, bytes}`；E1/E2 必须有归档 |
| `verification_status` | enum | `UNVERIFIED/PASS/FAIL/PARTIAL/NOT_VERIFIABLE/CONFLICT` |

**日期三原则：** 发布日 ≠ 报告期 ≠ 访问日。三者混用是本项目最常见的错误之一（发现码 `F014`）。

## 5. 证据充分性矩阵

| `claim_type` | 最低要求 | 说明 |
|---|---|---|
| `PRODUCT_IDENTITY` | E1（编码）或 E2 + 第二来源交叉 | 名称相似不算 |
| `PRODUCT_STRATEGY` | E1/E2 | 说明书/合同 |
| `HOLDING_AMOUNT` | E1/E2 | 报告原表；E3 仅对照 |
| `HOLDING_RATIO` | E1/E2 或由 E1/E2 金额独立计算 | 必须注明分母 |
| `BOND_IDENTITY` | E2 | 代码 + 简称 + 发行人 |
| `ISSUER_IDENTITY` | E2 | 募集说明书/发行公告 |
| `GUARANTOR_RELATION` | E2 | 增信文件；不得并入发行人 |
| `CHENGTOU_CLASSIFICATION` | ≥2 个维度且每维 E2+，其中至少一维为 E1/E2 官方文件 | 四维规则见风险规则 |
| `REAL_ESTATE_CLASSIFICATION` | E2 | 主营构成/行业分类 |
| `LOOK_THROUGH_RELATION` | E1/E2 | 上下级投资关系需原文支持 |
| `RISK_CONCLUSION` | E2，或两个相互独立的 E3 | E4/E5 不得单独支撑 |
| `MARKET_CONTEXT` | E3/E4 | 仅背景，不进结论 |
| `OTHER` | 按最接近类型 | 需在 `notes` 说明 |

**禁止：** 用一条 E4 新闻支撑“该主体是城投”；用数据库截图替代募集说明书；用模型摘要替代原文。

## 6. 证据—结论绑定

1. `assets[]` 每条持仓至少 1 条 `HOLDING_AMOUNT` 或 `HOLDING_RATIO` 证据。
2. `relationships[]` 每条边至少 1 条 `LOOK_THROUGH_RELATION` 证据。
3. `risks[]` 每条风险至少 1 条 `RISK_CONCLUSION` 证据，且分类类风险另需分类证据。
4. 报告中每个加粗结论必须能回指 `evidence_id`。
5. `supported_claim` 必须具体（“2026Q3 季报第 12 页显示该信托持仓 3.0 亿元”），不得写“支持该结论”。

## 7. 归档与哈希

### 7.1 归档状态（v1.2.1-DELIVERY-REPAIR-01 起强制）

每项来源必须有一个归档状态，语义互斥，不得用 `COPIED` 这类"既可能是原件也可能是摘录"的值表示"原始资料已归档"：

| 状态 | 含义 | 计数口径 |
|---|---|---|
| `ORIGINAL_ARCHIVED` | 原始 PDF/HTML/OFD/Office 原件已落盘 | 只有在 `original_filename` 非空且原件哈希可复算时才计 |
| `EXCERPT_ARCHIVED` | 只有原文摘录（TXT/MD/CSV 等）落盘 | `original_filename` 必须为 null，`original_sha256` 必须为 null |
| `URL_ONLY` | 只有来源 URL 与获取记录 | 无归档文件 |
| `ACCESS_FAILED` | 来源可识别但访问失败（403/超时/反爬） | 保留失败记录与重试次数 |
| `NOT_AVAILABLE` | 原始资料无法取得 | 写明确认渠道 |
| `PENDING_RETRIEVAL` | 已识别资料，尚未完成获取 | 进 `MISSING-ARCHIVES.json` |

硬约束：

- 摘录文件的 SHA-256 **不得**写入 `original_sha256`，也不得在报告中表述为"原始报告已归档"。
- 原始文件不存在时 `original_filename` 必须为 null，不得用摘录文件名冒充。
- 同一来源同时有原件与摘录时，两者建立关联：`archive_filename` 指摘录、`original_filename` + `original_sha256` 指原件。
- 存在证据 TXT 不等于资料已归档；缺失状态不得因摘录存在而被清零。

### 7.2 文件与哈希

- 目录：`01_原始资料/<evidence_id>_<原文件名>`；原件与摘录分开命名。
- 每次采集计算 SHA-256，写入 `archive.sha256` 并注明 `sha256_scope=ARCHIVED_FILE`。
- 归档副本是等级保全手段：**有归档 + 哈希**的 E1/E2 即使原链接失效仍可按原等级使用，但须标记 `link_status=DEAD`；**仅有在线链接**的证据失效后降为 `E5`。
- 抓取时记录 `http_status`、`content_type`、`captured_at`；不可访问也要记录尝试（`retrieval_log`）。

## 8. 冲突处理

| 情形 | 处理 |
|---|---|
| 两份报告金额不同 | 先核对报告期与口径；不同期则分别保留，不合并 |
| 同一期金额不同 | 核对统计范围（全组合/前十大）与单位；仍不同则 `CONFLICT` |
| 名称不同但代码相同 | 视为同一资产，保留两个原始名称 |
| 名称相同但代码不同 | 视为不同资产，禁止合并 |
| 发行人与担保人不同 | 两条关系分别记录，不得合并 |
| 数据库与原文不同 | 以原文为准，数据库差异记入 `conflict_register` |

冲突不得静默覆盖。每条冲突记录：`conflict_id`、双方 `evidence_id`、差异点、处理结论、处理人/运行 ID、时间。

## 9. 引用与合规

1. 原文引用必须逐字；省略用 `[...]`；不得改写、翻译后冒充原文（译文放 `translation` 字段）。
2. 不绕过登录、付费墙、验证码、反爬限制；无法访问即记录不可得。
3. 不引用匿名爆料作为事实；不传播未证实的主体负面信息。
4. 涉及个人信息（自然人姓名、身份证号）必须脱敏。
5. 报告与档案仅用于调查记录，不构成投资建议。

## 10. OCR 与表格证据

- OCR 结果必须与页面图像或第二来源比对，债券代码、金额、比例三类字段必须复核。
- 债券代码易错字符：`0/O`、`1/I/l`、`5/S`、`8/B`；复核时用代码校验位或官方查询验证。
- 表格证据必须记录表号与行标识（如“表3 第5行”），不能只写页码。
- 合并单元格导致的错位必须在 `notes` 说明。

## 11. 证据生命周期

`COLLECTED → ARCHIVED → VERIFIED → (VOIDED | SUPERSEDED)`。`SUPERSEDED` 保留原记录并指向新证据，不得删除。删除操作只能标记 `VOIDED` 并写明原因。

## 12. 检索失败与“资料不存在”必须分开

检索状态：

| 状态 | 含义 | 记录要求 |
|---|---|---|
| `FOUND` | 找到并可读取 | URL、访问时间、内容摘要、证据 ID |
| `NO_RESULT` | 搜索无结果 | 查询式、来源、时间；保留后续检索项 |
| `FAILED` | 访问失败/403/超时/反爬 | 错误类型、URL、重试次数；不得写“不存在” |
| `NOT_FOUND` | 官方渠道确认无该资料 | 渠道、查询路径、确认时间 |
| `SKIPPED` | 按规则不适用 | 不适用的规则依据 |

`retrieval_plan.failures[]` 只能登记 `FAILED`；`NO_RESULT` 与 `NOT_FOUND` 分别登记。把 `FAILED` 写成 `NOT_FOUND` 属于 F031。

## 13. 债券主档 E2 等价证据

以下来源可支持“债券代码—简称—发行人”映射，等级按 E2 处理：

- 交易所官方债券资料/上市公告；
- 中国债券信息网；
- 中债登公开资料；
- 上海清算所公开资料；
- 正式募集说明书；
- 其他可验证的正式披露。

限制：

1. 主档只证明债券身份与发行人映射，不证明城投/房地产/违约/地方政府支持。
2. 简称模糊匹配不得确认；必须代码或官方文件唯一对应。
3. 发行人更名必须有 `issuer_change_evidence_id`；历史发行人必须保留历史状态。
4. 多候选、代码冲突、历史发行人不得被资产当作确认主档使用（F025）。

## 14. 金额证据绑定

每个 `amount_detail` 必须绑定 `source_id` 与 `evidence_id`；金额类证据的 `claim_type` 至少为 `HOLDING_AMOUNT` / `NET_ASSET` / `BALANCE` / `VALUATION` 之一。

- 金额证据必须能定位到页码/表号/行。
- 证据原文金额与结构化金额不一致时，以原文为准并登记冲突。
- 换算币种必须有汇率与汇率日；缺汇率时 F023，不得默认为 1。
- 单位（元/万元/亿元）必须显式记录；缺单位按不可核算处理。

## 15. 时效证据

证据时效状态：`CURRENT` / `RECENT` / `AGING` / `STALE` / `SUPERSEDED` / `UNKNOWN_FRESHNESS`。

- `STALE` 证据不得支撑当前 `CONFIRMED` 持仓/风险结论。
- `SUPERSEDED` 必须登记替代证据；旧证据保留。
- 历史快照保留原报告期，不参与当前合计。
- PCF、季报、年报、募集说明书的时效阈值不同，按 `references/freshness-policy.json`。
