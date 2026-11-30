# 相关工作与本文边界

核对日期：2026-11-26。这是依据正式论文和官方资料更新的写作材料，不增加实验成功数；原实验方案与冻结材料保持不变。引用文件见[本轮参考文献](../research/manuscript-references-20261126/README.md)。

| 工作 | 已有能力及证据 | 本文应当怎样定位 |
|---|---|---|
| Paper2Agent | 将论文及代码转为可交互的Agent，通过生成并运行测试改善MCP工具，展示科学分析应用。[Nature正式论文](https://doi.org/10.1038/s41586-026-11044-y) | 承认其来源解析、工具生成和执行测试；本文关注生成的方法包是否满足事先给定的共同输入输出，以及能否用同一请求进入方法比较 |
| Repo2Run | 迭代生成Docker环境、运行仓库测试并利用反馈修复。[NeurIPS正式论文](https://proceedings.neurips.cc/paper_files/paper/2025/hash/2f2b1d6bbd50865eca40e2774a057eef-Abstract-Conference.html) | 环境恢复是相关基础；本文分别评价环境可用、分析输出合格和原方法一致性，暖环境对照不能支持冷启动安装优势 |
| Open Problems | 提供正式定义的单细胞任务、公共数据、指标和方法评测。[Nature Biotechnology论文](https://doi.org/10.1038/s41587-025-02694-w) | 统一任务定义和benchmark本身已有先例；本文研究将选定的新实现准备成此类可比较组件的过程 |
| Omnibenchmark | 用版本化模块与执行规范组织可扩展、可复现的方法评测。[arXiv v3](https://arxiv.org/abs/2409.17038v3) | 方法arena的编排不作为首创；本文关注来源到可离线复用的方法包，并记录实际接入和再利用证据 |

本文精简主张是：**帮助研究者把选定的RNA/ATAC分析实现变成有明确数据要求、可独立运行、可在同一任务内替换的方法包，并将这些包用于日常分析和方法评测。** 版本检索和来源关系记录服务于这一过程，不宣称新的检索或知识图谱算法。网页、镜像数量和目录条目是工程可用性信息。

正式对照的Generic条件是同模型、同公开材料下的受控实现，不是Paper2Agent或Repo2Run官方系统。没有运行官方系统的完整对照时，不能写成“胜过Paper2Agent/Repo2Run”。同样，当前并未完成与Open Problems或Omnibenchmark的原生格式集成。跨系统性能数字、基准题目与本项目的完整交付终点不同，不直接比较或合并。

可用于英文正文的短段落：

Recent systems support complementary parts of scientific software reuse. Paper2Agent turns papers and their associated resources into interactive agents and tests the generated tools, whereas Repo2Run automates the construction of executable repository environments. Open Problems formalizes single-cell analysis tasks and their evaluation, and Omnibenchmark supports modular, versioned benchmark execution. BioPack examines the preparation step between selecting an implementation and using it as a comparable analysis component: matching a documented workflow to a shared input/output specification, building an offline method package, and checking its outputs against the original implementation. Its evaluation therefore separates environment availability, data compatibility, original-method agreement and reuse of byte-identical requests. These goals complement existing agent and benchmark platforms; they do not establish superiority over those platforms without direct, comparable experiments.

对应引用键：`paper2agent`、`repo2run`、`open_problems`、`omnibenchmark`。完整方法部分仍需引用具体算法和数据，不能用平台论文代替原方法引用。
