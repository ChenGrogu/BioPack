<p align="center"><img src="docs/assets/biopack-logo.svg" width="420" alt="BioPack logo"></p>
<p align="center"><a href="README.md"><img src="docs/assets/language-en.svg" alt="English"></a>　<strong>简体中文</strong></p>

# BioPack

**将论文和软件仓库中的组学分析方法，转化为可追溯、可运行、可交付的容器工具。**

BioPack 是面向 RNA/ATAC 分析的软件封装 Agent。输入论文、GitHub 仓库或本地代码，以及希望执行的分析任务，BioPack 会解析来源与版本、匹配输入输出规范、生成适配器、构建环境并进行实际运行检查。成功的方法包可以通过网页或命令行调用，也可以交付到另一台机器离线使用。

![BioPack framework](docs/assets/biopack-framework.png)

[下载图1：可编辑文字SVG](docs/assets/biopack-framework.svg)。图中的插画为内嵌位图，标签为可编辑Arial文字。

> 当前源码快照：**0.8.4rc13（预发布候选）**，2026-11-30。对应工程记录为933项回归通过，并完成目录及独立安装检查。这些是软件检查，不代表所有方法都已完成科学验收。详见[版本与验证记录](docs/release-0.8.4rc13.md)。

## 可以做什么

- **从来源到方法包**：保存论文/代码来源、固定版本、输入输出要求、依赖、构建及验证记录。
- **使用自己的数据**：检查数据内容与格式，按明确的输入要求执行分析，读取标准结果。
- **复用已有环境**：兼容的主流用法可共享环境；不同版本或依赖冲突会分开处理。
- **交付Docker与SIF**：记录各自的构建和运行结果；已交付的分析镜像运行时无需大模型。
- **查询方法资料**：方法顾问利用已有目录查找适用方法。目录收录与实际运行验证分别标记。

科学范围包括scRNA/snRNA、scATAC、RNA+ATAC multiome、空间RNA/ATAC、bulk RNA及bulk ATAC。每种方法的支持范围以具体版本、用法、数据及验证记录为准。

## 安装前准备

| 组件 | 要求 |
|---|---|
| 控制端 | Python 3.11或以上；建议先使用Python 3.11 |
| 分析容器 | 可访问的Docker daemon，使用Linux容器；当前主要验证Linux amd64 CPU |
| 自动封装模型 | 网页配置兼容Chat Completions的API，或使用已配置的Codex CLI |
| SIF（可选） | Apptainer/SingularityCE，或已配置的SIF转换helper |
| 网络与存储 | 安装、源代码获取、依赖及资产下载需要网络；为镜像和数据预留独立空间 |

Python控制端安装不会自动安装或启动Docker。Windows可以使用Docker Desktop的Linux容器后端，或已配置的独立WSL后端；高级配置见[工程安装说明](docs/engineering-release.md)。

## 快速安装

### Windows

在PowerShell中执行：

```powershell
git clone https://github.com/Alice-chenjj/BioPack.git
cd BioPack
.\Install-BioPack.cmd
.\Start-BioPack.cmd
```

也可以下载仓库ZIP、解压后依次双击两个启动文件。安装脚本会创建项目内的`.venv`并安装依赖；启动器打开带本机授权信息的网页工作台。

### Linux

```bash
git clone https://github.com/Alice-chenjj/BioPack.git
cd BioPack
bash scripts/install.sh
bash scripts/start-console.sh
```

### 手动安装

Linux：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install '.[web,agent,mcp]'
biopack catalog check
biopack doctor
biopack web --open
```

Windows手动安装时使用`python -m venv .venv`，并将上述`python`、`biopack`分别替换为`.\.venv\Scripts\python.exe`、`.\.venv\Scripts\biopack.exe`，无需修改PowerShell执行策略。

`catalog check`检查安装的接口目录；`doctor`检查运行条件。它们不执行完整科学分析。

## 图解使用指南

下图为实际记录的“封装新方法”页面。截图来自早期中文界面（页脚0.3.1），用于定位操作入口；其中方法数量、示例结果和模型名不代表当前版本验收或默认配置。

![提交论文或仓库](docs/assets/screenshots/02-package.jpg)

**[查看完整截图指南：配置模型 → 提交方法 → 镜像库 → 我的数据](docs/usage-guide.zh-CN.md)**

## 第一次使用

1. **配置模型**：进入网页“大模型 API”，填写服务地址、模型名称和自己的密钥，保存后测试连接。也可选择Codex CLI模式。详情见[模型配置](docs/model-api.md)。
2. **准备构建环境**：在已激活的虚拟环境中执行下面的命令，生成默认基础镜像。
3. **提交方法**：在“封装方法”上传PDF、填写仓库或本地源码，说明分析目标和版本，提供符合要求的数据或验证请求。
4. **查看任务**：检查来源、版本、输入要求、构建日志及各项验证结果。缺少代码、资产或兼容环境时，任务会明确报告原因。
5. **使用结果**：在方法库选择成功交付的用法，上传自己的数据或下载完整方法包。

```bash
biopack build --output artifacts/base-build
```

基础镜像构建和SIF转换的状态分别写入`artifacts/base-build/images.json`。没有SIF转换器时，Docker构建成功不代表SIF已生成。需要导出SIF的封装任务还必须配置相应转换器或helper；见[Agent说明](docs/agent.md)及[可选SIF helper准备](runtimes/README.md)。

源码仓库不包含大型方法镜像、研究数据或模型权重。首次运行需要自行构建环境或取得完整交付包。

## 命令行使用

以下命令在仓库根目录、已激活虚拟环境中执行。

### 1. 封装一个方法

仓库提供仅使用随包合成数据的最小示例：固定scikit-learn 1.6.1，封装基于已有嵌入的聚类。它用于检查封装流程，不作为生物学验证。

```bash
biopack package --sources examples/quickstart-sources.yaml \
  --config agent.config.example.yaml --output artifacts/quickstart-job
