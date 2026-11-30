# 应用论文知识库接入与实测结果（2026-11-24）

BioPack 0.5.0 已将 Excel 方法目录接入 PDF 来源解析：从正文保存方法名、页码和版本证据，关联官方文档与仓库，解析精确发布的 commit，再由 Agent 阅读该版本源码、生成适配器并构建独立环境。知识库最新版不会覆盖论文版本。464 个方法的 Excel 导入与 JSON 快照核对通过；这不表示 464 个方法都已封装。

网页仍通过 `Start-BioPack.cmd` 打开。在“镜像库”搜索 **Scanpy**，四个交付包归在同一个方法工作区，按用法和论文版本选择。用户可继续修改标题、分组、标签、备注与优先用法。PDF 任务的“来源与接口”显示匹配依据、文档、版本冲突和固定 commit。

## 两篇论文与实际范围

| 类型 | 原始论文 | 固定的软件 | 实际验证范围 |
|---|---|---|---|
| 生物信息分析为主，也含实验验证 | [肺腺癌公共数据整合分析，Frontiers in Immunology 2024](https://www.frontiersin.org/journals/immunology/articles/10.3389/fimmu.2024.1366096/full)，DOI 10.3389/fimmu.2024.1366096 | Scanpy 1.9.1，commit `2e98705347ea484c36caa9ba10de1987b09081bf` | counts QC、明确 target_sum 的归一化/log1p |
| 湿实验与计算分析结合 | [SMA 类器官反义寡核苷酸研究，Nature Communications](https://pmc.ncbi.nlm.nih.gov/articles/PMC12847787/)，DOI 10.1038/s41467-025-67725-1 | Scanpy 1.9.6，commit `1083b3612959674ef4d0a2474716d21849afe6fe`；NumPy 1.26.3、pandas 2.2.0 | 同样两个公共接口，历史依赖独立隔离 |

这次验证的是应用论文中的可封装计算步骤。没有复现整篇论文、原始研究队列或生物学结论。具体未接入步骤、模型/数据库缺口和歧义见 [逐项审查](application-paper-review.md)。第二篇主分析的 `target_sum=None` 与本轮明确要求 10000 的请求不同，不能称为该流程参数复现。

## 验收结果

每个包使用两份不同的真实 PBMC3k counts 子集，各 96 个细胞、768 个基因。请求和数据在论文版本之间保持字节相同；运行目录由外部参数指定。独立参考程序在生成适配器前冻结，直接调用原始 Scanpy，不调用待测适配器。

| 包 | Docker 两输入 | 独立原方法对照 | Apptainer 两输入 | SingularityCE 两输入 | 原生 SIF |
|---|---|---|---|---|---|
| Scanpy 1.9.1 QC | 2/2 通过 | 2/2 通过 | 1 通过、1 宿主失败 | 1 通过、1 宿主失败 | 已构建 |
| Scanpy 1.9.1 归一化 | 2/2 通过 | 2/2 通过 | 1 通过、1 宿主失败 | 1 通过、1 宿主失败 | 已构建 |
| Scanpy 1.9.6 QC | 2/2 通过 | 1 通过、1 宿主失败 | 2 宿主失败 | 2 宿主失败 | 已构建 |
| Scanpy 1.9.6 归一化 | 2/2 通过 | 未执行 | 未执行 | 未执行 | 已构建 |

总计 4 个 Docker 归档、4 个真实原生 SIF、8 次 Docker 分析通过。按“工具＋检查类别＋请求哈希”去重，独立原方法对照通过 5/8 个计划案例；Apptainer、SingularityCE 各通过 2/8 个计划案例。重复尝试全部保留，不用重试次数扩大成功数。SIF 验证使用非 root Linux helper，裸机/HPC 尚未执行。源码文件核对中 1.9.6 的两包通过；1.9.1 两包的额外源码核对因宿主只读失败，不作为通过统计。

控制端软件回归为 **235 passed、1 skipped**，跳过项是既有多模态科学验证缺口。PDF 证据页面已做桌面和 390px 浏览器检查。wheel 0.5.0 已构建、安装到独立目标目录并从项目外调用，但使用现有依赖，不能宣称全新操作系统安装验收。

试验过程中有控制器修复、显式重启、人工恢复构建/交付记录和库归类。没有人工改写生成的科学适配器。使用实际 Codex `gpt-6-astra`；模型次数、耗时、token 和未知货币成本见机器报告。这是开发集，不是冻结后的未知方法评测，不能由此报告全自动接入成功率。

## 文件与离线使用

本轮根目录：`D:/BioPack/paper-knowledge-20261124`。四个目录内均有 `bundle.json`、`delivery.json`、`run.py`、`README.md`、`image.docker.tar`、`image.sif`、`interface.json`、`assets/` 和 `validation-inputs/`。

| 用法 | 相对根目录的交付位置 | 实际镜像 ID |
|---|---|---|
| 1.9.1 QC | `analysis-trial-7-qc/methods/analysis_luad_rna_qc` | `sha256:2f4826f74f75cfb5653726875856a3cbe31048bcc22954915f852e6bb73c5579` |
| 1.9.1 归一化 | `analysis-trial-8-normalization/methods/analysis_luad_library_log1p` | `sha256:505153723492b663be4d32d8480c8deabb122e426471892d9d49af53697da0ab` |
| 1.9.6 QC | `wet_dry-trial-6-qc/methods/wet_dry_rna_counts_qc` | `sha256:c9501010252a39fd81f97741fabadf9d2332b66ed4e20e157da2fff756ba17dc` |
| 1.9.6 归一化 | `wet_dry-trial-8-normalization/methods/wet_dry_library_log1p` | `sha256:88d9b0a2d5515cdc430d9caddb099893f6edd3834911b0ffdf40fad139264372` |

将一个完整目录复制到 Linux CPU 机器。目标需 Python 3.11+ 与对应容器运行时，不需要安装 BioPack、访问模型服务或联网下载数据。运行目录必须为空。在 QC 包目录中：

```bash
python3 run.py --request validation-inputs/qc-a.json --output results/docker-a --runtime docker
python3 run.py --request validation-inputs/qc-b.json --output results/docker-b --runtime docker
python3 run.py --request validation-inputs/qc-a.json --output results/apptainer-a --runtime apptainer
python3 run.py --request validation-inputs/qc-a.json --output results/singularity-a --runtime singularity
```

归一化包把请求名换成 `normalize-a.json` 或 `normalize-b.json`。后三种运行时状态仍须按上表理解；命令提供补验入口，不意味着本机已经全部通过。集群需允许启动器要求的 namespace 与资源限制；不满足时会明确失败，不静默取消隔离。

QC 产物是逐细胞指标与保留掩码；归一化请求不会自动应用另一请求的掩码。需要过滤时，应显式生成过滤后的输入及来源记录。`validation-inputs/provenance.json` 保存公开数据来源和抽样规则。

## 当前宿主阻塞及恢复

Windows Docker/WSL 数据盘先因 E 盘空间耗尽进入只读；迁移并恢复后，在磁盘仍有余量时再次出现底层 I/O 错误与 ext4 `emergency_ro`。输入挂载出现 `No such device`。这些失败不属于算法数值不一致，原始失败日志保留。Docker Desktop 已停止，网页与资料仍可访问；新构建和容器运行须先恢复宿主。

当前终端不是 Windows 管理员，不能执行官方 WSL 的离线 VHD 挂载修复。没有格式化、重置或对挂载中的文件系统执行修复。原始磁盘 `E:/DockerDesktopStorage/disk/docker_data.vhdx` 保留；活动副本为 `D:/BioPack/docker-storage-20261124/docker_data.vhdx`。两者通过目录链接切换；原始副本没有被删除。备份检查是文件大小和 64 个块的抽样核对，并非全盘 SHA256。

管理员应先按 [Microsoft WSL 磁盘修复说明](https://learn.microsoft.com/en-us/windows/wsl/disk-space)核实磁盘健康、停止 Docker/WSL，备份后对**未挂载的副本**进行检查。必须独立确认设备身份，不沿用日志中的 `/dev/sde` 等临时设备号；不要使用 Docker Factory Reset。备份步骤依据 [Docker 官方说明](https://docs.docker.com/desktop/settings-and-maintenance/backup-and-restore/)。

宿主恢复并通过 D 盘只读输入/可写输出探测后，保留原有收据，在项目 PowerShell 执行：

```powershell
$trials = @('analysis-trial-7-qc','analysis-trial-8-normalization','wet_dry-trial-6-qc','wet_dry-trial-8-normalization')
foreach ($trial in $trials) {
  .\.venv\Scripts\python.exe -X utf8 evaluation/paper_knowledge_verify.py "D:/BioPack/paper-knowledge-20261124/$trial" --attempt verification-after-host-repair
  if ($LASTEXITCODE -ne 0) { break }
}
```

1.9.1 的额外源码核对可用 `evaluation/paper_knowledge_source_check.py <trial目录>`，它写入新的 `upstream-source-check-after-host-repair.json`。补验后重新执行 `evaluation/paper_knowledge_deliver.py` 与 `evaluation/paper_knowledge_report.py` 更新交付索引和汇总。若再次遇到宿主失败应停止；不要请求模型改算法、覆盖旧收据或临时放宽参考比较容差。

## 可审计记录

- `artifacts/paper-knowledge-acceptance.json`：全部论文、试验、模型调用、失败与分层结果。
- 本轮根目录 `trial-protocol.json`、`data/provenance.json`：冻结的比较规则与真实数据。
- 各 trial 的 `state.json`、`classification.json`、`selected-sources.json`、`verification*.json`：来源、生成、构建与每次验证。
- `host-repair.json`、`host-recurrence.log`：手动宿主维护及复发记录。
- `library-delivery.json`、`ui/library-acceptance.json`：镜像库登记和网页可访问性检查。

后续论文实验仍需要独立的应用论文保留集、专家核实的全方法标签、其他软件家族、资产缺失与冲突对照，以及无人工介入的成功率和失败阶段统计。本次两个 Scanpy 版本不构成两种不同算法。
