# 三个核心接口：数据说明与安装后检查

本页说明已执行的检查范围。目录生命周期仍为 draft；有实际方法结果不等于所有适用条件、来源声明和方法都经过完整验证。

| 接口 | 必需输入与含义 | 核心输出 |
|---|---|---|
| `cell_annotation/reference_transfer@2.0.0` | query、reference 两个 h5ad，细胞 × 相同顺序的基因，明确 X 或 layer；实测 RNA 的 log1p 归一化表达，物种、基因命名空间、版本、归一化一致。obs.sample_id 为非空字符串；参考另有 obs.label | 按查询细胞原顺序的 TSV：object_id、label、assignment_status、score、score_kind。只能分配参考标签；原方法弃权时 label 为空。分数保持原意义，不可用时留空且 score_kind=not_available |
| `differential_expression/bulk_design_counts@1.0.0` | 一个 h5ad，独立生物样本 × 基因，明确原始整数 read/fragment 计数。obs 中 sample_id、donor_id、source_subject_id 唯一；condition 与声明的分类协变量完整。对比两端必须存在，所有建模条件至少两个独立样本；有变化的 batch 必须进入模型，拒绝混杂或饱和设计 | 原基因顺序的 TSV：feature_id、effect、effect_kind、statistic、pvalue、padj、test_status。effect 为 log2(分子/分母)，检验统计量保留原方法含义。tested 行数值齐全，过滤/不可估计项保留行与缺失状态 |
| `dimensionality_reduction/atac_binary_embedding@1.0.0` | 一个 h5ad，细胞 × 固定区域，值严格为 0/1；记录实测原计数单位及 >0 二值化。固定 assembly、坐标、chr 命名、region_id 和区域集合校验值；每行每列非零 | h5ad 的 X 为细胞 × K 有限实数，obs_names/sample_id 与输入一致，var_names 为 dimension_1…K。uns.biopack 绑定源矩阵、区域集合、方法与 embedding 含义；不是校正后的可及性矩阵 |

所有请求使用公共 protocol_version、contract_id、inputs、parameters、execution；输出目录通过外部调度参数给定。只在相同接口 ID 且输入满足条件时承诺替换。不能把 ATAC 插入位点数量接口与二值接口混用。计数文件中的整数及来源标签只能用于一致性核对，不能证明真实的生物来源或独立性。

RNA 旧文件可缺少可选的 semantic_type、axis、evidence_kind 元数据；检查器不据此认证其来源，但存在显式矛盾时拒绝。结构化请求始终必须完整声明尺度与轴。query 和 reference 的基因对齐不能静默丢失、重排或猜测 ID。

bulk 的连续协变量、交互、配对/重复测量、技术重复、pseudobulk 和估计计数不属于上述模式。数据规模上限为原模型稠密表示的 20,000,000 个元素；此前的稀疏输入保持稀疏。效应正负不表示已证实因果关系，显著基因数量也不表示算法质量。

ATAC 输出必须保留全部输入细胞和请求的 K 个维度；K 小于细胞数与区域数分别减一的最小值。方法所需 TF–IDF、权重或其他变换记录在方法产物的 provenance 中，不能把不同方法的坐标当作数值相同的量。

## 可执行例证

安装后运行：

```bash
biopack catalog check
biopack catalog verify-examples --contract cell_annotation/reference_transfer@2.0.0
biopack catalog verify-examples --contract differential_expression/bulk_design_counts@1.0.0
biopack catalog verify-examples --contract dimensionality_reduction/atac_binary_embedding@1.0.0
biopack catalog verify-examples --output checks.json
```

这些例证位于对应 task_specs 的 examples 目录，随 wheel 安装，不需要开发者 D 盘。18 个例证包含有效输入、故障输入、有效输出和故障输出，文件确实被内容检查器读取；故障文件更新校验值，避免仅因旧 SHA256 被拒绝。输出反例必须真正到达输出检查阶段，不能用输入失败充当输出检查通过。

**这些小型文件明确为合成验证夹具，只用于接口与错误行为检查。** 其输出未运行任何科学方法，不生成 passed 的 result.json，不作为容器分析或论文数据。历史完整真实数据、同请求替换和原方法比较的记录另列于工程交付证据；安装包中的夹具不替代它们。

`catalog verify-examples` 会列出没有可执行例证的其他 profile；三个接口的例证通过不代表 91 个 profile 全部支持。退出码非零、具体失败阶段、错误码和原消息可以用来定位问题。典型代码：E_SCHEMA 为请求结构；E_SEMANTICS 为数据含义冲突；E_ID 为身份；E_DESIGN 为设计；E_SCALE 为数值尺度；E_COORDINATES/E_REGION 为区域；E_OUTPUT 为结果；E_CATALOG_EXAMPLE 为例证损坏、越界或绑定错误。
