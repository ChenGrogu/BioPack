# GPB 下一轮：来源匹配与两任务自动接入

日期：2026-11-29。沿用 [已接受的精简计划](gpb-application-note-plan-20261129.md)，不修改原正式比较的 4 通过 / 5 失败 / 3 前提阻塞。本轮是另行冻结的后续评估；资格准备的人工工作与自动接入结果分别报告。

本轮已结束。[分层验收索引](../artifacts/gpb-prospective-20261129/terminal-summary-01/acceptance.json) 和 [全部六次尝试表](../artifacts/gpb-prospective-20261129/terminal-summary-01/attempts.tsv) 分开保留原始比较和开发重放。下文先介绍事前准备与冻结规则，再给实际终态、交付和诊断；不是把后续发现改写成事前条件。

## 已完成的资格准备

| 方法及实际来源 | 对应任务 | 完整标准真实输入 | 原调用结果 |
|---|---|---|---|
| glmGamPoi 1.18.0，commit `cadcedbc6fc82651f99448077858821b47295272` | bulk RNA 差异表达 | Bottomly 21 样本 × 9,542 基因；mammary luminal 6 样本 × 14,631 基因 | 两份均通过；上一轮结果复用 |
| PySingleCellNet，实装分发版本 0.1.4，commit `665586624d5ec5b3a9d20d72dde052c976f8694d` | scRNA 参考注释 | 7,266 个 Baron 参考细胞；Muraro 为 2,461 个查询细胞、16,595 个共同基因；Segerstolpe 为 2,209 个查询细胞、18,924 个共同基因 | 本轮两份均通过；约 66.969 秒和 64.594 秒，含容器启动与检查 |

PySingleCellNet 原生调用只在参考数据选择 HVG 及训练，查询标签不提供给训练。输入文件的全部细胞和基因进入原始流程；HVG2000 是事前声明的算法预处理，不是截短评测数据。保留原生随机森林概率与随机背景类；没有以另一算法或模拟数据代替。断网、非 root、只读根目录、4 CPU/12 GiB、单算法线程，沿用每份请求的 3,600 秒上限。资格检查不等于标准适配器通过，也不表示生物学分类准确率已验证。

