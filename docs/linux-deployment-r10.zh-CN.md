# 在远程 Linux 服务器部署 BioPack Web R10.9

适用版本为 `0.8.5.dev30`。工作台供单个用户使用，只需让自己的电脑通过 SSH 访问服务器。无需将 Web 端口或 Docker 端口开放到公网。

| 使用场景 | 选择 | 浏览器连接到哪里 |
| --- | --- | --- |
| 电脑上已有 R10.9，希望在侧栏切换本机和服务器 | [A　工作台自动配置](#auto) | 本机工作台 |
| 只有 GitHub 源码，或希望工作台本身也装在服务器上 | [B　直接在 Linux 安装](#manual) | 自己电脑上的 SSH 转发端口 |

两种方式选一种即可。请为每位用户和每种部署方式使用独立目录。下文的 `lin@server.example.org`、端口 `22` 和目录均为示例，请换成自己的值。

## 仅使用 SIF 的服务器

服务器需要 Git、Apptainer 或 SingularityCE、无特权构建权限和可访问的基础镜像与依赖源。先在服务器上确认 `apptainer --version` 或 `singularity --version` 可用。在「运行位置」选远程服务器，勾选「仅使用 SIF（无需 Docker）」再连接新工作区。此模式跳过下面的 Docker 检查和核心镜像导入。构建时选择「仅 SIF · 直接构建」。

## 先检查服务器

在自己的电脑上运行下面的命令。首次登录时，先向管理员核对主机指纹，再接受并保存到 `known_hosts`。服务器需要允许执行 SSH 命令和本地端口转发。

```sh
ssh -p 22 lin@server.example.org
```

登录后，在服务器上用实际运行 BioPack 的普通用户检查环境。

```bash
uname -m
python3 --version
python3 -m venv --help >/dev/null && echo "venv available"
git --version
df -h "$HOME"
(
  unset DOCKER_HOST DOCKER_CONTEXT
  docker context inspect --format '{{.Endpoints.docker.Host}}'
  docker info --format '{{.OSType}} {{.Architecture}} {{.DockerRootDir}}'
)
```

- **方式 A 可以没有 Python。** 若上面的 Python 检查失败，使用 x86_64 Linux（glibc）的用户仍可继续。自动安装需要家目录可写且允许执行，服务器具备 sh、tar、gzip 和 GNU coreutils。工具超市镜像面向 linux/amd64。
- **方式 B 需要先准备 Python 3.11+、venv 和 pip。** 建议使用 Python 3.11 或 3.12。若解释器名为 `python3.11`，请将示例中的 `python3` 换成它。
- Docker 端点应以 `unix://` 开头，系统应为 `linux`。该用户应能直接执行 Docker 命令。自动配置会清除 `DOCKER_HOST` 和 `DOCKER_CONTEXT`，请确认默认上下文连接这台服务器自己的引擎。
- 如果缺少依赖，请让管理员按发行版配置 Python、venv、Git 和 [Docker Engine](https://docs.docker.com/engine/install/)。[Docker 用户组权限很高](https://docs.docker.com/engine/install/linux-postinstall/)，不要给所有用户开放 Docker 套接字。BioPack 不会安装系统服务、驱动、GPU 运行时或 SIF 工具。
- Windows 完整包请保留同目录的 `offline.json`、`linux-wheels.zip`、`linux-core.tar`、CPython 归档和 wheel。初次安装在服务器使用独立 CPython 3.11，适用于 glibc 2.17 及以上的 x86_64 Linux。工作区至少预留 2 GB，Docker 存储另计。无需服务器访问 PyPI 或 Docker Hub。方式 B 和不含离线文件的精简包仍需软件源及镜像仓库网络。
- 从 wheel 使用离线文件时，请核对发布页 SHA-256 校验表，并在启动本机工作台前将 `BIOPACK_OFFLINE_SHA256` 设为 offline.json 在校验表中的摘要。Windows 完整包自动设置。

<a id="auto"></a>
## A　工作台自动配置

1. 在自己的电脑上打开 **Web R10.9**。Windows 便携包需完整解压后运行 `Start-BioPack.cmd`。从 wheel 启动时，按[启动说明](studio-r10-guide.zh-CN.md#启动工作台)把本机的 `BIOPACK_DEPLOY_WHEEL` 指向同版原始 wheel。
2. 点击「运行位置 → 远程服务器」，填写主机 `lin@server.example.org` 或 SSH 别名，单独填写端口。使用可非交互登录的密钥时密码留空。直连也能填写一次性 SSH 账号密码，需要客户端支持 `SSH_ASKPASS_REQUIRE=force`。密码仅用于本次连接，不支持在此输入私钥口令、跳板机密码或多因素验证码。
3. 输入新目录，例如 `/home/lin/biopack-ssh-web`。程序可自动创建它。若目录已存在，首次连接时应为空、归当前用户所有且权限为 `0700`。填写绝对路径，路径中不能有软链接、`~` 或 `..`。不要填家目录、源码目录或方式 B 的工作区。
4. 点击「连接并配置」。程序通过 SSH 传送并校验 wheel，创建独立 Python 环境，安装依赖，检查 Docker，在服务器回环地址启动服务，并建立 SSH 隧道。侧栏显示服务器名后，进入[部署检查](#verify)。

### 原先提示「远程需要 Linux 和 Python 3.11 或更高版本」怎么办

完整解压 R10.9，保留与 wheel 同目录的 `cpython-*.tar.gz`，无需手动解压该文件。停止空闲的旧版工作台后启动新版，再点「连接并配置」。如果之前在检查 Python 时就失败，且目标目录仍为空或不存在，可继续使用该路径。

完整包优先复用经过检查的私有解释器，避免系统 Python 与离线依赖版本不匹配。精简包先检查 SSH 环境中的 Python 和 venv，再尝试安装私有解释器。

- 支持自动安装的系统为 x86_64 Linux（glibc）。工作台会经 SSH 发送约 29 MB 的 [CPython 3.11.18 归档](https://github.com/astral-sh/python-build-standalone/releases/tag/20261211)。本机和服务器分别核对固定的 SHA-256，通过后在服务器的 `~/.biopack-python/` 安装。它仅供当前用户使用，不执行 sudo，不改系统 Python 或登录配置。请保留该目录，工作区的虚拟环境可能依赖它。
- 请保留原包中的解释器归档。额外方法、模型和数据的下载网络需单独配置。
- 若家目录禁止执行、架构不匹配或系统与该解释器不兼容，请在服务器准备可供 SSH 非交互命令使用的 Python 3.11+ 和 venv。若已有 `~/.biopack-python`，应由本人持有、权限为 `0700`，且不能是软链接。

请保留原始 wheel。重连时会比对文件的 SHA-256，即使版本号相同，重新构建的 wheel 也可能不同。已有旧版安装记录时请使用新目录，保留原工作区和任务记录。

<a id="manual"></a>
## B　直接在 Linux 安装

### 1. 在服务器安装固定版本

在服务器的 Bash 中运行以下命令。先将随包提供的 wheel 上传到服务器的家目录。首次安装用新目录，已有同名目录时会停止，避免覆盖原安装。

```bash
(
  set -eu
  base="$HOME/biopack-web"
  mkdir -m 700 "$base"
  cd "$base"
  mkdir wheels
  cp "$HOME/biopack_rna_atac-0.8.5.dev30-py3-none-any.whl" wheels/
  python3 -m venv env
  wheel="$base/wheels/biopack_rna_atac-0.8.5.dev30-py3-none-any.whl"
  env/bin/python -m pip install "${wheel}[web,agent]"
  env/bin/biopack catalog check
  mkdir -m 700 workspace workspace/.biopack-remote
)
```

确认目录检查返回 `"status": "passed"`。程序、安装包和工作区分别位于 `env`、`wheels` 和 `workspace` 下。使用安装后的 wheel 启动，保持源码、个人配置和任务数据在基础镜像构建目录之外。

### 2. 在服务器启动服务

在第一个 SSH 会话运行以下命令。再次启动时也用这组命令，无需重新安装。

```bash
cd "$HOME/biopack-web" &&
  env/bin/python -I -m biopack.desktop_service --prepare-core --data-dir "$PWD/workspace"
```

此命令在前台运行。保持会话打开，或在服务器允许的持久终端中运行。等待出现 `BioPack desktop service 0.8.5.dev30`。手动部署保留完整工作台，页面内「本机」指这台 Linux 服务器，无需再连接它一次。

### 3. 在自己的电脑打开网页

再开一个终端登录同一服务器。执行以下命令，只显示远端监听端口。

```bash
cd "$HOME/biopack-web" &&
  env/bin/python -c 'import json, urllib.parse as u
print(u.urlsplit(json.load(open("workspace/connection.json"))["url"]).port)'
```

在自己的电脑上另开一个终端，下面的 `43127` 必须换成刚才打印的端口。保持[本地端口转发](https://man.openbsd.org/ssh.1#L)运行。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18765:127.0.0.1:43127 -p 22 lin@server.example.org
```

用本人浏览器打开 [http://127.0.0.1:18765/workbench.html](http://127.0.0.1:18765/workbench.html)。若提示连接令牌，在上一步服务器的私人终端执行以下命令，将输出粘贴到网页令牌框。请勿在共享屏幕或录制日志时执行，也不要发送令牌或整个 `connection.json`。

```bash
cd "$HOME/biopack-web" &&
  env/bin/python -c 'import json
print(json.load(open("workspace/connection.json"))["token"])'
```

本地端口占用时，同时更改转发命令中的 `18765` 和浏览器地址。服务器重启服务后，重新查询远端端口并重建隧道。先确认任务已结束，再在前台服务窗口按 Ctrl+C 停止服务。

<a id="verify"></a>
## 部署检查

1. **确认运行位置。** 方式 A 应显示目标服务器名，方式 B 保持默认「本机」。检查 Docker 状态。完整包优先导入或复用经校验的独立核心镜像，不覆盖其他同名镜像。精简包可使用已有的 `biopack/core:0.1.0` 或联网构建。它用于标准接口封装，与工具超市的 92 个镜像分开管理。
2. **验证下载位置。** 进入「镜像库 → 基础镜像 → 下载设置」。留空时归档放在工作区的 `images/` 下，也可填写服务器上有写权限的绝对目录。可以直连 Docker Hub，或使用可信的 HTTPS 中转前缀。此设置只用于工具超市下载，不改变 Docker 引擎的数据目录和构建网络。
3. **验证一次导入。** 选择需要的 CPU 镜像，例如 Cutadapt，点击「拉取」。在服务器下载目录确认生成 `.oci.tar` 后点「导入 Docker → 查看方法」。刷新后应仍能在「我的方法」中找到它。只下载不会登记方法，导入成功也不表示已经完成科学分析验证。
4. **核对数据位置。** 上传文件在工作区的 `state/uploads/`，结果通常在 `state/jobs/<任务编号>/output/`。方式 A 可在「模型设置」选择 Codex Desktop 并保存，允许当前服务器经 SSH 向本机发起模型请求。保持本机工作台在线，重连后重新保存。使用 Codex CLI 或 [WorkBuddy](workbuddy.zh-CN.md) 时，在服务器上完成相应 CLI 登录。本机的模型账号、密钥和历史方法不会自动复制。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 命令行能登录，工作台连不上 | 核对本机同一账号的主机名、端口、主机指纹和转发权限。密钥模式应能在无交互提示时登录。指纹变化请先向管理员确认。 |
| 提示工作区不可用或已占用 | 核对所属用户、权限、空目录要求及原 wheel。初始化过程中先等待，保留原目录，避免重复启动。 |
| 安装或基础镜像构建失败 | 检查 Python 版本、venv、软件源、空间和 Docker 权限。方式 A 查工作区下的 `.biopack-remote/service-*.log`，方式 B 查看前台输出。构建日志均在 `.biopack-remote/core-*.log`。修复后，方式 A 点击「重试当前服务器的基础镜像」，方式 B 等任务结束后重启服务。 |
| SSH 中断 | 方式 A 不会自动将任务转到本机。用相同主机、端口、路径和原 wheel 重连。方式 B 先确认服务是否仍在运行，再恢复转发。远程进程能否持续运行取决于服务器会话策略，先查原任务再决定是否重试。 |
| GPU 或数据转换不可用 | 需另行配置 GPU 驱动、容器运行时或相应转换组件。详见[工作台说明](studio-r10-guide.zh-CN.md)。 |

### 故障排查与恢复

在工作区的 `.biopack-remote` 查看 `install-*/setup-*.log`、`import-*.log` 和 `service-*.log`。完成安装后再断线，可用相同目录和原安装包重连。已完成的环境与匹配的核心镜像会被复用。中断的归档从头传输，失败的安装尝试保留。不同版本使用独立目录。

若容器创建的 logs 目录属于另一用户，宿主运行日志会写入输出目录下的 `host-logs-*/runtime.log`，原始证据另存于 `runtime-evidence-*`。无需修改共享文件系统的权限。
