# 版本证据检索与输入输出规范约束适配

BioPack 0.7 在现有来源解析、接口和构建流程中增加结构化适配计划。它使用本地词项检索和 SQLite 关系记录，不要求向量服务或图数据库。模型仍负责解释方法文档；程序检查映射完整性、显式冲突、引用位置、输入内容和计划是否被修改。映射检查通过不等于原方法一致性已经通过。

## 用户入口

新提交的识别/封装任务会保存 `evidence-index.json`、`evidence-snapshot.json`、`evidence.sqlite3` 和 `contract-plans.json`。网页任务的“来源与接口”展示映射结论、转换步骤，以及带来源和版本过滤的证据检索。查询只读，不启动容器或调用模型。

```powershell
.\.venv\Scripts\biopack.exe evidence --job D:/BioPack/contract-planning-20261124/trial-2 --query "counts calculate_qc_metrics"
.\.venv\Scripts\biopack.exe evidence --job D:/BioPack/contract-planning-20261124/trial-2 --query counts --revision 2e98705347ea484c36caa9ba10de1987b09081bf
```

`--job` 指包含证据索引的任务输出目录；可以同时指定 `--source` 与 `--revision`。找不到指定版本时返回空结果，不改用最新版。历史任务不自动重写分类，也不会获得未经执行的映射通过状态。

## 检索与关系记录

索引只接收已经捕获的来源材料，包括固定提交下选取的源码/文档和 PDF 分页文本。每个片段记录来源身份、请求版本、不可变提交或快照、文件、页码、行号、文档校验值和是否截断。检索先筛选来源/版本，再使用词项相关性排序。模型的发现和生成阶段收到限定长度的证据摘录（文本总预算 90,000 字符）；原始捕获材料保留在磁盘并用于引用校验。未检索到的内容不能判定为方法没有该功能。

关系记录包括来源、证据、主要用法、能力、输入输出规范、环境要求、资产、执行记录和实际记录的镜像 ID。`proposes_contract` 只是带状态的匹配主张；声明环境不代表已安装，要求资产不代表已验证。数据库不是训练好的知识图谱模型，也不提供未实测的图推理收益。

0.7.1 增加 `biopack relations --job JOB --node capability:CAPABILITY --depth 2`，以及任务“来源与接口”中的“查看来源、环境与验收关联”。查询限制深度和节点数、只读且不调用模型。新索引校验全部关系记录；旧索引仍可读，但明确显示未保存关系校验值。校验值不是数字签名。论文框架与当前代码映射见 [架构说明](architecture.md)和 [框架图](../figures/framework/biopack_framework_en.pdf)。

现有 464 方法目录继续负责文献/官方仓库导航和历史版本定位。本轮索引范围是单个任务已经捕获的材料，尚未提供跨全部任务的全局全文搜索或 embedding 检索；未收录方法继续沿原有仓库解析流程处理。

## 固定的适配计划

发现阶段需要生成 `interface_mapping`：

- 每个公共输入对应的原方法参数，以及模态、尺度、单位、对象类型等固定语义的接受范围与原文证据。
- 每个公开参数和核心结果字段对应的原方法参数/结果。
- 明确的输入选择或转换：原样使用、选择声明层、按 ID 重排、转置、原方法需要的稠密化，或有来源依据的原方法内部预处理。
- 无法核实的条件和限制。

程序从实际 schema 解析要求，拒绝重复字段、虚构公共输入/参数、跨无关来源借用引用、引用原文不存在，以及方法接受范围无法覆盖公共接口的情况。缺少证据标为 `ambiguous_profile`；明确冲突标为 `incompatible_profile`。新自定义接口先由已有声明式编译器生成，再补充映射，不能为通过测试而修改已冻结接口。

计划哈希绑定接口及解析后的 schema、来源快照、字段映射和转换。生成器读取该计划；每次修复前复核计划、接口、请求与输入字节。源码复制进构建上下文之前再次校验已捕获文件。新镜像的工具描述包含计划，运行时再次校验计划与接口，并将计划和实际预处理分别写入 provenance。

