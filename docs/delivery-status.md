**2026 年 12 月 14 日 · Web R10.8 0.8.5.dev29**　[封装记录](studio-r10-guide.zh-CN.md#封装记录)支持项目搜索、重命名、历次尝试、简要日志和按版本下载。记录属于所在工作区。测试范围见发布页验收记录。

**2026 年 12 月 14 日 · Web R10.7 0.8.5.dev28**　完整包在本机提交封装时按需导入经过校验的离线核心镜像。Windows 工作台可检测 Codex Desktop 并为指定 SSH 会话启用模型回传。重连后需要重新保存。安装、回传及容器检查范围见预发布版验收记录。

**2026 年 12 月 14 日 · Web R10.6 0.8.5.dev27**　[Linux 部署](linux-deployment-r10.zh-CN.md)支持从完整包传输固定版本的 Python、离线依赖和核心镜像。以安装记录和镜像摘要判断重连时是否需要传输。容器日志目录不可写时，工作台将运行日志另存至同一输出目录下的独立文件夹。R10.5 的安装目录和失败记录保留。

**2026 年 12 月 13 日 · Web R10.5 0.8.5.dev26**　[远程 Linux 部署](linux-deployment-r10.zh-CN.md)先检查已有 Python 和 venv，缺少时可在远端用户目录安装经两端校验的独立 CPython。已在本机 WSL 验证安装、复用和校验失败拦截，在 SSH 回环验证传输、重连和断线保护。独立远程服务器的完整部署尚未验证。保留 R10.4 包和历史记录。

**2026 年 12 月 13 日 · Web R10.4 0.8.5.dev25**　[我的方法](studio-r10-guide.zh-CN.md)展示本工作区已成功导入 Docker 的基础镜像，兼容 R10.3 导入记录。已有方法的标准接口与验证结果保持原样。

**2026-12-13 · Web R10.3 0.8.5.dev24**　[镜像库](studio-r10-guide.zh-CN.md)预列 92 个已发布的基础镜像，支持单项下载、目录设置、HTTPS 中转前缀与显式导入 Docker。下载仅代表软件环境可获取，方法验证仍单独记录。R10.2 与既有任务保留，本次仅在本机交付。

**2026-12-13 · Web R10.2 0.8.5.dev23**　[运行位置与存储](studio-r10-guide.zh-CN.md)加入一次性 SSH 密码输入，留空继续使用密钥。需事先核实主机指纹。[WorkBuddy](workbuddy.zh-CN.md) 可分别检查命令和发送一条使用积分的固定测试消息。保留 R10.1 原包、历史任务和失败记录。

**2026-12-13 · Web R10.1 本地修订版 0.8.5.dev22**　[使用说明](studio-r10-guide.zh-CN.md)。R10 的一次 CSV 转换在清理 Docker 容器时超时，原失败记录保留。修订版单独显示清理异常，校验输入、转换回执与输出文件后才开放下载。Codex 检查只报告命令是否存在。旧版交付与方法结果保持不变。

**2026-12-13 · Web R10 本地候选版**　[安装与使用](studio-r10-guide.zh-CN.md) · [WorkBuddy 配置](workbuddy.zh-CN.md)。本机独立工作区的 edgeR 4.4.2 Docker 示例及下载已实测，SSH 仅完成回环传输测试。远程 Linux 完整部署和订阅账号实际扣分未验证。既有 14 个工作流、精选 100 镜像及历史失败仍分别记录。

**2026-12-08，桌面版 GitHub Release：** Windows x64 便携包新增中英文 Docker/WSL/SIF 配置、模型连接说明和离线帮助；程序沿用 dev20 已验证载荷。源码、wheel、验收附件和 SHA256 分开交付。[下载](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.20) · [配置说明](desktop-runtime-setup.zh-CN.md)。

**2026-12-07，0.8.5.dev20：** 交付 Windows 独立桌面便携包，内置 Python、Git 和完整工作台。项目保存、关闭重连、取消与停止保护已检查；本轮不新增科学分析成功次数。[使用说明](desktop-standalone.md) · [验证范围与失败记录](release-0.8.5.dev20.md)。

**2026-12-03，0.8.5.dev19** 工作台复测通过 1,090 项，另有 2 项跳过。[图文教程](workbench-dev19.zh-CN.md) · [验证范围与限制](release-0.8.5.dev19.md)

**2026-12-02，0.8.5.dev19：** 修复组合导出遗漏复用方法包，保留原包与本次验证的独立状态。1,074项工程检查通过、2项跳过，781文件独立安装审计通过。完整双方法Docker/SingularityCE helper补验及四项原方法比较通过，导出与SIF恢复另列，非自主成功率。[发布说明](release-0.8.5.dev19.md) · [实际结果](gpb-benchmark-closure-20261202.md)。

**2026-12-02，0.8.5.dev18：** 新旧界面及准备页加入 GitHub 链接。本地测试记录已按用户要求归档，其他项目保留。[当前交付](release-0.8.5.dev18.md)。

**2026-12-02，0.8.5.dev17：** 保留dev16的干净版和全部旧功能，补充明确的模型响应超时错误；本轮PDF任务保持冻结dev16，不中途替换执行代码。[当前交付与版本对应](release-0.8.5.dev17.md)。

**2026-12-02，0.8.5.dev16：** 干净版真实 PDF 操作发现并修复建议参数的记录类型错误，保留旧失败并创建新尝试。全量1,062项通过、2项跳过；独立wheel的781文件、旧功能入口和目录检查通过。原生启动器有单独Docker/SingularityCE helper工程证据，本地开发案例环境与科学分析的状态独立记录，不能计为新方法成功。[当前安装、截图和限制](release-0.8.5.dev16.md)。

**历史0.8.5.dev12：** 修复PDF正文、检索上下文和失败重试。[原记录](release-0.8.5.dev12.md)。

**2026-12-02，0.8.5.dev11：** 新增从方法清单及共同数据要求开始的 Benchmark 环境准备，保留旧有镜像预检；修复中英文排版和表单状态。实际共享 OCI/SIF、完整既有输入及独立导出检查通过，LLM 接口规划单独记录。不是新的未见方法自动成功率。[使用和分层验证](release-0.8.5.dev11.md)。下方历史记录保留。

**2026-12-02，0.8.5.dev10增量：** 已有功能保留，补充本地方法向量索引、转换后推荐、同请求benchmark准备与独立导出、接口说明和Slurm模板。1,025项工程检查通过，2项跳过；真实浏览器和两个已有方法镜像的Docker导出实跑通过。检索不等于方法已验证，Slurm未实测，原论文实验分母不变。[使用和准确验收](release-0.8.5.dev10.md)。下方保留历史记录。

**2026-12-01，0.8.5.dev9界面与图件修订：** 新旧网页默认英文，提供中英文切换并保留输入和任务状态。1,016项工程检查、独立wheel和17项真实浏览器检查通过；493个受保护科学文件与dev8一致。三图已放大字体，图2为dev9英文界面对同一dev8已完成任务的展示，不新增科学成功次数。[安装、验证与限制](release-0.8.5.dev9.md)。下方为历史状态。

# Delivery status — 2026-11-27

**2026-12-01，0.8.5.dev8最终工作台验证：** 两条既有论文路线已完成新适配器/OCI构建、完整双输入×Docker/SingularityCE helper及独立启动器原方法比较；历史SIF交付恢复单列，原partial和全部失败保留。1,016项工程检查通过、2项跳过，独立安装通过。图3已改为实际结果与原程序一致性图；图1仍有原始清晰度限制。[实际终态与交付](gpb-workbench-final-20261201.md)。不是未见方法自动成功率。


**2026-12-01，0.8.5.dev7 开发增量：** 已将最新合并代码整理到项目根目录。新任务默认不设模型调用次数预算；工作台实验只记录累计token而不据此取消。1011项检查、独立wheel和真实网页设置保存/重连通过。旧尝试与运行服务不追改，科学封装尚待新尝试。[准确记录](release-0.8.5.dev7.md)。

**2026-12-01，0.8.5.dev5 合并实测：** 保留 rc16 完整功能，增加项目工作台、官方 Logo 与白色主题。1012 项软件检查、独立安装、新旧网页、真实 Docker/SIF 分析、取消、重连、MCP 和 Electron 后台继续执行均通过。原 D 盘 WSL 挂载失败与各次页面测试失败保留，原生产服务未替换；不新增 GPB 自动封装成功率。[检查和限制](release-0.8.5.dev5.md) · [截图](workbench-screenshots-20261201.md)。

**2026-11-30 workbench development:** Current checkout 0.8.5.dev1 adds persistent projects, versioned context, idempotent tools and a thin Electron client. 831 software checks, independent wheel installation, real MCP, desktop reconnect/background survival, and existing edgeR Docker/SIF execution passed. No new source-to-image or original-method-fidelity success is claimed. Production service and frozen GPB candidates remain separate. [Delivery and limitations](workbench-delivery-20261130.md). Earlier checkpoints below are retained.

**2026-11-30 最终交付：** 六类14/14选定工作流、2/2篇论文选定路线已完成；最终镜像文件校验和分层验收通过。隔离工程候选0.8.4rc16通过949项软件检查及独立安装，生产0.8.3未替换。这里是开发后可运行比例，不是全自动成功率；失败记录、HPC/Apptainer未验证和目录draft状态均保留。[完整交付入口](gpb-capability-final-20261130.md)。

**2026-11-30 工程收尾检查点：** 隔离候选0.8.4rc16通过949项软件检查、独立wheel安装和真实方法包的隔离登记检查；无效软件清单被拒绝时，默认方法列表保持不变。源码/wheel及1,274文件校验索引已交付，生产0.8.3未替换。两篇选定论文路线均完成，WNN最后一份SIF输出核验继续；尚不提前记为14/14。见[候选交付](release-0.8.4rc16.md)及[科学记录](capability-completion-20261130.md)。

**2026-11-30 新检查点：** deepTools双完整BAM×Docker/Singularity及原方法比较已完成，当前13/14方法能力。WNN与历史论文交付补验继续，原失败保留。隔离候选0.8.4rc15新增WSL构建目录故障诊断，946项软件检查、独立wheel及实际Docker工程检查通过；生产0.8.3不变。[候选交付](release-0.8.4rc15.md)、[科学记录](capability-completion-20261130.md)。

**2026-11-30 当前能力检查点：** MultiVI两份完整输入SIF补验与便携包已完成；近期论文选定bulk路线通过双输入及独立启动检查。当前完整方法能力为12/14，WNN来源读取修复、deepTools完整BAM与历史论文双输入续验中。旧失败全部保留；12/14不是自动封装成功率，生产网页仍0.8.3。[实际证据与剩余工作](capability-completion-20261130.md)。

**2026-11-30 工程候选与双输入续验：** 0.8.4rc13已通过933项回归、目录和独立安装检查；候选源码1,271个文件逐项校验通过，源码/wheel/安装说明位于 `D:/BioPack/gpb-capability-study-20261130/candidate-source-01/`。生产网页仍0.8.3。旧论文Docker完整流程已通过独立原方法比较，SIF空间失败和近期论文的输入复用/数值边界失败均保留，新尝试正在补验；MultiVI、WNN、deepTools尚待当前终态。不能把候选包当成全部实验已完成。[本轮状态与限制](capability-completion-20261130.md)。

**2026-11-30 剩余能力续验：** Squidpy独立离线启动器在完整Visium输入上通过；候选0.8.4rc10通过895项回归、目录及独立wheel安装检查。MultiVI SIF补验运行中，WNN/deepTools已冻结排队，两篇论文的指定版本环境和真实输入继续补齐。当前已有能力仍为11/14，不是自动成功率；网页0.8.3不变。[本轮证据和收尾路径](capability-completion-20261130.md)。

**2026-11-29 当前能力收尾：** 用户取消单细胞基础模型，恢复六组14方法。Scanpy完整工作流的两份完整公开输入在Docker/SingularityCE及独立原方法比较中通过，当前核对11/14项已有能力（不是自动成功率）。D盘新增便携Scanpy包，独立启动器真实分析及原方法比较已通过；后检查接口加载修复与原失败分别保留。0.8.4rc9为隔离候选：855项全量检查、60项后续受影响检查及独立wheel安装/目录检查通过；生产网页0.8.3未替换。详见[范围、证据和后续顺序](capability-progress-20261129.md)。

**历史执行检查点（2026-11-29，已被上方范围调整取代）：** 当时固定七组17方法及两篇论文案例，正在补齐Scanpy完整常用流程。当前恢复六组14方法，Scanpy结果见上方新记录；旧17方法清单和原尝试保留，不再作为待执行清单。

**2026-11-29 当前范围调整：** 按用户要求取消人工封装对照，不再安排操作者、计时或人工效率比较，也不作为论文验收条件。人工复现的操作负担仅作定性背景；独立原方法比较、开发介入记录和来源标签独立复核不受影响。详见 [范围调整](publication-scope-20261129.md)。下方旧日期记录保留当时状态，不构成新增人工实验待办。

**2026-11-29 当前增量：** glmGamPoi 开发修复、候选 0.8.4rc4 及干净 Linux 人工操作材料见 [本轮交付](gpb-next-stage-20261129.md)。四项真实输入/运行时原方法比较通过，保留两次前置失败；字节相同的历史 bulk arena 请求也通过四项增量分析。不增加全自动成功数。人工封装实验已取消；外部直接 SIF/HPC 和修改后 LLM 重放仍未执行。下方为已有交付记录。

**2026-11-29, source-first follow-up completed:** Four original attempts ended 1 passed / 3 failed; two separately frozen, previously exposed annotation replays ended 1 passed / 1 failed. The accepted original Full PySingleCellNet image has a portable registered bundle, two-input Docker/SingularityCE-helper fidelity evidence, checksum-verified archive restoration and a Linux standalone run using the prior arena's exact request. glmGamPoi's discrepancy was reproduced by changing R integer to double on the fixed Bottomly data; frozen verdicts remain failed. The CPU/thread planning error, prompt asymmetries, diagnostic API failures and delivery failures are retained. No superiority claim, new core release or lifecycle promotion. See [results and delivery](gpb-prospective-20261129.md).

**2026-11-29, second GPB increment:** Isolated 0.8.4rc3 passed 784 regression tests (2 skipped), 69 installed-wheel file checks and archive verification of 1,233 public source files. Three core interfaces include executable examples installed with the wheel. glmGamPoi 1.18.0 completed native offline CPU qualification on two complete standardized real inputs; no generated adapter, standard method package, new SIF or automatic onboarding result is claimed. Production remains 0.8.3, all profiles remain draft, and the original 4/5/3 results are unchanged. See [delivery and next steps](gpb-core-completion-20261129.md).

**2026-11-29 GPB implementation increment:** Isolated candidate 0.8.4rc2 passed 776 regression tests (2 skipped), 51 installed-wheel file checks, and a complete-input SnapATAC2 SIF analysis with the unchanged independent original-method comparator. Integrity of 48 retained runtime results was rechecked. The earlier pycisTopic development run ended failed after its output mount became inaccessible; the stop intervention is recorded. Production remains 0.8.3; no profile lifecycle promotion or change to the original 4/5/3 comparison. See [implementation and remaining work](gpb-implementation-20261129.md).

**2026-11-29 12:47 CST，工程 0.8.3：** 原方法版本清单误抄现在可在构建前被拒绝；770 项回归通过、2 项跳过，独立 wheel 安装通过。本日第 01 次开发尝试的三次构建通过，但六次执行均在拟合前失败，全部保留。第 02 次完整数据开发尝试已启动，尚未得出科学验收结论；原正式 4/5/3 不变。[修复、证据与后续路径](native-inventory-fix-20261129.md)。

**2026-11-29 工程修复 0.8.2：** 已修复公开执行上下文传递和独立原方法 Python 的依赖归属。758 项回归通过、2 项跳过；另 2 项历史源码检查通过，独立 wheel 安装及真实 Docker/SIF 解释器探测通过。这些是工程证据，新的完整数据自动封装尚待实际终态；旧失败和原正式 4/5/3 不变。[修复与边界](native-environment-fix-20261129.md)。

**2026-11-28 23:45 CST 终态：** 本轮两次完整原方法补验及 39 项独立 wheel 例证检查已完成；两次 pycisTopic 自动开发尝试均失败，未产生成功方法镜像或科学分析。下一轮先修复生成阶段的执行上下文及原方法依赖所属环境，再重新冻结容器验收。原正式 4/5/3 不变。详见[本轮结果与后续路径](next-experiments-20261128.md)。下方时间条目为历史状态。

2026-11-28 23:38 CST 更新：pycisTopic 首次自动开发尝试因输入 token 超预算在构建前失败，记录完整保留。新的独立尝试采用已指定接口的上下文配置，并修正实验工作目录传递；科学条件、预算及验收器不变。740 项软件检查通过、2 项跳过，新尝试尚无交付结论。详见[尝试与失败记录](pycistopic-development-20261128.md)。以下带日期的文字保留其对应检查点。

## 2026-11-28 native follow-up and portable examples

Two complete native calls finished. The unobserved MultiVI repeat matches the retained adapter under the original tolerance but still differs from the historical original result. The second complete pycisTopic input passed native output auditing under the separately declared 7,200-second development limit. A portable bank passed 39 installed-wheel input/output checks; 25 unique evaluator tests passed. Controller 0.8.1, the frozen catalogue and original 4/5/3 outcomes remain unchanged. A separate pycisTopic automatic development attempt has started; it is not yet an accepted method package. See [native evidence](native-followup-20261128.md) and [the separate attempt](pycistopic-development-20261128.md).



当前版本为0.8.1；完整数据实验、安装命令与分层限制见[本轮交付](release-0.8.1.md)。以下日期条目保留历史状态。



2026-11-27 arena 补验：scRNA 参考注释与 bulk RNA 差异表达两个方向各形成三方法 × 三输入 × 两运行时的比较。36/36 格接口及原方法一致性通过，其中 20 格本轮新执行、16 格复用既有结果；新增独立原方法拟合 2 次。原正式 12 项结果保持 4/5/3，目录生命周期未提升。MultiVI 完整双入口观察已结束，新观察对通过原容差，但历史参考比较仍失败，观察影响尚未分离。pycisTopic 首份完整输入在新的 7,200 秒预算内完成 150 次采样，耗时 5,829.656 秒；第二输入未运行，旧失败保留。scPred 六组种子检查已全部通过，D 盘挂载失败及新恢复尝试分别保留。见[arena 实际结果](recovered-arena-20261127.md)、[训练诊断](training-recovery-20261127.md)和[后续实施路径](next-experiments-20261127.md)。



2026-11-27 增量：limma–voom 与 scPred 在新的 Full 开发尝试中各完成两个完整输入的 Docker/SingularityCE 分析和原方法比较，另各通过一次独立启动器分析。两套离线包及版本清单已登记入库，原失败和 bundle 版本保留。MultiVI 与 pycisTopic 仍未关闭完整科学验证缺口；诊断控制进程中断、所属容器清理以及新容器内部超时测试均单列。原正式比较仍为 4 通过、5 失败、3 前提阻塞。见[失败补验与后续实施路径](failure-completion-20261127.md)。



Latest ongoing full-real-data experiment status (2026-11-26): see [formal-study-progress.md](formal-study-progress.md). Human expert controls are retained but not run. Current source-only classification labels need independent review. Historical records below remain unchanged and are not a cumulative publication success rate.



## 2026-11-25：scATAC 同请求替换



Signac 1.14.0 LSI 与 SnapATAC2 2.8.0 谱嵌入在两份公开真实小数据上完成 4 次 Docker、4 个独立原方法对照、8 次原生 SIF helper 与 2 次独立启动器分析。共享一个 OCI 镜像及 SIF，保留 1 次失败构建与 4 次失败参考进程。新增插入位点计数数据检查，旧 TF–IDF/片段接口不变。完整生命周期仍为 draft；开发者适配，不计自动保留集成功。[证据、版本与复跑命令](arena-atac-20261125.md)。



## SingleR development increment, 2026-11-25



SingleR 2.8.0 with scran 1.34.0 now has two accepted real-input Docker analyses, two independent direct-original comparisons, two SIF analyses per runtime in non-root offline Docker helpers, and one extra Linux standalone-launcher analysis. Labels, pruning and all scores agree with the independently called original package. The same requests, controller, validators and metric reader were retained. The method bundle and measured software inventory are registered; all 17 prior bundle paths remain. Developer-authored adaptation is not automatic heldout onboarding; direct-host/HPC remains not_run. See [report](arena-singler-20261125.md) and acceptance (local archive `artifacts/arena-singler-20261125/acceptance.json`).



Engineering release is available. Complete scientific coverage and formal publication experiments remain unfinished.



## E-drive recovery and completed annotation development experiment, 2026-11-25



The active BioPack backend is now a separate Ubuntu WSL distro on the internal E drive. The damaged Docker Desktop and old BioPack-Runtime remain stopped and preserved. The original annotation requests, matrices, scientific code and OCI/SIF bytes were retained. Four Docker analyses, four independent direct-sklearn comparisons, and four SIF analyses per runtime (Apptainer 1.5.5 and SingularityCE 4.6.0 in non-root Docker Linux helpers) passed. Eight SIF comparisons reused the four independent outputs and do not add independent fits. These are two fixed baselines, two query donors, one study, and four unique method/input pairs. No heldout or automatic-onboarding claim.



Cold startup and image-store alignment were checked separately; exact receipts and post-start scientific checks are in the recovery acceptance (local archive `artifacts/arena-annotation-recovery-20261125/acceptance.json`). All failed helper builds and startup attempts remain recorded. Five new targeted evaluator tests passed; unchanged controller code and prior wheel installation checks are carried forward by checksum. Current results, commands and limits: [recovery report](arena-annotation-recovery-20261125.md). Earlier sections below describe their historical state.



## Donor-separated scRNA annotation preparation, 2026-11-25



Muraro/GSE85241 public data are now pinned on D:\BioPack\arena-annotation-20261125: 240 reference cells from D28/D29 and two 120-cell query inputs from D30/D31. Published query annotations are evaluator-only assets, absent from method mounts. Fixed ExperimentHub accession-to-fetch-ID resolution and identified the published matrix as Poisson-corrected transcript estimates, preserving both earlier source/preparation failures. Two valid and 22 invalid real-input checks passed. Software regression: 373 passed / 1 existing skip; catalogue and independent wheel installation passed. Catalogue remains 82 draft profiles, 24 with input rules, 0 validated.



The frozen two-baseline/four-run Docker arena is blocked before scientific execution: one attempted launch returned E_RUNTIME_HOST, and three remaining rows were retained but not launched. Four independent upstream comparisons and both SIF runtimes are not_run. No new image build, annotation accuracy, automatic onboarding or formal heldout result is claimed. A D-drive resume launcher and exact source/data checksums are provided. See [round report](arena-annotation-20261125.md) and acceptance (local archive `artifacts/arena-annotation-20261125/acceptance.json`). Earlier evidence is unchanged.



## Independent airway study, 2026-11-25 — current host blocked



Collected pinned public airway 1.26.0 data and original sample/SRA metadata, retaining four donor pairs. Added a separate paired bulk RNA mode and fixed PyDESeq2 0.5.2 / edgeR 4.4.2 adapters, sharing one derived image. The final build passed four Docker analyses and four independent upstream comparisons on two 500-gene inputs. Two valid and sixteen invalid requests behaved as specified. A first successful four-run development attempt was preserved, then replayed after fixing the positive-example registration marker. These are two subsets of one newly added study, not two cohorts or heldout onboarding.



OCI archive and native SIF were exported to D:\BioPack\arena-airway-20261125\images. SingularityCE inside a non-root Docker helper passed one SIF analysis and its comparison to the frozen reference. The next run failed during image extraction; six subsequent runs could not launch because Docker Desktop lost D bind mounts. Read-only probes then found its containerd metadata filesystem read-only as well. Current container execution is blocked; no daemon restart, unrelated WSL startup, filesystem repair or scientific workaround was attempted. Earlier successful runs remain valid. Direct-host SIF remains separately unverified/blocked.



Full regression: 336 passed / 1 existing skip; after the example metadata fix, 15 affected tests passed. Catalogue and independent wheel installation passed (82 profiles, 24 with input rules, 0 lifecycle validated). No model calls, algorithm changes, automatic-onboarding or biological-accuracy claim. See [airway evidence and commands](arena-airway-20261125.md) and acceptance (local archive `artifacts/arena-airway-20261125/acceptance.json`). Prior release archives and failure records remain unchanged.



## Bulk arena continuation, 2026-11-25



The already-running Docker Desktop backend passed six real analyses (PyDESeq2 and edgeR on three non-overlapping pasilla feature subsets) and six independent direct-upstream comparisons. The third input was added without changing adapters, dispatcher or reader. All inputs share one study and four biological culture samples, not independent cohorts. Native SingularityCE remains blocked by the project WSL configuration read I/O error. No heldout or automatic-onboarding results are claimed.



Corrected OCI identity resolution: containerd returns an index digest whereas the previous check only accepted a config digest. Content-verified descriptor traversal now links both to the same archived image. This also corrects the previous source-mismatch diagnosis; historical execution failures remain unchanged. One blocked four-row attempt is preserved, followed by a fresh lock and successful execution. Full regression: 322 passed / 1 existing skip; isolated wheel installation and catalogue checks passed after a transient new-venv process launch failure. Details and evidence: [continuation report](arena-continuation-20261125.md). Original release archives and acceptance record remain unchanged.



## Development arena pilot, 2026-11-25



Added a small frozen arena runner for existing fixed adapters and a differential-result reader. Full regression passed 321 tests with one existing skip; catalogue integrity passed. Two real pasilla feature subsets passed input validation and six targeted invalid requests were rejected. This is one study, not two independent cohorts. Eight planned Docker/Singularity combinations yielded no successful scientific analysis: Docker was unavailable and native SIF dispatch failed on the damaged WSL host. A direct SIF launch probe confirmed I/O failure reading its configuration. The first attempt, its encoding error, and an OCI/SIF source mismatch are preserved; a corrected source-linked v2 lock is prepared but not rerun. No new images, held-out trials, model calls, fidelity result or algorithm ranking are claimed. See [pilot evidence and continuation](arena-pilot-20261125.md). The 0.8 release archives and acceptance record were not changed.





## Engineering handoff, v0.8.0



The installable web/CLI controller now includes compatible workflows sharing an image, per-workflow evidence, explicit dependency-conflict splitting, WSL transport, native SIF invocation, image-export integrity checks and frozen delivery checkpoints. Existing jobs and images are preserved. Clean source/wheel delivery and operating instructions are in `docs/engineering-release.md`; the manuscript outline and bilingual abstract are in `docs/manuscript-outline.md` and `docs/manuscript-abstract.md`.



Independent wheel installation, authenticated browser navigation across eight views and 390px layout passed. The baseline full regression passed 300 tests with one pre-existing skip. After export/resume changes, 303 tests passed and two advisor tests exceeded their short polling deadline during disk backup; an unchanged isolated advisor rerun passed all 25 tests. The final full regression passed 311 tests with one pre-existing skip. All 31 export/sharing/packaging checks and the subsequent launcher/library checks passed. These records remain separate, including the failed run.



Actual baseline Scanpy 1.11.2 QC passed with two real PBMC subsets under Docker 29.1.3 and native SingularityCE 4.6.0 in WSL. Two automatically generated shared images (Scanpy 1.9.1 from paper-version evidence and Scanpy 1.11.2 from GitHub) each passed QC and normalization on both inputs: eight accepted Docker analyses. New shared-image export was interrupted by WSL ext4 I/O errors. After backup and filesystem repair, explicit delivery recovery produced both Docker archives and native SIF files. Eight SIF analyses and eight independent direct-method comparisons passed. Offline launchers passed Docker and Singularity after permission/UID fixes; the original failures remain recorded. A real browser library/queue Docker run passed. Five development attempts, 25 model-call records, repair feedback and manual restarts are retained. These are not frozen holdout results.



The release includes an existing immutable Docker/SIF QC bundle that was actually rerun during this milestone. The host is currently available after repair; the underlying cause of its I/O failure is not established. Future host readiness remains a separate condition. See `artifacts/engineering-release-acceptance.json` for the latest state. All 81 catalogue profiles remain draft; 23 have registered input rules. None is counted as a fully validated profile.



## Historical framework and traceable relationships, v0.7.1



The architecture now has a versioned machine-readable module map, manuscript SVG/PDF/600-dpi PNG/TIFF figures in English and Chinese, editable text, captions and reproducible Python source. The figure separates implemented components from the planned general independent-reference runner. It contains no measured performance claims. The previous spatial-scope statement in the architecture document has been corrected to the user-approved six scenarios.



Added bounded, read-only relationship queries in the CLI, authenticated API and web job details. New relationship receipts have whole-graph checksums; legacy records remain visibly unverified at that layer, without changing their historical evidence. Full regression: 291 passed / 1 existing skip; subsequent missing-checksum guard: 25 affected tests passed. Production web relationship queries and 390px layout passed. New container analysis remains blocked; no model call or scientific result was added in this update. Evidence: `artifacts/framework-acceptance.json`; figure: `figures/framework/`.



## Evidence retrieval and frozen contract planning, v0.7.0



Implemented version-filtered lexical retrieval, a SQLite evidence/relationship index, grounded public-to-original field mappings, frozen transformation plans, real-file preflight before generation/reuse, and plan/input checks across repair and execution. Web job details and the CLI expose evidence queries and independent mapping/input/runtime states. Custom interface configurations can be restored for `plan-check`. This is constrained source interpretation, not a proof of scientific correctness or a new trained graph model.



Full software regression: 285 passed / 1 existing skip; after adding explicit CLI interface restoration, 41 affected checks passed. Actual gpt-6-astra development replay completed mapping, two real PBMC input checks and syntax/dependency-constrained code generation in 284.093 seconds / 3 calls after one automatic environment-plan repair. A preceding context-budget failure remains recorded. No generated adapter was manually edited or executed on the host. Both attempts retained frozen source/contract records. The production web console is 0.7.0; the imported development record is explicitly blocked for container work, and 390px layout/version-filter queries passed after fixing long-hash overflow.



Docker remains unavailable. New OCI/SIF build, generated-method execution, original-method fidelity and independent holdout benchmarking are blocked or not_run. Existing images retain their original evidence. See [implementation and boundaries](contract-planning.md) and `artifacts/contract-planning-acceptance.json`.



## Environment reuse, v0.6.0



Implemented immutable-image software inventories, a persistent environment index, strict requirement queries, live re-probing and checksum-bound local archive restoration. Matching source/entrypoint/contract/assets/validators permits reuse of an existing adapter with new-input tests and no new image export; otherwise a compatible measured environment can become the base for a new adapter. The latter still creates a new image; automatic multi-function single-image assembly remains unimplemented. The web form offers a per-job reuse override, and the library exposes installed-version queries. Nine historical images and thirteen capability records were indexed without inventing missing package versions.



Full regression: 265 passed / 1 existing skip; subsequent affected-path regression: 59 passed. Real production browser queries and isolated wheel installation checks passed. New container reuse and inventory probing remain blocked/not_run because Docker storage has not been repaired. No model calls, new images or measured time/cost savings claimed in this milestone. See [reuse policy and limits](environment-reuse.md) and `artifacts/environment-reuse-acceptance.json`.



## PDF knowledge and application-paper trials, v0.5.0



The 464-method Excel catalogue now informs PDF method discovery, official documentation/repository lookup, exact historical release/commit resolution and installed-version checks. Two application papers exercised Scanpy 1.9.1 and 1.9.6 using separate generated environments: four Docker archives and four native SIF files exist; eight Docker real-data analyses passed. Independent references passed 5 of 8 planned unique cases; Apptainer and SingularityCE each passed 2 of 8 planned cases. Remaining checks failed or were not run after Docker/WSL data-disk I/O errors and emergency read-only state. Docker Desktop is stopped; the web workbench and downloads remain available. Original VHD and failed attempts are preserved; offline repair requires Windows administrator access unavailable in this terminal.



Four bundles and byte-identical accepted inputs are registered in one Scanpy workspace with editable tags. Production browser grouping/download/run-dialog checks and mobile layout passed; no new analysis was submitted while Docker was unhealthy. Sixteen migrated historical archives passed SHA256 checks. Software regression: 235 passed, 1 existing scientific skip; installed wheel checked with existing dependencies. The 34 actual gpt-6-astra calls and manual interventions are recorded. These are scoped development trials, not whole-paper reproduction or independent automatic success. See [results and next commands](application-paper-results.md), [method inventory gaps](application-paper-review.md), and `artifacts/paper-knowledge-acceptance.json`.



## Latest PDF-only browser test



Tangram cell-to-location mapping passed after a developer repair to generic CPU dependency-source selection. A fresh web job used gpt-6-astra to follow the PDF repository link, pin code, match the spatial contract and generate the adapter without manual adapter edits. Docker and native SIF were built; two synthetic inputs passed Docker, Apptainer 1.5.5 and SingularityCE 4.6.0 helper execution, and two independent original-method comparisons. The first cancelled build remains recorded. This is development evidence, not real spatial data, full-paper reproduction or a frozen independent holdout. See [the exact scope, commands and UI limitations](tangram-web-test.md) and `artifacts/tangram-web-e2e/acceptance.json`.



Catalogue: 40 initial task families, 58 profiles, all draft; 15 initial profiles have executable content rules. A separately registered RNA gene-ID mapping demo adds one draft extension and a content validator.



## Automatic agent delivery, v0.2.0



Actual PDF + fixed GitHub commit discovery, generated Ward-clustering/PCA adapters, bounded build/execution repairs, two Docker archives and native SIF files are recorded in artifacts/agent-run-03. Five original-method comparisons passed using a reference script frozen before generation. Both generated methods passed Docker, native Apptainer and native SingularityCE execution in non-root Docker Linux helpers. Standalone offline launch, a two-node ATAC workflow and independent task-plugin registration also passed. Monetary model cost is unknown; all 11 model calls across three development runs remain in the logs.



These are development results. Controller code evolved during and between runs; whole-agent freeze enforcement was added afterwards. One early run was blocked after a Git network failure and is not removed from the denominator. Source code installed from the pinned distribution was byte-compared to the captured original entrypoint file. No generated scientific adapter was manually edited. The temporary sparse-to-dense conversion used by Ward is declared; full profile conversion-policy review remains pending.



The extension task passed Docker on `biopack/core:0.2.0`; the generated methods use their own immutable images. The original `biopack/core:0.1.0` and its evidence remain available.



## Current scenario evidence



| Scenario | Executed work | Gap |

|---|---|---|

| scRNA | Real PBMC counts QC/normalization and two reference-transfer classifiers | Full profile lifecycle and independent label-accuracy benchmark |

| scATAC | Published Signac fragment fixture counting/QC; synthetic TF-IDF, SVD/NMF replacement | Verified real data, true peak FRiP/TSS, peak-calling chain |

| RNA+ATAC | Explicit pairing consistency and negative-case validation | Real paired data and joint representation adapter |

| bulk RNA | Real pasilla counts; PyDESeq2 and edgeR with biological replicate design | Full-scale validation, paired/covariate profiles |

| bulk ATAC | Interface and differential adapter registration | Independent real bulk ATAC samples and complete execution |



## Exact-request substitution



- `differential_expression/bulk_counts@1.0.0`: pydeseq2-rna, edger-rna; real_subset; SHA256 `aa80660ca29f86b15ef46aab168b62b027da1bd557ac1e31f84cebe55b6ca5ad`

- `cell_annotation/reference_transfer@1.0.0`: sklearn-knn, sklearn-centroid; real_processed_subset; SHA256 `6c61d35d5bca228948c363449a78013a3bf774593d5f801cb9f2e5d11c3d1ac1`

- `dimensionality_reduction/atac_tfidf_embedding@1.0.0`: sklearn-svd, sklearn-nmf; synthetic; SHA256 `b63ba19ded9b1ed609c776b9a3cf380dcd91ada2562fb15b7c62000bea4c5cc8`



See acceptance.json for every execution, build attempt, image ID, source request hash, failure and unfulfilled criterion. See artifacts/development-interventions.json for engineering changes. Cost and uncollected measurements remain null.
