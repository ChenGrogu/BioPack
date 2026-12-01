# BioPack：单细胞、bulk 与空间 RNA/ATAC 方法封装 Agent

**2026-11-30 当前能力检查点：** MultiVI两份完整输入SIF补验与便携包已完成；近期论文选定bulk路线通过双输入及独立启动检查。当前完整方法能力为12/14，WNN来源读取修复、deepTools完整BAM与历史论文双输入续验中。旧失败全部保留；12/14不是自动封装成功率，生产网页仍0.8.3。[实际证据与剩余工作](docs/capability-completion-20261130.md)。

**2026-11-30 工程候选与双输入续验：** 0.8.4rc13已通过933项回归、目录和独立安装检查；候选源码1,271个文件逐项校验通过，源码/wheel/安装说明位于 `D:/BioPack/gpb-capability-study-20261130/candidate-source-01/`。生产网页仍0.8.3。旧论文Docker完整流程已通过独立原方法比较，SIF空间失败和近期论文的输入复用/数值边界失败均保留，新尝试正在补验；MultiVI、WNN、deepTools尚待当前终态。不能把候选包当成全部实验已完成。[本轮状态与限制](docs/capability-completion-20261130.md)。

**2026-11-30 剩余能力续验：** Squidpy独立离线启动器在完整Visium输入上通过；候选0.8.4rc10通过895项回归、目录及独立wheel安装检查。MultiVI SIF补验运行中，WNN/deepTools已冻结排队，两篇论文的指定版本环境和真实输入继续补齐。当前已有能力仍为11/14，不是自动成功率；网页0.8.3不变。[本轮证据和收尾路径](docs/capability-completion-20261130.md)。

**当前论文执行计划（2026-11-29）：** 按用户最新要求暂不开展单细胞基础模型，恢复 [六组14方法与两篇论文案例](docs/gpb-capability-study-20261129.md)。Scanpy完整流程已通过两份完整公开输入的Docker/SingularityCE运行和原方法比较；当前已有能力核对为11/14，不能当作全自动成功率。[范围与进度](docs/capability-progress-20261129.md)。主体实验完成后整理代码、记录、图表和稿件。

**2026-11-29 当前范围调整：** 按用户要求取消人工封装对照，不再安排操作者、计时或人工效率比较，也不作为论文验收条件。人工复现的操作负担仅作定性背景；独立原方法比较、开发介入记录和来源标签独立复核不受影响。详见 [范围调整](docs/publication-scope-20261129.md)。下方旧日期记录保留当时状态，不构成新增人工实验待办。

**2026-11-29，开发恢复与人工操作包：** glmGamPoi 整数传递修复通过两份完整真实输入 × Docker/SingularityCE helper 的四项原方法比较，开发者介入已记录；原正式自动结果不变。隔离候选 0.8.4rc4 通过 788 项回归及 69 项独立安装检查。先前人工材料仅作历史归档，该实验已取消。[本轮交付](docs/gpb-next-stage-20261129.md)。网页仍为 0.8.3。

**2026-11-29，来源匹配与离线交付续轮已结束：** 四次原始自动尝试为 1 通过 / 3 失败，单列两次开发重放为 1 通过 / 1 失败。PySingleCellNet 离线包已登记，含 Docker/SIF、真实输入和独立启动验证；glmGamPoi 的数值差异已定位到本例 R integer/double 表示，原失败保留。本轮不支持成功率优势，网页仍为 0.8.3。[本轮结果、包位置与后续实施](docs/gpb-prospective-20261129.md)。

**2026-11-29，GPB 第二轮交付：** 隔离候选 0.8.4rc3 补齐三个核心接口的安装后内容检查，784 项回归通过（2 项跳过），独立 wheel 的 69 项文件检查通过，源码 ZIP 与校验值已生成。glmGamPoi 1.18.0 原生环境已构建，并在两份完整标准真实输入上完成断网 CPU 分析；这属于自动接入前的资格准备，尚未生成其标准方法包或 SIF。网页控制端仍为 0.8.3。[交付文件、实际结果与下一步](docs/gpb-core-completion-20261129.md)。

