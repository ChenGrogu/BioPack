# BioPack 当前工程包与离线方法包

这份说明区分“用Agent准备新方法”和“直接运行已准备的方法”。当前工程候选为0.8.4rc16，现有网页仍运行0.8.3，已有任务和方法包没有被覆盖。实验完成情况以[补齐记录](capability-completion-20261130.md)及对应机器报告为准。

## 运行已经交付的方法

本轮镜像的离线目标机需要Linux x86_64、Python 3.11或更高版本，以及Docker或SingularityCE。运行方法包不需要安装BioPack控制程序，也不需要模型账户。把完整目录复制到目标机，保留镜像、输入示例、启动器和版本清单。

例如，近期论文的已通过bulk RNA路线在 `D:/BioPack/gpb-capability-study-20261130/portable-recent-paper-02/`。进入复制后的目录，使用完整31个培养物的输入：

```bash
python3 run.py --request examples/full-input/request.json --runtime docker --output results/full-docker
python3 run.py --request examples/full-input/request.json --runtime singularity --output results/full-sif
```

使用同一研究的完整治疗队列：

```bash
python3 run.py --request examples/additional-cohort/request.json --runtime docker --output results/cohort-docker
```

这些输出目录必须是新目录。请求相对路径按请求文件所在位置解析。该示例使用论文指定的edgeR 4.0.2及明确声明的过滤和设计解释；其余单细胞路线仍有作者信息缺口，不能由此认为整篇论文已复现。

同目录中的 `interface.json` 说明必需输入和参数，`software-inventory.json` 列出实际软件版本，`WORKFLOW.md` 说明主要用法。结果目录包含 `result.json`、`provenance.json`、日志、标准核心输出及原方法附加结果。运行自己的数据时，必须更新数据身份、表达尺度和校验值，不能仅换文件名。

其他已交付示例包括 `portable-tangram-01` 和 `portable-multivi-01`，位于同一D盘研究目录；它们使用 `examples/0/request.json` 和 `examples/1/request.json`。MultiVI完整训练耗时较长，实际CPU资源和时间见请求及运行记录。一个方法包对应主要用法，内部步骤不各创建一个镜像。

## 用Agent准备新方法

候选源码、wheel、启动器和安装检查位于 `D:/BioPack/gpb-capability-study-20261130/candidate-source-04/`。源码ZIP和wheel的SHA256列在该目录的 `checksums.json`。安装到独立环境即可保留现有网页服务：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'biopack_rna_atac-0.8.4rc16-py3-none-any.whl[web,agent,mcp]'
.venv/bin/biopack catalog check
.venv/bin/biopack doctor
.venv/bin/biopack web --port 8766 --state-dir ./biopack-preview --connection-file ./biopack-preview/connection.json --open
```

此命令假定当前目录包含wheel。示例使用独立端口和状态目录，以便与已有8765网页服务并存；仅创建新虚拟环境并不能隔离端口或任务状态。Windows可解压源码后使用 `Install-BioPack.cmd` 安装；并行预览候选版本时，用对应虚拟环境的 `biopack.exe` 执行上面的web命令。正常使用既有服务可继续通过 `Start-BioPack.cmd` 打开。网页应通过启动器或 `--open` 生成的本机连接链接进入；不要分享连接令牌。

在网页中提交论文、仓库或组合，说明需要的主要用法、输入数据和Linux CPU/离线目标。控制端的来源读取、依赖下载和模型调用需要相应网络条件；分析镜像交付后独立执行。使用自己的模型连接配置，候选包不携带个人凭据。新方法仍要完成来源匹配、实际构建、完整分析和输出检查，已有知识库条目不会自动变成通过的方法。

## 阅读验证记录

工程软件检查、方法适配、OCI/SIF构建、各运行时执行和独立原方法比较分别记录。rc16通过949项软件检查及独立安装；这个数字不表示949种分析方法。目录中95个profile仍是draft，已经通过的具体方法以实际证据为准。

当前完整方法实验使用Docker及非root、断网Linux helper中的原生SingularityCE。该记录不能代替目标HPC验证，也不能外推为Apptainer已经通过。后续登记保留原方法包版本和失败，不会覆盖用户已有结果。
