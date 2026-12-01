# 论文范围调整：取消人工封装对照

2026-11-29，按用户最新要求，取消独立的人工封装实验。此前提出的人工组、三项已备病例、计时与提交步骤不再执行，也不作为论文交付前提。原计划曾含四个候选，实际备齐三个病例；没有真实操作者测量。取消不计为失败或成功，也不改变自动实验分母。

## 稿件如何表述

中文背景可写：将已发表方法用于新数据时，研究者需要核对论文与代码版本，处理依赖和参考资源，转换数据格式，并为不同方法准备调用和结果读取步骤。组织方法比较时，还需统一输入含义、参数记录和输出检查。BioPack 将这些步骤组织到可复用的方法包和共同调用流程中。

English wording: Applying published methods to new data involves checking paper and software versions, resolving dependencies and reference assets, adapting data formats, and preparing method-specific calls and result readers. Comparative studies additionally require consistent input semantics and output checks. BioPack organizes these steps into reusable method packages with shared interfaces.

这些是操作过程的定性描述。论文不报告人工成功率、平均封装工时或相对专家的节省时间；也不把自动运行耗时、开发日志或 Agent 模拟当作人工测量。不增加用户计时或问卷来替代已取消的实验。

## 保留的实验证据

- 实际自动封装、通用 Agent 对照和数据检查消融，保留各自分母、失败和开发恢复记录。
- 完整真实数据上的共同请求替换、离线 Docker/SIF 执行及独立原方法一致性比较。
- 版本匹配、环境复用和方法集合的实际调用证据。
- 实际开发介入、补丁、构建与运行日志；仅报告确实测得的自动流程耗时及资源成本。
- 独立来源标签复核，按真实完成状态披露；它不是人工封装对照，不由本次取消自动标记为通过。

下一步先完成候选版本的资源语义开发重放及可实施的交付检查，再汇总核心用法的图、表和正文。现有失败、未验证运行时及标签复核缺口继续作为限制，不再等待人工封装结果。

## 版本与证据

[机器范围修订](../evaluation/publication_scope_20261129.json) 覆盖旧计划中人工组及其 arena 增量比较要求；原 `formal_study_plan_v2.yaml` 和所有冻结锁保持不变。这是看到既有结果后的范围调整，不宣称事前预注册。根目录验收记录只调整人工组的当前范围，不更新已有科学结论或软件版本。

`D:/BioPack/human-linux-20261129-02/` 等旧材料继续归档，不再作为当前操作入口。修订前文档和本次文件校验记录保存在 [变更记录目录](../artifacts/publication-scope-20261129-01/)。