**2026-11-29，GPB 精简方案首轮实施：** 0.8.4rc2 候选程序通过 776 项回归（2 项跳过）、51 项独立安装文件检查及一份完整 ATAC 数据的原生 SIF 分析/原方法比较；48 个既有运行结果的文件校验通过。旧 pycisTopic 开发尝试因输出挂载故障以 failed 收尾，停止后续修复的人工干预已记录。现有网页控制端仍为 0.8.3，未自动替换；目录 validated 数与原正式 4/5/3 不变。[实施结果、候选程序与下一步](docs/gpb-implementation-20261129.md)。

**2026-11-29 12:47 CST，工程 0.8.3：** 原方法版本清单误抄现在可在构建前被拒绝；770 项回归通过、2 项跳过，独立 wheel 安装通过。本日第 01 次开发尝试的三次构建通过，但六次执行均在拟合前失败，全部保留。第 02 次完整数据开发尝试已启动，尚未得出科学验收结论；原正式 4/5/3 不变。[修复、证据与后续路径](docs/native-inventory-fix-20261129.md)。

**2026-11-29 工程修复 0.8.2：** 已修复公开执行上下文传递和独立原方法 Python 的依赖归属。758 项回归通过、2 项跳过；另 2 项历史源码检查通过，独立 wheel 安装及真实 Docker/SIF 解释器探测通过。这些是工程证据，新的完整数据自动封装尚待实际终态；旧失败和原正式 4/5/3 不变。[修复与边界](docs/native-environment-fix-20261129.md)。

**2026-11-28 23:45 CST 终态：** 本轮两次完整原方法补验及 39 项独立 wheel 例证检查已完成；两次 pycisTopic 自动开发尝试均失败，未产生成功方法镜像或科学分析。下一轮先修复生成阶段的执行上下文及原方法依赖所属环境，再重新冻结容器验收。原正式 4/5/3 不变。详见[本轮结果与后续路径](docs/next-experiments-20261128.md)。下方时间条目为历史状态。

2026-11-28 23:38 CST 更新：pycisTopic 首次自动开发尝试因输入 token 超预算在构建前失败，记录完整保留。新的独立尝试采用已指定接口的上下文配置，并修正实验工作目录传递；科学条件、预算及验收器不变。740 项软件检查通过、2 项跳过，新尝试尚无交付结论。详见[尝试与失败记录](docs/pycistopic-development-20261128.md)。以下带日期的文字保留其对应检查点。

**2026-11-28 完整输入续验：** MultiVI 未加训练观察器的原调用与保留适配输出通过原容差比较，但与历史原结果仍不一致；pycisTopic 第二份完整输入已完成 150 次采样及输出审计。三个接口的 39 项可携带例证检查通过。随后已启动单独的 pycisTopic 自动封装开发尝试，尚待构建、完整分析与独立比较终态。原正式 4/5/3 结果不变。[本轮证据](docs/native-followup-20261128.md) · [自动封装尝试](docs/pycistopic-development-20261128.md)。



**2026-11-27 完整数据开发补验：** 恢复后的 scPred 与 limma–voom 已加入两个 arena；36 个运行时单元通过接口和独立原方法比较，其中 20 个本轮新执行、16 个复用已有结果。原正式比较仍为 4 通过、5 失败、3 阻塞，开发恢复不改写其成功数。scPred 六组种子比较通过；pycisTopic 首份完整输入在新预算内完成 150 次采样。MultiVI 完整观察对一致，但历史比较仍失败。人工对照、独立审阅和外部 HPC 检查尚未完成。见 [arena 实测结果](docs/recovered-arena-20261127.md)、[训练诊断](docs/training-recovery-20261127.md) 与 [后续实施路径](docs/next-experiments-20261127.md)。



本轮诊断与评估源码补充包已写入 `D:/BioPack/training-diagnostics-20261127-02/`，1,421 个归档内容文件的 SHA256 和 15 个文档链接均核对通过。见[最终分层记录](artifacts/training-recovery-20261127/acceptance-02.json)、[交付索引](artifacts/training-recovery-20261127/delivery.json)与[独立归档检查](artifacts/training-recovery-20261127/delivery-verification-02.json)。该包是 0.8.1 的评估源码和证据增量，不是新安装包或新方法镜像。



