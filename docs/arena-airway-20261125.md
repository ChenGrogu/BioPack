# 第二项真实数据实验：airway 配对 bulk RNA

日期：2026-11-25。阶段：开发先导。机器验收见 [acceptance.json](../artifacts/arena-airway-20261125/acceptance.json)，全部尝试保留，不属于冻结保留集或通用 Agent 对照实验。

## 本轮解决的问题

上一轮的三份输入都来自 pasilla。本轮自行收集另一个公开研究 airway / GSE52778，检查方法包能否保留真实研究设计，并在共同接口下切换 Python 与 R 方法。

airway 包含 4 条人气道平滑肌细胞系各自处理和未处理的 8 个样本。分析需要保留供体/细胞系差异，使用 `~donor_id + condition`。数据来自 [Himes 等，2014](https://journals.plos.org/plosone/article?id=10.1371/journal.pone.0099625)，配对建模依据见 [Bioconductor RNA-seq 工作流](https://bioconductor.org/help/course-materials/2015/BioC2015/bioc2015rnaseq.html)。这里测试 PyDESeq2 和 edgeR 对这份数据的执行，不声称复现 Himes 论文采用的全部分析方法或生物学结论。

原接口 `differential_expression/bulk_counts@1.0.0` 限定独立生物样本。本轮新增 `differential_expression/bulk_paired_counts@1.0.0`，明确完整配对、原始 RNA 片段计数、两条件和供体加性模型。旧接口与旧验证器保持不变；两个模式之间不承诺替换。新模式通过目录和插件注册，arena 调度器与结果读取器没有增加方法分支。

## 数据来源与准备

- 上游包：airway 1.26.0；固定提交 `c823b73eae3bd60497d5054924a417097406932a`。
- 原始对象：`data/airway.RData`，63,677 个基因 × 8 个样本；使用原始 assay，未使用 Salmon 估计计数或归一化矩阵。
- 原始说明明确 paired-end、GRCh37 / Ensembl 75，以及 `summarizeOverlaps(singleEnd=FALSE, fragments=TRUE)`；不根据文件后缀推断片段单位。
- 同时保存官方样本表、GEO 和 SRA 元数据；序列化对象与样本表的 cell、dex、Run、BioSample、SampleName 逐项一致，SRA 声明全部为人类 paired-end RNA 文库。
- 所有 8 个样本保留。按不使用条件标签的规则筛选“至少 3 个样本中片段数 ≥10”，依原始基因顺序分别选前 500 和后 500 个基因，形成两份不重叠的测试输入。
- 两份输入仍是一个研究的基因子集，不是两个独立队列。加上之前的 pasilla，共使用两个研究；它们的物种和重复设计不同，分别使用适当模式。
- 配对检查证明文件与提供的来源元数据一致，不能独立证明真实生物学身份。

下载 URL、时间、字节数与 SHA256：[下载记录](../artifacts/arena-airway-20261125/downloads.json)。抽样、样本身份和转换来源：[数据记录](../artifacts/arena-airway-20261125/inputs/data-receipt.json)。可随安装包使用的真实小数据：[请求](../examples/fixtures/paired-bulk/request.json)、[来源说明](../examples/fixtures/paired-bulk/source.json)。

## 执行与一致性

| 检查 | 本轮结果 |
|---|---|
| 合法输入 | 2/2 通过 |
| 针对性无效输入 | 16/16 按预期拒绝 |
| 交付版本 Docker 分析 | 4/4 通过 |
| 独立原方法直接调用 | 4/4 通过 |
| SIF 构建 | 通过 |
| SingularityCE helper 的 SIF 分析 | 1/4 通过；1 条在展开阶段失败，2 条宿主挂载失败 |
| Apptainer helper 的 SIF 分析 | 0/4 通过；4 条宿主挂载失败 |
| 直接 Linux/WSL 宿主 SingularityCE | blocked，既有项目 WSL I/O 故障；本轮未重试故障宿主 |
| 独立 wheel 安装 | 通过，checkout 外完成目录及配对真实输入检查 |

方法版本为 PyDESeq2 0.5.2 和 edgeR 4.4.2，后者运行于 R 4.5.0。每份输入仅更改外部工具选择；请求、原始输入字节和输出读取代码相同。输入、输出、协议版本、实际调用参数、R 辅助文件校验值及每次运行日志均保留。

独立 Python/R 参考脚本不导入适配器，直接调用同一镜像中的原始库。事先固定 `rtol=1e-6`、`atol=1e-8`，严格检查基因顺序、效应含义、空值及测试状态；交付版本最大绝对差为 `1.7763568394002505e-15`。这是同版本原实现一致性，不是独立环境重建。SIF 输出若复用这四份参考结果比较，不另计为新执行的原方法拟合。

Docker 交付版本每次分析墙钟时间约 3.7–6.9 秒，包含容器启动和结果收集，仅代表这两个小输入，不能外推完整转录组性能。1 CPU、4096 MB 内存限制、断网、只读根目录和输入、非 root 用户均由外层 Docker 施加。峰值内存未采集。

SIF 是实际构建的原生文件。SingularityCE 4.6.0 在非 root Docker helper 中成功运行第一个 PyDESeq2 输入，与预先计算的独立原方法结果一致。接着一条运行在展开 SIF 阶段失败，之后六条均未能通过宿主 bind mount 启动。只读复核发现 Docker Desktop 对 D 盘报 `no such device`，对 E 盘报 containerd `meta.db: read-only file system`。因此当前新增容器运行受阻；没有重启 Docker、修复虚拟磁盘或修改适配器绕过宿主错误。见 [宿主探针](../artifacts/arena-airway-20261125/host-mount-probe.json)。

这 7 条失败不是 7 次科学算法失败，保留各自退出码和阶段。Docker 的 4 次已完成分析及原方法对照不因后续宿主故障失效；SIF 也不因文件存在而补记其他组合通过。helper 测试不代表直接 Linux/WSL 或 HPC 执行。

两子集的显著基因数分别为 PyDESeq2 154/175、edgeR 183/206（各自在本子集内校正，阈值 0.05）。这不是准确率或优劣排名。小样本离散度估计警告保留在 PyDESeq2 日志中，没有删样本或调整容差来消除警告。

错误输入包括缺失配对、同一供体同一条件重复、来源身份冲突、误用独立样本接口、read/fragment 单位错误、非整数计数、未建模批次以及生物学配对不足。它们属于数据检查实验，未与真实科学分析成功数混计。

## 复用、人工工作与历史记录

两种方法共用一张派生镜像，父镜像为既有、已固定的科学环境，没有重新安装软件。首次构建约 5.31 秒，修正示例登记后的交付构建约 3.30 秒；这是热环境复用记录，没有冷启动对照，不能计算节省比例。

另从两个实际 OCI 归档逐项核对 rootfs 内容摘要：交付镜像复用了父环境的全部 16 层，只新增 1 层代码与规范资源。[环境复用证据](../artifacts/arena-airway-20261125/environment-reuse-proof.json)不依赖可变镜像标签来判断来源。

第一轮 4 次 Docker 分析和 4 次独立对照已通过。随后发现正例标记应为封装流程识别的 `passed`，而非 `accepted`，因此保留第一轮所有结果，新建 build-02、v2 锁和 attempt-02 重跑。科学公式、输入输出 schema 和容差未改变。两轮合计 8 次 Docker 分析和 8 次直接参考拟合，但独立的方法×输入组合仍只有 4 个。

全量软件测试 336 passed / 1 原有 skip；示例修正后的 15 个相关测试通过。目录为 40 个初始任务族、21 个扩展任务族、82 个 profile、24 个有输入规则的 profile；完整生命周期 validated 数仍为 0。

最终 wheel 在 checkout 外用独立 `--target` 目录安装全部依赖，再以 `python -I -S` 排除源码和用户 site-packages，目录及真实配对输入检查通过。此前 D 盘虚拟环境两次重新启动解释器被 Windows 拒绝访问，日志保留；未把它们记成方法执行失败。新旧 wheel 的执行代码、schema 和输入逐字节相同，仅来源许可证文字与 wheel RECORD 改动。

开发者选择数据、定义新模式并编写固定适配器和独立参考脚本；模型调用数为 0，不能把此轮算作未见方法全自动封装成功。人工分钟、货币成本未采集。数据读取探索中曾因临时目录不可写失败，显式设置容器 TMPDIR 后成功，不涉及算法修正。候选 Bottomly/GSE60450 的现有计数是 reads，未将其改标为 fragments 来套用接口。

## 文件与复跑

交付 OCI ID：`sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064`。

- Docker 归档：`D:\BioPack\arena-airway-20261125\images\image.docker.tar`。
- 原生 SIF：`D:\BioPack\arena-airway-20261125\images\image.sif`。
- [镜像校验与构建记录](../artifacts/arena-airway-20261125/image-artifacts.json)。归档与 SIF 置于 D 盘，避免占用较紧张的项目盘。
- [本次开发 wheel](../artifacts/arena-airway-20261125/wheel-metadata-corrected/biopack_rna_atac-0.8.0-py3-none-any.whl)，是 0.8 开发快照，未覆盖原工程发布包。最终检查见 `wheel-metadata-check.json`；先前 wheel 及其通过的安装记录保留。
- [逐文件 SHA256](../artifacts/arena-airway-20261125/SHA256SUMS.json)、[Docker 尝试](../artifacts/arena-airway-20261125/attempt-02/report.json)、[原方法对照](../artifacts/arena-airway-20261125/reference-02/report.json)、[SIF 运行记录](../artifacts/arena-airway-20261125/sif-attempt-01/report.json)。

描述信息勘误：airway 的固定 `DESCRIPTION` 声明 `License: LGPL`，未指定版本。最初示例来源说明多写了版本限定，现已在源码和新 wheel 中更正。已冻结镜像保持原摘要，附 [非执行元数据勘误](../artifacts/arena-airway-20261125/nonexecuting-metadata-errata.json)；数值输入、科学程序与已记录结果未改动。

Windows 下只为当前终端选择已运行的 Docker Desktop；不修改用户全局运行时配置。每次指定新输出目录：

**当前宿主已变成只读状态，以下容器复跑命令须在 Docker 恢复健康后执行。** 科学软件和输入不需要因此改写。

```powershell
$env:BIOPACK_WSL_DISTRO = ''
$env:BIOPACK_JOB_ROOT = 'D:\BioPack\arena-airway-20261125\runtime-jobs'
$image = 'sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'
.\.venv\Scripts\biopack.exe run --tool pydeseq2-rna-paired --request examples/fixtures/paired-bulk/request.json --runtime docker --image $image --output artifacts/airway-user-pydeseq2-01
.\.venv\Scripts\biopack.exe run --tool edger-rna-paired --request examples/fixtures/paired-bulk/request.json --runtime docker --image $image --output artifacts/airway-user-edger-01
```

在已安装 SingularityCE 的健康 Linux 主机上，安装 wheel 后可补验直接宿主执行。下面是补验命令，不能当作已通过：

```bash
biopack run --tool pydeseq2-rna-paired --request /data/request.json \
  --runtime singularity --image /images/image.sif --output /results/airway-pydeseq2-01
biopack run --tool edger-rna-paired --request /data/request.json \
  --runtime singularity --image /images/image.sif --output /results/airway-edger-01
```

批量复跑使用 `biopack arena run --lock artifacts/arena-airway-20261125/arena-v2.lock.json --output <新的目录>`。源码或规范变动后旧锁应拒绝执行，需要新建开发锁，不能改写旧校验值。

下一阶段转向 scRNA 参考注释：先准备按供体或研究分离的参考/查询数据及标签来源，再核实两种方法是否真的满足同一输入前提。正式保留方法仍不在此开发阶段消耗。
