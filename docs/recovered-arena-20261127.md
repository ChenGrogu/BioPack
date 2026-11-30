# 恢复方法进入已有比较流程

这是独立的开发增量，使用已经接受的 limma–voom 和 scPred 固定镜像，不重新生成适配器，不将暴露后的方法重新计为保留集。旧正式比较的 12 项结果保持不变。

两个方向使用既有标准读取器：scRNA 参考注释比较 scmap、SingleR、scPred；bulk RNA 差异表达比较 PyDESeq2、edgeR、limma–voom。只有同一接口内、输入科学前提相同的方法参与替换。方法输出的数值不要求相同，各方法与其原实现的一致性单独判断。

## 本轮固定安排

- 两个任务各使用原来两份请求，字节不变；每份分别调用两个已有方法的 Docker 和 SingularityCE，共 16 次新分析。两个恢复方法此前在同样请求上的 8 次通过结果明确复用，不重复计为新运行。
- 增加 Baron 第四供体和 GSE60450 的 mammary basal 六样本输入；两个恢复方法各进行 Docker、SingularityCE 分析，共 4 次新分析。
- 对这两份增加的完整数据，各独立调用一次固定原方法，共 2 次原方法拟合，再使用原来冻结的比较器核对适配结果。
- 所有调用使用冻结请求中的资源限制；科学容器串行执行。独立原方法执行器保留容器退出、OOM 和清理证据。运行环境故障停止后续启动，所有尚未执行的行保留 `not_run`。

Baron 供体与 mammary basal 是同研究内的扩展，不是新增独立研究。注释指标解释为与原作者标签的一致程度；差异表达的显著特征数量只作描述，不代表方法优劣。评价标签仅提供给宿主侧评价器，不挂载到分析镜像。

## 准备与执行

新入口是 `evaluation/recovered_arena_increment.py`。准备步骤会核对独立验收结果、原请求哈希、输出文件、模型/适配状态及 OCI/SIF 记录；五项针对性检查覆盖失败验收、重复请求和文件修改等情况。

```powershell
.venv\Scripts\python.exe -X utf8 evaluation/recovered_arena_increment.py freeze --output artifacts/training-recovery-20261127/recovered-arena-selection-01
.venv\Scripts\python.exe -X utf8 evaluation/recovered_arena_increment.py run --lock artifacts/training-recovery-20261127/recovered-arena-selection-01/lock.json --output artifacts/training-recovery-20261127/recovered-arena-analysis-01
```

第一条已执行：固定 484 个文件，包含实际 SIF 字节检查。已有目录不能覆盖；重做必须使用新目录并说明原因。第二条的实际状态以结果目录 `report.json` 为准。`prepared_not_executed` 只代表材料完整，不能当作镜像分析通过。

两个 SIF 后端运行在断网、非 root 的 Linux helper 中，尚不能代替独立 Linux/HPC 主机的直接验证。这里也不测人工专家耗时；该对照仍由用户安排真实操作者独立完成。

该轮的意义是检查恢复后的同一方法包能否直接加入已有比较流程，以及增加数据时是否仍遵守共同的输入输出约定。没有新的模型调用，不用于宣称通用 Agent 对照上的新成功率。

## 既有方法的独立数值复核

另固定了 12 份既有原方法输出，对应四个已有方法、每个三份输入。旧原方法请求与本轮便携请求的所有字段完全一致，唯一差别是输入文件路径；两边文件的校验值逐一核对。六项针对性检查确保尺度、层、输入内容、随机种子或比较方向变化时不能使用这条等价关系。

该补充步骤计划核对 24 份 Docker/SingularityCE 结果，不产生新的原方法拟合。注释沿用已有比较器的 `rtol=1e-10, atol=1e-12`，bulk 沿用 `rtol=1e-6, atol=1e-8`。这与 scPred 自身原来确定的容差分开保存，不能混用或临时放宽。首次绑定清单在执行比较前增加了结果回执校验要求，原绑定文件保留，实际使用第二份清单。

```powershell
.venv\Scripts\python.exe -X utf8 evaluation/recovered_arena_baseline_fidelity.py run --binding artifacts/training-recovery-20261127/baseline-fidelity-binding-02.json --analysis artifacts/training-recovery-20261127/recovered-arena-analysis-01/report.json --added-reuse artifacts/training-recovery-20261127/recovered-arena-added-reuse-01.json --output artifacts/training-recovery-20261127/baseline-fidelity-02.json
```

表格将分别注明新增执行、恢复方法旧结果复用、已有方法旧结果复用。完整矩阵的计划规模是两个方向 × 三种方法 × 三份输入 × 两个运行时，共 36 格，其中 20 格计划新执行、16 格复用旧执行；对应的实际终态和数值比较结果必须由报告生成。


## 本轮实际结果（2026-11-27）

上述运行已完成。20 次新容器分析全部通过，其中原两份请求上的已有方法分析 16 次，增加完整输入上的恢复方法分析 4 次。limma–voom 与 scPred 各增加一次独立原方法拟合，四份新增适配结果均在原容差下通过比较。

随后完成 24 份已有方法结果与 12 份已冻结原方法输出的数值比较，全部通过；这些比较复用参考结果，不新增拟合。合并另 8 份恢复方法既有执行后，结果矩阵为 36/36 格接口与原方法一致性通过，包含 20 次新执行与 16 次旧执行复用。共有 18 个独特“方法×请求”组合，18 份独立原方法输出中本轮新增 2 份、复用 16 份。

每个任务的三种方法在同一输入上使用字节相同的请求，仍由已有公共任务读取器计算指标。原调度器、科学适配器与读取器未改；没有新增模型调用、镜像构建或人工适配代码修改。36 个运行时单元不能当成 36 个独立数据集；两种方法的本轮表现也不改写之前的正式接入失败。

第一次启动补充数值复核过早：科学调用已经结束，但主报告仍在进行最终文件校验，复核器返回 `E_UPSTREAM`，未执行任何比较。该启动记录保留为 `baseline-fidelity-prelaunch-01.json`。待报告正式结束后重新启动并通过，未修改复核器或跳过检查。

- 矩阵与可解析状态：`artifacts/training-recovery-20261127/recovered-arena-summary-01/acceptance.json`、`matrix.tsv`。
- 新执行和原方法日志：`recovered-arena-analysis-01/report.json`。
- 补充数值比较：`baseline-fidelity-02.json`，24/24 通过。
- 原正式 12 项结果仍为 4 通过、5 失败、3 前提阻塞；本轮是暴露方法的开发补验。

这关闭了 scRNA 注释和 bulk RNA 差异表达两个 arena 中“加入恢复方法、增加完整输入”的缺口；scATAC 第三个候选、MultiVI 第二输入及外部 Linux/HPC 验证仍按各自证据处理。


指标分母补充：注释准确率使用具有原作者标签的查询细胞，分配覆盖率使用全部查询细胞，因此两者的分母不同。例如第一份查询含 2,461 个细胞，其中 2,122 个有可用标签、339 个无标签；无标签细胞不用于计算准确率。有标签但未分配的细胞仍计为错误。每种方法及请求的分母已单列在 `arena-metric-denominators-01.json`。未修改原指标实现或已有数值。

证据矩阵图已导出为 `artifacts/training-recovery-20261127/arena-figure-02/arena-evidence.pdf`、SVG 和 300-dpi PNG，附英文图注、生成代码、输入绑定及校验值。图中 N/R 分别表示新执行和旧结果复用；第一版标题重叠，已保留并另出排版修正版。
