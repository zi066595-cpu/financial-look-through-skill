# 最小示例（合成夹具）

**fixture_status: `SYNTHETIC_CONTRACT_FIXTURE_NOT_REAL`**

本目录只用于演示"一份 dossier 的最小合法结构"与"派生文件如何由 dossier 生成"，**不是真实产品调查**，观测到的成分金额均为虚构。

## 用法

```bash
python ../../scripts/build_investigation.py \
  --dossier dossier.json \
  --out ./out \
  --slug SYN-MINIMAL-ETF-001 \
  --source-root .
```

生成 19 项标准档案后，用 `../../scripts/check_deliverables.py` 自检。

## 这个例子演示了什么

1. `product_type_l2=ETF` + `selected_rule_pack=ETF_RULES` 的分类记录（AI 填写，脚本只校验）。
2. 逐笔资产（`AST-0001`）+ 类别资产（`CAT-0001`）并存时如何用 `excluded_asset_ids` 避免重复计量。
3. 五分区：`penetrated 60,000,000 + undisclosed 40,000,000 = total_accountable 100,000,000`。
4. 证据等级 E5（合成）不得支撑确定性结论——真实调查必须 E1/E2。

## 不要做什么

- 不要把本夹具计入真实案例数量。
- 不要把 `https://example.invalid/` 的证据当成可核实来源。
