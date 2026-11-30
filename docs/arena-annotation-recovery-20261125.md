# E 盘环境恢复与 scRNA 注释实验结果

2026-11-25，本轮预定的两种基线方法、两份真实查询输入已完成 Docker 分析及独立原方法对照，同一 SIF 也通过 Apptainer 和 SingularityCE 检查。**当前使用 E 盘上的独立 WSL 运行环境；旧 Docker Desktop 数据盘没有被修复、格式化或覆盖。** 先前失败仍保留在原目录。

本轮文件：`E:\paper2container\artifacts\arena-annotation-recovery-20261125`。运行环境磁盘：`E:\paper2container\.runtime\annotation-20261125\wsl`。科学输入、临时目录、结果和本轮镜像归档均在 E 盘。

## 实际结果

| 检查 | 通过 / 计划 | 含义 |
|---|---:|---|
| Docker 29.1.3 分析 | 4 / 4 | 最近质心、1-最近邻，各运行 D30、D31 查询 |
| 独立原方法比较 | 4 / 4 | 直接调用 sklearn 1.6.1，未经过适配器；输出完全一致 |
| Apptainer 1.5.5 的 SIF 分析 | 4 / 4 | 同一请求与同一 SIF，结果与既有独立参考一致 |
| SingularityCE 4.6.0 的 SIF 分析 | 4 / 4 | 同上，运行时单独记录 |

SIF 在非 root、断网的 Docker Linux 辅助环境中实际执行，外层 Docker 施加 CPU、内存和网络限制。这不是裸机、直接原生 WSL SIF 或 HPC 通过记录。8 项 SIF 比较复用已经计算的独立参考，**不增加独立拟合次数**。两种方法 × 两份输入只有 4 个唯一组合，跨运行时重跑不能增加研究或数据集数量。

另列重启后的运行检查及科学复跑，见 `cold-analysis-checks/report.json`；它们用于确认最终服务配置，不加入主实验的 4 个唯一组合。全部状态和证据路径以 [acceptance.json](../artifacts/arena-annotation-recovery-20261125/acceptance.json) 为准。

### 与来源细胞注释的一致性

| 查询供体 | 方法 | 有来源标签的细胞数 | 一致率 | Balanced accuracy | Macro-F1 |
|---|---|---:|---:|---:|---:|
| D30 | 最近质心 | 112 | 95.54% | 97.25% | 0.9327 |
| D30 | 1-最近邻 | 112 | 91.07% | 81.35% | 0.8083 |
| D31 | 最近质心 | 110 | 96.36% | 97.64% | 0.9501 |
| D31 | 1-最近邻 | 110 | 93.64% | 85.14% | 0.8354 |

原始数值在 [metrics.tsv](../artifacts/arena-annotation-recovery-20261125/metrics.tsv)，逐类计数在各运行的 metrics 中。两种基线均为所有查询分配了标签。来源缺少注释的 18 个查询细胞不进入一致性分母，但保留在总细胞数和分配覆盖率中。

数据是 Muraro/GSE85241 的同一胰腺研究：D28/D29 各 120 个参考细胞，D30/D31 各 120 个查询细胞，2,000 个仅用参考细胞选择的基因。查询标签不进入方法输入。公布矩阵是经过泊松校正的转录本估计值，归一化和 log1p 的声明保留。完整预处理、来源错误及其修正见 [准备轮报告](arena-annotation-20261125.md)。

这里比较的是与来源作者注释的一致性，不是独立实验测得的细胞类型真值。样本按来源顺序抽取，可能有细胞类型和 plate 偏倚。这些小数据结果用于验证统一比较流程，不能据此声称最近质心普遍优于 1-最近邻，或推广到跨研究注释性能。

## 存储与启动问题如何处理

诊断看到旧 Docker Linux 数据盘的 `emergency_ro` 状态。Windows 事件还记录了 D 盘 USB 设备的卷卸载、设备不存在及延迟写入失败。它们与存储失联现象一致，但没有独立证明具体硬件或驱动根因。

停止 Docker Desktop 和当时已运行的故障 BioPack-Runtime 后，确认没有其他运行中的发行版，再关闭 WSL。没有启动无关或已损坏的发行版。曾尝试备份旧 VHD，但用户随后指定 E 盘；备份在完成前取消，约 3.8 GB 的部分副本保留并明确标记 incomplete。旧 VHD 原件保持停止、未作文件系统修复。不能称为完整备份或旧盘修复成功。

