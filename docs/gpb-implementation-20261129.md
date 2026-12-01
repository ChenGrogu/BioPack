# GPB 工具论文：首轮实施与证据核查

2026-11-29。用户已同意按 [收敛后的文章目标](gpb-application-note-plan-20261129.md) 开始实施。本轮落实核心接口检查、已有方法包的证据核查、候选修复和环境复用检查；新方法自动接入评估尚未冻结或启动。原正式比较仍为 **4 通过、5 失败、3 前提阻塞**，不改写历史分母。

## 已完成的工作

| 工作 | 本轮实际结果 | 证据与限制 |
|---|---|---|
| 三个主展示接口审计 | 注释、bulk 差异表达、ATAC 二值表征的既有例证及定义逐项检查；新增 12 个诊断揭示 7 个错误接纳 | [审计](../artifacts/gpb-implementation-20261129/core-audit-02/report.json)。3 个完整真实输入作为合法对照，9 个单字段故障副本用于反例；不是 12 个生物学样本或独立研究 |
| 候选数据检查修复 | 明确写出的数据含义、矩阵轴、RNA 预测声明不再被忽略；注释样本 ID 必须为非空字符串 | 保留缺省旧元数据兼容性，不把缺少来源字段的文件视为已证实来自实测。未修改科学算法、原参考或容差 |
| 独立候选安装 | 0.8.4rc2 的 776 项回归通过、2 项跳过；独立 wheel 安装后 39 项既有文件检查和 12 项新诊断全部通过 | [安装报告](../artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/report.json)、[51 项检查](../artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/installed-check.json)。这些是软件与内容检查，不是 51 次科学分析 |
| 历史结果可追溯性 | 48 个已保留运行结果、173 份文件重新核对通过，生成按接口、方法、请求、运行时组织的表格 | [证据表 TSV](../artifacts/gpb-implementation-20261129/core-evidence-index-01/method-runtime-evidence.tsv)、[机器索引](../artifacts/gpb-implementation-20261129/core-evidence-index-01/report.json)。36 格来自两套三方法 arena，12 格为 ATAC 两方法；是选定方法包的结果索引，不是全部自动尝试的成功率分母 |
| 原生 SIF 临时目录 | 旧入口的内层 `/tmp` 仅 64 MiB；候选入口显式绑定受限的 Linux 临时空间。同一 SIF 的 96 MiB 写入和 Unix socket 检查由失败转为通过 | [旧入口](../artifacts/next-round-20261129/sif-workspace-probe-07/report.json)、[候选入口](../artifacts/next-round-20261129/sif-workspace-probe-08/report.json)。4 GiB 配额为该探测请求的设置；一般上限取请求内存与 8 GiB 的较小值，已使用页仍计入容器内存 |
| 版本匹配与复用 | 在实际 limma 3.62.2 镜像内重新读取版本；同版本命中，另一版本和缺少的软件均未复用 | [复用检查](../artifacts/gpb-implementation-20261129/reuse-gate-01/report.json)。未构建冲突环境，未测冷启动重建与复用的加速比 |

新增诊断属于开发者在看到早期结果后补充的错误检查集，必须与原冻结评测分开。候选版本通过这些检查不能回填原系统的正确拒绝率，也不能证明生物学来源真实。目录仍为 91 个 draft profile、0 个完整生命周期 validated；实际方法结果通过与规范生命周期分别记录。

## 真实容器补验

另立 `candidate-084rc2/full-sif-replay-01`，使用独立安装的候选控制端、既有固定 SnapATAC2 2.8.0 原生 SIF 和完整 `pbmc_granulocyte_sorted_10k` 输入。请求字节、原方法参数、输入文件、SIF、独立原方法结果和原 `1e-5` 比较容差在执行前固定。**14:33 CST 已通过实际分析、输出检查及独立原方法比较**，记录耗时约 200 秒；对象顺序完全一致，归一化 Gram 距离为 0（这是该比较公式的数值结果，不宣称浮点输出逐字节相同）。运行记录见 [计划](../artifacts/gpb-implementation-20261129/candidate-084rc2/full-sif-replay-01/plan.json) 与 [终态报告](../artifacts/gpb-implementation-20261129/candidate-084rc2/full-sif-replay-01/report.json)。

这项是候选控制端的真实完整输入复验，不是新方法自动接入、独立新数据集或新原方法拟合。实际运行环境为 Windows 专用 WSL 内、非 root Docker helper 中的原生 SingularityCE；不能写成直接 HPC 或 Apptainer 已通过。候选控制端没有替换运行中的网页版本，也没有重新生成该科学方法镜像。

## 旧 pycisTopic 开发尝试的终态

`D:/BioPack/pycistopic-development-20261129-02` 在 14:25 CST 结束，外部判定为 **failed**，原方法一致性 **not_run**。总记录耗时约 5,871 秒。运行期间 Windows 可以读 D 盘，但 WSL 与原容器的输出挂载返回 `ENODEV`；首份执行未获得可验证的完整结果，第二份容器启动失败，后续构建也失败。

