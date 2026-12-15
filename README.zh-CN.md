<p align="center">
  <img src="docs/assets/biopack-logo.svg" width="320" alt="BioPack">
</p>
<p align="center"><strong>封装 RNA 和 ATAC 分析工具，在本机或远程 Linux 服务器上运行。</strong></p>
<p align="center">
  <a href="https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/BioPack-Web-r10.9.zip"><strong>下载 Windows x64 版</strong></a> ·
  <a href="https://hub.docker.com/u/chengrogu">Docker Hub</a> ·
  <a href="#快速上手">快速上手</a> ·
  <a href="#连接远程服务器">远程部署</a> ·
  <a href="#文档">文档</a> ·
  <a href="README.md">English</a>
</p>

**封装记录** 按项目列出每次封装的状态、简要日志和下载文件。在这里和镜像库下载同一版本时，读取的是同一份文件。

**BioPack Web R10.9** · [0.8.5.dev30 预发布版](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.30) · [SHA-256 校验文件](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/SHA256SUMS.txt)

**选择镜像格式。** 在「镜像封装」中可选仅 Docker、仅 SIF 或两者。仅 SIF 由 Apptainer 或 SingularityCE 直接构建，需要无特权构建权限，并能访问镜像仓库和依赖源。在「封装记录」或「镜像库」下载对应的 `Dockerfile` 或 `Apptainer.def` 以及 `build-context.zip`，按压缩包内的 `BUILD.txt` 重建。

你可以从镜像库中按需拉取 **92 个已发布的基础镜像**，也可以提交论文或 GitHub 仓库，封装自己的分析方法。BioPack 会记录软件来源、版本、输入输出规范和验证结果，方便后续复用。

工作台覆盖单细胞和单核 RNA、单细胞 ATAC、RNA+ATAC 多组学、空间 RNA/ATAC、bulk RNA 和 bulk ATAC。

![BioPack 镜像库，可按名称、设备和下载状态筛选 92 个基础镜像](docs/assets/screenshots/web-r10.5/library-zh.png)

## 快速上手

