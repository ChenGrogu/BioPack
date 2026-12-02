**0.8.5.dev18：** 三个主要界面加入 GitHub 入口，清理本地测试记录并保留旧功能。[发布说明](docs/release-0.8.5.dev18.md)。

**2026-12-02，0.8.5.dev17：** 保留dev16的干净版和全部旧功能，补充明确的模型响应超时错误；本轮PDF任务保持冻结dev16，不中途替换执行代码。[当前交付与版本对应](docs/release-0.8.5.dev18.md)。

**2026-12-02，0.8.5.dev16：** 干净安装后用真实 PDF 从头操作，修复模型建议把用户描述误用为请求文件的问题；增加建议参数的记录类型、版本和接口检查，保留失败并反馈修正。1,062 项回归通过，2 项跳过，独立安装校验通过。已有方法库、转换、benchmark、REST/MCP 和容器功能保留。[安装、真实截图与验证边界](docs/release-0.8.5.dev16.md)。LUNA 尚未完成方法镜像和科学分析，不能作为封装成功案例。

**历史版本0.8.5.dev12：** 修复 PDF 正文、检索上下文和失败重试。[原修复记录](docs/release-0.8.5.dev12.md)。

**2026-12-02 / 0.8.5.dev11：** Benchmark 准备改为输入方法清单、共同输入输出或参考格式，确认接口后创建兼容共享或独立镜像，导出镜像组合及逐方法说明。已修复中英文切换排版并验证表单状态保留。[使用与实际验证范围](docs/release-0.8.5.dev11.md)。

**2026-12-02 / 0.8.5.dev10：** 新增464方法的离线检索、数据转换后的推荐、统一输入输出的benchmark准备与导出，以及Docker/SIF/Slurm使用说明。已有自然语言＋PDF封装和数据转换继续复用。[操作与实测范围](docs/release-0.8.5.dev10.md)。

**历史界面版本0.8.5.dev9：** 新旧网页默认英文，可使用顶部 English / 中文切换，保留用户输入与任务状态。[当时的安装、验证与限制](docs/release-0.8.5.dev9.md)。科学实验仍保留dev8的独立记录。

**开发更新（2026-12-01）：** **0.8.5.dev5** 保留旧版完整功能，新增持久项目工作台，并采用白色背景和 BioPack Logo。[实际运行检查](docs/release-0.8.5.dev5.md) · [真实截图](docs/workbench-screenshots-20261201.md) · [项目使用指南](docs/workbench-guide.md)。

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

BioPack用于将RNA和ATAC分析软件封装为Docker与SIF容器。系统通过Agent识别论文和仓库中的程序实现，解析软件版本与依赖，并依据输入输出规范生成适配器。每个方法包保存来源信息、运行说明和验证记录，供研究者调用相应分析流程。

项目涵盖scRNA/snRNA、scATAC、RNA+ATAC multiome、空间RNA/ATAC、bulk RNA及bulk ATAC。用户可以通过网页或命令行操作；兼容的分析用法可共享环境，已交付的方法包可在不连接大模型的情况下离线运行。

![BioPack架构](docs/assets/biopack-framework.png)

<p align="center"><em>从来源识别、适配器生成，到容器运行与方法复用。</em> <a href="docs/assets/biopack-framework.svg">SVG版本</a></p>

当前源码为 **0.8.5.dev5（开发预发布）**。旧封装、方法顾问、数据工作区、镜像库、CLI 和 REST/MCP 均保留。见[本版本检查与限制](docs/release-0.8.5.dev5.md)以及单独记录的[科学方法评估](docs/capability-completion-20261130.md)。

## 安装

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
| 版本与评估 | [版本记录](docs/release-0.8.4rc13.md) · [交付状态](docs/delivery-status.md) |

验证结果按具体方法版本、用法、输入及运行时记录。部分SIF检查在Docker Linux helper中完成，尚不能代表独立HPC环境的验证。

## 开发

```bash
python -m pip install '.[test]'
python -m pytest -q
biopack catalog check
```

请通过[GitHub Issues](https://github.com/ChenGrogu/BioPack/issues)提交问题或功能建议，附BioPack版本、操作系统、命令或操作步骤，以及移除凭据和私有数据后的相关日志。
