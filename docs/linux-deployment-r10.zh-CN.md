# 在远程 Linux 服务器部署 BioPack Web R10.4

适用版本为 `0.8.5.dev25`。工作台供单个用户使用，只需让自己的电脑通过 SSH 访问服务器。无需将 Web 端口或 Docker 端口开放到公网。

| 使用场景 | 选择 | 浏览器连接到哪里 |
| --- | --- | --- |
| 电脑上已有 R10.4，希望在侧栏切换本机和服务器 | [A　工作台自动配置](#auto) | 本机工作台 |
| 只有 GitHub 源码，或希望工作台本身也装在服务器上 | [B　直接在 Linux 安装](#manual) | 自己电脑上的 SSH 转发端口 |

两种方式选一种即可。请为每位用户和每种部署方式使用独立目录。下文的 `lin@server.example.org`、端口 `22` 和目录均为示例，请换成自己的值。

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

- 建议用 x86_64 Linux 和 Python 3.11 或 3.12。工具超市发布的镜像面向 `linux/amd64`。Python 至少为 3.11，需带匹配的 venv 和 pip。若解释器名为 `python3.11`，请将示例中的 `python3` 换成它。方式 A 会依次查找 `python3.11`、`python3.12`、`python3.13`、`python3`，使用第一个可用的命令。
- Docker 端点应以 `unix://` 开头，系统应为 `linux`。该用户应能直接执行 Docker 命令。自动配置会清除 `DOCKER_HOST` 和 `DOCKER_CONTEXT`，请确认默认上下文连接这台服务器自己的引擎。
- 如果缺少依赖，请让管理员按发行版配置 Python、venv、Git 和 [Docker Engine](https://docs.docker.com/engine/install/)。[Docker 用户组权限很高](https://docs.docker.com/engine/install/linux-postinstall/)，不要给所有用户开放 Docker 套接字。BioPack 不会安装系统服务、驱动、GPU 运行时或 SIF 工具。
- 服务器需要访问 Python 软件源和所用镜像仓库。方式 B 还需要访问 GitHub。分别检查工作区、下载目录和 Docker 数据所在磁盘的可用空间。

<a id="auto"></a>
## A　工作台自动配置

1. 在自己的电脑上打开 **Web R10.4**。Windows 便携包需完整解压后运行 `Start-BioPack.cmd`。从 wheel 启动时，按[启动说明](studio-r10-guide.zh-CN.md#从旧版打开)把本机的 `BIOPACK_DEPLOY_WHEEL` 指向同版原始 wheel。旧版 dev20 桌面程序没有此入口。
2. 点击「运行位置 → 远程服务器」，填写主机 `lin@server.example.org` 或 SSH 别名，单独填写端口。使用可非交互登录的密钥时密码留空。直连也能填写一次性 SSH 账号密码，需要客户端支持 `SSH_ASKPASS_REQUIRE=force`。密码仅用于本次连接，不支持在此输入私钥口令、跳板机密码或多因素验证码。
3. 输入新目录，例如 `/home/lin/biopack-ssh-r104`。程序可自动创建它。若目录已存在，首次连接时应为空、归当前用户所有且权限为 `0700`。填写绝对路径，路径中不能有软链接、`~` 或 `..`。不要填家目录、源码目录或方式 B 的工作区。
4. 点击「连接并配置」。程序通过 SSH 传送并校验 wheel，创建独立 Python 环境，安装依赖，检查 Docker，在服务器回环地址启动服务，并建立 SSH 隧道。侧栏显示服务器名后，进入[部署检查](#verify)。

请保留原始 wheel。重连时会比对文件的 SHA-256，即使版本号相同，重新构建的 wheel 也可能不同。升级时使用新目录，保留原工作区和任务记录。

<a id="manual"></a>
## B　直接在 Linux 安装

### 1. 在服务器安装固定版本

在服务器的 Bash 中运行以下命令。示例固定到[本次程序提交](https://github.com/ChenGrogu/BioPack/commit/b5397df52eb317172576336645e0d4629fc7d096)。首次安装用新目录，已有同名目录时会停止，避免覆盖原安装。

```bash
(
  set -eu
  base="$HOME/biopack-r104"
  mkdir -m 700 "$base"
  cd "$base"
  git clone --no-checkout https://github.com/ChenGrogu/BioPack.git src
  git -C src checkout --detach b5397df52eb317172576336645e0d4629fc7d096
  python3 -m venv env
  env/bin/python -m pip wheel --no-deps --wheel-dir wheels ./src
  wheel="$base/wheels/biopack_rna_atac-0.8.5.dev25-py3-none-any.whl"
  env/bin/python -m pip install "${wheel}[web,agent]"
  env/bin/biopack catalog check
  mkdir -m 700 workspace workspace/.biopack-remote
)
```

确认目录检查返回 `"status": "passed"`。程序、安装包和工作区分别位于 `env`、`wheels` 和 `workspace` 下。使用安装后的 wheel 启动，保持源码、个人配置和任务数据在基础镜像构建目录之外。

### 2. 在服务器启动服务

在第一个 SSH 会话运行以下命令。再次启动时也用这组命令，无需重新安装。

```bash
cd "$HOME/biopack-r104" &&
  env/bin/python -I -m biopack.desktop_service --prepare-core --data-dir "$PWD/workspace"
```

此命令在前台运行。保持会话打开，或在服务器允许的持久终端中运行。等待出现 `BioPack desktop service 0.8.5.dev25`。手动部署保留完整工作台，页面内「本机」指这台 Linux 服务器，无需再连接它一次。

### 3. 在自己的电脑打开网页

再开一个终端登录同一服务器。执行以下命令，只显示远端监听端口。

```bash
cd "$HOME/biopack-r104" &&
  env/bin/python -c 'import json, urllib.parse as u
print(u.urlsplit(json.load(open("workspace/connection.json"))["url"]).port)'
```

在自己的电脑上另开一个终端，下面的 `43127` 必须换成刚才打印的端口。保持[本地端口转发](https://man.openbsd.org/ssh.1#L)运行。

```sh
ssh -N -o ExitOnForwardFailure=yes -L 127.0.0.1:18765:127.0.0.1:43127 -p 22 lin@server.example.org
```

用本人浏览器打开 [http://127.0.0.1:18765/workbench.html](http://127.0.0.1:18765/workbench.html)。若提示连接令牌，在上一步服务器的私人终端执行以下命令，将输出粘贴到网页令牌框。请勿在共享屏幕或录制日志时执行，也不要发送令牌或整个 `connection.json`。

```bash
cd "$HOME/biopack-r104" &&
  env/bin/python -c 'import json
print(json.load(open("workspace/connection.json"))["token"])'
```

本地端口占用时，同时更改转发命令中的 `18765` 和浏览器地址。服务器重启服务后，重新查询远端端口并重建隧道。先确认任务已结束，再在前台服务窗口按 Ctrl+C 停止服务。

<a id="verify"></a>
## 部署检查

1. **确认运行位置。** 方式 A 应显示目标服务器名，方式 B 保持默认「本机」。检查 Docker 状态。首次启动优先复用 `biopack/core:0.1.0`，缺少时会在后台构建工作区专用镜像。它用于标准接口封装，与工具超市的 92 个镜像分开管理。
2. **验证下载位置。** 进入「镜像库 → 基础镜像 → 下载设置」。留空时归档放在工作区的 `images/` 下，也可填写服务器上有写权限的绝对目录。可以直连 Docker Hub，或使用可信的 HTTPS 中转前缀。此设置只用于工具超市下载，不改变 Docker 引擎的数据目录和构建网络。
3. **验证一次导入。** 选择需要的 CPU 镜像，例如 Cutadapt，点击「拉取」。在服务器下载目录确认生成 `.oci.tar` 后点「导入 Docker → 查看方法」。刷新后应仍能在「我的方法」中找到它。只下载不会登记方法，导入成功也不表示已经完成科学分析验证。
4. **核对数据位置。** 上传文件在工作区的 `state/uploads/`，结果通常在 `state/jobs/<任务编号>/output/`。模型请求也在服务器上执行。需要使用 Codex 或 [WorkBuddy](workbuddy.zh-CN.md) 时，在服务器上完成相应 CLI 登录。本机的模型账号、密钥和历史方法不会自动复制。

## 常见问题

| 现象 | 处理方法 |
| --- | --- |
| 命令行能登录，工作台连不上 | 核对本机同一账号的主机名、端口、主机指纹和转发权限。密钥模式应能在无交互提示时登录。指纹变化请先向管理员确认。 |
| 提示工作区不可用或已占用 | 核对所属用户、权限、空目录要求及原 wheel。初始化过程中先等待，保留原目录，避免重复启动。 |
| 安装或基础镜像构建失败 | 检查 Python 版本、venv、软件源、空间和 Docker 权限。方式 A 查工作区下的 `.biopack-remote/service-*.log`，方式 B 查看前台输出。构建日志均在 `.biopack-remote/core-*.log`。修复后，方式 A 点击「重试当前服务器的基础镜像」，方式 B 等任务结束后重启服务。 |
| SSH 中断 | 方式 A 不会自动将任务转到本机。用相同主机、端口、路径和原 wheel 重连。方式 B 先确认服务是否仍在运行，再恢复转发。远程进程能否持续运行取决于服务器会话策略，先查原任务再决定是否重试。 |
| GPU 或数据转换不可用 | 需另行配置 GPU 驱动、容器运行时或相应转换组件。详见[工作台说明](studio-r10-guide.zh-CN.md)。 |

本版已做本机工作台和 SSH 回环测试。以上步骤供在目标服务器部署和验收，尚未在独立远程 Linux 主机上完整实测。
