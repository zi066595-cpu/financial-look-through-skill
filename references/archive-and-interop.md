# 档案兼容与跨模型接续（archive-and-interop）

版本 1.2.1 ｜ 适用：`dossier.json`、`runs[]`、`history[]` ｜ 上级文件：`DESIGN.md`

## 1. 目标

让同一份调查档案可以被不同 AI 平台连续使用：A 平台生成、B 平台复核、C 平台补穿透、D 平台做跨期比较，不重建数据、不丢失证据、不混淆结论。

## 2. 文件与命名

```
FLT-2026-0001/
├── dossier.json          # 事实源（UTF-8，无 BOM）
├── report.md
├── report.json
├── evidence-register.csv
├── asset-graph.mmd
├── SHA256SUMS.txt
└── evidence/EV-0001_xxx.pdf
```

- `dossier_id`：`FLT-<年份>-<四位序号>`，由首次创建者分配，后续不得更改。
- 文件名只用 ASCII、数字、短横线、下划线；中文名放字段，不放路径。
- 所有 JSON 使用 UTF-8、LF 换行、2 空格缩进、键顺序按 schema 顺序。

## 3. 顶层结构

```json
{
  "dossier_id": "FLT-2026-0001",
  "schema_version": "1.1.0",
  "skill_version": "1.1.0",
  "subject_product_id": "PRD-0001",
  "mode": "L2",
  "as_of_date": "2026-12-12",
  "producer": {"platform": "claude", "model": "claude-sonnet", "run_id": "RUN-0001"},
  "products": [],
  "assets": [],
  "relationships": [],
  "evidence": [],
  "risks": [],
  "verifications": [],
  "coverage": {},
  "gaps": [],
  "history": [],
  "runs": [],
  "capabilities": {"web_search": true, "url_read": true, "pdf_text": true, "ocr": false, "code_exec": true, "file_write": true},
  "limitations": [],
  "x_extensions": {}
}
```

## 4. 运行记录 `runs[]`（追加只读）

每次执行追加一条，不得修改历史：

```json
{
  "run_id": "RUN-0002",
  "platform": "gemini",
  "model": "gemini-2.5-pro",
  "skill_version": "1.1.0",
  "schema_version": "1.1.0",
  "mode": "L2",
  "started_at": "2026-12-12T10:00:00+08:00",
  "ended_at": "2026-12-12T10:40:00+08:00",
  "operator": "review",
  "changes": ["新增 EV-0005", "修正 AST-0003 金额", "V08 由 FAIL 改 PASS（补证）"],
  "verification_ids": ["VR-0001", "VR-0002"],
  "notes": "独立复核轮"
}
```

`operator` ∈ `generate / verify / review / migrate`。

## 5. 接续调查流程（Handoff）

新平台接手时按顺序执行：

1. 读取 `dossier.json`，校验 `schema_version`；旧版先迁移。
2. 检查 `runs[]` 最后一条与 `verification_summary`，确认上轮状态与未决项。
3. 校验 `SHA256SUMS.txt`：档案与证据哈希一致才继续；不一致标 `F017`。
4. 读取 `gaps[]` 与 `limitations[]`，确定本轮目标（补穿透/复核/跨期）。
5. 追加新 `run`，不得复用旧 `run_id`。
6. 只修改自己有权修改的字段；证据只追加，不覆盖。
7. 完成后跑验证并更新 `verification_summary`。

**禁止：** 新建一套平行字段；把本平台的私有结构写入顶层；删除他方证据。

## 6. 兼容规则

| 情形 | 处理 |
|---|---|
| 未知 `x_` 扩展字段 | 忽略 |
| 未知可选字段 | 忽略 |
| 未知状态/类型枚举 | 拒绝加载，`E-ENUM-UNKNOWN` |
| 缺必填字段 | 拒绝加载，`E-SCHEMA-REQUIRED` |
| 数值超范围 | 拒绝并报告具体字段 |
| 日期格式不符 | 拒绝，要求 `YYYY-MM-DD` |

原则：**前向容忍字段，严格校验枚举。** 否则新增类别会被静默当成旧类别，造成误分类。

## 7. 版本迁移

- `schema_version` 语义化：次版本只加可选字段；主版本可改枚举与结构。
- 迁移脚本放 `migrations/<from>_to_<to>.py`，必须幂等、可复算、保留原文件备份。
- 迁移后必须重跑 `tests/run_tests.py` 的兼容用例。
- 迁移记录写入 `runs[]`（`operator=migrate`）与 `CHANGELOG.md`。

## 8. 跨期比较（D14）

### 8.1 快照

`history[]` 每项：

```json
{
  "report_date": "2026-06-30",
  "source": "2026Q2 季报",
  "net_assets": 1000000000,
  "positions": [
    {"canonical_key": "BOND:CN1234567890", "asset_name": "XX 债", "amount": 180000000, "ratio": 0.18}
  ],
  "coverage": {"penetrated_ratio": 0.86}
}
```

允许只存摘要 + 证据引用，但必须能复算变动。

### 8.2 对齐

1. 以 `canonical_key` 对齐；键缺失时用“代码 + 发行人”或“规范化名称 + 类别”。
2. 单位统一为元；币种不同先换算并注明汇率日。
3. 口径统一：比例必须同为 `NET_ASSETS` 或同为 `TOTAL_ASSETS`；不同则先换算或禁止比较。
4. 报告期必须不同且有序；同期的两份报告按“更正版优先”。

### 8.3 输出

