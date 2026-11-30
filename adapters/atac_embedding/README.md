# ATAC 插入位点计数降维

这两个适配器提供各方法的一项主要完整用法：Signac 1.14.0 的 TF–IDF → LSI，以及 SnapATAC2 2.8.0 的谱嵌入。它们使用相同的 `dimensionality_reduction/atac_insertion_embedding@1.0.0` 请求。方法选择放在外部 `--tool` 或 `--bundle`，不写进请求。

输入为 h5ad 的细胞 × 固定区域原始插入位点计数。必须显式提供计数层、物种、参考组装、区域集合身份与版本、生产软件及版本、原始来源校验值。10x peak 矩阵统计片段末端；片段数、二值矩阵和已做 TF–IDF 的矩阵属于其他输入模式。不能根据 h5ad 后缀或整数外观判断输入含义。

细胞 ID、sample_id 和区域 ID 都保留。区域 ID 为 `assembly:chrom:start-end`，坐标为零起点半开区间，区域顺序参与集合校验值。不同样本各自的 peak 矩阵不能按行直接拼接。本模式不接受全零细胞或全零区域；需要在提交前显式过滤并记录。准备脚本仅用于本轮公开数据的小子集，不是默认适用于所有研究的过滤策略。

公共参数 `n_components` 指定输出维数，随机种子在 `execution.seed`。Signac 使用原生 TF–IDF method 1、scale.factor=10000 和 RunSVD 的逐分量标准化，保留第一分量。SnapATAC2 使用全部提交区域、cosine 距离、原生 IDF 和完整矩阵，显式关闭 weighted_by_sd，以保留指定维数。这是原 API 支持的选择，不改变公式；没有宣称这组设置是最优科学参数。

输出 `embedding.h5ad` 的 X 是细胞 × 分量，细胞顺序与输入完全一致，分量为 `dimension_1` 至 `dimension_K`。它是低维表示，不是校正后的可及性矩阵。两个算法的数值不要求相等，各自必须通过独立原方法对照。

两个方法共用一个镜像，SnapATAC2 的 NumPy 1.x 环境放在 `/opt/snap-env`，BioPack 主环境不受影响。运行不需要下载模型、参考库或安装包，全部科学计算在容器内执行。源代码和适配器是开发者准备的，本轮不计作自动生成成功或正式保留集评测。

构建与实验驱动为 `evaluation/atac_build.py` 和 `evaluation/atac_round.py`。已有输出和冻结协议不能覆盖；修复需要新的开发尝试。实际执行状态、镜像标识和运行命令见 `docs/arena-atac-20261125.md` 与本轮 acceptance.json。
