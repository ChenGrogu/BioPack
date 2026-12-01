# 完整数据实验材料索引

**2026-11-29 当前范围调整：** 按用户要求取消人工封装对照，不再安排操作者、计时或人工效率比较，也不作为论文验收条件。人工复现的操作负担仅作定性背景；独立原方法比较、开发介入记录和来源标签独立复核不受影响。详见 [范围调整](publication-scope-20261129.md)。下方旧日期记录保留当时状态，不构成新增人工实验待办。

2026-11-26系统盘空间中断后的续跑、串行顺序及证据边界见[正式比较续跑记录](formal-continuation-20261126.md)。原12条主比较已结束：4通过、5失败、3前提阻塞。完整BAM恢复、三项事后提示诊断和八个方法用法的独立Docker启动检查已完成，均不改写主比较。工程修复和使用说明见[0.8.1交付](release-0.8.1.md)。旧报告保留于对应编号目录。

本索引用来定位实际材料，不代替机器验收。原始数据、大镜像与大部分历史记录在 `D:/BioPack/formal-study-20261125/`，中断后的恢复记录在 `E:/paper2container/artifacts/formal-recovery-20261126/`。这些是同一次研究的多个阶段；目录数量、重试次数、运行时重复与种子重复不能相加为独立研究数。

## 2026-11-27 补验终态

新增证据统一在 [训练与补验汇总](../artifacts/training-recovery-20261127/acceptance-02.json)，中文解读见 [本轮报告](training-recovery-20261127.md)。两个 RNA arena 的 36 格结果包含 20 新运行和 16 复用；scPred 六组种子比较全部通过；pycisTopic 首份完整输入在单列的新预算内完成；MultiVI 两次完整观察一致但历史原方法比较仍失败。它们不改写原 12 条正式比较。

[种子汇总表](../artifacts/training-recovery-20261127/recovered-scpred-seed-summary-01/seed-metrics.tsv)、[种子图](../artifacts/training-recovery-20261127/scpred-seed-figure-01/scpred-seeds.pdf)、[MultiVI 诊断图](../artifacts/training-recovery-20261127/multivi-figure-02/multivi-observation.pdf)及[下一轮实施路径](next-experiments-20261127.md)均从实际记录整理。原尝试和故障不覆盖。

## 先看哪些文件

| 用途 | 入口 | 如何解读 |
|---|---|---|
| 中文实验进度 | [formal-study-progress.md](formal-study-progress.md) | 按时间保留已通过、失败和恢复情况 |
| D 盘容器挂载恢复 | [wsl-d-remount-01/report.json](../artifacts/formal-recovery-20261126/wsl-d-remount-01/report.json) | 宿主恢复记录；首个 limma Full 失败仍保留，不作科学通过证据 |
| limma 原镜像恢复验证 | [limma-host-replay-01/report.json](../artifacts/formal-recovery-20261126/limma-host-replay-01/report.json) | 四次均在R参数断言处失败，未进入拟合；固定原镜像，无新模型调用，不进入原正式自动成功统计 |
| 正式试验的分阶段失败 | [formal-failure-ledger-01/report.json](../artifacts/formal-recovery-20261126/formal-failure-ledger-01/report.json) | 在途快照；保留嵌套宿主错误与最终预算错误，事件数不是方法数 |
| 正式试验的 E 盘备份 | [formal-trial-evidence-backup-02/report.json](../artifacts/formal-recovery-20261126/formal-trial-evidence-backup-02/report.json) | 仅已结束试验的选定模型、生成和结果证据，不含完整原始数据与镜像 |
| MACS3 正式 Full 产物 | `D:/BioPack/formal-study-20261125/portable-generated-macs3-01/` | 接受的原镜像及标准bundle；两份完整数据、Docker/SIF及原方法比较通过，独立启动器另验 |
| 当前串行运行 | [serial-recovery-batch-03/report.json](../artifacts/formal-recovery-20261126/serial-recovery-batch-03/report.json) | 计数、K562及MultiVI各阶段的独立状态 |
| 四培养物bulk ATAC链 | [bulk-atac-full-chain-01/report.json](../artifacts/formal-recovery-20261126/bulk-atac-full-chain-01/report.json) | peak并集、完整计数、两个区域视图及差异分析；不作无混杂的细胞系效应主张 |
| 正式自动对照 | [heldout-batch-plan-04/batch.json](../artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json) | 四候选、十二计划条件、九次启动；4通过、5失败、3前提阻塞，不与补验合并 |
| 增加生成方法和数据 | [generated-arena-increment-03/report.json](../artifacts/formal-recovery-20261126/generated-arena-increment-03/report.json) | 三个预定Full增量均因前提失败而阻塞；未用其他条件产物替代 |
| 独立启动器 | [portable-launcher-checks-02/report.json](../artifacts/formal-recovery-20261126/portable-launcher-checks-02/report.json) | 5个方法通过Docker启动和原方法比较，SnapATAC2在启动前被空间保护阻止；03只续跑最后一个检查 |
| 独立来源复核 | [operator-handoff.md](operator-handoff.md) | 按真实复核状态报告；人工封装对照已取消，不再列为待办 |
| 分析结束后的自动汇总 | [machine-terminal-snapshot-02/report.json](../artifacts/formal-recovery-20261126/machine-terminal-snapshot-02/report.json) | 只读快照，可能早于事后诊断和最后启动器结束；终止状态包括失败和阻塞，不等于论文完成 |
| 方案与实际差别 | [formal-protocol-amendments.md](formal-protocol-amendments.md) | 暖环境、独立复核时序、统计边界和未满足条件 |
| 分层交付证据索引 | [delivery-evidence-index-01/report.json](../artifacts/formal-recovery-20261126/delivery-evidence-index-01/report.json) | 只读检查原12行及外部判定，事后诊断另列，历史启动器通过不算新运行；这是在途快照，不是最终验收 |

