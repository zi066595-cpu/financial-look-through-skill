# Claude（claude.ai 自定义 Skill / Claude Code / Claude API） 适配说明

- **adapter_id:** `claude`
- **skill_version:** `1.2.2`（与正式源包一致）
- **support_mode:** `NATIVE_SKILL_UPLOAD`
- **入口（相对包根）:** `financial-look-through/SKILL.md`

## 1. 安装方式

claude.ai：Customize → Skills → Upload skill（ZIP）；Claude Code：~/.claude/skills/ 或 .claude/skills/；API：/v1/skills 上传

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
| `web_search` | WebSearch | 见下 |
| `url_read` | WebFetch | 见下 |
| `pdf_text` | 本地 PDF 工具 | 见下 |
| `code_exec` | Bash + python3 | 见下 |
| `file_write` | 本地工作区 | 见下 |
| `structured_output` | JSON + 本地校验 | 见下 |

无 python 时用参考文件中的手工算法，并标注未经脚本复核。

## 5. 已知限制

- ZIP 内必须把 skill 目录放在顶层，且目录名必须等于 SKILL.md 的 name 字段。
- Claude Code 不支持上传，只从文件系统发现。
- 子代理不得让生成者自评，验证必须独立上下文。

## 6. 安装验证状态

| 层级 | 状态 | 说明 |
|---|---|---|
| L1 SKILL_RECOGNITION | `INSTALLATION_NOT_VERIFIED` | 未在该平台真实导入 |
| L2 RULE_LOADING | `INSTALLATION_NOT_VERIFIED` | 未验证 rule_packs/ 按需加载 |
| L3 TOOL_EXECUTION | `INSTALLATION_NOT_VERIFIED` | 未验证平台工具调用 |
| L4 FINANCIAL_INVESTIGATION | `INSTALLATION_NOT_VERIFIED` | 未在该平台完成真实调查 |

静态校验（包结构、入口、frontmatter、相对路径）结果见 `installation_guides/` 与发布包 `verification/`。**静态校验不等于安装成功。**

## 7. 官方文档

- https://claude.com/docs/skills/how-to
- https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview
