# 人工专家封装对照

本项按用户要求保留，由真实操作者独立完成。当前未采集人工耗时、成功率或费用。Agent 开发时间、自动生成适配器的时间和本项目既有人工修复都不能替代此项。

正式病例包将在方法、来源、预算、输入输出说明和验收器冻结后发放。候选病例仍在审查，因此此文件是执行规范，不是已发放病例或实验结果。

操作者收到固定版本的论文/代码、官方文档、目标接口、两个公开真实开发输入、同等可用基础镜像和资源上限。共同提供的原方法基础环境可以使用；不得看到其他组生成的适配器或派生镜像、隐藏输入、参考输出和得分。分析必须在无网络、非 root 的 Linux 容器中运行；构建阶段的网络和缓存规则与自动组一致。是否成功由同一个外部验收程序决定。

主人工组允许查看公开文档、编写代码和使用常规软件开发工具，不使用代码生成大模型。若操作者实际使用了大模型，应如实记录并另列为“人工＋LLM”辅助组，不能混入主人工组。记录操作者匿名编号、R/Python/容器经验和是否参与项目开发；单名专家的耗时不推论为所有人的效率。

活动记录按事件切换，使用真实 UTC 时间：

| activity | 含义 |
|---|---|
| source_review | 阅读论文、说明和原始代码 |
| environment | 安装/依赖分析和环境配置 |
| adapter | 编写输入输出转换和调用代码 |
| debugging | 查看错误、修复、重新检查 |
| waiting | 下载、构建或分析等待，未主动操作 |
| break | 与实验无关的休息 |
| stopped | 本次尝试结束，不能继续累计活动时间 |

每次切换追加一行 `events.jsonl`，字段为 `timestamp_utc`、`activity`、`note`。不得预填或用估计的开始时间冒充测量。忘记记录的区间标为 `uncollected`，不得自动均摊。总墙钟、主动操作、机器等待、休息分别汇总，同时保存命令、构建日志、补丁、软件版本和失败阶段。

每个病例从独立目录和同样的缓存起点开始。统一预算到达即停止；所有失败、未完成和外部阻塞保留在分母中。一次尝试内的修复与重新开始的新尝试分开记录。额外人工帮助或超预算完成另报，不覆盖原始尝试。

最终提交源码、环境定义、Docker 归档、原生 SIF、版本清单、运行命令、活动日志和操作说明。镜像存在、import、help 或零退出码都不替代真实分析与原方法一致性验收。由研究团队独立运行验收；操作者不修改验收器、输入或参考结果。

当前状态：**等待真实操作者；病例包等待正式冻结。** 这不阻止自动组、真实数据准备和开发验证继续进行。

已提供活动记录程序 `evaluation/human_baseline_log.py`。正式病例包发放后，由操作者本人运行：

```powershell
python evaluation/human_baseline_log.py start --output D:/BioPack/human/operator01-case01 --operator operator01 --casepack casepack/manifest.json --experience "R 3年，Docker 1年，未参与项目开发" --assistance no_code_generation_llm
python evaluation/human_baseline_log.py event --output D:/BioPack/human/operator01-case01 --activity source_review
python evaluation/human_baseline_log.py event --output D:/BioPack/human/operator01-case01 --activity waiting --note "镜像构建"
python evaluation/human_baseline_log.py event --output D:/BioPack/human/operator01-case01 --activity stopped
python evaluation/human_baseline_log.py report --output D:/BioPack/human/operator01-case01
```

时间取自实际操作时刻；尚未结束的区间不估算。若漏记上一次事件以来的活动，下一次记录加 `--uncollected-since-previous`，该区间计为未采集。活动记录使用连续校验值检测修改，结束后不能继续追加；它不证明操作者身份，也不能替代独立验收。软件单元测试中的时间仅用于检查计时逻辑，不进入人工结果。

`start` 只登记操作者和病例，首次 `event --activity source_review` 才开始有活动类型的计时；请在打开病例材料、开始阅读之前立即记录该事件。登记至首次事件之间的时间未被归入任何活动，不能回填为已测得的准备时间。日志目录的上级目录会自动创建，但已有尝试目录会拒绝覆盖。

## 2026-11-26 公共基础材料与验收入口

`evaluation/formal_human_runtime_packet.py` 已生成不含目标方法答案的公共执行层，位于 `D:/BioPack/formal-study-20261125/human-public-runtime-01/`。自动构建器也提供相同的运行代码与检查组件，人工组不必重新实现容器调度和输出封装。材料包括公共源代码、接口、环境模板和校验索引；不含四个待测方法的适配器、隐藏参考结果或其他组产物。此包不是方法镜像，也不记录人工工作。

`evaluation/formal_human_casepack_bind.py` 等待正式自动实验冻结后，将公共病例、公共执行层与同一实验lock绑定；它逐文件核对执行层，避免人工拿到较旧的程序。生成状态为`prepared_not_issued`，由项目所有者安排真实操作者。不能把等待队列写成已发放病例。

外部验收入口为 `evaluation/human_external_judge.py`。操作者完成后提交JSON，含`case`、实际`image_id`，以及`tool_record`、`docker_archive`、`sif`、`source_archive`四个文件描述（每项包含`path`和`sha256`）。协调者加载其Docker归档并核对同一起始环境；用已停止的真实活动日志、冻结lock和新输出目录调用：

```powershell
python evaluation/human_external_judge.py --lock D:/BioPack/formal-study-20261125/heldout-selection-01/lock.json --case scpred --submission operator-submission.json --journal operator-activity --output D:/BioPack/human-judging/operator01-scpred-01
```

程序拒绝尚未结束、病例不一致、绑定了不同lock或超过预算的日志，区分主人工组与人工＋LLM组。随后使用与自动组相同的冻结输入、数据检查和原方法比较器，实际执行两个输入的Docker/SIF分析。外部验收耗时与操作者主动工作/等待时间分别记录；没有伪造自动worker或模型调用记录来代替人工过程。

5项前置条件软件测试通过，但使用的是单元测试记录，**不是5名操作者或5次人工实验**。真实人工提交和执行仍为`not_run`。
