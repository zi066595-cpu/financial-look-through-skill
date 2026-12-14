# Financial Look-through（FLT）

> 开源版本 · v1.2.5（`FIN-ANALYSIS-ZH-01`）· MIT License

FLT 是一个**供 AI Agent 使用的金融产品底层资产穿透调查 Skill**：AI 按 `SKILL.md` 的调查方法读取官方披露资料，识别产品与嵌套载体，提取持仓，折算金额，登记风险，生成证据可追溯、金额可勾稽、可由独立验证器复核的调查档案。

它不是金融产品数据库、不是分类服务、不是 API 后端，也不依赖常驻进程或数据库。仓库里的 Python 脚本只做确定性计算、结构校验、文件渲染与完整性验证，**不是执行前置条件**——不用脚本、纯靠 AI 按规则执行，同样是被支持的用法。

## 1. 版本与定位

- **skill_version:** `1.2.5`
- **revision:** `FIN-ANALYSIS-ZH-01`
- **上一版:** `1.2.4`（`FIN-ANALYSIS-ZH-01`）
- **定位:** AI 是唯一金融语义判断主体；Python 仅确定性辅助。

1.2.5（`FIN-ANALYSIS-ZH-01`）的变化：新增日期语义（持仓日/净值日/发布日/取得日/更新时间分列）、费用五口径（合同名义/时点折算/期间实际金额/期间实际费率/全口径）、共同费用分摊证据要求、资管载体逐项清单与法律形式证据门槛、Rule Pack 适用边界；验证器扩展为 **V01–V49**，新增 `calc_fees.py`、`check_carriers.py`、`validate_dates.py`、`check_report_consistency.py`、`migrate_nav_semantics.py`；报告默认简体中文。核心 Schema 与机器枚举不变，新语义写入 `x_extensions`。

1.2.4（`FIN-ANALYSIS-ZH-01`）的变化：新增金融分析推理链（事实→金融含义→风险传导→影响范围→未知条件→观察指标）、投资者决策问题自主识别、费用与提前终止条款专项调查、调查范围与完成程度分离、证据状态与中文映射、验证方式分类；新增 5 份 references 与按需报告章节。核心 Schema、CLI 参数、机器枚举和既有规则包结构不变；新增内容写入 `x_extensions` 兼容扩展层。详见 `CHANGELOG.md`。

1.2.2（`AI-LED-CORE-OPT-01`）的变化：移除 `classify()` 的分类决策、`node_pack()`/`build_trace()` 的路由决策、迁移时的分类推导与行业推断；`detect_duplicates` 改为候选检测，确认权归 AI；新增 `rule_packs/RULE-PACK-INDEX.json` 作为唯一加载入口；新增调查深度/任务类型、未知结构、验证独立性、工具自检四份规范；L1/L2/L3 仅保留为 `INVESTIGATION_LEVEL`。

1.2.3（`FACT-ANCHOR-03`）的变化：验证器 V01–V41 扩展为 **V01–V46**，新增 `scripts/flt_fact_anchor.py` 回到原始披露做逐笔事实锚定（存在性、邻域绑定、结构行比对、行合计/残差复算、代码/数量/报告期/币种/主体绑定），并修正覆盖率分层、敞口系数语义、残差节点语义三处金融语义；不新增业务功能，不扩张字段体系。详见 `CHANGELOG.md`。

**未做**：不改 `schemas/*`，不改核心数据契约，不重构 dossier 数据模型，不新增期货资管专用规则包，不做目录物理搬迁。`v1.3.0` 未发布，需另行验收。

## 2. 安装（按平台）