1. **启动工作台。** 下载 [Windows 便携包](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/BioPack-Web-r10.9.zip)，完整解压到新文件夹。保留同目录的 `Web.dat`、`.whl` 和 `cpython-*.tar.gz` 文件，双击 `Start-BioPack.cmd`。浏览器打开后，点左下角 **中文**。
2. **选择运行位置。** 打开侧栏的 **运行位置 → 本机**。可以沿用默认工作区，也可以选择空目录存放上传文件、任务和结果。使用服务器时，请看[远程连接步骤](#连接远程服务器)。
3. **试用一个工具。** 在 **镜像库 → 基础镜像** 搜索 `Cutadapt`。浏览和下载无需配置模型账号。导入和运行这些 Docker 镜像需要在选定的机器上配置 [Docker Linux 引擎](docs/studio-r10-guide.zh-CN.md#docker-与-sif)。

便携包内含 Python 和 Git。如果旧版工作台还在运行，请等待任务完成，用旧目录中的 `Stop-BioPack.cmd` 停止服务，再启动新版。保留原来的工作区和安装目录。

## 从基础镜像到我的方法

可以在 [Docker Hub](https://hub.docker.com/u/chengrogu) 浏览 BioPack 的镜像仓库，查看 [Cutadapt 镜像](https://hub.docker.com/r/chengrogu/biopack-cutadapt)，或查阅[完整的镜像标签和摘要清单](biopack/market/published.json)。

| 操作 | 具体步骤 |
| --- | --- |
| 设置下载目录和镜像源 | 打开 **下载设置**，填写绝对路径，留空时使用工作区下的 `images`。默认直连 Docker Hub，也可以选择镜像站或填写可信的 HTTPS 中转前缀。 |
| 拉取镜像 | 点击 **拉取**。BioPack 校验发布摘要和镜像层后，将 `.oci.tar` 归档保存到指定目录。Docker 引擎另行管理导入后的镜像存储。 |
| 导入并查看 | 点击 **导入 Docker**，成功后点 **查看方法**。在当前工作区的 **我的方法** 中展开条目，就能复制镜像名、查看使用说明或打开上游项目。 |

![成功导入 Cutadapt 后，我的方法显示 CPU 版本、镜像标签和使用说明](docs/assets/screenshots/web-r10.5/methods-zh.png)

[发布清单](biopack/market/published.json)包含 **79 个 CPU 版和 13 个 GPU 版**，目标平台为 `linux/amd64`。镜像按需下载，模型权重和 GPU 驱动需另行准备。基础镜像提供软件环境，只有已登记示例的工作流才会显示 **运行示例**。科学分析验证结果按具体版本、工作流、输入和运行时分别记录。

## 连接远程服务器

1. 向管理员核对主机指纹，在本机终端用 `ssh -p 22 lin@server.example.org` 登录一次。请替换示例账号、地址和端口。服务器需允许执行 SSH 命令和本地端口转发。
2. 在 **运行位置 → 远程服务器** 填写主机、端口和新的工作区绝对路径，例如 `/home/lin/biopack`。使用密钥时密码留空，也可以输入本次连接使用的 SSH 账号密码。
3. 点击 **连接并配置**。侧栏显示服务器名后，下载、Docker 操作、任务和模型调用都在服务器上执行。断线后请用原来的 wheel 重连同一工作区，先确认任务状态再决定是否重试。

![远程服务器设置示例，包含 SSH 主机、端口、可选密码和工作区目录](docs/assets/screenshots/web-r10.5/ssh-zh.png)

完整版包含独立 Python、Linux 依赖和本版核心镜像。请将 `offline.json`、`linux-wheels.zip`、`linux-core.tar` 和 wheel 保存在同一目录。服务器需有 x86_64 Linux、glibc 2.17 或更高版本、Git。构建 Docker 镜像时需要当前用户可用的 Docker 引擎。远程仅构建 SIF 时，请在连接新工作区前勾选「仅使用 SIF（无需 Docker）」。额外的镜像下载和模型调用仍需网络。详见[部署指南](docs/linux-deployment-r10.zh-CN.md)。

## 从论文或仓库封装方法

1. 在 **模型设置** 选择 Codex Desktop、API、Codex CLI 或 WorkBuddy Code CLI。选中 SSH 工作区后保存 Codex Desktop，可让服务器运行容器，模型请求由本机桌面客户端内置引擎处理。保持本机工作台在线，重新连接后再次保存。使用 CLI 时，请在实际运行任务的机器上登录。使用 WorkBuddy 时，桌面客户端和 CLI 需要分别登录。
2. 打开 **镜像封装**，添加论文或仓库，指定版本或提交，提供测试输入。在封装要求中写清预期输出和数据检查方法。
3. 确认封装方式，点击 **构建并验证**。完成后查看构建日志、输出文件和验证记录，再决定是否复用。

<details>
<summary>查看 Scanpy 封装请求示例</summary>

![镜像封装页面示例，使用 Scanpy 读取 h5ad 并输出每个细胞的质控指标](docs/assets/screenshots/web-r10.5/packaging-zh.png)

图中展示提交前的填写方式。此示例没有启动构建。

</details>

还可以在 **方案建议** 中按数据类型查找方法，或用 **数据转换** 处理 CSV/TSV、h5ad、RDS 和 QS 文件。转换需要[单独安装共享组件](docs/studio-r10-guide.zh-CN.md#共享转换组件与离线方法包)。

## 从源码安装

准备 Git 和带 venv 的 Python 3.11+，在新目录中获取本版源码。

```bash
git clone --branch v0.8.5-dev.30 --depth 1 https://github.com/ChenGrogu/BioPack.git
cd BioPack
```

**Linux 本机浏览器**

```bash
bash scripts/install.sh
bash scripts/start-console.sh
```

**Windows PowerShell**

```powershell
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

从源码使用 SSH 功能时，请下载[同版 wheel](https://github.com/ChenGrogu/BioPack/releases/download/v0.8.5-dev.30/biopack_rna_atac-0.8.5.dev30-py3-none-any.whl)，在**启动工作台前**将环境变量 `BIOPACK_DEPLOY_WHEEL` 设为它的绝对路径，并保留原文件供重连使用。Windows 便携包会自动设置。

<details>
<summary>命令行示例与独立运行</summary>

先激活虚拟环境。以下示例使用随包提供的合成输入、Ward 聚类和已登录的 Codex CLI。使用 API 时，请参考 [API 配置示例](agent.api.config.example.yaml)。

```bash
biopack catalog check
biopack build --output artifacts/base-build
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job
biopack run --bundle path/to/bundle.json --request path/to/request.json --runtime docker --output results/run-01
```

运行时请替换文件路径。输入路径相对于[请求文件](examples/fixtures/cluster.json)解析，输出目录应为空。拿到完整的交付目录后，也可以在其中直接运行自带的启动器，无需安装 BioPack 或连接大模型。

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
```

已有 SIF 镜像时，安装相应运行时并使用 `--runtime apptainer` 或 `--runtime singularity`。

</details>

## 文档

- [R10.9 工作台使用说明](docs/studio-r10-guide.zh-CN.md) · [Linux 部署](docs/linux-deployment-r10.zh-CN.md) · [WorkBuddy 账号与用量](docs/workbuddy.zh-CN.md)
- [Docker 与 SIF](runtimes/README.md) · [方法封装](docs/agent.md)
- [标准接口](docs/core-interfaces.md) · [输出规范](docs/output-semantics.md)
- [提交问题](https://github.com/ChenGrogu/BioPack/issues)时请附版本、操作系统、复现步骤和去除密码、令牌及个人数据的日志。

## 开发（需克隆仓库）

```bash
python -m pip install '.[web,agent,test]'
python -m pytest -q
biopack catalog check
```