这是约束检查，不是自动证明任意 Python/R 程序正确。模型对引用的科学解释仍可能出错；实际转换由生成的适配器完成，不能仅凭计划中的转换名称声称已保持数值。输出验证及独立原方法比较继续负责发现这些问题。

## 先检查输入，再生成或复用

新的已匹配计划会先用现有注册验证器读取全部测试请求的真实文件。尺度、矩阵 ID、配对、重复设计等检查按对应 contract 执行。每个请求都保留结论，不在第一个错误后丢弃其余记录。失败时写入 `input-preflight.json`，停止该能力的生成和容器复用，不让模型修改用户数据来通过。

```powershell
.\.venv\Scripts\biopack.exe plan-check --plan PATH/TO/execution-plan.json --request PATH/TO/job-a.json --request PATH/TO/job-b.json --output preflight.json
```

请求路径仍相对其文件位置解析。文件和请求的语义元数据一致只能证明记录一致，不能独立证明生物来源真实，报告会保留这一边界。检查通过后，环境复用继续使用 0.6 的版本/资产规则；它不会自动继承原方法一致性和其他运行时的通过状态。

自定义接口的独立预检需加 `--interfaces PATH/TO/interface-configuration.json`，使用规划时保存的同一配置；也可沿用 `BIOPACK_INTERFACES_FILE`。配置更改造成计划不一致时会拒绝执行。

## 本轮验证与后续工作

软件验证覆盖固定版本查询、错误版本不回退、源码/PDF 定位、映射缺失与冲突、引用伪造、无关来源、输入尺度/层错误及冻结计划/请求变化。真实模型开发试验使用历史固定的 Scanpy 1.9.1 来源和两个 PBMC 子集；实际结果见 `artifacts/contract-planning-acceptance.json`。旧来源属于开发集，不计为独立未见方法验收。

Docker daemon 当前不可达，因此本轮新代码没有完成镜像构建和容器执行验收。原方法忠实性不能从输入预检或生成语法检查推断。已有交付包保持原记录，不重写为 0.7 验收通过。

实际开发试验有两次尝试：trial-1 在环境规划修复前触发上下文预算限制；增加通用检索长度预算后，trial-2 用 3 次真实 `gpt-6-astra` 调用完成发现、一次环境规划修复及适配器生成，耗时 284.093 秒。两份真实 PBMC 子集预检通过；生成代码仅检查语法及依赖约束，没有在宿主执行。两个试验都保存了冻结代码/规范校验值和模型用量，费用未采集。开发者选取了开发案例并修改通用检索实现，不能计为独立的全自动未见方法成功。

工作台“任务与记录”中新增“Scanpy 1.9.1: RNA counts 逐细胞质量评估与最低阈值筛选”的**研发记录导入**。打开“来源与接口”可查看映射、实际输入、构建及原方法一致性的独立状态，检索固定版本源码。这是命令行研发试验的可视化，不是重新从网页提交并运行了一遍。

容器恢复后，应使用正常的 `biopack package --sources ... --config ... --output 新目录` 流程重新生成、构建及执行；本轮开发试验脚本不会构建镜像，也不能用它补记容器通过。保留同一请求与输入，再做独立原方法比较、无网络运行和两个 SIF 运行时的分别验收。现有宿主恢复说明见 [应用论文试验](application-paper-results.md)。

本机已准备保留原 PDF、固定源码提交和两个请求的补验配置（当前尚未执行）：

```powershell
docker version
.\.venv\Scripts\biopack.exe package --sources D:/BioPack/contract-planning-20261124/container-retest-sources.yaml --config D:/BioPack/contract-planning-20261124/container-retest-config.yaml --output D:/BioPack/contract-planning-20261124/container-retest-1
```

构建机需要可用的 `biopack/core:0.1.0` 基础镜像和构建所需网络；运行阶段断网。SIF 转换需要原生 Apptainer/Singularity 或另行配置已验证的 `sif_builder_image`。转换成功仍须分别进行 Apptainer 与 SingularityCE 的实际运行验收。

仍待完成：多功能一次构建单镜像、通用独立参考运行器、转换执行前后的数值不变量检查、全局跨任务检索、真实离线目标机器验证，以及冻结后的未见方法/基线/消融实验。本轮没有算法优越性、费用下降或全自动封装成功率结论。