| 平台 | 支持方式 | 入口 | 说明 |
|---|---|---|---|
| ChatGPT（Skills） | 原生上传 | Skills → Add → Upload | 上传 ZIP，根目录为 `financial-look-through/` |
| OpenAI Codex / API | 原生目录 / API 挂载 | `~/.codex/skills/` 或 `POST /v1/skills` | 目录名即 skill 名 |
| Claude（claude.ai / Code） | 原生上传 / 原生目录 | Customize → Skills → Upload；`~/.claude/skills/` | ZIP 内目录名必须等于 `name` 字段 |
| Gemini | 手工 Agent 包装 | 系统指令 + 文件加载 `SKILL.md` | 无原生 Skill 安装规范 |
| GLM | 手工 Agent 包装 | 知识库/文件 + 系统提示 | 无原生安装规范，通常无代码执行 |
| Kimi | 手工 Agent 包装 | 长文档 + 提示词 | 无原生安装规范，默认无脚本 |
| DeepSeek | 手工 Agent 包装 | 系统提示 + 附件 | 无原生安装规范，API 侧无联网/文件系统 |

每个平台的 `adapters/<platform>/ADAPTER.md` 给出安装步骤、加载顺序、工具映射与降级路径。**`MANUAL_AGENT_PACKAGE` 不是原生安装**，不具备自动触发。

从 GitHub 获取：`git clone https://github.com/zi066595-cpu/financial-look-through-skill.git`。仓库根目录即 Skill 目录（`SKILL.md` 在根），ZIP 安装时打包整个目录、保持 `financial-look-through/` 为顶层目录名。

## 3. 目录

```text
financial-look-through/
├── SKILL.md                  # 唯一主入口（YAML frontmatter: name/description）
├── README.md                 # 本文件
├── DESIGN.md                 # 技术设计书
├── VERSION / VERSION.json    # 版本与文件清单
├── SHA256SUMS.txt            # 独立可复算的哈希清单
├── references/               # 判断规则：架构、路由、证据、穿透、验证、金额、时效、错误码
├── rule_packs/               # 17 个专项规则包（C01–C16 + 通用）
├── schemas/                  # 数据契约（本版未改动）
├── templates/                # 报告 / 台账模板
├── scripts/                  # 可选确定性辅助（校验、渲染、哈希、打包、验证）
├── adapters/                 # 8 个平台适配（含 generic）
├── coverage_matrix/          # 覆盖矩阵（三层状态）+ 真实案例索引
├── Investigations/           # 真实调查档案（证据基线，勿改）
├── examples/                 # 最小可运行示例
└── tests/                    # 回归夹具与断言
```

## 4. 使用

最小用法：告诉 Agent"调查 <产品名/代码> 的底层资产，出 FLT 档案"。

Agent 应执行：

1. 读 `SKILL.md` → 身份识别 → 产品分类（写 `classification_basis`）。
2. 按 `references/product-routing.md` 自行加载 `rule_packs/<pack>/RULES.md`；每个嵌套节点**重新分类**。
3. 先落盘检索计划，再采集证据（官方披露优先，E1/E2 等级）。
4. 提取持仓 → 建关系 → 折算金额 → 视图去重 → 五分区。
5. 主动检索产品说明书/销售文件，核对费用与提前终止条款；费用分列合同名义费率、时点折算费率与期间实际费用，不合成“综合费率”；找不到时记录检索失败，不推断。
6. 持仓日、净值日、发布日、取得日、更新时间分列；嵌套载体逐项登记并按法律形式选择规则包，不按管理人名称归类。
7. 对值得分析的结构写金融含义、风险传导、影响范围、未知条件与观察指标；不套固定模板。
8. 交给独立验证（重读原文），再渲染报告与档案；报告默认简体中文，中文状态与机器枚举同时保留。

## 5. 覆盖状态（摘要）

| 层 | 结果 |
|---|---|
| 规则覆盖 | C01–C16 全部 `RULE_COMPLETE`，仅 C09/C11/C12/C14 为 `RULE_PARTIAL` |
| 真实案例验证 | 12 个真实案例；C02/C11/C12/C14 `NOT_VERIFIED` |
| 递归穿透 | C10 `RECURSIVE_LOOKTHROUGH_VERIFIED`；C03/C05/C07 `IDENTIFICATION_ONLY`；其余 `PARTIAL` |

明细见 `coverage_matrix/PRODUCT-COVERAGE-MATRIX.md`。**`RULE_COMPLETE` 不等于已验证可用。**

## 6. 能力边界