尝试从原 `/tmp` 保存产物的观察器未取得预期文件，不能据此宣称原生拟合已经完成。第一个停止保护脚本因 Windows 虚拟环境启动器与真实 Python 子进程命令相同，主动拒绝停止；随后在确认科学容器已经退出、核实工作进程父子关系后，停止后续模型修复。相关人工运行干预和失败均保留：[文件保存记录](../artifacts/gpb-plan-review-20261129/workspace-preservation-01/report.json)、[保存失败回执](../artifacts/pycistopic-development-20261129/selection-02/runtime-jobs/c7a9bc8d31b04ce780ed86aad3ff4e01/work/mount-failure-preservation-20261129/receipt.json)、[停止记录](../artifacts/gpb-implementation-20261129/storage-stop-02/report.json)。没有关闭或重启整个 WSL，也没有修改方法代码使失败看起来通过。

本轮核实原尝试的 507 个冻结文件未改变；原正式批次文件的 SHA256 仍为 `b0013a5919f72100ccbd503a3326104f6ab74b1032b6b7cf8626088565bcff1e`。新的活跃容器输入、工作目录和输出使用 E 盘；D 盘暂仅通过 Windows 读取已有资料。恢复 D 的 WSL 挂载和长期稳定性尚未验收。

## 新方法筛选

已固定两份官方代码快照，保存文件校验值；尚未提供适配器、执行方法或冻结正式名单。详见 [来源记录](../artifacts/gpb-implementation-20261129/source-screen-01/report.json) 与 [资格复核](../artifacts/gpb-implementation-20261129/source-screen-01/eligibility-review-01.json)。

| 候选 | 固定版本 | 当前判断 |
|---|---|---|
| scClassify | 1.5.1；`74fe32784b401492da0fd203736f39bcd6f2a2c5` | 输入符合参考与查询 log 表达，但原方法可返回层级中间标签。现有参考注释接口要求参考标签或原生弃权，不能直接把中间标签改成叶节点或弃权。当前不进入可互换集合，需另核实可忠实表达的标准模式 |
| glmGamPoi | 1.18.0；`cadcedbc6fc82651f99448077858821b47295272` | `glm_gp` 与 `test_de` 是可核查入口；设计、contrast、log2 效应与校正结果初步匹配。原函数默认截断绝对 logFC 到 10，公共参数 `max_lfc` 必须明确设置并实测；原生可运行性和输入边界仍待核查 |

glmGamPoi 的版本选取用于匹配 R 4.4/Bioconductor 3.20 环境，不冒充论文指定版本或最新版。筛选日志保留被排除及未解决条件；正式入组后出现失败不能换方法。来源资格核实与给生成器预写适配器是不同工作。

## 后续实施顺序

1. **收尾三个核心接口定义。** 将已核查的输入组织、字段类型、稳定错误码、正反例和方法限制关联到可安装目录；检查真实文件，不只检查 JSON。保持 draft，直至满足原完整标准。候选修复按新版本与新开发尝试发布。
2. **冻结小规模自动接入评估。** 完成两个不同任务族的资格、版本、CPU/资产和两个真实输入的独立原方法检查，再冻结 Full 与同模型 Generic 的四次计划尝试。用户可见输入只含来源、目标用法和数据说明，不预填正确接口；评价端的接口与隐藏结果隔离。所有失败留在分母。
3. **补环境复用的实际交付证据。** 同版本复用后运行真实分析；另构建确有版本冲突的独立环境。若测节省时间，先固定缓存、网络、起始镜像和测量边界，不用已有结构统计替代速度测量。
4. **做离线交付与实际使用检查。** 核对网页到方法包下载、干净 Linux 启动和结果读取。真实人工封装、来源独立审阅继续等待实际操作者，保持 not_run；不填写估算人时或虚构使用者。
5. **据实写两图一表。** 版本与来源对应、数据检查、同请求复用为主线；arena 是应用示例。保留原正式结果不能支持成功率优势这一限制。MultiVI 未解决的一致性和 pycisTopic 开发失败放入完整失败记录，不继续为扩大展示规模安排长训练。

本轮未增加模型评测调用；旧 pycisTopic 尝试在其原预算内发生的模型调用仍归属旧尝试，停止时的进行中调用单独保留。没有测得的费用和人工工时保持未采集。

## 候选程序

源码目录：`.development/gpb-0.8.4rc2/`。独立安装包：[biopack_rna_atac-0.8.4rc2-py3-none-any.whl](../artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/dist/biopack_rna_atac-0.8.4rc2-py3-none-any.whl)。SHA256：`09fd75d729546bc551e9e3402879beb2dc9089d82fb8e63622f670b1f3ac41aa`。

这是一份分开验证的候选程序，不是全部方法通过的新正式发布。根目录现有 0.8.3 控制端、用户任务、镜像和历史交付包继续保留。