**2026-11-26 工程 0.8.1 与完整数据实验：** 冻结自动比较已结束：12 条计划中 4 通过、5 失败、3 前提阻塞；四份完整 bulk ATAC BAM 恢复链及独立启动检查已完成。九项已验用法共用四套环境并登记版本清单。MultiVI 的第二输入一致性仍失败，人工对照和独立复核待真实操作者完成。见[当前交付、命令和限制](docs/release-0.8.1.md)，不能将历史开发验收相加作为论文成功率。



[完整实验材料索引](docs/formal-study-map.md) · [进行中的论文正文](docs/manuscript-working-draft.md) · [独立来源复核](docs/operator-handoff.md)。下方有日期的条目保留当时状态，当前运行状态以索引中的机器报告为准。



**2026-11-25 scATAC 实验完成：** Signac 1.14.0 LSI 与 SnapATAC2 2.8.0 spectral 通过两份真实输入的 4 次 Docker 分析、4 个独立原方法比较、8 次 SIF helper 分析和 2 次独立启动器分析。两方法共用一份 Docker 归档和一份原生 SIF；输入输出规范新增插入位点计数模式，旧模式不变。保留构建及参考失败，不计全自动保留集成功。[实验、命令及限制](docs/arena-atac-20261125.md) · [分层验收](artifacts/arena-atac-20261125/acceptance.json)。



**2026-11-25 专用注释方法增量：** SingleR 2.8.0 已完成两份真实输入的 Docker 分析、独立原方法对照、两种 SIF helper 各两次分析及一次独立 Linux 启动器检查。已登记方法与实际软件版本；原请求、公共检查和结果读取器不改。开发者编写适配器，不计全自动保留集成功。见 [本轮报告](docs/arena-singler-20261125.md)。



**E 盘恢复与实验完成（2026-11-25）：** 独立 WSL 环境已建在内部 SSD，BioPack 默认后端已切换。scRNA 注释主实验通过 4 次 Docker 分析、4 次独立原方法对照、Apptainer/SingularityCE 各 4 次 SIF 分析；SIF 为非 root Docker Linux helper 执行。旧故障盘和失败记录保留，不宣称旧 Docker Desktop 已修复。[结果与运行方法](docs/arena-annotation-recovery-20261125.md) · [分层验收](artifacts/arena-annotation-recovery-20261125/acceptance.json)。



**scRNA arena 恢复前准备记录（2026-11-25）：** Muraro 胰腺数据按供体分离为 240 个参考细胞和 240 个查询细胞，评测标签隔离；2 个合法与 22 个无效输入检查、373 项软件测试及独立 wheel 检查通过。当时 Docker 挂载故障使 4 项计划分析全部 blocked，原记录仍保存在 D 盘；恢复结果见上方新记录。[准备轮记录](docs/arena-annotation-20261125.md) · [当时的验收](artifacts/arena-annotation-20261125/acceptance.json)。



**0.8 工程交付：** [安装与使用](docs/engineering-release.md) · [文章框架](docs/manuscript-outline.md) · [中英文摘要草稿](docs/manuscript-abstract.md)。提供兼容用法共享镜像、Windows WSL 后端、独立安装和诊断命令。实际验收以 `artifacts/engineering-release-acceptance.json` 为准。



**论文设计更新（2026-11-24）：** [科研使用与 method arena 实验安排](docs/arena-experimental-plan.md)。计划让同一方法包用于单次分析和方法评测；arena 完整流程与正式对照尚待实现/执行，本项不增加现有验收通过数量。



**开发先导续跑（2026-11-25）：** 两种 bulk RNA 算法在三份真实输入上的 6 次 Docker 分析、6 次独立原方法对照通过；新增输入未改适配器或公共读取器。三份输入来自同一研究。原生 SIF 仍被项目 WSL I/O 故障阻塞，正式保留集未开始。[当前证据与命令](docs/arena-continuation-20261125.md)；[此前失败记录](docs/arena-pilot-20261125.md)。



**airway历史检查点（2026-11-25）：** 自行收集 airway 的 4 对、8 个真实 bulk RNA 样本，新增配对分析模式。交付版本的 4 次 Docker 分析、4 次独立原方法对照、2 个合法和 16 个无效输入检查通过；共用 OCI 和原生 SIF 已导出。SIF helper 通过 1/8，随后 Docker Desktop 出现挂载故障及元数据文件系统只读，其余测试未完成；当时停止在该后端启动容器，后续专用WSL恢复见上方记录。该检查点目录为 82 个 draft profile，validated 数仍为 0。[本轮结果与交付文件](docs/arena-airway-20261125.md) · [机器验收](artifacts/arena-airway-20261125/acceptance.json)。



