# BioPack 本轮实验与投稿材料交付

更新：2026-11-30。固定范围内的 **六类14个工作流已全部完成**，两篇论文的选定分析路线也均完成。单细胞基础模型、人工封装对照不在本轮范围，不作为剩余任务。

这是开发后可运行能力的 **14/14**，包含既有实现、开发修复和环境复用；不是未见方法从零全自动成功率。每个方法的实际输入、Docker、原生SingularityCE、独立原方法比较和独立启动器状态分别列出。论文案例各使用两份完整公开输入，代表选定计算路线，不代表整篇论文复现。

## 方法、镜像和直接运行

| 类别 | 方法及实际版本 | 本轮主要用法 |
|---|---|---|
| scrna | Scanpy 1.11.2 | preprocess_cluster |
| scrna | SingleR 2.8.0 | reference_annotation |
| scatac | Signac 1.14.0 | atac_embedding |
| scatac | SnapATAC2 2.8.0 | atac_embedding |
| rna_atac | Seurat WNN Seurat5.2.1/Signac1.14.0 | paired_rna_atac_integration |
| rna_atac | MultiVI 1.4.2 | paired_rna_atac_integration |
| spatial | Tangram 1.0.4 | rna_spatial_mapping |
| spatial | Squidpy 1.6.5 | spatial_neighbourhood |
| bulk_rna | PyDESeq2 0.5.2 | differential_expression |
| bulk_rna | edgeR 4.4.2 | differential_expression |
| bulk_rna | limma–voom 3.62.2 | differential_expression |
| bulk_atac | MACS3 3.0.3 | peak_calling |
| bulk_atac | featureCounts 2.0.8 | region_counting |
| bulk_atac | deepTools 3.5.6 | coverage_signal |

14个方法包对应 **12个不同OCI环境**。软件清单记录实际版本，镜像文件已重新核对SHA256；共享环境按真实镜像标识去重。完整目录、主要用法和各自的Docker/Singularity命令见[方法运行索引](D:/BioPack/gpb-capability-study-20261130/method-delivery-index-02/RUN-METHODS.md)，机器索引为同目录的[index.json](D:/BioPack/gpb-capability-study-20261130/method-delivery-index-02/index.json)。

离线目标为Linux x86_64。复制整个方法目录后，按其`WORKFLOW.md`和示例请求运行；不能只复制bundle.json或将其他分析类型的h5ad直接当成合法输入。资产、数据尺度、身份和请求校验值需满足对应标准。已准备的方法运行不需要大模型账户。

两篇案例的完整包：

- [近期论文bulk RNA路线](D:/BioPack/gpb-capability-study-20261130/portable-recent-paper-02/WORKFLOW.md)：edgeR 4.0.2；完整31个培养物×19,417基因，以及完整16培养物治疗队列。预备环境下来源提交到验证完成673.500秒。未公开的其他scRNA/pseudobulk细节仍列为缺失。
- [2020年论文单细胞路线](D:/BioPack/gpb-capability-study-20261130/portable-historical-paper-02/WORKFLOW.md)：Scanpy 1.4.3和原R Harmony；完整8,569细胞输入及完整第四供体1,303细胞输入。SIF失败后的独立交付恢复耗时628.391秒，该数值不是从零封装耗时。

## 源码、安装和证据

- [工程源码、wheel和校验值](D:/BioPack/gpb-capability-study-20261130/candidate-source-04/delivery.json)：隔离候选 **0.8.4rc16**，1,274个源码文件；949项软件检查、独立wheel安装及真实方法包登记检查通过。生产0.8.3、已有用户任务和旧方法包没有被覆盖。
- [安装和网页使用](capability-quickstart-20261130.md)：候选可使用独立状态目录和8766端口；已有8765服务保持现状。
- [最终分层验收](../artifacts/gpb-capability-execution-20261130/completion-01/acceptance.json)、[14方法表](../artifacts/gpb-capability-execution-20261130/capability-summary-08/methods.csv)、[全部尝试](../artifacts/gpb-capability-execution-20261130/capability-summary-08/attempts.csv)、[阶段计时](../artifacts/gpb-capability-execution-20261130/capability-summary-08/timings.csv)。
- [同请求复用记录](../artifacts/gpb-capability-execution-20261130/reuse-supplement-01/report.json)：两个任务各3方法×3输入×2运行时，共36项通过。原增量为20次新执行和16项复用结果；本轮核验不算新增运行，也不扩大14方法分母。
- [实验补充归档](D:/BioPack/gpb-capability-study-20261130/study-delivery-03/delivery.json)：代码、输入收据、全部失败日志、结果检查、作图数据及稿件。大型真实输入和镜像保留在方法索引指定的D盘目录，不塞入源码包；同盘硬链接不构成独立备份。

本轮跟进汇总保留 **24条接入、前置检查或恢复记录**：16条失败、6条通过、2条取消。它们包含同一方法的多次开发尝试和恢复，不能直接作为自动成功率的分母。另两次WNN原方法资源资格运行、方法包整理失败和工程安装失败独立保留。第一次WNN缺少原始report，已按原始stderr、supervisor及源码校验值补后审记录，未虚构时间。

## 稿件和图片

- [英文正文Word](../manuscript/capability-20261130-final-01/manuscript.docx)、[可编辑Markdown](../manuscript/capability-20261130-final-01/manuscript.md)、[摘要](../manuscript/capability-20261130-final-01/abstract.md)。
- [补充方法Word](../manuscript/capability-20261130-final-01/supplementary-methods.docx)、[方法表Word](../manuscript/capability-20261130-final-01/table1.docx)、[图注](../manuscript/capability-20261130-final-01/figure-captions.md)、[参考文献](../manuscript/capability-20261130-final-01/references.bib)。
- [图1：保留已选框架](../figures/gpb-20261129-original-editable/BioPack_original_editable_text.svg)。原底图及可编辑文字未重画。
- [图2：方法覆盖、耗时和可运行比例](../figures/gpb-capability-20261130/figure2-final-01/figure2.pdf)。
- [图3：两篇论文选定路线与实际输出](../figures/gpb-capability-20261130/figure3-final-03/figure3.pdf)。图2/3同目录提供SVG、600 dpi PNG/TIFF、作图代码对应记录及原始图表数据。

Word通过结构检查；未使用Word/LibreOffice进行分页视觉验收，最终期刊排版由作者复核。正文不声称优于其他Agent，也不把原方法一致性写成生物学准确率提高。

## 保留的边界与投稿前事项

Singularity证据来自非root、断网Linux helper中的原生SingularityCE，直接目标HPC和Apptainer没有在本轮验证。目录95个profile仍为draft，实际方法通过不将全部目录提升为validated。历史MultiVI比较失败保留，后续独立冻结复跑通过另列；近期论文没有公开的路线细节和未测费用不补造。

本轮不再增加方法实验。投稿前需要作者姓名/单位/贡献、资助与利益冲突、许可证和永久公开地址，以及作者内容审阅和GPB最终版式核对；见[投稿清单](../manuscript/capability-20261130-final-01/submission-items.md)。
