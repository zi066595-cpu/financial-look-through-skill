# FLT AI 能力测试协议

本目录独立于 `tests/`（Python 结构测试）。这里记录“AI 是否真的会调查”。

## 1. 目录

```text
ai-tests/
├── PROTOCOL.md               # 本文件
├── cases/
│   ├── TEMPLATE.json         # 用例模板
│   └── <case_id>.json        # 真实案例（产品、来源、报告期）
└── results/
    └── <case_id>.json        # 执行结果（能力项 + 证据 + 限制）
```

## 2. 执行步骤

1. 选定真实公开产品，登记名称、代码、报告期、官方来源。
2. 生成器（AI）按 `SKILL.md` 调查并写档案；记录检索词与失败项。
3. 冻结 `dossier.json` 与 `01_原始资料/` 的 SHA-256。
4. 验证器（独立上下文或独立 Agent）只拿冻结清单与原文，独立提取后比对。
5. 写结果：13 项能力逐项判定，附证据指针。
6. 声明独立性等级；做不到隔离就写 `ISOLATION_NOT_VERIFIED`。

## 3. 禁止

- 用 Python 单测替代 AI 执行记录。
- 用合成案例冒充真实案例。
- 把“规则存在”写成“能力已验证”。
- 把同一模型同一会话的重复检查写成独立验证。

## 4. 结果最低字段

`case_id`、`product`、`report_period`、`sources[]`、`generator`、`verifier`、`isolation_level`、`capabilities{1..13}`、`limitations[]`、`conclusion`。
