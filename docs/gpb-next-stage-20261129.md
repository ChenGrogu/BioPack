# 下一阶段交付：真实数据恢复与后续验证

本轮交付了 glmGamPoi 的开发修复、隔离候选 0.8.4rc4，以及可复制到干净 Linux 的人工操作包。原正式自动实验的 **4 通过 / 5 失败 / 3 前提阻塞**不变；11 月 29 日原始续轮的 **1 通过 / 3 失败**也不变。新恢复不能回填成全自动成功。

## 真实方法补验

glmGamPoi 1.18.0 固定来源为 `const-ae/glmGamPoi`，commit `cadcedbc6fc82651f99448077858821b47295272`。此前适配器把整数存储统一转换为 R double；保持原整数存储后，两份完整标准化真实输入均通过原来的独立参考比较，`rtol=1e-6, atol=1e-8` 未调整。源算法、模型、参数、样本设计和参考结果未修改。这是有记录的开发者数值传递修复，不是新的自动接入成功。

| 输入 | 规模 | 本轮证据 |
|---|---|---|
| Bottomly | 21 个生物样本 × 9,542 个基因 | Docker 与 SingularityCE helper；原方法比较通过 |
| Mammary luminal | 6 个生物样本 × 14,631 个基因 | Docker 与 SingularityCE helper；原方法比较通过 |

这些是既有完整标准化分析对象，不是未处理原始测序的全部基因；没有再用小型模拟输入代替。范围仍是此固定方法版本、设计与数值表示，不能据此断言任意整型/浮点、平台或数据规模都一致。超出 R integer 范围的整数存储明确拒绝，不静默切换数值路线。

第一次修复构建因 `FROM sha256:...` 被构建器解释为远端镜像而失败；第二次在 WSL 查询时超时。第三次使用核对过 ID 的本地标签构建并完成四项分析。全部尝试保留在 [本轮 artifacts](../artifacts/gpb-next-stage-20261129/)。两次早期失败不是科学分析失败，也不被删掉。

交付方法包位于 `D:/BioPack/gpb-next-stage-20261129/glmgampoi-dtype-recovery-03/`，包含 Docker 归档、原生 SIF、修复补丁、原样请求和数据、软件版本清单、离线启动器和校验索引。该包已加入方法库。独立 Linux 启动器另在完整 Bottomly 输入上通过 Docker 分析和原方法比较；这次额外启动不是第三个数据集。生产网页控制端仍为 0.8.3。

```bash
cd /path/to/glmgampoi-dtype-recovery-03
python3 run.py --request examples/bottomly_21_mice/request.json --runtime docker --output results/bottomly
python3 run.py --request examples/mammary_luminal_6/request.json --runtime singularity --output results/mammary
```

第二条在目标机有相应运行时时使用。本轮实际 SIF 证据来自非 root、断网的 SingularityCE Docker Linux helper；直接宿主/HPC 和 Apptainer 分别仍为 `not_run`。

另用历史 bulk arena 的字节相同请求进行增量检查，输入文件校验值、参数、执行配置和读取器不变，只替换方法。结果见 [精确请求记录](../artifacts/gpb-next-stage-20261129/glmgampoi-exact-arena-01/report.json)。历史比较方法是 PyDESeq2、edgeR 与 limma–voom；每种方法只与自己的独立原实现比较，不要求四种算法得到同一数值。这是同一批数据的接口替换验证，不能增加生物数据集数或独立自动尝试数。

## 候选程序及边界

0.8.4rc4 在 `.development/gpb-0.8.4rc4/` 独立开发，未覆盖网页或旧冻结程序。发现阶段不再凭旧的硬编码清单声称基础环境已安装哪些版本；匹配和输入检查完成、确认需要生成后，才探测实际基础镜像的桥接环境并传给生成器。仅分类、无匹配能力、无效输入或完整方法复用不会因此提前要求 Docker。

公开上下文明示：`execution.cpus/memory_mb/timeout_seconds` 是资源上限，算法线程和 BLAS 设置另记；单线程算法仍可在 `cpus=4` 上限下运行。数值存储、科学数据尺度、强制资源限制和实测用量也分别记录。该上下文已用真实容器元数据检查，但尚未做修改后新的 LLM 自动封装重放，不能声称已消除模型产生错误限制的可能。

回归检查为 **788 通过、2 跳过**；独立 wheel 安装后的 69 项实际文件检查通过。目录完整性检查通过，仍为 40 个初始任务族、91 个 profile、0 个生命周期 `validated`；draft 数量不计作完整方法支持。人工辅助工具另有 8 项纯工程单元检查，涵盖文件篡改、路径越界、计时停止/超限、旧 SIF、导出中断和跨机器路径映射；这些不属于人工参与者或科学分析。

程序包、源码包与本轮补充材料索引见 [交付索引](../artifacts/gpb-next-stage-20261129/delivery-03/index.json)。候选 wheel 沿用项目安装命令；人工封装对照现已取消，不再安排操作者执行。最后一次 CLI 检查曾因 WSL 警告的字符编码造成捕获失败；改用原始字节日志后复核，先前捕获失败和首次交付前置检查失败均保留，不影响已完成的科学分析。

## 已取消的人工封装对照

按用户最新要求，不再安排三个病例、计时、提交或协调者验收，也不等待人工结果。此前准备的公共包 `D:/BioPack/human-linux-20261129-02/` 和原冻结协调者环境仅作历史归档，文件及校验值不变；没有真实人工活动或结果。历史步骤不再是当前执行任务。范围调整见 [调整说明](../evaluation/publication_scope_20261129.json)。

## 后续实施

1. 对候选的资源语义传递做一次单独冻结的开发重放，记录 LLM 实际行为；不把已有方法重放当未见方法。
2. 汇总 scRNA 注释、bulk RNA 差异表达和 ATAC 表征三个核心方法集合的证据，分别展示识别、环境、接口、原方法一致性和同请求调用。既有 MultiVI/pycisTopic 失败继续保留。
3. 完成可实施的离线交付工程检查；独立来源标签复核仍按真实审阅状态报告，不由 Agent 代造。此项不同于已取消的人工封装实验。
4. 按实际自动实验记录形成结果图、表、运行耗时/成本分母和正文，不再等待人工对照。外部直接 SIF/HPC 未测则明确写未测；不以 helper 验收代替。不宣称自动封装普遍优于通用 Agent，也不把开发恢复加进正式成功率。