用户提交 PDF、GitHub 仓库或本地代码与目标能力，Agent 固定来源、寻找入口、匹配共同接口、生成适配器、构建并断网测试，交付 Docker 归档和原生 SIF。运行镜像不需要模型或网络。**网页、独立安装、共享 Docker/SIF 镜像及原方法比较已有实测证据；宿主故障、修复与重试记录保留。完整科学验收和论文评测仍未完成。** 分层状态见 [acceptance.json](acceptance.json)。



## 当前可运行内容



- 架构采用 **版本感知检索＋来源关系记录＋输入输出检查**。0.7.1 补充只读关系查询、关系记录校验值与网页关联查看；可追溯来源、能力、输入输出规范、环境及实际验收，不把关联当作科学验证。提供[论文框架图（英文 SVG）](figures/framework/biopack_framework_en.svg)、[中文版](figures/framework/biopack_framework_zh.svg)、[中英文图注](figures/framework/caption.md)及[架构定义](docs/framework.yaml)。



- 新增 **版本证据检索与标准接口适配（0.7）**：新任务生成带原文证据的输入/参数/输出映射和转换计划，先检查真实输入，再生成或复用；修复时复核冻结计划与输入。网页“来源与接口”支持按来源和固定版本查询证据，CLI 提供 `evidence` 与 `plan-check`。[说明与边界](docs/contract-planning.md)。映射通过不代表科学一致性通过；后续 0.8 容器测试及宿主故障见最新交付记录。



- 新增 **已有镜像与环境复用**：按实际软件版本建索引，查询兼容候选；同功能可引用原镜像并重测新输入，新功能可从兼容环境派生。网页提供版本查询和“优先复用/重新构建”选项。当前历史索引为 9 个镜像、13 条功能记录；历史复用验收限制保留；0.8 新增的共用镜像测试另列。共享父环境与多功能单镜像合并的区别见 [复用说明](docs/environment-reuse.md)。



- 新增 **PDF 方法知识库与论文版本核对**：接入已有 Excel/JSON 方法资料，自动关联官方文档、仓库及精确历史发布；论文版本、知识库最新版与容器实际安装版本分别记录。旧版 Python 方法可隔离依赖。两篇应用论文已生成 4 个 Docker/SIF 交付包，8 次 Docker 小数据分析通过；其余 SIF/参考检查受宿主数据盘故障阻塞。见 [功能说明](docs/paper-knowledge.md) 与 [实际结果、命令和缺口](docs/application-paper-results.md)。



- 新增“**方法顾问**”：利用已整理的464个方法资料，围绕自己的数据进行多轮咨询；比较输入前提、平台/GPU、版本和参考资产，给出论文/文档依据及不适用原因。支持已配置模型与本地目录模式，建议可预填封装任务；文献推荐与已验证镜像分开记录。[使用说明](docs/method-advisor.md)。



- 镜像库现在按**方法**展示，同一方法的**主流完整用法**在内部用标签切换；模式、预处理、评估和绘图放进用法说明，不逐函数拆标签。可保存优先用法、分组、标签和备注，下载面向分析流程的使用指南。新增“我的数据”：检查 h5ad/CSV/TSV、显式转换、匹配已安装方法、校验请求并运行；已在浏览器完成 CSV → h5ad → Tangram Docker 实测。[使用说明与验证边界](docs/method-workspace.md)。



- Tangram PDF 网页实测已完成：仅上传 PDF，gpt-6-astra 自动定位代码并生成空间映射适配器。修复通用 CPU 依赖策略后，Docker/SIF 构建、两个合成输入、两次独立原方法比较及三种运行时均通过；保留取消任务和人工介入。镜像、运行命令与真实数据缺口见 [测试记录](docs/tangram-web-test.md)。



- 默认接口配置已扩展到用户确认的六类场景。原有 63 个 profile 保留，增加 2 个有声明式内容规则的空间接口和 16 个有具体定义的调研 profile；共 81 条目录定义，不能计作 81 个已验证方法。网页支持默认匹配、自定义 YAML/JSON 或自然语言接口要求；LLM 可提出新接口并编译校验后继续适配。详见 [默认配置与调研](docs/interface-defaults.md)。



