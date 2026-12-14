**Web R10.8 · 0.8.5.dev29**  Verify project-scoped build history independently of the conversation window. Compare downloads for a historical entry against the same library version. Retain failed attempts and original deliveries when renaming a project.

**Web R10.7 · 0.8.5.dev28**  Keep the offline archive, descriptor and configuration digests together. Test local submission with the release tag absent and reject conflicting tags. Check explicit relay activation, loss of the SSH connection and request validation independently from scientific execution. The first development build exposed an OCI index mismatch with a containerd image store. Preserve that result separately from the revised build.

**2026 年 12 月 14 日 · Web R10.6 0.8.5.dev27**　[Linux 部署](linux-deployment-r10.zh-CN.md)支持从完整包传输固定版本的 Python、离线依赖和核心镜像。以安装记录和镜像摘要判断重连时是否需要传输。容器日志目录不可写时，工作台将运行日志另存至同一输出目录下的独立文件夹。R10.5 的安装目录和失败记录保留。

**2026 年 12 月 13 日 · Web R10.5 0.8.5.dev26**　[远程 Linux 部署](linux-deployment-r10.zh-CN.md)先检查已有 Python 和 venv，缺少时可在远端用户目录安装经两端校验的独立 CPython。已在本机 WSL 验证安装、复用和校验失败拦截，在 SSH 回环验证传输、重连和断线保护。独立远程服务器的完整部署尚未验证。保留 R10.4 包和历史记录。

**2026 年 12 月 13 日 · Web R10.4 0.8.5.dev25**　[我的方法](studio-r10-guide.zh-CN.md)展示本工作区已成功导入 Docker 的基础镜像，兼容 R10.3 导入记录。已有方法的标准接口与验证结果保持原样。

**2026-12-13 · Web R10.3 0.8.5.dev24**　[镜像库](studio-r10-guide.zh-CN.md)预列 92 个已发布的基础镜像，支持单项下载、目录设置、HTTPS 中转前缀与显式导入 Docker。下载仅代表软件环境可获取，方法验证仍单独记录。R10.2 与既有任务保留，本次仅在本机交付。

**2026-12-13 · Web R10.2 0.8.5.dev23**　[运行位置与存储](studio-r10-guide.zh-CN.md)加入一次性 SSH 密码输入，留空继续使用密钥。需事先核实主机指纹。[WorkBuddy](workbuddy.zh-CN.md) 可分别检查命令和发送一条使用积分的固定测试消息。保留 R10.1 原包、历史任务和失败记录。

**2026-12-13 · Web R10.1 本地修订版 0.8.5.dev22**　[使用说明](studio-r10-guide.zh-CN.md)。R10 的一次 CSV 转换在清理 Docker 容器时超时，原失败记录保留。修订版单独显示清理异常，校验输入、转换回执与输出文件后才开放下载。Codex 检查只报告命令是否存在。旧版交付与方法结果保持不变。

**2026-12-13 · Web R10 工程候选版 0.8.5.dev21**　[运行位置、存储和版本说明](studio-r10-guide.zh-CN.md) · [WorkBuddy 账号接入](workbuddy.zh-CN.md)。沿用 R9 四个入口，新增按工作区隔离的本机目录和 SSH 服务。保留 R9 原包及既有方法。未发布新 GitHub Release。

**2026-12-08，桌面版 GitHub Release：** Windows x64 便携包新增中英文 Docker/WSL/SIF 配置、模型连接说明和离线帮助；程序沿用 dev20 已验证载荷。源码、wheel、验收附件和 SHA256 分开交付。[下载](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.20) · [配置说明](desktop-runtime-setup.zh-CN.md)。

**2026-12-07，0.8.5.dev20：** 交付 Windows 独立桌面便携包，内置 Python、Git 和完整工作台。项目保存、关闭重连、取消与停止保护已检查；本轮不新增科学分析成功次数。[使用说明](desktop-standalone.md) · [验证范围与失败记录](release-0.8.5.dev20.md)。

**2026-12-03，0.8.5.dev19** 工作台复测通过 1,090 项，另有 2 项跳过。[图文教程](workbench-dev19.zh-CN.md) · [验证范围与限制](release-0.8.5.dev19.md)

**2026-12-02，0.8.5.dev19：** 修复组合导出遗漏复用方法包，保留原包与本次验证的独立状态。1,074项工程检查通过、2项跳过，781文件独立安装审计通过。完整双方法Docker/SingularityCE helper补验及四项原方法比较通过，导出与SIF恢复另列，非自主成功率。[发布说明](release-0.8.5.dev19.md) · [实际结果](gpb-benchmark-closure-20261202.md)。

