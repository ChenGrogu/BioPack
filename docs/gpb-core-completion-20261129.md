# GPB 实施第二轮：可携带接口检查与新方法原生资格检查

日期：2026-11-29。沿用已接受的 [GPB 精简计划](gpb-application-note-plan-20261129.md)。本轮实际交付隔离的 **0.8.4rc3 候选程序**，并完成 glmGamPoi 的两个真实输入原生分析。网页控制端仍为 0.8.3；本轮没有替换正在使用的程序，也没有把新方法登记为全自动封装成功。

## 1. 可携带的核心接口检查

补充三个主展示接口的输入角色、物理格式、单位、输出字段类型、错误码索引和实际例证：

| 接口 | 本轮随安装包交付的内容检查 | 当前状态 |
|---|---:|---|
| `cell_annotation/reference_transfer@2.0.0` | 6 个：有效请求、轴/预测含义/样本身份错误、有效输出、参考标签之外的错误输出 | draft；可执行规则和例证已提供 |
| `differential_expression/bulk_design_counts@1.0.0` | 7 个：有效请求、轴/预测含义/重复受试者/混杂设计错误、有效输出、越界 p 值 | draft；可执行规则和例证已提供 |
| `dimensionality_reduction/atac_binary_embedding@1.0.0` | 5 个：有效请求、非二值/错误坐标、有效嵌入、细胞顺序错误 | draft；可执行规则和例证已提供 |

这 18 个小文件明确标为 **synthetic_validation_only**，只验证检查器行为；没有运行算法，不作为生物学实验或成功方法结果。输出反例必须真正经过输入检查并到达输出检查阶段，不能由输入失败代替。相对于上一候选 rc2，三个接口的输入、参数、输出 JSON Schema 均未改变。原先修复的数据含义检查也保留。

新增安装后命令：

```bash
biopack catalog check
biopack catalog verify-examples --contract cell_annotation/reference_transfer@2.0.0
biopack catalog verify-examples --contract differential_expression/bulk_design_counts@1.0.0
biopack catalog verify-examples --contract dimensionality_reduction/atac_binary_embedding@1.0.0
biopack catalog verify-examples --output checks.json
```

完整回归 **784 通过、2 跳过**。在项目目录外独立安装 wheel 后，**69/69** 文件检查通过，组成是既有完整真实文件检查 39 项、上一轮语义诊断 12 项和本轮安装包例证 18 项。还实际执行了安装后的新 CLI。69 项检查不是 69 次容器分析，也不是 69 个独立生物样本。目录完整性检查通过，91 个 profile 仍为 draft、validated 仍为 0。

尚缺：完整生命周期审阅与独立复核；文件声明只能用于一致性检查，不能独立证明生物来源、样本独立性或预处理真实性；来源到交付的前瞻比较尚未完成。三个接口当前可用的文件规则与已有方法证据应按具体检查范围报告，不能概括成全部科学前提已认证。

依据：[独立安装报告](../artifacts/gpb-core-completion-20261129/wheel-check-01/report.json)、[69 项结果](../artifacts/gpb-core-completion-20261129/wheel-check-01/installed-check.json)、[回归 XML](../artifacts/gpb-core-completion-20261129/regression-rc3-01.xml)。接口使用说明位于候选源码的 `docs/core-interfaces.md`，也随 wheel 安装。

## 2. glmGamPoi 的版本与实际原生分析