```

PowerShell用户将上述命令写成一行即可。示例默认使用Codex模型配置；API配置可参考`agent.api.config.example.yaml`，并将其中的`base_image`设为实际已构建的标签（默认构建命令产生`biopack/core:0.1.0`）。API密钥通过配置指定的环境变量传入，不写入YAML。

自己的`sources.yaml`可以参考[完整来源示例](examples/automatic-sources.yaml)，但该完整示例还引用了不随仓库分发的真实数据，需要先准备相应文件。修改来源、目标或冻结输入后应启动新任务目录。

同一任务意外中断、输入及配置未变时，可以增加`--resume`恢复：

```bash
biopack package --sources examples/quickstart-sources.yaml --config agent.config.example.yaml --output artifacts/quickstart-job --resume
```

### 2. 运行成功交付的方法

将`CAPABILITY`替换为本次任务实际生成的用法目录名；将`request.json`替换为符合该方法接口的请求文件。

```bash
biopack run --bundle artifacts/quickstart-job/methods/CAPABILITY/bundle.json --request request.json --runtime docker --output results/run-01
```

请求包含输入文件、校验值、数据含义、参数及执行资源。路径相对请求文件解析，输出目录应为空。示例结构见[聚类请求](examples/fixtures/cluster.json)；不能把任意h5ad文件直接当作已满足所有科学前提的输入。

### 3. 交付与离线使用

```bash
biopack deliver --bundle artifacts/quickstart-job/methods/CAPABILITY/bundle.json
```

成功交付目录包含`bundle.json`、`interface.json`、`run.py`、使用说明、镜像归档、所需资产和校验记录。SIF仅在转换成功时存在。

把完整目录复制到目标Linux机器，在包目录中执行：

```bash
python3 run.py --request /data/request.json --output /results/run-01 --runtime docker
# 已有SIF且目标机满足运行条件时：
python3 run.py --request /data/request.json --output /results/run-sif --runtime apptainer
```

离线启动器只依赖Python标准库和所选容器运行时，无需安装BioPack或连接模型服务。目标机的namespace、网络隔离和资源限制仍须满足运行要求。

## 常见问题

| 问题 | 处理方法 |
|---|---|
| 网页无法访问或提示未授权 | 使用`Start-BioPack.cmd`或`biopack web --open`重新取得本机授权入口 |
| 找不到Docker或连接失败 | 先运行`biopack doctor`，确认Docker服务及当前用户权限；Windows确认Linux容器后端 |
| 基础镜像不存在 | 执行`biopack build`，检查`build.log`与`images.json`，并核对Agent配置中的镜像标签 |
| SIF转换或运行失败 | 分别检查转换器/helper与目标机限制；不要将Docker成功当作SIF成功 |
| 数据检查不通过 | 按方法的输入说明核对尺度、基因标识、样本重复、模态配对和资产版本 |
| 模型连接成功，但封装失败 | 连接测试只验证API可用；继续查看任务目录中的来源、构建和验证日志 |

## 验证范围

当前方法实验仍在补齐。已完成的开发结果、自动尝试、人工修复及各运行时分别记录；不能将已有包的运行通过率写成从零自动封装成功率。SIF的部分实测来自非root Docker Linux helper，不代表已在独立HPC站点验证。

安装、导入成功或程序退出码为零，都不足以证明科学分析成功。论文案例仅覆盖明确列出的计算路线，不声称复现整篇论文。最新范围及失败记录见[能力进展](docs/capability-completion-20261130.md)和[交付状态](docs/delivery-status.md)。

## 开发与文档

```bash
python -m pip install '.[test]'
python -m pytest -q
biopack catalog check
```

- [Agent来源、构建与交付](docs/agent.md)
- [网页工作台](docs/console.md) · [方法顾问](docs/method-advisor.md)
- [方法库与自己的数据](docs/method-workspace.md)
- [接口定义](docs/core-interfaces.md) · [输出语义](docs/output-semantics.md)
- [版本与发布检查](docs/release-0.8.4rc13.md)

请通过本仓库Issues反馈问题，并附软件版本、操作系统、失败步骤及脱敏日志。不要提交模型密钥、网页授权链接、个人数据或整个任务数据库。