**2026-12-02，0.8.5.dev18：** 新旧界面及准备页加入 GitHub 链接。本地测试记录已按用户要求归档，其他项目保留。[当前交付](release-0.8.5.dev18.md)。

**2026-12-02，0.8.5.dev17：** 保留dev16的干净版和全部旧功能，补充明确的模型响应超时错误；本轮PDF任务保持冻结dev16，不中途替换执行代码。[当前交付与版本对应](release-0.8.5.dev17.md)。

**2026-12-02，0.8.5.dev16：** 干净安装的真实 PDF 测试暴露并修复模型建议参数中的记录类型错误；新尝试保留原失败，独立安装781文件检查及1,062项回归通过、2项跳过。原环境构建、notebook读取和三阶段工作台保留旧功能；Docker/SIF原生启动器有单独工程证据。本地开发案例 尚未交付合格方法镜像或科学结果。[安装、截图与准确边界](release-0.8.5.dev16.md)。

**历史0.8.5.dev12：** 修复 PDF 正文、检索上下文和失败重试。[原修复记录](release-0.8.5.dev12.md)。

**2026-12-02，0.8.5.dev11：** 新增从方法清单及共同数据要求开始的 Benchmark 环境准备，保留旧有镜像预检；修复中英文排版和表单状态。实际共享 OCI/SIF、完整既有输入及独立导出检查通过，LLM 接口规划单独记录。不是新的未见方法自动成功率。[使用和分层验证](release-0.8.5.dev11.md)。下方历史记录保留。

**2026-12-02，0.8.5.dev10增量：** 已有功能保留，补充本地方法向量索引、转换后推荐、同请求benchmark准备与独立导出、接口说明和Slurm模板。1,025项工程检查通过，2项跳过；真实浏览器和两个已有方法镜像的Docker导出实跑通过。检索不等于方法已验证，Slurm未实测，原论文实验分母不变。[使用和准确验收](release-0.8.5.dev10.md)。下方保留历史记录。

**2026-12-01，0.8.5.dev9界面与图件修订：** 新旧网页默认英文，提供中英文切换并保留输入和任务状态。1,016项工程检查、独立wheel和17项真实浏览器检查通过；493个受保护科学文件与dev8一致。三图已放大字体，图2为dev9英文界面对同一dev8已完成任务的展示，不新增科学成功次数。[安装、验证与限制](release-0.8.5.dev9.md)。下方为历史状态。

# BioPack 0.8 工程交付

**2026-12-01，0.8.5.dev8最终工作台验证：** 两条既有论文路线已完成新适配器/OCI构建、完整双输入×Docker/SingularityCE helper及独立启动器原方法比较；历史SIF交付恢复单列，原partial和全部失败保留。1,016项工程检查通过、2项跳过，独立安装通过。图3已改为实际结果与原程序一致性图；图1仍有原始清晰度限制。[实际终态与交付](gpb-workbench-final-20261201.md)。不是未见方法自动成功率。


**2026-12-01，0.8.5.dev7 开发增量：** 已将最新合并代码整理到项目根目录。新任务默认不设模型调用次数预算；工作台实验只记录累计token而不据此取消。1011项检查、独立wheel和真实网页设置保存/重连通过。旧尝试与运行服务不追改，科学封装尚待新尝试。[准确记录](release-0.8.5.dev7.md)。

**2026-12-01，0.8.5.dev5 合并实测：** 保留 rc16 完整功能，增加项目工作台、官方 Logo 与白色主题。1012 项软件检查、独立安装、新旧网页、真实 Docker/SIF 分析、取消、重连、MCP 和 Electron 后台继续执行均通过。原 D 盘 WSL 挂载失败与各次页面测试失败保留，原生产服务未替换；不新增 GPB 自动封装成功率。[检查和限制](release-0.8.5.dev5.md) · [截图](workbench-screenshots-20261201.md)。

**2026-11-30 工作台开发增量：** 当前工作树为 0.8.5.dev1，增加持久研究项目、版本化材料、工具调用及 Electron 客户端。831 项软件检查、独立 wheel、真实网页/桌面/MCP 与已有 edgeR 环境的 Docker/SIF 分析已验证；新来源从零封装整链未重测。原生产服务和冻结 GPB 记录保留。见 [准确交付与限制](workbench-delivery-20261130.md)。下方为此前交付历史。

