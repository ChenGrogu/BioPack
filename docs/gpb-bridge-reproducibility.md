# 两条投稿案例的复跑与分发

本轮仅覆盖近期论文的 edgeR 4.0.2 bulk RNA 路线，以及2020论文的 Scanpy 1.4.3 / R Harmony 0.1.1 路线。它们是已知来源的开发验证，不是整篇论文复现，也不计为未见方法自动成功率。具体通过情况以随包验收记录为准。

## 控制端安装

在 Python 3.11 的独立环境安装本次冻结 wheel。安装依赖需要联网；离线分析镜像不需要模型连接。不要把用户状态库、connection.json、API密钥或虚拟环境复制进发布包。

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install biopack_rna_atac-0.8.5.dev8-py3-none-any.whl
biopack catalog check
biopack web --help
```

实际启动参数沿用随源码的 `scripts/start-console.sh` 或 Windows 的 `Start-BioPack.cmd`；通过启动器打开带认证的本地界面。用户已有服务和数据库不自动迁移。本次隔离服务、输入及源码的冻结记录与原科学评估版0.8.4rc16分别保存。

工作台导入论文和固定提交的仓库，选择完整工作流和真实输入。模型提供建议，用户点击执行。后续默认不设累计token或调用次数预算；实际用量仍被记录。生成的科学代码只在容器中运行。

## 导出包独立运行

每个通过的案例导出为独立目录，含 `bundle.json`、`interface.json`、`run.py`、版本清单、`image.docker.tar`、`image.sif`、示例请求和校验清单。在有 Docker Linux 容器的机器上进入该目录：

```bash
python3 run.py --request examples/full-input/request.json --runtime docker --output results/full-docker
python3 run.py --request examples/additional-cohort/request.json --runtime docker --output results/second-docker
```

请求文件相对路径从请求所在目录解析，输出目录由启动参数指定。输出目录必须为空。同一个请求可以换运行时而不改科学参数。独立启动器只依赖 Python 标准库，不要求安装 BioPack 或连接大模型；容器内执行固定程序，网络关闭。

原生SIF的入口为：

```bash
python3 run.py --request examples/full-input/request.json --runtime singularity --output results/full-sif
```

本机科学验证通过既定 SingularityCE 4.6.0 Docker helper 运行SIF。上述直接SingularityCE命令保留为目标机入口，不能由helper通过推导为任意HPC集群已验证；Apptainer也单独记录。

## 输入来源及科学边界

近期案例使用GSE290979全部31个培养物、19,417个基因的公开计数表。第二输入保留两个治疗组的全部16个培养物。重复细胞系身份仍保留，培养物不被改称独立供体；设计矩阵与论文未提供的具体参数属于已声明的重建选择。

历史案例使用GSE84133公开Baron四位供体的全部8,569个人类细胞、20,125个基因；第二输入为第四位供体全部1,303个细胞。作者笔记本显示的77,842特征空间未恢复，本例不声称恢复作者原始输入或COVID研究的生物学结论。

原始下载链接、SHA256和格式转换记录随数据清单提供。`evaluation/prepare_recent_bulk_data_20261130.py` 与 `evaluation/prepare_historical_baron_data_20261130.py` 是已执行的容器内无损格式转换程序；`prepare_paper_compatibility_inputs_20261130.py` 定义第二队列。两个队列来自同一研究，不能计为独立研究。重新压缩h5ad可能改变物理文件校验值；论文复核使用归档的固定输入，不能改写原输入收据。

## 本机路径与恢复限制

D盘保留大型数据、历史证据和发布归档。D盘WSL挂载不稳定时，本轮改用E盘短路径暂存活动构建，并逐次记录条件变化。Windows未启用长路径的主机应采用短的状态路径；本次较长路径的复制失败保留为独立失败，不能把失败目录覆盖后继续计时。

使用相同请求编号重连只查询或恢复已有任务，不重复提交。需要修改控制端、适配条件或失败重试时建立新尝试。参考脚本、比较阈值和原科学输入不因失败而放宽。准备环境、构建、分析、转换和下载使用不同时间端点，均不作为冷构建速度排名。