## 可以直接定位的证据

三个初始arena的相同请求审计在 [interchangeability-audit-01](../artifacts/formal-recovery-20261126/interchangeability-audit-01/report.json)，它核对已有执行的实际字节，不增加科学拟合。完整ATAC种子结果在 [atac-seed-sensitivity-01](../artifacts/formal-recovery-20261126/atac-seed-sensitivity-01/report.json)，数值位于描述性指标的精度下限附近，不代表生物学排名。两份完整BAM的共同区域计数与独立原方法比较在 [bulk-atac-count-analysis-03](../artifacts/formal-recovery-20261126/bulk-atac-count-analysis-03/report.json)。两份pycisTopic最终原方法超时保留在 [pycistopic-original-references-06](../artifacts/formal-recovery-20261126/pycistopic-original-references-06/report.json)，不会以小数据或更少迭代补写成通过。

六个初始方法的便携目录位于 `D:/BioPack/formal-study-20261125/portable-initial-methods-01/`。三个环境目录各有一份OCI归档、一份SIF、两个方法bundle、标准库启动器及说明。新交付路径的独立启动器状态读取上表报告；不能因归档齐全就声称该路径已运行。镜像在本机使用核验过的同卷硬链接，不是独立备份。自动生成的新方法包有各自的状态和验收，不能由这些开发方法替代。

种子参数作用路径的事后来源核查见 [atac-seed-source-audit-02](../artifacts/formal-recovery-20261126/atac-seed-source-audit-02/report.json)，三份查询注释字段检查见 [annotation-input-metadata-audit-01](../artifacts/formal-recovery-20261126/annotation-input-metadata-audit-01/report.json)。两项均不增加科学拟合或独立审阅数量。四份完整BAM的峰参考中，K562两份的最终原方法记录在 [macs3-k562-original-references-05](../artifacts/formal-recovery-20261126/macs3-k562-original-references-05/report.json)。

MultiVI第二份完整捕获的数值一致性失败保留在 [原始对照报告](../artifacts/formal-recovery-20261126/multiome-original-references-03/report.json)。[既有输出核查](../artifacts/formal-recovery-20261126/multivi-fidelity-investigation-01/report.json)确认身份、特征和输入对应，没有把失败改成通过；[训练前状态诊断02](../artifacts/formal-recovery-20261126/multivi-prefit-diagnostics-02/report.json)已完成8次捕获。输入、初始化参数及Torch/NumPy随机状态一致，Python随机状态不同，尚不能确定最终训练差异的原因。[首步诊断](../artifacts/formal-recovery-20261126/multivi-first-step-diagnostics-01/report.json)将在首次优化更新前捕获批次及训练划分后中止，不替代完整分析验收。

