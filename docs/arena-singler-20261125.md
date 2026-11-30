# 专用细胞注释方法接入：SingleR 2.8.0

2026-11-25。本轮按照上一轮报告的顺序，将已有 scRNA 注释比较流程扩展到专用方法 SingleR。**两份真实查询输入的 Docker 分析、独立原方法比较，以及 Apptainer/SingularityCE 的 SIF 分析均通过。** 单独交付的标准库启动器也完成一次 Linux Docker 实跑。开发者编写了适配器；这不是冻结后的全自动新方法接入实验。

结果与镜像均位于 `E:\paper2container\artifacts\arena-singler-20261125`。后端沿用 E 盘专用 `BioPack-Annotation-20261125`，没有启动旧故障发行版。

## 完成了什么

| 层次 | 本轮证据 |
|---|---|
| 方法及版本 | SingleR 2.8.0，scran 1.34.0；Debian 包分别为 2.8.0+ds-3、1.34.0+dfsg-3 |
| 来源核对 | 官方源归档摘要固定；发行版原始源码中的 27 个算法文件与官方归档一致，无启用的补丁 |
| 接口 | 沿用 `cell_annotation/reference_transfer@1.0.0`，仍为 draft |
| OCI 构建 | 1 次构建通过，在原固定基础镜像上增加固定版本依赖 |
| Docker 分析 | 2 / 2，通过现有 arena 执行和公共指标读取器 |
| 独立原方法 | 2 / 2；标签、身份、剪枝结果一致，所有分数最大绝对差 0 |
| SIF 转换 | 从已验证 OCI 导出的归档生成原生 SIF |
| Apptainer 1.5.5 | 2 / 2 |
| SingularityCE 4.6.0 | 2 / 2 |
| 独立启动器 | Linux WSL 中额外 1 次 Docker 分析通过，并与既有独立参考一致 |
| 比较器测试 | 8 项通过，包括错误标签、重复 ID、分数缺失/篡改、错误分数含义和剪枝信息丢失 |
| 方法库与环境索引 | 已登记；原有 17 条 bundle 路径全部保留，记录实际 Python/R/系统软件版本 |

SIF 实测是在非 root、断网的 Docker Linux helper 中运行，不是直接宿主或 HPC 验证。两种 SIF 各运行同样的两份输入，复用此前两个独立原方法输出进行比较；没有增加独立参考拟合。本轮实际科学执行共 9 次：2 次主 Docker、2 次独立原方法、4 次 SIF、1 次启动器检查。只有 2 个唯一方法/输入组合，来自一个研究，不能当成 9 个独立实验数据集。

## 同一请求增加一种方法

本轮直接使用上一轮 E 盘的 D30/D31 请求及其 h5ad，没有改参数、归一化、特征或标签体系。查询真值仍只在评测端，容器只接收声明的查询和参考。调度器、公共验证器和指标读取器均未改变。旧冻结文件可以继续通过校验。

现有 arena 试验运行器每张清单指定一张分析镜像。本轮用单独的增量清单记录新增方法，并把结果与上一轮结果按相同输入汇合；没有把旧方法重新执行的记录伪造成本轮结果，也没有声称已经实现任意多 bundle 的正式 arena 编排。

SingleR 的单细胞参考流程在参考标签内进行 Wilcoxon 标记基因选择。固定 `de.n=10`，其余具体调用、数据转换和输出说明见 [适配器手册](../adapters/singler/README.md)。适配器采用稀疏 Matrix Market 转换并检查数值往返一致；独立原方法脚本使用另一套有大小上限的 TSV 转换和直接 R 调用。两者使用同一固定软件环境，未独立重建另一套依赖。

参考依据为 [Bioconductor 3.20 SingleR 单细胞参考指南](https://bioconductor.org/books/3.20/SingleRBook/sc-mode.html)。本文使用明确的发行版本，不把它称为原始 2019 年论文的完整环境复现。

## 科学输出及解释

| 查询 | 有来源标签的细胞 | 标签一致率 | Balanced accuracy | Macro-F1 | 原生剪枝标记数 |
|---|---:|---:|---:|---:|---:|
| D30 | 112 / 120 | 94.64% | 96.36% | 0.9167 | 7 / 120 |
| D31 | 110 / 120 | 96.36% | 97.64% | 0.9501 | 5 / 120 |

共同输出采用 SingleR 原生 `labels`，因此分配覆盖率是 100%；不能据此声称全部分配都可信。原生 `pruned.labels`、剪枝标记、完整分数矩阵和 RDS 均保留。`delta.next` 是注释边距，不是概率。上表不使用剪枝标签过滤细胞，不能解读为拒识性能评价。

数据仍是同一个 Muraro/GSE85241 胰腺研究：D28/D29 共 240 参考细胞，两个查询供体各 120 细胞，2,000 个参考侧选择的基因。来源缺少标签的 18 个查询细胞不进入一致性指标，但保留在对象数和输出中。与来源作者标签一致，不代表独立生物学真值。采用小型、顺序抽取的子集，不能外推跨队列性能或对算法作普遍排名。

## 使用

项目中的 Windows 调用：

```powershell
$env:BIOPACK_JOB_ROOT = 'E:\paper2container\artifacts\arena-singler-20261125\runtime-jobs'
.\.venv\Scripts\python.exe -m biopack run --tool singler-reference --request artifacts/arena-singler-20261125/delivery/validation-inputs/D30.json --runtime docker --output artifacts/my-singler-run
```

Linux 目标机可复制整个 `delivery/`，无需安装 BioPack 或调用大模型：

```bash
python3 run.py --request validation-inputs/D30.json --runtime docker --output results/D30
python3 run.py --request examples/D31/D31.json --runtime singularity --output results/D31-sif
```

第二条是目标机复验命令，原生 SIF 的网络命名空间和资源限制仍需目标主机允许。镜像约 512 MB 的 Docker 归档及 498 MB 的 SIF，精确字节数和摘要在验收文件中。源依赖信息在 `software-inventory.json`，供后续匹配环境时查询，不能仅凭包名相似直接判定兼容。

完整实验可使用本轮 `Run-Experiment.ps1`，默认新建 attempt-02/reference-02/sif-attempt-02，拒绝覆盖已有输出。运行后需保留新的结果，不把它计作新生物学样本。

## 验收范围和下一步

机器记录见 [acceptance.json](../artifacts/arena-singler-20261125/acceptance.json)。旧记录、冻结输入和失败历史未改写。没有修改 BioPack 控制端代码或原算法，也没有新 wheel 安装声明；交付复用此前验证过且摘要一致的 wheel，新增适配器保存在方法镜像和源码附件中。

目录 lifecycle validated 数仍为 0。自动新方法接入、四个保留方法、通用 Agent 对照、语义检查消融和正式冻结均未执行。本轮证明的是新增一个真实专用方法后，现有请求、执行、读取和对照流程可以继续使用。按原计划，接下来处理 scATAC 固定区域计数到表征的公共输入定义和开发验证，再完成正式实验的独立选择与冻结。
