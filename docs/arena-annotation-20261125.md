# scRNA 参考注释实验：2026-11-25

本轮完成真实数据准备、供体分离、评测标签隔离、来源校验和软件验证。**计划的 4 项容器分析全部 blocked，尚无注释准确率或原方法一致性结果。** Docker daemon 能响应，但启动容器时 D 盘 bind mount 返回 `no such device`。这与前轮记录的宿主存储故障一致；没有启动或修复其他 WSL，也没有用宿主机算法运行替代容器验收。

大文件和本轮记录位于 `D:\BioPack\arena-annotation-20261125`；项目内入口为 [验收记录](../artifacts/arena-annotation-20261125/acceptance.json)。此前 airway、pasilla、镜像和失败记录均保留。

## 数据与预处理

采用 [Muraro 等人 2016 年的人胰腺研究](https://doi.org/10.1016/j.cels.2016.09.002)，数据来自 [GSE85241](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE85241)。下载原始公布矩阵为 3,072 个细胞 × 19,140 个特征。官方 GEO SOFT、固定版本 scRNAseq 处理文档和 ExperimentHub 注释用于交叉检查细胞、供体、plate 和物种。来源文件均有 SHA256；原文保存在 D 盘并记录获取地址。

| 用途 | 供体 | 细胞数 | 表达输入 | 标签位置 |
|---|---|---:|---|---|
| 参考 | D28、D29 | 各 120，共 240 | 2,000 个共同基因，log1p 表达 | reference.obs.label |
| 查询一 | D30 | 120 | 同一特征空间 | 仅 evaluator；112 个有来源标签 |
| 查询二 | D31 | 120 | 同一特征空间 | 仅 evaluator；110 个有来源标签 |

原始公布值经过 256 种 UMI 的泊松校正，属于**转录本估计值，不是原始整数 UMI counts**。保留小数，不四舍五入。移除 ERCC，以内源转录本估计总量 ≥1,000、检测到的基因 ≥200 筛选；每个供体按原始顺序取前 120 个合格细胞。参考还要求有来源标签，查询筛选不读取标签。

每个细胞先按所有内源基因总量归一化到 10,000，再自然对数 log1p。仅用 D28/D29 的方差选择 2,000 个基因，稳定排序处理并列，随后投射同一特征空间到查询。没有使用查询标签选择基因，也没有把这个步骤称为某种 Scanpy HVG 算法。特征 ID 保留原始 `symbol__chromosome`，不擅自合并同名基因。

这是一项研究中的两个查询供体，不是两个独立队列。小数据按来源顺序抽取，可能存在细胞类型与 plate 分布偏倚，适合工程开发验证，不能据此宣称全胰腺或跨研究注释性能。

## 本轮发现并保留的失败

1. `EH2693` 是 ExperimentHub accession，不是 `/fetch/2693` 的下载编号。早期下载得到另一份小鼠表达矩阵。改为从官方 SQLite 元数据解析后，正确资源是 `/fetch/2709`，且必须同时匹配 `DataFrame`、`Homo sapiens` 和 `scRNAseq/muraro-pancreas/2.0.0/coldata.rds`。错误下载与实际拒绝记录仍在 `downloads-01/`、`rejected-metadata/`。
2. 第一份预处理脚本将公布值假设为整数，正确触发 `E_SCALE`。查阅原文测序处理段落后改正输入尺度说明，第二次准备通过。没有放宽已有 raw-count 验证器。
3. 独立 wheel 检查首次误引用不存在的 `biopack.catalog`；修正检查脚本为 `biopack.integrity` 后通过，wheel 未修改，两个日志均保留。
4. 首次 arena 启动在宿主挂载阶段失败，保留 result、provenance 和 runtime.log；后续三项停止启动并保留在计划分母中。

这些是开发过程，不计为冻结后全自动新方法接入成功。模型调用数为 0，未采集的成本与耗时为 null。

## 统一输入、评分与方法边界

使用既有 `cell_annotation/reference_transfer@1.0.0`，生命周期仍为 draft。拟运行的是已存在的 scikit-learn 1.6.1 最近质心和 1-最近邻基线，分别为 `sklearn-centroid`、`sklearn-knn`。它们是两个不同基线算法，不是两个新接入的专用细胞注释方法。每份查询只产生一个 request.json，外部选择方法；两种方法的请求 SHA256 在冻结运行表中相同。尚未实际证明本轮数据上的容器替换成功。

查询 h5ad 仅保留规定的身份、基因和表达语义字段；来源标签单独存在 `inputs-02/evaluator/`。新增 arena `metric.assets` 为评测器独占资产，逐文件冻结校验值，不作为分析输入或模型资产传递。首个真实启动前的 staging 检查确认只有 query/reference 两份输入，没有查询标签目录挂载。该检查证明宿主准备过程正确，不代表容器分析通过。

评分器预定义：与来源注释的一致率、balanced accuracy、macro-F1、分配覆盖率及逐类计数。未分配标签在有来源标签的细胞中算错误，不从分母删除；缺少来源标签的 18 个细胞不计入一致性指标，但计入分配覆盖率。macro-F1 的类别集合为有标签查询中的真实与预测类别并集。来源注释不是独立实验测得的生物学真值。**目前这些真实数据指标全部未计算。** 单元测试中的手算例子不能作为算法结果。

独立参考脚本 `evaluation/annotation_reference.py` 直接调用固定版本 sklearn，不导入 BioPack 适配器，检查对象顺序、标签、状态和空分数完全一致；协议已在容器尝试前冻结。因为没有合格适配器输出，四项参考比较均 not_run。

另外下载并固定了 SingleR 2.8.0 和 scmap 1.28.0 官方源码，仅做入口与输入输出核对，未构建。SingleR 的 `labels` 与 `pruned.labels` 应分别说明；scmap 默认的拒绝分配行为不能被旧接口“标签必须属于参考集”规则完整表示。scmap 记录为 `needs_contract_extension`，需要独立版本和验证，不能强行赋标签或改变冻结规则。源码证据及行号见 D 盘 `method-source-review/capabilities.json`。

## 实际验收

| 项目 | 结果 | 边界 |
|---|---|---|
| 真实输入检查 | passed：2 个合法、22 个针对性无效输入 | 身份、供体、特征、标签泄漏、RNA/ATAC/估计语义 |
| 错误 ExperimentHub 文件 | 按预期拒绝 | 与上述 24 个检查另列 |
| 全量软件测试 | 373 passed，1 skipped | 不计容器科学分析 |
| 目录完整性 | passed | 82 draft profile，24 有输入规则，0 validated |
| 独立 wheel 安装 | passed | 独立依赖目录，`python -I -S`，未导入 checkout |
| 新 OCI/SIF 构建 | not_run | 拟复用前轮镜像；未创建空产物 |
| Docker 分析 | blocked：4/4 | 实际发起 1 次，后续 3 次因宿主故障未启动 |
| 独立原方法比较 | not_run：4/4 | 无合格结果可比较 |
| Apptainer / SingularityCE | not_run | 不把旧镜像存在当作本轮执行成功 |
| 新方法自动接入、正式保留集 | not_run | 当前为开发实验 |

复用目标为前轮真实 OCI ID `sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064`。旧版已构建镜像中的适配器、校验代码与本轮对应源文件保持一致（9 项来源检查）；这不替代新数据运行。原 Docker 归档和 SIF 仍在 `D:\BioPack\arena-airway-20261125\images`。

## 恢复后续跑

在 Docker 宿主挂载恢复正常后，运行 D 盘的 `Resume-Annotation.ps1`。启动器使用本项目 Python、固定 lock 和 image，新增 `attempt-02` 与 `reference-02`，并将临时输入、工作目录、缓存放在 D 盘。已有目录会拒绝覆盖。它不负责修复 Docker/WSL，也不把 CLI 返回零作为全部分析通过。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File D:\BioPack\arena-annotation-20261125\Resume-Annotation.ps1
```

如果源代码或数据已变化，旧 lock 会拒绝继续；应保留旧记录、创建新的开发版本和冻结清单。移到另一台 Linux 机器时也须显式重定位来源并重新冻结，不能修改已有 lock 冒充同一次实验。

可安装的本轮 wheel 位于 `D:\BioPack\arena-annotation-20261125\wheel`。它是 0.8.0 的本地开发快照，以 SHA256 区分，未覆盖已有发布归档。完整文件索引见本轮 `SHA256SUMS.json`。

## 对文章的贡献与尚缺证据

本轮提供两种具体的“文件可下载但科学含义错误”实例，以及真实查询标签隔离、供体分离、固定公共读取器和宿主故障分类的工程证据。可用于错误案例与评测实现说明；尚不能用于声称提高注释准确率、缩短封装时间或优于通用 Agent。后续先完成健康宿主上的两种基线运行和独立对照，再接入一个专用注释方法；scmap 的未分配语义单独版本化。正式基线、消融和未见方法实验仍按既有冻结方案执行。
