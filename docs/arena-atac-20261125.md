# scATAC 同接口实验（2026-11-25，E 盘）

本轮目标是把 Signac 1.14.0 的 TF–IDF → LSI 与 SnapATAC2 2.8.0 的谱嵌入放在同一输入输出规范下，用两个真实数据集检查统一调用与原方法一致性。这是开发实验，适配器由开发者编写，不属于冻结后的全自动新方法评测。

## 输入与模式

新增 `dimensionality_reduction/atac_insertion_embedding@1.0.0`，接受细胞 × 固定区域的原始插入位点计数。旧的 TF–IDF 输入及片段计数模式保持原样。10x peak 矩阵统计片段末端／切割位点，不能标成片段数。依据为 [10x 算法说明](https://www.10xgenomics.com/support/software/cell-ranger-atac/latest/algorithms-overview/algorithms-overview) 与固定版本的源代码。

输入必须声明物种、参考组装、计数层、来源软件和版本、原始来源校验值、区域集合版本及内容校验值。程序验证声明与文件一致，不能仅由整数外观证明上游计数过程正确。输出是有序细胞嵌入，不是校正的可及性矩阵。

| 数据 | 原始矩阵（细胞 × 区域） | 参考 | 实验输入 |
|---|---:|---|---:|
| 10x atac_pbmc_500_nextgem，Cell Ranger ATAC 1.1.0 | 623 × 47,843 | hg19 | 128 × 4,000 |
| 10x atac_v1_adult_brain_fresh_5k，1.1.0 | 5,337 × 157,797 | mm10 | 128 × 4,000 |

固定种子 1729 无放回抽取细胞，再按这些细胞的区域计数总和选择 4,000 个非零区域，同分按源文件顺序处理。没有使用细胞类型标签，稀疏值与身份均保留。每份数据分别定义自己的区域空间，不跨物种或跨 peak 集拼接。来源 URL、SHA256、抽样索引与准备代码均在本轮 artifacts 保存。另下载的 PBMC 2.0.0 文件未进入实验，不计作第三数据集。

## 验收规则

两方法对每份数据使用字节相同的请求和输入，仅外部工具选择不同。运行种子 17，10 个分量，CPU 2、内存 6,144 MiB、单次超时 300 秒，容器断网且非 root。准备阶段估计的 3,072 MiB 请求保留在 prepared/，在任何实际拟合前，为 SIF helper 内存解包开销另行固定 6,144 MiB 的 execution-inputs/ 请求；输入矩阵和科学参数不改。实测峰值内存未采集。种子 29、43 是后续扩展项，本轮不计入已执行分母。

Signac 使用原生 `RunTFIDF(method=1, scale.factor=10000)` 和 `RunSVD(scale.embeddings=TRUE, tol=1e-5)`，保留第一分量。SnapATAC2 使用完整矩阵、全部提交区域、cosine、原生 IDF，显式 `weighted_by_sd=False` 以保留指定维数。这些参数在实际分析前选定；没有宣称它们是各方法的最优设置。

独立参考脚本直接调用原包，不导入待测适配器。Signac 参考从稀疏坐标三元组重建矩阵；SnapATAC2 参考直接读取 h5ad，再显式排序 CSR 索引并精确验证 int32 到 float64 的转换，以满足原生 API。按精确细胞顺序和归一化 Gram 矩阵误差 ≤ 1e-5 比较，各方法只和自己的原始调用比较。该比较容许正交坐标变化和整体缩放；不是比较两个算法的结果是否相同，也不是独立重建安装环境。

没有独立细胞类型真值，本轮不报告生物学准确率、ARI 或宏平均 F1，不声称验证峰识别、TSS enrichment、FRiP 或 FASTQ 上游流程。

## 工程记录与失败

- 新增 23 项输入、内容、输出与比较器检查通过。全量回归为 409 passed、1 skipped；既有跳过保留。
- 目录检查：40 个初始任务族、21 个扩展任务族、83 个 profile，25 个有输入规则，完整生命周期 validated 仍为 0。
- 新 wheel 独立安装并从其资源目录检查合成正例与两份真实输入，通过；使用已有固定依赖环境，不声称重新安装了全部依赖。
- GitHub API 与下载 HEAD 曾返回 403；官方源归档和实际 GET 下载成功。保留每次记录。
- 依赖解析第一次因缺少 gcc 失败；在独立构建容器安装编译器后解析通过。
- 构建第一次被 `pip check` 拦截：继承的 PYTHONPATH 让嵌套环境看到 BioPack 包元数据。第二次为嵌套安装、检查、适配器及参考执行加入 Python `-I`；没有移除依赖检查或修改算法。
- 第一次参考运行中 Signac 两项通过，SnapATAC2 两项在 int32 原生 API 转换处失败。新参考尝试的严格格式核对又发现 CSR 索引重排，两项在计算前停止。第三批 Snap 参考显式排序、检验数学值完全不变，再做严格类型转换，两项通过。四个独立对照最终误差均为 0；总计 8 次参考进程尝试中 4 次通过、4 次失败，不能只报告最终四项的通过数。
- 原始分析协议、第一份参考脚本、两次兼容尝试各自的冻结文件、输入和比较容差均保留且通过校验。仅在新的开发尝试中添加格式/API 兼容代码，没有修改任何原方法公式或已有参考结果。

当前分析、镜像和运行时状态以 `artifacts/arena-atac-20261125/acceptance.json` 为准。已失败的 `build-01`、依赖解析和下载记录不能被成功状态覆盖。

## 实际结果与使用

| 检查 | 结果 | 范围 |
|---|---|---|
| Docker 真实分析 | 4/4 passed | 两方法 × 两数据集 |
| 独立原方法比较 | 4 个组合 passed | 8 次参考进程尝试中 4 次失败保留；最终 Gram 误差均为 0 |
| Apptainer 1.5.5 | 4/4 passed | 原生 SIF，非 root、离线 Docker Linux helper |
| SingularityCE 4.6.0 | 4/4 passed | 同一原生 SIF，另一运行时 |
| 独立标准库启动器 | 2/2 passed | Linux Docker，PBMC 输入各方法一次，与独立参考比较 |
| 网页方法库后端 | passed | 两方法及已接受真实示例可检索；本轮没有重做浏览器操作测试 |

两方法共用一个不可变 OCI 镜像 `sha256:15c4f1d0fd97cb8263dac46e5d0ab1d6f3565baa63a168d551fe442f2e809793`，仅保存一份 Docker 归档和一份 SIF，位于 `artifacts/arena-atac-20261125/delivery/`。`signac.bundle.json` 与 `snapatac2.bundle.json` 选择不同方法。软件版本清单分别记录主 Python、R、系统包和 SnapATAC2 的独立环境；当前自动复用匹配器只索引主 Python，尚不承诺嵌套 Python 环境的自动匹配。

在当前项目 Windows 终端可直接执行，输出目录需为空：

```powershell
.venv\Scripts\biopack.exe run --tool signac-lsi --request artifacts/arena-atac-20261125/execution-inputs/atac_pbmc_500_nextgem/request.json --runtime docker --output artifacts/my-atac-signac
.venv\Scripts\biopack.exe run --tool snapatac2-spectral --request artifacts/arena-atac-20261125/execution-inputs/atac_pbmc_500_nextgem/request.json --runtime docker --output artifacts/my-atac-snap
```

复制整个 delivery/ 到 Linux，参照其中 README 使用 `python3 run.py --bundle ...`，无需在宿主安装科学 Python 包。现有 daemon 中的独立启动器已实跑；未单独在全新 daemon 冷加载该镜像，也未直接验证 HPC 策略。每次分析都使用镜像内固定程序，不调用模型。

审计文件：`acceptance.json` 分层记录结果；`execution-summary.tsv` 列出全部分析及参考进程尝试；`analysis-protocol.json` 与兼容尝试各自协议保留冻结校验；`library-check.json` 证明旧的 17 条当前工具记录仍保留，并新增本轮两条。Docker/SIF 构建回执中的 execution=not_run 是转换时快照，后续执行结果单独见 `sif-attempt-01/report.json`。

新 wheel 保留 0.8.0 包版本但放在本轮独立 dist/ 中，以 SHA256 区分开发快照，没有覆盖旧 wheel。完整源码交付会包含适配器和各轮 acceptance 摘要；镜像、完整原始数据与控制端个人状态分别保存。

## 后续界限

本轮新规则与候选选择用于开发，不回填为正式保留集。多随机种子、带独立标签的更大数据、自动接入基线和消融仍需按论文计划单独冻结与执行。cisTopic R 仓库的弃用说明已记录，但没有把“弃用”计为实测封装失败。
