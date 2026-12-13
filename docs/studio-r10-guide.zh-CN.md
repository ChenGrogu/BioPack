# BioPack Web R10.5 使用说明

2026 年 12 月 13 日 · 0.8.5.dev26 · 本地工程候选版

R10 沿用镜像封装、方案建议、镜像库、数据转换四个入口。在左栏点「运行位置」选择工作区，在「模型设置」选择账号。英文界面可点左下角「中文」。

## 从旧版打开

完整解压 `BioPack-Web-r10.5.zip`，保留同目录的 `Web.dat`、`.whl`、`cpython-*.tar.gz` 和脚本。若旧版占用同一工作区，等待任务结束后用旧版的 `Stop-BioPack.cmd` 停止空闲服务，再双击新版 `Start-BioPack.cmd`。保留原数据目录。R10 没有自动迁移旧任务，也没有改写原镜像。

Windows 包内含 Python 与 Git。源码或独立 wheel 用户安装时需要 Python 3.11+ 和 Web、Agent 依赖。下面的 PowerShell 示例在交付目录运行，使用独立环境和独立工作区。

```powershell
python -m venv .venv-r10
.\.venv-r10\Scripts\python.exe -m pip install ".\biopack_rna_atac-0.8.5.dev26-py3-none-any.whl[web,agent]"
$env:BIOPACK_DEPLOY_WHEEL = (Resolve-Path .\biopack_rna_atac-0.8.5.dev26-py3-none-any.whl).Path
.\.venv-r10\Scripts\biopack.exe catalog check
.\.venv-r10\Scripts\python.exe -m biopack.desktop_service --data-dir "$env:LOCALAPPDATA\BioPack-R10"
```

独立服务的地址和令牌在该目录的 `connection.json`，仅供本人连接。Windows 便携包用启动器自动连接。

## 本机路径

点击「运行位置 → 本机」，填写空目录或先前从这个入口创建的目录，例如 `D:\BioPackData\ProjectA`。选择「使用此目录」后页面会重新载入。切换前先保存尚未提交的编辑。点「使用默认目录」再确认可返回启动时的工作区。

| 位置 | 作用 |
|---|---|
| `state/uploads` | 上传的论文、请求和数据 |
| `state/jobs/<任务编号>/output` | 任务结果、封装输出和交付的镜像归档 |
| `state` | 项目、任务记录、转换和独立的模型设置 |
| `bundles.json` 和 `environments.sqlite3` | 工作区的方法和环境登记 |
| `runtime.json` | 该工作区的运行时配置 |

表中路径相对于新建工作区目录。旧版默认目录沿用原布局。新工作区从空记录开始。旧工作区里正在执行的任务仍归原工作区。新目录不继承其他工作区的 WSL 发行版和模型密钥。已运行的 WSL Docker 可按 [R9 说明](studio-r9-guide.zh-CN.md)单独设置。Docker 镜像层由该机器的 Docker 引擎管理，浏览器另存文件的位置由浏览器管理。

## 远程 Linux

首次部署请先看[远程 Linux 服务器部署指南](linux-deployment-r10.zh-CN.md)，内含服务器环境检查、工作台自动配置、Linux 独立安装和 SSH 端口转发步骤。

1. 先在本机 OpenSSH 中核实服务器主机指纹，确认它已在 `known_hosts` 中。填写 `用户名@主机名` 或 SSH 别名，端口单独填写，默认 22。密码留空时沿用密钥登录。也可以填当前服务器账号的 SSH 密码，支持直连和标准密码认证，需新版 OpenSSH 支持 `SSH_ASKPASS_REQUIRE=force`。不支持用此框输入私钥口令、跳板机密码或交互式多因素验证码。服务器需允许使用命令和本地端口转发。BioPack 会分别为初始化和隧道认证，不保存密码。断开后需重新填写。密码只应输入可信设备上的本机工作台，若浏览器询问是否保存，建议选择不保存。
2. 服务器需有 Git、当前用户可用的本机 Linux Docker 引擎、足够磁盘空间及软件下载网络。若找不到可用的 Python 3.11+ 和 venv，工作台会在 x86_64 Linux（glibc）上自动准备独立 Python，存放在远程用户的 `~/.biopack-python`。建议用普通用户。请在「远程服务器」填写新的绝对目录，例如 `/home/lin/biopack-a`。已有空目录需要当前用户所有且权限为 0700。路径不经过符号链接。
3. 点击「连接并配置」。首次连接会通过 SSH 传送本版程序 wheel、建立独立 Python 环境并安装依赖，检查 Docker，启动仅监听远端回环地址的 BioPack 服务。优先使用已有的 `biopack/core:0.1.0`。如缺失，会在服务器后台从随包资源构建带独立标签的基础镜像，可能消耗网络、存储和计算资源。无需 sudo，不更改系统服务或防火墙。基础镜像就绪前，标准接口封装暂不可用。
4. 左栏显示服务器名后，页面的项目、模型调用、文件、镜像库、测试、转换和结果均由该服务器处理。页面上传会把选中的文件发到该服务器。点击下载会从服务器工作区经 SSH 传回浏览器。不会把本机历史镜像、数据、密钥或 CLI 登录复制到服务器。
5. 断线后点击「运行位置」，用相同服务器、端口、目录和同一版 wheel 重连。SSH 隧道关闭后，远端服务与队列独立运行，能否持续运行取决于服务器会话策略。重连后先查原任务，避免重复提交。切回本机会关闭当前远程隧道，其他使用同一隧道的页面也需重连。服务重启后需要手动确认远程连接。

