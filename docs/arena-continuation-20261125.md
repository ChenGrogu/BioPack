# bulk RNA 先导续跑：实际容器分析与原方法对照

2026-11-25。**完成一个开发阶段里程碑：两种算法、三份真实输入，6 次 Docker 分析与 6 次独立原方法比较通过。原生 SingularityCE 仍受项目 WSL I/O 故障阻塞，完整双运行时验收尚未通过。** 正式保留集和自动 Agent 对照均未开始。

机器记录：[progress.json](../artifacts/arena-continuation-20261125/progress.json)；[结果表](../artifacts/arena-continuation-20261125/results.md)；[文件校验值](../artifacts/arena-continuation-20261125/SHA256SUMS.json)。此前失败保存在 [前一轮](arena-pilot-20261125.md)，没有覆盖旧镜像或交付归档。

## 本次实际执行

复用 PyDESeq2 0.5.2 与 edgeR 4.4.2 的既有固定适配器，共同接口为 `differential_expression/bulk_counts@1.0.0`。同一数据的请求、输入及参数字节一致，只切换外部方法选择；两种输出由同一个差异结果读取器解析。

先运行原先准备的两个 pasilla 基因子集，再增加第三个不重叠的 300 基因子集。新增数据没有修改方法适配器、调度器、指标读取器或已有请求。准备脚本和增量回执记录了来源、选择规则与代码校验值。

| 输入 | PyDESeq2 检验/显著数 | edgeR 检验/显著数 | Docker | 独立原方法对照 |
|---|---:|---:|---|---|
| 第 1 子集 | 300 / 49 | 300 / 64 | 两方法通过 | 两方法通过 |
| 第 2 子集 | 300 / 44 | 300 / 61 | 两方法通过 | 两方法通过 |
| 新增第 3 子集 | 300 / 34 | 300 / 47 | 两方法通过 | 两方法通过 |

显著阈值 q < 0.05，方向为 treated 相对 untreated。显著数量仅作结果读取展示，不用于评价算法优劣。三份输入共享同一研究的四个独立培养样本、每条件两个，**不是三个独立队列**。不能据此报告跨队列准确性或大规模性能。

独立脚本直接调用 PyDESeq2 和 edgeR，不导入待测适配器；在比较之前固定 rtol=1e-6、atol=1e-8，身份、顺序及检验状态严格比较。六次比较全部通过，所有被比较数值的最大绝对差为 3.552713678800501e-15。参考调用使用相同冻结软件镜像，证明适配结果与原方法一致，不是独立恢复另一套软件环境的实验。

## 环境、修复及保留失败

本轮只检查了已经运行的 Docker Desktop，未启动、修复或停止其他 WSL 发行版。Docker 29.6.2 可用；逐进程选择原生 Docker 客户端，没有修改用户默认运行时配置。容器执行断网、只读根目录、只读输入、UID 65532、1 CPU 和 4096 MB 内存限制。

加载经过校验的既有 Docker 归档，未重新构建科学镜像。新 Docker/containerd 返回 OCI index 摘要，旧先导逻辑只接受 image config 摘要，因此本轮第一次计划的四行在 E_IMAGE 处 blocked，未开始分析。新增 OCI 描述图校验后，只接受经内容哈希验证、且确实指向同一配置的 config/manifest/index 身份，不通过忽略来源检查解决问题。修复后重新冻结为 v2，原失败保留。

**更正上一轮的来源诊断：** 旧清单中的 `a9d11a98…` 和归档配置的 `eea44b50…` 实际分别是同一 OCI 内容图的 index 与 config 摘要，并非两个不同来源。新证据见 [来源复核](../artifacts/arena-continuation-20261125/source-identity-review.json)。旧执行失败仍成立；仅更正“来源不一致”的诊断，旧 JSON 和日志不重写。

原生 SingularityCE 的实际启动探针仍在读取 `/etc/singularity/singularity.conf` 时返回 I/O error。因此当前 SIF 分析为 blocked，不能用 Docker 成功补记 SIF 通过，也没有尝试修改损坏虚拟磁盘。

软件检查：新增及既有 arena 定向测试 11 passed，全量 322 passed / 1 原有 skip / 3 个重复 ID 反例警告，目录完整性通过。全部 81 个 profile 仍为 draft，完整 validated 数仍是 0。开发 wheel 已构建，并在 checkout 外独立安装、检查目录和 OCI 解析；首次新虚拟环境进程启动被拒绝，未改代码的重试通过。期间一处测试插入位置错误和一次诊断脚本错误导入也记录在阶段汇总，不计作科学分析失败。

本次没有调用封装模型。适配器是已有开发实现，参考脚本、增量准备与工程修复由开发者完成，**不能算未见方法全自动接入成功**。人工活动分钟、模型货币成本和峰值内存未采集，不填节省比例。

## 复跑方式

在项目目录使用独立的新输出名。下面只为本 PowerShell 会话选择已验证的原生 Docker，避免默认指向故障 WSL：

```powershell
$env:BIOPACK_WSL_DISTRO = ''
$env:BIOPACK_JOB_ROOT = 'D:\BioPack\arena-continuation-20261125\runtime-jobs'
.\.venv\Scripts\python.exe -X utf8 -m biopack arena run --lock artifacts/arena-continuation-20261125/arena-v2.lock.json --output artifacts/arena-continuation-20261125/user-rerun-01
.\.venv\Scripts\python.exe -X utf8 evaluation/arena_reference_runs.py --report artifacts/arena-continuation-20261125/user-rerun-01/report.json --protocol artifacts/arena-continuation-20261125/reference-protocol.json --output artifacts/arena-continuation-20261125/user-reference-01
```

源码、接口或输入改变后旧锁应拒绝运行，必须保留旧锁并新建开发尝试。不要修改冻结校验值绕过检查。尚未加载镜像时使用原始归档；实际运行选择经核验的 OCI index `sha256:a9d11a98db290bcba5cace16c65d65c7e9068006570092f880d5fd894e739394`。

代码：[OCI 来源校验与 arena](../biopack/arena.py)、[独立 Python 参考](../evaluation/arena_bulk_reference.py)、[独立 R 参考](../evaluation/arena_edger_reference.R)、[参考运行器](../evaluation/arena_reference_runs.py)、[新增输入](../evaluation/arena_bulk_increment.py)。

开发安装包：[本轮 wheel](../artifacts/arena-continuation-20261125/wheel/biopack_rna_atac-0.8.0-py3-none-any.whl)。它是 0.8 开发快照，旧版工程发布包未被替换；不要混用两个文件的校验值。

## 下一阶段

先补充独立来源的 bulk RNA 数据集和设计审查，避免把同一研究切片当泛化评测；随后开展 scRNA 参考注释的共同接口开发实验。ATAC 先明确计数单位与预处理边界。原生 SIF 需要可用的项目 Linux 环境后单独补验。等开发接口、预算和独立评价稳定，再冻结四个保留方法与正式对照。
