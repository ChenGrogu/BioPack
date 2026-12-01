# BioPack GPB 小工具文章排图与正文设计

**最新增补：第七组单细胞基础模型。** 图2能力分支、耗时点图和成功率横条加入scGPT、Geneformer、scFoundation，合计17个预选方法；基础模型展示“表达矩阵→预训练模型→细胞表示”，沿用无方格设计。权重下载、环境构建、模型加载及推理分别计时。参见 [更新方案](gpb-capability-study-20261129.md) 与 [v2候选表](../artifacts/gpb-capability-design-20261129-v2/candidate-methods.tsv)。新增模型当前未运行，不改变既有验收。

**2026-11-29 当前范围调整：** 按用户要求取消人工封装对照，不再安排操作者、计时或人工效率比较，也不作为论文验收条件。人工复现的操作负担仅作定性背景；独立原方法比较、开发介入记录和来源标签独立复核不受影响。详见 [范围调整](publication-scope-20261129.md)。下方旧日期记录保留当时状态，不构成新增人工实验待办。

**2026-11-29，最新用户修订优先于下方各版：** 图1保留；图2改为六类代表方法、逐方法耗时点图及成功率横条；图3改为近期复合研究与2020年分析论文的两条流程及时间线。用户明确不采用方格矩阵，前版图2b/c和图3不再作为主图。见 [新叙事、14方法候选与补验清单](gpb-capability-study-20261129.md) 和 [结构化准备状态](../artifacts/gpb-capability-design-20261129/readiness.json)。这些是设计与证据整理，未冒充新的容器实验或完成的新结果图。

**用户已选定图 1；图 2/3 重新构思并完成：** 图 1 固定为 [原生图＋可编辑文字 SVG](../figures/gpb-20261129-original-editable/BioPack_original_editable_text.svg)。新版 [图 2](../figures/gpb-20261129-results-redesign/Fig2_reuse_and_real_outputs.svg) 聚焦“实际使用与真实输出”，展示原请求接入新方法、九个注释指标和完整 Bottomly 火山图；新版 [图 3](../figures/gpb-20261129-results-redesign/Fig3_validation_and_limits.svg) 聚焦分层验证，纳入已结束的四次来源优先尝试及两次单列开发重放，保留历史 4/5/3，并区分扩展审计与开发修订。见 [设计说明](../figures/gpb-20261129-results-redesign/README.md) 和 [稿件图注](../figures/gpb-20261129-results-redesign/captions.md)。旧界面截图保留为补充操作说明候选；不改变原实验、失败或软件状态。下方早期方案和当时状态供追溯。

**图 1 agent 工作区修订 v6：** 合并旧 a、c，展开来源阅读、接口与数据检查、适配构建、反馈修复；独立原方法比较置于 agent 回路之外。b 改用具有结构化结果和图形汇总的共享读取器；BioPack 字标融合 agent 和文档/容器元素，logo 采用位图，其余图件结构保留编辑能力。见 [新版图 1](../figures/gpb-20261129-v6/Fig1_BioPack_agent_workbench.svg) 和 [交付说明](../figures/gpb-20261129-v6/README.md)。

**图 1 论文主张修订 v5：** 根据“未体现论文主题和工具价值”的反馈，将视觉主线改为“来源 → 可复用组学方法包 → 单独分析及共同方法比较”。a 明确包的组成，b 突出相同请求、同接口方法与共享结果读取器，c 展示来源追溯、数据检查和独立原方法对照。见 [新版图 1](../figures/gpb-20261129-v5/Fig1_BioPack_reusable_methods.svg)、[设计与证据边界](../figures/gpb-20261129-v5/design-contract.md) 和 [图注](../figures/gpb-20261129-v5/caption.md)。不添加未测的速度、成功率或人工效率优势。

**图 1 投稿排版修订 v4：** 改为 a、b、c 三个分面，图内无小字限定注释，自绘标签统一 Arial；BioPack 标志改为“论文与仓库 → agent → 镜像”的原生矢量图形，Docker 与 Apptainer 保留官方原始标志。见 [新版图 1](../figures/gpb-20261129-v4/Fig1_BioPack_publication.svg)、[BioPack 标志](../figures/gpb-20261129-v4/BioPack-agent-logo.svg) 和 [交付说明](../figures/gpb-20261129-v4/README.md)。前三版保留。

