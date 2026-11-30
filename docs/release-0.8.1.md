# BioPack 0.8.1：工程交付与完整数据实验

本轮完成可安装控制端、九项已验证用法的镜像库整理、完整数据示例和机器实验记录。正式自动封装比较已结束，结果含失败和前提阻塞。人工专家封装与独立分类复核尚待真实操作者完成，因此这仍不是可直接投稿的完整实验结论。

## 安装与日常使用

当前工作区可双击 `Start-BioPack.cmd` 打开网页。它读取本机连接信息；单独打开 127.0.0.1:8765 后出现“连接本地工作台”是认证入口，不是网络故障。请使用启动器或导入本机 connection.json，不公开连接令牌。已有 24 个任务及其状态在升级前后核对，旧镜像版本保留。

新机器解压源码后使用 `Install-BioPack.cmd`，Linux 使用 `bash scripts/install.sh`。也可安装本轮 wheel：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install 'biopack_rna_atac-0.8.1-py3-none-any.whl[web,agent,mcp]'
.venv/bin/biopack catalog check
.venv/bin/biopack doctor
.venv/bin/biopack web --open
```

模型配置沿用已有 Codex 登录或 OpenAI-compatible API，示例配置不包含凭据。安装控制端、获取源代码和构建环境通常需要网络；已交付分析镜像的断网运行不调用模型。Windows 后端沿用专用 WSL，未启动或修复历史损坏的 Docker Desktop。

## 可直接调用的共享环境

当前库目录为 `D:/BioPack/formal-study-20261125/registered-library-081-01/`。目录内四套环境各保留一份 Docker 归档和一份原生 SIF，附实际软件清单、固定规范、使用说明和逐用法证据。相同方法的 RNA/ATAC 用法按来源归组；个人标签和备注继续独立保存。

| 目录 | 方法 / 版本 | 标准输入与核心输出 |
|---|---|---|
| environment-1 | scmap 1.28.0、SingleR 2.8.0 | 同一参考标签表达对象和查询表达对象 → 逐细胞标签、分配状态及原始评分 |
| environment-2 | PyDESeq2 0.5.2、edgeR 4.4.2 | RNA 原始计数、样本设计、contrast → 逐基因效应与检验结果 |
| environment-3 | Signac 1.14.0、SnapATAC2 2.8.0 | 声明来源的 ATAC 二值区域矩阵 → 逐细胞低维嵌入 |
| environment-4 | featureCounts 2.0.8、PyDESeq2 0.5.2、edgeR 4.4.2 | 成对 BAM 在共同区域上计数；区域计数与生物培养重复设计 → 差异可及性 |

前三组和第四组的两个差异方法均有字节相同的完整真实输入示例。进入环境目录后，例如：

```bash
python3 run.py --bundle pydeseq2-rna-design.bundle.json --request validation-inputs/request.json --runtime docker --output results/pydeseq2
python3 run.py --bundle edger-rna-design.bundle.json --request validation-inputs/request.json --runtime docker --output results/edger
```

只改变外部 bundle 和输出目录，请求保持不变。每组 README 给出本组的确切命令。目标机需要 Python 3.11+ 标准库和容器运行时，CPU/内存按请求中的 execution 设置准备。示例可能需要约 12 GiB 内存，并非下载即可在任意笔记本配置下完成。

SingularityCE 的完整数据分析已在非 root、断网 Linux Docker helper 中验证。直接目标 HPC/裸机执行和这些完整输入的 Apptainer 执行均为 not_run。featureCounts 已通过控制端 Docker/SIF 及原方法比较，其独立启动器未验证；未将 Windows 绝对路径请求偷偷改成“已测试的可移植请求”。MACS3 正式 Full 通过的独立包另位于 `portable-generated-macs3-01/`。

## 本轮修复及验证

R 包版本比较接受合法的等价数字写法，例如 Matrix 的 `1.6-5` 与 `1.6.5`，仍拒绝把 `4.3.0.1` 当成 `4.3.0`。原生 R 已核对这项语义。生成修复反馈现在包含有限、脱敏的实际输入描述，避免把自由文本来源说明误当作枚举常量；它不会取消真实的尺度或归一化前提。

控制端先保存镜像原始 result/provenance，再记录宿主退出状态；容器写“成功”但非零退出、损坏报告、缺少报告和内层失败均有实际故障容器检查。正常 edgeR 在完整 150795 区域数据上又通过 Docker/SingularityCE 与冻结原方法比较。第一次 R 探针缺少可写临时目录的失败、第一次 wheel 验证脚本误用函数名的失败均保留；修正测试驱动后重查，不修改科学算法。

本轮全套软件测试 637 passed、2 skipped；目录完整性通过，91 个 profile、33 个有输入规则、0 个完整生命周期 validated。另有独立 wheel 安装与网页检查。软件检查、内容规则与具体方法分析是不同层面的证据。

## 实验结论与仍需完成的事项

六个初始方法在三个方向完成同请求替换：36 条成功执行组成 18 个方法对/数据/运行时组。四份完整 bulk ATAC BAM 的恢复链完成 25 个阶段，包含 8 次计数和 8 次差异分析；两个区域视图来自同一组四个培养物，不是两个独立队列。两篇应用论文验证的是选定 Scanpy 步骤在公开完整数据上的执行，没有复现整篇论文。

正式自动封装比较保留全部 12 条计划：4 passed、5 failed、3 blocked；Full、通用 Agent、关闭公共内容检查组分别为 1/4、1/4、2/4。共同暖环境、宿主中断、提示说明不对等和小样本限制不允许宣称 Full 普遍更优。另行澄清生成协议后的三项通用 Agent 诊断全部通过，但它们已暴露，且活动存储改到 E 盘，不是新的保留集或纯提示因果实验。

MultiVI 第二份完整输入的一致性仍失败；训练前及首步诊断未确定根因，没有放宽容差。pycisTopic 两份完整输入均达到固定时间预算，三项正式条件保留前提阻塞。预定的三个 Full 新方法 arena 增量因此没有完成，不用其他条件的成功产物补数。

真实操作者材料见 [operator-handoff.md](operator-handoff.md)。人工耗时、人工成功率和独立标签审阅均未填值；模型货币成本未采集。完成这两项独立工作后，应重新汇总表格、摘要和结论，再判断投稿主张。作者信息、公开仓库、许可及归档 DOI 也需真实补齐。

机器记录入口为 [delivery-evidence-index-02](../artifacts/formal-recovery-20261126/delivery-evidence-index-02/report.json)，论文正文为 [manuscript-working-draft.md](manuscript-working-draft.md)。旧结果和失败记录保留，工程 0.8.1 的修复不改变冻结主比较。
