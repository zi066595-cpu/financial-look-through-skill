# 逐笔事实锚定（FACT-ANCHOR-03）

上级：`SKILL.md` §7.11 ｜ 实现：`scripts/flt_fact_anchor.py` ｜ 校验：V42/V43 ｜ 测试：`tests/run_fact_anchor_tests.py`

## 1. 要解决什么

旧验证器只做**内部一致性**：dossier 里的 `amount`、`amount_detail.amount_value`、`amount_normalized_cny`、`ratio` 互相一致就通过。生成器如果把金额 +1 亿元，同时把明细也改成同一个数，41 项校验全通过——原始披露里根本没有这个数。

这不是"字段校验不够严"，而是**验证对象错了**：真正要被验证的是"这份报告说的这件事，在原始披露里是否真的成立"。

## 2. 边界：谁读原文，谁下结论

| 环节 | 承担者 | 说明 |
|---|---|---|
| 打开归档、抽 PDF 文本、切行、定位数字 | 程序 | 只做机械操作，不解释金融含义 |
| 存在性/邻域/行合计/残差复算 | 程序 | 纯算术与字符串，结果可复现 |
| 判断这笔金额是市值还是面值、是不是同一口径 | **AI** | 程序不知道"面额"与"市值"的区别 |
| 判断发行人是不是这笔资产的债务人 | **AI** | 程序只比对名称与代码是否同现 |
| 决定是否终止穿透、是否登记为未披露 | **AI** | 程序不得代替 |

一句话：**程序负责"原文里有没有、在不在这一行、加不加得起来"；AI 负责"这行代表什么金融含义"。**

## 3. 三重锚定

### 3.1 存在性

把声明金额转成可出现的写法（`3,236,450,536.75` / `3236450536.75` / 整数形式），在**归档原文**里检索。

- 一个都找不到 → `F048_AMOUNT_NOT_IN_ORIGINAL`。
- 找到了，但都在别的地方 → 见邻域绑定。

### 3.2 邻域绑定

金额命中的位置前后各 260 字符窗口内，必须出现该资产的名称 token 或证券代码。

原因：季报里几十个数字，`148,884,364.80` 出现两次并不稀奇。仅"存在"不足以证明这笔金额属于这个资产。邻域失败 → `F048_AMOUNT_NEIGHBORHOOD_MISMATCH`，语义是"把别处的金额分配给了本资产"。

名称 token 规则：中文名 ≥2 字；英文名 ≥5 个字母（去掉 `ETF/QDII/REIT/ABS` 等通用后缀词），避免 `ETF` 这种短 token 误命中。

### 3.3 结构行比对

原文能解析成逐笔行时（中文季报的 `序号 名称，代码，市场，数量 股，金额 元，比例%`），按行做最强校验：

- 金额逐笔比对（容差 0.02 元）
- 持有数量比对（`x_extensions.holding_quantity`）
- 代码—名称双向绑定（代码对应另一个名称也算错）
- 比例与原文披露比例比对（容差 0.6pp）
- 行合计 vs 披露合计（`F048_AGGREGATE_MISMATCH`）
- 残差 vs 「合计 − 逐笔」（`F048_RESIDUAL_MISMATCH`）
- 原文有行但 dossier 没有 → 漏项（`F048_ROW_OMITTED`）

## 4. 为什么不用 `original_text`

`evidence.original_text` 是**生成器写的摘要**。用它验证生成器，等于让被审对象自己提供证据。锚定只读 `evidence.archive.file_path`：

```json
{"archive": {"file_path": "01_原始资料/EV-0001_013402_2026Q3.pdf",
             "sha256": "92c723dd…", "mime_type": "application/pdf"}}
```

`sha256` 由 V15 校验，所以"读到的原文"与"归档时抓到的原文"是同一份。

## 5. PDF 处理与降级

- 后端：`pypdf`（可选依赖）。可用时抽取全文，按页拼接。
- 抽取结果为空或字符数 <50（扫描件）→ `UNSUPPORTED / PDF_TEXT_EMPTY_OR_SCANNED` → 该笔 `NOT_VERIFIABLE`。
- 后端未安装 → `UNSUPPORTED / PDF_BACKEND_UNAVAILABLE`。

**降级绝不等于通过。** 无法锚定的笔数必须出现在验收报告里；全部无法锚定 → V42 结果 `NOT_VERIFIABLE`。

## 6. 与 AI 独立复核的分工

| 检查 | 程序（V42/V43） | AI 独立验证器（B 级会话） |
|---|---|---|
| 金额是否改过 | 能 | 能 |
| 代码/数量/比例是否改过 | 能 | 能 |
| 合计与残差是否算错 | 能 | 能 |
| 这个发行人是否真的承担这笔债的信用风险 | 不能 | 能 |
| 这笔金额该用市值还是面额 | 不能 | 能 |
| 披露不足时是否应停止穿透 | 不能 | 能 |
| 是否存在未被披露但可推断的结构 | 不能 | 能 |

程序通过 ≠ 金融结论正确。程序只能证明"报告里的事实与原文一致"，不能证明"报告的推理成立"。

## 7. 复现命令

```bash
# 单档案锚定
python scripts/flt_fact_anchor.py --dossier <dossier.json> --root <investigation_root> --out anchor.json

# 定向错误注入（D-GEN-01..10 + 正向用例）
python tests/run_fact_anchor_tests.py \
    --feeder-dossier <dossier.json> --feeder-root <root> \
    --bond-dossier <dossier.json> --bond-root <root> \
    --out tests/fact-anchor-test-report.json
```

退出码非 0 表示存在未通过用例；报告 JSON 给出每个用例的注入点、命中码与命中信息。
