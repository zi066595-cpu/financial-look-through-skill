# OpenAI Codex（CLI / IDE 扩展 / Codex app）+ OpenAI API Skills 适配说明

- **adapter_id:** `openai-codex`
- **skill_version:** `1.2.2`（与正式源包一致）
- **support_mode:** `NATIVE_SKILL_DIRECTORY`
- **入口（相对包根）:** `financial-look-through/SKILL.md`

## 1. 安装方式

~/.codex/skills/<name> 或 ./.codex/skills/<name>；API 用 POST /v1/skills 上传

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
| `web_search` | Codex 联网 | 见下 |
| `url_read` | 本地/远程读取 | 见下 |
| `pdf_text` | 本地 PDF 工具 | 见下 |
| `code_exec` | shell + python3 | 见下 |
| `file_write` | 仓库或容器文件系统 | 见下 |
| `structured_output` | JSON 文件 + schema 校验 | 见下 |

容器无网络时只核查本地材料，报告声明 web_search=false。

## 5. 已知限制

- skill 发现依赖 name/description，描述过长会被截断，须保持触发语明确。
- API 挂载（container_auto）时脚本在容器内运行，路径以解压后的 skill 目录为准。

## 6. 安装验证状态

| 层级 | 状态 | 说明 |
|---|---|---|
| L1 SKILL_RECOGNITION | `INSTALLATION_NOT_VERIFIED` | 未在该平台真实导入 |
| L2 RULE_LOADING | `INSTALLATION_NOT_VERIFIED` | 未验证 rule_packs/ 按需加载 |
| L3 TOOL_EXECUTION | `INSTALLATION_NOT_VERIFIED` | 未验证平台工具调用 |
| L4 FINANCIAL_INVESTIGATION | `INSTALLATION_NOT_VERIFIED` | 未在该平台完成真实调查 |

静态校验（包结构、入口、frontmatter、相对路径）结果见 `installation_guides/` 与发布包 `verification/`。**静态校验不等于安装成功。**

## 7. 官方文档

- https://developers.openai.com/codex/skills（Agent Skills – Codex）
- https://platform.openai.com/docs/guides/skills（Skills in OpenAI API）