```
新增（NEW）：本期有、上期无
退出（EXIT）：上期有、本期无
增持（UP）/ 减持（DOWN）：金额或比例变动超阈值（默认 10%）
不变（FLAT）
口径变化（REBASED）：分母或统计范围变化，需单列
```

必须输出：新增/退出清单、前三大变动、集中度变化、覆盖率变化、数据时效提示。

### 8.4 禁止

- 把不同报告期的金额加总。
- 用本期净资产重算上期比例而不说明。
- 只比较前十大而宣称“全组合变化”。
- 对已退出资产继续计敞口。

## 9. 冲突与历史

- 历史证据只追加，不覆盖；冲突保留双方并记 `conflict_register`。
- 旧结论被新证据推翻时，旧记录标 `SUPERSEDED` 并指向新记录，不删除。
- 报告中如引用旧期数据，必须标 `STALE` 与日期。

## 10. 隐私与安全

- 档案不含自然人身份证号、手机号；确需提及自然人时脱敏为“张某”。
- 证据文件只读，禁止执行。
- 分享档案时同时提供 `SHA256SUMS.txt`，接收方先校验再使用。
- 不把档案上传到不可信平台；跨平台传输使用 ZIP + 哈希。

## 11. v1.2.0 标准档案目录

```text
Investigations/<产品名称>_<登记编码>_<调查日期>/
├── 01_原始资料/
├── 02_结构化持仓/
│   ├── holdings.json
│   ├── holdings.csv
│   ├── asset_relationships.json
│   ├── exposure_summary.json
│   └── asset-graph.mmd
├── 03_证据索引/
│   ├── evidence_index.json
│   ├── evidence_index.csv
│   ├── evidence-register.csv
│   ├── source_manifest.json
│   └── retrieval_plan.json
├── 04_调查报告/
│   ├── report.json
│   └── report.md
├── 05_验证记录/
│   ├── verification.json
│   ├── validation_results.json
│   └── test_results.json
├── 06_历史比较/
│   ├── history.json
│   └── comparison.json
└── MANIFEST.json
```

19 项必需文件不得缺失；`MANIFEST.json` 记录每文件 SHA-256、大小、生成时间、版本。

## 12. 平台适配与真实验证

7 个适配器：OpenAI、Gemini、Claude、GLM、Kimi、DeepSeek Harness（DSH）、Generic。

每个适配器必须声明：`adapter_id`、`platform`、`model`、`capabilities`、`limitations`、`schema_version`、`rule_pack_compatibility`、`manual_fallback`、`last_tested_at`。

静态配置检查与真实执行验证必须分开报告：

- 静态检查：字段完整、接口可加载、命令映射正确。
- 真实执行：同一档案/资料由至少两个平台解析，输出结构 diff。
- 无真实执行证据时只能写 `STATIC_ONLY` / `NOT_VERIFIABLE`，不得写兼容性通过。

## 13. 跨平台结构 diff

比较字段：

产品身份、持仓数量、持仓金额、资产类型、发行人、资管载体关系、穿透状态、证据引用、风险识别、未解决事项。

结果：`CONSISTENT`、`MINOR_DIFF`、`MATERIAL_DIFF`。金额允许 1% 容差；自然语言报告不要求逐字一致。

## 14. 重建与冷启动

- 删除派生目录（02/03/04/05/06）后，保留 `01_原始资料` 与结构化源数据，必须能重建全部派生文件。
- 重建前后逐文件哈希一致；不一致必须解释。
- ZIP 解压到新目录后独立运行 `tests/run_all.py` 或等价命令，不依赖原工作区。

## 15. 版本与复现

每次调查记录：FLT 版本、规则包版本、适配器版本、Schema 版本、生成时间、运行环境。

历史调查可按指定规则包版本复现；升级规则包不得自动改写历史结论。

## 16. 打包

ZIP 必须包含：`DESIGN.md`、`SKILL.md`、`VERSION`、`README.md`、`CHANGELOG.md`、`references/`、`schemas/`、`scripts/`、`rule_packs/`、`adapters/`、`templates/`、`tests/`、`product-type-registry.json`、`SHA256SUMS.txt`。

外部提供 `SHA256SUMS.txt` 与 ZIP 的 SHA-256；接收方先校验再解压。

## 17. 历史档案迁移（v1.1 / v1.2.0 → v1.2.1）

命令：

```bash
python scripts/migrate_dossier.py --input <dossier.json|目录> --from 1.1 --to 1.2.1 \
  --out <输出目录> --timestamp 2026-12-12T10:00:00+08:00
```

产出：`<dossier_id>__migrated_to_1.2.1.json`、`migration-log.json`、`migration-diff.md`、`MIGRATION-SHA256.txt`。

分类：

| 类别 | 含义 | 处理 |
|---|---|---|
| `AUTO_MIGRATED` | 字段改名/新增空容器/版本号 | 直接转换 |
| `AUTO_DERIVED` | 由既有事实确定性推导（金额明细、时效、份额语义、覆盖率重算） | 转换并标注 |
| `PENDING_CONFIRMATION` | 无法确定（历史无视图、无份额、分类需复核） | 保留未知，列入清单 |
| `NOT_MIGRATABLE` | 迁移无法生成（检索计划、双平台执行记录） | 写占位并标 `NOT_MIGRATABLE`，必须重新调查 |

约束：

- 原档案只读，输出目录与源目录不同，同名文件默认拒绝覆盖（需 `--force`）。
- 记录 `source_sha256` / `migrated_sha256` / `migrated_at` / `migration_version`。
- 不得把当前新发现回填为历史已确认事实。
- 迁移后档案进入 V01–V28 校验；未通过的项如实保留（尤其是检索计划缺失时 V25 FAIL）。