**图 1 清晰化修订 v3：** 根据用户反馈，改为四个编号步骤与简短说明，并加入官方 Docker/Apptainer 标识和 `.sif` 格式图标；新设计折角 B 形 BioPack 标志。见 [新版图 1](../figures/gpb-20261129-v3/Fig1_BioPack_clear.svg) 与 [标志和交付说明](../figures/gpb-20261129-v3/README.md)。此为图件和品牌设计，未修改软件界面或验收状态。

**图 1 视觉修订 v2：** 已按“先 image-gen 构思、再可编辑矢量重绘”的要求生成 [新版图 1](../figures/gpb-20261129-v2/Fig1_BioPack_visual.svg) 与 [说明和图注](../figures/gpb-20261129-v2/README.md)。以论文、代码、数据矩阵、适配接口、软件层、方法包和独立对照示意替换大段文字；未改变任何科学结果。

**2026-11-29 制图更新：** 根据后续讨论，已按“三张主图＋一张主表”的方向生成 [第一版图件](../figures/gpb-20261129-v1/README.md)：Fig. 1 可编辑流程图、Fig. 2 历史使用界面展示、Fig. 3 验证证据，以及 Fig. S1 注释结果。下方保留最初两图方案供追溯。Fig. 2 使用已记录的中文界面和合成输入，未冒充真实数据用户实验；本轮未生成主表、未运行新的科学实验。

日期：2026-11-29。版本：设计稿 v1。本文基于已经记录的结果安排写作和排图，不是新增实验验收。沿用 [GPB 投稿范围建议](gpb-application-note-plan-20261129.md)，补入当天核心接口审计发现的问题。原实验方案、稿件、图和失败记录保留。

## 1. 投稿定位与一句话主线

