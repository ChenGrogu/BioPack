# BioPack Web R10.9 使用说明

0.8.5.dev30 · 预发布版

R10.9 的左栏包括镜像封装、封装记录、方案建议、镜像库和数据转换。在左栏点「运行位置」选择工作区，在「模型设置」选择账号。英文界面可点左下角「中文」。

## 启动工作台

完整解压 `BioPack-Web-r10.9.zip`，保留同目录的 `Web.dat`、`.whl`、`cpython-*.tar.gz` 和脚本。若旧版占用同一工作区，等待任务结束后用旧版的 `Stop-BioPack.cmd` 停止空闲服务，再双击新版 `Start-BioPack.cmd`。保留原数据目录。

Windows 包内含 Python 与 Git。源码或独立 wheel 用户安装时需要 Python 3.11+ 和 Web、Agent 依赖。下面的 PowerShell 示例在交付目录运行，使用独立环境和独立工作区。

```powershell
python -m venv .venv-r10
.\.venv-r10\Scripts\python.exe -m pip install ".\biopack_rna_atac-0.8.5.dev30-py3-none-any.whl[web,agent]"
$env:BIOPACK_DEPLOY_WHEEL = (Resolve-Path .\biopack_rna_atac-0.8.5.dev30-py3-none-any.whl).Path
.\.venv-r10\Scripts\biopack.exe catalog check
.\.venv-r10\Scripts\python.exe -m biopack.desktop_service --data-dir "$env:LOCALAPPDATA\BioPack-R10"
```

独立服务的地址和令牌在该目录的 `connection.json`，仅供本人连接。Windows 便携包用启动器自动连接。

## 选择镜像格式

打开「镜像封装」，添加源码仓库或论文，选定「封装方式」和「镜像格式」，再点击「构建并验证」。标准接口模式按请求执行数据检查，原软件环境模式只检查安装和入口。

| 镜像格式 | 构建流程 | 交付文件 |
| --- | --- | --- |
| 仅 SIF · 直接构建 | 由 Apptainer 或 SingularityCE 从基础镜像和源码构建，跳过 Docker 引擎和 Docker 归档 | `image.sif`、`Apptainer.def` |
| 仅 Docker | 构建并导出 Docker 镜像，跳过 SIF 转换 | `image.docker.tar`、`Dockerfile` |
| Docker + SIF | 先构建 Docker，再将归档转换为 SIF | 两种构建文件及成功生成的镜像 |

**仅 SIF** 需要 Linux 环境、Apptainer 或 SingularityCE、无特权构建权限和可访问的镜像仓库及依赖源。定义文件中的 `Bootstrap: docker` 表示直接读取 OCI 仓库，无需 Docker 服务。使用远程服务器时，在「运行位置」勾选「仅使用 SIF（无需 Docker）」，选择新工作区再连接。Windows 本机需事先配置有可用运行时的 WSL；也可直接使用 Linux 服务器。仅 SIF 工作区不支持依赖 Docker 的操作。原生执行还需要运行环境支持隔离网络和请求的资源限制。

**重新构建**　在「封装记录」打开对应任务，或从「镜像库」打开对应版本。下载 `build-context.zip`，解压至新文件夹并查看 `BUILD.txt`。构建文件需要配套的 `context/` 目录。仅 SIF 模式可在解压目录运行 `apptainer build --fakeroot image.sif Apptainer.def`。双格式模式需要先将对应的 `image.docker.tar` 放在定义文件旁。Dockerfile 引用原始基础镜像的固定本地标签，需按说明恢复同一镜像并核对 ID。构建上下文包含所用源码，分享前请核对授权和数据范围。

命令行可在 agent.yaml 顶层设置 `image_format: sif`、`image_format: docker` 或 `image_format: both`。默认使用双格式。

## 本机路径

点击「运行位置 → 本机」，填写空目录或先前从这个入口创建的目录，例如 `D:\BioPackData\ProjectA`。选择「使用此目录」后页面会重新载入。切换前先保存尚未提交的编辑。点「使用默认目录」再确认可返回启动时的工作区。