安装记录保存在远端工作区的 `.biopack-remote` 下。基础镜像失败时，可查看其中的 `core-*.log`，修好环境后点「重试当前服务器的基础镜像」。不同 wheel 不会覆盖已有远端安装。更换版本时请另选目录。此版不自动安装 Docker、系统软件、GPU 驱动、SIF 工具或调度器。数据转换需另备相符的组件，远端应在启动前放到工作区的 `conversion-component` 目录。

## 模型与用量

API Key、Codex CLI 和 WorkBuddy Code CLI 均在选定的运行机器上使用。WorkBuddy 先在对应机器上执行 `codebuddy` 并登录与订阅相同的账号，再从「模型设置」选择 WorkBuddy Code CLI，点击「检查 CLI」后保存。「检查 CLI」只核对命令和功能参数，不发送模型请求。另点「试用一次（消耗积分）」才会用当前选定的模型发送固定测试内容，核对响应及当次积分。实际扣减由腾讯按账号权限和资源包规则处理。[WorkBuddy 安装和用量说明](workbuddy.zh-CN.md)

仅向信任的服务器提交数据或密钥。在远程模式手动测试或保存 API Key 会将该密钥经 SSH 发给服务器。Linux 保存凭据使用当前用户专有的文件权限。不要共享工作区、连接文件或模型配置。

## 数据转换

选中已上传的文件，点「检查选定文件」，确认矩阵方向、层和输出格式后点「转换数据」。文件通过检查后才开放下载。R10.1 将临时容器清理与文件校验分开。如果提示未能确认清理，请在当前运行机器检查 Docker，避免重复提交已完成的任务。旧版失败任务保留原状态，需要另行提交新任务。

## 工具超市与基础镜像

1. 打开「镜像库」→「基础镜像」。空工作区会先显示这页。内置 83 个公开仓库的 92 个版本，其中 79 个 CPU 版和 13 个 GPU 版。清单来自 12 月 11 日这批工具的 Docker Hub 发布记录，8 个暂缓项没有列入。浏览、搜索、筛选时无需访问镜像站。点名称可查看标签、发布摘要和使用说明。
2. 打开「下载设置」，填写运行机器上的绝对目录，例如 Windows 的 `D:\BioPack\images` 或 Linux 的 `/data/lin/images`。留空使用当前工作区下的 `images`。保存后可创建目录，不会搬移已有文件。SSH 模式使用服务器上的路径、网络和 Docker，断线后请重连原工作区检查状态。
3. 默认直连 Docker Hub。直连不畅时，可自行选择 [dockerproxy.net](https://dockerproxy.net/docs) 或 [docker.1panel.live](https://1panel-dev.github.io/docs/v2/user_manual/containers/setting/)，也可输入自有公共 HTTPS 仓库前缀，例如 `mirror.example.org/dockerhub`。只需填写域名、可选端口和命名空间，无需填写 `/v2/`、仓库名、用户名或令牌。站点会看到请求的镜像名，速度和可用性随网络变化。仅对本工作区的基础镜像下载生效，不修改 Docker 配置。
4. 找到需要的版本并点「拉取」。列表大小按 Linux/amd64 配置和去重压缩层计算，实际归档略大。最多同时下载两个镜像。可取消或失败后重试，重试会重新下载。BioPack 会逐项核对发布索引、子清单、配置和镜像层的 SHA256，成功后才生成固定命名的 `.oci.tar` 文件。同名文件不会被覆盖。
5. 下载不需要运行 Docker。需要使用时点「导入 Docker」，BioPack 会复核归档并检查目标标签。导入还会使用 Docker 引擎自己的存储空间。下载不会自动运行分析、安装显卡驱动或获取标记为另需准备的外部资源。基础镜像只提供软件环境，已登记的方法、示例和验证结果仍在「我的方法」。

### 导入后在「我的方法」查看

成功导入 Docker 后，可点「查看方法」打开对应条目，或切换到「我的方法」搜索软件名。条目显示设备、镜像标签和使用说明，点击「复制镜像名」可取用完整标签。同一上游的 CPU 和 GPU 版本合并展示，已有工作流和示例照常保留。只下载归档或导入失败不会新增方法。

记录随工作区保存。继续使用原本机工作区时，R10.3 已成功导入的这批镜像也会显示。改下载目录不会移除以前的导入记录。此处显示的是 BioPack 的导入记录，不扫描 Docker 中手工导入的其他镜像。若在 Docker 中手动移除了镜像，记录仍会保留，可从原目录的归档重新导入。

## 实际运行与下载

在「镜像库」展开方法，选择具体版本和工作流。带已登记示例的版本可点「运行示例」，使用当前机器的 Docker 队列。可以取消，完成后可下载结果、运行记录及有关数据。若引擎缺少相应镜像，已有交付包会先检查 Docker 归档校验值，再在该机器加载。切换到其他服务器后，界面只展示该服务器工作区已登记的内容。

有完整方法包时，可在远端终端将它登记到指定工作区。以创建远程工作区的用户运行，替换下方两处实际路径。请保留完整方法包及其归档，不要移动已登记的目录。

```bash
cd /home/lin/biopack-a
install_dir=$(python3 -c 'import json; print(json.load(open(".biopack-remote/installed.json"))["dir"])')
BIOPACK_BUNDLE_REGISTRY="$PWD/bundles.json" BIOPACK_ENVIRONMENT_REGISTRY="$PWD/environments.sqlite3" \
  ".biopack-remote/$install_dir/env/bin/biopack" tools register --bundle /data/method/bundle.json
```

只含 OCI 的安装记录、464 条方法目录、精选镜像和通过工作流验证的方法分别管理。R10 程序包没有附带百个镜像或模型权重，也没有新增整套科学验证结论。
