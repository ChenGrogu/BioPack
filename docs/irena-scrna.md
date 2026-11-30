# IReNA scRNA-only 可运行交付

本轮按用户选择打通的是五步核心分析：伪时间 → 基因模块；表达网络 → motif 筛边；两条分支合流生成 TF/模块统计。实际调用固定源版本的原函数，运行时不调用模型，不生成代码，不联网。

在网页中打开“镜像库”，选择 **IReNA · scRNA-only 五步流程**，点击“运行完整小数据流程”。该按钮使用已登记的真实 PBMC 示例，保留各步骤的请求、结果和来源记录。它不是任意 h5ad 的一键完整研究分析；自己的数据仍需明确 counts、归一化层、基因身份和参考范围，使用各节点标准请求。

## 本轮实际通过

| 项目 | 状态与范围 |
|---|---|
| 数据 | 两个预先确定的真实 PBMC 子集：256 / 192 个细胞，各 197 个 chr20 基因 |
| Docker | 两份数据的五个任务全部通过输入、输出和实际执行验证；断网、只读根目录、非 root |
| 原方法一致性 | 直接 source 固定上游 R 函数的独立脚本，两份输入、共十项比较通过；rtol=1e-9、atol=1e-10 |
| 原生 SIF | 从同一 Docker 归档转换；文件 SHA-256、转换器和失败后修复已记录 |
| Apptainer 1.5.5 | 五个任务实际通过，与 Docker 使用字节相同请求，核心输出 SHA-256 一致 |
| SingularityCE 4.6.0 | 五个任务实际通过，同样检查请求和结果一致 |
| 运行环境范围 | Windows Docker Desktop 中的 Linux；SIF 通过非 root Linux helper 执行。裸机 Linux/HPC 未执行 |
| 自动化范围 | 来源跟踪与分类修复有真实模型记录；本次 R 适配和新接口由开发者完成，不能计入全自动未见方法成功 |

主验收：[irena-workflow-acceptance.json](../artifacts/irena-workflow-acceptance.json)。冻结比较协议：[reference_protocol.json](../evaluation/irena/reference_protocol.json)。两份 Docker 请求和结果分别在 `artifacts/irena-workflow-docker-01/`、`artifacts/irena-workflow-docker-02/`。

## 方法、接口与资产

源仓库：[jiang-junyao/IReNA](https://github.com/jiang-junyao/IReNA/tree/7441264a37676f6e3e2eb34f6e2419e4eb1007a5)，commit `7441264a37676f6e3e2eb34f6e2419e4eb1007a5`。这是当前核实的代码版本，不冒充 2022 年论文版本。加载所选原始函数，不声称安装和测试了整个包的全部可选功能。

| 节点 | contract_id | 真实入口 |
|---|---|---|
| trajectory | trajectory_inference/rna_counts_unrooted@0.1.0 | get_pseudotime、add_pseudotime / Monocle2 |
| modules | gene_module_detection/pseudotime_binned_expression@0.1.0 | irena_step1 |
| grn | grn_inference/expression_tf_targets@1.0.0 | GENIE3::GENIE3、getLinkList |
| refinement | grn_refinement/region_motif_filter@0.1.0 | identify_region_tfs、filter_regulation_fimo |
| module_network | regulatory_module_analysis/signed_tf_targets@0.1.0 | add_regulation_type、network_analysis |

四个新增接口均为科学模式扩展，GRN 使用既有接口；没有建立任意输入输出的 IReNA 专用 analyze 类别。全部仍为 draft；已补真实正例和针对性反例，完整跨方法评审尚未完成。GENIE3 的内部重要性分数、推断相关性符号、TF 整体显著性和每条 TF/模块关联的校正 p 值分别保留。

镜像含原仓库 motif 注释/PWM，以及 UCSC GRCh38 **chr20** 参考序列。所有校验值见 `artifacts/irena-runtime-02/build.json` 和各 `bundle.json`。当前 motif 适配会拒绝其他物种、组装或染色体；不能登记为全基因组可替换实现。全基因组参考、其他物种及论文原数据未验收。原教程数据下载要求登录，因此没有绕过访问限制；本轮使用已取得、可追溯的 PBMC3k 数据。

## 使用交付包

工作区命令：

```powershell
.\.venv\Scripts\biopack.exe workflow --manifest examples/irena/workflow.yaml --runtime docker --output results/irena-new
```

网页流程卡片可下载完整离线包 `artifacts/irena-scrna-offline.tar`（约 1.82 GiB），解包时保留共享镜像硬链接。离线目录也位于 `artifacts/irena-delivery/`。复制整个目录到 Linux，使用 Python 3.11+ 和相应容器运行时：

```bash
python3 run_workflow.py --runtime docker --output /results/irena-docker
python3 run_workflow.py --runtime apptainer --output /results/irena-apptainer
python3 run_workflow.py --runtime singularity --output /results/irena-ce
```

`run_workflow.py`、各 `methods/*/run.py` 只依赖 Python 标准库。Docker 镜像不存在时会从本地归档加载。输出目录必须是新的。SIF 目标站点需允许声明的网络命名空间和资源限制；本轮 helper 通过不能代替目标 HPC 验收。目录中的同一镜像使用硬链接共享，复制时支持保留硬链接可避免重复占用空间。

Docker 镜像：`biopack/irena-workflow:development`，固定 image ID `sha256:28aa974de1b798ffcd94d61031a6c732feb9865971c2b07a1cddfee24b14fbad`。这是本地内容 ID，不是虚构的远程仓库 digest。根目录 `image.docker.tar` 与 `image.sif` 是实际产物；所有方法共用此已解决依赖的环境。

## 修复与科学边界

- Monocle2 在新 igraph 中调用已移除的 `nei()`：实际失败后固定原版 igraph 1.6.0，未改统计公式。
- 模块网络采用上游另一份教程的 gene-to-module 分配表，避免把额外表达列交给按列位置读取的实现。保留原始中间表和警告；没有把 TF-wide LogFDR 冒充每条关联的显著性。
- 原 `get_tss_region` 区间约定、`add_regulation_type` 丢弃首个表达 bin 的行为保留，未偷偷修补核心算法。它们限制结果解释，后续若改应另作算法修订记录。
- 第二份数据出现原方法 LogFDR=Inf、校正 p=0；按事先定义的 JSON 规则表示为 null，并保留数值下溢说明。比较脚本补齐此映射的检查，未修改参考结果或放宽数值容差。
- 第一次 SIF 转换耗尽 4 GiB 临时空间，保留失败日志后以 8 GiB 重试同一校验过的归档。
- 本轮只验证计算路径和接口忠实性。PBMC 不具备经验证的发育时间真值，伪时间不是实际发育时间；模块分箱不是生物学重复；网络不代表已证实因果关系。可选 GO/绘图、ATAC 分支、全基因组性能和论文独立留出评测均不计为通过。

原始阻塞与通用修复见 [irena-blocker-repair.md](irena-blocker-repair.md)。初始 40 类的完整 P0 验收、真实 RNA+ATAC / bulk ATAC 覆盖及论文对照消融仍需继续，不能由本次案例替代。
