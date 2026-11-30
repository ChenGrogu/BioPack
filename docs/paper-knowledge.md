# PDF 方法知识库与论文版本对齐

BioPack 0.5 把既有 464 个方法的文献目录用于 PDF 来源解析。网页提交 PDF 后，默认先记录文中方法、使用上下文、页码、版本、官方文档和仓库线索，再把明确的论文版本解析到官方 Git tag 和不可变 commit。任务详情的“来源与接口”显示这些证据；`method-knowledge.json` 可以下载。

这是一层发现和版本检查，不是“目录收录即已安装”。关键词只产生线索，实际入口仍由 Agent 阅读固定版本源码后核实。仅引用、名称歧义、没有版本以及多个冲突版本会保留不同状态。当前同名缩写识别仍可能产生误报；没有代码证据、正确接口和实际执行的条目不能算成功。

## Excel 更新与使用

导入程序按“方法ID”连接工作簿中的方法目录和方法元信息，保留六类组学标签、论文、仓库、文档、平台、GPU 条件和软件版本。它读取单元格与字面 HYPERLINK，不执行公式或宏。不会自动把编辑中的 Excel 变成活动知识库；需要显式重新导入，产生新的文件校验值。

```powershell
.\.venv\Scripts\python.exe scripts/import_method_knowledge.py `
  --source research/omics-methods-2026-11-24/deliverables/六类组学方法文献目录_2026-11-24.xlsx `
  --output my-knowledge.json
```

网页默认使用随安装包提供的知识快照。要更新默认快照，省略 `--output` 后重启后台。要让某个 CLI 任务使用独立知识库，在来源 YAML 中配置：

```yaml
sources:
  - id: research_paper
    kind: pdf
    path: paper.pdf
goal: 封装这篇论文中使用的单细胞分析方法，Linux CPU 离线运行
method_knowledge:
  enabled: true
  catalog_file: my-knowledge.json
  max_repositories: 2
  # 可选 methods: [Scanpy]：限制本轮自动追踪的仓库，其他线索仍记录。
target:
  os: linux
  architecture: amd64
  device: cpu
  offline: true
```

`catalog_file` 相对来源 YAML 解析。默认每篇最多追踪两个有明确版本的方法仓库，可配置 0–4；整个来源集合仍受总数和下载大小限制。不默认把一篇应用论文里所有软件装进同一环境。

## 哪个版本算对齐

1. 从使用段落保存原文页码与版本；参考文献中出现的版本不作为运行版本。
2. 查官方仓库的精确发布 tag，解析为 commit；找不到则记录缺口，不退回 HEAD。
3. Python 发行版还需要核对 PyPI 的同版本元信息、官方仓库身份和下载校验值。官方仓库迁移通过 GitHub 的 canonical identity 核实。
4. 能力计划、生成适配器都必须保留论文发行版的精确 pin。同一句中明确声明的 NumPy/pandas 等依赖也检查；不能把另一条流程的版本硬套过来。
5. 构建后在断网容器中读取真实安装版本，再执行实际数据；元信息匹配本身不是执行通过。

知识库中的 `latest_version` 与论文版本分别保存。当前官方文档可供导航；固定 commit 下的源码/文档是历史版本依据。未报告的传递依赖会选择可构建且实测兼容的固定版本，记录在 `installed-requirements.txt`；这不代表恢复了作者完整原始环境。

显式提供的仓库 commit 若与论文官方发布不同，会标记 `supplied_revision_conflict` 并阻止其被登记为论文版本已对齐。多篇论文对同一仓库要求不同版本时，应拆成独立来源任务；当前同一任务的相互冲突版本不会自动强行合并。

## 隔离历史依赖

知识库解析出的历史 Python 方法默认启用独立环境，分析镜像内的 `biotool` 使用该环境。控制端的较新 NumPy/Scanpy 不会覆盖论文版本。每个能力仍执行统一公共请求；不向请求增加方法专属必需参数。

所有构建、修复、安装版本和测试日志保留。修复可以调整依赖/API/路径；不得替换科学公式或用其他方法冒充。模型只参与构建，交付后不需要模型服务。Docker 构建可访问安装源，分析测试与 SIF 转换断网；这是两种不同阶段。

Docker 启动错误（退出码 125）、磁盘写入失败和明确的 daemon 断连单独报告 `E_RUNTIME_HOST`，停止该任务后续的模型修复和能力生成。恢复宿主后重新登记测试，不以修改算法绕过挂载或存储故障。构建前仍应确认 Docker 实际数据盘和输出盘都有足够空间；输出在 D 盘并不意味着 Docker 的内部数据也在 D 盘。

现在每轮构建前保存 `storage-preflight.json`，默认要求探测到的输出盘及 Docker Desktop 数据盘至少剩余 4 GiB；Windows 的数据目录链接会解析到实际磁盘。可信配置可设置 `minimum_build_free_bytes` 和 `storage_probe_paths`。这是最低余量检查，不是镜像体积预测，也没有为并发任务预留空间；非默认 Docker 存储位置应显式加入探测路径。

本机 Codex 的 WebSocket 连接在试验中重复超时后才能回退 HTTPS。可在可信 Agent 配置的 `model` 下设 `codex_transport: https`，使用相同登录与模型，通过专门的 HTTPS provider 避免这段等待；默认 `auto` 不改变既有连接行为。配置依据为[官方 provider 配置说明](https://developers.openai.com/codex/config-reference)。实际探测、失败配置尝试和后续模型调用分别保存在本轮记录中。

开发过程中若控制器修复使旧任务不能按冻结哈希续跑，可在**新输出目录**的可信 Agent 配置设置 `restart_from: <旧任务目录>`。这会检查来源清单、契约、接口配置、原始文件和选取的源码证据，再重新验证旧的模型分类计划；只复用证据，适配器重新生成，镜像重新构建并测试。`source-evidence-reuse.json` 明确登记父任务和人工重启，不能计作一次从零完成的全自动成功。来源或接口发生改变时拒绝复用。旧任务、失败和调用成本保留。

## 本轮应用论文试验

实验文件位于 `D:/BioPack/paper-knowledge-20261124`，新产物使用 D 盘以避免占满 E 盘。选择和比较标准在生成适配器前写入 `trial-protocol.json`；参考脚本为 `evaluation/paper_knowledge_reference.py`。试验只针对计算准备流程，不声称复现整篇论文的生物学结论。

两篇来源分别是[肺腺癌公共数据整合分析](https://www.frontiersin.org/journals/immunology/articles/10.3389/fimmu.2024.1366096/full)和[脊髓性肌萎缩症类器官实验](https://pmc.ncbi.nlm.nih.gov/articles/PMC12847787/)。第一篇也包含实验验证，分类为“分析为主”，不是纯计算论文。第二篇有湿实验及多条计算路线。具体完成状态、失败与补验命令见 [实测报告](application-paper-results.md)、`artifacts/paper-knowledge-acceptance.json` 和对应 trial 目录的 `state.json`。