| 位置 | 作用 |
|---|---|
| `state/uploads` | 上传的论文、请求和数据 |
| `state/jobs/<任务编号>/output` | 任务结果、封装输出和交付的镜像归档 |
| `state` | 项目、任务记录、转换和独立的模型设置 |
| `bundles.json` 和 `environments.sqlite3` | 工作区的方法和环境登记 |
| `runtime.json` | 该工作区的运行时配置 |

表中路径相对于新建工作区目录。旧版默认目录沿用原布局。新工作区从空记录开始。旧工作区里正在执行的任务仍归原工作区。新目录不继承其他工作区的 WSL 发行版和模型密钥。已运行的 WSL Docker 可按 [Docker 与 SIF 设置](#docker-与-sif)单独设置。Docker 镜像层由该机器的 Docker 引擎管理，浏览器另存文件的位置由浏览器管理。

## 远程 Linux

首次部署请先看[远程 Linux 服务器部署指南](linux-deployment-r10.zh-CN.md)，内含服务器环境检查、工作台自动配置、Linux 独立安装和 SSH 端口转发步骤。

1. 先在本机 OpenSSH 中核实服务器主机指纹，确认它已在 `known_hosts` 中。填写 `用户名@主机名` 或 SSH 别名，端口单独填写，默认 22。密码留空时沿用密钥登录。也可以填当前服务器账号的 SSH 密码，支持直连和标准密码认证，需新版 OpenSSH 支持 `SSH_ASKPASS_REQUIRE=force`。不支持用此框输入私钥口令、跳板机密码或交互式多因素验证码。服务器需允许使用命令和本地端口转发。BioPack 会分别为初始化和隧道认证，不保存密码。断开后需重新填写。密码只应输入可信设备上的本机工作台，若浏览器询问是否保存，建议选择不保存。
2. Docker 模式下，服务器需有 Git、当前用户可用的本机 Linux Docker 引擎、足够磁盘空间。完整版请保留 offline.json、linux-wheels.zip 和 linux-core.tar。工作台会在 x86_64 Linux（glibc）上自动准备独立 Python，存放在远程用户的 `~/.biopack-python`。建议用普通用户。请在「远程服务器」填写新的绝对目录，例如 `/home/lin/biopack-a`。已有空目录需要当前用户所有且权限为 0700。路径不经过符号链接。
3. 点击「连接并配置」。首次连接会通过 SSH 传送本版程序 wheel、建立独立 Python 环境并安装依赖，按所选模式检测运行时，启动仅监听远端回环地址的 BioPack 服务。完整版按摘要复用或导入本版离线核心镜像。精简部署在缺少基础镜像时需要联网构建。无需 sudo，不更改系统服务或防火墙。基础镜像就绪前，标准接口封装暂不可用。
4. 左栏显示服务器名后，页面的项目、文件、镜像库、测试、转换和结果均由该服务器处理。页面上传会把选中的文件发到该服务器。点击下载会从服务器工作区经 SSH 传回浏览器。不会把本机历史镜像、数据、密钥或 CLI 登录复制到服务器。
5. 断线后点击「运行位置」，用相同服务器、端口、目录和同一版 wheel 重连。SSH 隧道关闭后，远端服务与队列独立运行，能否持续运行取决于服务器会话策略。重连后先查原任务，避免重复提交。切回本机会关闭当前远程隧道，其他使用同一隧道的页面也需重连。服务重启后需要手动确认远程连接。

安装记录保存在远端工作区的 `.biopack-remote` 下。基础镜像失败时，可查看其中的 `core-*.log`，修好环境后点「重试当前服务器的基础镜像」。不同 wheel 不会覆盖已有远端安装。更换版本时请另选目录。此版不自动安装 Docker、系统软件、GPU 驱动、SIF 工具或调度器。数据转换需另备相符的组件，远端应在启动前放到工作区的 `conversion-component` 目录。

## 封装记录

1. 在左栏打开「封装记录」。按项目名称、论文或仓库名称、封装目标搜索。可按「进行中」筛选有活动任务的项目，或按「需关注」筛选最近一次失败、受阻、未受理、部分完成或中断的项目。
2. 点击项目，按时间选择一次标准接口封装或原软件环境构建。简报列出可用的阶段事件、响应次数和错误摘要。运行中的记录自动刷新。没有提交过封装的项目显示为草稿。
3. 在「镜像下载」选择 Docker 归档或 SIF。已经收录的版本和镜像库使用同一份文件，点击「在镜像库查看」定位对应版本。原软件环境和未收录的交付从对应任务的原始文件下载。浏览器保存位置由浏览器设置控制。
4. 「重命名」只修改项目标题。「继续封装」回到该项目的材料和封装设置，不会自动提交任务。

记录按工作区隔离。保留原目录即可保留原项目记录。新建工作区不会自动合并其他工作区的数据库。独立命令行任务和单独下载的基础镜像不属于项目封装历史。

## 本机基础镜像

使用完整包在本机构建 Docker 镜像时，请确保 Docker 的 Linux 引擎已运行。保留安装包中的 `linux-core.tar` 和 `offline.json`。提交封装时，工作台会检查随包镜像的标识，缺失时先核对文件摘要、标签及镜像标识再导入。无需手动创建 `biopack/core:0.1.0`。若同名标签指向其他镜像，工作台会停止此次提交。使用原版完整安装包排查，不要覆盖其他任务的镜像。原失败任务保留，请新建一次封装。

## 模型与用量

Windows 用户可以选择 **Codex Desktop**。工作台会通过当前用户安装的 OpenAI.Codex 包查找桌面客户端内置引擎。无需单独安装 CLI。检测不调用模型，不确认登录或额度。执行时使用本机登录和内置引擎的默认模型，或填写指定模型。不会在已打开的对话中发送消息。

要在服务器跑容器、在本机调用模型，请先在「运行位置」连接可信的 SSH 工作区，再选择 Codex Desktop 并保存。保存意味着允许该工作区使用本机模型额度。提示词、所需来源材料和输出格式会经现有 SSH 隧道发到本机并交给模型服务，JSON 结果和用量返回服务器。不要发送未经授权的数据。服务器保留任务记录，本机登录凭据不转发。

请保持本机服务和 SSH 在线。重连后需要再次保存以启用回传。选择其他服务并保存，或断开该连接，可停用后续回传。中断时已开始的调用仍可能消耗额度，工作台不会自动重发。每次只处理一个模型请求，请求和返回各限 16 MiB，排队计入超时时间。


API Key、Codex CLI 和 WorkBuddy Code CLI 均在选定的运行机器上使用。WorkBuddy 先在对应机器上执行 `codebuddy` 并登录与订阅相同的账号，再从「模型设置」选择 WorkBuddy Code CLI，点击「检查 CLI」后保存。「检查 CLI」只核对命令和功能参数，不发送模型请求。另点「试用一次（消耗积分）」才会用当前选定的模型发送固定测试内容，核对响应及当次积分。实际扣减由腾讯按账号权限和资源包规则处理。[WorkBuddy 安装和用量说明](workbuddy.zh-CN.md)

仅向信任的服务器提交数据或密钥。在远程模式手动测试或保存 API Key 会将该密钥经 SSH 发给服务器。Linux 保存凭据使用当前用户专有的文件权限。不要共享工作区、连接文件或模型配置。

## 数据转换

选中已上传的文件，点「检查选定文件」，确认矩阵方向、层和输出格式后点「转换数据」。文件通过检查后才开放下载。如果提示未能确认清理，请在当前运行机器检查 Docker，避免重复提交已完成的任务。旧版失败任务保留原状态，需要另行提交新任务。

## 工具超市与基础镜像

1. 打开「镜像库」→「基础镜像」。空工作区会先显示这页。内置 83 个公开仓库的 92 个版本，其中 79 个 CPU 版和 13 个 GPU 版。浏览、搜索、筛选时无需访问镜像站。点名称可查看标签、发布摘要和使用说明。
2. 打开「下载设置」，填写运行机器上的绝对目录，例如 Windows 的 `D:\BioPack\images` 或 Linux 的 `/data/lin/images`。留空使用当前工作区下的 `images`。保存后可创建目录，不会搬移已有文件。SSH 模式使用服务器上的路径、网络和 Docker，断线后请重连原工作区检查状态。
3. 默认直连 Docker Hub。直连不畅时，可自行选择 [dockerproxy.net](https://dockerproxy.net/docs) 或 [docker.1panel.live](https://1panel-dev.github.io/docs/v2/user_manual/containers/setting/)，也可输入自有公共 HTTPS 仓库前缀，例如 `mirror.example.org/dockerhub`。只需填写域名、可选端口和命名空间，无需填写 `/v2/`、仓库名、用户名或令牌。站点会看到请求的镜像名，速度和可用性随网络变化。仅对本工作区的基础镜像下载生效，不修改 Docker 配置。
4. 找到需要的版本并点「拉取」。列表大小按 Linux/amd64 配置和去重压缩层计算，实际归档略大。最多同时下载两个镜像。可取消或失败后重试，重试会重新下载。BioPack 会逐项核对发布索引、子清单、配置和镜像层的 SHA256，成功后才生成固定命名的 `.oci.tar` 文件。同名文件不会被覆盖。
5. 下载不需要运行 Docker。需要使用时点「导入 Docker」，BioPack 会复核归档并检查目标标签。导入还会使用 Docker 引擎自己的存储空间。下载不会自动运行分析、安装显卡驱动或获取标记为另需准备的外部资源。基础镜像只提供软件环境，已登记的方法、示例和验证结果仍在「我的方法」。

### 导入后在「我的方法」查看

成功导入 Docker 后，可点「查看方法」打开对应条目，或切换到「我的方法」搜索软件名。条目显示设备、镜像标签和使用说明，点击「复制镜像名」可取用完整标签。同一上游的 CPU 和 GPU 版本合并展示，已有工作流和示例照常保留。只下载归档或导入失败不会新增方法。

记录随工作区保存。改下载目录不会移除以前的导入记录。此处显示的是 BioPack 的导入记录，不扫描 Docker 中手工导入的其他镜像。若在 Docker 中手动移除了镜像，记录仍会保留，可从原目录的归档重新导入。

## 实际运行与下载

在「镜像库」展开方法，选择具体版本和工作流。带已登记示例的版本可点「运行示例」，使用该版本对应的运行时。可以取消，完成后可下载结果、运行记录及有关数据。若引擎缺少相应镜像，已有交付包会先检查 Docker 归档校验值，再在该机器加载。切换到其他服务器后，界面只展示该服务器工作区已登记的内容。

有完整方法包时，可在远端终端将它登记到指定工作区。以创建远程工作区的用户运行，替换下方两处实际路径。请保留完整方法包及其归档，不要移动已登记的目录。

```bash
cd /home/lin/biopack-a
install_dir=$(python3 -c 'import json; print(json.load(open(".biopack-remote/installed.json"))["dir"])')
BIOPACK_BUNDLE_REGISTRY="$PWD/bundles.json" BIOPACK_ENVIRONMENT_REGISTRY="$PWD/environments.sqlite3" \
  ".biopack-remote/$install_dir/env/bin/biopack" tools register --bundle /data/method/bundle.json
```

## 转换格式与组件安装

1. 上传文件，或选择已经上传的数据。结构检查在独立容器中完成。
2. 选择输出格式、矩阵层、方向、ID 列及数据语义。对混合表格或自定义 R 列表，可描述哪些字段是矩阵、样本信息和特征信息，再点击「智能识别字段映射」。
3. 核对模型建议，确认 counts 的来源、目标层和元数据对应关系，再转换。模型只提出固定模板的字段映射；不会在控制端执行生成的 Python、R 或 shell 代码。
4. 下载结果及转换说明。转换后可将数据摘要带入方案建议。

| 格式 | 当前支持的对象与条件 |
|---|---|
| h5ad | 显式选择 X 或层，保留 ID、匹配层、观测/特征元数据及可支持的数值嵌入 |
| CSV / TSV | 宽矩阵或明确指定列的长表；声明矩阵方向、ID 列及数值/元数据列 |
| RDS / QS | 命名矩阵、标准矩阵与元数据列表、Seurat、SingleCellExperiment；自定义顶层列表需要字段映射 |

QS 指原始 `qs` 格式，不包括 `qs2`。文件扩展名本身不能证明内部对象符合上述结构。未命名矩阵、重复身份、数值尺度冲突和不明确的缺失值会被拒绝。图、任意 `uns`、不同特征空间的 assay 等不能静默丢弃；不支持的组件需要明确处理。转换不做归一化、批次校正或生物学身份推断。BioPack 导出的 R 对象会记录原矩阵及各层的数值存储类型，回转时检查并恢复；没有这种元数据的外部 R 矩阵保留 R 的双精度存储，不根据整数外观猜测原类型。若对象修改后已不符合记录的存储类型，转换会拒绝静默舍入。

CSV 不能单独保存完整的多层对象，因此导出附带元数据 JSON 和 `companion.h5ad`。需要无损恢复完整对象时保留这些配套文件。单独上传 CSV 只能恢复文件中实际包含的信息。

## 共享转换组件与离线方法包

将 `BioPack-Conversion-1.0.1rc2.zip` 解压到 `Start-BioPack.cmd` 同级目录，形成 `conversion-component/`，再启动空闲工作台。组件包含固定的 Python/R 转换程序、Docker 归档、原生 SIF 和 SHA256。也可以通过 `BIOPACK_CONVERSION_COMPONENT` 指向该目录。

新生成的方法交付包附带 `convert.py`、`run-formats.py`、`conversion.json` 和 `CONVERSION.md`。转换在共享且固定版本的组件中执行，科学分析在方法镜像中执行。这样不需要在每个 Python 方法镜像中重复安装 R、Seurat 和 QS。已有镜像不会被后台改写。

在 Linux 上可脱离工作台使用：

```bash
python3 convert.py inspect --input /data/counts.qs --output /results/structure.json --component /opt/biopack/conversion-component
python3 convert.py convert --input /data/counts.qs --spec /data/mapping.json --output /results/converted --component /opt/biopack/conversion-component
python3 run-formats.py --request /data/job.json --formats /data/formats.json --output /results/analysis-01 --component /opt/biopack/conversion-component
```

`formats.json` 明确指定每个接口输入的替代文件、SHA256 和转换规则。转换后的输入仍需通过原接口校验；输出转换保留原始结果。不同任务不因都使用 h5ad 就可以互换。

## Docker 与 SIF

使用已经运行的 Docker Linux 引擎；`Setup-Docker.cmd` 提供 Windows 引导，许可确认由用户完成。独立启动器为每个工作区使用自己的运行时配置，不继承控制端的环境变量。使用已有 WSL Docker 时，在该工作区的 `runtime.json` 写入 `{"wsl_distribution":"实际发行版名称"}`；工作区路径见 `connection.json` 的 `data_dir`。指定已经可用的发行版，不要重启无关发行版。原生 Docker Desktop 无需此字段。若尚未配置可用引擎，数据检查与镜像构建会失败，模型连接成功不能代替 Docker 配置。

SIF 构建需要配置转换器或 Docker helper。在 Linux 目标机器使用 SingularityCE/Apptainer；若该机器限制网络 namespace 或用户 namespace，需按管理员允许的运行方式配置。当前 helper 执行、原生 SIF 文件存在、独立 Linux/HPC 执行分别记录，不能互相替代。