scmap 已有项目适配器，不能重复计作新方法；scClassify 的层级输出与现有注释接口不符。R SingleCellNet 快照的 DESCRIPTION 标为 `License: PRIVATE`，且原训练会再次归一化，本轮不打包该快照。官方 Python 实现有 MIT 许可和明确的已归一化输入路线。不同实现的版本不能混写。[PySingleCellNet 固定源码](https://github.com/CahanLab/PySingleCellNet/tree/665586624d5ec5b3a9d20d72dde052c976f8694d)、[glmGamPoi 固定源码](https://github.com/const-ae/glmGamPoi/tree/cadcedbc6fc82651f99448077858821b47295272)。

PySingleCellNet 的两个上游标签 v0.1.4/v0.1.5 指向同一祖先提交，`only-version` 版本策略不区分后续 commit。实际 VCS 安装生成 0.1.4；因此检查软件版本之外，还冻结 Git commit、安装来源元数据和入口文件 SHA256。源码是固定的开发修订，不是声明复现 v0.1.4 发布时的内容。版本策略参考 [setuptools-scm 官方说明](https://setuptools-scm.readthedocs.io/v9.1.0/extending/)。

第一次环境构建缺少 Git，失败保留；第二次安装 Git 后实际构建成功。克隆期间准备过官方归档替代方案，但没有运行归档安装或应用其版本覆盖。尝试停止停滞克隆时，原构建已经完成，没有匹配进程被终止，也没有重启 WSL/Docker。实际安装版本以 VCS 构建报告为准。

证据：[原生环境](../artifacts/gpb-prospective-20261129/pyscn-native-environment-02/report.json)、[原生运行及规模](../artifacts/gpb-prospective-20261129/pyscn-native-qualification-01/report.json)、[未采用的归档方案及澄清](../artifacts/gpb-prospective-20261129/pyscn-archive-metadata-01/resolution.json)。

## 已冻结的四次比较

两任务各运行 Full 与同模型 Generic 一次，顺序在启动前随机固定为：PySingleCellNet Generic、PySingleCellNet Full、glmGamPoi Generic、glmGamPoi Full。使用 gpt-6-astra；每次最多 12 次模型调用、3 次修复、600,000 输入 token、50,000 输出 token、7,200 秒，单次构建最多 1,800 秒。token 是实测停止阈值，提供商单次调用可能超出，超出保留并判预算不合格。金额没有可靠测量则为空。

关键改动是匹配阶段**不预填期望接口 ID**。两组均收到全部目录、相同公开来源、目标用法、科学参数政策、实测环境清单。Generic 直接选择接口；Full 使用项目的来源检索、映射与语义检查。Full 按第一个用户优先用法选择能力，不能事后从其他用法中挑出正确答案。选择后才与独立冻结的预期接口比较。六项针对性测试核查隐藏答案不进入请求、优先用法不被替换、歧义与危险能力 ID 被拒绝。

本轮继续使用独立的 0.8.4rc3 控制端副本：1,233 个已测试源码文件保持字节一致，另加实验执行入口；网页仍为 0.8.3。科学数据检查、原调用结果和比较容差均冻结。未向生成模型提供参考脚本、参考结果或隐藏查询标签。

比较的范围是**共享已测原生环境下的来源匹配与适配、构建和离线交付**。开发者事前核查过来源并编写了原调用脚本，公开参数政策也明确提供；不能称为未见于开发者的来源、零配置整篇论文复现，或从空环境开始自动恢复依赖的优越性实验。原生环境准备成本单列，不能计为人工专家对照耗时。

每条成功尝试必须完成两份字节相同请求的 Docker 分析、原生 SIF 构建及 SingularityCE helper 分析、共同输出检查和独立原方法比较。helper 不是直接 HPC 环境。四条尝试和所有修复保留；失败后不替换方法，不在本冻结轮中修改控制端或判据。

运行前冻结文件：[lock.json](../artifacts/gpb-prospective-20261129/selection-01/lock.json)，SHA256 `ab92bf25b6b7aeca6d52fdf418e0330f808a325c97fe653547a043681ae68f6a`。实际状态：[batch.json](../artifacts/gpb-prospective-20261129/batch-01/batch.json)。本说明中的资格通过不能代替该文件中的自动接入终态。

**启动后发现的比较限制：** PySingleCellNet Generic 已选中正确接口，但声明复用现有环境、未列出 pip pins，被显式原生解释器绑定检查拒绝。Full 的匹配提示包含这一执行要求，Generic 的没有；而这里原生解释器与继承的协议 Python 相同，额外绑定本来并非必需。这是执行协议提示不对称，不能把由此产生的交付差异作为 Full 优势证据。四条原尝试保持原规则收尾；修正只能另行冻结为有来源暴露的开发重放，保留旧失败，不增加未见方法成功数。见 [独立提示核查](../artifacts/gpb-prospective-20261129/comparison-limitation-01.json)。

第二处限制出现在 glmGamPoi：公开环境清单只列 R 与 R 包，而 Full 规划器另含协议 Python 的默认版本知识。Generic 首次安装选择了与基础环境冲突的 Python 版本，经实际 pip check 反馈后在允许预算内修复。因此，不能将修复次数或用时差异单独归因于检索、接口映射或数据检查。下一版比较应先实测完整环境，包括协议 Python 及约束，等量提供给两组；原轮规则不再改变。见 [桥接环境信息核查](../artifacts/gpb-prospective-20261129/comparison-limitation-02.json)。上文“相同公开材料”不表示这两项隐藏的执行要求已经对称。

Generic 的 glmGamPoi 交付完成了两份输入的 Docker 与 SingularityCE helper 执行，但 Bottomly 的独立原方法比较失败。在原 `rtol=1e-6, atol=1e-8` 下，9,542 个基因的效应值均通过，2 个 F 统计量、2 个 p 值及 3 个 BH 校正 p 值不通过；另一个输入的全部比较通过。不同字段的最大绝对差不能直接等同于超容差项的最大差。没有因此放宽容差、修改原参考或将交付登记为成功。见 [外部判定](../artifacts/gpb-prospective-20261129/batch-01/glmgampoi__generic_agent.external-judge.json) 与 [逐字段诊断](../artifacts/gpb-prospective-20261129/glmgampoi-difference-audit-01.json)。

构建和分析使用 E 盘；结束外部判定后，完整镜像文件可以按事前记录的策略复制到 D 盘，逐文件核对校验值再移除 E 盘的相同副本。日志、原请求、判定和运行结果保留，并另存迁移索引；不依赖曾出现故障的 WSL D 盘挂载。

## 后续工作

### 原始四次尝试终态

| 方法 | 组别 | 接口选择 | OCI/SIF 构建 | 两输入 × 两运行时原方法比较 | 整体终态 | 总用时（秒） |
|---|---|---|---|---|---|---:|
| PySingleCellNet | Generic | 正确，未预填目标 ID | 未执行 | 4 个未执行 | 失败：原生环境声明 | 87.328 |
| PySingleCellNet | Full | 正确，未预填目标 ID | 均通过 | 4 个通过 | 通过 | 810.734 |
| glmGamPoi | Generic | 正确，未预填目标 ID | 均通过，含一次构建修复 | 2 个通过、2 个失败 | 失败：数值一致性 | 746.656 |
| glmGamPoi | Full | 正确，未预填目标 ID | 均通过 | 2 个通过、2 个失败 | 失败：数值一致性 | 677.156 |

四条均在冻结预算内。共计划 16 个运行时比较单元：8 通过、4 失败、4 未执行；这是 2 个方法、各 2 份输入和 2 个运行时，不是 16 个独立生物学样本。阶段成功与整体通过分别统计。Full 的第二次来源匹配调用及 Generic 的构建修复都保留在模型调用记录中，不只统计最后一次成功。

两组 glmGamPoi 在 Bottomly 上出现相同数量的超容差项。检查发现，原生资格参考明确使用 2 个 OMP/OpenBLAS 线程，生成实现按请求使用 4 个线程。该条件不一致尚待实际诊断，不能先归咎于原算法被改变，也不能因此将原失败改为通过。见 [线程条件核查](../artifacts/gpb-prospective-20261129/comparison-limitation-03.json)。

已另行冻结两次 PySingleCellNet 开发重放，等量补充解释器说明并去掉冗余绑定；重复暴露状态保留，不改上述四条分母。之后整理被完整接受的方法包并实际运行独立启动器，再诊断 glmGamPoi 的环境、表示、contrast 和线程条件。环境版本冲突隔离、独立 Linux/网页移交继续列为后续工作；人工封装对照和独立来源复核仍等待真实操作者。

### 开发重放与实际交付

单独冻结的两次注释开发重放已经结束：Generic 通过两份完整输入的 Docker、SingularityCE helper 和四个独立原方法比较，用时 654.047 秒，无手工适配器修改。Full 则将算法单线程误写为 `request.execution.cpus=1`，把这个多余限制写进规划结果，后续三次自动修复仍予以保留。四次镜像构建成功，八次真实输入执行在分析前被误拒绝，整体失败。共同请求的 4 CPU 是资源上限，原科学政策要求算法/BLAS 单线程，两者可以同时满足。这一错误不属于输入数据不合法。源代码、输入、原参考和冻结计划没有在运行中被手改。见 [开发重放终态](../artifacts/gpb-prospective-20261129/inherited-replay-batch-01/batch.json)。

交付采用原始 Full 中已经完整通过的 PySingleCellNet 镜像。第一次交付时旧镜像 ID 不在 Docker 存储中，按失败记录；从 D 盘的校验归档重新载入后，镜像 ID 完全一致。第二次交付成功执行独立 Linux 启动器，并以原 arena 的请求 `ad0e1e5378664ac2479b5df23afe363c5924abcfe7d6fc8b256ddfb8426efb37` 完成 2,461 个查询细胞的分析和独立比较。该请求与 scmap、SingleR、scPred 的历史请求字节一致；与本轮原生资格请求只在相对路径布局上不同，输入校验值、科学参数和 execution 字段一致。历史三方法六个运行时结果的校验值也已复核。这里只新增一个请求的 arena 接入实跑，不宣称新方法已补齐三数据集矩阵。

登记成功后，最终文件枚举曾出现一次路径查找失败；原记录保留。目录恢复可读后，仅重做文件核验和索引，25 个交付文件校验通过，未重做科学拟合，保留此前 31 个方法包版本。该单次路径错误的根因尚未确认，不声称已经修复整个 D 盘/WSL 存储问题。见 [镜像恢复](../artifacts/gpb-prospective-20261129/archive-restore-01/report.json)、[独立启动与登记](../artifacts/gpb-prospective-20261129/portable-delivery-02/report.json)、[交付最终核验](../artifacts/gpb-prospective-20261129/portable-finalization-01/report.json)。

离线包位置：`D:/BioPack/gpb-prospective-delivery-20261129-02/pyscn/`。包含原生 Docker 归档和 SIF、`run.py`、固定版本与实测软件清单、接口说明、适配器代码、上游许可和文档、两份完整标准化真实输入及校验索引。只需目标 Linux 的 Python 标准库和所选容器运行时；分析不调用大模型。示例：

```bash
python3 run.py --request examples/muraro_all_donors/request.json --runtime docker --output results/docker
python3 run.py --request examples/segerstolpe_all_donors/request.json --runtime singularity --output results/sif
```

Docker 原生启动已实跑；SIF 实跑证据为 SingularityCE helper，直接 HPC 和 Apptainer 执行仍未验收。方法库条目为 `pyscn_reference_annotation`，不将失败的 glmGamPoi 或开发重放 Full 登记为通过。

### glmGamPoi 数值差异的有界诊断

单独冻结了两个诊断轮，使用完整 Bottomly 输入、原生环境和 Generic 构建环境，保持算法、种子、基因顺序和比较容差不变。第一轮 8 次调用中 6 次完成，另 2 次因未转义的 `conditionDBA/2J` 系数名在 contrast 解析时失败；这是诊断脚本的 API 调用问题，失败日志保留。第二轮另外冻结 4 次调用，正确引用系数名并单独改变 R 标量类型，均实际完成。共 12 次诊断调用、10 份完整结果，仅涉及同一份数据，不增加独立方法或研究数量。

| 原生调用条件 | 与原冻结参考比较 | 与两组生成输出比较 | 两环境结果 |
|---|---|---|---|
| 稠密整数、数值 contrast、2 线程 | 通过 | 原差异仍在 | 一致 |
| 稠密整数、数值 contrast、4 线程 | 通过 | 原差异仍在 | 一致 |
| 稀疏 double、数值 contrast、2 线程 | 原差异仍在 | 通过 | 一致 |
| 稠密 double、数值 contrast、2 线程 | 原差异仍在 | 通过 | 一致 |
| 稠密整数、正确引用的名称 contrast、2 线程 | 通过 | 原差异仍在 | 一致 |

因此，这一固定数据上的差异可由 R 整数与 double 表示重现；线程数量和两个已测环境未重现差异。Full 的二进制转换创建 double 矩阵，Generic 的稀疏转换也使用 double，而原生资格脚本从整数 TSV 读入 R integer。转换未改变本例的计数值，但原实现的数值路径存在可测差异。它不能被描述为生成器改写了科学算法，也不能据此声称所有物理表示都可达到该严格容差。该结论限于本数据、版本、参数和检查，不推广为所有 glmGamPoi 数据或 R 方法的行为。

没有替换冻结参考、改变容差或把诊断输出充作新的正式验收。glmGamPoi 原始两条尝试仍失败、尚无被登记为通过的方法包。下一次开发应先明确并记录从输入到原方法的数值类型，在新的尝试中验证与原调用一致，同时保留整数计数和浮点表示计数的区别。证据：[第一轮](../artifacts/gpb-prospective-20261129/glmgampoi-numeric-diagnostic-01/report.json)、[类型与 contrast 补验](../artifacts/gpb-prospective-20261129/glmgampoi-numeric-diagnostic-02/report.json)。

### 接下来按 GPB 小工具目标收尾

1. 修正规划阶段对资源上限与算法线程数的表达，先检查计划与共同接口是否冲突，避免把生成器自行增加的限制冻结后反复误拒绝合法请求。
2. 将协议 Python、原方法环境、源 commit、资产和数值执行条件组成同一份实测公开上下文。Full 与通用对照收到相同的运行前提，再记录各自的选择与修复。已有两个比较限制不消失。
3. 在独立开发尝试中处理 glmGamPoi 的数值表示，继续使用完整真实输入和独立原方法检查；原失败不改写，人工修改与自动生成分列。
4. 完成版本兼容复用/冲突隔离的直接证据、独立 Linux 与网页移交。真实人工封装对照和独立来源复核等待操作者，不填写估计工时或虚构问卷结果。

本轮补充的是方法包可用性与失败定位证据，不支持 Full 成功率优于通用 Agent。两个公开来源、共享原生环境和有来源暴露的开发重放不足以支撑普遍自动化优势。三个主接口仍需按既定完整标准收尾，91 个 profile 的完整生命周期 validated 数仍为 0。生产控制端保持 0.8.3，本轮隔离使用 0.8.4rc3；沿用已测 wheel，不宣称新的控制端发布或全部论文实验完成。
