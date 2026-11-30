# 默认接口、用户接口与自动识别

本轮默认范围按用户确认固定为 bulk RNA、bulk ATAC、scRNA/snRNA、scATAC、空间 RNA/ATAC 和 RNA+ATAC scMultiome。研究日期为 2026-11-23。蛋白、代谢、甲基化、DNA 变异和微生物组不进入本轮默认清单。旧实验的范围、失败和镜像证据保持原样。

机器配置位于 `interfaces/defaults.yaml`：继承原有 63 个 profile，新增 2 个有声明式内容规则的空间 profile，以及 16 个明确输入、输出、参数、边界和依据的调研 profile。共 81 个目录条目；**这不是 81 个工具或 81 个已验证接口**。所有 profile 仍为 draft，科学一致性和每种运行时分别验收。

## 调研形成的默认划分

| 场景 | 默认任务链 | 共同输入与核心输出 | 必须保留的差别 |
|---|---|---|---|
| bulk RNA | 读段处理/定量、归一化、差异表达、剪接、富集、去卷积 | counts/估计计数/表达＋生物样本设计；基因效应、统计量或组成 | counts、TPM、log 值不能混用；重复与 contrast 不由细胞数量代替 |
| bulk ATAC | fragments/BAM、peak calling、共同区域、固定区域计数、差异可及性、motif | 组装明确的区间与样本计数；共同 peak 集和样本效应 | 峰识别、peak 集构建、区域计数是不同任务；插入位点与片段计数不同 |
| scRNA/snRNA | QC、doublet、ambient、归一化、HVG、降维、聚类、整合、注释、marker、pseudobulk、GRN、轨迹/velocity | 明确层与尺度的细胞×基因矩阵；逐对象结果或派生矩阵 | 参考注释/预训练注释、marker/条件差异、伪时间/velocity、训练/预测分 profile |
| scATAC | fragments QC、计数、特征选择、TF–IDF/LSI、聚类/整合、标签转移、motif、gene activity | 片段及细胞身份、统一 region 集、计数；嵌入或可及性结果 | 区域矩阵不足以计算全部 QC；gene activity 不是实测 RNA |
| 空间组 | 空间 QC、邻接图、空间变异特征、域识别、细胞映射、组成估计、表达/标签投影、邻域/通讯、配准、分割/分子分配 | 表达＋位置；部分任务需要图像、mask、分子点和变换 | spot/cell/bin/molecule 的统计单位不同；概率、比例、丰度、标签和预测表达不同 |
| scMultiome | 配对检查、模态预处理、联合嵌入/图、对象匹配、跨模态预测、peak–gene/调控 | 两模态对象与各自特征空间、显式映射；联合表示或预测 | 配对/非配对/部分配对；实测对应/算法推断；联合嵌入/校正矩阵/邻接图 |