**2026-11-30 最终交付：** 六类14/14选定工作流、2/2篇论文选定路线已完成；最终镜像文件校验和分层验收通过。隔离工程候选0.8.4rc16通过949项软件检查及独立安装，生产0.8.3未替换。这里是开发后可运行比例，不是全自动成功率；失败记录、HPC/Apptainer未验证和目录draft状态均保留。[完整交付入口](gpb-capability-final-20261130.md)。

**2026-11-30 工程收尾检查点：** 隔离候选0.8.4rc16通过949项软件检查、独立wheel安装和真实方法包的隔离登记检查；无效软件清单被拒绝时，默认方法列表保持不变。源码/wheel及1,274文件校验索引已交付，生产0.8.3未替换。两篇选定论文路线均完成，WNN最后一份SIF输出核验继续；尚不提前记为14/14。见[候选交付](release-0.8.4rc16.md)及[科学记录](capability-completion-20261130.md)。

**2026-11-30 新检查点：** deepTools双完整BAM×Docker/Singularity及原方法比较已完成，当前13/14方法能力。WNN与历史论文交付补验继续，原失败保留。隔离候选0.8.4rc15新增WSL构建目录故障诊断，946项软件检查、独立wheel及实际Docker工程检查通过；生产0.8.3不变。[候选交付](release-0.8.4rc15.md)、[科学记录](capability-completion-20261130.md)。

**2026-11-30 当前能力检查点：** MultiVI两份完整输入SIF补验与便携包已完成；近期论文选定bulk路线通过双输入及独立启动检查。当前完整方法能力为12/14，WNN来源读取修复、deepTools完整BAM与历史论文双输入续验中。旧失败全部保留；12/14不是自动封装成功率，生产网页仍0.8.3。[实际证据与剩余工作](capability-completion-20261130.md)。

**2026-11-30 工程候选与双输入续验：** 0.8.4rc13已通过933项回归、目录和独立安装检查；候选源码1,271个文件逐项校验通过，源码/wheel/安装说明位于 `D:/BioPack/gpb-capability-study-20261130/candidate-source-01/`。生产网页仍0.8.3。旧论文Docker完整流程已通过独立原方法比较，SIF空间失败和近期论文的输入复用/数值边界失败均保留，新尝试正在补验；MultiVI、WNN、deepTools尚待当前终态。不能把候选包当成全部实验已完成。[本轮状态与限制](capability-completion-20261130.md)。

**2026-11-30 剩余能力续验：** Squidpy独立离线启动器在完整Visium输入上通过；候选0.8.4rc10通过895项回归、目录及独立wheel安装检查。MultiVI SIF补验运行中，WNN/deepTools已冻结排队，两篇论文的指定版本环境和真实输入继续补齐。当前已有能力仍为11/14，不是自动成功率；网页0.8.3不变。[本轮证据和收尾路径](capability-completion-20261130.md)。

**2026-11-29 当前能力收尾：** 用户取消单细胞基础模型，恢复六组14方法。Scanpy完整工作流的两份完整公开输入在Docker/SingularityCE及独立原方法比较中通过，当前核对11/14项已有能力（不是自动成功率）。D盘新增便携Scanpy包，独立启动器真实分析及原方法比较已通过；后检查接口加载修复与原失败分别保留。0.8.4rc9为隔离候选：855项全量检查、60项后续受影响检查及独立wheel安装/目录检查通过；生产网页0.8.3未替换。详见[范围、证据和后续顺序](capability-progress-20261129.md)。

**2026-11-29 当前范围调整：** 按用户要求取消人工封装对照，不再安排操作者、计时或人工效率比较，也不作为论文验收条件。人工复现的操作负担仅作定性背景；独立原方法比较、开发介入记录和来源标签独立复核不受影响。详见 [范围调整](publication-scope-20261129.md)。下方旧日期记录保留当时状态，不构成新增人工实验待办。

**2026-11-29，方法包增量：** 已交付并登记 PySingleCellNet 的 Docker/SIF、实测软件清单、原始适配器和两份完整标准化真实输入。两输入 × Docker/SingularityCE helper 原方法比较、归档恢复及额外独立 Linux 启动通过。文件索引失败单独保留并已补验；此前 31 个 bundle 版本保留。沿用 0.8.4rc3 候选 wheel，生产 0.8.3 未替换；无新的核心发布或 HPC 通过声明。[结果、失败和命令](gpb-prospective-20261129.md)。

