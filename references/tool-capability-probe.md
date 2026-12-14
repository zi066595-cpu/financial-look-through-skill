# 工具能力自检（tool-capability-probe v1.2.2）

上级：`SKILL.md` §7.4 ｜ 目的：先确认能做什么，再决定怎么说

## 1. 十项能力

| 能力 | 检查方法 | 缺失时的影响 |
|---|---|---|
| `WEB_SEARCH` | 能否检索公开网页 | 无法发现新产品/新公告，结论只能基于已有材料 |
| `URL_READ` | 能否打开并读取指定 URL | 无法核验原文，只能依赖二手转述（应拒绝） |
| `PDF_TEXT` | 能否抽取文本型 PDF | 定期报告无法逐页读取 |
| `PDF_OCR` | 能否识别扫描件 | 扫描版报告只能标 `NOT_VERIFIABLE` |
| `FILE_READ` | 能否读取本地/附件文件 | 无法处理用户提供的原始资料 |
| `FILE_WRITE` | 能否写入文件 | 可以给结论，但不能声称已归档 |
| `SPREADSHEET_READ` | 能否读 Excel/CSV | 持仓表只能人工转录，易错 |
| `CODE_EXECUTION` | 能否运行脚本 | 金额加总需手工，必须声明“未脚本复核” |
| `PERSISTENT_STORAGE` | 跨轮次是否保留文件 | 不能承诺“下次继续用同一档案” |
| `VISION` | 能否读图表/截图 | 图形化披露只能跳过或标未验证 |

## 2. 四种状态

`AVAILABLE` / `UNAVAILABLE` / `LIMITED` / `NOT_TESTED`。未测试不等于可用，也不等于不可用。

## 3. 声明义务

- 缺 `PDF_OCR`：扫描件必须写“无法完成可靠文本核验”，不得猜读。
- 缺 `FILE_WRITE`：可以输出结论，不得声称已创建档案。
- 缺 `WEB_SEARCH` / `URL_READ`：结论必须标注“未完成外部来源核验”。
- 缺 `CODE_EXECUTION`：金额必须标“人工计算，未经脚本复核”。

## 4. 记录位置

写入 dossier 的 `capabilities` 或报告首段能力表；不得把“工具存在”写成“调查成功”。
