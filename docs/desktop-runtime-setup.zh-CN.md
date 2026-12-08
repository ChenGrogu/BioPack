# BioPack 桌面版：Docker、SIF 和模型配置

[English](desktop-runtime-setup.md) · [桌面使用说明](desktop-standalone.md)

适用于 **0.8.5.dev20 Windows x64 便携版**。程序已包含 Python、Git 和工作台依赖；Docker、分析镜像、参考数据、SIF helper 和模型账号需要单独准备。以下命令在 PowerShell 执行。

## 1. 安装并启动 Docker

按 [Docker 官方 Windows 安装说明](https://docs.docker.com/desktop/setup/install/windows-install/)检查系统与 WSL 要求，安装并打开 Docker Desktop。使用 **Linux containers**，等待引擎启动。建议使用其 [WSL 2 后端](https://docs.docker.com/desktop/features/wsl/)；从 Windows 调用 Docker 时，不必另外安装 Ubuntu。

打开新的 PowerShell：

```powershell
docker version
docker info --format '{{.OSType}}'
docker context show
```

第一条必须同时显示 Client 和 Server，第二条应为 `linux`。只有客户端版本不代表引擎可用。存在多个 Docker context 时，先确认使用哪个本地引擎；不同引擎的镜像不共享。不要开放无认证的 Docker TCP 端口。

如果安装 Docker 时 BioPack 已经启动，等待任务结束，使用 **BioPack → Stop local service and exit / 停止本地服务并退出**，再重新打开。仅关闭窗口会保留后台，不能更新后台继承的 PATH。

## 2. 数据目录与 Docker 连接

完整解压便携 ZIP，在解压目录执行：

```powershell
.\BioPack.exe --data-dir "D:\BioPack-Desktop-Data"
```

以后保持这个参数，或建立相同命令的快捷方式。不指定时使用 `%LOCALAPPDATA%\BioPack`。菜单 **BioPack → Open data folder / 打开数据目录** 可找到当前本地工作台。其 `runtime.json` 控制运行时连接；Windows Docker Desktop 使用：

```json
{"wsl_distribution": ""}
```

没有这个文件时默认也是空值。它表示调用 Windows 上的 Docker CLI，Docker Desktop 内部仍可采用 WSL 2。**不要填写 `docker-desktop`**。已有配置先确认用途，停止空闲后台后再修改。

下面仅在文件不存在时创建默认配置，并让当前 PowerShell 内的 CLI 使用同一个工作台：

```powershell
$dataDir = 'D:\BioPack-Desktop-Data'
New-Item -ItemType Directory -Force -Path $dataDir | Out-Null
$runtimeFile = Join-Path $dataDir 'runtime.json'
if (-not (Test-Path -LiteralPath $runtimeFile)) {
    [IO.File]::WriteAllText($runtimeFile, '{"wsl_distribution":""}', [Text.UTF8Encoding]::new($false))
}
$env:BIOPACK_RUNTIME_CONFIG = $runtimeFile
Remove-Item Env:BIOPACK_WSL_DISTRO -ErrorAction SilentlyContinue
$env:BIOPACK_ENVIRONMENT_REGISTRY = Join-Path $dataDir 'environments.sqlite3'
$env:BIOPACK_BUNDLE_REGISTRY = Join-Path $dataDir 'bundles.json'
$env:BIOPACK_KNOWLEDGE_DIR = Join-Path $dataDir 'knowledge'
.\BioPack-CLI.cmd doctor --output (Join-Path $dataDir 'doctor.json')
```

检查输出里的 `backend` 和 `runtimes.docker.status`。没有原生 Apptainer/Singularity 时，整体状态可以是 `partial`，同时 Docker 项为 `passed`。doctor 不检查 helper 镜像，也不代表分析已通过。CLI 不自动继承桌面目录；未设置以上环境变量时会使用 `~/.biopack` 等自身默认路径。连接旧服务时，使用的是旧服务自己的配置。

**BioPack 数据目录与 Docker 镜像存储目录是两处配置。** `--data-dir` 不会搬移 Docker 镜像。镜像磁盘的位置和资源限制应按所用后端在 Docker Desktop 中设置，参见 [Docker 官方设置说明](https://docs.docker.com/desktop/settings-and-maintenance/settings/)。不要直接搬移正在挂载的 Docker/WSL 虚拟磁盘。输入、镜像导出和参考资产放在空间充足、连接稳定的磁盘；CPU、内存按实际方法和数据规模配置，容器请求仍受 Docker/WSL 虚拟机上限约束。

## 3. 首次准备基础镜像

在便携包目录、上述同一个 PowerShell 会话内执行：

```powershell
.\BioPack-CLI.cmd build --output 'D:\BioPack-Desktop-Data\setup\core-build-01'
docker image inspect biopack/core:0.1.0 --format '{{.Id}}'
```

该步骤按内置配方联网构建基础环境，输出 `build.log` 和 `images.json`，耗时会明显超过打开工作台。每次尝试使用新输出目录。检查 `images.json` 的 `oci.status`；没有 SIF 转换器时，`sif` 可以单独记录为 `blocked`。基础环境构建不等于某篇论文或方法已验证。

工作台默认使用 **`biopack/core:0.1.0`**，其中 `0.1.0` 是基础配方标签，不是桌面程序版本。显式 Agent 配置中的 `base_image` 应与实际构建的标签一致；桌面附带的 `resources/desktop-agent.api.example.yaml` 已使用这个标签。不要直接沿用旧示例中的其他标签而假定镜像已经存在。执行时记录的是实际 image ID。

## 4. 连接模型与开始封装

进入 **Tools → Model API**。选择兼容 API 模式，填写服务商的 Base URL、准确模型 ID 和自己的密钥，保存并测试连接。也可以使用支持对应 API 的本地模型服务。选择 **Codex CLI** 模式时，需要另行安装并登录 Codex CLI；桌面包未内置它。

密钥和 `connection.json` 只保存在控制端，不要放进源码目录、Docker 构建上下文或导出方法包。新建项目后导入 PDF、仓库及版本、数据，说明所需功能，确认模型建议后由用户启动任务。来源下载、模型调用和首次构建通常需要网络；分析执行与结果检查另有记录。

## 5. 需要 SIF 时再配置 helper

仅使用 Docker 可以跳过本节。Windows 不直接运行 Linux SIF；可以在本机使用 Docker helper，或把完整方法包转移到安装了 Apptainer/SingularityCE 的 Linux/HPC。

便携包的 `resources/runtime-helpers/` 包含构建配方。下载官方 **Linux amd64** 安装包，分别放到指定路径：

| 目标文件 | 官方版本 | 必须匹配的 SHA256 |
|---|---|---|
| `resources/runtime-helpers/sif-builder/apptainer.deb` | [Apptainer 1.5.5](https://github.com/apptainer/apptainer/releases/tag/v1.5.5) | `82a6e5ead21d3e19de522a9e0bbeb59958323e316dc9d019a128b0cc8e99d863` |
| `resources/runtime-helpers/singularity-helper/singularity.deb` | [SingularityCE 4.6.0](https://github.com/sylabs/singularity/releases/tag/v4.6.0) | `94971e1f2979d77927cc9a098362ee38aad8dc338cb6da51413d545b1bed15aa` |

用 `Get-FileHash -Algorithm SHA256 <文件>` 检查下载内容，不要绕过不匹配。按顺序构建：

```powershell
docker build -t biopack/sif-builder:1.5.5 resources/runtime-helpers/sif-builder
docker build -t biopack/singularity-helper:4.6.0 resources/runtime-helpers/singularity-helper
docker run --rm biopack/sif-builder:1.5.5 --version
docker run --rm biopack/singularity-helper:4.6.0 --version
```

第二个镜像依赖第一个。默认转换器为 `biopack/sif-builder:1.5.5`，工作台的 SingularityCE helper 使用 `biopack/singularity-helper:4.6.0`。转换成功、helper 实际分析、Linux/HPC 原生分析是不同验收项，`--version` 只检查安装。SingularityCE helper 的配方使用官方二进制解包及非 FUSE 路径，详细限制写在 Dockerfile 中。

已有合格导出包后，应优先使用包内生成的启动器和说明。以下是控制端 helper 调用格式，需替换为实际方法包和已验证的请求：

```powershell
.\BioPack-CLI.cmd run --bundle 'D:\BioPack-methods\METHOD\bundle.json' --request 'D:\BioPack-inputs\job.json' --runtime singularity --runtime-helper biopack/singularity-helper:4.6.0 --output 'D:\BioPack-results\METHOD-attempt-01'
```

Linux/HPC 使用当地安装的运行时，按照导出包的 `run.py`、`run-slurm.sh` 说明启动。Slurm 的账号、分区、资源和路径需要按集群调整；提供模板不代表完成过 HPC 验证。

## 6. 可选：使用自己已有的 WSL 运行环境

只有已经维护 WSL 内 Docker/SIF 环境时才需要此方式。先用 `wsl --list --verbose` 确认发行版名称，再在数据目录 `runtime.json` 中填写，例如：

```json
{"wsl_distribution":"Ubuntu-24.04"}
```

当前传输实现固定以 Linux 用户 **`biopack`** 调用该发行版。此用户必须已经存在，并能无交互 sudo 执行相应容器命令。按运行时官方安装和权限说明准备，不要填入无关或损坏的发行版。使用该配置时，启动服务或执行容器命令可能启动所指定的 WSL；BioPack 不替用户创建发行版或安装引擎。

本机盘符转换为 `/mnt/<盘符>/...`，对应挂载必须可访问；此模式不支持 UNC 共享路径。切换后端后停止空闲后台并重新打开。普通 Windows Docker Desktop 不需要配置这个发行版名称。

## 7. 离线使用与常见问题

离线交付需包含镜像归档/SIF、启动器、请求与接口说明，以及全部模型和参考资产。Docker 目标机器先执行 `docker load --input <导出的归档.tar>`，再按方法包说明运行。只有镜像名称不构成离线交付；BioPack 桌面 ZIP 不附带开发机器上的科学镜像。

| 问题 | 处理 |
|---|---|
| 找不到 docker | 安装 Docker Desktop，打开新终端；停止空闲的 BioPack 后台再重启。 |
| 无法连接 daemon | 打开目标引擎，检查 `docker context show` 和 Client/Server。 |
| 找不到 base/helper 镜像 | 在相同引擎构建对应标签，检查构建日志和实际 image ID。 |
| doctor 整体为 partial | 查看各项状态；缺少原生 SIF 不会使通过的 Docker 检查失效。 |
| WSL 发行版或用户错误 | 检查 runtime.json；普通 Docker Desktop 使用空 wsl_distribution。 |
| 已设 D 盘但 C 盘仍增长 | 分别检查 Docker 镜像磁盘、临时目录、工作台和导出目录。 |
| 终端模型可用但界面不可用 | 在 Model API 保存配置；后台启动后新增环境变量需空闲重启。 |
| 离线分析仍要下载 | 缺少预备资产，补齐固定版本资产后建立新的验证尝试。 |

本版完成的是 Windows 桌面、服务持久化及 Docker 输入输出传输检查。新的科学分析、SIF 重验、干净 Windows 虚拟机、Linux/macOS 桌面包和签名安装器未在本轮验证。各项状态见 Release 验收文件。
