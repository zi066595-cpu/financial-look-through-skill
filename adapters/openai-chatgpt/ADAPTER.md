# ChatGPT（Skills，Business/Enterprise/Edu 工作区） 适配说明

- **adapter_id:** `openai-chatgpt`
- **skill_version:** `1.2.2`（与正式源包一致）
- **support_mode:** `NATIVE_SKILL_UPLOAD`
- **入口（相对包根）:** `financial-look-through/SKILL.md`

## 1. 安装方式

Skills → Add → Upload from your computer（ZIP）

## 2. 包内布局

```text
financial-look-through/
├── SKILL.md              # 唯一主入口，含 name / description frontmatter
├── references/           # 判断规则
├── rule_packs/           # C01–C16 专项规则（17 个包）
├── schemas/              # 数据契约（未改动）
├── templates/            # 报告/台账模板
├── scripts/              # 可选确定性辅助
├── coverage_matrix/      # 覆盖状态与真实案例索引
└── examples/             # 最小示例
```

## 3. 加载顺序

1. `SKILL.md`（触发与硬约束）
2. `references/product-routing.md`（分类与路由）
3. `rule_packs/<pack>/RULES.md`（按当前节点类型加载，不继承上层）
4. `references/evidence-rules.md`、`look-through-rules.md`、`verification-rules.md`
5. `schemas/dossier.schema.json`（结构校验）

## 4. 工具映射与降级

| 能力 | 本平台 | 降级 |
|---|---|---|
| `web_search` | 内置联网搜索 | 见下 |
| `url_read` | 文件/链接读取 | 见下 |
| `pdf_text` | 文件解析 | 见下 |
| `code_exec` | Code Interpreter / 分析环境 | 见下 |
| `file_write` | 会话文件系统 | 见下 |
| `structured_output` | JSON 文本 + 下载 | 见下 |

无代码执行时按 references/architecture.md §6 手工算法，并声明数值未经脚本复核。

## 5. 已知限制

- Code Interpreter 会话重置后文件可能丢失，生成/验证/打包需在同一会话内完成。
- 扫描版 PDF 需 OCR，无 OCR 时不得声称已读原文。
- Skills 可用性取决于工作区设置与套餐。

## 6. 安装验证状态

| 层级 | 状态 | 说明 |
|---|---|---|
| L1 SKILL_RECOGNITION | `INSTALLATION_NOT_VERIFIED` | 未在该平台真实导入 |
| L2 RULE_LOADING | `INSTALLATION_NOT_VERIFIED` | 未验证 rule_packs/ 按需加载 |
| L3 TOOL_EXECUTION | `INSTALLATION_NOT_VERIFIED` | 未验证平台工具调用 |
| L4 FINANCIAL_INVESTIGATION | `INSTALLATION_NOT_VERIFIED` | 未在该平台完成真实调查 |

静态校验（包结构、入口、frontmatter、相对路径）结果见 `installation_guides/` 与发布包 `verification/`。**静态校验不等于安装成功。**

## 7. 官方文档

- https://help.openai.com/ （Skills in ChatGPT）
