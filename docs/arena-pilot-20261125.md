# 首轮开发先导：bulk RNA，2026-11-25

后续更新见 [Docker 实际执行和独立对照](arena-continuation-20261125.md)：现已完成 6 次分析和 6 次对照。本页保存此前状态。下文“OCI/SIF 来源不同”的诊断已被后续 OCI 描述图证据纠正：index 和 config 摘要属于同一归档；历史运行时失败本身未被改判。

本轮开始执行 [实验计划](arena-experimental-plan.md) 的开发阶段。**输入与工程检查已通过，科学容器分析受宿主 I/O 故障阻塞。没有正式保留集结果，没有新方法自动接入成功或算法性能结论。**

## 已完成

增加 `biopack arena freeze/run`：将现有固定适配器按方法×数据×运行时展开，固定请求、输入、源代码、接口与指标插件的校验值；保留全部计划运行、失败和覆盖分母。运行复用已有执行器，不按方法名分支；指标读取与执行分开。已存在的输出目录不可覆盖，文件改变后必须重新冻结。当前是本机开发先导格式，仅支持固定注册适配器；生成 bundle、外部资产方法、用户自定义接口和可移植清单导出仍需后续接入。

同一 arena 选择 PyDESeq2 0.5.2、edgeR 4.4.2，使用 `differential_expression/bulk_counts@1.0.0`。接口仍是 draft，不能因为此次检查通过就升级为 validated。

两份真实输入来自既有 pasilla 数据快照：仅 paired-end 文库，4 个实验培养样本、每条件 2 个；先按“至少两样本计数 ≥10”过滤，然后依源文件顺序取前 300、后 300 个基因。两个子集基因不重叠，样本相同。它们用于输入变化检查，**只有一个独立研究**，不能满足两个独立队列的算法评测要求。donor_id 此处表示独立培养重复，不表示人类供体。既有计数单位标注保留，完整来源/接口科学审查仍未结束。

该数据及样本建库类型依据 [固定版本样本表](https://raw.githubusercontent.com/bioc/pasilla/3c91e8df8add3549129e46b7a7a078fda4e2755a/inst/extdata/pasilla_sample_annotation.csv) 和 [pasilla 数据说明](https://bioconductor.org/packages/release/data/experiment/html/pasilla.html)，没有差异基因完整真值。因此指标插件只汇总检验覆盖、显著数和方向，不给准确率或方法排名。

| 检查 | 本轮结果 | 证据 |
|---|---|---|
| 合法真实输入 | 2/2 接受 | `bulk-rna-v2/input-checks.json` |
| 非整数 counts | 2/2 以 E_SCALE 拒绝 | 同上 |
| 重复生物重复身份 | 2/2 以 E_ID 拒绝 | 同上 |
| contrast 中不存在的条件 | 2/2 以 E_CONTRAST 拒绝 | 同上 |
| 全量软件回归 | 321 passed、1 existing skip，71.95 秒 | 本轮测试输出；3 个重复 ID 反例警告 |
| 目录完整性 | passed；81 profiles，0 validated | 目录定义和科学验证分别统计 |

8 个文件检查是首轮选择的开发反例，不等于计划中的 18 对正式挑战集。软件回归中的 mock 仅证明错误处理，不算容器分析。

## 容器尝试及缺口

第一份冻结清单展开 2 方法×2 输入×2 运行时，共 8 行。Docker 的 4 行在 daemon 可用性检查处 blocked；SIF 的 4 行执行请求在运行时发现阶段失败，没有开始科学分析。旧报告原样保留，其 `analysis_attempted` 表示调用执行器，**不代表方法已经启动**；新代码已改为分别记录 execution_requested 和 analysis_started。CLI 首次打印原始 WSL 诊断还遇到 GBK 编码错误，JSON 报告本身已保存；新增 `python -X utf8 -m biopack` 入口解决命令行编码使用方式。

复核同时发现最初 Docker ID 来自较新的工程基础镜像，与旧 SIF 的 OCI 来源不同。原报告标为 not_accepted。新准备脚本直接从 SIF 对应 Docker 归档配置计算 image ID，核对归档和 SIF 的转换回执；freeze 会拒绝不同 OCI 来源混作跨运行时比较。v2 清单已经完成校验，**尚未重新执行**，没有在未变化的故障宿主上重复刷实验。

新锁关联的 OCI 来源为 `sha256:eea44b50c93a43f97806aafd25ab3a963f72e216ce67afbfb80d3ba462f8faaa`，SIF 校验值为 `22b848cd32129b8f87fbde6b4ac5268e1d104a2ba5474e15f0a92e5ad85b9999`。这是已存在归档/SIF 的来源校验，不是新构建，不证明它们已经通过此次两方法分析。镜像中的版本和方法行为还须实际验证。

宿主诊断：项目指定 `BioPack-Runtime` 中 Docker daemon 不可连接；`systemctl`、`findmnt` 返回 I/O error。SingularityCE 4.6.0 的版本命令能返回，但直接 `singularity exec` 在读取 `/etc/singularity/singularity.conf` 时因 I/O error 失败。后者是启动探针，不能算分析。没有修改故障虚拟磁盘、挂载方式或旧镜像，也没有用本机 Python 科学运行代替容器证据。

## 文件和下一步

证据目录：[首轮先导](../artifacts/arena-pilot-20261125/)。主要文件：

- [完整阶段记录](../artifacts/arena-pilot-20261125/progress.json)。
- [宿主诊断](../artifacts/arena-pilot-20261125/host-diagnostics.json)、[SIF 启动诊断](../artifacts/arena-pilot-20261125/native-sif-launch-probe.json)。
- [第一次实际尝试报告](../artifacts/arena-pilot-20261125/bulk-rna/attempt-01/report.json)、[复核](../artifacts/arena-pilot-20261125/bulk-rna/attempt-01/review.json)。
- [v2 输入检查](../artifacts/arena-pilot-20261125/bulk-rna-v2/input-checks.json)、[数据来源](../artifacts/arena-pilot-20261125/bulk-rna-v2/data-receipt.json)、[冻结清单](../artifacts/arena-pilot-20261125/bulk-rna-v2/arena.lock.json)。

下一步先恢复或替换经过备份的**项目专用 Linux 运行环境**，重新诊断 Docker 与原生 SIF 启动。不能仅因为版本命令成功便认为环境已恢复。准备恢复工作时保留当前失败；不要触碰其他历史损坏发行版。

宿主恢复后先加载与 SIF 对应的归档，再执行已有 v2 锁。Windows 通过项目 WSL transport 加载：

```powershell
.\.venv\Scripts\python.exe -X utf8 -c "from biopack import process; process.run(['docker','load','--input',r'E:\paper2container\artifacts\core-sif-02\image.docker.tar'],check=True)"
.\.venv\Scripts\python.exe -X utf8 -m biopack arena run --lock artifacts/arena-pilot-20261125/bulk-rna-v2/arena.lock.json --output artifacts/arena-pilot-20261125/bulk-rna-v2/attempt-01
```

若代码、输入或接口已改变，不运行旧锁；使用新输出名重新 freeze，并记录新开发尝试。科学执行后仍需做两个方法各自的独立原实现对照。当前独立对照为 not_run，保留集和自动 Agent 对照未启动。本轮模型调用为 0，全部准备代码由开发者编写，不算全自动封装成果。