建议按 **Application note** 准备。GPB 官方说明为 4–6 页，摘要不超过 200 词；两张主图加一张主表是本文的编辑策略，不是期刊图表限额。正文暂以约 2400–2800 英文词控制，最终根据版面调整。[GPB 作者指南](https://academic.oup.com/gpb/pages/general-instructions)

建议题目：**BioPack: preparing reusable omics method packages from papers and repositories**。

中文工作题目：**BioPack：从论文和仓库准备可复用的组学分析方法包**。

核心叙事：研究者选定一个组学方法后，BioPack 协助固定来源与版本、声明输入输出、准备适配和容器，并保存实际分析及原方法比较的记录；接受的方法包可用于自己的数据，也可进入同任务的方法比较流程。

主文以 scRNA 注释和 bulk RNA 差异表达作为完整示例，scATAC 提供跨模态扩展证据。项目的六类科学场景仍保留，但不平均分配正文篇幅，不将目录覆盖写成已完成验证覆盖。Arena 是方法包复用的应用，不另立一个大型评测平台主张。

目前可以支持的是“已经接受的方法包具有可复用性”。自动接入仍有失败，数据检查仍有漏检；不能把文章写成普遍全自动、全面保障科学正确性或优于通用 Agent 的工具。

## 2. 证据口径先固定

| 证据集 | 已有结果 | 在文章中的用途 |
|---|---|---|
| 两个恢复后的 RNA arena | 2 任务 × 3 方法 × 3 输入 × 2 运行时，共 36 格；20 新执行、16 复用；各格输出及独立原方法比较通过 | Fig. 2A，证明已接受包的请求复用与运行；属于开发恢复 |
| 初始三任务实验 | 旧稿另有 36 次分析，包含注释、bulk RNA 和 ATAC 的初始组件 | 与上行存在重叠，不能相加为 72 次独立分析；主图优先使用上行，ATAC 单列补充 |
| 早期输入诊断 | 内容检查接受 18/18 合法请求，拒绝 18/18 对应异常请求；仅结构检查接受全部 36 个 | Fig. 2C，限于该固定检查集 |
| 2026-11-29 扩展诊断 | 冻结规则接受 3/3 对照；9 个异常中拒绝 2 个、错误接纳 7 个 | 同在 Fig. 2C，揭示检查覆盖缺口；不可藏在旧结果之后 |
| 原正式自动接入 | 四方法家族 × 三条件，共 12 条计划：4 通过、5 失败、3 前提阻塞 | Fig. 2D；实际生成尝试为 9 次，计划分母仍是 12 |
| 候选补充规则 | 扩展诊断 10/12 符合预期；一个合法 ATAC 对照执行出错，另一个异常被拒绝但错误码不符合预期 | 补充诊断，未部署，不能替代冻结规则或宣称修复完成 |
| 当前独立移交证据 | 人工封装实验已取消，不设置操作者效率面板；SIF 的 helper 执行与直接 HPC 执行不同 | 不画节省工时、用户满意度、HPC 普适性图 |

扩展诊断来自 [core-audit-01/report.json](../artifacts/gpb-implementation-20261129/core-audit-01/report.json)。候选规则拒绝全部九个异常，但 bulk 的 empty_sample_id 返回 E_DESIGN 而非预期 E_ID；合法 ATAC 对照为 execution_error。冻结规则的二元接纳/拒绝结果为 5/12 正确，若同时要求预期错误码则为 4/12；两种口径必须区分。上述计数按三个 control 与九个异常逐行汇总。该实验修改真实完整文件的声明或身份字段，是数据检查诊断，不是新增生物学分析。

两个恢复 arena 的 36 格仅有 18 个独特方法–输入组合，两个运行时不是独立生物学重复。18 份独立原方法拟合中，本轮新增两份，其余复用。精确来源见 [acceptance.json](../artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json) 与 [已有图注](../artifacts/training-recovery-20261127/arena-figure-02/caption.md)。

## 3. Figure 1：一个方法包如何形成并被重复使用

英文图题：**BioPack prepares reusable method packages with explicit inputs, outputs and execution evidence.**

这张图回答“用户交给工具什么、得到什么、为什么以后能重复使用”。避免堆满模块名，避免把知识库规模作为中心视觉。

建议双栏宽、约 180 × 115 mm 的设计画布；这是初始排版尺寸，最终按期刊制图规格调整。

```text
┌──────────────────────────────────────────────────────────────┐
│ A  用户输入 → 来源发现与版本 → 标准接口匹配 → 适配与环境准备  │
│    论文/仓库    证据与资产       科学前提       复用或构建      │
├────────────────────────────────────┬─────────────────────────┤
│ B  方法包及分层检查                 │ C  同一包，两种使用     │
│ 固定程序 · 输入输出说明 · 资产      │ 自己的数据 → 分析结果   │
│ OCI/SIF · 运行说明 · 尝试记录       │ 相同请求 → 方法比较     │
│ 构建 / 执行 / 输出 / 原方法比较     │ 研究者确定数据和指标    │
└────────────────────────────────────┴─────────────────────────┘
```

**1A，约上方 40%。** 以四段横向流程表达来源发现、接口匹配、适配、环境构建。源代码与文献连入“证据”，用户数据及来源说明连入“接口匹配”。有界修复箭头只回到适配/环境准备，不回到科学判据。来源发现、适配器和运行时传输保持独立，不合成一个无边界的“AI engine”。

**1B，左下约 60% 宽。** 方法包画成一个文件夹：版本与来源、适配器、输入输出规范、资产、OCI/SIF、启动命令与记录。同一方法的常用流程并列放在包内，例如 QC/normalization，不按函数拆出多个“方法”。下方四个小检查块分别写 construction、execution、output checks、original-method comparison，明确每层都有单独状态，不使用无条件全绿勾号。

**1C，右下约 40% 宽。** 方法包分流到单次科研分析和同任务方法比较。比较支路画“相同请求 → 方法 A/B/C → 共同结果读取器”；在箭头旁写条件：identical interface ID and satisfied prerequisites。独立原方法支路与适配器支路分开。运行镜像旁标明 offline execution, no model required；研究者侧标注选择数据、划分、参数政策和指标。

图注草稿：BioPack links selected papers and repositories to versioned implementations and explicit input and output specifications. Adapters and compatible environments are prepared through a bounded packaging process. Construction, execution, output checks and comparison with independently called original methods are recorded separately. Accepted packages support individual analyses and task-specific comparisons. Request interchangeability requires an identical interface identifier and satisfied scientific prerequisites; evaluation design remains the researcher's responsibility.

可复用 [现有框架图](../artifacts/formal-recovery-20261126/paper-replot-081-03/figure1/figure1.svg) 的矢量元素，但应减少历史模块与目录数字，保留旧版不覆盖。真实界面截图放补充使用流程，避免主图变成截图拼贴。

## 4. Figure 2：可复用性、实际输出与可靠性边界

英文图题：**Recorded analyses demonstrate package reuse and delineate current validation limits.**

建议双栏宽、约 180 × 165 mm，四面板。证据优先于装饰，不用假数据占位成“结果图”。

```text
┌──────────────────────────────┬───────────────────────────────┐
│ A  方法 × 输入 × 运行时矩阵  │ B  注释实例的实际分析输出     │
│ 两个 RNA 任务，36 格         │ 三方法 × 三输入的 macro-F1   │
│ N/R 区分新执行与复用         │ 展示数据依赖，不作总体排名    │
├──────────────────────────────┼───────────────────────────────┤
│ C  两批输入诊断分开展示      │ D  正式自动接入的全部结局     │
│ 早期 18 对 + 扩展 12 项      │ 四家族 × 三条件，12 格        │
│ 正确接受 / 正确拒绝 / 漏检   │ P/F/B，4 通过、5 失败、3 阻塞 │
└──────────────────────────────┴───────────────────────────────┘
```

| 面板 | 具体绘法 | 必须随图显示的解释 | 直接数据来源 |
|---|---|---|---|
| 2A | 两个分组的小矩阵，行是三种方法，列按三份输入分组，每组 Docker/SingularityCE 两格；格内 N/R，角标表示原方法比较通过 | 36 runtime cells; 18 method–input pairs; 20 new / 16 reused；SIF in Linux helper | recovered-arena-summary-01/acceptance.json；沿用 arena-figure-02 的来源绑定 |
| 2B | 横轴 macro-F1，范围 0–1；纵轴三份输入；三种方法用颜色和点形区分，九点，不加细胞 bootstrap 或无依据误差线 | 已发表标签一致性；未分配但有标签细胞留在分母；独立研究与同研究供体分开说明 | 同一 acceptance 的 annotation metrics，按方法–请求去重运行时；覆盖率与标签映射放补充 |
| 2C | 两个明确分隔的检查集，展示合法接纳与异常拒绝的分子/分母；早期列内容检查/仅结构检查，扩展集列冻结规则；异常错误接纳单独用橙色块 | 早期 18/18 与 18/18；扩展合法 3/3、异常拒绝 2/9、漏检 7/9；不同测试集不合并算百分比 | 旧 figure2/evidence.json 的 semantic 字段 + core-audit-01/report.json/md |
| 2D | 4 行方法家族 × 3 列条件，P/F/B 加颜色；旁注三条件通过数 1/4、1/4、2/4 | full / generic / no internal checks；blocked 保留分母；这是历史冻结终点 | heldout-batch-plan-04/batch.json 与旧 figure2/evidence.json 的 formal_rows |

2A 的方法：scmap、SingleR、scPred；PyDESeq2、edgeR、limma–voom。注释三输入：Muraro、Segerstolpe、Baron 第四供体；bulk 三输入：Bottomly 21 mice、GSE60450 luminal 六样本、同研究 basal 六样本。不能以方法名相近推定接口相同，制图读取记录中的完整接口 ID。

2B 先核对九个独特方法–输入组合的指标齐全、标签与分母政策一致，再出数值图。旧图只含 scmap/SingleR，不能直接补画未经提取的 scPred 数值。若恢复报告无法满足同口径核对，先保留有证据的两方法六点，并明确范围；不插值或从图片估读。

2D 的固定行：scPred = F/P/P；limma–voom = F/F/P；pycisTopic = B/B/B；MACS3 = P/F/F，列顺序为 Full/Generic/去内部检查。该结果不支持 Full 具有成功率优势。后续 pycisTopic 开发尝试另列，不更新这些格子。

图注草稿：Accepted components were reused across two RNA analysis tasks, comprising 18 method–input pairs and 36 runtime cells; 20 cells were newly executed and 16 reused accepted results. Annotation scores describe agreement with published labels under the fixed evaluation policy. Input diagnostics are shown separately for the original paired test set and a later expanded audit, which exposed seven incorrectly accepted altered inputs under the frozen rules. The original automatic packaging comparison retains all 12 planned conditions, including four passes, five failures and three prerequisite blocks. Development recovery, runtime repeats and diagnostic cases do not constitute additional independent biological studies.

旧版 Fig. 2 的 ATAC 种子差异移到 Fig. S3：其近零 Gram 距离有技术解释价值，但难以承担主文“对科研用户有何用”的核心证据。不同方法的原始 embedding 坐标不得直接作一致性散点图。

## 5. Table 1：展示范围与实际交付

英文表题：**Representative workflows, reusable interfaces and verification scope.**

主表建议按任务分组、列出约 8–10 个代表方法/用法；同一方法多个主流用法在同格列出，不膨胀方法数量。主展示六个 RNA 方法、两个 ATAC 方法，可加一个 Tangram 空间实例；其余及所有失败进入补充总表，并在正文指向该表。

主表列：Task and workflow；Method and installed version；Input meaning and interface；Public input scope；Container execution and original-method comparison；Adaptation provenance and limitation。宽度不足时把完整接口字符串移到表下注释，正文表中保留短编号并映射到补充表。

每行版本必须读取实际软件清单，不能从软件官网补最新版本。执行状态按该用法和对应输入填写，不把“有 SIF 文件”写成“SIF 已分析通过”。开发者编写、模型生成、后续工程修复分别注明。表题不使用 validated methods，因为方法用法通过若干检查不等于整个 profile 生命周期已 validated。

## 6. 正文结构及每节要说清的话

以下是写作提纲，正式正文转换成连贯段落。词数是内部目标，不是期刊要求。

| 段落/章节 | 建议英文词数 | 段落任务与证据 |
|---|---:|---|
| Abstract | 170–190 | 障碍一句、工具两句、复用结果两句、检查与自动化边界一句、用途一句；不堆所有方法名，不预填人工效率 |
| Introduction | 350–400 | 第 1 段：从论文选中方法到新数据运行的具体障碍。第 2 段：容器、代码 Agent、标准评测各解决部分问题。第 3 段：提出“带数据前提和执行记录的方法包”这一工作单位，说明本文范围 |
| Design and implementation | 550–650 | 依次写来源/版本、标准接口与显式转换、适配与共享环境、分层验证和离线交付；对应 Fig. 1。研究者责任与运行时传输边界在此解释 |
| Reuse on public omics inputs | 450–500 | 先交代方法、真实完整输入与分析单位，再写 36 格及原方法比较；给注释结果作为共同读取器的应用示例；Fig. 2A/B、Table 1 |
| Data checks and automatic packaging outcomes | 400–450 | 分开写早期诊断、扩展审计漏检、历史正式自动结果；不将检查策略实验等同于 Agent 优劣；Fig. 2C/D |
| Discussion and limitations | 350–400 | 明确用户可获得的复用能力；解释人工介入、来源与检查覆盖、helper 环境、未测用户效率和当前自动化限制；不提出新算法准确率贡献 |
| Availability | 100–150 | 真实公共源码地址、许可、版本、镜像及数据获取、参考脚本与完整尝试归档；尚无地址/DOI 时只留作者待填项 |

建议 Results 的英文小标题：**Reusable components for annotation and differential analysis**；**Data checks expose both supported cases and remaining gaps**；**Automatic packaging outcomes under frozen conditions**。若版面紧，可合并后两节。

引言最后一段的工作句可用：Here we present BioPack, a tool for preparing selected omics workflows as reusable method packages with version records, explicit input and output specifications, and execution evidence. We evaluate reuse on public inputs and report data-checking and automatic-packaging outcomes separately.

摘要重点应按“18 个方法–输入组合、两种运行时”表述复用规模，避免只写一个看似很大的 36。正式 4/5/3 若放摘要，应明确是 method–condition combinations，不能写 12 个独立方法。

## 7. 补充材料编排

| 材料 | 内容 | 用途 |
|---|---|---|
| Fig. S1 | 真实用户操作流程与少量界面截图：来源、输入检查、下载、执行、读结果 | 说明怎样使用，不代替真实用户研究 |
| Fig. S2 | 各类原方法一致性、注释覆盖率/分母、bulk 效应与描述性输出 | 支持调用忠实；不同方法之间不要求相同结果 |
| Fig. S3 | scATAC 实际运行与种子稳定性；空间 RNA 真实案例 | 显示跨任务范围，保持指标及尺度原定义 |
| Fig. S4 | 原尝试、环境故障、开发修复与重试的分层时间线；MultiVI 历史差异 | 清晰区分原失败与后续恢复，不涂改原终点 |
| Table S1 | 全部方法、用法、版本、接口、适配来源、参考资产与状态 | 包含未通过、阻塞、未运行；目录 draft 单独列 |
| Table S2 | 数据 accession、来源研究、供体/样本、纳入过滤、标签隔离、请求和输入哈希 | 明确研究与技术重复单位 |
| Table S3 | 所有正式与开发尝试、模型、预算、工具权限、实际费用已知/未知、介入 | 防止只展示成功案例；新旧开发版本分别报告 |
| Table S4 | 数据检查逐例结果、预期错误、漏检；候选规则与 ATAC 执行错误 | 原有 18 对、新扩展 12 项、39 项便携例证各自单列 |
| Table S5 | 独立原方法脚本、冻结容差、运行时、环境与镜像清单、离线启动 | 能定位原始执行和结果，不只给汇总百分比 |

图形摘要可由 Fig. 1 精简为“来源 → 方法包 → 自己的数据/方法比较”三个节点，投稿阶段再核对期刊是否要求；目前不额外扩展一个没有证据的新故事。

## 8. 视觉规范与出图顺序

先完成 Fig. 2 的证据表，再精简 Fig. 1。每张定量图输出逐行 TSV、来源路径和 SHA256、绘图脚本、SVG/PDF、PNG 预览及图注；最终分辨率与格式按投稿系统要求导出。正文图中文字使用英文，保持可编辑，缩至实际栏宽检查字号、换行与图例。

概念流程使用深蓝与灰，条件或任务用有限色彩区分。通过/失败/阻塞同时使用 P/F/B 或文字，避免仅靠红绿。新执行/复用使用 N/R，颜色不要同时承担运行时、任务、状态三种含义。未测项留明确 not_run，不画成零值。

实际出图第一步：从上述机器报告提取 36 行运行记录、去重后的注释指标、两批诊断逐例结果和 12 行正式结局；核对来源与统计单位。第二步：重排 Fig. 2，并把旧 ATAC 面板转补充图。第三步：依据 Fig. 2 写 Results，再写设计、引言、讨论，最后写摘要。

现有图可复用，但不能把不同日期的验收状态拼成一个仿佛同时冻结的试验。新的图目录应独立创建，旧图和原始记录全部保留。

## 9. 当前最值得补齐的证据

优先解决核心接口定义缺口和已发现的错误接纳，并以新版本、新诊断记录验证；原冻结规则及其失效结果继续报告。再完成干净环境的离线交付工程检查和独立来源复核，不安排操作者封装或计时实验。若保留自动接入作为核心卖点，按既有 GPB 计划另外冻结未预写适配器的新方法验证，不能以暴露方法的开发修复替代。

不需要为当前排图继续扩大组学方向或重复相同成功运行。已有材料可以开始正文和证据图制作，但目前不是“投稿验收已完成”。无论后续能否补实验，都应保留 Fig. 2C 的漏检与 Fig. 2D 的历史失败，按最终证据调整主张强度。
