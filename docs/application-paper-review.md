# 两篇应用论文的封装审查边界

本轮按“论文提供软件线索，源码证明可执行入口，容器证明实际可运行”逐层验证。选择两篇非方法发布论文，测试既有方法能否通过知识库接入；它们不是独立保留的论文评测集。执行状态以 `artifacts/paper-knowledge-acceptance.json` 为准。

## 分析为主：肺腺癌公共数据整合

[Frontiers in Immunology，2024，10.3389/fimmu.2024.1366096](https://www.frontiersin.org/journals/immunology/articles/10.3389/fimmu.2024.1366096/full)主要分析 GEO 单细胞数据、TCGA 与多个验证队列，也包含细胞培养和 RT-PCR 验证。

| 计算部分 | 论文证据与版本 | 本轮处理 |
|---|---|---|
| RNA 质控与表达变换 | PDF 第3页 Scanpy 1.9.1 | 按精确发行版测试公共 QC 与 log1p contract；未复刻论文全部筛选条件 |
| 同模态整合与聚类 | Harmony、HVG、PCA、Louvain、UMAP | 保留流程记录；Harmony 描述中出现 anchors/校正矩阵，需原始脚本澄清 |
| 细胞注释 | CellTypist，给出仓库 | 模型文件、软件版本未固定；本轮未运行 |
| 通讯与轨迹 | CellChat、Monocle3 | 版本、数据库及具体调用未完整固定；本轮未运行 |
| 调控网络 | pySCENIC 0.10.0 | 有版本，参考 TF/motif/ranking 资产尚未核实；本轮未构建 |
| bulk 通路/免疫解释 | GSVA、GSEA、ssGSEA、TIMER2.0、ESTIMATE、TIDE | 不把线上数据库结果当成本地已封装方法；本轮未运行 |
| 生存模型与突变分析 | glmnet、survival 等；maftools | 保留来源记录；生存建模与 DNA 突变分析不加入当前 RNA/ATAC 任务目录 |
| 湿实验 | 细胞培养、RNA 提取与 RT-PCR | 不作为软件容器能力 |

“DCA”在此文指 decision curve analysis，不是单细胞去噪方法 Deep Count Autoencoder。初始字面匹配出现过这一误报，已加入保守消歧测试。目录匹配仍不是具有完整召回率/精确率证明的识别器。

## 湿实验为主：SMA 类器官研究

[Nature Communications，10.1038/s41467-025-67725-1](https://pmc.ncbi.nlm.nih.gov/articles/PMC12847787/)以类器官与反义寡核苷酸处理实验为主体，包含单细胞、bulk RNA 和多种下游计算分析。

| 计算部分 | 论文版本/条件 | 本轮处理 |
|---|---|---|
| RNA QC 与变换 | 第15页 Scanpy 1.9.6、pandas 2.2.0、NumPy 1.26.3 | 同时固定三项；按公共输入测试，未把部分 QC 指标称为完整 QC |
| 双细胞识别 | Scrublet 0.2.3 | 记录真实版本和逐样本前提；本轮未运行 |
| scRNA 整合与映射 | 主分析 scVI-tools 1.1.0；另一参考映射路线为1.3.0；scArches 0.6.1 | 多版本是不同路线的证据，不能自动合成一个版本。模型训练、参考图谱和预测使用分别记录 |
| 组成差异 | milopy 0.1.1 | 需样本重复和设计信息；本轮未运行 |
| pseudobulk 差异表达 | PyDESeq2 0.4.4、Python decoupleR 1.6.0 | 必须从原始计数按真实生物样本聚合；不能用单供体 PBMC 的细胞伪造重复 |
| 发育与调控分析 | CellRank 2.0.0、pySCENIC 0.12.1、Palantir 1.3.3、scFates 1.1.1 | 原始层含义、轨迹根和 motif 资产需要独立检查；本轮未运行 |
| 剪接/bulk 分析 | STAR、rMATS、edgeR 等各有独立前提 | 不由 h5ad-only 测试推断支持 reads/BAM；本轮未运行 |
| 专有服务与实验 | IPA、成像/湿实验 | 授权服务不能被声称为无资产、离线可用的软件；实验操作不封装为算法 |

论文中主分析使用 `normalize_total(target_sum=None)`；当前公共合同要求显式的数值 target_sum。试验使用 10000，证明同一方法在标准请求下可用，**不等同于重现该段论文默认参数**。另一路参考注释描述确有 10000，但不能据此把两条流程合并。

该文还描述在缺失时从主表达矩阵建立 spliced/unspliced 层。若后续接入该路线，必须保留其人工构造的来源，不能登记成实测剪接观测或借此宣称 RNA velocity 支持。

## 数据与一致性验证

两份测试输入来自公开 10x PBMC3k 原始 counts，各96个细胞、768个非零基因，选择规则和源 SHA256 固定；它们是技术运行数据，不是两篇论文的原始队列。两篇任务使用字节相同的请求和数据；论文版本通过外部镜像选择切换。

参考程序在适配器生成前固定，直接调用各容器内对应历史版本的 Scanpy，不导入适配器。QC 的身份、counts、基因数和保留标记精确比较；归一化数值采用预先声明的 `rtol=1e-6, atol=1e-8`，保持稀疏比较。两个版本仍属于同一方法，不能计作“两种不同算法”的论文验收。

首轮失败属于开发记录：分析论文的版本字段混入说明，实验论文的一个引文未逐字保留。后续通用控制器修复和完整重试单独编号；没有人工编辑生成的科学适配器。这些试验用于发现工程缺口，不能由此报告全自动 holdout 成功率。