**2026-11-29 12:47 CST，工程 0.8.3：** 原方法版本清单误抄现在可在构建前被拒绝；770 项回归通过、2 项跳过，独立 wheel 安装通过。本日第 01 次开发尝试的三次构建通过，但六次执行均在拟合前失败，全部保留。第 02 次完整数据开发尝试已启动，尚未得出科学验收结论；原正式 4/5/3 不变。[修复、证据与后续路径](native-inventory-fix-20261129.md)。

**2026-11-29 工程修复 0.8.2：** 已修复公开执行上下文传递和独立原方法 Python 的依赖归属。758 项回归通过、2 项跳过；另 2 项历史源码检查通过，独立 wheel 安装及真实 Docker/SIF 解释器探测通过。这些是工程证据，新的完整数据自动封装尚待实际终态；旧失败和原正式 4/5/3 不变。[修复与边界](native-environment-fix-20261129.md)。

**2026-11-28 23:45 CST 终态：** 本轮两次完整原方法补验及 39 项独立 wheel 例证检查已完成；两次 pycisTopic 自动开发尝试均失败，未产生成功方法镜像或科学分析。下一轮先修复生成阶段的执行上下文及原方法依赖所属环境，再重新冻结容器验收。原正式 4/5/3 不变。详见[本轮结果与后续路径](next-experiments-20261128.md)。下方时间条目为历史状态。

2026-11-28 23:38 CST 更新：pycisTopic 首次自动开发尝试因输入 token 超预算在构建前失败，记录完整保留。新的独立尝试采用已指定接口的上下文配置，并修正实验工作目录传递；科学条件、预算及验收器不变。740 项软件检查通过、2 项跳过，新尝试尚无交付结论。详见[尝试与失败记录](pycistopic-development-20261128.md)。以下带日期的文字保留其对应检查点。

## 2026-11-28 评估源码与例证增量

本轮未修改控制端、冻结接口或原方法，沿用 0.8.1 wheel。D 盘新增完整原方法补验证据及三个接口的可携带例证，独立 wheel 检查通过；这不是新版本安装包。pycisTopic 新自动封装正在单独执行，不能提前计作已交付镜像。见 [证据与归档](native-followup-20261128.md)、[开发尝试](pycistopic-development-20261128.md)。



当前版本为0.8.1；完整数据实验、安装命令与分层限制见[本轮交付](release-0.8.1.md)。以下日期条目保留历史状态。



## 2026-11-25：scATAC 共享镜像与真实数据增量



Signac 1.14.0 和 SnapATAC2 2.8.0 的统一计数到嵌入用法已完成 Docker、独立对照及两种原生 SIF helper 验证，交付共用镜像、两个方法选择及标准库启动器。新增独立 wheel 和完整源码快照；409 项回归通过、1 项既有跳过。新接口仍为 draft，目录为 83 个 profile、25 个有输入规则、0 个完整 validated。安装、失败与使用边界见 [本轮报告](arena-atac-20261125.md)。



## 2026-11-25：SingleR 可运行增量包



E 盘本轮交付新增 SingleR 2.8.0 的单细胞参考注释完整用法，含 Docker 归档、原生 SIF、标准库启动器、真实小数据示例、独立原方法对照和完整软件版本清单。两份输入及 SIF helper 检查通过，独立启动器另做了一次 Linux Docker 实跑；不宣称直接 HPC 验证。控制端与冻结接口未改动，沿用已验证 wheel，无新 wheel 安装声明。详见 [实验与交付](arena-singler-20261125.md)。



最新恢复结果：2026-11-25 已在 E 盘建立独立 WSL 后端，完成 scRNA 注释的 4 项 Docker 分析、4 项独立对照和 8 项 SIF helper 分析；旧盘保持停用且原记录保留。默认 BioPack 运行时已指向新环境，本轮仅迁入所需镜像。[当前使用方式和限制](arena-annotation-recovery-20261125.md)。下段保留恢复前准备轮的状态。



2026-11-25 开发续轮：新增 arena 评测资产隔离、参考注释指标和宿主启动失败停止规则；独立 wheel 通过真实输入检查。新轮数据位于 D 盘，容器分析仍被宿主挂载故障阻塞。详见 [scRNA arena 记录](arena-annotation-20261125.md)。本轮 wheel 采用独立路径与校验值，不覆盖下面描述的历史发布包。



