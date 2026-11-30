# SingleR：单细胞参考集注释

本适配器封装 SingleR 2.8.0 的一个完整常用流程：从带标签的单细胞 RNA 参考集选择标记基因，再逐细胞注释查询集。采用官方单细胞参考指南中的 `de.method="wilcox"`；这是固定的开发适配，不是一次全自动新方法接入。

输入使用已有 `cell_annotation/reference_transfer@1.0.0` 接口：`query` 和 `reference` 两个 h5ad，细胞×基因，明确的实测 RNA log 表达层、相同物种/基因身份/顺序/归一化，参考 `obs.label` 有标签。请求不含方法名，无额外必需模型。参考表达本身就是带版本和校验值的资产。接口仍为 draft，本次只验证记录中的小数据，不表示任意数据都适合当前参考或标签体系。

读取验证器选定的层；在容器中转置为稀疏 Matrix Market，检查数值往返相等，然后调用原始 R 包。不重复归一化，不把估计转录本值改称原始 UMI，不访问查询标签。细胞顺序和基因 ID 保留。标记基因仅由参考标签及共同特征选择。共同接口不开放方法专属必填参数。

固定调用：`de.n=10, quantile=0.8, fine.tune=TRUE, tune.thresh=0.05, prune=TRUE, aggr.ref=FALSE, check.missing=TRUE, BPPARAM=SerialParam()`。随机种子来自 `execution.seed`。完整软件版本见交付的 `software-inventory.json`。

输出：

| 文件 | 含义 |
|---|---|
| `annotations.tsv` | 共同输出：原生 `labels`，状态 assigned；`delta.next` 为最佳与次佳标签的边距，不是概率 |
| `pruning.tsv` | 原生 `pruned.labels` 和剪枝标记；空值保持，不用其他标签填补 |
| `scores.tsv` | 原方法各参考标签的分数矩阵 |
| `singler-original-output.rds` | 原始 SingleR 返回对象 |
| `result.json`、`provenance.json`、`logs/` | 接口检查、输入校验值、转换、执行条件及 R session |

`annotations.tsv` 使用原方法的未剪枝标签，因此其覆盖率不能解释为所有分配都可靠。需要过滤低可信分配时，应查看独立保存的剪枝结果。剪枝输出没有伪装成当前共同接口的标签结果；若正式比较拒识能力，应先建立相应版本及公共评测规则。未验证预训练 celldex 资产、跨模态注释、训练状态复用或该包所有其他用法。

独立对照脚本通过另一套 TSV 转换直接调用 SingleR，不导入本适配器。标识、标签、状态和剪枝结果严格相等；所有数值用预先固定的 rtol=1e-10、atol=1e-12 比较。比较使用同一软件环境，不代表独立重建了第二套依赖环境。

来源：[Bioconductor 3.20 单细胞参考指南](https://bioconductor.org/books/3.20/SingleRBook/sc-mode.html)、[SingleR 源码](https://github.com/SingleR-inc/SingleR)、[Debian 固定发行包](https://packages.debian.org/trixie/r-bioc-singler)。采用明确的 2.8.0 发行版，不宣称复原 2019 年论文当时的软件环境。

可运行交付及结果位于 [本轮目录](../../artifacts/arena-singler-20261125/)。Linux 离线入口为该目录下 `delivery/run.py`；Windows 当前项目入口使用 `biopack run --bundle`，通过已配置的专用 WSL 后端运行。