- 初始目录覆盖五类 RNA/ATAC 场景、40 个任务族、58 个 profile；P0/P1 各 20 类，全部仍为 draft。16 个初始 profile 有内容验证器；另有 RNA 基因 ID 映射及本轮 RNA 工作流的 5 个扩展 profile，共 63 个 profile、21 个内容验证器；扩展不计入初始 40 类。

- 多来源解析、GitHub commit/归档固定、PDF 分页取证、结构化能力匹配、默认独立环境、模型生成适配器、有限修复、预算和日志、Docker/原生 SIF 交付。

- 通用 `biopack` 与镜像内 `biotool describe/validate/run`；同一 contract 使用相同请求。显式 DAG 连接会再次检查实际数据内容和语义。

- scikit-learn 1.6.1 的 Ward 聚类与 PCA **没有预写适配器**：模型实际生成并完成构建、5 个输入测试和 5 次独立原方法比较。聚类含真实 PBMC 子集，PCA 的 ATAC 测试为合成数据。它们属于开发集，不能算论文 holdout。

- 两个生成方法均有实际 Docker、Apptainer 1.5.5、SingularityCE 4.6.0 执行记录。SIF 运行在非特权 Docker Linux helper 中，未声称已在裸机/HPC 通过。

- 原有 Scanpy、scikit-learn、PyDESeq2、edgeR 适配与验证记录保留。自有计数/TF-IDF/QC/聚合/映射算法均标明项目参考实现。

- 0.3 网页新增实际源封装案例：PDF + GitHub → MiniBatchKMeans 适配器 → 两个不同 h5ad 测试 → Docker 归档与原生 SIF；后续两种 SIF 运行时均通过 helper 执行。该案例未做独立原方法一致性评测，具体界面/插件证据见 [acceptance-ui.json](acceptance-ui.json)。

- 0.3.1 修复 PDF 中明确代码链接的自动追踪、R 包入口材料读取、步骤依赖与来源关系混淆，以及阻塞后的输入保留重试。IReNA 实例的诊断与真实剩余缺口见 [修复记录](docs/irena-blocker-repair.md)。随后按用户选择完成 scRNA-only 五步核心流程的真实小数据验证，Docker 与 SIF 均已构建；入口和限制见 [IReNA 使用说明](docs/irena-scrna.md)。



## 在当前工作区启动



**推荐入口：双击 [Start-BioPack.cmd](Start-BioPack.cmd) 打开中文网页工作台。** 上传 PDF、填写 GitHub 和目标后提交，后台记录分类、构建、测试和交付；已有镜像可直接运行。IReNA 请进入“镜像库”，点击“运行完整小数据流程”；当前示例是 PBMC / chr20，界面明确显示验证范围。



- 大模型 API：网页左侧“大模型 API”，填写服务商、Base URL、Model Name 和 Key；保存后用于新任务，支持连接测试。保留 Codex 模式。详见 [模型配置](docs/model-api.md)。

- 方法咨询：左侧“方法顾问”，说清楚“有什么数据、想分析什么、运行条件”；也可从“我的数据”带着已上传文件进入。直接入口：`http://127.0.0.1:8765/#view=advisor`。

- 输入输出接口：提交表单展开“接口设置”，可以下载默认配置，导入自己的 YAML/JSON，或描述希望的字段与输出文件；任务保存独立配置快照。

- 网页：`.\.venv\Scripts\biopack.exe web --open`。

- VS Code：安装 [biopack-console-0.3.0.vsix](artifacts/biopack-console-0.3.0.vsix)，使用 BioPack 侧栏。

- Codex：运行 [Install-BioPack-Codex.cmd](Install-BioPack-Codex.cmd) 登记本地 MCP；也提供 [本地插件包](integrations/codex/plugin.json)。

- 三个入口共用后台；安装条件与使用范围见 [操作指南](docs/console.md)。界面验证与科学验收分别记录。



```powershell

.\.venv\Scripts\biopack.exe catalog check

.\.venv\Scripts\biopack.exe package --sources examples/automatic-sources.yaml --config agent.config.example.yaml --output artifacts/my-new-job

```