- 不获取非公开数据（私募持仓、信托受益人、银行客户信息）。
- 不做投资建议、收益预测、主体信用评分。
- 不把季报前十大当全组合；不把类别合计当逐笔；不把面额当市值。
- 披露不足时输出“披露边界 + 停止理由”，而不是推测。
- 费用与条款以当前产品说明书原文为准；同系列产品只能作线索，不能替代。
- 金融分析是 AI 解释，不是产品披露；不构成投资建议。
- 调查范围不等于完成程度；类别覆盖率不等于逐笔覆盖率。
- 五分区必须闭合到明确分母；不闭合就是缺陷，不能用“构造性闭合”掩盖。

## 7. 已知问题

| 编号 | 问题 | 影响 | 本轮处理 |
|---|---|---|---|
| OI-001 | `product_type` 枚举无独立 ABS 值 | ABS 只能登记为 `STRUCTURED_PRODUCT` | 登记，未改 Schema |
| OI-002 | 信托/保险资管/私募公开披露不足 | 相关类别只能 `RULE_PARTIAL` | 规则写明边界 |
| OI-003 | 各平台安装验证无真实环境 | L1–L4 均 `INSTALLATION_NOT_VERIFIED` | 静态校验已完成 |
| OI-004 | 无独立期货资管规则包 | 期货资管载体只能 `RULE_PARTIAL`，复用券商资管/通用规则 | 登记规则缺口，不虚构规则包 |
| OI-005 | 多数产品未披露共同费用在份额间的分摊公式 | 份额费用负担只能给条件性结果 | 标 `ALLOCATION_METHOD=NOT_VERIFIED`，不写成合同事实 |
| OI-006 | `tests/run_semantics_tests.py` 依赖约 10MB 历史调查归档，安装包不内置 | 未提供归档时该遗留套件显示 `SKIP`，不计入默认 `run_all` | 改为环境变量/夹具目录解析，去掉绝对路径；需要时设 `FLT_SEMANTICS_ARCHIVE` 与 `FLT_SEMANTICS_ARCHIVE_CORRECTED` |

## 8. 许可

本项目以 **MIT License** 开源，许可全文见 `LICENSE`：可自由使用、修改、分发与商用，须在副本或衍生作品中保留版权与许可声明。仓库内 `SKILL.md`、`references/`、`rule_packs/`、`schemas/`、`templates/`、`adapters/`、`scripts/`、`examples/`、`tests/` 均按同一许可发布。

**引用惯例（不作许可附加条件）：** 引用调查结论时须同时引用 `evidence_id` 与原始 `source_url`，不得只引报告段落；引用本 Skill 的方法或规则时，注明项目与版本（`financial-look-through` v1.2.5 / `FIN-ANALYSIS-ZH-01`）。

## 9. 免责声明

- 本项目输出的是**调查档案与金融解释**，不是产品披露，不构成投资建议、要约、推荐或收益承诺，也不能替代产品说明书、基金合同与管理人公告。
- 结论以披露原文为准。披露不足时按 `references/` 的规则输出披露边界与停止理由，不做推测。
- 使用者据此作出的任何决策及其后果，由使用者自行承担。

## 10. 参与与发版

1. 仓库内文本文件统一 **LF** 换行（`.gitattributes` 已固定），否则 `SHA256SUMS.txt` 在跨平台克隆后无法复算。
2. 改动后先跑测试：`python tests/run_all.py`（10 个套件），以及 `python tests/run_v124_feature_tests.py`、`python tests/run_v125_semantics_tests.py`。
3. 改版本号时同步 `VERSION`、`SKILL.md` 的 `version`/`revision`、`VERSION.json` 与 `CHANGELOG.md`。
4. 发版前重建完整性清单并复核：

```bash
python scripts/make_manifest.py --root . --out SHA256SUMS.txt \
  --version-json VERSION.json --version 1.2.5 --revision FIN-ANALYSIS-ZH-01
python scripts/verify_package.py --root .
```

5. `verify_package.py` 输出 `"result": "PASS"` 后再打 ZIP、打 tag、发 GitHub Release。
