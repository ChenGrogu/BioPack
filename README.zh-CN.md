
<p align="center">
  <img src="docs/assets/biopack-logo.svg" width="380" alt="BioPack">
</p>
<p align="center">RNA与ATAC分析软件的容器封装</p>
<p align="center">
  <a href="#安装">安装</a> ·
  <a href="docs/usage-guide.zh-CN.md">使用指南</a> ·
  <a href="#文档">文档</a> ·
  <a href="https://github.com/ChenGrogu/BioPack/issues">问题反馈</a>
</p>
<p align="center">
  <a href="README.md"><img src="docs/assets/language-en.svg" height="26" alt="English"></a>　<strong>简体中文</strong>
</p>

## 简介

**[远程 Linux 服务器部署指南](docs/linux-deployment-r10.zh-CN.md)**　Web R10.5 通过 SSH 自动配置时，可在缺少 Python 的 x86_64 Linux（glibc）服务器上安装独立 Python。也可手动部署。

本地 [Web R10.5 候选版](docs/studio-r10-guide.zh-CN.md)（0.8.5.dev26）新增侧栏「运行位置」，可设置本机存储目录或连接远程 Linux 工作区。镜像库预列 92 个已发布的基础镜像，支持按需下载、自选存储目录和镜像站。导入 Docker 后自动列入「我的方法」。已登记方法仍可运行示例。模型设置保留 API Key 和 Codex CLI，并支持 [WorkBuddy Code CLI](docs/workbuddy.zh-CN.md)。下方已发布的桌面版仍为 dev20。

BioPack用于将RNA和ATAC分析软件封装为Docker与SIF容器。系统通过Agent识别论文和仓库中的程序实现，解析软件版本与依赖，并依据输入输出规范生成适配器。每个方法包保存来源信息、运行说明和验证记录，供研究者调用相应分析流程。

项目涵盖scRNA/snRNA、scATAC、RNA+ATAC multiome、空间RNA/ATAC、bulk RNA及bulk ATAC。用户可以通过网页或命令行操作；兼容的分析用法可共享环境，已交付的方法包可在不连接大模型的情况下离线运行。

![BioPack架构](docs/assets/biopack-framework.png)

<p align="center"><em>从来源识别、适配器生成，到容器运行与方法复用。</em> <a href="docs/assets/biopack-framework.svg">SVG版本</a></p>

## 安装

**[下载 Windows 桌面版](https://github.com/ChenGrogu/BioPack/releases/tag/v0.8.5-dev.20)**：完整解压 ZIP 后双击 `BioPack.exe`，无需打开浏览器或另装 Python、Node.js；完整工作台和 Git 已内置。Docker/SIF 与模型连接单独配置。[桌面使用说明](docs/desktop-standalone.md) · [Docker、SIF 与模型配置](docs/desktop-runtime-setup.zh-CN.md)。当前为 Windows x64 未签名便携预发布版。

BioPack需要 **Python ≥3.11** 和 **支持Linux容器的Docker**，建议使用Python 3.11。直接运行SIF需要Apptainer或SingularityCE。安装依赖和构建镜像时需要网络连接。

克隆仓库：

```bash
git clone https://github.com/ChenGrogu/BioPack.git
cd BioPack
```

**Linux**

```bash
bash scripts/install.sh
bash scripts/start-console.sh
```

**Windows — PowerShell**

```powershell
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

安装程序在项目目录中创建虚拟环境，启动器打开网页工作台。Docker需要单独安装，并允许当前用户访问。

手动安装、API配置、WSL及SIF配置见[安装与使用](docs/getting-started.zh-CN.md)和[运行时helper说明](runtimes/README.md)。

## 使用

### 网页界面

![BioPack 研究项目工作台与实际容器结果](docs/assets/screenshots/workbench-20261201/workbench.png)

新旧视图共用同一后台。[查看完整图库](docs/workbench-screenshots-20261201.md)。

配置模型连接后，提交论文或仓库，指定分析用途和验证输入。在任务页面查看来源信息、构建日志和运行结果。已交付的方法可在镜像库中选择；“我的数据”用于检查输入并生成相应方法的运行请求。

[截图指南](docs/usage-guide.zh-CN.md)按操作顺序介绍各个入口。

<details>
<summary>查看方法提交界面</summary>

![BioPack方法提交界面](docs/assets/screenshots/02-package.jpg)

截图来自0.3.1版本的实际操作记录；来源及其他操作示例见截图指南。

</details>

### 命令行

先激活虚拟环境，Linux使用`source .venv/bin/activate`。Windows可直接用`.\.venv\Scripts\biopack.exe`替换下面的`biopack`。

构建基础镜像，然后封装示例方法：

```bash
biopack build --output artifacts/base-build
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job
```

该示例使用scikit-learn 1.6.1及随包提供的合成输入，执行基于嵌入的Ward聚类。默认Agent配置使用已有Codex CLI。使用API时，参考[配置示例](agent.api.config.example.yaml)，通过指定环境变量提供密钥，并将`base_image`设为实际构建的标签（默认是`biopack/core:0.1.0`）。导出SIF还需配置转换器或helper。

运行已交付的方法：

```bash
biopack run --bundle path/to/bundle.json --request path/to/request.json --runtime docker --output results/run-01
```

输入路径相对请求文件解析，输出目录必须为空。输入元数据、参数和资源设置见[请求示例](examples/fixtures/cluster.json)。

### 独立运行

将包含镜像和资产的完整交付目录复制到目标机器，在该目录中运行：

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
```

已有SIF镜像时，可选择`--runtime apptainer`或`--runtime singularity`。独立启动器仅需Python和相应容器运行时，无需安装BioPack或连接大模型。镜像归档、研究数据及模型权重不随源码仓库分发。

## 文档

| 内容 | 文档 |
|---|---|
| 安装、配置与排障 | [安装与使用](docs/getting-started.zh-CN.md) |
| 网页操作 | [中文截图指南](docs/usage-guide.zh-CN.md) · [English guide](docs/usage-guide.md) |
| 方法封装与交付 | [Agent说明](docs/agent.md) |
| 输入与输出 | [接口定义](docs/core-interfaces.md) · [输出规范](docs/output-semantics.md) |
| 方法库与数据准备 | [方法工作区](docs/method-workspace.md) |
| 工作台操作 | [新版图文教程](docs/workbench-dev19.zh-CN.md) |
| 版本与评估 | [0.8.5.dev19 发布说明](docs/release-0.8.5.dev19.md) · [交付状态](docs/delivery-status.md) · [方法评估](docs/capability-completion-20261130.md) · [历史版本](docs/release-0.8.4rc13.md) |

验证结果按具体方法版本、用法、输入及运行时记录。部分SIF检查在Docker Linux helper中完成，尚不能代表独立HPC环境的验证。

## 开发

```bash
python -m pip install '.[test]'
python -m pytest -q
biopack catalog check
```

请通过[GitHub Issues](https://github.com/ChenGrogu/BioPack/issues)提交问题或功能建议，附BioPack版本、操作系统、命令或操作步骤，以及移除凭据和私有数据后的相关日志。