本版本提供可安装的网页/CLI Agent、默认及自定义输入输出规范、方法咨询、版本来源检索、适配器生成、容器构建与小数据检查。工程测试与正式论文评测分开记录；目录中的 81 个 profile 不等于 81 个已验证方法。当前目录检查为 40 个初始任务族、21 个扩展任务族、23 个有输入规则的 profile，完整生命周期 validated 数为 0。



## 安装和打开



Windows 安装 Python 3.11+ 后，在解压的源码目录双击 `Install-BioPack.cmd`，成功后双击 `Start-BioPack.cmd`。启动器通过本机 connection.json 打开已认证页面；不要复制或分享连接令牌。默认地址是 `http://127.0.0.1:8765/`。已有服务会复用，任务记录不被清空。



Linux：



```bash

bash scripts/install.sh

bash scripts/start-console.sh

```



也可以只安装 wheel：



```bash

python3 -m venv .venv

.venv/bin/python -m pip install 'biopack_rna_atac-0.8.0-py3-none-any.whl[web,agent,mcp]'

.venv/bin/biopack catalog check

.venv/bin/biopack doctor

.venv/bin/biopack web --open

```



安装控制端依赖和构建方法环境通常需要联网；交付的方法镜像在断网分析时无需安装科学包或调用模型。`doctor` 检查命令及服务可用性，不代表科学分析或模型登录已通过。



## 模型与容器后端



网页“大模型 API”可选择已有 Codex 登录或 OpenAI-compatible API。密钥保留在控制端；配置示例使用环境变量，不带凭据。开发验证使用 gpt-6-astra。实际可用模型取决于用户账户。



目标为 Linux amd64 CPU。控制端需要能访问 Docker daemon；转换 SIF 需要原生 SingularityCE/Apptainer 或明确配置的转换 helper。GPU 等其他条件必须逐方法验证。安装这些宿主服务与生成的分析容器内程序是两层；分析容器不需要 root。



单独交付的 `images/` 中包含构建基础镜像及校验索引。第一次使用先执行 `python scripts/load-release-images.py --index /path/to/images/image-index.json`；它检查归档校验值、加载镜像并恢复默认构建标签。已有正确镜像会跳过加载。也可联网运行 `biopack build --output artifacts/base-build` 自行构建基础镜像；默认 Dockerfile 的依赖版本需要仍可从上游获取，构建失败必须按日志处理。



Windows 可使用 Docker Desktop，也可使用独立 WSL 后端。WSL 可选配置放在 `~/.biopack/runtime.json`，或由环境变量 `BIOPACK_RUNTIME_CONFIG` 指定：



```json

{"wsl_distribution":"BioPack-Runtime","storage_path":"D:\\BioPack\\runtime"}

```



所选发行版中需有 `biopack` 非 root 用户，且可调用 Docker 和 SIF 运行时。`runtimes/setup-linux-runtime.sh` 用于专门的 Ubuntu 24.04 构建主机初始化；不要在不明系统上直接执行。Docker 只通过本地 Unix socket 使用，没有开启无认证 TCP 端口。Windows 路径转换为 WSL 的 `/mnt/<drive>/...`，不支持 UNC 输入。



本机恢复过程创建了新的独立发行版，未修改历史故障 Docker 磁盘。机器特有目录和旧任务状态不放入可移植源码包。原生 SIF 的网络命名空间及资源控制受目标主机配置影响，失败时不会静默去除限制；实际状态见本次验收记录。



## 推荐使用过程



1. 先在“方法顾问”描述数据模态、格式、分析目标和设备条件；建议与已验证镜像分开展示。

2. 在“封装方法”提交论文/仓库，选择主流用法和目标环境。默认根据全部目录匹配，也可设置自己的输入输出字段。

3. 提供对应小数据请求。系统记录实际层、尺度、身份及版本检查；有缺失资产或不兼容输入时返回具体缺口。

4. 查看来源、版本、主流用法、环境计划、构建日志和每项测试结果。相同来源且安装条件相容的用法尝试共享一张镜像；冲突时保留理由并单独构建。

5. 在方法库使用标签切换用法，下载使用文档、请求示例、Docker 归档和 SIF。个人标签、收藏和备注不改变科学验证状态。



CLI 示例：



```bash

biopack package --sources sources.yaml --config agent.config.example.yaml --output artifacts/new-job

biopack run --bundle artifacts/new-job/methods/USAGE/bundle.json --request job.json --runtime docker --output results/run-1

biopack run --bundle artifacts/new-job/methods/USAGE/bundle.json --request job.json --runtime singularity --output results/run-2

```