根据用户的 E 盘要求，创建独立 `BioPack-Annotation-20261125`，采用官方 Ubuntu Base 24.04.5 amd64，校验官方 SHA256 后导入。导入方式遵循 [Microsoft WSL 自定义发行版说明](https://learn.microsoft.com/en-us/windows/wsl/use-custom-distro)。将原 OCI 和 SIF 原样复制到 E 盘，校验值一致；所有请求和矩阵保持字节相同，另建路径迁移后的冻结清单。

启动检查中保留了两类额外故障：手工启动 dockerd 缺少正确的 userland-proxy 路径；Ubuntu systemd 单元默认连接的 containerd 存储位置与初次运行不同，导致镜像不可见。最终采用启用的 systemd 服务，并将 containerd 的 root 明确设为已有镜像所在的 `/var/lib/docker/containerd/daemon`，保留两处目录，没有移动或删除镜像内容。WSL 按发行版配置启动的依据见 [Microsoft wsl.conf 说明](https://learn.microsoft.com/en-us/windows/wsl/wsl-config#boot-settings)。

最终冷启动能恢复相同镜像 ID；实际容器检查确认非 root UID 65532、CPU 配额 1 核、内存 cgroup 上限 2 GiB、没有外部路由、E 盘输出可写。该检查不等同于科学分析，重启后的科学复跑另列。系统的 localhost 代理提示仍可出现在 WSL stderr；本轮断网分析没有依赖该代理。

BioPack 默认运行时配置已指向新发行版，原配置保存在 `runtime-config.before.json`。当前只加载本轮所需的分析镜像和两种 SIF 辅助镜像；历史 bundle 和归档保留，不宣称所有旧方法都已迁入或重新验证。旧 Docker Desktop 保持停止，后续本轮命令通过 `biopack.process` 使用新后端。

## 镜像、接口和原方法保持不变

接口：`cell_annotation/reference_transfer@1.0.0`，仍为 draft。适配器、输入输出验证器、独立参考脚本和评分规则没有因恢复过程而改变。

分析 OCI ID：`sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064`。

分析 SIF SHA256：`45a5d1427025c98ddeb15c588207c5b89b65b220c8db2682624618ac8da34f55`。

本轮分析镜像来自此前实际构建的归档，没有重新生成算法或构建一个“同名替代品”。OCI 的 config、manifest、index 关系也经内容校验。两种 SIF 辅助镜像在新后端重新构建，安装包摘要与官方发布资产一致。辅助镜像的前两次构建失败及安装兼容修复保存在 `helper-build*`：一次是 Dockerfile 误将裸 image ID 当仓库名解析，一次是错误假设基础镜像存在名为 biopack 的用户。它们不是科学算法修复，也不计自动接入成功。

`interchangeability-proof.json` 逐一核对主实验 12 次适配器运行的原始请求与输入 SHA256。方法和运行时选择发生在请求之外。查询标签作为独立评测资产读取，不挂载进方法容器。

## 如何使用与复跑

在项目根目录可单独调用一个方法，使用新目录保存结果：

```powershell
$env:BIOPACK_JOB_ROOT = 'E:\paper2container\artifacts\arena-annotation-recovery-20261125\runtime-jobs'
.\.venv\Scripts\python.exe -m biopack.cli run --tool sklearn-centroid --request artifacts/arena-annotation-recovery-20261125/inputs-02/method-inputs/D30/request.json --runtime docker --image sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064 --output artifacts/annotation-my-run
```

换为 `--tool sklearn-knn` 并选择新的外部输出目录即可使用另一方法，请求不改。完整主实验通过本轮 `Run-Experiment.ps1` 复跑；默认新增 `attempt-03`、`reference-03` 和 `sif-attempt-03`，现有目录会拒绝覆盖。源码或输入变化后，原 lock 会拒绝继续，应创建显式的新开发版本。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File E:\paper2container\artifacts\arena-annotation-recovery-20261125\Run-Experiment.ps1
```

分析镜像与结果在 `images/`、`attempt-02/`、`reference-02/`、`sif-attempt-02/`。本轮 wheel 是前轮已独立安装验证的同一份 0.8.0 开发快照，复制后摘要一致；不冒充新的 wheel 安装测试。新 SIF 比较器增加的 5 项针对性测试通过。此前全量 373 passed / 1 skipped 保留；本轮没有修改被冻结的控制端科学代码，未重复运行无关测试。

## 论文可使用和不能使用的证据

可以报告：同一标准请求在两个固定基线间替换；查询标签与分析容器隔离；来源身份和估计尺度检查；原方法一致性；复用既有 OCI/SIF；三种容器运行路径上的具体结果，以及全部开发失败和恢复步骤。

不能把本轮写成全自动新方法接入、完整论文复现、正式保留集结果或大规模生物学 benchmark。没有增加物种或独立研究数量。SingleR 2.8.0 仍为源码审查候选；scmap 1.28.0 的未分配标签语义仍需单独接口版本。本轮没有为它们登记已验证适配。完整目录仍为 82 个 draft profile、24 个有输入规则、0 个 lifecycle validated。