固定 [glmGamPoi 上游仓库](https://github.com/const-ae/glmGamPoi/tree/cadcedbc6fc82651f99448077858821b47295272) 的 commit `cadcedbc6fc82651f99448077858821b47295272`，软件版本 **1.18.0**。真实入口为 `glmGamPoi::glm_gp` 与 `glmGamPoi::test_de`。实测基础环境为 **R 4.5.0**，纠正此前按 Bioconductor 分支推测 R 4.4 的假设；这不是论文原始环境复现声明。

先保留两次环境失败，再完成第三次构建：第一次只读根目录缺少可写临时目录；第二次 BuildKit 将 `FROM sha256:…` 解析为仓库名。第三次使用核实过不可变身份的本地基础镜像标签，补充缺少的 HDF5 依赖并安装固定源码。没有修改算法。镜像中实测包清单、下载源码、构建日志及三个尝试均保存。

实际原生环境镜像 ID：`sha256:c2f75584e2c3b69a0447de15cbb05d346818a9bc04bb8239040f6859f2b78322`。这是本地原生资格检查环境，尚不是提供 `biotool` 标准入口的 glmGamPoi 方法包，也没有导出新的 SIF。

| 真实输入 | 样本 × 基因 | 宿主计时（含启动/检查/清理） | 原生检查 |
|---|---:|---:|---|
| Bottomly，21 只小鼠 | 21 × 9,542 | 23.344 秒 | 通过 |
| Mammary luminal，6 样本 | 6 × 14,631 | 13.984 秒 | 通过 |

使用此前已准备的标准真实输入的全部样本与基因，字节一致地复制请求和矩阵；本轮没有再抽样、截短或追加基因筛选。“完整输入”指保留输入文件的全部内容，不表示从原始 reads 重做整篇研究或覆盖全部转录组。容器为 Linux CPU、2 CPU/4 GiB、非 root、只读根目录、`--network none`，每份输入独立限制 1,800 秒。没有 OOM，两个容器均退出并清理。

原生调用采用上游公开参数 `size_factors="ratio"`、`max_lfc=Inf`，保留未经截断的 log2 效应；检查固定基因顺序、拟合系数对应效应、p 值范围及全部输入基因范围的 BH 校正。数值自洽容差在运行前固定为 `1e-10`。这类原生自洽检查并非未来适配器与原方法的一致性验收，也不证明差异表达的生物学准确率。

证据：[构建与实测版本](../artifacts/gpb-core-completion-20261129/glmgampoi-native-environment-03/report.json)、[运行前冻结计划](../artifacts/gpb-core-completion-20261129/glmgampoi-native-qualification-01/plan.json)、[完整原生结果索引](../artifacts/gpb-core-completion-20261129/glmgampoi-native-qualification-01/report.json)。源码与参数检查属于开发者资格准备；新适配器尚未编写，自动接入和适配器原方法比较均为 not_run。

## 3. 本轮交付

- [候选源码 ZIP](../artifacts/gpb-core-completion-20261129/delivery/biopack-0.8.4rc3-source.zip)：1,233 个内容文件逐项校验，包含源码、配置示例、启动器、接口例证及使用说明。
- [候选 wheel](../artifacts/gpb-core-completion-20261129/wheel-check-01/dist/biopack_rna_atac-0.8.4rc3-py3-none-any.whl)：已在独立虚拟环境安装和使用。
- [交付校验值](../artifacts/gpb-core-completion-20261129/delivery/checksums.json)。归档只包含冻结的公开源码清单，排除控制端数据库、连接令牌、凭据和虚拟环境。新实验资料保存在本轮 artifacts，未混入候选 wheel。
- [分层验收与证据校验值](../artifacts/gpb-core-completion-20261129/acceptance-01.json)：保留旧正式比较 **4 通过 / 5 失败 / 3 前提阻塞**，不以本轮开发补验改写成功率。

独立试用候选程序的示例（PowerShell，在项目根目录；新环境首次安装依赖需要联网）：

```powershell
python -m venv .candidate-084rc3
.candidate-084rc3/Scripts/python.exe -m pip install artifacts/gpb-core-completion-20261129/wheel-check-01/dist/biopack_rna_atac-0.8.4rc3-py3-none-any.whl
.candidate-084rc3/Scripts/biopack.exe catalog check
.candidate-084rc3/Scripts/biopack.exe catalog verify-examples --output candidate-checks.json
```

本轮没有改动运行时实现；沿用上一轮 rc2 的完整 ATAC SIF helper 实跑证据，未将其标成 rc3 新执行。新 glmGamPoi 环境的资格运行也不计入既有标准接口同请求替换矩阵。

## 4. 下一步实施顺序

1. **完成第二任务的方法资格检查。** 优先选择已有主展示接口可忠实表达的方法，以公开入口、资产、许可和完整真实输入原调用为依据。scClassify 的中间层级标签与现有参考标签输出不符，已明确排除；Scanorama 的候选批次整合接口尚缺内容验证，不能直接列入正式比较。探索性检索不算已入组、也不算运行失败。
2. **再冻结四次前瞻尝试。** 两个不同任务各进行 Full/同模型 Generic 一次，事前固定源版本、模型、材料、资源、修复预算和停止条件。两组看到相同公开参数政策；不向生成器提供原生结果、隐藏评测数据或参考脚本。资格阶段的来源暴露与开发者工作单列，不能称为完全未见来源。
3. **完成方法包交付验收。** 自动适配与构建后，用字节相同请求做两份真实输入分析、公共输出检查和独立原调用比较，再完成 Docker/SIF 断网执行。失败保留，不靠改标签、统计目标或冻结判据凑成功。
4. **环境复用和独立交付。** 已有版本匹配门控继续保留；补一个兼容复用和一个冲突隔离的实际构建案例。计时前明确缓存条件。随后做干净 Linux/网页交付检查，真实人工封装及独立来源复核等待用户安排操作者。

论文主文仍聚焦可复用方法包、来源与环境对应、输入含义检查。该轮没有新增自动接入成功率、用户节时、跨平台性能或成本结论；没有采集的费用保持为空。