默认使用本机已登录的 Codex CLI；也支持配置 HTTPS 模型服务与环境变量凭据。新环境可安装 `pip install -e '.[analysis,agent,web,mcp,test]'`。可安装 wheel 位于 `artifacts/dist/`，已包含目录、schema 与公共验证组件；不再依赖开发机绝对路径。



已完成的交付包位于：



- [IReNA scRNA-only Docker / SIF 交付](docs/irena-scrna.md)

- [自动聚类方法](artifacts/agent-run-03/methods/agglomerative_embedding_clustering/README.md)

- [自动 PCA 方法](artifacts/agent-run-03/methods/pca_atac_tfidf_embedding/README.md)

- [完整生成、失败与修复记录](artifacts/agent-run-03/state.json)



例如，在本机调用已生成镜像：



```powershell

.\.venv\Scripts\biopack.exe run --bundle artifacts/agent-run-03/methods/agglomerative_embedding_clustering/bundle.json --request examples/data/real/cluster.json --runtime docker --output results/my-clusters



# 交付包可以注册成普通工具；本次两个生成方法已经注册

.\.venv\Scripts\biopack.exe tools list --contract dimensionality_reduction/atac_tfidf_embedding@1.0.0

.\.venv\Scripts\biopack.exe run --tool pca_atac_tfidf_embedding --request examples/fixtures/embedding.json --runtime docker --output results/registered-pca



# 同一个 ATAC 请求，只改变外部实现

.\.venv\Scripts\biopack.exe run --tool sklearn-nmf --request examples/fixtures/embedding.json --runtime docker --output results/nmf

.\.venv\Scripts\biopack.exe run --bundle artifacts/agent-run-03/methods/pca_atac_tfidf_embedding/bundle.json --request examples/fixtures/embedding.json --runtime docker --output results/pca

```



将交付目录连同 `assets/`（如有）复制到离线 Linux 机器，安装 Python 3.11+ 和选定运行时即可：



```bash

python3 run.py --request /data/job.json --output /results/method --runtime docker

python3 run.py --request /data/job.json --output /results/method-sif --runtime apptainer

python3 run.py --request /data/job.json --output /results/method-ce --runtime singularity

```



`run.py` 只用 Python 标准库；首次 Docker 运行从本地归档载入镜像。输入路径相对请求文件解析，输入和资产只读，输出目录必须为空。科学内容检查在冻结镜像内完成。SIF 原生运行要求目标站点允许所声明的网络隔离和资源限制；不支持的限制会报错。



## 验证和限制



```powershell

.\.venv\Scripts\python.exe -m pytest -q

.\.venv\Scripts\biopack.exe workflow --manifest examples/workflow.yaml --runtime docker --output artifacts/my-workflow

.\.venv\Scripts\biopack.exe classify --sources examples/automatic-sources.yaml --config agent.config.example.yaml --output artifacts/my-classification

```



最近全量回归为 265 passed、1 skipped；后续环境复用、网页选项与队列修复的 59 项定向检查通过。跳过的是尚无联合表征适配器的 RNA+ATAC 用例。真实数据已覆盖 PBMC QC/归一化/参考注释与 pasilla bulk RNA 差异分析。Signac 发布测试片段的生物来源/组装未独立核实；合成 ATAC 测试和该测试片段不能替代真实 scATAC/bulk ATAC 验收。原有 Windows/Linux PyDESeq2 超容差失败保留，未放宽阈值。



当前自动构建验证基座为 Linux amd64 CPU、Python 3.11。它不能承诺解决任意旧 Python、ABI、GPU 或不可获取权重。只有 PDF 而没有可解析代码时会报告缺失实现，不会重写算法冒充原方法。参考/模型资产必须明确版本与校验值；仅有 h5ad 扩展名不能证明 counts、配对或统计重复。



完整 P0 生命周期、真实 RNA+ATAC/bulk ATAC、独立留出仓库、分类标签、对照/消融和完整规模性能仍未验收。见 [交付状态](docs/delivery-status.md)、[Agent 使用与边界](docs/agent.md)、[架构](docs/architecture.md)、[论文证据路线](docs/paper-plan.md)、[实验协议](evaluation/protocol.json)。