第二份K562计数的[不完整读段统计核查](../artifacts/formal-recovery-20261126/bulk-atac-incomplete-read-audit-01/report.json)保留原始输出、日志和输入副本校验记录。[完整输入保护恢复03](../artifacts/formal-recovery-20261126/bulk-atac-complete-recovery-03/report.json)已完成25个阶段：四份完整核染色体BAM的8次计数及两个区域视图的8次差异分析通过，对应原方法核对通过。共享离线包在`D:/BioPack/formal-study-20261125/portable-bulk-atac-complete-01/`，导出又对四份SIF差异输出直接核对原生参考表，未新增拟合。02在计数前因samtools编译元数据非UTF-8解码失败，记录保留。03只严格解析ASCII版本首行并保留原字节；原生featureCounts、共同请求及独立比较器不变，完整BAM标记统计只用于拒绝不完整处理，不修改区域计数。

人工公开执行层、病例和离线基础环境保留为历史准备材料。用户已取消人工封装实验，材料准备完成不计为人工结果，未启动病例不计入自动实验分母。当前不再发放或等待提交；详见 [范围调整](publication-scope-20261129.md)。

## 文章材料

[工作正文](manuscript-working-draft.md)是尚未完成实验的稿件；[详细方法](manuscript-full-data-methods.md)和[相关工作](manuscript-related-work.md)说明实现与评价边界。主框架图的当前可编辑版本为 [SVG](../artifacts/formal-recovery-20261126/manuscript-framework-03/figure1.svg) 和 [PDF](../artifacts/formal-recovery-20261126/manuscript-framework-03/figure1.pdf)。结果图的当前快照为 [publication-evidence-final-machine-03](../artifacts/formal-recovery-20261126/publication-evidence-final-machine-03/evidence.json)，已重绘全部终态并检查布局，独立人工复核仍待完成。

十二个主要方法族的版本/来源元信息在 [publication-method-inventory-02](../artifacts/formal-recovery-20261126/publication-method-inventory-02/report.json)，完整数据形状/身份字段清单在 [publication-data-manifest-01](../artifacts/formal-recovery-20261126/publication-data-manifest-01/manifest.json)。它们是元信息记录，不是新的方法验收。参考文献及原出版元数据在 [research/manuscript-references-20261126](../research/manuscript-references-20261126/README.md)。

`formal_heldout_summary.py`、`formal_publication_evidence.py` 与 `formal_method_inventory.py` 可以在后续状态变化后生成新的命名快照。已有快照和失败报告不覆盖；最终验收必须引用具体快照、输入和产物校验值，而非“最新”目录名。源代码、wheel、数据与镜像清单分别交付，控制端凭据、连接令牌和任务数据库不进入发布归档。

进行中的源码检查点位于 `D:/BioPack/formal-study-20261125/source-checkpoint-01/`，包含源码ZIP、既有独立安装通过的wheel及校验索引。4169份归档文件与工作区逐一核对；新增7项发布测试通过。该检查点生成于实验结束前，缺少后续结果，不能当作最终论文交付。排除路径和文件名的检查不等于全内容凭据审计；完整数据、镜像和实验产物另行保存。[发布打包检查](../artifacts/formal-recovery-20261126/release-packaging-revision-01/report.json)没有新增科学分析。

本轮机器终态索引：[delivery-evidence-index-02](../artifacts/formal-recovery-20261126/delivery-evidence-index-02/report.json)；事后诊断：[posthoc-terminal-summary-01](../artifacts/formal-recovery-20261126/posthoc-terminal-summary-01/report.json)；0.8.1真实运行检查：[controller-repair-runtime-02](../artifacts/formal-recovery-20261126/controller-repair-runtime-02/report.json)；当前已安装网页检查：[web-upgrade-081-01](../artifacts/formal-recovery-20261126/web-upgrade-081-01/report.json)。旧条目是历史快照。

2026-11-27 补充交付位于 `D:/BioPack/training-diagnostics-20261127-02/`，实际 ZIP 为 `training-diagnostics-supplement.zip`，71,058,527 字节，SHA256 `60135b2dba992f16d1c57859cd5757398ee18729ba47a8a730efd05e8ea7ee2a`。1,421 个内容文件及 15 个导出文档链接通过独立校验；[检查记录](../artifacts/training-recovery-20261127/delivery-verification-02.json)。首次归档失败保留于未编号 02 的原目录，没有覆盖。