同一接口更换方法时，请求及输入保持不变，只更换 `--bundle` 或外部 `--tool`。不同输入前提的 profile 不能硬凑成可替换方法。多用法镜像由宿主选择能力；镜像内统一提供 `biotool describe --json`、`validate`、`run`。



## 离线交付与复核



每个用法的 bundle 包含 `bundle.json`、`interface.json`、`run.py`、镜像归档、声明资产和校验值。目标机仅需 Python 3.11+ 标准库及所选容器运行时：



```bash

python3 run.py --request /data/job.json --output /results/example --runtime docker

python3 run.py --request /data/job.json --output /results/example-sif --runtime singularity

```



同一个共享镜像的多个用法保存独立 bundle 与测试记录；支持硬链接的本地磁盘只保存一份归档内容。跨文件系统复制或分别下载会形成额外副本，不能据此宣称始终物理去重。



结果包括核心产物、`result.json`、`provenance.json` 和日志。分别核查输入输出合格、原方法比较、镜像构建及每个运行时；SIF 文件存在不等于 SIF 执行通过。全量目录和多场景科学实验尚未全部完成；正式论文工作按 `docs/manuscript-outline.md` 继续。



## 工程检查



```bash

biopack catalog check

python -m pytest -q

biopack doctor --output doctor.json

python scripts/make-release.py --output /path/to/new-release

```



`artifacts/engineering-release-acceptance.json` 是本次交付索引；历史 acceptance 和失败记录保留。源码包不包含个人模型凭据、connection.json、任务数据库、Python 虚拟环境或完整历史镜像。许可证和公开仓库地址需由项目所有者确定，当前是本地工程交付。





## 本次已交付案例和恢复记录



`release/methods/scanpy-1.11.2/` 和 `release/methods/scanpy-1.9.1/` 是本次实际交付的共享镜像示例。早期基础 QC 镜像的四次通过记录保留在验收索引中，避免把旧适配器计作新自动接入。



本次新生成的 Scanpy 1.9.1 和 1.11.2 共享镜像各自包含 QC 和归一化，八次 Docker 分析通过。导出曾受 WSL ext4 I/O 错误阻塞；备份并修复本次创建的发行版后，两个 Docker 归档和原生 SIF 均已完成，八次 SIF 分析、八次独立原方法比较及修复后的离线启动器检查通过。原故障 Docker Desktop 磁盘未改动。文件系统故障的底层原因没有被独立证明，备份与失败日志保留。可参考 [Microsoft 的 WSL 磁盘恢复说明](https://learn.microsoft.com/en-us/windows/wsl/disk-space#how-to-repair-a-vhd-mounting-error)，不要对正在使用或身份不明的磁盘运行修复。



以后使用本版新建的共享镜像任务会在导出前保存校验值绑定的交付记录；保持 Agent、配置和规范不变，原命令添加 `--resume` 可继续交付。对于本次较早、尚无此记录的开发任务，提供显式恢复脚本，检查已通过测试的固定镜像和构建上下文，不再生成算法；恢复记录写入新目录，原失败状态保留：



```bash

python scripts/recover-shared-delivery.py --job /path/to/old-job --config /path/to/agent.yaml --output /path/to/new-recovery

python evaluation/verify_shared_release.py --job /path/to/new-recovery --data /path/to/accepted-data --output /path/to/new-checks

```



该手动恢复步骤不能计入全自动封装成功率。控制端无需依赖这台 Windows 工作站，可在健康的 Linux Docker/Singularity 主机安装同一源码或 wheel。





共享镜像的推荐交付位于 `release/methods/scanpy-1.11.2/` 和 `release/methods/scanpy-1.9.1/`。每个版本只有一份 Docker 归档和一份 SIF；使用不同 bundle 选择主要用法：



```bash

cd methods/scanpy-1.11.2

python3 run.py --bundle qc.bundle.json --request data/qc-a.json --runtime docker --output results/qc

python3 run.py --bundle normalize.bundle.json --request data/normalize-a.json --runtime singularity --output results/normalized

```



本次同一请求在两个 Scanpy 版本间保持不变，但它们属于同一算法的软件版本，不能算两种不同方法的替换实验。网页版也已完成方法库选用法 → 原样 PBMC 请求 → 排队运行 → 结果通过的实际操作。SIF 和参考比较的证据与每个用法绑定，原始失败不被覆盖。
