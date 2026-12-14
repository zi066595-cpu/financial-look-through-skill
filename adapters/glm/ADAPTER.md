# 智谱 GLM / ChatGLM（智能体平台与 API） 适配说明

- **adapter_id:** `glm`
- **skill_version:** `1.2.2`（与正式源包一致）
- **support_mode:** `MANUAL_AGENT_PACKAGE`
- **入口（相对包根）:** `financial-look-through/SKILL.md`

## 1. 安装方式

无原生 Skill 安装规范；以智能体“知识库/文件”+ 系统提示方式加载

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
| `web_search` | 检索插件/API | 见下 |
| `url_read` | URL 抓取 + 文档解析 | 见下 |
| `pdf_text` | 文档解析 | 见下 |
| `code_exec` | 默认无 | 见下 |
| `file_write` | 视产品而定 | 见下 |
| `structured_output` | JSON 文本 | 见下 |

无文件系统时以对话内 JSON 交付，声明未落盘。

## 5. 已知限制

- 默认无代码执行，必须手工算法并标注未复核。
- 检索摘要可能缺页码，E1/E2 持仓证据需补原文。
- 长文档易截断，需分阶段输出 evidence[]。

## 6. 安装验证状态

| 层级 | 状态 | 说明 |
|---|---|---|
| L1 SKILL_RECOGNITION | `INSTALLATION_NOT_VERIFIED` | 未在该平台真实导入 |
| L2 RULE_LOADING | `INSTALLATION_NOT_VERIFIED` | 未验证 rule_packs/ 按需加载 |
| L3 TOOL_EXECUTION | `INSTALLATION_NOT_VERIFIED` | 未验证平台工具调用 |
| L4 FINANCIAL_INVESTIGATION | `INSTALLATION_NOT_VERIFIED` | 未在该平台完成真实调查 |

静态校验（包结构、入口、frontmatter、相对路径）结果见 `installation_guides/` 与发布包 `verification/`。**静态校验不等于安装成功。**

## 7. 官方文档

- https://open.bigmodel.cn/dev/api （本轮未取得原生 Skill 规范页）
