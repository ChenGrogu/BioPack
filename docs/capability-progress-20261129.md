# 六类组学的实验与交付进度

用户已取消本轮单细胞基础模型，恢复原14方法范围。scGPT、Geneformer、scFoundation的开发记录保留，后续不再启动这些实验。范围调整发生在开发过程中；旧17方法清单、已有失败、取消记录和冻结文件保持原样。当前清单见 [cohort-six-groups-v3.json](../artifacts/gpb-capability-execution-20261129/cohort-six-groups-v3.json)。

截至 [progress-07](../artifacts/gpb-capability-execution-20261129/progress-07/progress.json)，已核对11/14项已有完整用法。该数混合历史验收和新开发恢复，**不是自动封装成功率**。每个方法的构建、运行时和独立原方法比较分开保存。

| 场景 | 方法 | 当前依据 |
|---|---|---|
| scRNA/snRNA | Scanpy、SingleR | 两者已有完整真实输入、Docker/SingularityCE及独立原方法比较 |
| scATAC | Signac、SnapATAC2 | 两者已有完整输入的低维表征记录；不外推为全部ATAC功能 |
| RNA+ATAC | Seurat WNN、MultiVI | WNN尚待接入；MultiVI两份Docker分析已完成，历史第二输入比较失败保留，后续原调用重复通过；OCI归档及SIF执行仍待补齐 |
| 空间RNA | Tangram、Squidpy | 两者已有完整验证；Squidpy两份完整切片的Docker/SingularityCE与四项原方法比较通过，旧失败保留 |
| bulk RNA | PyDESeq2、edgeR、limma–voom | 三者已有完整公开设计与运行记录 |
| bulk ATAC | MACS3、featureCounts、deepTools | 前两者已有记录；deepTools覆盖信号处理待接入 |

## 本轮新增的实质结果

Squidpy 1.6.5完成空间邻域构建及给定群体标签的邻域富集，两份完整Visium切片分别有2,688和2,800个位置。开发attempt03共用时1,778.016秒，含两次自动修复：最初实际分析缺少pkg_resources，第一次修复构建失败，第二次修复成功。最终两次Docker分析用时约11.27、10.16秒，两次SingularityCE helper分析用时约21.39、20.30秒，四项独立原方法比较通过。此处总时间不包含更早的依赖资格准备；125个依赖版本候选由开发者预先解析，不能称为首次全自动成功。元数据API兼容补丁、原始算法未修改的记录和失败均保存于 `D:/BioPack/gpb-capability-study-20261129/squidpy-attempt-03/`。

Squidpy便携包位于 `D:/BioPack/gpb-capability-study-20261129/portable-squidpy-01/`，含Docker归档、原生SIF、完整示例、接口、软件清单和WORKFLOW.md。独立启动器的额外分析、Apptainer和直接HPC仍为not_run。两套便携包的[内容校验](../artifacts/gpb-capability-execution-20261129/delivery-check-01/report.json)通过：Scanpy 403个文件、Squidpy 42个文件；这项校验不增加科学分析次数。

Scanpy 1.11.2完整用法包含counts质量指标、归一化、log1p、高变基因、scale/PCA、邻域、Leiden、UMAP和群体marker。两份完整公开捕获分别为10,970和11,898个细胞，两种运行时的四份结果均通过独立原方法比较。保留了此前依赖冲突、安装位置错误和比较程序错误；原方法公式、输入和比较容差未修改。

新的便携包在 `D:/BioPack/gpb-capability-study-20261129/portable-scanpy-01/`，包含Docker归档、原生SIF、版本清单、两份完整示例输入、离线启动器和校验索引。组装过程未增加分析或构建次数，原bundle未覆盖。随后独立Linux启动器完成一份完整输入的实际Docker分析，用时83.171秒。最初宿主后检查漏加载自定义接口而失败；新只读检查加载包内原样接口后，通过内容验证和原方法比较，未重跑科学分析。失败及恢复记录见 `scanpy-portable-launcher-01` 和 `scanpy-portable-check-recovery-01`，便携包保留二者。

隔离工程候选0.8.4rc9补上了离线启动器的GPU标志传递，改善小仓库的源码导航，并明确发现阶段应保留真实依赖范围，不能把模型猜测的精确版本当成不可改的来源约束。855项全量检查通过、2项跳过；新增小仓库导航后60项受影响检查通过。独立wheel安装和目录检查通过。当前93个profile中完整validated为0，不能将定义数量写成方法支持数。生产网页仍为0.8.3。

## 接下来的收尾顺序

MultiVI的既有记录已完成一次只读关联：[分层证据](../artifacts/gpb-capability-execution-20261129/multivi-evidence-reconciliation-01/report.json)。两份保留Docker输出的文件校验通过，旧第二输入比较仍为failed；后续独立重复与该适配输出的比较为passed。该整理没有新增拟合或镜像，也没有替换旧判定。后续汇总应分别显示这些状态，不再将其各层全部写成not_run。

1. 两套离线包已整理并核对校验值；Scanpy便携启动器的实际分析与独立比较已完成，检查脚本的接口加载修复另记。Squidpy便携启动器的额外实跑待补。
2. 补WNN与deepTools的完整常用用法，按已关联记录补齐MultiVI归档/SIF运行与预先固定的比较，保留历史差异未解释的边界。
3. 完成近期SMA类器官论文和2020年COVID-19进入因子论文的选定计算路线。完整公开数据与版本来源已准备；目前不声称两篇论文流程通过。
4. 冻结用于论文的方法表、尝试表和运行表，核对源码/wheel/启动器/镜像/数据校验索引，再生成图2和图3、补充表及GPB短篇稿件。图1保持已确认方案。

不再增加基础模型、人工封装对照、算法准确率排名或新的组学方向。无法取得的条件和实际失败在分母与表格中保留；用户明确取消的基础模型作为范围外开发历史保存。