单细胞基础任务划分参考 [Scanpy API](https://scanpy.readthedocs.io/en/stable/index.html)，ATAC 起点及计数语义参考 [Signac](https://stuartlab.org/signac/articles/pbmc_vignette.html)。样本层面的计数模型参考 [DESeq2](https://bioconductor.org/packages/release/bioc/html/DESeq2.html)；区域条件效应参考 [DiffBind 的 ATAC 适用范围](https://www.bioconductor.org/packages/release/bioc/html/DiffBind.html)。这里只借鉴接口前提，不把这些包的全部能力计为已接入。

空间对象应区分图像、标签、点、形状和注释表，并记录坐标系与变换，参考 [SpatialData 设计](https://spatialdata.scverse.org/en/stable/design_doc.html)。空间图、邻域富集、共现与空间自相关是不同产物，参考 [Squidpy API](https://squidpy.readthedocs.io/en/stable/api.html)。空间常规表达分析与跨切片整合参考 [Seurat 空间分析](https://satijalab.org/seurat/articles/spatial_vignette.html)。

[Tangram](https://tangram-sc.readthedocs.io/en/latest/classes/tangram.mapping_utils.map_cells_to_space.html) 返回细胞×空间位置概率；[cell2location](https://cell2location.readthedocs.io/en/latest/) 估计位置×细胞类型丰度。二者不能只改输出文件名就声称同接口替换。[MultiVI](https://docs.scvi-tools.org/en/stable/tutorials/notebooks/multimodal/MultiVI_tutorial.html) 处理配对与单模态 RNA/ATAC；[WNN](https://satijalab.org/seurat/reference/findmultimodalneighbors) 使用模态降维结果构建加权邻接关系。默认配置因此区分联合表示和邻接图。

[AnnData](https://github.com/scverse/anndata) 和 [MuData](https://github.com/scverse/mudata) 是物理数据组织的参考。h5mu 可表达多个模态，但不能自行证明生物学配对；同名 barcode 也不能。当前声明式执行器直接支持 h5ad 输入和 h5ad/TSV 核心输出，原有 fragments/BAM/TSV 等专用接口保留。OME-Zarr、OME-TIFF、分子点和 h5mu 在调研目录中有明确语义，但新通用读取器尚未实现，不能宣称任意格式已可执行。

## 三种接口选择方式

网页“封装新方法”中展开“接口设置”：

1. **智能匹配（默认）**：按源码真实入口、输入尺度、对象身份、资源和输出含义匹配已有接口。缺少适配接口时调用 LLM 提出新的声明式定义，编译成功后继续适配和测试。
2. **仅使用默认规范**：适合冻结的对照实验；不生成新接口。
3. **用户自定义**：导入 YAML/JSON，或者描述期望输入输出。明确提供的接口优先；不兼容时解释冲突，不悄悄改回默认字段。

可以直接描述：“细胞注释输入 query.h5ad 和 reference.h5ad，输出 labels.tsv，列为 cell_id、cell_type、confidence，保留所有查询细胞。”结构化完整示例为 `examples/interfaces/custom-annotation.yaml`。配置检查按钮验证语法与可执行规则；是否符合原方法仍在能力匹配和执行阶段判断。

自然语言不是接口本身：LLM 要将描述和源码证据变成可读取的 `contract_id`、输入类型、参数 schema、输出字段/轴、值域、单位和内容规则。模型不生成宿主验证器代码，不能覆盖已有 ID。只改变公开命名的自定义规范也获得独立 ID；它不自动进入默认接口的直接替换集合。

## 生成、验证和冻结

新的声明式接口由固定编译器产生输入/参数/结果 JSON Schema，并调用受控内容校验：唯一身份、矩阵值与 counts 整数性、元数据一致性、共享特征、轴顺序、样本冲突、坐标、概率范围/行和、TSV 字段类型和对象顺序。每个 job 独立保存配置和 SHA256；适配器生成后不能修改它以通过测试。

声明式类型可组合成新接口，因此“目录中没有 task/profile”本身不再直接阻塞。尚不具备可信读取器或科学规则的数据类型，会得到具体的 `needs_new_data_rule` 说明。例如图像分割不能退化为任意 h5ad 文件输出。允许执行新接口不等于自动证明科学含义完整，生命周期保持 draft。

没有用户数据时，支持的声明式接口生成两组不同的合成输入和校验值错误的反例，保存种子与来源。它们只验证结构、内容和实际调用；真实数据分析、原方法独立比较和运行时测试分别记录。无法生成有意义输入时请求具体数据条件，不构造成功结果。

自动接口提议每个任务最多 2 次，并计入共同模型调用预算。原方法缺少资产、软件不能支持目标设备、接口输出含义不兼容、无可信验证数据仍是有效失败条件。所有模型响应、拒绝和配置保存在 `interface-resolution.json`、`interface-configuration.json` 及模型日志中。

## CLI 与服务接口

```powershell
.\.venv\Scripts\biopack.exe interfaces defaults --output artifacts/default-interfaces.json
.\.venv\Scripts\biopack.exe interfaces check --file examples/interfaces/custom-annotation.yaml
.\.venv\Scripts\biopack.exe interfaces compile --file examples/interfaces/custom-annotation.yaml --output artifacts/custom-interface.json
```

下载的默认目录是带来源和调研定义的参考清单；导入框接收 `version/mode/contracts` 形式的用户配置，示例为 `examples/interfaces/custom-annotation.yaml`。不能把整个调研目录直接当作用户接口配置导入。

CLI 封装时，将同一配置放在 Agent YAML 的 `interfaces:` 下；模型和构建参数仍在原来的 `model:` 等字段。接口配置不是模型 API 配置。

```yaml
interfaces:
  version: 1.0.0
  mode: auto
  description: "保留全部对象身份；注释输出需要逐细胞标签与可空置信度。"
  contracts: []
```

本地服务新增 `GET /api/interfaces/defaults`、`POST /api/interfaces/check`。提交 job 的 `interfaces` 字段接收规范对象，快照写入该 job 的 agent.yaml。下载页面可取得接口解析记录。凭据不会进入这些配置。

## 本轮状态

默认调查配置已形成；2 个新空间 profile 有可执行内容规则，自定义注释接口和非法输入/输出检查已测试。16 个调研 profile 没有完整语义验证器，明确标为 draft。实际 Codex 默认匹配、自定义接口提议以及浏览器结果见 `artifacts/interfaces-live-codex/acceptance.json`、`artifacts/interfaces-browser.log` 与 `artifacts/interfaces-acceptance.json`，以存在的真实记录为准。原 Tangram 阻塞案例仍保留，不追改成成功。


实测结果：168 项回归通过、1 项原有科学用例跳过；2 项浏览器测试通过。真实 `gpt-6-astra` 两次调用耗时 336.687 秒，在已固定的 Tangram 源码证据上完成默认匹配和 `cells/spots → placement.h5ad` 的自然语言自定义接口生成；费用未采集。开发者筛选过源码证据和测试目标，因此不计为独立 holdout 或全自动 PDF 全链路成功。

本次可安装预览包为 `artifacts/interfaces-dist/biopack_rna_atac-0.3.1-py3-none-any.whl`；它与旧发布包分目录保存，精确 SHA256 及隔离安装检查见 `artifacts/interfaces-wheel-validation.json`。新空间方法的 Docker/SIF、真实数据分析和原方法一致性仍未执行。
